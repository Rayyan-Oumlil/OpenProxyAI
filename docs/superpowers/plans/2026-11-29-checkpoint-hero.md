# Checkpoint Hero Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Animate the existing home page diagram with GSAP and add a request console that shows a request being stopped or allowed.

**Architecture:** Pure modules decide (detector, wire geometry); React renders text; one hook owns every GSAP timeline. The verdict never depends on animation being available.

**Tech Stack:** React 19, TypeScript, Vite 7, GSAP 3.15 (`MotionPathPlugin`), Vitest (new), Playwright (in `admin-console`).

**Spec:** `docs/superpowers/specs/2026-11-29-checkpoint-hero-design.md`

**Visual reference:** `web-app/mockup-checkpoint.html` and `web-app/mockup-checkpoint.js` (approved by the owner). Copy the console's CSS and timeline values from them. Delete both in Task 4.

## Global Constraints

- The diagram at rest looks as it does today; `ProvidersPage` keeps the still diagram.
- No new runtime dependency. GSAP is imported dynamically, as in `src/lib/useSiteMotion.ts`.
- No network call on send. Typed text is never logged, tracked or stored. The input has no `name` attribute.
- User text reaches the DOM as text only (no `dangerouslySetInnerHTML`, no `innerHTML`).
- Detection matches `backend/app/services/pii_detection.py`.
- Moving elements are `aria-hidden`; the audit record is `aria-live="polite"`.
- `prefers-reduced-motion`: still diagram, immediate verdict, no auto-send.
- Copy, verbatim: tabs `Customer SSN`, `Card number`, `Rewrite`; placeholder `Type a request…`; idle record `Audit record: send a request to write the first line.`; note `Simulated sample rule. Stays in your browser.`; badges `Checking`, `Stopped`, `Allowed`.
- Branch `feat/checkpoint-hero`. Commit locally, do not push. No attribution lines in commits. Run `/verify` before each code commit.
- Never stage `docs/superpowers/`, `.claude/`, `web-app/.claude/`, `scripts/bench_overhead.py`, or the three already-deleted files under `docs/`.

## Review Focus

1. Sending again mid-animation: only the last request's verdict shows; no stuck pill or red gate (Task 4).
2. Empty or whitespace input: nothing happens, no record number used (Task 3).
3. Non-ASCII digits, and an accented letter before an email: same answer as the Python detector (Task 1).
4. HTML typed into the input: shown as text (Task 3).
5. Resize or rotate mid-animation: wires and motion stay aligned, no horizontal overflow (Task 4).

---

### Task 1: Detector and test runner

**Files:**
- Create: `web-app/src/lib/piiDetect.ts`, `web-app/src/lib/piiDetect.test.ts`
- Modify: `web-app/package.json` (add `"test": "vitest run"`), `.github/workflows/ci.yml` (job `web-app`: add `- run: npm test` before build)

**Interfaces (Produces):**
```ts
export type PiiKind = 'email' | 'ssn' | 'payment_card';
export interface Segment { text: string; redacted: boolean }
export function normalize(text: string): string;
export function luhnValid(digits: string): boolean;
export function entities(text: string): PiiKind[];       // distinct, order: email, ssn, payment_card
export function redactSegments(text: string): Segment[]; // no hit: [{ text: original, redacted: false }]
```

- [ ] **Step 1:** `git switch -c feat/checkpoint-hero`, then in `web-app`: `npm install -D vitest@^3.2.4`.
- [ ] **Step 2: Write the failing tests.** Port every case of `backend/tests/test_pii_detection.py` (both parametrized tables, order, Luhn, redaction, untouched text, normalization) with `test.each`. Keep the invisible characters as `​`, `­`, `‮`, `﻿` escapes. Redaction is asserted by joining segments with `[REDACTED]` for redacted ones. Add:
```ts
test('matches Python on non-ASCII input', () => {
  expect(entities('card ٤١١١١١١١١١١١١١١١')).toEqual(['payment_card']); // Arabic-Indic digits
  expect(entities('éjane@example.com')).toEqual([]);                    // no word boundary after é
  expect(entities('ssn ١٢٣-٤٥-٦٧٨٩')).toEqual([]);                      // Python rejects as not issuable
});
```
Before porting, confirm those three expectations against the Python module: `cd backend && python -c "from app.services import pii_detection as p; ..."`. If Python disagrees, Python wins.
- [ ] **Step 3:** `npm test`. Expected: FAIL, module not found.
- [ ] **Step 4: Implement.** Same regexes and card-grouping loop as Python, with `u` flag. Two differences JavaScript forces:
  - `\b` is ASCII-only. With `W = [\p{L}\p{N}_]`, use `(?:(?<=W)(?!W)|(?<!W)(?=W))`.
  - `\d` is ASCII-only. Card runs and digit lookarounds use `\p{Nd}`; a digit's value is its offset from the start of its Unicode block (walk back while the previous code point is `Nd`, then mod 10). SSN groups stay ASCII.
