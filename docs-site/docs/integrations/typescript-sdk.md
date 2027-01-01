---
title: TypeScript SDK
description: The official openproxy-ai TypeScript/JavaScript package — typed, sync-style async, and streaming.
---

# TypeScript SDK

```bash
git clone https://github.com/Rayyan-Oumlil/OpenProxyAI.git
cd OpenProxyAI/sdk/typescript && npm install && npm run build
# then, from your project:
npm install /path/to/OpenProxyAI/sdk/typescript
```

Ships as ESM with full type definitions. CommonJS code can `require()` it on Node.js 20.19+.

## Basic usage

```typescript
import { OpenProxy } from 'openproxy-ai';

const client = new OpenProxy({
  apiKey: 'opai_your_key_here',
  baseUrl: 'http://localhost:8000', // your gateway
});

const response = await client.chat.completions.create({
  model: 'openai/gpt-6.1-sol',
  messages: [{ role: 'user', content: 'hi' }],
});

console.log(response.choices[0].message.content);
console.log(`Cost: $${response.gateway.costUsd} | Latency: ${response.gateway.latencyMs}ms`);
```

## Streaming

```typescript
const stream = await client.chat.completions.create({
  model: 'openai/gpt-6.1-sol',
  messages: [{ role: 'user', content: 'Write a haiku about proxies.' }],
  stream: true,
});

for await (const chunk of stream) {
  const delta = chunk.choices[0].delta.content;
  if (delta) process.stdout.write(delta);
}
```

The overload on `.create()` returns a `ChatCompletion` when `stream` is omitted or `false`, and an `AsyncIterable<ChatCompletionChunk>` when `stream: true` — TypeScript narrows the return type for you based on the literal value passed.

## Configuration

```typescript
interface OpenProxyClientOptions {
  apiKey: string;
  baseUrl?: string; // your own gateway; required unless OPENPROXY_BASE_URL is set
}
```

```typescript
const client = new OpenProxy({
  apiKey: 'opai_dev_key',
  baseUrl: 'http://localhost:8000',
});
```

## Error handling

```typescript
import {
  OpenProxyError,
  AuthError,
  PolicyViolationError,
  RateLimitError,
  BudgetExceededError,
  ProviderError,
} from 'openproxy-ai';

try {
  await client.chat.completions.create({
    model: 'openai/gpt-6.1-sol',
    messages: [{ role: 'user', content: 'hi' }],
  });
} catch (err) {
  if (err instanceof AuthError) {
    // invalid API key
  } else if (err instanceof PolicyViolationError) {
    // blocked by policy
  } else if (err instanceof BudgetExceededError) {
    // daily budget exceeded
  } else if (err instanceof RateLimitError) {
    // rate limited
  } else if (err instanceof ProviderError) {
    // upstream provider error
  } else if (err instanceof OpenProxyError) {
    // any other SDK-raised error
  }
}
```

## Resources

- **`client.chat.completions.create(params)`**
- **`client.embeddings`**
- **`client.apiKeys`**

## Gateway metadata

Every response includes a `gateway` object built from the proxy's response headers:

```typescript
response.gateway.requestId    // string
response.gateway.costUsd      // number
response.gateway.latencyMs    // number
response.gateway.ttftMs       // number — time to first token
response.gateway.provider     // string — upstream provider used
response.gateway.model        // string — model actually used
response.gateway.policyAction // string | undefined
response.gateway.policyReason // string | undefined
response.gateway.cache        // string | undefined — cache tier that served this, if any
```

These are read from the `x-openproxyai-*` response headers — see [API Reference → Chat Completions](/api-reference/chat-completions) if you're calling the HTTP API directly instead of using the SDK.

## Other gateway endpoints

Version 0.2.0 adds `models`, `rerank`, `images`, `audio`, `responses`, `feedback`, `files` and `batches`. They go through the same policy, routing and audit as chat.

```typescript
await client.rerank.create({ model: 'cohere/rerank-v4.0-pro', query: 'refund policy', documents: ['doc one', 'doc two'], top_n: 1 });

// Rate an answer (requestId is the x-openproxyai-request-id response header)
await client.feedback.create({ request_id: requestId, thumbs: 'up' });

// Run a file of chat requests as one governed job, capped at $5
const file = await client.files.create(new Blob([jsonl]));
const batch = await client.batches.create({ input_file_id: file.id as string, max_cost_usd: 5 });
```

A policy block throws `PolicyViolationError`; its `.explanation` is one plain sentence you can show an end user.
