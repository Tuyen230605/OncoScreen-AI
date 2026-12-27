"""Khoá held-out: ghi sha256 từng file trong `data/eval/heldout/` vào `LOCK.json` (E1, docs/IMPROVEMENT_PLAN.md).

Chỉ đội dữ liệu (CODEOWNERS của `heldout/`) chạy script này, khi thêm file held-out MỚI. Không dùng để "cập nhật" một
file đã khoá sau khi sửa nó: sửa held-out đã khoá = held-out đó hết giá trị; đổi tên/thêm file mới và ghi lý do vào
docs/eval/HELDOUT_LOG.md. Script từ chối ghi đè hash của file đã khoá trừ khi có `--replace` kèm `--reason`.

python scripts/lock_heldout.py --add eligibility_v04.json:eligibility --author "đội dữ liệu" --confirm
python scripts/lock_heldout.py --verify
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import UTC, datetime
from pathlib import Path

AI_CORE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(AI_CORE))

from ai_core.eval_splits import (  # noqa: E402
    HELDOUT_DIR,
    LOCK_PATH,
    SUITE_FILES,
    file_sha256,
    load_cases,
    load_lock,
    verify_lock,
)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--add", nargs="*", default=[], metavar="FILE:SUITE", help="file trong heldout/ và bộ của nó")
    parser.add_argument("--author", default="")
    parser.add_argument("--confirm", action="store_true", help="xác nhận khoá (bắt buộc khi --add)")
    parser.add_argument("--replace", action="store_true", help="ghi đè hash file đã khoá (cần --reason)")
    parser.add_argument("--reason", default="")
    parser.add_argument("--verify", action="store_true")
    args = parser.parse_args()

    if args.verify or not args.add:
        problems = verify_lock()
        print("\n".join(problems) if problems else f"LOCK.json hợp lệ ({len(load_lock()['files'])} file)")
        sys.exit(1 if problems else 0)
    if not args.confirm:
        sys.exit("Thiếu --confirm: khoá held-out là cam kết không sửa file sau này.")

    lock = load_lock()
    lock.setdefault("files", {})
    for item in args.add:
        name, _, suite = item.partition(":")
        if suite not in SUITE_FILES:
            sys.exit(f"{item}: suite phải là một trong {sorted(SUITE_FILES)}")
        path = HELDOUT_DIR / name
        if not path.is_file():
            sys.exit(f"{path} không tồn tại")
        if name in lock["files"] and not (args.replace and args.reason):
            sys.exit(f"{name} đã khoá; sửa held-out đã khoá cần --replace --reason \"…\" và ghi vào HELDOUT_LOG.md")
        lock["files"][name] = {
            "suite": suite,
            "sha256": file_sha256(path),
            "cases": len(load_cases(path)),
            "author": args.author,
            "locked_at": datetime.now(UTC).isoformat(timespec="seconds"),
            **({"replaced_reason": args.reason} if name in lock["files"] else {}),
        }
    LOCK_PATH.write_text(json.dumps(lock, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    problems = verify_lock()
    print("\n".join(problems) if problems else f"Đã khoá {len(args.add)} file; LOCK.json hợp lệ")


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    main()
