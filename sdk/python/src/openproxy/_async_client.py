from __future__ import annotations
import asyncio
import httpx

from ._base_client import (
    DEFAULT_TIMEOUT,
    MAX_RETRIES,
    _raise_for_status,
    _should_retry,
    _backoff,
    _gateway_address,
)
from ._streaming import AsyncStream
from ._exceptions import OpenProxyError
from .resources.chat import AsyncChatResource
from .resources.embeddings import AsyncEmbeddingsResource
from .resources.api_keys import AsyncApiKeysResource
from .resources.analytics import AsyncAnalyticsResource
from .resources.gateway import (
    AsyncModelsResource,
    AsyncRerankResource,
    AsyncImagesResource,
    AsyncAudioResource,
    AsyncResponsesResource,
    AsyncFeedbackResource,
    AsyncFilesResource,
    AsyncBatchesResource,
)


class AsyncOpenProxy:
    """Asynchronous OpenProxy client."""

    def __init__(
        self,
        api_key: str,
        base_url: str | None = None,
        timeout: float = DEFAULT_TIMEOUT,
    ):
        self.api_key = api_key
        self.base_url = _gateway_address(base_url)
        self._http = httpx.AsyncClient(
            base_url=self.base_url,
            headers={"Authorization": f"Bearer {api_key}"},
            timeout=timeout,
        )
        self.chat = AsyncChatResource(self)
        self.embeddings = AsyncEmbeddingsResource(self)
        self.api_keys = AsyncApiKeysResource(self)
        self.analytics = AsyncAnalyticsResource(self)
        self.models = AsyncModelsResource(self)
        self.rerank = AsyncRerankResource(self)
        self.images = AsyncImagesResource(self)
        self.audio = AsyncAudioResource(self)
        self.responses = AsyncResponsesResource(self)
        self.feedback = AsyncFeedbackResource(self)
        self.files = AsyncFilesResource(self)
        self.batches = AsyncBatchesResource(self)

    async def _request(self, method: str, path: str, **kwargs) -> httpx.Response:
        for attempt in range(MAX_RETRIES + 1):
            try:
                response = await self._http.request(method, path, **kwargs)
                _raise_for_status(response)
                return response
            except OpenProxyError as exc:
                if _should_retry(exc, attempt):
                    await asyncio.sleep(_backoff(attempt))
                    continue
                raise
            except Exception as exc:
                if _should_retry(exc, attempt):
                    await asyncio.sleep(_backoff(attempt))
                    continue
                raise
        raise RuntimeError("Max retries exceeded")

    async def _stream(self, path: str, json_body: dict) -> AsyncStream:
        request = self._http.build_request("POST", path, json=json_body)
        response = await self._http.send(request, stream=True)
        if response.status_code >= 400:
            try:
                await response.aread()
                _raise_for_status(response)
            finally:
                await response.aclose()
        return AsyncStream(response)

    async def close(self):
        await self._http.aclose()

    async def __aenter__(self):
        return self

    async def __aexit__(self, *args):
        await self.close()
