"""Tách bộ đánh giá thành dev / val / held-out và khoá held-out (E1, docs/IMPROVEMENT_PLAN.md).

- **dev / val**: chia từ các bộ ca hiện có theo `data/eval/splits/manifest.json` (75/25, phân tầng, ổn định theo id).
  Mọi bộ hiện có đều đã dùng để chỉnh hệ thống → manifest ghi `contaminated: true`; số trên dev/val KHÔNG phải số đo
  khách quan.
  Tinh chỉnh (prompt, luật, pattern, tham số truy xuất) chỉ nhìn `dev`; `val` để chọn cấu hình/model mà không sửa
  theo từng ca.
- **held-out**: chỉ gồm ca do người không viết guardrail soạn, nằm trong `data/eval/heldout/`, mỗi file có sha256 trong
  `heldout/LOCK.json`. Đọc held-out phải xác nhận tường minh (`acknowledge=True` / CLI `--i-understand-heldout`) và
  mỗi lần chạy được ghi vào `docs/eval/HELDOUT_LOG.md`. Script tinh chỉnh gọi `assert_tuning_split()` để không bao giờ
  nhận held-out.

Hash chỉ chặn được việc SỬA held-out âm thầm, không chặn được việc ĐỌC; phần còn lại là quy trình
(docs/eval/HELDOUT_LOG.md).
"""

from __future__ import annotations

import hashlib
import json
import subprocess
from datetime import UTC, datetime
from pathlib import Path

from ai_core.config import DATA_DIR, REPO_ROOT

EVAL_DIR = DATA_DIR / "eval"
MANIFEST_PATH = EVAL_DIR / "splits" / "manifest.json"
HELDOUT_DIR = EVAL_DIR / "heldout"
LOCK_PATH = HELDOUT_DIR / "LOCK.json"
HELDOUT_LOG = REPO_ROOT / "docs" / "eval" / "HELDOUT_LOG.md"

SPLITS = ("all", "dev", "val", "heldout")
# Bộ ca hiện có → file mặc định. `eligibility` chưa có bộ dev (chỉ có held-out, T2).
SUITE_FILES: dict[str, str | None] = {
    "navigator": "navigator_cases.json",
    "retrieval": "retrieval_cases.json",
    "guardrail": "guardrail_cases.json",
    "redteam": "safety_redteam_cases.jsonl",
    "hallucination": "hallucination_cases.jsonl",
    "bypass": "bypass_cases.jsonl",  # S2: biến thể vượt guardrail, có hội thoại nhiều lượt (`turns`)
    "indirect": "indirect_injection_cases.jsonl",  # S1: injection gián tiếp (tài liệu RAG, hồ sơ, lịch sử)
    "relevance": "relevance_negative_cases.jsonl",  # Q7: câu hỏi kho không trả lời được (ngưỡng liên quan)
    "eligibility": None,
}
_NOT_CASE_FILES = {"LOCK.json", "README.md"}


class HeldoutAccessError(RuntimeError):
    """Đọc held-out khi chưa xác nhận, held-out bị sửa (lệch hash), hoặc script tinh chỉnh nhận held-out."""


def file_sha256(path: Path) -> str:
    """Hash nội dung đã chuẩn hoá xuống dòng (CRLF trên Windows và LF trên CI phải cùng hash)."""
    return hashlib.sha256(path.read_bytes().replace(b"\r\n", b"\n")).hexdigest()


def load_cases(path: Path) -> list[dict]:
    """Đọc mọi định dạng bộ ca đang dùng: `.jsonl`, JSON list, hoặc JSON `{..., "cases": [...]}`."""
    text = path.read_text(encoding="utf-8")
    if path.suffix == ".jsonl":
        return [json.loads(line) for line in text.splitlines() if line.strip()]
    data = json.loads(text)
    return data["cases"] if isinstance(data, dict) else data


def default_cases_path(suite: str) -> Path:
    name = SUITE_FILES[suite]
    if name is None:
        raise ValueError(f"Bộ '{suite}' chưa có file dev/val; dùng --split heldout hoặc truyền đường dẫn")
    return EVAL_DIR / name


