---
title: Authentication
description: API keys, permissions, rotation, and SSO for OpenProxyAI.
---

# Authentication

## API keys

Every request to the proxy is authenticated with a bearer API key:

```
Authorization: Bearer sk_live_***
```

Keys are created from the admin console or via `POST /api/v1/api-keys`, and are shown in full exactly once at creation time. OpenProxyAI stores only a prefix and a hash — if a key is lost, revoke it and issue a new one; it cannot be recovered.

## Creating a key

```bash
curl -X POST http://localhost:8000/api/v1/api-keys \
  -H "Authorization: Bearer <your-session-token>" \
  -H "Content-Type: application/json" \
  -d '{
    "name": "prod-eng-platform",
    "permissions": ["proxy:llm"],
    "team_id": "<optional-team-uuid>"
  }'
```

The response includes the key exactly once:

```json
{
  "id": "…",
  "key": "opai_prod_1a2b3c4d_<32 hex characters><4 checksum characters>",
  "key_prefix": "opai_prod_1a2b3c4d",
  "permissions": ["proxy:llm"],
  "warning": "Store this key securely. It will not be shown again."
}
```

## Permissions

Keys are scoped by permission string. The default and most common is `proxy:llm`, which allows calling `/v1/chat/completions`, `/v1/embeddings`, and `/v1/models`. Keys can optionally be tied to a `team_id`, which ties the key's usage to that team's budget automatically instead of requiring an `x-openproxy-team-id` header on every request.

## Replacing an application key

There is no rotate call for application keys. Create a new key, switch your application to it, then revoke the old one with `DELETE /api/v1/api-keys/{key_id}`. Do it immediately if a key may have been exposed, for example committed to a repository or logged in plaintext. Provider keys are a separate thing; see [Provider Keys](/api-reference/keys).

## Session auth (admin console)

The admin console itself uses short-lived access tokens plus a refresh token, issued by `POST /api/v1/auth/login` and renewed via `POST /api/v1/auth/refresh`. This is separate from the proxy API keys used by your applications — session tokens are for managing your org, API keys are for sending traffic through the proxy.

Who may register is set by `REGISTER_ALLOWED_EMAILS`: empty means anyone, otherwise only the listed addresses. `GET /api/v1/auth/registration` answers `{"open": true}` or `{"open": false}` without signing in, and the console's sign-up page uses it to say when sign-up is closed.

## SSO

Organizations on the Enterprise plan can connect an identity provider via `/api/v1/auth/sso/initiate` and `/api/v1/sso/connections`. Once configured, org members sign in to the admin console through your IdP instead of a password. See [Configuring SSO](/guides/sso-and-scim).
