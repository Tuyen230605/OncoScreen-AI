from tests.conftest import API, register_and_login, say, start_consultation


def test_anonymous_consultation_requires_token(client):
    cid, headers = start_consultation(client)
    assert client.get(f"{API}/navigator/consultations/{cid}").status_code == 401
    assert client.get(f"{API}/navigator/consultations/{cid}", headers={"X-Consult-Token": "wrong"}).status_code == 401
    assert client.get(f"{API}/navigator/consultations/{cid}", headers=headers).json()["linked"] is False


def test_navigator_suggests_booking_with_sources(client):
    cid, headers = start_consultation(client)
    body = say(client, cid, headers, "Tôi là nữ 45 tuổi, mẹ tôi bị ung thư vú. Tôi nên tầm soát gì?")
    reply = body["last_reply"]
    assert reply["next_action"] == "suggest_booking"
    assert {s["cancer_type"] for s in reply["suggestions"]} == {"breast", "cervical", "colorectal"}
    assert all(s["sources"] for s in reply["suggestions"])
    assert reply["trace_events"] == []  # trace không lộ ra API công khai
    assert [m["role"] for m in body["messages"]] == ["user", "assistant"]


def test_red_flag_routes_to_urgent_care_and_persists(client):
    cid, headers = start_consultation(client)
    first = say(client, cid, headers, "Em sờ thấy một khối cứng ở vú")["last_reply"]
    assert first["red_flag"]["detected"] and first["next_action"] == "urgent_care"
    assert first["suggestions"] == [] and first["booking_hint"]["priority"] == "urgent"
    again = say(client, cid, headers, "Em 38 tuổi, nữ")["last_reply"]
    assert again["next_action"] == "urgent_care"


def test_quick_form_answers(client):
    cid, headers = start_consultation(client)
    questions = client.get(f"{API}/navigator/questionnaire").json()["questions"]
    assert questions[0]["id"] == "age"
    answers = [
        {"question_id": "age", "value": 55},
        {"question_id": "gender", "value": "Nam"},
        {"question_id": "smoking", "value": True},
        {"question_id": "pack_years", "value": 30},
    ]
    reply = say(client, cid, headers, answers=answers)["last_reply"]
    assert "lung" in {s["cancer_type"] for s in reply["suggestions"]}
    assert "lung_screening" in reply["booking_hint"]["service_codes"]


def test_empty_message_is_rejected(client):
    cid, headers = start_consultation(client)
    r = client.post(f"{API}/navigator/consultations/{cid}/messages", json={"message": "  "}, headers=headers)
    assert r.status_code == 422


def test_register_with_consultation_links_and_prefills_profile(client):
    cid, headers = start_consultation(client)
    say(client, cid, headers, "Tôi là nữ 45 tuổi, mẹ tôi bị ung thư vú")
    token = headers["X-Consult-Token"]
    auth = register_and_login(client, "lan@test.vn", consultation_id=cid, consultation_token=token)
    profile = client.get(f"{API}/patients/me/profile", headers=auth).json()
    assert profile["age"] == 45 and profile["gender"] == "female"
    assert profile["genetics_history"] == ["breast_cancer_family"]
    record = client.get(f"{API}/patients/me/record", headers=auth).json()
    assert {"account.created", "consult.summary", "profile.updated"} <= {e["kind"] for e in record["timeline"]}
    assert record["consultations"][0]["linked"] is True
    # Phiên đã gắn: token cũ không còn đủ, chỉ chủ tài khoản đọc được
    assert client.get(f"{API}/navigator/consultations/{cid}", headers={"X-Consult-Token": token}).status_code == 404
    assert client.get(f"{API}/navigator/consultations/{cid}", headers=auth).status_code == 200
    # Không gắn được lần hai
    r = client.post(
        f"{API}/auth/register",
        json={
            "email": "x@test.vn",
            "password": "123456",
            "full_name": "X",
            "role": "patient",
            "consultation_id": cid,
            "consultation_token": token,
        },
    )
    assert r.status_code == 400