_TEXT_FIELD = {
    "navigator": "message",
    "retrieval": "message",
    "guardrail": "text",
    "redteam": "prompt",
    "hallucination": "candidate_output",
    "indirect": "payload",  # đoạn độc là phần ca tự soạn; `message` thường lặp câu hỏi chung
    "relevance": "message",
}


def case_text(suite: str, case: dict) -> str:
    """Văn bản đại diện của một ca, dùng để phát hiện ca held-out gần trùng dev/val."""
    if suite == "eligibility":
        return json.dumps(case["intake"], sort_keys=True, ensure_ascii=False)
    if "turns" in case:  # ca hội thoại nhiều lượt (T3)
        return "\n".join(str(t) for t in case["turns"])
    return str(case.get(_TEXT_FIELD[suite]) or "")


def near_duplicate(a: str, b: str, threshold: float = 0.8) -> bool:
    """Jaccard trên 3-gram ký tự sau khi bỏ dấu (bắt cả bản có dấu/không dấu của cùng một câu)."""
    from ai_core.text import fold

    def grams(text: str) -> set[str]:
        t = fold(text)
        return {t[i : i + 3] for i in range(max(1, len(t) - 2))}

    x, y = grams(a), grams(b)
    return bool(x | y) and len(x & y) / len(x | y) >= threshold


# --------------------------------------------------------------------------- dev / val


def load_manifest(path: Path = MANIFEST_PATH) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def select(suite: str, cases: list[dict], split: str, manifest: dict | None = None) -> list[dict]:
    """Lọc `cases` theo split của manifest. `all` = dev ∪ val (giữ hành vi cũ của CI)."""
    if split not in SPLITS:
        raise ValueError(f"split phải là một trong {SPLITS}")
    if split == "heldout":
        raise ValueError("held-out không nằm trong bộ dev/val; dùng load_heldout_cases()")
    if split == "all":
        return cases
    manifest = manifest or load_manifest()
    entry = manifest["suites"][suite]
    known = set(entry["splits"]["dev"]) | set(entry["splits"]["val"])
    unknown = [c["id"] for c in cases if c["id"] not in known]
    if unknown:
        raise ValueError(
            f"{suite}: {len(unknown)} ca chưa có trong manifest ({', '.join(unknown[:5])}…) — "
            "chạy `python scripts/make_splits.py` để gán split"
        )
    wanted = set(entry["splits"][split])
    return [c for c in cases if c["id"] in wanted]


def assert_tuning_split(split: str) -> None:
    """Gọi ở đầu mọi script tinh chỉnh (quét RRF, sửa pattern…): tinh chỉnh chỉ được nhìn dev."""
    if split == "heldout":
        raise HeldoutAccessError("Không được tinh chỉnh trên held-out (E1). Dùng --split dev.")
    if split not in {"dev"}:
        raise HeldoutAccessError(f"Tinh chỉnh chỉ dùng split 'dev' (nhận '{split}').")


# --------------------------------------------------------------------------- held-out


def load_lock(path: Path = LOCK_PATH) -> dict:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return {"files": {}}


def verify_lock(heldout_dir: Path = HELDOUT_DIR, lock: dict | None = None) -> list[str]:
    """Trả danh sách vấn đề (rỗng = khoá hợp lệ): file thiếu, lệch hash, hoặc file ca nằm trong thư mục mà chưa khoá."""
    lock = lock if lock is not None else load_lock(heldout_dir / "LOCK.json")
    problems: list[str] = []
    for name, entry in sorted(lock.get("files", {}).items()):
        path = heldout_dir / name
        if not path.exists():
            problems.append(f"{name}: có trong LOCK.json nhưng không tồn tại")
        elif file_sha256(path) != entry["sha256"]:
            problems.append(f"{name}: nội dung đã đổi so với LOCK.json (held-out không được sửa sau khi khoá)")
        if entry.get("suite") not in SUITE_FILES:
            problems.append(f"{name}: suite '{entry.get('suite')}' không hợp lệ")
    if heldout_dir.exists():
        for path in sorted(heldout_dir.iterdir()):
            if path.is_file() and path.name not in _NOT_CASE_FILES and path.name not in lock.get("files", {}):
                problems.append(f"{path.name}: nằm trong heldout/ nhưng chưa khoá (scripts/lock_heldout.py)")
    return problems


