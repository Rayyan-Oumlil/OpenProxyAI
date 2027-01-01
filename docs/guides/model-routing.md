# Model Routing

> **Applies to:** All plans

Model routing allows you to configure API keys for multiple LLM providers and control which provider keys are used for different models. This guide covers provider key management, weighted selection, and pattern-based routing.

## Provider Keys

A provider key is a credential (API key) for an LLM provider (OpenAI, Anthropic, Azure, etc.) stored encrypted in the database. Multiple provider keys can be configured per organization and per provider, enabling load balancing and failover.

### Key Properties

| Property | Type | Description |
|----------|------|-------------|
| `id` | UUID | Unique identifier |
| `provider` | string | Provider name (e.g., `openai`, `anthropic`, `azure`) |
| `key_alias` | string | Friendly name for this specific key |
| `api_key_encrypted` | string | Encrypted provider API key (stored securely) |
| `weight` | integer | Selection weight for weighted random routing (1-100) |
| `is_active` | boolean | Whether this key is usable |
| `region` | string | Data residency region: `us`, `eu`, `ap`, or `global` |
| `model_patterns` | array[string] | fnmatch patterns for model-specific routing |
| `created_at` | datetime | Creation timestamp |

## Creating a Provider Key

Create a new provider key via `POST /api/v1/provider-keys`:

```bash
curl -X POST http://localhost:8000/api/v1/provider-keys \
  -H "Authorization: Bearer YOUR_ACCESS_TOKEN" \
  -H "Content-Type: application/json" \
  -d '{
    "provider": "openai",
    "key_alias": "Production Key 1",
    "api_key": "sk-...",
    "weight": 5
  }'
```

**Request Body:**

| Field | Type | Required | Constraints | Description |
|-------|------|----------|-------------|-------------|
| `provider` | string | Yes | 1-50 chars | Provider identifier (e.g., `openai`, `anthropic`, `azure`) |
| `key_alias` | string | Yes | 1-100 chars | Friendly name for this key |
| `api_key` | string | Yes | 8+ chars | Raw API key (stored encrypted, never returned) |
| `weight` | integer | No | 1-100, default=1 | Selection weight for load balancing |
| `region` | string | No | `us` (default), `eu`, `ap`, `global` | Data residency region for this key |

**Response (201 Created):**

```json
{
  "id": "550e8400-e29b-41d4-a716-446655440000",
  "provider": "openai",
  "key_alias": "Production Key 1",
  "key_prefix": "sk-abc1…",
  "weight": 5,
  "is_active": true,
  "created_at": "2026-03-17T10:30:00Z"
}
```

Note: The raw API key is encrypted and never returned. The response includes only a masked prefix (`key_prefix`).

## Listing Provider Keys

List all provider keys for the organization:

```bash
curl -X GET http://localhost:8000/api/v1/provider-keys \
  -H "Authorization: Bearer YOUR_ACCESS_TOKEN"
```

**Response:**

```json
[
  {
    "id": "550e8400-e29b-41d4-a716-446655440000",
    "provider": "openai",
    "key_alias": "Production Key 1",
    "key_prefix": "sk-abc1…",
    "weight": 5,
    "is_active": true,
    "created_at": "2026-03-17T10:30:00Z"
  },
  {
    "id": "660e8400-e29b-41d4-a716-446655440001",
    "provider": "openai",
    "key_alias": "Production Key 2",
    "key_prefix": "sk-def2…",
    "weight": 3,
    "is_active": true,
    "created_at": "2026-03-17T10:35:00Z"
  }
]
```

## Circuit Breaker (Provider Key Health)

When `CIRCUIT_BREAKER_ENABLED=true`, the gateway tracks consecutive 429/5xx failures per provider key. After `CIRCUIT_BREAKER_FAILURE_THRESHOLD` failures, the key is **open** and skipped from selection for `CIRCUIT_BREAKER_COOLDOWN_SECONDS`. On success, the failure count resets.

**API response:** `GET /api/v1/provider-keys` includes `circuit_open_until` (Unix timestamp when the circuit closes) when the circuit is open. If null or in the past, the key is **closed**.

**Dashboard:** The Provider Keys page shows a **Circuit** column: **Open** (amber badge with tooltip: time until close) or **Closed**. This helps ops understand why traffic shifted away from a key.

## Weighted Load Balancing

When multiple provider keys exist for the same provider, requests are distributed using weighted random selection.

**Example:** Two OpenAI keys with weights 5 and 3

```json
[
  {
    "provider": "openai",
    "key_alias": "Key 1",
    "weight": 5
  },
  {
    "provider": "openai",
    "key_alias": "Key 2",
    "weight": 3
  }
]
```

Distribution: Key 1 gets ~62% of requests, Key 2 gets ~38% of requests.

### Adaptive Load Balancing