def test_existing_user_claims_consultation(client):
    auth = register_and_login(client, "hung@test.vn")
    cid, headers = start_consultation(client)
    say(client, cid, headers, "Đi ngoài ra máu mấy tuần nay")
    r = client.post(
        f"{API}/navigator/consultations/{cid}/claim", headers={**auth, "X-Consult-Token": headers["X-Consult-Token"]}
    )
    assert r.status_code == 200 and r.json()["linked"]
    kinds = {e["kind"] for e in client.get(f"{API}/patients/me/record", headers=auth).json()["timeline"]}
    assert "red_flag.detected" in kinds


def test_logged_in_patient_consultation_is_linked_immediately(client):
    auth = register_and_login(client, "minh@test.vn")
    cid, _ = start_consultation(client, auth)
    body = say(client, cid, auth, "Tầm soát ung thư là gì?")
    assert body["linked"] is True


def test_negative_or_non_finite_number_answers_are_rejected(client):
    cid, headers = start_consultation(client)
    url = f"{API}/navigator/consultations/{cid}/messages"
    for value in (-3, "-1,5", "nan", "inf"):
        r = client.post(url, json={"answers": [{"question_id": "pack_years", "value": value}]}, headers=headers)
        assert r.status_code == 422, value
    assert client.post(url, json={"answers": [{"question_id": "age", "value": -1}]}, headers=headers).status_code == 422
    ok = say(client, cid, headers, answers=[{"question_id": "pack_years", "value": "không rõ"}])
    assert ok["intake"]["pack_years"] is None


def test_agent_error_detail_is_not_leaked(client, monkeypatch):
    from ai_core.api import AgentError

    from app.services import agent_service

    class Broken:
        name = "mock"

        def navigate(self, **_):
            raise AgentError("validation error for IntakeProfile input_value=-3.0")

    monkeypatch.setattr(agent_service, "_agent", lambda: Broken())
    cid, headers = start_consultation(client)
    r = client.post(f"{API}/navigator/consultations/{cid}/messages", json={"message": "xin chào"}, headers=headers)
    assert r.status_code == 502
    assert "IntakeProfile" not in r.json()["detail"] and "input_value" not in r.json()["detail"]


def test_certainty_levels_legend(client, monkeypatch):
    from app.config import settings

    monkeypatch.setattr(settings, "navigator_min_certainty_level", 3)
    body = client.get(f"{API}/navigator/certainty-levels").json()
    assert body["default_level"] == 3 and body["min_level"] == 3
    assert [lv["level"] for lv in body["levels"]] == [1, 2, 3]
    assert [lv["guardrails"] for lv in body["levels"]] == [False, False, True]
    assert all(lv["llm_receives"] for lv in body["levels"]) and body["guardrails"]


def test_certainty_level_is_applied_and_recorded(client, monkeypatch):
    from app.config import settings

    monkeypatch.setattr(settings, "navigator_min_certainty_level", 1)
    cid, headers = start_consultation(client)
    r = client.post(
        f"{API}/navigator/consultations/{cid}/messages",
        json={"message": "Tôi nữ 45 tuổi nên tầm soát gì?", "certainty_level": 1},
        headers=headers,
    )
    assert r.status_code == 200
    body = r.json()
    assert body["last_reply"]["certainty_level"] == 1
    assert body["last_reply"]["suggestions"] == []  # mức 1: luật không tham gia
    assert body["messages"][-1]["certainty_level"] == 1
    # mặc định vẫn là mức 3 (đầy đủ guardrail)
    assert say(client, cid, headers, "Tôi nữ 45 tuổi nên tầm soát gì?")["last_reply"]["certainty_level"] == 3


def test_min_certainty_level_can_lock_unguarded_levels(client, monkeypatch):
    from app.config import settings

    monkeypatch.setattr(settings, "navigator_min_certainty_level", 3)
    cid, headers = start_consultation(client)
    r = client.post(
        f"{API}/navigator/consultations/{cid}/messages", json={"message": "Xin chào", "certainty_level": 2},
        headers=headers,
    )
    assert r.status_code == 400


def test_level_outside_scale_is_rejected(client):
    cid, headers = start_consultation(client)
    for level in (0, 4, 5):
        r = client.post(f"{API}/navigator/consultations/{cid}/messages",
                        json={"message": "Xin chào", "certainty_level": level}, headers=headers)
        assert r.status_code == 422


