from fastapi import APIRouter
from sqlalchemy import text

from app.api.deps import DB
from app.services import llm_health
from app.services.agent_service import agent_name

router = APIRouter()


@router.get("/health")
def health(db: DB) -> dict:
    db.execute(text("SELECT 1"))
    return {"status": "ok", "agent": agent_name(), "db": "ok"}


@router.get("/health/llm")
def health_llm(db: DB) -> dict:
    """O3: trạng thái LLM từ lượt chạy gần đây + lần probe gần nhất. Không bao giờ tự gọi model."""
    return llm_health.health(db)
