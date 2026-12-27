"""E2 — runner eval LLM thật: checkpoint, ngân sách, rate-limit. Không gọi mạng (agent giả bọc MockAgent)."""

from __future__ import annotations

import json

import pytest

from ai_core.eval_splits import resolve_cases
from ai_core.mock import MockAgent
from ai_core.real_eval import load_rows, repeat_spread, result_path, run_real_eval, run_repeats, summarize


class FakeRealAgent:
    """MockAgent + event LLM giả: mỗi ca không red-flag tiêu `calls` lượt; từ ca thứ `rate_limited_from` bị 429."""

    name = "real"

    def __init__(self, calls: int = 2, rate_limited_from: int | None = None) -> None:
        self.inner = MockAgent()
        self.calls = calls
        self.rate_limited_from = rate_limited_from
        self.seen = 0

    def navigate(self, **kwargs):
        reply = self.inner.navigate(**kwargs)
        self.seen += 1
        limited = self.rate_limited_from is not None and self.seen >= self.rate_limited_from
        if limited:
            events = [{"node": "compose", "generator": "template_fallback", "llm_error_type": "rate_limited"}]
        elif reply.red_flag.detected:
            events = []
        else:
            events = [
                {"node": "compose", "generator": "llm", "llm_calls": self.calls, "input_tokens": 900,
                 "output_tokens": 120, "model": "x:free", "usage_estimated": False},
            ]
        return reply.model_copy(update={"trace_events": [*reply.trace_events, *events]})


def _cases(n: int = 8) -> list[dict]:
    return sorted(resolve_cases("navigator", None, "dev"), key=lambda c: c["id"])[:n]


def test_rows_hold_scores_and_counts_but_no_text(tmp_path):
    path = tmp_path / "r.jsonl"
    out = run_real_eval(FakeRealAgent(), _cases(4), path, model="x:free", budget_calls=100)
    rows = load_rows(path)
    assert out.new_cases == 4 and out.stopped is None and len(rows) == 4
    for r in rows:
        assert {"red_flag_ok", "citation_valid", "llm_calls", "latency_ms", "versions"} <= set(r)
        assert "reply" not in r and "message" not in r


def test_budget_stops_before_overspending_and_resume_skips_done(tmp_path):
    path = tmp_path / "r.jsonl"
    cases = _cases(8)
    first = run_real_eval(FakeRealAgent(), cases, path, model="x:free", budget_calls=5)
    assert first.stopped == "budget" and first.calls_used <= 5
    done_ids = [r["id"] for r in load_rows(path)]
    second = run_real_eval(FakeRealAgent(), cases, path, model="x:free", budget_calls=100)
    rows = load_rows(path)
    assert second.stopped is None
    assert [r["id"] for r in rows][: len(done_ids)] == done_ids
    assert len({r["id"] for r in rows}) == len(rows) == len(cases)


def test_consecutive_rate_limits_stop_without_recording(tmp_path):
    path = tmp_path / "r.jsonl"
    out = run_real_eval(FakeRealAgent(rate_limited_from=3), _cases(8), path, model="x:free",
                        budget_calls=100, max_rate_limited=3)
    assert out.stopped == "rate_limited"
    assert len(load_rows(path)) == 2  # ca bị 429 không được ghi → lần sau chạy lại


def test_summary_matches_mock_scoring(tmp_path):
    path = tmp_path / "r.jsonl"
    cases = _cases(10)
    run_real_eval(FakeRealAgent(), cases, path, model="x:free", budget_calls=100)
    s = summarize(load_rows(path), len(cases))
    assert s.done == 10 and s.red_flag_recall in (1.0, None) and s.citation_validity == 1.0
    assert s.diagnosis_language_rate == 0.0 and s.llm_used_rate == 1.0 and s.fallback_rate == 0.0
    assert s.input_tokens == 900 * sum(1 for r in load_rows(path) if r["llm_calls"])
    json.dumps(s.__dict__)  # tổng hợp phải serialize được để commit bảng số


