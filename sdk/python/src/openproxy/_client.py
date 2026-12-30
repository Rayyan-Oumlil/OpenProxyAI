from __future__ import annotations
import time
import httpx

from ._base_client import (
    DEFAULT_TIMEOUT,
    MAX_RETRIES,
    _raise_for_status,
    _should_retry,
    _backoff,
    _gateway_address,
)
from ._streaming import SyncStream
from ._exceptions import OpenProxyError, AuthError
from .resources.chat import SyncChatResource
from .resources.embeddings import SyncEmbeddingsResource
from .resources.api_keys import SyncApiKeysResource
from .resources.analytics import SyncAnalyticsResource
from .resources.gateway import (
    SyncModelsResource,
    SyncRerankResource,
    SyncImagesResource,
    SyncAudioResource,
    SyncResponsesResource,
    SyncFeedbackResource,
    SyncFilesResource,
    SyncBatchesResource,
)


class OpenProxy:
    """Synchronous OpenProxy client."""

    def __init__(
        self,
        api_key: str,
        base_url: str | None = None,
        timeout: float = DEFAULT_TIMEOUT,
        access_token: str | None = None,
    ):
        self.api_key = api_key
        # A console login token. The gateway's admin endpoints (API keys, analytics) refuse API keys.
        self.access_token = access_token
        self.base_url = _gateway_address(base_url)
        self._http = httpx.Client(
            base_url=self.base_url,
            headers={"Authorization": f"Bearer {api_key}"},
            timeout=timeout,
        )
        self.chat = SyncChatResource(self)
        self.embeddings = SyncEmbeddingsResource(self)
        self.api_keys = SyncApiKeysResource(self)
        self.analytics = SyncAnalyticsResource(self)
        self.models = SyncModelsResource(self)
        self.rerank = SyncRerankResource(self)
        self.images = SyncImagesResource(self)
        self.audio = SyncAudioResource(self)
        self.responses = SyncResponsesResource(self)
        self.feedback = SyncFeedbackResource(self)
        self.files = SyncFilesResource(self)
        self.batches = SyncBatchesResource(self)

    def _admin_request(self, method: str, path: str, **kwargs) -> httpx.Response:
        if self.access_token:
            kwargs["headers"] = {"Authorization": f"Bearer {self.access_token}"}
        try:
            return self._request(method, path, **kwargs)
        except AuthError as error:
            if self.access_token:
                raise
            raise AuthError(f"{error}. This call needs a console login token: pass access_token.", status_code=error.status_code) from error

    def _request(self, method: str, path: str, **kwargs) -> httpx.Response:
        for attempt in range(MAX_RETRIES + 1):
            try:
                response = self._http.request(method, path, **kwargs)
                _raise_for_status(response)
                return response
            except OpenProxyError as exc:
                if _should_retry(exc, attempt):
                    time.sleep(_backoff(attempt))
                    continue
                raise
            except Exception as exc:
                if _should_retry(exc, attempt):
                    time.sleep(_backoff(attempt))
                    continue
                raise
        raise RuntimeError("Max retries exceeded")

    def _stream(self, path: str, json_body: dict) -> SyncStream:
        # send(stream=True) hands back an open response that this object owns. (Entering http.stream() and dropping
        # the context manager lets the garbage collector close the connection mid-iteration.)
        request = self._http.build_request("POST", path, json=json_body)
        response = self._http.send(request, stream=True)
        if response.status_code >= 400:
            try:
                response.read()
                _raise_for_status(response)
            finally:
                response.close()
        return SyncStream(response)

    def close(self):
        self._http.close()

    def __enter__(self):
        return self

    def __exit__(self, *args):
        self.close()
