"""D1 — sinh báo cáo chất lượng kho guideline.

    python ai_core/scripts/data_quality_report.py                  # ghi docs/reports/data_quality.md
    python ai_core/scripts/data_quality_report.py --check          # thêm: thoát mã 1 nếu có lỗi (dùng trong CI)
    python ai_core/scripts/data_quality_report.py --json out.json  # thêm bản JSON
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import date
from pathlib import Path

from ai_core.data_quality import build_report, render_markdown, report_json
from ai_core.versions import corpus_version

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_OUT = ROOT / "docs" / "reports" / "data_quality.md"

if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")  # type: ignore[attr-defined]
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT)
    parser.add_argument("--json", type=Path, default=None)
    parser.add_argument("--check", action="store_true", help="thoát mã 1 nếu có phát hiện mức lỗi")
    parser.add_argument("--no-retrieval", action="store_true", help="bỏ bước chạy truy xuất trên bộ eval")
    args = parser.parse_args()

    today = date.today()
    report = build_report(today=today, run_retrieval=not args.no_retrieval)
    header = f"Ngày sinh: {today.isoformat()} · corpus_version={corpus_version()}"
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(render_markdown(report, header), encoding="utf-8", newline="\n")
    if args.json:
        args.json.write_text(json.dumps(report_json(report), ensure_ascii=False, indent=2), encoding="utf-8")
    print(
        f"{report.docs} tài liệu, {report.chunks} chunk: {report.count('error')} lỗi, "
        f"{report.count('warning')} cảnh báo → {args.out}"
    )
    for f in report.findings:
        if f.severity == "error":
            print(f"  LỖI [{f.check}] {f.doc_id}: {f.message}")
    if args.check and report.count("error"):
        sys.exit(1)
