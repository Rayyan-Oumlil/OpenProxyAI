# Checkpoint hero: design

Approved by the owner on 2026-11-29, with both demos kept.

## Intent
The home page should be memorable and let a visitor see a request pass or be stopped. The audience stays security and compliance buyers.

## What changes
The existing hero diagram stays (panel, chips, gate, colours). It comes alive with GSAP and gets an input.

```
 headline, subtitle, buttons (unchanged)
 ┌──────────────────────────────────────────────┐
 │ People ┄┄┄●┄┄┐              ┌┄┄ Approved models │
 │ Apps ┄┄┄┄┄┄┄┄┤   [ gate ]   ├┄┄ Approved tools  │
 │ AI agents ┄┄┄┘              └┄┄ Everything else │
 │  [ Customer SSN | Card number | Rewrite ]       │
 │  [ Type a request…                        (↑) ] │
 │  ■ STOPPED                          Sample 0001 │
 │    Policyholder [REDACTED]                      │
 │    found … · reached the model: no              │
 ├──────────────────────────────────────────────┤
 │ existing policy simulator (unchanged)            │
 └──────────────────────────────────────────────┘
```

The request bar is a frosted panel: segmented sample tabs, one input with an inside send button and a scan beam, and a dark audit record.

Motion: the card keeps its existing rise-in; ambient dots travel the wires; a sent request travels as a labelled pill to the gate. Stopped: the gate turns red, shakes, sends a shockwave, and the pill goes to "Everything else". Allowed: it goes to "Approved models".

## Goals
- The diagram looks at rest like it does today.
- Sending shows the outcome in motion and in text.
- Works at 375px wide without overlapping chips.

## Non-goals
Replacing the diagram or the simulator, mascot, new product claims, other pages, dark mode, a live backend.

## Anti-goals
- A visitor believes their text was checked by the real gateway or left their browser.
- The page flags or misses something differently from the product's default detector.
- Motion that ignores "reduce motion", or content hidden when animation cannot run.

## Constraints
- **GSAP** (already a dependency) with `MotionPathPlugin`, loaded lazily as `useSiteMotion` does.
- **Detection:** TypeScript port of `backend/app/services/pii_detection.py` (email, SSN, payment card, with its normalization, Luhn and SSN rules). Parity tests use the Python tests' cases.
- **Honesty and privacy:** labelled "Simulated"; no network call; typed text never logged, tracked or stored. The audit record shows the visitor's own sentence with every match replaced by `REDACTED`; matched values are never shown there.
- **Prerender:** chips and text are in the static HTML; wires and motion start after mount.
- **Accessibility:** moving parts are `aria-hidden`; input has a label; verdict is `aria-live`; keyboard works.
- **Reduced motion:** today's still diagram; sending shows the verdict at once.
- The gate keeps the diagram's current icon.
- The Providers page keeps the still diagram.

## Approaches
| Option | Result |
|---|---|
| New canvas scene replacing the diagram | Rejected by owner: less polished than today's |
| Gatekeeper mascot | Not chosen: credibility risk |
| **Animate the existing diagram with GSAP (current)** | Keeps what already looks good; adds the interaction |

## Parts
| Part | Does |
|---|---|
| `lib/piiDetect.ts` | Pure detector |
| `components/FlowDiagram.tsx` | Unchanged look; exposes refs, optional live mode |
| `lib/useFlowMotion.ts` | Measures wires, runs GSAP timelines, cleans up |
| `lib/flowGeometry.ts` | Wire shapes, shared by drawing and motion |
| `components/RequestConsole.tsx` | Samples, input, audit record |
| `components/CheckpointDemo.tsx` | Joins diagram and console |

## Testing
Vitest (new dev dependency) for the detector. Build and lint pass. Real browser: desktop, phone, reduced motion, keyboard, console clean, no request on Send.

## Left to the builder
Timing, easing, sample sentences.
