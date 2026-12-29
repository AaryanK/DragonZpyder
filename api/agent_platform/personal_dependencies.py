"""Shared Personal request authority and conversation-storage boundary.

The browser principal is resolved through the canonical identity dependency.
Domain routes enforce their own readiness and row-level ownership; neither
storage access nor an authenticated principal grants Computer or MCP authority.
"""
from __future__ import annotations

import os
from contextlib import asynccontextmanager
from uuid import UUID

import asyncpg
from fastapi import HTTPException, Request

from auth.dependencies import resolve_browser_principal
from identity.http_bridge import _identity_db, _issuer
from identity.sessions import resolve_browser_session


def _enabled() -> None:
    if (os.getenv("DRAGONZPYDER_FIRST_PARTY_CHAT_ENABLED") != "1"
            or os.getenv("DRAGONZPYDER_IDENTITY_HTTP_ENABLED") != "1"):
        raise HTTPException(404, "Not found")
    if os.getenv("DRAGONZPYDER_AGENTS_ENABLED") != "1":
        raise HTTPException(503, "DragonZpyder agent runtime unavailable")


async def _owner(request: Request, *, changing: bool) -> str:
    """Compatibility entry point; enforce chat gates and resolve via auth."""
    _enabled()
    principal = await resolve_browser_principal(
        request, changing=changing, db_factory=_identity_db,
        issuer_resolver=_issuer, session_resolver=resolve_browser_session,
    )
    return principal.subject


@asynccontextmanager
async def _conversation_db():
    from observability import active_operation
    with active_operation("storage.conversation"):
        dsn = os.getenv("DRAGONZPYDER_AGENT_DATABASE_URL", "")
        if not dsn.startswith(("postgres://", "postgresql://")):
            raise HTTPException(503, "Conversation storage unavailable")
        try:
            conn = await asyncpg.connect(dsn=dsn, timeout=5, command_timeout=120)
        except (OSError, asyncpg.PostgresError, TimeoutError):
            raise HTTPException(503, "Conversation storage unavailable") from None
        try:
            yield conn
        finally:
            await conn.close()


async def _require_conversation(db, *, user: str, conversation_id: UUID):
    row = await db.fetchrow(
        "SELECT id FROM dz_first_party_conversations WHERE id=$1 AND owner_id=$2",
        conversation_id, user,
    )
    if row is None:
        # Deliberately indistinguishable: unknown and other-user IDs.
        raise HTTPException(404, "Conversation not found")
