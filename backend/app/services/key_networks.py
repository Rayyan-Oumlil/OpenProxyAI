"""Note the network an API key calls from, at most once an hour for each, so a new one can be noticed."""

import ipaddress
import logging
import uuid
from datetime import UTC, datetime

from redis.asyncio import Redis
from sqlalchemy.dialects.postgresql import insert

from app import database
from app.models.key_network import KeyNetwork

logger = logging.getLogger(__name__)


def network_of(address: str) -> str | None:
	"""The /24 of an IPv4 address or the /48 of an IPv6 one. None when it is not an address."""
	try:
		ip = ipaddress.ip_address(address)
	except ValueError:
		return None
	ip = getattr(ip, "ipv4_mapped", None) or ip
	return str(ipaddress.ip_network(f"{ip}/{24 if ip.version == 4 else 48}", strict=False))


async def seen(redis: Redis, org_id: uuid.UUID, api_key_id: uuid.UUID, address: str) -> None:
	network = network_of(address)
	if network is None:
		return
	try:
		if not await redis.set(f"keynet:{api_key_id}:{network}", "1", nx=True, ex=3600):
			return
		now = datetime.now(UTC).replace(tzinfo=None)
		async with database.org_scoped_session(org_id) as db:
			await db.execute(
				insert(KeyNetwork).values(id=uuid.uuid4(), org_id=org_id, api_key_id=api_key_id, network=network, first_seen=now, last_seen=now)
				.on_conflict_do_update(constraint="uq_key_networks_seen", set_={"last_seen": now})
			)
			await db.commit()
	except Exception:
		logger.warning("could not record the network of key %s", api_key_id, exc_info=True)  # never the caller's problem