When `ADAPTIVE_LB_ENABLED=true`, the gateway samples latency and error rate per provider key from `request_logs` (last N minutes, configurable via `ADAPTIVE_LB_SAMPLE_MINUTES`). Effective weights are adjusted: keys with higher p99 latency or error rate receive lower effective weight, down to a floor (`ADAPTIVE_LB_WEIGHT_FLOOR`, default 0.1).

- **Sampling job:** Runs every `ADAPTIVE_LB_SAMPLE_MINUTES`; aggregates latency percentiles and error rate (429, 5xx) per `provider_key_id`
- **Storage:** Redis keys `adaptive:{key_id}:latency_p99` and `adaptive:{key_id}:error_rate` with TTL
- **Selection:** During key selection, `base_weight * health_factor` is used; health penalizes high latency and errors
- **Requires:** `provider_key_id` in request logs (populated when using org-level provider keys)

## Router Strategies

The primary key selection strategy is configurable via `ROUTER_STRATEGY` or per-org `settings.router.strategy`:

| Strategy | Description |
|----------|-------------|
| `simple_shuffle` | Weighted random selection (default) |
| `round_robin` | Rotate through keys in order; uses Redis counter `rl:rr:{org_id}:{provider}` |
| `lowest_latency` | Currently falls back to weighted random; full p95-based selection requires `provider_key_id` in request logs |

**Environment variable:**

```bash
ROUTER_STRATEGY=round_robin
```

**Per-org override** (in organization `settings`):

```json
{
  "router": {
    "strategy": "round_robin"
  }
}
```

To adjust distribution, update the weight:

```bash
curl -X PATCH http://localhost:8000/api/v1/provider-keys/{key_id} \
  -H "Authorization: Bearer YOUR_ACCESS_TOKEN" \
  -H "Content-Type: application/json" \
  -d '{
    "weight": 10
  }'
```

## Model Pattern Routing

Direct specific models to specific provider keys using fnmatch patterns. This is useful when:

- Different models are hosted on different provider accounts
- You want gpt-6.1-sol on one key and gpt-6-luna on another
- A provider key has quota limits per model

### Pattern Syntax

Uses standard fnmatch glob syntax:

| Pattern | Matches |
|---------|---------|
| `openai/gpt-6.1-sol` | Exact match: `openai/gpt-6.1-sol` |
| `openai/gpt-6*` | All gpt-6 variants: `openai/gpt-6.1-sol`, `openai/gpt-6-luna`, etc. |
| `openai/*` | All OpenAI models |
| `*/embedding*` | Embedding models from any provider |
| `*` | All models (default if patterns empty) |

### Configuration

When creating or updating a provider key, include `model_patterns`:

```bash
curl -X POST http://localhost:8000/api/v1/provider-keys \
  -H "Authorization: Bearer YOUR_ACCESS_TOKEN" \
  -H "Content-Type: application/json" \
  -d '{
    "provider": "openai",
    "key_alias": "Sol Only Key",
    "api_key": "sk-...",
    "weight": 5,
    "model_patterns": ["openai/gpt-6.1-sol*"]
  }'
```

Currently, `model_patterns` is not exposed in the PATCH request schema but is set during creation. To change patterns, delete and recreate the key.

### Routing Logic

When a request comes in for a model:

1. **Find all active keys** for the provider with weight > 0
2. **Filter by model pattern:**
   - If any keys match the model pattern, use only matching keys
   - If no keys match the pattern, use all keys (fallback)
3. **Select by weight:** Randomly choose from the candidate set weighted by their weights
4. **Use the key:** Decrypt the selected key's `api_key_encrypted` and forward to LiteLLM

**Example:** Request for `openai/gpt-6.1-sol`

Keys available:
- Key A: pattern=`["openai/gpt-6.1-sol*"]`, weight=5 ← matches
- Key B: pattern=`["openai/gpt-6-luna*"]`, weight=3 ← doesn't match
- Key C: pattern=`[]`, weight=2 ← no pattern (catch-all)

Routing: 100% chance to use Key A (only match) instead of falling back to all keys.

## Updating Provider Keys

Update provider key metadata (alias, weight, active status):

```bash
curl -X PATCH http://localhost:8000/api/v1/provider-keys/{key_id} \
  -H "Authorization: Bearer YOUR_ACCESS_TOKEN" \
  -H "Content-Type: application/json" \
  -d '{
    "key_alias": "Updated Name",
    "weight": 8,
    "is_active": true
  }'
```

**Request Fields (all optional):**

| Field | Type | Constraints | Description |
|-------|------|-------------|-------------|
| `key_alias` | string | 1-100 chars | Friendly name |
| `weight` | integer | 1-100 | Selection weight |
| `is_active` | boolean | — | Whether key is usable |

**Response:** Updated ProviderKeyResponse (same as create response)

Note: You cannot update the raw API key via PATCH. Use key rotation instead.

## Key Rotation

Rotate a provider key to re-encrypt it with a fresh Fernet token (zero-downtime):

