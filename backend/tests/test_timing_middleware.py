import pytest
from httpx import ASGITransport, AsyncClient
from starlette.applications import Starlette
from starlette.responses import PlainTextResponse
from starlette.routing import Route

from app.middleware.timing import TimingMiddleware


async def _latency_values(headers: dict[str, str]) -> list[str]:
	async def endpoint(request):
		return PlainTextResponse("ok", headers=headers)

	app = TimingMiddleware(Starlette(routes=[Route("/", endpoint)]))
	async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
		response = await client.get("/")
	return response.headers.get_list("x-openproxyai-latency-ms")


@pytest.mark.asyncio
async def test_adds_the_latency_header():
	values = await _latency_values({})
	assert len(values) == 1 and int(values[0]) >= 0


@pytest.mark.asyncio
async def test_keeps_the_latency_a_route_already_set():
	assert await _latency_values({"X-OpenProxyAI-Latency-Ms": "1234"}) == ["1234"]
