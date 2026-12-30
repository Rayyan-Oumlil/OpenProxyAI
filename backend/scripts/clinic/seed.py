"""Add the clinic MCP server and its one trust rule to the demo org: python -m scripts.clinic.seed

Runs after scripts.seed_demo. Idempotent. The server is inserted directly because the admin API only accepts
public HTTPS URLs, and this one lives inside the demo's own network (see gateway.py).
"""

import asyncio
import os

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine
from sqlalchemy.pool import NullPool

from app.models.mcp_server import McpServer
from app.models.mcp_tool import McpToolVersion
from app.models.organization import Organization
from app.models.tool_trust_rule import ToolTrustRule
from app.services.mcp_pinning import definition_hash
from scripts.clinic.tools import SERVER_NAME, SERVER_URL, TOOLS
from scripts.seed_demo import DEMO_SLUG, _tool

SINK = f"{SERVER_NAME}__send_email"


async def seed(session: AsyncSession) -> None:
	org_id = await session.scalar(select(Organization.id).where(Organization.slug == DEMO_SLUG))
	if org_id is None:
		raise RuntimeError("demo org missing: run python -m scripts.seed_demo first")
	if await session.scalar(select(McpServer.id).where(McpServer.org_id == org_id, McpServer.name == SERVER_NAME)):
		return
	server = McpServer(org_id=org_id, name=SERVER_NAME, url=SERVER_URL, pin_mode="enforce", scan_mode="redact")
	session.add(server)
	await session.flush()
	tools = [_tool(org_id, server.id, "approved", definition, definition) for definition in TOOLS]
	session.add_all(tools)
	await session.flush()
	session.add_all(
		McpToolVersion(org_id=org_id, tool_id=t.id, hash=definition_hash(t.definition), definition=t.definition) for t in tools
	)
	session.add(ToolTrustRule(org_id=org_id, tool_pattern=SINK, rule="sink"))
	await session.commit()


async def main() -> None:
	engine = create_async_engine(os.environ["DATABASE_URL"], poolclass=NullPool)
	try:
		async with AsyncSession(engine, expire_on_commit=False) as session:
			await seed(session)
	finally:
		await engine.dispose()


if __name__ == "__main__":
	asyncio.run(main())
