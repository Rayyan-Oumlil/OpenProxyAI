# Product Modules Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Present OpenProxyAI as a gateway plus 8 named modules that can be turned on per customer and shown in the console.

**Architecture:** One backend, one console, one deployment. A registry (`app/modules.py`) says which modules exist, their honest status and which plan includes them. Console API routers and pages check it. No microservices, and no file moves: a module is a label on existing code.

**Tech Stack:** FastAPI, SQLAlchemy, Alembic, React, vitest.

**Spec:** eight service names, listed under "The modules".

## Roadmap

| Phase | What you get | Tasks / plan |
|---|---|---|
| 1. The platform look | One login, a product switcher, a dashboard per product, a Platform page with honest status. This is the version to demo. | Tasks 1 to 6 below |
| 2. Sellable core | Company monthly budget enforced; DLP detects secrets, masks before sending, warns | Separate plans (budget first) |
| 3. More ways in | Browser extension (with a first Shadow AI view), VS Code extension, employee chat page | One plan each |
| 4. Learn and watch | Automatic conversation scoring, drift alerts, dataset tiers, red teaming | One plan each |
| 5. AI Factory | Chatbot builder on company documents | Only if a customer asks and pays |

Phase 1 adds no new capability: it organizes and shows what exists.

## The modules

| Key | Name shown | Status | Existing code it covers | Gated today |
|---|---|---|---|---|
| (base) | Gateway | available | proxy, realtime, batches, keys, users, teams, models, MCP, playground, conversations, request logs, dashboard | never |
| `governance` | Workforce Governance | available | `routes/analytics_query.py`; page `/analytics-query` | yes |
| `dlp` | Omni DLP | in_progress | `routes/policy_plugins.py`; page `/policy-plugins` | yes |
| `observability` | 360 Observability | available | request logs and traces (part of Gateway) | no router of its own |
| `conversation_intelligence` | Conversation Intelligence | in_progress | `routes/scores.py`, evaluators router; pages `/scores`, `/evaluators` | yes |
| `knowledge_foundry` | Knowledge Foundry | in_progress | `routes/datasets.py`; page `/datasets` | yes |
| `assurance` | Assurance and Investigation | in_progress | eval runs router, `prompt_promotion.py`, `experiments.py`; pages `/eval-runs`, `/experiments` | yes |
| `aidr` | AI Detection and Response | planned | spending-spike alerts only | no |
| `ai_factory` | AI Factory | planned | nothing | no |

## Plan to module mapping (PROPOSED, this is a pricing decision to confirm)

| Plan | Modules |
|---|---|
| community | governance, observability |
| team, metered | community + dlp, conversation_intelligence |
| business | team + knowledge_foundry, assurance, aidr |
| enterprise | all |

## Global Constraints

- `MODULES_ENFORCED` defaults to `false`: every module is on, so current installs and the live server behave as they do today.
- Gating covers console pages and their management APIs only. It never covers gateway traffic, guardrail enforcement, budgets, rate limits or audit logging. A customer who loses the DLP module keeps the protections already configured.
- Entitlements are never writable through the public API. `organizations.settings` is admin-writable, so they do not go there.
- A refused module returns HTTP 402, `{"error": "module_not_enabled", "module": <key>}`.
- A module with status `planned` is never shown as working.
- No Claude or AI attribution in commits.

## Review Focus

- Org loses a module that has an active policy plugin: the plugin must keep running on requests.
- Unknown plan string: gets the community set, not everything and not nothing.
- Unknown key in `extra_modules`: ignored, no crash.
- Console served by an API without the `modules` field (older API, demo mode): show every page.
- Direct URL to a locked page: shows the locked page, not a broken one with failed requests.

---

### Task 1: Module registry and entitlement

**Files:**
- Create: `backend/app/modules.py`
- Modify: `backend/app/config.py` (add `MODULES_ENFORCED: bool = False`)
- Test: `backend/tests/test_modules.py`

**Interfaces:**
- Produces: `Module(key: str, name: str, status: Literal["available", "in_progress", "planned"], requires: tuple[str, ...])` (frozen dataclass); `MODULES: dict[str, Module]`; `PLAN_MODULES: dict[str, frozenset[str]]`; `enabled_modules(plan: str | None, extra: list[str] | None) -> frozenset[str]`.
- `requires`: `assurance` -> `("knowledge_foundry", "conversation_intelligence")`. Enabling a module also enables what it requires.

- [ ] **Step 1: Write the failing tests**

