from fastapi import APIRouter, HTTPException, Request, status

from app.api.deps import DB, CurrentUser
from app.config import settings
from app.core.rate_limit import SlidingWindowLimiter, retry_after_header
from app.models import AuditLog, Consultation
from app.schemas.auth import LoginIn, RegisterIn, TokenOut, UserOut
from app.services import auth_service, navigator_service, record_service

router = APIRouter()
# Đếm lần đăng nhập sai theo (IP, email). Lượt đúng không bị tính → người dùng thật không bị khoá vì gõ đúng.
login_fail_limiter = SlidingWindowLimiter()


@router.post("/register", response_model=UserOut, status_code=status.HTTP_201_CREATED)
def register(body: RegisterIn, db: DB):
    if body.role != "patient":
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Tài khoản bác sĩ do quản trị viên cấp")
    if auth_service.get_by_email(db, body.email):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Email đã tồn tại")
    consult = None
    if body.consultation_id:
        consult = db.get(Consultation, body.consultation_id)
        token_ok = (
            consult is not None
            and body.consultation_token is not None
            and navigator_service.token_matches(consult, body.consultation_token)
        )
        if not token_ok or consult.patient_id is not None:
            raise HTTPException(status.HTTP_400_BAD_REQUEST, "Phiên tư vấn không hợp lệ hoặc đã được gắn tài khoản")
    user = auth_service.create_user(db, body, commit=False)
    record_service.add_event(
        db,
        user.id,
        "account.created",
        "Tạo tài khoản bệnh nhân" + (" từ phiên tư vấn." if consult else "."),
        actor_id=user.id,
    )
    if consult:
        navigator_service.link(db, consult, user)
    db.add(AuditLog(actor_id=user.id, action="account.register", entity="user", entity_id=user.id))
    db.commit()
    db.refresh(user)
    return user


@router.post("/login", response_model=TokenOut)
def login(body: LoginIn, request: Request, db: DB):
    key = f"{request.client.host if request.client else 'unknown'}|{body.email.lower()}"
    limit, window = settings.login_fail_limit, settings.login_fail_window_seconds
    if limit > 0 and login_fail_limiter.blocked(key, limit, window):
        raise HTTPException(
            status.HTTP_429_TOO_MANY_REQUESTS,
            "Đăng nhập sai quá nhiều lần; vui lòng thử lại sau ít phút.",
            headers=retry_after_header(login_fail_limiter.wait(key, window)),
        )
    user = auth_service.authenticate(db, body.email, body.password)
    if not user:
        login_fail_limiter.hit(key, limit, window)
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Sai email hoặc mật khẩu")
    return TokenOut(access_token=auth_service.issue_token(user), user=UserOut.model_validate(user))


@router.get("/me", response_model=UserOut)
def me(user: CurrentUser):
    return user
