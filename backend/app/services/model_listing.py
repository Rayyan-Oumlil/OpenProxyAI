"""Which models an organization can call."""

import fnmatch
import re
from uuid import UUID

import litellm
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.llm_provider_key import LLMProviderKey
from app.services import claude_subscription

_SIZE_ENTRY = re.compile(r"(^|/)\d+-x-\d+/")


def expand_models_for_provider_key(
    provider: str,
    model_patterns: list[str] | None,
) -> set[str]:
    """Expand model_patterns into concrete model IDs using LiteLLM's local registry.

    If model_patterns is null/empty, include all models for the provider.
    Returns set of model IDs in provider/model format.
    """
    # LiteLLM's table also prices image sizes ("1024-x-1024/dall-e-2"), which are not models anyone can call
    all_models: list[str] = [m for m in litellm.models_by_provider.get(provider, []) if not _SIZE_ENTRY.search(m)]
    if not all_models:
        return set()

    if not model_patterns:
        return {f"{provider}/{m}" for m in all_models}

    matched: set[str] = set()
    for model in all_models:
        if any(fnmatch.fnmatch(model, pat) for pat in model_patterns):
            matched.add(f"{provider}/{model}")
    return matched


async def available_models(db: AsyncSession, org_id: UUID) -> list[str]:
    """Models of the organization's active provider keys, plus the Claude ones when the subscription serves them."""
    rows = await db.scalars(
        select(LLMProviderKey).where(
            LLMProviderKey.org_id == org_id,
            LLMProviderKey.is_active.is_(True),
        )
    )
    # The subscription needs no provider key, so its models are listed without one.
    model_ids: set[str] = expand_models_for_provider_key("anthropic", None) if claude_subscription.enabled() else set()
    for key in rows.all():
        model_ids |= expand_models_for_provider_key(key.provider, key.model_patterns)
    return sorted(model_ids)


def is_chat_model(model_id: str) -> bool:
    provider, _, name = model_id.partition("/")
    entry = litellm.model_cost.get(model_id) or litellm.model_cost.get(name) or {}
    return entry.get("mode") == "chat" and entry.get("litellm_provider", provider).startswith(provider)
