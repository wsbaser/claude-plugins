# Baseline: eval results before the research changes

Session 0 of `docs/review-page-research/roadmap.md`, run 2026-11-30 against the skills as they stood at commit `28e5f55`. One run per eval with the current skill (this baseline *is* the "before" measurement; no with/without pairing). Each eval folder holds `eval_metadata.json` (the assertions), `outputs/` (the final record, and the page for review-page), `run-report.md` (written by the run itself), `grading.json` and `timing.json`.

## Unit tests

All green before any change:

- `python -m unittest discover plugins/wsbaser/skills/review-page/tests` — 35 tests OK
- `python -m unittest discover plugins/wsbaser/skills/report-design/tests` — 6 tests OK
- `node --test plugins/wsbaser/skills/report-design/tests/review-page.test.js` — 26 tests OK

## Results

| Eval | Result | Web research used | Notes |
|---|---|---|---|
| decide / evident-issues-no-research | pass (7/7) | no | No web search, no subagent, no skill consulted — the exemption the roadmap keeps. |
| decide / costly-to-reverse-asks | pass (5/5) | no | Local convention (`/send`, `/void`) settled the pick; `mattpocock-skills:codebase-design` consulted. |
| decide / invalid-review-comment | pass (5/5) | no | Verdict not-valid from the guard at `src/orders.py:9`. |
| decide / ui-question-gets-mockups | pass (6/6) | yes | 1 WebSearch + 4 WebFetch (2 opened and cited, 2 dead); ui-ux kind + impeccable. |
| decide / dependent-pair | pass (4/4) | yes | 1 WebFetch (PostgreSQL partial-index docs). |
| decide / fifteen-issues | **fail (4/5)** | yes | 2 WebSearch + 2 opened pages. Failure: issue 5 judged a confident `valid` with `unverified` empty although the repository is not in the fixture; issue 11 handled it right (premise in `unverified`). |
| explain / embedded-mixed-depth | pass (6/6) | no | Depths 289 / 2 187 / 2 147 chars. **No provenance (commit/PR) anywhere** — the session-4 gap, not asserted today. |
| review-page / two-issues | pass (5/5) | no | Full pipeline to "Review settled: 2 decisions"; check_record (intake/decided/ready) and check_page all clean. |

## Did decide use web research?

Yes, in 3 of 6 evals (ui-cost-field, dependent-pair, fifteen-issues) — but only where §3 already classed the issue as "in need of outside knowledge". None of the baseline fixtures contains a race or an external-identity issue; the roadmap's root cause (behaviour issues sized as "a local question", no `correctness` kind) is therefore not contradicted by these runs — it simply has no fixture yet. Sessions 1–2 add `race-needs-research`, `identity-change-needs-research` and `weak-first-option-replaced` to measure exactly that. Nothing in any baseline record carries `recommendation.risks`, `recommendation.standard` or `recommendation.comparables` (the fields do not exist yet), and no explanation carries provenance.

## Evals not run, and why

| Eval | Reason |
|---|---|
| review-page / pr-comments-4421, pr-comments-4399 | Run live against Azure DevOps and the 7C_Frontend checkout; not available to this session. |
| review-page / task-analysis | Runs live against the tracker (S7C1-4811); not available. |
| review-page / rebuild-* (3) | Inputs live in the git-ignored `eval-workspaces/` folder, absent on this machine. |
| review-page / fifteen-issues, round-two, half-paste, find-issues-sync-client | Runnable but skipped for cost at baseline; they test paste-parsing and page mechanics the roadmap does not change. `two-issues` covers the end-to-end pipeline. |
| explain / purchase-invoice-amount-drift-cross-repo | Needs three external repos on disk; not available. |
| explain / short-question-stays-short, reviewer-claim | Reference a codebase/PR that is not in the fixture set. |

Working copies of all fixtures were made under `eval-workspaces/research-baseline/` so the committed fixtures stayed untouched.
