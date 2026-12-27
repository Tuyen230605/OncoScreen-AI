"""Engine + session factory. SQLite → create_all lúc startup; Postgres → Alembic."""

from __future__ import annotations

from collections.abc import Generator

from sqlalchemy import create_engine
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from app.config import settings

connect_args = {"check_same_thread": False} if settings.is_sqlite else {}
engine = create_engine(settings.database_url, connect_args=connect_args, future=True)
SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)


class Base(DeclarativeBase):
    pass


def get_db() -> Generator[Session, None, None]:
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def init_db() -> None:
    """Chỉ dùng cho SQLite/dev/test. Postgres dùng `alembic upgrade head`."""
    import app.models  # noqa: F401 — đăng ký models

    Base.metadata.create_all(bind=engine)
    if settings.is_sqlite:
        _add_missing_nullable_columns()


def _add_missing_nullable_columns() -> None:
    """DB SQLite dev đã có từ trước: create_all không thêm cột mới → thêm cột nullable còn thiếu.

    Chỉ THÊM (không đổi/xoá); cột NOT NULL bỏ qua — cần xoá file DB dev. Postgres vẫn đi qua Alembic.
    """
    from sqlalchemy import inspect, text

    inspector = inspect(engine)
    with engine.begin() as conn:
        for table in Base.metadata.sorted_tables:
            if not inspector.has_table(table.name):
                continue
            existing = {c["name"] for c in inspector.get_columns(table.name)}
            for column in table.columns:
                if column.name in existing or not column.nullable:
                    continue
                ddl = column.type.compile(dialect=engine.dialect)
                conn.execute(text(f'ALTER TABLE "{table.name}" ADD COLUMN "{column.name}" {ddl}'))