- [ ] **Step 5:** `npm test && npm run lint && npm run build`. Expected: all pass.
- [ ] **Step 6:** Commit `feat(site): browser port of the built-in PII detector`.

### Task 2: Shared wire geometry

**Files:**
- Create: `web-app/src/lib/flowGeometry.ts`, `web-app/src/lib/flowGeometry.test.ts`
- Modify: `web-app/src/components/FlowDiagram.tsx`

**Interfaces (Produces):**
```ts
export type SourceId = 'people' | 'apps' | 'agents';
export type DestId = 'models' | 'tools' | 'else';
export function wirePath(id: SourceId | DestId, width?: number, height?: number): string; // defaults 100, 100
```
`FlowDiagram` DOM hooks: `data-node="<id>"` on the six chips, `data-flow-gate` on the 76px centre box, `data-flow-tile` on the icon's `rect`.

- [ ] **Step 1: Failing test.**
```ts
expect(wirePath('apps')).toBe('M8 50 L50 50');
expect(wirePath('apps', 200, 100)).toBe('M16 50 L100 50');
expect(wirePath('people')).toBe('M8 14 C32 14 30 50 50 50');
expect(wirePath('else', 200, 200)).toBe('M100 100 C140 100 136 172 184 172');
```
- [ ] **Step 2:** `npm test`. Expected: FAIL.
- [ ] **Step 3: Implement** using the six paths currently written in `FlowDiagram.tsx` as the point data. Draw the diagram's wires from `wirePath(id)`; keep classes, colours and dash styles; add the data attributes.
- [ ] **Step 4:** `npm test && npm run build`; screenshot `/` and `/providers` before and after. Expected: identical.
- [ ] **Step 5:** Commit `refactor(site): share the diagram's wire geometry`.

### Task 3: Request console (verdict without motion)

**Files:**
- Create: `web-app/src/components/RequestConsole.tsx`, `web-app/src/components/CheckpointDemo.tsx`, `web-app/src/checkpoint.css` (import next to `design.css`)
- Modify: `web-app/src/sections/HeroSection.tsx` (`<FlowDiagram />` becomes `<CheckpointDemo />`; `PolicySimulator` stays)
- Test: `admin-console/e2e/website.spec.ts`

**Interfaces:**
- Consumes: `entities`, `redactSegments` (Task 1).
- Produces:
```ts
export interface FlowRequest { blocked: boolean; label: string } // label: first kind's name, or 'clean'
export type PlayFlow = (request: FlowRequest, onVerdict: () => void) => void;
interface RequestConsoleProps { play: PlayFlow }
```
In this task `CheckpointDemo` passes `(_, onVerdict) => onVerdict()`.

Kind names: `Email address`, `Social Security number`, `Payment card number`. Samples, in tab order: `Summarize the claim for policyholder 123-45-6789`, `Refund the card 4111 1111 1111 1111`, `Make this reply friendlier`. Record: badge, `Sample 0001` counter, redacted sentence, `found <names | nothing sensitive>`, `reached the model <no | yes>`. Input `maxLength={200}`, `autoComplete="off"`, `aria-label="Type a request"`; send button `aria-label="Send request"`, `data-track="demo_send"`.

