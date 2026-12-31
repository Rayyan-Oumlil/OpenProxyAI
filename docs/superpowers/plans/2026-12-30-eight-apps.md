# Eight Product Apps Implementation Plan

> **Superseded 2026-12-30:** one app with modules, not eight apps.

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 8 product apps with their own UI and address, next to the Gateway console, on one backend.

**Architecture:** One package (`admin-console`), built as a Vite multi-page app: one HTML entry per product, all importing the same components. Same origin, so one sign-in covers every app. No new repos, no copied code.

**Tech Stack:** Vite multi-page, React, React Router (`basename` per app), nginx/Vercel rewrites, vitest, Playwright.

**Spec:** the apps listed below. Replaces Tasks 4 to 6 of `2026-12-30-product-modules.md`; Tasks 1 to 3 (backend on/off per customer) stand.

## The apps

| Address | App | Pages at start |
|---|---|---|
| `/` | Gateway console | everything not listed below, plus login and the launcher at `/platform` |
| `/governance/` | Workforce Governance | home, analytics query |
| `/dlp/` | Omni DLP | home, policy plugins |
| `/observability/` | 360 Observability | home, request logs, request trace, provider health |
| `/intelligence/` | Conversation Intelligence | home, scores, evaluators |
| `/foundry/` | Knowledge Foundry | home, datasets |
| `/assurance/` | Assurance and Investigation | home, eval runs, experiments |
| `/aidr/` | AI Detection and Response | "Planned" |
| `/factory/` | AI Factory | "Planned" |

## Global Constraints

- One `package.json`, one `npm run build`. No workspace packages and no new repository.
- One origin for all apps. Sign-in happens only in the Gateway console.
- A move between apps is a full page load (`<a href>` or `location.assign`), never a React Router `Link`.
- A `planned` app shows no numbers and no sample data.
- Locked apps (module off for the org) show the locked message; the server still enforces access.
- No Claude or AI attribution in commits.

## Review Focus

- Refresh on a deep link (`/foundry/datasets`) must load that app, not the Gateway.
- Signed-out visit to an app: goes to login, then back. A `next` value that is not one of the 8 addresses is ignored (open redirect).
- A shared component linking to `/logs` inside an app with a `basename` must not produce a dead page.
- Old bookmarks (`/datasets`, `/scores`, ...) must redirect to the new app.
- Signing out in one app signs out the others on their next request.

---

### Task 1: App shell and one working app (Omni DLP)

**Files:**
- Create: `admin-console/dlp/index.html`, `src/apps/ProductApp.tsx`, `src/apps/mount.tsx`, `src/apps/dlp.tsx`, `src/apps/registry.ts`
- Modify: `vite.config.ts` (`build.rollupOptions.input`, dev history fallback), `src/features/layout/AdminLayout.tsx` (takes the product as a prop), `src/main.tsx` (use `mount`)
- Test: `src/apps/ProductApp.test.tsx`, `e2e/apps.spec.ts`

**Interfaces:**
- Produces: `registry.ts`: `AppDef { key: string; slug: string; name: string; accent: string; pages: { path: string; label: string; icon: LucideIcon; element: ReactNode }[] }`, `APPS: AppDef[]`; `mount(node: ReactNode): void` (the providers now in `main.tsx`); `<ProductApp app={AppDef} />` using `BrowserRouter basename={"/" + slug}`, reusing `ProductHome`, `ModuleGate` and `AdminLayout`.
- Signed out: `location.assign("/?next=/" + slug + "/")`.

- [ ] **Step 1: Write failing tests**: home renders at the app root; sidebar lists only this app's pages; signed out calls `location.assign` with `/?next=/dlp/`; e2e: reloading `/dlp/policy-plugins` shows the DLP app.
- [ ] **Step 2: Run** `npm test && npx playwright test apps`. Expected: FAIL.
- [ ] **Step 3: Implement.** The accent sets one CSS variable on the app root.
- [ ] **Step 4: Run** both again plus `npm run build`; `dist/dlp/index.html` exists. Expected: PASS.
- [ ] **Step 5: Commit** `feat: add the DLP app`

### Task 2: Serving and sign-in return

**Files:**
- Modify: `admin-console/nginx.conf`, `vercel.json`, `src/features/auth/LoginPage.tsx`, `src/App.tsx`
- Test: `src/features/auth/next.test.ts`

**Interfaces:**
- Produces: `safeNext(search: string): string | null`, returning only `/<slug>/` for a slug in `APPS`.
- nginx: `location /<slug>/ { try_files $uri /<slug>/index.html; }` per app, keeping the security headers. Vercel: one rewrite per app before the catch-all.

- [ ] **Step 1: Write failing tests**: `safeNext("?next=/dlp/")` is `/dlp/`; `//evil.com`, `https://evil.com`, `/dlp/../x` and an unknown slug are all `null`.
- [ ] **Step 2: Run** `npm test`. Expected: FAIL.
- [ ] **Step 3: Implement**, including password, SSO and SAML sign-in paths.
- [ ] **Step 4: Run** `docker build -t console admin-console`, run it, and request a deep link in each app. Expected: that app's HTML, with the headers.
- [ ] **Step 5: Commit** `feat: serve product apps and return to them after sign-in`

### Task 3: The other seven apps

**Files:**
- Create: `<slug>/index.html` and `src/apps/<slug>.tsx` for each
- Modify: `registry.ts`, `vite.config.ts`, `nginx.conf`, `vercel.json`, `src/App.tsx` (redirect old module URLs), `src/features/layout/nav.ts` (module pages leave the Gateway sidebar)
- Test: `src/apps/registry.test.ts`, `e2e/apps.spec.ts`

- [ ] **Step 1: Write failing tests**: every app's deep link loads it; `/datasets` lands on `/foundry/datasets`; `governance` and `observability` resolve `/logs/:id`; `aidr` and `factory` call no data endpoint.
- [ ] **Step 2: Run.** Expected: FAIL.
- [ ] **Step 3: Implement** from the apps table, reusing the existing page components unchanged.
- [ ] **Step 4: Run** `npm test && npm run build && npm run test:e2e`. Expected: PASS.
- [ ] **Step 5: Commit** `feat: add the remaining product apps`

### Task 4: Launcher

**Files:**
- Modify: `src/features/platform/PlatformPage.tsx`, `ProductSwitcher.tsx`, `src/features/layout/CommandPalette.tsx`
- Test: `src/features/platform/pages.test.tsx`

- [ ] **Step 1: Write failing tests**: each card is a plain link to its app's address; the switcher calls `location.assign`; a locked app is marked.
- [ ] **Step 2: Run** `npm test`. Expected: FAIL.
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run** all tests and the build, then click through all 9 apps in a browser, in demo mode.
- [ ] **Step 5: Commit** `feat: launch product apps from the platform page`

---

## Known limits

- Demo mode keeps its made-up data in memory, so edits reset when you move between apps.
- One build means one release for all apps. Splitting releases is possible later if a customer needs it.
- The apps start small (1 to 4 screens). New features in each are separate plans.
