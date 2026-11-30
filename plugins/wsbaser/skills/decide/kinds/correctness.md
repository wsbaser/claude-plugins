---
when: the issue is a bug, a race, a data-integrity problem, or state kept in step with an external provider
---

# Correctness

## Signals

The code can produce a wrong result, lose an update, crash, or drift out of step with a system it registered something in: a race between two operations, a claim-then-call sequence that can be interrupted, an identifier that can change under a registration keyed on it, a rollback that destroys state another party still references, a retry that repeats a non-idempotent call. The `code-design` kind explicitly excludes these ("a wrong result or a crash is a fix to behaviour"); this kind is where they land.

## Why research is mandatory here

A correctness issue looks local — the failing lines are right there — but the fix is a behaviour choice, and the failure modes of each fix are exactly what reading this repository cannot show. The first fix that comes to mind (compensate afterwards, store the value at claim time, add a flag) is usually a known-bad pattern with documented failure modes in systems that tried it. Deciding from the code alone is how a recommendation gets four risks found in it one owner question later.

Research and record, before picking:

- **The industry pattern for this failure.** Races on create/delete: serialisation, leases and fencing tokens, conditional writes, compensating transactions and their idempotency requirements. External identifiers: immutable-key registration, deregister-before-change. Lost state: reconciliation jobs, outbox, retry with idempotency keys. Name the pattern in `recommendation.reason` and cite an opened source.
- **How two or three comparable providers or platforms handle the same situation** (for example: what a cloud API answers when delete races create; whether a platform locks an identifier after external verification). Open the pages; a search summary goes to `unverified`, not into sources.
- **Whether a reconciliation or retry pattern applies even after the fix**: what detects drift if the guarded path is bypassed, times out, or half-completes. If nothing does, say so in the record.

## Skill and agent to consult

For a High-stakes issue, consult the `devils-advocate` agent (`wsbaser:devils-advocate`) with the chosen option before writing it down: give it the issue, the failing ordering and the candidate recommendation, and ask what breaks. Its job is to find the new race the fix opens; the PR history this kind was written from shows first fixes routinely open one.

## Options

Every option must show the ordering or input that fails — the interleaving, the crash point, or the state that goes stale — not only what the option changes. An option whose failure modes are unknown is not yet an option; research it or drop it. State for each option what still fails under it (nothing is also an answer, but say it).

## Attributes

- **Failure window**: when the bad interleaving or input can occur, and how often that is.
- **What still fails**: the residual failure modes under this option.
- **Reversibility**: schema or API surface touched, or a one-commit revert.
