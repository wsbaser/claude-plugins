# Baseline vs after: the research changes, measured

Sessions 1–5 of `roadmap.md`, compared against `baseline/` (session 0, commit `ccc5639`). "After" is the skill state at the end of session 5. Eval outputs live in the git-ignored `eval-workspaces/research-s1..s5/results/` on the machine that ran them; the graded conclusions are summarised here.

## Per eval

| Eval | Baseline | After |
|---|---|---|
| decide / evident-issues-no-research | pass; no research | **unchanged** (gate): all three agent-decided, zero web search, zero subagents, in every re-run (s1, s2) |
| decide / costly-to-reverse-asks | pass; decided from local convention only | same decision and needsOwner, now with 4 risks + mitigations, standard AIP-136 `partly` with the gap, 3 opened comparables (Stripe, GitHub, Todoist) |
| decide / invalid-review-comment | pass | unchanged in substance; evident exemption holds (`standard: null`, empty comparables) |
| decide / ui-question-gets-mockups | pass | unchanged in substance; adds 4 risks, standard `matches` (W3C/CLDR via Intl), 4 opened comparables |
| decide / dependent-pair | pass | map now covers a third researched option; both to owner; risks/standard/comparables on both; Iceland Accounting Act 145/1994 opened |
| decide / fifteen-issues | **fail**: issue 5 confident `valid`, `unverified` empty | **fixed**: issues 5 and 11 both `partly` with the unverifiable premise in `recommendation.unverified`; ≤4 subagents held |
| decide / race-needs-research (new, s1) | n/a — no fixture; root cause of PR 4753 | pass: serialising/conditional-write recommendation, pattern named, ≥3 opened comparables, compensate-only fix built and rejected (or hardened with its failure modes addressed) |
| decide / identity-change-needs-research (new, s1) | n/a | pass: immutable-key / deregister-before-change, Peppol identifier policy opened (PDF), bare store-the-value not recommended |
| decide / weak-first-option-replaced (new, s2) | n/a | pass (the session-2 gate): the reviewer's compensate-in-the-branch fix judged `partly`, stress-test (devils-advocate) found 4 new interleavings, replaced by a hardened conditional-write option; risks/standard/comparables filled |
| explain / embedded-mixed-depth | pass; no provenance anywhere | still sizes by subject (324 / 4450 / 2984 chars; issue 1 one sentence — the session-4 gate); needs-owner issues now open with a plain sentence, picture the recommended option, and state no-history honestly (fixture is not a repo) |
| explain / provenance-and-option-picture (new, s4) | n/a | pass: provenance block names the real commit (`git log -S DELAY_SECONDS` → "TICKET-42: …"), plain first sentence, failing + recommended timelines |
| review-page / two-issues | pass | pass; cap-vs-refuse stays with the owner (business rule), recommendation now carries OWASP/Stripe grounding; check_record + check_page clean at every stage |
| review-page / round-two | not run at baseline (cost) | pass: dispute rework fills the new fields, rounds 1/2/4 kept, same-URL republish, "New in round 2" on issue 3 only |
| review-page / race-and-identity-end-to-end (new, s5) | n/a | pass: see below |

Unit tests: 35 → **59** Python (12 new check_record research-field cases, 4 new check_page cases) + 26 Node, all green. Not re-run, as at baseline: the live Azure DevOps/tracker evals, the rebuild evals (inputs absent), the cross-repo explain eval, and (for cost) review-page fifteen-issues, half-paste and find-issues-sync-client — half-paste's parsing is covered by the unit tests, and nothing in these sessions touched the parser.

## The end-to-end eval against the PR 4753 follow-ups

The fixture reproduces issues 38981 (claim-then-call race) and 38983 (editable external identifier) with the owner's argument "Do thorough research for each issue and provide justified fix recommendation". The first published page now answers each follow-up the owner had to ask in the real PR 4753 review:

| Owner's follow-up in PR 4753 | On the first page now |
|---|---|
| "Do you see any risks for recommended option?" | "Risks that remain" rows: 4 per issue, each with its mitigation, visible (never folded) |
| "does this option follow the best practices?" | Standard line with the named pattern and a matches/partly/deviates verdict pill |
| "research … industry standards and how other systems work" | "How others do it": 2–3 comparables per issue, every source an opened page (Peppol identifier policy PDF, eConnect, Marosa; saga/compensating-transaction references), search summaries quarantined in "Not checked" |
| "explain in simple words" | Each explanation opens with one plain-language sentence before any code |
| "visualize how this will work for option B" | Failing ordering and the recommended option's behaviour as two timelines per issue |
| "Why did we implement this in the first place?" | Provenance block from `git log -S` / `git blame`; here the honest one-line no-history sentence (fixture has no history) |
| The follow-ups that added option D to 38981/38983 | Not needed: the first-pass recommendations are already the serialising conditional-write option and the stored-immutable-id option — the shapes the owner reached only after four rounds in the real review |

Run: both claims judged valid; check_record clean at intake/decided/ready; check_page `ok`; "Review settled: 2 decisions" returned after "Accept all recommendations". Issue 2 (the identity change) went to the owner; issue 1 was agent-decided with the full research attached.

## What remains open

- Issue-5-style verdicts (a claim whose premise names code outside the fixture) healed in the fifteen-issues re-runs, but nothing *forces* the split of verifiable mechanics from unverifiable premises; it rests on `kinds/correctness.md` wording.
- `standard: null` is accepted structurally wherever the skill judges an issue evident; only prose guards against overuse.
- The live-source evals (Azure DevOps PRs, the tracker ticket) and the three rebuild evals still need a machine with those sources to run.
