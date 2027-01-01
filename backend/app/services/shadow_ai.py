"""The catalogue of AI services, the rule that applies to each, and how long sightings are kept."""

from __future__ import annotations

import logging
from datetime import date, timedelta

from sqlalchemy import delete, select

from app import database
from app.models.organization import Organization
from app.models.shadow_ai import AccessRule, AppSighting

logger = logging.getLogger(__name__)

KEEP = timedelta(days=90)

# Adding a service: give it a key, its name and the host names that mean it is in use.
CATALOGUE: dict[str, tuple[str, tuple[str, ...]]] = {
	"chatgpt": ("ChatGPT", ("chatgpt.com", "chat.openai.com")),
	"claude": ("Claude", ("claude.ai",)),
	"gemini": ("Gemini", ("gemini.google.com",)),
	"copilot": ("Microsoft Copilot", ("copilot.microsoft.com",)),
	"perplexity": ("Perplexity", ("perplexity.ai", "www.perplexity.ai")),
	"mistral": ("Le Chat", ("chat.mistral.ai",)),
	"deepseek": ("DeepSeek", ("chat.deepseek.com",)),
	"grok": ("Grok", ("grok.com",)),
	"poe": ("Poe", ("poe.com",)),
}

# AI tools that live in an editor: reported by the VS Code extension, recognized by their extension ids.
IDE_CATALOGUE: dict[str, tuple[str, tuple[str, ...]]] = {
	"github-copilot": ("GitHub Copilot", ("github.copilot", "github.copilot-chat")),
	"claude-code": ("Claude Code", ("anthropic.claude-code",)),
	"openai-codex": ("OpenAI Codex", ("openai.chatgpt",)),
	"gemini-code-assist": ("Gemini Code Assist", ("google.geminicodeassist",)),
	"amazon-q": ("Amazon Q", ("amazonwebservices.amazon-q-vscode",)),
	"continue": ("Continue", ("continue.continue",)),
	"cline": ("Cline", ("saoudrizwan.claude-dev",)),
	"codeium": ("Windsurf (Codeium)", ("codeium.codeium",)),
	"tabnine": ("Tabnine", ("tabnine.tabnine-vscode",)),
}


def name_of(app: str) -> str:
	return (CATALOGUE.get(app) or IDE_CATALOGUE.get(app) or (app,))[0]


def known(app: str) -> bool:
	return app in CATALOGUE or app in IDE_CATALOGUE


def action_for(app: str, rules: list[AccessRule]) -> tuple[str, str]:
	"""The first rule naming this service or every service; allowed when none does."""
	for rule in sorted(rules, key=lambda r: r.position):
		if rule.app in (app, "*"):
			return rule.action, rule.note
	return "allow", ""


async def delete_old_sightings() -> None:
	async with database.AsyncSessionLocal() as db:
		org_ids = list((await db.scalars(select(Organization.id))).all())
	for org_id in org_ids:
		try:
			async with database.org_scoped_session(org_id) as db:
				await db.execute(delete(AppSighting).where(AppSighting.org_id == org_id, AppSighting.day < date.today() - KEEP))
				await db.commit()
		except Exception:
			logger.exception("could not delete the old sightings of organization %s", org_id)