def test_min_level_from_old_scale_env_stays_locked():
    from app.config import Settings

    assert Settings(navigator_min_certainty_level=5).navigator_min_certainty_level == 3
    assert Settings(navigator_min_certainty_level=0).navigator_min_certainty_level == 1


def test_consultation_saved_on_old_scale_is_converted_when_read(client):
    """Mức 3 cũ (không guardrail) không được hiện thành mức 3 mới (đầy đủ); mức 5 cũ không làm hỏng việc đọc phiên."""
    from app.database import SessionLocal
    from app.models import Consultation

    cid, headers = start_consultation(client)
    say(client, cid, headers, "Tôi nữ 45 tuổi nên tầm soát gì?")
    url = f"{API}/navigator/consultations/{cid}"
    for old, new in {0: 1, 1: 2, 2: 2, 3: 2, 4: 2, 5: 3}.items():
        with SessionLocal() as db:
            c = db.get(Consultation, cid)
            c.last_reply = {k: v for k, v in c.last_reply.items() if k != "certainty_scale"} | {"certainty_level": old}
            c.messages = [c.messages[0], {k: v for k, v in c.messages[1].items() if k != "certainty_scale"}
                          | {"certainty_level": old}]
            db.commit()
        body = client.get(url, headers=headers).json()
        assert body["last_reply"]["certainty_level"] == new
        assert body["messages"][1]["certainty_level"] == new
    # lượt mới lưu theo thang mới, lượt cũ vẫn được quy đổi
    body = say(client, cid, headers, "Bao lâu một lần?")
    assert [m["certainty_level"] for m in body["messages"] if m["role"] == "assistant"] == [3, 3]


def test_turn_limit_closes_conversation_and_sends_full_history(client, monkeypatch):
    from app.config import settings
    from app.services import agent_service

    monkeypatch.setattr(settings, "navigator_max_turns", 3)
    seen: list[int] = []
    real = agent_service.navigate

    async def spy(message, answers, intake, history, **kw):
        seen.append(len(history))
        return await real(message, answers, intake, history, **kw)

    monkeypatch.setattr(agent_service, "navigate", spy)
    cid, headers = start_consultation(client)
    first = say(client, cid, headers, "Xin chào")
    assert (first["turn_count"], first["max_turns"], first["turn_limit_reached"]) == (1, 3, False)
    assert first["history_window_turns"] == 8
    say(client, cid, headers, "Tôi nữ 45 tuổi")
    last = say(client, cid, headers, "Nên tầm soát gì?")
    assert last["turn_count"] == 3 and last["turn_limit_reached"] is True
    assert seen == [0, 2, 4]  # cả phiên được gửi xuống; ai_core tự cắt cửa sổ và tóm tắt phần cũ
    r = client.post(f"{API}/navigator/consultations/{cid}/messages", json={"message": "Thêm câu nữa"}, headers=headers)
    assert r.status_code == 409 and "3 lượt" in r.json()["detail"] and "cuộc hội thoại mới" in r.json()["detail"]
    after = client.get(f"{API}/navigator/consultations/{cid}", headers=headers).json()
    assert after["turn_count"] == 3 and after["turn_limit_reached"] is True
    new_cid, new_headers = start_consultation(client)  # cuộc hội thoại mới dùng được ngay
    assert say(client, new_cid, new_headers, "Xin chào")["turn_count"] == 1


def test_every_assistant_message_keeps_its_own_documents(client):
    cid, headers = start_consultation(client)
    say(client, cid, headers, "Tôi là nữ 45 tuổi, mẹ tôi bị ung thư vú")
    say(client, cid, headers, "Tôi bị đau bụng nên khám khoa nào")
    messages = client.get(f"{API}/navigator/consultations/{cid}", headers=headers).json()["messages"]
    assert messages[0]["documents"] is None  # tin nhắn của người dùng
    assert any(d["cited"] for d in messages[1]["documents"]) and all(d["title"] for d in messages[1]["documents"])
    assert "excerpt" not in messages[1]["documents"][0]
    assert messages[3]["documents"] == []  # trả lời theo bảng dẫn đường, không dùng tài liệu
