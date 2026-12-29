"""Navigator: phiên tư vấn ẩn danh (token) → gắn vào tài khoản khi người dùng đăng ký/đăng nhập."""

from __future__ import annotations

import hashlib
import hmac
import secrets
from time import monotonic

from ai_core.api import genetics_codes_from_intake, intake_from_profile
from ai_core.config import settings as ai_settings
from ai_core.schemas import ChatTurn, IntakeProfile, NavigatorReply
from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from app.config import settings
from app.core.rate_limit import SlidingWindowLimiter, retry_after_header
from app.models import AuditLog, Consultation, PatientProfile, User
from app.models._common import utcnow
from app.schemas.navigator import ConsultationCreated, ConsultationOut, NavigatorMessageIn
from app.services import agent_service, appointment_service, certainty_scale, record_service
from app.services.record_service import ai_profile

MAX_MESSAGE_CHARS = 4000
TURN_LIMIT_VI = (
    "Cuộc hội thoại đã đạt giới hạn {n} lượt. Vui lòng bắt đầu cuộc hội thoại mới để tiếp tục "
    "(thông tin sàng lọc đã ghi nhận vẫn được giữ trong hồ sơ nếu bạn đã đăng nhập)."
)
create_limiter = SlidingWindowLimiter()


def check_create_rate(key: str) -> None:
    """Chặn tạo hàng loạt phiên (mỗi phiên mở tới NAVIGATOR_MAX_TURNS lượt gọi agent → tốn chi phí LLM)."""
    wait = create_limiter.hit(key, settings.consult_create_limit, settings.consult_create_window_seconds)
    if wait is not None:
        raise HTTPException(
            status.HTTP_429_TOO_MANY_REQUESTS,
            "Bạn đã tạo quá nhiều phiên tư vấn trong thời gian ngắn; vui lòng thử lại sau ít phút.",
            headers=retry_after_header(wait),
        )


def _hash(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def token_matches(c: Consultation, token: str) -> bool:
    return hmac.compare_digest(_hash(token), c.token_hash)


def turn_count(c: Consultation) -> int:
    return sum(1 for m in c.messages or [] if m.get("role") == "user")


def to_out(c: Consultation) -> ConsultationOut:
    turns = turn_count(c)
    return ConsultationOut(
        id=c.id,
        linked=c.patient_id is not None,
        intake=IntakeProfile.model_validate(c.intake or {}),
        messages=[certainty_scale.read(m) for m in c.messages or []],
        last_reply=certainty_scale.read(c.last_reply) if c.last_reply else None,
        turn_count=turns,
        max_turns=settings.navigator_max_turns,
        history_window_turns=ai_settings.navigator_history_window_turns,
        turn_limit_reached=turns >= settings.navigator_max_turns,
        created_at=c.created_at,
        updated_at=c.updated_at,
    )


def create(db: Session, user: User | None) -> ConsultationCreated:
    token = secrets.token_urlsafe(24)
    intake = IntakeProfile()
    patient_id = None
    if user is not None and user.role == "patient":
        patient_id = user.id
        profile = ai_profile(db.get(PatientProfile, user.id))
        if profile:
            intake = intake_from_profile(profile)
    c = Consultation(patient_id=patient_id, token_hash=_hash(token), intake=intake.model_dump(mode="json"), messages=[])
    db.add(c)
    db.flush()
    db.add(AuditLog(actor_id=user.id if user else None, action="consult.create", entity="consultation", entity_id=c.id))
    db.commit()
    db.refresh(c)
    return ConsultationCreated(access_token=token, consultation=to_out(c))


def authorize(db: Session, consult_id: str, token: str | None, user: User | None) -> Consultation:
    c = db.get(Consultation, consult_id)
    if not c:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Không tìm thấy phiên tư vấn")
    if c.patient_id:
        if user is None or user.id != c.patient_id:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "Không tìm thấy phiên tư vấn")
        return c
    if not token or not token_matches(c, token):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Thiếu hoặc sai mã phiên tư vấn")
    return c


def _documents(reply: NavigatorReply) -> list[dict]:
    fields = {"doc_id", "title", "section", "url", "review_status"}
    return [s.model_dump(mode="json", include=fields) | {"cited": True} for s in reply.sources] + [
        s.model_dump(mode="json", include=fields) | {"cited": False} for s in reply.retrieved_sources
    ]


