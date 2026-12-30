"""Which other conversations of a project space one conversation may draw on.

A space never widens who can read a conversation. An answer can quote whatever the model was shown, so another
conversation's turns are used only if the sender can read it **and** everyone who can read this conversation can read it
too. The same test is applied again before this conversation is shared more widely.

Limit: unsharing a source later does not rewrite the answers already written from it.
"""

from __future__ import annotations

import uuid
from types import SimpleNamespace

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.conversation import ORG, TEAM, Conversation, ConversationContextPackage, ConversationTurn
from app.models.space import Space

MAX_SOURCES = 20


def covers(source: Conversation, *, visibility: str, team_id: uuid.UUID | None) -> bool:
    """Whether every reader of a conversation with this visibility can already read ``source``."""
    if source.visibility == ORG:
        return True
    if visibility == ORG:
        return False
    if visibility == TEAM and team_id is not None:
        return source.visibility == TEAM and source.team_id == team_id
    return True  # private: the only reader is the owner, whose own access to the source is checked separately


async def reusable_turns(db: AsyncSession, conversation: Conversation) -> dict[uuid.UUID, list[ConversationTurn]]:
    """Turns of the other conversations this one may use, by conversation, least recently updated first."""
    from app.routes.conversations import visible_spaces, visible_to

    if conversation.space_id is None:
        return {}
    owner = SimpleNamespace(id=conversation.owner_id)
    space = await db.scalar(select(Space).where(Space.id == conversation.space_id, Space.reuse_context.is_(True), visible_spaces(owner)))
    if space is None:
        return {}
    rows = await db.scalars(
        select(Conversation)
        .where(
            Conversation.org_id == conversation.org_id, Conversation.space_id == space.id, Conversation.id != conversation.id,
            visible_to(owner),
        )
        .order_by(Conversation.updated_at.desc())
        .limit(MAX_SOURCES)
    )
    sources = [row for row in rows if covers(row, visibility=conversation.visibility, team_id=conversation.team_id)]
    found: dict[uuid.UUID, list[ConversationTurn]] = {row.id: [] for row in reversed(sources)}
    if found:
        for turn in await db.scalars(select(ConversationTurn).where(ConversationTurn.conversation_id.in_(found))):
            found[turn.conversation_id].append(turn)
    return found


async def blocks_sharing(db: AsyncSession, conversation: Conversation, *, visibility: str, team_id: uuid.UUID | None) -> bool:
    """True if an earlier answer used a conversation the new audience cannot read, or one that no longer exists."""
    used = await db.scalars(
        select(ConversationContextPackage.reused_conversation_ids).where(
            ConversationContextPackage.conversation_id == conversation.id,
            ConversationContextPackage.assistant_turn_id.is_not(None),
        )
    )
    wanted = {uuid.UUID(value) for ids in used for value in ids}
    if not wanted:
        return False
    sources = list(await db.scalars(select(Conversation).where(Conversation.id.in_(wanted), Conversation.org_id == conversation.org_id)))
    return len(sources) != len(wanted) or not all(covers(s, visibility=visibility, team_id=team_id) for s in sources)
