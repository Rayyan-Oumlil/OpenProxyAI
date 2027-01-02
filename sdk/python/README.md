# OpenProxyAI Python SDK

The official Python SDK for [OpenProxyAI](https://openproxyai.com/?utm_source=pypi&utm_medium=readme) — the enterprise LLM gateway for regulated industries.

## Installation

```bash
pip install openproxy-ai
```

Requires Python 3.9+.

## Quick Start

OpenProxyAI runs in your own environment. Tell the client where your gateway is, once:

```bash
export OPENPROXY_BASE_URL=http://localhost:8000
```

(or pass `base_url=` to the client).

### Synchronous

```python
from openproxy import OpenProxy

client = OpenProxy(api_key="opai_your_key_here")

response = client.chat.completions.create(
    model="openai/gpt-6.1-sol",
    messages=[{"role": "user", "content": "Summarize this contract in plain English."}],
)
print(response.choices[0].message.content)
print(f"Cost: ${response.gateway.cost_usd:.6f} | Latency: {response.gateway.latency_ms}ms")
```

### Asynchronous

```python
import asyncio
from openproxy import AsyncOpenProxy

async def main():
    async with AsyncOpenProxy(api_key="opai_your_key_here") as client:
        response = await client.chat.completions.create(
            model="anthropic/claude-sonnet-5-5",
            messages=[{"role": "user", "content": "Hello!"}],
        )
        print(response.choices[0].message.content)

asyncio.run(main())
```

### Streaming

```python
from openproxy import OpenProxy

client = OpenProxy(api_key="opai_your_key_here")

with client.chat.completions.create(
    model="openai/gpt-6.1-sol",
    messages=[{"role": "user", "content": "Write a poem about APIs."}],
    stream=True,
) as stream:
    for chunk in stream:
        delta = chunk.choices[0].delta.content
        if delta:
            print(delta, end="", flush=True)
```

### Async Streaming

```python
import asyncio
from openproxy import AsyncOpenProxy

async def main():
    async with AsyncOpenProxy(api_key="opai_your_key_here") as client:
        stream = await client.chat.completions.create(
            model="openai/gpt-6.1-sol",
            messages=[{"role": "user", "content": "Tell me a story."}],
            stream=True,
        )
        async with stream:
            async for chunk in stream:
                delta = chunk.choices[0].delta.content
                if delta:
                    print(delta, end="", flush=True)

asyncio.run(main())
```

## Configuration

| Parameter | Default | Description |
|-----------|---------|-------------|
| `api_key` | required | Your OpenProxyAI API key (`opai_...`) |
| `base_url` | `OPENPROXY_BASE_URL` | Required: the address of your own gateway. There is no hosted one |
| `timeout` | `60.0` | Request timeout in seconds |

**Local development:**

```python
client = OpenProxy(api_key="opai_dev_key", base_url="http://localhost:8000")
```

## Error Handling

```python
from openproxy import OpenProxy
from openproxy._exceptions import (
    AuthError,
    PolicyViolationError,
    RateLimitError,
    BudgetExceededError,
    ProviderError,
)

client = OpenProxy(api_key="opai_your_key_here")

try:
    response = client.chat.completions.create(
        model="openai/gpt-6.1-sol",
        messages=[{"role": "user", "content": "Hello"}],
    )
except AuthError:
    print("Invalid API key")
except PolicyViolationError as e:
    print(f"Blocked by policy: {e.reason_code} — {e.explanation}")  # explanation is one plain sentence, safe to show a user
except BudgetExceededError as e:
    print(f"Daily budget exceeded. Retry after {e.retry_after}s")
except RateLimitError as e:
    print(f"Rate limited ({e.limit_type}). Retry after {e.retry_after}s")
except ProviderError as e:
    print(f"Upstream provider error ({e.provider})")
```

## Resources

### `client.chat.completions`

| Method | Description |
|--------|-------------|
| `.create(model, messages, stream=False, **kwargs)` | Create a chat completion |

### `client.embeddings`

| Method | Description |
|--------|-------------|
| `.create(model, input, **kwargs)` | Generate embeddings |

### `client.api_keys`

`api_keys` and `analytics` manage your organization, so the gateway does not accept an API key for them. Pass a console login token: `OpenProxy(api_key=..., access_token=...)`.

| Method | Description |
|--------|-------------|
| `.list()` | List all API keys |
| `.create(name, permissions=None, expires_at=None)` | Create a new API key |
| `.delete(key_id)` | Delete an API key |

### `client.analytics`

| Method | Description |
|--------|-------------|
| `.overview(period_days=30)` | Get usage overview |
| `.logs(page=1, page_size=50, **filters)` | Query request logs |

### Other gateway endpoints

Each goes through the same policy, routing and audit as chat. Every resource also exists on `AsyncOpenProxy` with `await`.

| Resource | Methods |
|--------|-------------|
| `client.models` | `.list()` |
| `client.rerank` | `.create(model, query, documents, top_n=None, return_documents=True)` |
| `client.images` | `.generate(model, prompt, **options)` |
| `client.audio` | `.speech(model, input, voice, **options)` returns bytes; `.transcribe(model, file, **fields)` |
| `client.responses` | `.create(model, input, **options)` |
| `client.feedback` | `.create(request_id, thumbs=None, value=None, score_name=None, comment=None)` |
| `client.files` | `.create(file, purpose="batch")`, `.retrieve(id)`, `.content(id)`, `.delete(id)` |
| `client.batches` | `.create(input_file_id, max_cost_usd=None, metadata=None)`, `.retrieve(id)`, `.list(limit=20)`, `.cancel(id)` |

```python
file = client.files.create(open("requests.jsonl", "rb").read())
batch = client.batches.create(file["id"], max_cost_usd=5)
print(client.batches.retrieve(batch["id"])["status"])
```

## Gateway Metadata

Every `ChatCompletion` response includes a `.gateway` attribute with request-level telemetry:

```python
response.gateway.request_id    # str — unique request ID
response.gateway.cost_usd      # float — cost in USD
response.gateway.latency_ms    # int — total latency in milliseconds
response.gateway.provider      # str — upstream provider used
response.gateway.model         # str — model actually used
response.gateway.policy_action # str | None — e.g. "redacted", "flagged"
response.gateway.policy_reason # str | None — human-readable policy note
```

## Full Documentation

[https://docs.openproxyai.com](https://docs.openproxyai.com/?utm_source=pypi&utm_medium=readme)
