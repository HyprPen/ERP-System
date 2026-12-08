from __future__ import annotations

import json
from contextlib import contextmanager
from typing import TYPE_CHECKING, Generator

from sqlalchemy import create_engine, event, text
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from app.core.config import settings

if TYPE_CHECKING:
    from app.core.security import CurrentUser


class Base(DeclarativeBase):
    pass


engine = create_engine(
    settings.DATABASE_URL,
    pool_pre_ping=True,
    pool_size=10,
    max_overflow=20,
    pool_recycle=1800,
    future=True,
)


def _reset_pg_session_state(dbapi_connection) -> None:
    """Ensure pooled DB connections never leak role, JWT claims, or revision GUCs."""
    try:
        if not getattr(dbapi_connection, "autocommit", False):
            dbapi_connection.rollback()
        with dbapi_connection.cursor() as cur:
            cur.execute("RESET ROLE")
            cur.execute("RESET request.jwt.claims")
            cur.execute("RESET app.allow_published_revision")
        if not getattr(dbapi_connection, "autocommit", False):
            dbapi_connection.commit()
    except Exception:
        try:
            dbapi_connection.rollback()
        except Exception:
            pass


@event.listens_for(engine, "reset")
def _on_pool_reset(dbapi_connection, connection_record, reset_state) -> None:
    _reset_pg_session_state(dbapi_connection)


@event.listens_for(engine, "checkout")
def _on_pool_checkout(dbapi_connection, connection_record, connection_proxy) -> None:
    _reset_pg_session_state(dbapi_connection)


@event.listens_for(engine, "checkin")
def _on_pool_checkin(dbapi_connection, connection_record) -> None:
    _reset_pg_session_state(dbapi_connection)


SessionLocal = sessionmaker(
    bind=engine,
    autocommit=False,
    autoflush=False,
    expire_on_commit=False,
    class_=Session,
)


def _bind_rls_context(session: Session, role_name: str, claims: dict | None = None) -> None:
    claims_json = json.dumps(claims) if claims is not None else ""

    @event.listens_for(session, "after_begin")
    def _apply_role_and_claims(sess, transaction, connection) -> None:
        if getattr(transaction, "nested", False):
            return
        connection.execute(text(f"SET LOCAL ROLE {role_name}"))
        connection.execute(
            text("SELECT set_config('request.jwt.claims', :claims, true)"),
            {"claims": claims_json},
        )


@contextmanager
def session_as_authenticated(claims: dict) -> Generator[Session, None, None]:
    db = SessionLocal()
    _bind_rls_context(db, "authenticated", claims)
    try:
        db.connection()
        yield db
        db.commit()
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


@contextmanager
def session_as_anon() -> Generator[Session, None, None]:
    db = SessionLocal()
    _bind_rls_context(db, "anon", None)
    try:
        db.connection()
        yield db
        db.commit()
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


@contextmanager
def session_as_service_role() -> Generator[Session, None, None]:
    db = SessionLocal()
    _bind_rls_context(db, "service_role", None)
    try:
        db.connection()
        yield db
        db.commit()
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


def get_anon_db() -> Generator[Session, None, None]:
    with session_as_anon() as db:
        yield db


def get_service_db() -> Generator[Session, None, None]:
    with session_as_service_role() as db:
        yield db


def get_db_for_claims(claims: dict) -> Generator[Session, None, None]:
    with session_as_authenticated(claims) as db:
        yield db


def check_db_connectivity() -> bool:
    with session_as_anon() as db:
        val = db.execute(text("SELECT 1")).scalar_one()
        return val == 1


from fastapi import Depends  # noqa: E402
from app.core.security import CurrentUser, get_current_user  # noqa: E402


def get_db(
    user: CurrentUser = Depends(get_current_user),
) -> Generator[Session, None, None]:
    """Authenticated FastAPI DB session with PostgreSQL RLS active."""
    with session_as_authenticated(user.jwt_claims) as db:
        yield db