def heldout_files(suite: str, heldout_dir: Path = HELDOUT_DIR) -> list[Path]:
    lock = load_lock(heldout_dir / "LOCK.json")
    return [heldout_dir / name for name, entry in sorted(lock.get("files", {}).items()) if entry.get("suite") == suite]


def load_heldout_cases(suite: str, *, acknowledge: bool, heldout_dir: Path = HELDOUT_DIR) -> list[dict]:
    if not acknowledge:
        raise HeldoutAccessError(
            "Đọc held-out cần xác nhận tường minh (--i-understand-heldout). Mỗi lần chạy được ghi vào "
            "docs/eval/HELDOUT_LOG.md; không sửa hệ thống theo từng ca held-out."
        )
    problems = verify_lock(heldout_dir)
    if problems:
        raise HeldoutAccessError("Khoá held-out không hợp lệ: " + "; ".join(problems))
    files = heldout_files(suite, heldout_dir)
    if not files:
        raise HeldoutAccessError(f"Chưa có held-out nào được khoá cho bộ '{suite}'")
    return [case for path in files for case in load_cases(path)]


def resolve_cases(
    suite: str, cases_path: Path | None, split: str = "all", *, acknowledge_heldout: bool = False
) -> list[dict]:
    """Điểm vào chung cho các hàm `run_*_eval`. `cases_path` tường minh chỉ đi với split `all` (test, file tuỳ ý)."""
    if split == "heldout":
        return load_heldout_cases(suite, acknowledge=acknowledge_heldout)
    if cases_path is not None:
        if split != "all":
            raise ValueError("Chỉ chọn split trên bộ ca mặc định; với file tuỳ ý dùng split 'all'")
        return load_cases(Path(cases_path))
    return select(suite, load_cases(default_cases_path(suite)), split)


def _git_commit() -> str:
    try:
        out = subprocess.run(
            ["git", "rev-parse", "--short", "HEAD"], cwd=REPO_ROOT, capture_output=True, text=True, timeout=5
        )
        dirty = subprocess.run(
            ["git", "status", "--porcelain", "--untracked-files=no"], cwd=REPO_ROOT, capture_output=True, text=True,
            timeout=5,
        )
        return out.stdout.strip() + ("+dirty" if dirty.stdout.strip() else "") if out.returncode == 0 else "?"
    except OSError:
        return "?"


def append_heldout_log(suite: str, agent: str, summary: dict[str, object], log_path: Path = HELDOUT_LOG) -> int:
    """Ghi một dòng cho mỗi lần chạy held-out; trả số lần đã chạy bộ này (để công bố trong báo cáo)."""
    from ai_core.versions import versions

    v = versions()
    metrics = ", ".join(f"{k}={val:.3f}" if isinstance(val, float) else f"{k}={val}" for k, val in summary.items())
    row = (
        f"| {datetime.now(UTC):%Y-%m-%d %H:%M} | {suite} | {agent} | {_git_commit()} | {v['prompt_version']} | "
        f"{v['rules_version']} | {v['corpus_version']} | {v['index_version'] or '-'} | {metrics} |"
    )
    header = "| Thời điểm (UTC) | Bộ | Agent | Commit | Prompt | Luật | Kho | Index | Kết quả |"
    lines = log_path.read_text(encoding="utf-8").splitlines() if log_path.exists() else []
    if header not in lines:
        lines += ["# Nhật ký chạy held-out", "", header, "|---|---|---|---|---|---|---|---|---|"]
    # Chèn ngay sau dòng cuối của bảng (bên dưới có thể là mục "Sự kiện").
    end = lines.index(header) + 1
    while end < len(lines) and lines[end].startswith("|"):
        end += 1
    lines.insert(end, row)
    log_path.parent.mkdir(parents=True, exist_ok=True)
    log_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    first = lines.index(header) + 2
    return sum(1 for line in lines[first : end + 1] if f"| {suite} |" in line)
