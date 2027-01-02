"""The S3 and web connectors against real servers. Each runs only when told where one is.

S3: ``S3_TEST_ENDPOINT``, ``S3_TEST_ACCESS_KEY`` and ``S3_TEST_SECRET_KEY`` of an S3-compatible server (a MinIO
container is enough). Web: ``WEB_TEST_URL``, a public page.
"""

import os
import uuid

import pytest

from app.config import settings
from app.services import connectors

ORG = uuid.uuid4()


@pytest.mark.skipif(not os.environ.get("S3_TEST_ENDPOINT"), reason="S3_TEST_ENDPOINT not set")
async def test_a_real_s3_server_is_listed_and_read(monkeypatch):
	import boto3

	monkeypatch.setattr(settings, "ALLOW_INTERNAL_PROVIDER_ENDPOINTS", True)
	endpoint, key, secret = (os.environ[f"S3_TEST_{name}"] for name in ("ENDPOINT", "ACCESS_KEY", "SECRET_KEY"))
	bucket = f"opx-{uuid.uuid4().hex[:12]}"
	admin = boto3.client("s3", endpoint_url=endpoint, aws_access_key_id=key, aws_secret_access_key=secret, region_name="us-east-1")
	admin.create_bucket(Bucket=bucket)
	names = ["hr/plain.txt", "hr/with space & plus+.txt", "hr/congé.txt"]
	for name in [*names, "other/not-listed.txt"]:
		admin.put_object(Bucket=bucket, Key=name, Body=f"content of {name}".encode())
	config = {"endpoint": endpoint, "bucket": bucket, "prefix": "hr/"}

	source = connectors.build("s3", ORG, config, {"access_key_id": key, "secret_access_key": secret})
	entries = await source.list()
	assert sorted(e.id for e in entries) == sorted(names) and all(e.revision for e in entries)
	for entry in entries:
		assert (await source.fetch(entry)).decode() == f"content of {entry.id}"
	with pytest.raises(connectors.ConnectorError, match="403"):
		await connectors.build("s3", ORG, config, {"access_key_id": key, "secret_access_key": "wrong-" + uuid.uuid4().hex}).list()


@pytest.mark.skipif(not os.environ.get("WEB_TEST_URL"), reason="WEB_TEST_URL not set")
async def test_a_real_web_page_is_read():
	source = connectors.build("web", ORG, {"urls": [os.environ["WEB_TEST_URL"]]}, {})
	[entry] = await source.list()
	assert len((await source.fetch(entry)).split()) > 10