```python
import pytest

from app import modules
from app.config import settings


@pytest.fixture
def enforced(monkeypatch):
    monkeypatch.setattr(settings, "MODULES_ENFORCED", True)


def test_everything_is_on_when_not_enforced():
    assert modules.enabled_modules("community", None) == frozenset(modules.MODULES)


def test_plan_decides_when_enforced(enforced):
    assert modules.enabled_modules("community", None) == {"governance", "observability"}
    assert modules.enabled_modules("enterprise", None) == frozenset(modules.MODULES)


def test_unknown_plan_gets_community_and_unknown_extra_is_ignored(enforced):
    assert modules.enabled_modules("nope", ["not_a_module"]) == {"governance", "observability"}


def test_an_extra_module_brings_what_it_requires(enforced):
    enabled = modules.enabled_modules("community", ["assurance"])
    assert {"assurance", "knowledge_foundry", "conversation_intelligence"} <= enabled
```

- [ ] **Step 2: Run** `pytest tests/test_modules.py -v`. Expected: FAIL, no module `app.modules`.
- [ ] **Step 3: Implement the interfaces above**, using the two tables in this plan.
- [ ] **Step 4: Run** the same command. Expected: PASS.
- [ ] **Step 5: Commit** `feat: add product module registry`

### Task 2: Per-organization extras and API field

**Files:**
- Modify: `backend/app/models/organization.py`, `backend/app/schemas/organization.py`, `backend/app/routes/organizations.py` (`_organization_to_response`)
- Create: `backend/alembic/versions/a8v9w0x1y2z3_add_org_extra_modules.py` (`down_revision = "v7w8x9y0z1a2"`; run `alembic heads` first, another branch may have moved it)
- Test: `backend/tests/test_organizations.py`

**Interfaces:**
- Produces: column `organizations.extra_modules` JSONB, not null, server default `'[]'`; response field `modules: list[str]` (sorted result of `enabled_modules`).
- `OrganizationUpdateRequest` does not gain the field. An operator grants a pilot with SQL:
  `UPDATE organizations SET extra_modules = '["dlp"]' WHERE slug = '<slug>';`

- [ ] **Step 1: Write failing tests** `test_current_organization_lists_enabled_modules` (GET returns `modules` equal to all keys when not enforced) and `test_admin_cannot_grant_modules` (PATCH `{"extra_modules": ["assurance"]}` leaves `extra_modules == []`, `MODULES_ENFORCED` true).
- [ ] **Step 2: Run** `pytest tests/test_organizations.py -v`. Expected: the new tests FAIL.
- [ ] **Step 3: Add column, migration and response field.**
- [ ] **Step 4: Run** `alembic upgrade head` on a scratch Postgres, then the tests. Expected: PASS.
- [ ] **Step 5: Commit** `feat: expose enabled modules per organization`

### Task 3: Gate the management APIs

**Files:**
- Modify: `backend/app/modules.py`, `backend/app/main.py` (the `include_router` calls)
- Test: `backend/tests/test_module_gate.py`

**Interfaces:**
- Produces: `require_module(key: str)` returning a FastAPI dependency that takes `CurrentUser` and `get_db`, loads the organization and raises the 402 from Global Constraints.
- Apply with `include_router(..., dependencies=[Depends(require_module(key))])` to the routers in the modules table. All of them authenticate by JWT (`CurrentUser`), so API-key traffic is untouched.

- [ ] **Step 1: Write failing tests**, using `tests/db_helpers.Api` and `MODULES_ENFORCED` true on a community org:
  - `GET /api/v1/datasets` -> 402 with `module == "knowledge_foundry"`
  - same call with `MODULES_ENFORCED` false -> 200
  - same call with `extra_modules = ["knowledge_foundry"]` -> 200
  - `GET /api/v1/requests` -> 200 (base is never gated)
  - a configured policy plugin still blocks a gateway request on an org without `dlp`
- [ ] **Step 2: Run** `pytest tests/test_module_gate.py -v`. Expected: the 402 test FAILS with 200.
- [ ] **Step 3: Implement** `require_module(key: str)` and attach it.
- [ ] **Step 4: Run** `pytest`. Expected: all PASS.
- [ ] **Step 5: Commit** `feat: gate module management APIs`

### Task 4: Product switcher

**Files:**
- Modify: `admin-console/src/features/layout/nav.ts`, `AdminLayout.tsx`, `CommandPalette.tsx`, `commands.ts`, `admin-console/src/App.tsx`, `admin-console/src/api/types.ts`
- Create: `admin-console/src/features/platform/useModules.ts`, `ModuleGate.tsx`, `ProductSwitcher.tsx`
- Test: `features/platform/ModuleGate.test.tsx`, `ProductSwitcher.test.tsx`, `features/layout/commands.test.ts`

