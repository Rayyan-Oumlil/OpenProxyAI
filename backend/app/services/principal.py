"""Which key, and which short-lived credential, is behind the request being served."""

from __future__ import annotations

import uuid
from contextvars import ContextVar
from dataclasses import dataclass


@dataclass(frozen=True)
class Scope:
	"""What a short-lived credential narrows. Empty lists narrow nothing."""

	credential_id: uuid.UUID
	models: tuple[str, ...] = ()
	tools: tuple[str, ...] = ()


@dataclass(frozen=True)
class Principal:
	user_id: uuid.UUID
	api_key_id: uuid.UUID
	scope: Scope | None = None


current_principal: ContextVar[Principal | None] = ContextVar("principal", default=None)


def principal_of(user_id: uuid.UUID) -> Principal | None:
	"""The principal, if it belongs to this user: work done for somebody else never borrows it."""
	found = current_principal.get()
	return found if found is not None and found.user_id == user_id else None