async def post_message(db: Session, c: Consultation, body: NavigatorMessageIn) -> ConsultationOut:
    messages = list(c.messages or [])
    if turn_count(c) >= settings.navigator_max_turns:
        raise HTTPException(status.HTTP_409_CONFLICT, TURN_LIMIT_VI.format(n=settings.navigator_max_turns))
    # Gửi cả phiên (tối đa NAVIGATOR_MAX_TURNS lượt): ai_core giữ nguyên văn các lượt gần nhất, tóm tắt phần cũ.
    history = [ChatTurn(role=m["role"], content=m["content"][:MAX_MESSAGE_CHARS]) for m in messages]
    started = monotonic()
    reply, chosen_model = await agent_service.navigate(
        body.message,
        body.answers,
        IntakeProfile.model_validate(c.intake or {}),
        history,
        model_id=body.model_id,
        certainty_level=body.certainty_level,
        session_id=f"consult-{c.id}",
        user_id=c.patient_id,
    )
    elapsed_ms = round((monotonic() - started) * 1000, 1)
    agent_service.record_run(
        db,
        "navigator",
        trace_id=reply.trace_id,
        events=reply.trace_events,
        started=started,
        patient_id=c.patient_id,
        consultation_id=c.id,
        red_flag=reply.red_flag.detected,
        next_action=reply.next_action.value,
        insufficient_evidence=reply.insufficient_evidence,
    )
    now = utcnow().isoformat()
    user_text = (body.message or "").strip() or f"(Đã trả lời bảng hỏi nhanh: {len(body.answers)} câu)"
    messages += [
        {"role": "user", "content": user_text, "at": now},
        certainty_scale.stamp({
            "role": "assistant",
            "content": reply.reply,
            "at": now,
            "model": chosen_model["label"],
            "latency_ms": elapsed_ms,
            "certainty_level": reply.certainty_level,
            "documents": _documents(reply),
        }),
    ]
    public_reply: NavigatorReply = reply.model_copy(update={"trace_events": []})
    c.messages = messages
    c.intake = reply.intake.model_dump(mode="json")
    c.last_reply = certainty_scale.stamp(public_reply.model_dump(mode="json"))
    c.red_flag = c.red_flag or reply.red_flag.detected
    c.next_action = reply.next_action.value
    record_service.sync_consultation_events(db, c)
    appointment_service.escalate_for_red_flag(db, c)
    db.commit()
    db.refresh(c)
    return to_out(c)


def link(db: Session, c: Consultation, user: User) -> None:
    """Gắn phiên vào tài khoản; điền sẵn hồ sơ khi đủ tuổi + giới; ghi mốc vào hồ sơ xuyên suốt."""
    c.patient_id = user.id
    intake = IntakeProfile.model_validate(c.intake or {})
    if intake.age is not None and intake.gender is not None and not db.get(PatientProfile, user.id):
        lifestyle = {
            k: v
            for k, v in {
                "smoking": intake.smoking,
                "pack_years": intake.pack_years,
                "years_since_quit": intake.years_since_quit,
                "hepatitis_b_or_c": intake.hepatitis_b_or_c,
                "cirrhosis": intake.cirrhosis,
            }.items()
            if v is not None
        }
        db.add(
            PatientProfile(
                user_id=user.id,
                age=intake.age,
                gender=intake.gender.value,
                genetics_history=genetics_codes_from_intake(intake),
                lifestyle=lifestyle,
            )
        )
        record_service.add_event(
            db, user.id, "profile.updated", "Hồ sơ được điền sẵn từ phiên tư vấn.", ref_type="consultation", ref_id=c.id
        )
    record_service.sync_consultation_events(db, c)
    db.add(AuditLog(actor_id=user.id, action="consult.link", entity="consultation", entity_id=c.id))


def claim(db: Session, consult_id: str, token: str | None, user: User) -> ConsultationOut:
    c = db.get(Consultation, consult_id)
    if not c:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Không tìm thấy phiên tư vấn")
    if c.patient_id == user.id:
        return to_out(c)
    if c.patient_id:
        raise HTTPException(status.HTTP_409_CONFLICT, "Phiên tư vấn đã thuộc tài khoản khác")
    if not token or not token_matches(c, token):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Thiếu hoặc sai mã phiên tư vấn")
    link(db, c, user)
    db.commit()
    db.refresh(c)
    return to_out(c)
