"""Objects in an S3 bucket, or in any storage that speaks the S3 API (MinIO and others).

Requests are signed with the AWS signature, version 4, and sent through the guarded client like every other outbound
call. Only listing and reading are used, so a read-only key is enough.
"""

from __future__ import annotations

import uuid
from urllib.parse import quote, urlencode, urlsplit

from botocore.auth import S3SigV4Auth
from botocore.awsrequest import AWSRequest
from botocore.credentials import Credentials
from lxml import etree
from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.config import settings
from app.services import text_extraction
from app.services.connectors import http
from app.services.connectors.base import MAX_ITEMS, ConnectorError, Entry, too_many

LIST_LIMIT_BYTES = 5_000_000


class Config(BaseModel):
	model_config = ConfigDict(extra="forbid")

	endpoint: str = Field(max_length=300)  # https://s3.ca-central-1.amazonaws.com, or your storage server
	bucket: str = Field(pattern=r"^[a-z0-9][a-z0-9.\-]{1,61}[a-z0-9]$")
	prefix: str = Field(default="", max_length=500)
	region: str = Field(default="us-east-1", pattern=r"^[a-z0-9\-]{1,30}$")

	@field_validator("endpoint")
	@classmethod
	def _address(cls, value: str) -> str:
		parts = urlsplit(value)
		plain_allowed = settings.ALLOW_INTERNAL_PROVIDER_ENDPOINTS
		if parts.scheme not in (("https", "http") if plain_allowed else ("https",)) or not parts.hostname:
			raise ValueError("The endpoint must be an https address")
		if parts.username or parts.query or parts.fragment or parts.path.strip("/"):
			raise ValueError("The endpoint is only the server's address, without a path")
		return value.rstrip("/")


class Secret(BaseModel):
	model_config = ConfigDict(extra="forbid")

	access_key_id: str = Field(min_length=1, max_length=200)
	secret_access_key: str = Field(min_length=1, max_length=300)


class S3:
	def __init__(self, org_id: uuid.UUID, config: Config, secret: Secret) -> None:
		self._config = config
		self._credentials = Credentials(secret.access_key_id, secret.secret_access_key)

	async def _get(self, client, path: str, query: dict[str, str], limit: int) -> bytes:
		url = f"{self._config.endpoint}/{self._config.bucket}{path}"
		if query:
			url += "?" + urlencode(sorted(query.items()), quote_via=quote, safe="")
		request = AWSRequest(method="GET", url=url)
		S3SigV4Auth(self._credentials, "s3", self._config.region).add_auth(request)
		status, _, body = await http.get(client, url, dict(request.headers), limit)
		if status != 200:
			reason = {403: "the key was refused", 404: "the bucket or object is not there"}.get(status, "an error")
			raise ConnectorError(f"The storage answered {status}: {reason}.")
		return body

	async def list(self) -> list[Entry]:
		found: list[Entry] = []
		query = {"list-type": "2", "prefix": self._config.prefix}
		async with http.client() as client:
			while True:
				body = await self._get(client, "", query, LIST_LIMIT_BYTES)
				try:
					tree = etree.fromstring(body, etree.XMLParser(resolve_entities=False, no_network=True))
				except etree.XMLSyntaxError as exc:
					raise ConnectorError("The storage did not answer with a list of objects.") from exc
				for item in tree.iterfind("{*}Contents"):
					key = item.findtext("{*}Key") or ""
					if key.endswith("/") or not text_extraction.supported(key):
						continue
					found.append(Entry(id=key, name=key, revision=(item.findtext("{*}ETag") or "").strip('"') or None))
					if len(found) > MAX_ITEMS:
						raise too_many()
				token = tree.findtext("{*}NextContinuationToken")
				if tree.findtext("{*}IsTruncated") != "true" or not token:
					return found
				query["continuation-token"] = token

	async def fetch(self, entry: Entry) -> bytes:
		async with http.client() as client:
			return await self._get(client, "/" + quote(entry.id, safe="/-_.~"), {}, text_extraction.size_limit(entry.name))
