# OpenProxyAI TypeScript SDK

The TypeScript and JavaScript client for [OpenProxyAI](https://openproxyai.com/?utm_source=npm&utm_medium=readme), an AI gateway you run in your own environment. Node 20.19 or newer.

```ts
import { OpenProxy } from 'openproxy-ai';

const client = new OpenProxy({
  apiKey: 'opai_your_key_here',
  baseUrl: 'http://localhost:8000', // your gateway, or set OPENPROXY_BASE_URL
});

const response = await client.chat.completions.create({
  model: 'openai/gpt-6.1-sol',
  messages: [{ role: 'user', content: 'Summarize this contract in plain English.' }],
});

console.log(response.choices[0].message.content, response.gateway.costUsd);
```

A policy block throws `PolicyViolationError`; its `.explanation` is one plain sentence you can show the person who asked.

Streaming, errors and every endpoint: [documentation](https://docs.openproxyai.com/integrations/typescript-sdk?utm_source=npm&utm_medium=readme).

## Admin calls

`client.apiKeys` manages your organization, so the gateway does not accept an API key for it. Pass a console login token: `new OpenProxy({ apiKey, accessToken })`.
