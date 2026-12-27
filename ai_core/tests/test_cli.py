"""CLI phải in được tiếng Việt kể cả khi console không phải UTF-8 (Windows cp1252)."""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

AI_CORE_DIR = Path(__file__).resolve().parents[1]


def _run_cli(*args: str) -> subprocess.CompletedProcess[bytes]:
    env = {
        **os.environ,
        "PYTHONIOENCODING": "cp1252",
        "LLM_API_KEY": "",
        "USE_MOCK_AGENT": "true",
        "LANGFUSE_ENABLED": "false",
    }
    env.pop("PYTHONUTF8", None)
    return subprocess.run(
        [sys.executable, "-m", "ai_core.cli", *args],
        cwd=AI_CORE_DIR,
        env=env,
        capture_output=True,
        timeout=120,
        check=False,
    )


def test_demo_prints_vietnamese_on_non_utf8_console() -> None:
    proc = _run_cli("demo", "--case", "breast")
    assert proc.returncode == 0, proc.stderr.decode("utf-8", "replace")
    out = proc.stdout.decode("utf-8")
    assert "=== Navigator ===" in out
    assert "tầm soát" in out


def test_eval_runs_on_non_utf8_console() -> None:
    proc = _run_cli("eval")
    assert proc.returncode == 0, proc.stderr.decode("utf-8", "replace")
    assert proc.stdout.decode("utf-8").strip()


def test_trace_question_writes_node_inputs_and_outputs(tmp_path) -> None:
    path = tmp_path / "traces" / "question.json"
    question = "tôi 20 tuổi hay uống rượu bia thì nên tầm soát thế nào"
    proc = _run_cli("trace-question", question, "--out", str(path))
    assert proc.returncode == 0, proc.stderr.decode("utf-8", "replace")
    trace = json.loads(path.read_text(encoding="utf-8"))
    assert trace["nodes"][0]["input"]["message"] == question
    assert trace["nodes"][1]["output"]["intake"]["age"] == 20
    assert trace["nodes"][-1]["output"]["next_action"] == "continue_chat"