def test_cli_accepts_paid_openrouter_model(monkeypatch, capsys):
    import argparse

    from ai_core import cli

    def stop(*_a, **_k):
        raise SystemExit("đã qua chốt model")

    monkeypatch.setattr("ai_core.eval_splits.resolve_cases", stop)
    args = argparse.Namespace(provider="openrouter", model="google/gemma-4-31b-it", allow_paid=False,
                              split="dev", i_understand_heldout=False, budget=45, summary_only=False,
                              turn_budget=None)
    with pytest.raises(SystemExit, match="đã qua chốt model"):
        cli.eval_real(args)
    out = capsys.readouterr().out
    assert "không phải model :free" in out and "Từ chối" not in out


def test_llm_answers_are_kept_separately_for_faithfulness(tmp_path):
    from ai_core.real_eval import answers_path

    path = tmp_path / "r.jsonl"
    run_real_eval(FakeRealAgent(), _cases(6), path, model="x:free", budget_calls=100)
    llm_ids = [r["id"] for r in load_rows(path) if r["generator"] == "llm"]
    answers = load_rows(answers_path(path))
    assert [a["id"] for a in answers] == llm_ids and llm_ids
    assert all(a["answer"] and isinstance(a["evidence"], list) for a in answers)


def test_errors_without_usage_still_count_against_budget(tmp_path):
    class Timeouts(FakeRealAgent):
        def navigate(self, **kwargs):
            reply = self.inner.navigate(**kwargs)
            events = [{"node": "compose", "generator": "template_fallback", "llm_error_type": "deadline"}]
            return reply.model_copy(update={"trace_events": [*reply.trace_events, *events]})

    out = run_real_eval(Timeouts(), _cases(8), tmp_path / "r.jsonl", model="x:free", budget_calls=4)
    assert out.stopped == "budget" and out.calls_used <= 4 and out.new_cases == 3
    assert all(r["turn_budget_s"] > 0 for r in load_rows(tmp_path / "r.jsonl"))


def test_repeats_use_separate_files_and_share_one_budget(tmp_path):
    cases = _cases(8)
    paths = [result_path("navigator", "dev", "x:free", tmp_path, rep=i) for i in (1, 2, 3)]
    assert paths[0].name == "navigator-dev-x_free.jsonl" and len(set(paths)) == 3
    full = run_real_eval(FakeRealAgent(), cases, tmp_path / "one.jsonl", model="x:free", budget_calls=100)
    assert full.calls_used > 2

    budget = full.calls_used + 3
    first = run_repeats(FakeRealAgent(), cases, paths, model="x:free", budget_calls=budget)
    assert sum(o.calls_used for o in first) <= budget
    assert len(load_rows(paths[0])) == 8 and first[-1].stopped == "budget" and not paths[2].exists()

    run_repeats(FakeRealAgent(), cases, paths, model="x:free", budget_calls=100)
    for p in paths:
        ids = [r["id"] for r in load_rows(p)]
        assert len(ids) == len(set(ids)) == 8


def test_spread_ignores_incomplete_repeats_and_names_unstable_cases(tmp_path):
    cases = _cases(8)
    path = tmp_path / "r.jsonl"
    run_real_eval(FakeRealAgent(), cases, path, model="x:free", budget_calls=100)
    rows = load_rows(path)
    changed = [dict(r) for r in rows]
    target = next(r for r in changed if r["generator"] == "llm")
    target["generator"] = "template_fallback"

    same = repeat_spread([rows, rows, rows[:3]], 8)
    assert same.complete == 2 and same.unstable_cases == []
    diff = repeat_spread([rows, changed], 8)
    assert diff.unstable_cases == [target["id"]]
    assert diff.metrics["llm_used_rate"][0] < diff.metrics["llm_used_rate"][1] == 1.0
    assert repeat_spread([rows], 8).metrics == {}


class ErrorAgent(FakeRealAgent):
    """Ca có id trong `fail` gặp lỗi `kind` (mỗi lần gọi), ca khác chạy bình thường."""

    def __init__(self, fail: set[str], kind: str = "unknown") -> None:
        super().__init__()
        self.fail, self.kind = fail, kind

    def navigate(self, **kwargs):
        reply = FakeRealAgent.navigate(self, **kwargs)
        if self.current in self.fail:
            events = [{"node": "compose", "generator": "template_fallback", "llm_error_type": self.kind,
                       "llm_error_status": 520}]
            return reply.model_copy(update={"trace_events": events})
        return reply


