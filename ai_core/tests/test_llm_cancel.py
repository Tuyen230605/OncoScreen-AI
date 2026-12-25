"""Huỷ lời gọi LLM khi hết hạn: timeout HTTP = thời gian còn lại, không thử lại trong SDK; tự thử lại khi
provider lỗi nhanh.

Test HTTP dùng server OpenAI-compatible giả chạy local (không ra mạng) và client langchain_openai thật.
"""

from __future__ import annotations

import json
import select
import socket
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any

import pytest
from pydantic import BaseModel

from ai_core import llm
from ai_core.config import settings


class _Ping(BaseModel):
    ok: bool


@pytest.fixture()
def slow_server():
    events: list[str] = []
    delay = 3.0

    class Handler(BaseHTTPRequestHandler):
        def do_POST(self):  # noqa: N802
            self.rfile.read(int(self.headers["Content-Length"]))
            events.append("request")
            # Chờ `delay` giây nhưng theo dõi socket: client đóng kết nối → recv trả b"" → ghi nhận và dừng.
            end = time.monotonic() + delay
            while time.monotonic() < end:
                ready, _, _ = select.select([self.connection], [], [], 0.05)
                if ready and not self.connection.recv(1, socket.MSG_PEEK):
                    events.append("client_gone")
                    return
            body = json.dumps({"id": "x", "object": "chat.completion", "created": 0, "model": "m", "choices": [
                {"index": 0, "finish_reason": "stop",
                 "message": {"role": "assistant", "content": '{"ok": true}'}}]}).encode()
            try:
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)
                self.wfile.flush()
                events.append("completed")
            except OSError:
                events.append("client_gone")

        def log_message(self, *_args):
            pass

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{server.server_port}/v1", events, delay
    server.shutdown()


def test_expired_call_is_cut_at_the_http_layer(monkeypatch, slow_server):
    pytest.importorskip("langchain_openai")
    url, events, delay = slow_server
    monkeypatch.setenv("OPENAI_BASE_URL", url)
    monkeypatch.setattr(settings, "llm_provider", "openai")
    monkeypatch.setattr(settings, "llm_model", "fake-model")
    monkeypatch.setattr(settings, "llm_api_key", "sk-test")
    llm._build_chat_model.cache_clear()
    try:
        start = time.monotonic()
        with pytest.raises(Exception) as info:  # noqa: PT011 — deadline hoặc timeout của HTTP client đều đúng
            llm.invoke_structured(_Ping, [("user", "hi")], time.monotonic() + 1.2)
        assert time.monotonic() - start < 2.5
        assert llm.classify_llm_error(info.value) in {"deadline", "timeout"}
        time.sleep(delay + 0.8)  # chờ server thử trả lời
        assert events.count("request") == 1  # không thử lại
        assert events == ["request", "client_gone"]  # client tự đóng kết nối: request không chạy nốt ở nền
    finally:
        llm._build_chat_model.cache_clear()


def test_client_for_remaining_time_has_short_timeout_and_no_sdk_retries(monkeypatch):
    pytest.importorskip("langchain_openai")
    monkeypatch.setattr(settings, "llm_provider", "openai")
    monkeypatch.setattr(settings, "llm_model", "fake-model")
    monkeypatch.setattr(settings, "llm_api_key", "sk-test")
    llm._build_chat_model.cache_clear()
    try:
        default = llm.get_chat_model()
        short = llm.for_remaining_time(default, 2.3)
        assert short is not default and short.request_timeout == 3.0 and short.max_retries == 0
        assert llm.for_remaining_time(default, 99).request_timeout == llm.LLM_TIMEOUT_SECONDS
        fake = object()
        assert llm.for_remaining_time(fake, 2.0) is fake  # model giả/tuỳ biến: giữ nguyên
    finally:
        llm._build_chat_model.cache_clear()


class _Flaky:
    """Model giả: các lần gọi lần lượt ném `errors` rồi trả kết quả."""

    def __init__(self, errors: list[Exception]) -> None:
        self.errors, self.calls = list(errors), 0

    def with_structured_output(self, schema: type, include_raw: bool = False) -> Any:
        model = self

        class _B:
            def invoke(self, _messages: Any) -> Any:
                model.calls += 1
                if model.errors:
                    raise model.errors.pop(0)
                return {"raw": None, "parsed": schema(ok=True), "parsing_error": None}

        return _B()


def test_retries_once_after_fast_provider_failure(monkeypatch):
    flaky = _Flaky([ConnectionError("reset")])
    monkeypatch.setattr(llm, "get_chat_model", lambda: flaky)
    assert llm.invoke_structured(_Ping, [("user", "hi")], llm.turn_deadline()).ok
    assert flaky.calls == 2


def _rate_limited() -> Exception:
    exc = RuntimeError("429")
    exc.status_code = 429  # type: ignore[attr-defined]
    return exc


@pytest.mark.parametrize("error", [_rate_limited(), ValueError("bad json")])
def test_no_retry_on_rate_limit_or_schema_error(monkeypatch, error):
    flaky = _Flaky([error])
    monkeypatch.setattr(llm, "get_chat_model", lambda: flaky)
    with pytest.raises(type(error)):
        llm.invoke_structured(_Ping, [("user", "hi")], llm.turn_deadline())
    assert flaky.calls == 1


def test_no_retry_when_too_little_time_left(monkeypatch):
    flaky = _Flaky([ConnectionError("reset")])
    monkeypatch.setattr(llm, "get_chat_model", lambda: flaky)
    with pytest.raises(ConnectionError):
        llm.invoke_structured(_Ping, [("user", "hi")], time.monotonic() + llm.MIN_CALL_SECONDS + 0.5)
    assert flaky.calls == 1
