---
slug: compliance-templates-not-badges
title: "Compliance templates: policy configs, not badges"
tags: [product, security]
description: We shipped Healthcare, Finance, and Government policy templates this phase. Here's exactly what that means, and — just as importantly — what it doesn't.
topic: rules
cover: /img/blog/covers/compliance-templates-not-badges.svg
---

We shipped three compliance templates this phase — Healthcare, Finance, and Government — and the most important thing to say about them is what they're *not*: they're not a claim that OpenProxyAI holds any certification on your behalf. They're pre-built policy configurations you apply, review, and enforce yourself.

{/* truncate */}

## Why the distinction matters

It's common in this category to see a security page with a row of certification badges and fine print that, read carefully, describes a much narrower claim than the badge implies. We'd rather not do that. If you're evaluating OpenProxyAI for a regulated workload, the honest starting point is: **we don't currently hold SOC 2, ISO 27001, or HIPAA certification.** Full detail on where things actually stand is on the [Trust Center](/security/trust-center).

What we do have is a real, useful thing that's easy to describe accurately: three starting configurations that encode the policy decisions a Healthcare, Finance, or Government deployment usually needs to make anyway.

## What's actually in each one

All three switch the policy to `enforce`, turn on PII detection, prompt-injection detection and response guardrails, and redact personal data in responses. What differs is the keyword list and the set of PII entities.

**Healthcare** blocks clinical keywords such as "diagnosis" and "medical record" and looks for entities like names, dates of birth and medical license numbers. **Finance** blocks banking keywords such as "account number" and "wire transfer" and looks for card, bank and IBAN numbers. **Government** blocks classification markings such as "top secret" and "fouo" and looks for entities including passport numbers and IP addresses.

Each template also records a retention target (7 years, 1 year and 3 years). That is a record in the policy only: the log retention the system applies comes from the plan. Templates do not set rate limits, a model allowlist, data residency or air-gapped mode; those are configured separately.

## Applying one doesn't lock you in

A template replaces the guardrail settings (mode, keywords, PII and injection detection, response guardrails) and keeps the rest, including your model allowlist and rate limits. Nothing about applying one prevents you from adjusting it afterward. Switch the mode to `log_only` while you evaluate the false-positive rate, edit the keyword list, change the allowlist. The template is a starting point calibrated to a framework's typical requirements, not a fixed configuration you're stuck with.

## The honest pitch

If your actual requirement is "we need a SOC 2 report to show our auditor," a policy template doesn't satisfy that — no software can, that's an organizational process, not a config file. What it does do: it gets you from a blank policy configuration to something aligned with what your framework typically requires, in one API call instead of reading the framework's requirements document and building each policy from scratch.

See [Compliance Templates](/security/compliance-templates) for how to apply one, and the [Trust Center](/security/trust-center) for where our own certification status actually stands today.
