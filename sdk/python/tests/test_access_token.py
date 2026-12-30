import httpx
import pytest
import respx

from openproxy import AsyncOpenProxy, AuthError, OpenProxy

BASE = "http://gateway.test"


@respx.mock
def test_admin_calls_use_the_access_token_and_model_calls_the_api_key():
    keys = respx.get(f"{BASE}/api/v1/api-keys").mock(return_value=httpx.Response(200, json=[]))
    models = respx.get(f"{BASE}/v1/models").mock(return_value=httpx.Response(200, json={"data": []}))
    client = OpenProxy(api_key="opai_k", access_token="jwt")

    client.api_keys.list()
    client.models.list()

    assert keys.calls[0].request.headers["authorization"] == "Bearer jwt"
    assert models.calls[0].request.headers["authorization"] == "Bearer opai_k"


@respx.mock
def test_refused_admin_call_says_a_login_token_is_needed():
    respx.get(f"{BASE}/api/v1/analytics/overview").mock(return_value=httpx.Response(401, json={"detail": "Invalid token"}))

    with pytest.raises(AuthError, match="access_token"):
        OpenProxy(api_key="opai_k").analytics.overview()


@respx.mock
@pytest.mark.asyncio
async def test_async_client_uses_the_access_token():
    route = respx.get(f"{BASE}/api/v1/analytics/logs").mock(return_value=httpx.Response(200, json={}))

    await AsyncOpenProxy(api_key="opai_k", access_token="jwt").analytics.logs()

    assert route.calls[0].request.headers["authorization"] == "Bearer jwt"
