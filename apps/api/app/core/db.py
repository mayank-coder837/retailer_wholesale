"""Async database engine, sessions and the per-transaction tenant context (ADR 0002).

Every pooled connection switches to the app role (``SET ROLE smartbiz_app``) as soon as it is opened, so
row-level security applies even when the login is a superuser (development). Each transaction then sets
``app.tenant_id`` / ``app.user_id`` / ``app.node_id`` with ``set_config(..., is_local => true)``; nothing
leaks to the next transaction on the same connection.
"""

import uuid
from collections.abc import AsyncIterator
from typing import Any

from sqlalchemy import event, text
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker, create_async_engine

from app.core.config import Settings
from app.core.keyring import current_tenant


def create_engine(settings: Settings, *, as_app_role: bool = True) -> AsyncEngine:
    engine = create_async_engine(
        settings.database_url,
        pool_pre_ping=True,
        pool_size=settings.database_pool_size,
        max_overflow=settings.database_max_overflow,
        pool_timeout=settings.database_pool_timeout_s,
        connect_args={"timeout": settings.database_connect_timeout_s},
    )
    statement_ms = int(settings.database_statement_timeout_ms)
    idle_ms = int(settings.database_idle_in_transaction_timeout_ms)

    @event.listens_for(engine.sync_engine, "connect")
    def _limits(dbapi_connection: Any, _record: Any) -> None:
        # Plain SETs on the connection (not startup parameters, which a connection pooler may refuse).
        dbapi_connection.run_async(
            lambda conn: conn.execute(
                f"SET statement_timeout = {statement_ms}; SET idle_in_transaction_session_timeout = {idle_ms}"
            )
        )

    if as_app_role:
        role = settings.app_db_role  # validated as a plain identifier by Settings

        @event.listens_for(engine.sync_engine, "connect")
        def _switch_role(dbapi_connection: Any, _record: Any) -> None:
            # Run on the raw asyncpg connection, outside any transaction. Through the SQLAlchemy cursor it
            # would join the implicit first transaction; if that rolled back, PostgreSQL would undo SET ROLE
            # too, leaving a pooled connection as the (superuser) login with no RLS.
            dbapi_connection.run_async(lambda conn: conn.execute(f"SET ROLE {role}"))

    return engine


def create_sessionmaker(engine: AsyncEngine) -> async_sessionmaker[AsyncSession]:
    return async_sessionmaker(engine, expire_on_commit=False)


async def apply_context(
    session: AsyncSession,
    *,
    tenant_id: uuid.UUID | None,
    user_id: uuid.UUID | None = None,
    node_id: uuid.UUID | None = None,
) -> None:
    """Scopes the current transaction to one tenant. Must be called inside a transaction."""
    current_tenant.set(tenant_id)  # the business whose data key protects what this request reads and writes
    await session.execute(
        text(
            "SELECT set_config('app.tenant_id', :tenant, true), "
            "set_config('app.user_id', :user, true), "
            "set_config('app.node_id', :node, true)"
        ),
        {"tenant": _s(tenant_id), "user": _s(user_id), "node": _s(node_id)},
    )


def _s(value: uuid.UUID | None) -> str:
    return str(value) if value else ""


async def session_scope(sessionmaker: async_sessionmaker[AsyncSession]) -> AsyncIterator[AsyncSession]:
    async with sessionmaker() as session, session.begin():
        yield session