**Interfaces:**
- Consumes: `modules?: string[]` on `GET /api/v1/organizations/current`.
- Produces in `nav.ts`: `Product { key: string; name: string; home: string; groups: NavGroup[] }`; `PRODUCTS: Product[]` (`gateway` first, then the 8 in table order); `productForPath(pathname: string): Product` (unknown path -> gateway); `NAV_GROUPS` stays, as every product's groups flattened, so breadcrumbs keep working.
- Produces: `useModules(): { has(key?: string): boolean }` (true when `key` is undefined, data is loading, or `modules` is absent); `<ModuleGate module="...">`; `<ProductSwitcher />`; `navigationCommands(has: (key?: string) => boolean): Command[]`.
- Behavior: the sidebar lists only the current product's groups. The current product comes from the URL, so no existing URL changes. A locked product stays in the switcher with a lock, and opening it shows the locked message.
- Gateway keeps today's Overview, Models and providers, Tools and Settings pages. Module pages move out of it into their product, as in the modules table.

- [ ] **Step 1: Write failing tests**: `productForPath("/datasets").key === "knowledge_foundry"`; on `/datasets` the sidebar shows "Datasets" and not "API keys"; switcher lists 9 products; a locked one shows the locked message; absent `modules` renders children; `navigationCommands` omits `/datasets` without the module.
- [ ] **Step 2: Run** `npm test`. Expected: the new tests FAIL.
- [ ] **Step 3: Implement.** The switcher also has to work in the mobile drawer and the collapsed rail.
- [ ] **Step 4: Run** `npm test && npm run build`. Expected: PASS.
- [ ] **Step 5: Commit** `feat: add product switcher to the console`

### Task 5: Platform page (the showcase)

**Files:**
- Create: `admin-console/src/features/platform/PlatformPage.tsx`, `catalog.ts`
- Modify: `nav.ts` (item "Platform" in the Overview group), `App.tsx` (route `platform`)
- Test: `admin-console/src/features/platform/PlatformPage.test.tsx`

**Interfaces:**
- Consumes: `useModules()`.
- Produces: `catalog.ts` exporting `CATALOG: { key: string; name: string; status: "available" | "in_progress" | "planned"; summary: string }[]`, the 8 rows of the modules table in that order.

- [ ] **Step 1: Write failing tests**: 8 cards render; a `planned` card reads "Planned" even when the org has the module; a locked `available` card reads "Not in your plan".
- [ ] **Step 2: Run** `npm test`. Expected: FAIL.
- [ ] **Step 3: Implement** the page with the console's existing components.
- [ ] **Step 4: Run** `npm test && npm run build`, then open `/platform` in the running console and check it by eye.
- [ ] **Step 5: Commit** `feat: add platform overview page`

### Task 6: One dashboard per product

**Files:**
- Create: `admin-console/src/features/platform/ProductHome.tsx`, `homes.tsx`
- Modify: `nav.ts` (`home` of each product is `/p/<key>`; gateway stays `/`), `App.tsx` (route `p/:productKey`)
- Test: `features/platform/ProductHome.test.tsx`

**Interfaces:**
- Consumes: `PRODUCTS`, `ModuleGate`, `CATALOG` (Task 5) and existing endpoints only. No backend change.
- Produces: `<ProductHome />`, rendering `HOMES[productKey]`; unknown key redirects to `/`.

| Product | Dashboard shows | Source |
|---|---|---|
| Governance | spend by user and model, user activity | `/api/v1/analytics/overview`; reuse `CostBreakdown`, `UserActivity` |
| DLP | blocked requests and why | `/api/v1/analytics/policy`; reuse `RefusalReasons` |
| Observability | requests, errors, latency, recent problems | `/api/v1/analytics/overview`; reuse `RecentProblems` |
| Conversation Intelligence | score averages | `/api/v1/scores/summary` |
| Knowledge Foundry | datasets and item counts | `/api/v1/datasets` |
| Assurance | latest evaluation runs and pass rate | `/api/v1/eval-runs` |
| AIDR, AI Factory | "Planned", what it will do, no numbers | `CATALOG` |

- [ ] **Step 1: Write failing tests**: each available product renders its title and data from a mocked `apiClient`; an empty response shows an empty state; a failed request shows an error, not zeros; `aidr` and `ai_factory` render "Planned" and call no endpoint.
- [ ] **Step 2: Run** `npm test`. Expected: FAIL.
- [ ] **Step 3: Implement** with the console's existing components. No invented or sample numbers outside demo mode.
- [ ] **Step 4: Run** `npm test && npm run build`, then open each dashboard in the console and in demo mode and check by eye.
- [ ] **Step 5: Commit** `feat: add a dashboard per product`

---

## Not in this plan

- New features inside modules (DLP upgrade, scoring, AIDR, AI Factory): one plan each.
- Separate deployments. DLP is the first candidate, only if detection slows the gateway.
- Stripe prices per module.
- The company monthly budget fix, tracked separately and needed before selling governance.