- [ ] **Step 1: Failing e2e tests** (a `test.describe` with `reducedMotion: 'reduce'`, at 1280 wide):
```ts
const record = page.getByTestId('audit-record');
await expect(record).toContainText('send a request to write the first line'); // no auto-send under reduced motion
const input = page.getByRole('textbox', { name: 'Type a request' });
await expect(input).not.toHaveAttribute('name', /.*/);
await input.fill('   '); await input.press('Enter');
await expect(record).toContainText('send a request to write the first line');
const requests: string[] = []; page.on('request', r => requests.push(`${r.method()} ${r.url()}`));
await input.fill('mail jane@example.com now'); await input.press('Enter');
await expect(record).toContainText('Stopped');
await expect(record).toContainText('Sample 0001');
await expect(record).not.toContainText('jane@example.com');
expect(requests.filter(r => r.startsWith('POST') || r.includes('jane'))).toEqual([]);
await input.fill('<img src=x onerror=alert(1)>'); await input.press('Enter');
await expect(record).toContainText('<img src=x onerror=alert(1)>');
await expect(record.locator('img')).toHaveCount(0);
await expect(record).toContainText('Allowed');
```
- [ ] **Step 2:** `cd admin-console && npx playwright test e2e/website.spec.ts`. Expected: new test FAILS.
- [ ] **Step 3: Implement.** Port markup and CSS from the mockup, scoped under a `.checkpoint` class. The record has `data-testid="audit-record"`.
- [ ] **Step 4:** Rerun e2e, then `npm test && npm run lint && npm run build` in `web-app`. Expected: all pass, including the existing overflow tests at 320, 390, 768 and 1280.
- [ ] **Step 5:** Commit `feat(site): request console with audit record on the home page`.

### Task 4: GSAP motion

**Files:**
- Create: `web-app/src/lib/useFlowMotion.ts`
- Modify: `web-app/src/components/CheckpointDemo.tsx`, `web-app/src/components/FlowDiagram.tsx` (optional `live` prop adds `aria-hidden` shockwave and pill elements), `web-app/src/checkpoint.css`, `web-app/src/components/RequestConsole.tsx` (auto-send)
- Delete: `web-app/mockup-checkpoint.html`, `web-app/mockup-checkpoint.js`, `docs/superpowers/mockups/`
- Test: `admin-console/e2e/website.spec.ts`

**Interfaces:**
- Consumes: `wirePath` and data hooks (Task 2), `PlayFlow` (Task 3).
- Produces: `export function useFlowMotion(root: RefObject<HTMLDivElement | null>): PlayFlow;`

Behaviour:
- Ambient dots, one per source, going to `models` or `tools`; paused while the diagram is offscreen.
- `play`: first completes any running timeline (`progress(1)`) and resets tile, gate and pill; then follows the mockup's timeline. Pill source is `people`; destination `else` if blocked, otherwise `models`. `onVerdict` fires when the pill reaches the gate.
- Chips already carry a CSS bob animation that overrides transforms, so highlight them by toggling a `flow-hit` class that sets the CSS `scale` property with a transition. Do not tween chip transforms.
- Reduced motion, GSAP not yet loaded, or import failure: call `onVerdict` immediately.
- `ResizeObserver` on the diagram: finish the running timeline and rebuild paths with `wirePath(id, width, height)`.
- Auto-send the first sample once, 1.8 s after mount, only if the visitor has not typed or clicked and motion is allowed.
- Under 520px the pill is smaller and offset above the destination chip.
- All timelines, observers and timers are removed on unmount.

- [ ] **Step 1: Failing e2e tests** (motion on):
```ts
const tab = (name: string) => page.getByRole('button', { name, exact: true });
await tab('Customer SSN').click();
await tab('Rewrite').click();                     // mid-animation
await expect(record).toContainText('Allowed');
await page.waitForTimeout(3500);
await expect(record).not.toContainText('Stopped');
await expect(page.locator('[data-flow-packet]')).toHaveCSS('opacity', '0');
await expect(page.locator('[data-flow-tile]').first()).toHaveAttribute('style', /^(?!.*179, 54, 31).*$/);
await tab('Card number').click();
await page.setViewportSize({ width: 375, height: 812 });
await expect(record).toContainText('Stopped');
expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(375);
```
and assert a `[data-flow-dot]` element exists (this one fails before the hook exists).
- [ ] **Step 2:** Run the e2e spec. Expected: new test FAILS.
- [ ] **Step 3: Implement** the hook; mark the pill `data-flow-packet` and dots `data-flow-dot`.
- [ ] **Step 4:** Rerun e2e; `npm test && npm run lint && npm run build`. Expected: all pass.
- [ ] **Step 5: Real browser check** on `npm run preview` (prerendered build): desktop and 375px screenshots, keyboard only, reduced motion, console free of errors and hydration warnings, `/providers` unchanged.
- [ ] **Step 6:** Delete the mockups. Commit `feat(site): animate the checkpoint diagram with GSAP`.