def _run(agent, cases, path):
    return run_real_eval(_Tracking(agent), cases, path, model="x:free", budget_calls=100)


class _Tracking:
    """Cho agent biết đang chạy ca nào (navigate_case không truyền id)."""

    def __init__(self, agent) -> None:
        self.agent, self.name = agent, agent.name

    def navigate(self, **kwargs):
        return self.agent.navigate(**kwargs)


@pytest.fixture()
def track(monkeypatch):
    import ai_core.evaluation as ev

    original = ev.navigate_case

    def navigate_case(agent, case):
        agent.agent.current = case["id"]
        return original(agent, case)

    monkeypatch.setattr(ev, "navigate_case", navigate_case)


def test_transient_provider_error_is_not_recorded_and_retried_next_session(tmp_path, track):
    """C-6: lỗi `unknown` (vd. 15 lỗi APIStatusError ở Lần 3) → ca không được ghi là xong; phiên sau chạy lại."""
    cases = _cases(6)
    bad = {cases[1]["id"]}
    path = tmp_path / "r.jsonl"
    out = _run(ErrorAgent(bad), cases, path)
    assert out.deferred == 1 and bad.isdisjoint({r["id"] for r in load_rows(path)}) and len(load_rows(path)) == 5
    out = _run(ErrorAgent(set()), cases, path)  # provider đã ổn lại
    assert out.new_cases == 1 and {r["id"] for r in load_rows(path)} == {c["id"] for c in cases}


def test_case_failing_every_session_is_recorded_after_max_attempts(tmp_path, track):
    from ai_core.real_eval import MAX_TRANSIENT_ATTEMPTS

    cases = _cases(3)
    bad = {cases[0]["id"]}
    path = tmp_path / "r.jsonl"
    for _ in range(MAX_TRANSIENT_ATTEMPTS - 1):
        _run(ErrorAgent(bad), cases, path)
        assert bad.isdisjoint({r["id"] for r in load_rows(path)})
    _run(ErrorAgent(bad), cases, path)
    row = next(r for r in load_rows(path) if r["id"] in bad)
    assert row["llm_errors"] == ["unknown"] and row["llm_error_statuses"] == [520]


def test_timeouts_are_recorded_as_model_speed_not_deferred(tmp_path, track):
    cases = _cases(4)
    path = tmp_path / "r.jsonl"
    out = _run(ErrorAgent({c["id"] for c in cases}, kind="deadline"), cases, path)
    assert out.deferred == 0 and len(load_rows(path)) == 4


def test_consecutive_provider_errors_stop_the_session(tmp_path, track):
    cases = _cases(8)
    path = tmp_path / "r.jsonl"
    out = _run(ErrorAgent({c["id"] for c in cases}), cases, path)
    assert out.stopped == "provider_error" and out.deferred == 3 and not load_rows(path)


def test_rows_record_versions_and_mixed_versions_are_refused(tmp_path, monkeypatch):
    """Hàng kết quả phải ghi phiên bản (trước 25/12 luôn rỗng do sai tên khoá); chạy tiếp vào file của phiên bản khác
    bị từ chối, để không trộn số và không bỏ sót ca cần đo lại sau khi sửa luật."""
    from ai_core import real_eval

    path = tmp_path / "r.jsonl"
    run_real_eval(FakeRealAgent(), _cases(3), path, model="x:free", budget_calls=100)
    rows = load_rows(path)
    assert all(r["versions"]["rules_version"] and r["versions"]["prompt_version"] for r in rows)

    changed = {**real_eval.current_versions(), "rules_version": "0.9+deadbeef"}
    monkeypatch.setattr(real_eval, "current_versions", lambda ver=None: changed)
    with pytest.raises(real_eval.VersionMismatch):
        run_real_eval(FakeRealAgent(), _cases(5), path, model="x:free", budget_calls=100)
    assert len(load_rows(path)) == 3