```bash
curl -X POST http://localhost:8000/api/v1/provider-keys/{key_id}/rotate \
  -H "Authorization: Bearer YOUR_ACCESS_TOKEN"
```

**Response:**

```json
{
  "rotated": true,
  "key_id": "550e8400-e29b-41d4-a716-446655440000"
}
```

**What happens:**

1. The plaintext API key is decrypted
2. It's re-encrypted with a fresh Fernet token
3. The new ciphertext replaces the old one in the database
4. The plaintext value itself never changes (same API key with provider)
5. Requests continue seamlessly (zero-downtime)

**When to rotate:**

- Quarterly security rotation (best practice)
- After an encryption key rollover
- For SOC 2 CC9.2 compliance (vendor risk management)
- No need to notify the provider — the key value is unchanged

## Disabling a Provider Key

Prevent a key from being used without deleting it:

```bash
curl -X PATCH http://localhost:8000/api/v1/provider-keys/{key_id} \
  -H "Authorization: Bearer YOUR_ACCESS_TOKEN" \
  -H "Content-Type: application/json" \
  -d '{
    "is_active": false
  }'
```

The key record remains in the database (for audit) but is excluded from routing (`is_active` check).

## Deleting a Provider Key

Permanently remove a provider key:

```bash
curl -X DELETE http://localhost:8000/api/v1/provider-keys/{key_id} \
  -H "Authorization: Bearer YOUR_ACCESS_TOKEN"
```

**Response:** `204 No Content`

The key is permanently deleted. Audit logs retain the fact that it existed.

## Provider Fallback

If no provider keys are configured for a provider, OpenProxyAI falls back to environment variables:

| Provider | Environment Variable |
|----------|----------------------|
| `openai` | `OPENAI_API_KEY` |
| `anthropic` | `ANTHROPIC_API_KEY` |
| `azure` | `AZURE_API_KEY` |

Fallback is used only if:

1. No `LLMProviderKey` records exist for the provider, OR
2. All existing keys are inactive (`is_active = false`), OR
3. All existing keys have weight 0

Recommendation: For production, always use provider keys (database) instead of relying on environment variable fallback.

## Multi-Provider Routing

Configure keys for multiple providers simultaneously:

```json
[
  {
    "provider": "openai",
    "key_alias": "OpenAI Production",
    "weight": 5,
    "is_active": true
  },
  {
    "provider": "anthropic",
    "key_alias": "Anthropic Production",
    "weight": 5,
    "is_active": true
  },
  {
    "provider": "azure",
    "key_alias": "Azure Internal",
    "weight": 3,
    "is_active": true
  }
]
```

Requests for `openai/gpt-6.1-sol` use the OpenAI key, while `anthropic/claude-sonnet-5-5` uses the Anthropic key, and so on.

## Data Residency & Regional Routing

Provider keys can be tagged with a `region` to enforce data residency. When an organization has `data_region` set (e.g., `eu`), only provider keys with a matching region or `region = 'global'` are eligible for routing.

### Region Values

| Region | Meaning |
|--------|---------|
| `us` | United States (default) |
| `eu` | European Union |
| `ap` | Asia-Pacific |
| `global` | Available to all regions |

### Example: EU Data Residency

```bash
# Create an EU-only key
curl -X POST http://localhost:8000/api/v1/provider-keys \
  -H "Authorization: Bearer YOUR_ACCESS_TOKEN" \
  -H "Content-Type: application/json" \
  -d '{
    "provider": "openai",
    "key_alias": "OpenAI EU (Azure Sweden)",
    "api_key": "sk-...",
    "weight": 5,
    "region": "eu"
  }'
```

If the org's `data_region = 'eu'`:
- Keys with `region = 'eu'` are eligible
- Keys with `region = 'global'` are eligible
- Keys with `region = 'us'` or `region = 'ap'` are **excluded**

Set an org's data region via the Organization Settings page or `PATCH /api/v1/organizations/current`:

```json
{
  "data_region": "eu"
}
```

## Error Handling

### No Keys Available

```
HTTP 400 Bad Request

{
  "error": "invalid_request_error",
  "detail": "No provider keys available for provider 'openai'"
}
```

Configure at least one active provider key or set the environment variable fallback.

### Invalid Model Format

```
HTTP 400 Bad Request

{
  "error": "invalid_model",
  "detail": "Model not supported"
}
```

Model must be in the format `provider/model-name` (e.g., `openai/gpt-6.1-sol`).

## Permissions

Only users with role `admin` can:

- Create provider keys (`POST /api/v1/provider-keys`)
- Update provider keys (`PATCH /api/v1/provider-keys/{key_id}`)
- Rotate provider keys (`POST /api/v1/provider-keys/{key_id}/rotate`)
- Delete provider keys (`DELETE /api/v1/provider-keys/{key_id}`)

Users with role `developer` or `viewer` can only list keys.

Attempting to create/update without admin role returns:

```
HTTP 403 Forbidden

{
  "detail": "Only admins can manage provider keys"
}
```
