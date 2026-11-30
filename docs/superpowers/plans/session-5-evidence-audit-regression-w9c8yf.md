# Session 5: evidence audit, regression diff, findings — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** `acceptance-verify` grades every step's evidence `valid | weak | invalid`, marks `newlyFailing` / `newlyPassing` against the previous run of the same page, and turns each `product` issue into an entry of `results/findings.json`, shown as a Findings card with a **Copy bug draft** button. Filing a ticket stays an offer.

**Architecture:** Three pure-Python modules in `scripts/` do the work and `finish.py` calls them: `audit.py` (grades step files, also a CLI), `regression.py` (diff of two status maps), `findings.py` (builds the entries and bug drafts). `finish.py` runs them in a fixed order (audit, merge, diff, findings, build) and writes their output into `run.json`, the step files and `results.findings`. `build.py` validates the new fields; the shared template (`acceptance-prepare/assets/template.js.txt`) renders them. Tests are `unittest` over synthetic run folders.

**Tech Stack:** Python 3.11 standard library only; `unittest`; `node --check` for the template parse test (already in `acceptance-prepare/tests`).

**Spec:** `docs/superpowers/specs/2026-11-04-payroll-release-verification-design.md` (§5 acceptance-verify: "Evidence audit", "Regression diff", "Findings, not fixes"; §8 report, never fix; §8b stage 5; §8c items 1 and 8). Scope and fixed names: `roadmap.md`, "Names later sessions rely on" and "Session 5".

## Global Constraints

- Python tests use standard-library `unittest`; no pytest, no third-party packages. Run from the repo root: `python -m unittest discover -s plugins/wsbaser/skills/acceptance-verify/tests -v` and `python -m unittest discover -s plugins/wsbaser/skills/acceptance-prepare/tests -v`.
- Grades, exactly: `valid`, `weak`, `invalid`. Per step: `audit: { grade, reasons: [] }`.
- Severities, exactly: `wrong money`, `wrong state`, `wrong message`, `cosmetic`; default `wrong state`.
- `run.json` gets `newlyFailing` and `newlyPassing`; `results/findings.json` has one entry per `issue` with `where`, affected families, evidence links and `bugDraft` (summary starting `Bug:`, repro, expected, actual, where to start).
- A run with any `invalid` step is "not a pass" on the Results tab whatever the step statuses say.
- The verification reports and never fixes product code or files tickets: filing is offered in the report, never done. The existing **Copy fix prompt** stays; a fix is applied only when the user asks.
- Credentials never enter a page, run data, evidence or a report; a credential-looking string in evidence makes `finish.py` refuse.
- Commit messages: `feat(acceptance): <summary>` ending with the `Co-Authored-By:` trailer from the session's attribution reminder. Format only the files you changed.
- Artifact handle: this stage writes only inside the repo paths below (plan file, scripts, tests, references, template); nothing goes to `.reports/`.

## Decisions this plan makes (spec leaves them to the builder)

- **Where the audit runs.** `finish.py` grades the step files in `results/steps/` (this run's steps) before merging; steps kept from an earlier partial run keep the `audit` they already carry. `audit.py <workdir>` does the same on its own and prints one line per step. The run-level summary is computed by `finish.py` over all merged steps: `run.audit = {valid, weak, invalid, notAPass, invalidSteps}`.
- **Reason shape.** `reasons` is a list of `{ "code": "<slug>", "text": "<sentence>" }`. Codes: `no-pair`, `shot-outside-window`, `not-contract-checked`, `foreign-record`, `clip-dropped`, `credential`, `no-timestamp`, `partial-pair`.
- **Rules as implemented** (grade is the worst reason's grade):

  | Code | Grade | Triggers when |
  |---|---|---|
  | `no-pair` | invalid | `status == "pass"`, `method == "asserted"`, and no check has both a non-empty `expected` and an `actual` key |
  | `partial-pair` | weak | asserted pass where some, not all, checks lack the pair |
  | `shot-outside-window` | invalid | a `ui` step's shot has `at` outside `[started − 2 s, started + ms + 2 s]` (needs `started` and `ms`) |
  | `no-timestamp` | weak | a `ui` pass/fail step has shots, `started` and `ms`, but its proof (first) shot has no `at` |
  | `not-contract-checked` | weak, or invalid when `CONTRACT_ENFORCED` | a `ui` step has `http` entries and `contractChecked` is not `true`. `CONTRACT_ENFORCED = (scripts/contract_schema).is_dir()`, so it flips to invalid by itself when session 6 lands; tests pass the flag explicitly |
  | `foreign-record` | invalid | a record with `kind == "created"` whose `label` lacks the run's suffix (`run.suffix` when set, else the token `AT` as a whole word or `AT-` prefix) |
  | `clip-dropped` | weak | the step carries `clipDropped` (written by `clipcheck.py --apply` when it removed a damaged clip) |
  | `credential` | invalid | any string in the step file, or in its `evidence/<run>/<id>-http-*.json` files, matches a credential pattern (see Task 1); `finish.py` refuses to build |

- **Regression baseline.** The previous run is, in order: `results/previous/run.json` when its `id` differs from the current run id; else the page's embedded `results` (from `extract.py`) when its run id differs; else none (empty lists, `diffBase: null`). `finish.py --mark-published` writes `results/previous/run.json` (`{id, finished, steps: {<id>: <status>}}`) only for a final (not `inProgress`) run, so progress publishes of a run never overwrite the baseline. `newlyFailing`: now `fail`, previously present and not `fail`. `newlyPassing`: now `pass`, previously `fail`. Steps absent from the baseline are in neither list.
- **Findings** exist only for steps with `status == "fail"` and `cause == "product"`, grouped by `issue` title (a step without `issue` is its own entry with `id` `step-<id>`). Severity comes from the step draft's `severity` (pass-through in `step.py`); a group takes the most severe in order money > state > message > cosmetic. Entry shape is fixed in Task 4.
- **`finish.py` stays one script**; the new logic lives in modules it imports, so each is testable without a built page.

## Review Focus

- A step with no `started`/`ms` (api and sql steps, hand-written step files) must not crash the window check or be graded invalid for it.
- A `fail` asserted step with failing checks only is not graded `no-pair`; the rule applies to asserted passes.
- `skip`, `blocked`, `manual` steps grade `valid` unless a credential or foreign record is present.
- Two runs with the same run id (progress publishes, `--resume`) produce empty `newlyFailing`/`newlyPassing` and never compare a run with itself.
- Two product failures with the same `issue` and different severities give one finding with the worse severity; a product failure with no `issue` still gets a finding.
- A credential pattern inside a legitimately redacted value (`"[redacted]"`, `Bearer [redacted]`) does not trigger `credential`.
- An email-like string in the step is not a credential (the existing `[email]` scrub and the build warning cover it).
- A run with an invalid step and all steps `pass` shows "Not a pass", not "Ready to close".

---

### Task 1: `audit.py` — grading rules

**Files:**
- Create: `plugins/wsbaser/skills/acceptance-verify/scripts/audit.py`
- Create: `plugins/wsbaser/skills/acceptance-verify/tests/audit_fixtures.py` (builders only, no tests)
- Test: `plugins/wsbaser/skills/acceptance-verify/tests/test_audit.py`

**Interfaces:**
- Consumes: `http_evidence.SECRET` and `http_evidence.EMAIL` patterns (existing).
- Produces (later tasks import these):
  - `CONTRACT_ENFORCED: bool`
  - `grade_step(step: dict, run: dict, contract_enforced: bool = CONTRACT_ENFORCED, evidence_texts: list[str] = ()) -> dict` returning `{"grade": str, "reasons": [{"code", "text"}]}`; pure, no file access.
  - `audit_workdir(wd: Path, run: dict, contract_enforced: bool = CONTRACT_ENFORCED) -> dict[str, dict]` grades every `results/steps/*.json`, writes `audit` into each file, returns `{step id: audit}`.
  - `summarize(steps: dict[str, dict]) -> dict` returning `{"valid": int, "weak": int, "invalid": int, "notAPass": bool, "invalidSteps": [ids]}` over steps that carry `audit`.
  - CLI: `python audit.py <workdir>` prints `<id> [<layer>]: <grade>` plus one indented line per reason; exit 0 (credential handling is `finish.py`'s refusal).
- `audit_fixtures.py` produces: `clean_ui_step(**over)`, `clean_api_step(**over)`, `run(**over)` (with `id`, `started`, no `suffix`), each a valid-graded dict; `over` overrides top-level keys.

- [ ] **Step 1: Write `audit_fixtures.py` and the failing tests in `test_audit.py`**

  `clean_ui_step`: `id "2.1"`, `layer "ui"`, `status "pass"`, `method "asserted"`, `started "2026-11-01T15:21:03Z"`, `ms 5000`, one check `{"what","expected":"600000","actual":"600000","ok":true}`, one shot `at "2026-11-01T15:21:06Z"`, one http entry, `contractChecked: true`, one record `{"label":"Journal AT-J4","kind":"created"}`. Test class `GradeStep`, one test per row, asserting the grade and `reasons[*].code`:
  - `test_clean_ui_step_is_valid`: `grade == "valid"`, `reasons == []`.
  - `test_asserted_pass_without_pair_is_invalid`: `checks=[]` → `invalid`, code `no-pair`; also `checks=[{"what":"x","ok":true}]` → `no-pair`.
  - `test_some_checks_without_pair_is_weak`: one good check plus `{"what":"y","ok":true}` → `weak`, `partial-pair`.
  - `test_failed_asserted_step_is_not_no_pair`: `status "fail"`, checks `ok:false` with a pair, no `no-pair` code.
  - `test_shot_outside_window_is_invalid`: shot `at "2026-11-01T15:30:00Z"` → `invalid`, `shot-outside-window`; a shot 1 s after the end → still `valid`.
  - `test_step_without_clock_skips_window_check`: remove `started` and `ms` → `valid`.
  - `test_proof_shot_without_timestamp_is_weak`: shot without `at` → `weak`, `no-timestamp`.
  - `test_ui_requests_not_contract_checked`: `contractChecked` absent → `weak` with `contract_enforced=False`, `invalid` with `True`, code `not-contract-checked`; an api step with `http` and no flag stays `valid`.
  - `test_record_without_run_suffix_is_invalid`: record label `"Journal 4"` → `invalid`, `foreign-record`; `run(suffix="AT-7f3")` with label `"Journal AT-7f3-4"` valid, with `"Journal AT-J4"` invalid; a record of `kind "existing"` is ignored.
  - `test_dropped_clip_is_weak`: `clipDropped: "decode error"` → `weak`, `clip-dropped`.
  - `test_credential_in_step_is_invalid`: `http[0]["res"] = '{"access_token": "abc123xyz"}'` → `invalid`, `credential`; same for `Bearer eyJhbGciOi...`, a JWT-shaped string, and `evidence_texts=['{"password":"hunter2"}']`.
  - `test_redacted_values_are_not_credentials`: `'{"access_token": "[redacted]"}'`, `"Bearer [redacted]"`, `"[email]"` → `valid`.
  - `test_blocked_and_skip_steps_are_valid`: `{"id":"3.1","status":"blocked","needs":"2.1"}` and a `skip` step → `valid`.
  - `test_worst_grade_wins_and_all_reasons_listed`: no pair and a weak clip → `invalid` with both codes.

  Class `Summarize`: `test_counts_and_not_a_pass` (one invalid among passes → `notAPass True`, `invalidSteps == ["2.1"]`); `test_steps_without_audit_are_ignored`; `test_all_valid_is_a_pass`. Class `AuditWorkdir` (tempdir): writes `audit` into each step file, reads `evidence/<run id>/<id>-http-*.json` for the credential scan, run suffix from `run["suffix"]`.

- [ ] **Step 2: Run to verify failure**

  Run: `python -m unittest discover -s plugins/wsbaser/skills/acceptance-verify/tests -p "test_audit.py" -v`
  Expected: ERROR `No module named 'audit'`.

- [ ] **Step 3: Implement `audit.py` to the rules table above**

  Signatures as in Interfaces. Credential patterns: `http_evidence.SECRET` run on the text but a match whose value is `[redacted]` is already excluded by it; plus `(?i)bearer\s+(?!\[redacted\])[\w.\-=]{8,}`; JWT `\beyJ[\w-]{8,}\.[\w-]{8,}\.[\w-]{4,}`; AWS-style `\bAKIA[0-9A-Z]{16}\b`; secret-looking URL query values via `http_evidence.URL_SECRETS` (value other than `[redacted]`). Scan every string reachable in the step dict (recursive walk) and each of `evidence_texts`. Timestamps parse with `datetime.fromisoformat(s.replace("Z", "+00:00"))`; an unparsable `at` counts as missing. Window tolerance constant `WINDOW_SLACK_S = 2`. Reasons never echo the credential value, only where it was found (`step file` or the evidence file name).

- [ ] **Step 4: Run to verify pass**

  Run: same command. Expected: all tests PASS.

- [ ] **Step 5: Commit**

  ```bash
  git add plugins/wsbaser/skills/acceptance-verify/scripts/audit.py plugins/wsbaser/skills/acceptance-verify/tests/audit_fixtures.py plugins/wsbaser/skills/acceptance-verify/tests/test_audit.py
  git commit -m "feat(acceptance): grade step evidence valid, weak or invalid in audit.py"
  ```

---

### Task 2: Wire the audit into `clipcheck.py`, `step.py` and `finish.py`

**Files:**
- Modify: `scripts/clipcheck.py` (`apply`, around the damaged-clip branch)
- Modify: `scripts/step.py` (draft pass-through tuple, add `severity`, `contractChecked`)
- Modify: `scripts/finish.py` (`main`)
- Test: `tests/test_audit_finish.py`

**Interfaces:**
- Consumes: Task 1 `audit_workdir`, `summarize`.
- Produces: `clipcheck.apply` sets `r["clipDropped"] = "<error or 'no length'>"` when it removes a clip (compressed clips are not dropped); `step.py` copies `severity` and `contractChecked` from the draft; `finish.py` writes `audit` into each new step file, puts `run.audit` (the `summarize` dict) into `run.json` data, prints `audit: N valid, N weak, N invalid` and, for any step with reason `credential`, prints `error: step <id>: a credential-looking string in the evidence` and exits 1 before writing the page.

- [ ] **Step 1: Write failing tests** in `test_audit_finish.py` (tempdir work folders built from `fixtures/three-layer/run-data.json`, run through `run_script`):
  - `test_clipcheck_apply_marks_dropped_clip`: a step with `video` and a result file of `{"step","src","dur","measured":null,"error":"decode error at 1.0 s"}` → step file has no `video` and `clipDropped` contains `decode error`; a compressed clip keeps its video and gets no `clipDropped`.
  - `test_step_py_passes_severity_and_contract_flag`: draft with `"severity": "wrong money"`, `"contractChecked": true` → in the step file.
  - `test_finish_grades_and_summarizes`: one clean pass and one api step with `checks` lacking pairs but `status "pass"`, `method "asserted"` (write the step files directly) → `finish.py` exit 0, `run-data.final.json` `results.steps[id].audit.grade`, `results.run.audit.notAPass is True`, stdout contains `1 invalid`.
  - `test_finish_refuses_a_credential`: step `http[0].res` contains `"access_token": "abc123xyz"` written directly into a step file → exit 1, stdout contains `error:` and `credential`, no `*-acceptance.html` written.
  - `test_partial_run_keeps_audit_of_kept_steps`: run `finish.py` once, copy the final data back as `run-data.json`, rerun with `"partial": true` and one new step → kept steps keep their `audit`, the summary counts all.

- [ ] **Step 2: Run to verify failure** — `python -m unittest discover -s plugins/wsbaser/skills/acceptance-verify/tests -p "test_audit_finish.py" -v`. Expected: FAIL.

- [ ] **Step 3: Implement.** In `finish.py` `main`, after reading `run` and before merging: call `audit.audit_workdir(wd, run)`; if any returned audit has a `credential` reason, print the error per step and `sys.exit(1)`. After the merge (`steps` built), set `run["audit"] = audit.summarize(steps)`. Add `sys.path` import of `audit` the same way `build` is imported. Do not change the in-progress behaviour: an in-progress run is graded too.

- [ ] **Step 4: Run to verify pass** — the new file plus the whole `acceptance-verify` suite (the existing `test_end_to_end.py` must still pass; its clean fixtures may need `started`/`ms`/pairs, which they already carry — if the end-to-end run is graded `invalid` for a fixture reason, fix the fixture, not the rule). Expected: PASS.

- [ ] **Step 5: Commit** `feat(acceptance): run the evidence audit in finish.py and refuse credentials`.

---

### Task 3: Regression diff

**Files:**
- Create: `scripts/regression.py`
- Modify: `scripts/finish.py` (`main`, `mark_published`)
- Test: `tests/test_regression.py`

**Interfaces:**
- Produces: `diff(previous: dict[str, str], current: dict[str, str]) -> dict` returning `{"newlyFailing": [ids], "newlyPassing": [ids]}` in the order of `current`; `baseline(wd: Path, embedded: dict, run_id: str) -> tuple[str | None, dict[str, str]]` returning `(previous run id, {step id: status})` by the baseline order in "Decisions"; `snapshot(wd: Path, run: dict, steps: dict) -> None` writing `results/previous/run.json`.
- `finish.py` sets `run["newlyFailing"]`, `run["newlyPassing"]`, `run["diffBase"]` (`{"id", "finished"}` or `null`) and prints `diff: N newly failing, N newly passing (against <id>)`. `mark_published` calls `snapshot` for a final run only.

- [ ] **Step 1: Write failing tests** `test_regression.py`:
  - `Diff`: `test_pass_to_fail_is_newly_failing`; `test_fail_to_pass_is_newly_passing`; `test_blocked_to_fail_is_newly_failing`; `test_still_failing_and_still_passing_are_in_neither`; `test_step_absent_from_baseline_is_in_neither`; `test_order_follows_current`.
  - `Baseline` (tempdir): `test_snapshot_file_wins_when_id_differs`; `test_embedded_results_used_without_snapshot`; `test_same_run_id_gives_no_baseline` (both sources have the current id → `(None, {})`); `test_snapshot_with_current_id_falls_back_to_embedded_if_different`.
  - `FinishDiff` (via `run_script("finish.py", …)`): two synthetic runs on one work folder: run `r-1` with `2.1` pass finalised and `--mark-published`; then `r-2` with `2.1` fail (product, summary, `rca.json`) → `run-data.final.json` `results.run.newlyFailing == ["2.1"]`, `diffBase.id == "r-1"`; then a third rerun `r-3` with `2.1` pass → `newlyPassing == ["2.1"]`; an `inProgress` publish of `r-2` followed by `--mark-published` does not change `results/previous/run.json` (still `r-1`); a rerun with the same id `r-2` gives empty lists.

- [ ] **Step 2: Run to verify failure.** Expected: `No module named 'regression'`.

- [ ] **Step 3: Implement** the three functions and the `finish.py` wiring. `baseline` reads `wd/results/previous/run.json`, then the embedded `prev` (`data["results"]`: `prev["run"]["id"]`, statuses from `prev["steps"]`). In `finish.py` the embedded `prev` must be read before `data["results"]` is overwritten (it already is, as `prev`). `mark_published` reads `run-data.final.json` and calls `snapshot` only when `results.run.inProgress` is falsy.

- [ ] **Step 4: Run to verify pass** — new file and the whole suite. Expected: PASS.

- [ ] **Step 5: Commit** `feat(acceptance): mark newly failing and newly passing steps against the previous run`.

---

### Task 4: Findings (`findings.py`, `results/findings.json`)

**Files:**
- Create: `scripts/findings.py`
- Modify: `scripts/finish.py` (`main`: build, write, embed)
- Modify: `../acceptance-prepare/scripts/build.py` (`validate_results`: validate `findings`, `audit`, `newlyFailing`, `newlyPassing`)
- Test: `tests/test_findings.py`; `../acceptance-prepare/tests/test_build_regression.py` (new cases)

**Interfaces:**
- Produces: `SEVERITIES = ("wrong money", "wrong state", "wrong message", "cosmetic")`; `DEFAULT_SEVERITY = "wrong state"`; `build_findings(data: dict, steps: dict, run: dict) -> list[dict]` (`data` is the run data with `steps`, `key`, `ac`, `meta`; `steps` the merged results steps with `failure.rootCause` attached); `bug_draft(finding: dict) -> dict`. `finish.py` writes the list to `results/findings.json` and sets `results["findings"]`.
- Entry shape (all keys always present):

  ```json
  {
    "id": "gross-differs-from-oracle",
    "issue": "Gross differs from the oracle",
    "severity": "wrong money",
    "steps": ["2.1", "2.3"],
    "violates": { "kind": "oracle", "ref": "rsk-2026#600000-4-100", "text": "Gross from the rate table" },
    "expected": { "text": "600000", "source": "oracle rsk-2026#600000-4-100: gross from the rate table" },
    "actual": "598500",
    "repro": { "step": "2.1", "title": "See it on screen", "instruction": "<step d>", "data": { "EMP": "AT-7f3 Anna" } },
    "evidence": [ { "step": "2.1", "kind": "check", "label": "Gross" }, { "step": "2.1", "kind": "shot", "src": "evidence/r-1/2.1-1.webp" }, { "step": "2.1", "kind": "http", "label": "POST /api/preview", "src": "evidence/r-1/2.1-http-1.json" }, { "step": "2.1", "kind": "table", "label": "Stored row" } ],
    "where": "PayrollCalculator.cs:212",
    "families": ["payroll:canary-lite"],
    "rootCause": "<rootCause.summary or null>",
    "bugDraft": { "summary": "Bug: Gross differs from the oracle", "repro": "…", "expected": "…", "actual": "…", "whereToStart": "…" }
  }
  ```

  `id` is a slug of the issue title (`step-<id>` without an issue); `violates` is the oracle of the failing step's key item (`key.rows[step].items[].oracle`, with its `why`) when there is one, else the step's first AC (`kind "ac"`, `ref` the AC id, `text` from `data.ac[ac][0]`); `expected`/`actual` come from the first failing check, else `failure.expected`/`failure.actual`; `repro.data` is `results.values` restricted to the failing steps' `values`; `where` is `failure.where`; `families` is `meta.family` plus `rootCause.neighbours`-independent extras from an optional `affects: [family, …]` list on the rca entry (documented in Task 6); `bugDraft.summary` is `"Bug: " + issue`, `repro` the numbered lines "Open …", step instruction, data; `whereToStart` is `where` plus the fix summary when there is one.

- [ ] **Step 1: Write failing tests** `test_findings.py` over a synthetic `data`/`steps` pair (builders in the test file):
  - `test_one_entry_per_issue`: three product failures, two sharing an `issue` → two entries, the shared one lists both steps.
  - `test_step_without_issue_gets_its_own_entry`: id `step-2.1`.
  - `test_only_product_failures_count`: `known`, `run`, `env` failures and passes produce nothing.
  - `test_severity_defaults_and_takes_the_worst`: no severity → `wrong state`; `cosmetic` + `wrong money` → `wrong money`; an unknown severity raises `ValueError` naming the step.
  - `test_violates_oracle_else_ac`.
  - `test_expected_and_actual_from_failing_check_else_failure`.
  - `test_evidence_links_cover_check_shot_http_table`: only existing keys appear; shot and http entries carry `src`.
  - `test_bug_draft_summary_starts_with_bug`: `summary.startswith("Bug: ")`, `whereToStart` contains `where`; repro non-empty.
  - `test_where_and_root_cause_carried`: `rootCause` is the summary string, `None` when missing.
  - `test_all_keys_present_and_json_serialisable`.
  - `test_findings_json_written_by_finish`: via `run_script("finish.py", wd)` → `results/findings.json` equals `results.findings` in `run-data.final.json`; a run with no product failures writes `[]`.
  - In `test_build_regression.py` (acceptance-prepare): `test_build_rejects_bad_finding_severity`, `test_build_rejects_finding_step_that_does_not_exist`, `test_build_rejects_bug_draft_without_bug_prefix`, `test_build_rejects_unknown_audit_grade`, `test_build_accepts_findings_and_audit` (follow that file's existing helper for results).

- [ ] **Step 2: Run to verify failure** — both suites. Expected: FAIL.

- [ ] **Step 3: Implement** `findings.py` and the `finish.py` wiring (findings built after `attach_rca` and the diff, written with `newline="\n"`), and `build.py` validation: `results.findings` is a list; each entry has the keys above, `severity` in the four values, every `steps` id in the page's steps, `bugDraft.summary` starting `Bug:`; `run.audit` counts are ints and each step's `audit.grade` is one of the three; `run.newlyFailing`/`newlyPassing` are lists of known step ids. Errors in the style of the surrounding `errors.append(...)`.

- [ ] **Step 4: Run to verify pass** — both suites. Expected: PASS.

- [ ] **Step 5: Commit** `feat(acceptance): build findings.json with bug drafts from product failures`.

---

### Task 5: Template — "Not a pass", regression lists, Findings cards, Copy bug draft

**Files:**
- Modify: `plugins/wsbaser/skills/acceptance-prepare/assets/template.js.txt` (`renderResults` around line 1255; step card header; new `findingsHtml`, `auditHtml`, `copyBug`)
- Modify: `plugins/wsbaser/skills/acceptance-prepare/assets/template.html` (CSS for `.finding`, `.sev-*`, `.audit-*`)
- Test: `plugins/wsbaser/skills/acceptance-prepare/tests/test_template_js.py` (add), `plugins/wsbaser/skills/acceptance-verify/tests/test_template_results.py` (new)

**Interfaces:**
- Consumes: `R.run.audit`, `R.run.newlyFailing`, `R.run.newlyPassing`, `R.run.diffBase`, `R.steps[id].audit`, `R.findings` (shapes from Tasks 2–4).
- Produces in the page: verdict headline `Not a pass: N step(s) have invalid evidence` (class `bad`, shown even when no AC fails and not `inProgress`); a block "Since the last run" listing newly failing then newly passing step chips (using the existing `chip(id)`) directly under the verdict, omitted when both are empty; an audit chip per step (`valid` hidden, `weak` and `invalid` shown with the first reason) and an "Evidence audit" list of weak/invalid steps with reasons; a "Findings" section with one `.finding` card per entry (severity chip `.sev-<slug>`, issue, violated oracle/AC, expected with source, actual, `where`, step chips, evidence links through `data-go`, families) and a **Copy bug draft** button (`data-bug="<finding id>"`) that copies `summary`, `repro`, `expected`, `actual`, `whereToStart` as plain text with the clipboard fallback `copyFix` uses; a one-line note "Filing is your decision: the skill only offers it." The existing **Copy fix prompt** buttons are untouched.

- [ ] **Step 1: Write failing tests.** `test_template_results.py`: build a page with `finish.py` from a synthetic work folder holding one invalid-evidence all-pass run and one product failure, then assert on the page text: contains `Not a pass`, `Since the last run`, `Copy bug draft`, `data-bug`, and the finding's `Bug: ` summary inside the embedded JSON; a clean run page does not contain `Not a pass` text in a rendered state (check the template source for the condition, i.e. the string is built only from `run.audit.invalid`). In `test_template_js.py` the existing `node --check` test must still pass; add `test_template_js_defines_results_blocks` asserting the template source contains `function findingsHtml`, `function auditHtml`, `function copyBug`, `data-bug`.

- [ ] **Step 2: Run to verify failure.** Expected: FAIL on missing strings.

- [ ] **Step 3: Implement** the template changes. In `renderResults`, compute `bad = run.audit && run.audit.invalid > 0 && !run.inProgress`; if `bad` the class is `bad` and the headline the "Not a pass" text, ahead of the AC-based text. Insert `auditHtml()`, the regression block and `findingsHtml()` after the verdict block in that order (regression first, per the spec). Escape every inserted value with `esc`. Add the delegated click handler for `[data-bug]` next to the `[data-fix]` one and share the clipboard code by extracting the existing `copyFix` fallback into `copyText(button, text, label)` used by both. Add the CSS with the existing `--fail`, `--warn`, `--pass` variables (money = fail, state = warn, message and cosmetic neutral).

- [ ] **Step 4: Run to verify pass** — `python -m unittest discover -s plugins/wsbaser/skills/acceptance-prepare/tests -v` and the verify suite. Then preview once with a built page from the synthetic folder in the headless browser if one is available (Results tab shows verdict, "Since the last run", Findings card; clicking Copy bug draft changes the label); say in the commit body if no browser was available.

- [ ] **Step 5: Commit** `feat(acceptance): show audit, regression diff and findings on the Results tab`.

---

### Task 6: Docs, end-to-end test and the gate fixtures

**Files:**
- Modify: `plugins/wsbaser/skills/acceptance-verify/SKILL.md` (sections 5, 6 step 2, 7, "What makes the evidence trustworthy")
- Modify: `references/results.md` (new fields), `references/evidence.md` (audit rules), `references/root-cause.md` (optional `affects`; severity in the draft)
- Create: `tests/fixtures/audit/` — `bad-no-pair`, `bad-shot-window`, `bad-no-contract`, `bad-record`, `bad-credential`, `weak-clip`, `clean`, each a folder with `run-data.json` (copy of `three-layer`) and `results/steps/*.json`
- Modify: `tests/test_skill_docs.py`; `tests/test_end_to_end.py` (new test)
- Test: `tests/test_audit_fixtures.py`

- [ ] **Step 1: Write failing tests.**
  - `test_audit_fixtures.py` (the roadmap gate): for each `bad-*` fixture run `audit.py <copy of the fixture>` through `run_script` and assert the output line for the step is `invalid` with the named reason code (`no-pair`, `shot-outside-window`, `not-contract-checked` with `AV_CONTRACT_ENFORCED=1` in the environment — `audit.py`'s CLI reads this variable to force enforcement — `foreign-record`, `credential`); `weak-clip` → `weak`; `clean` → `valid` for every step.
  - `test_skill_docs.py` additions: SKILL.md contains `scripts/audit.py`, `newlyFailing`, `findings.json`, `Copy bug draft`, `not a pass`, and the sentence `Filing a ticket is offered in the report and never done by this skill`; SKILL.md no longer says "Then add it to `meta.knownIssues` and republish" without the user's go-ahead (assert the phrase `only after the user has filed it` appears); `results.md` contains `"audit"`, `newlyFailing`, `findings.json`, `severity`; `evidence.md` has an "Evidence audit" section naming every reason code from Task 1.
  - `test_end_to_end.py::test_bad_evidence_run_is_not_a_pass_and_diffs`: api pass with a clean step, then a rerun (new run id, same work folder after `--mark-published`) where the api step fails with cause `product`, a severity and an `rca.json` → `run.newlyFailing == ["1.1"]`, `results/findings.json` has one entry with `severity` as drafted and `bugDraft.summary` starting `Bug:`; the page text contains `Copy bug draft`.

- [ ] **Step 2: Run to verify failure.** Expected: FAIL (fixtures and docs missing).

- [ ] **Step 3: Write the fixtures and docs.** `audit.py` CLI: read `AV_CONTRACT_ENFORCED` (`1` forces `True`) in `main`. SKILL.md: §6 step 2 gains the audit and diff output to read; new short §6a "Read the audit" (invalid steps are rerun or explained, never argued away; the grades and reasons table lives in `references/evidence.md`); §7 report adds newly failing/passing, the findings by severity and, per finding, the line "Draft: Copy bug draft on the page"; the old "offer to file a bug sub-task … Then add it to `meta.knownIssues` and republish" becomes: offer to file; add to `meta.knownIssues` and republish only after the user has filed it and says so; state "Filing a ticket is offered in the report and never done by this skill." Say the fix is applied only when the user asks. `results.md`: `audit`, `clipDropped`, `contractChecked`, `severity` step fields; `run.audit`, `suffix`, `newlyFailing`, `newlyPassing`, `diffBase`; `results.findings` and `results/findings.json` with the entry shape from Task 4; `results/previous/run.json`. `evidence.md`: the reason-code table from this plan. Keep each addition short; do not restate the plan.

- [ ] **Step 4: Run the whole of both suites.**

  Run: `python -m unittest discover -s plugins/wsbaser/skills/acceptance-verify/tests -v && python -m unittest discover -s plugins/wsbaser/skills/acceptance-prepare/tests -v`
  Expected: all PASS; the `bad-*` fixtures grade `invalid` for the named reason, `clean` grades `valid` (roadmap gate).

- [ ] **Step 5: Commit** `feat(acceptance): document the audit, diff and findings; add bad-evidence fixtures and an end-to-end test`.

---

## Self-review notes

- Spec coverage: audit rules (Task 1; "video that does not play" is the `clip-dropped` weak case from clipcheck, per the roadmap), run is "not a pass" (Tasks 2, 5), regression diff (Task 3), findings and bug drafts (Task 4), template cards and Copy bug draft (Task 5), offer-only filing and "fix only on request" (Task 6), tests over synthetic runs (every task).
- Names used across tasks: `grade_step`, `audit_workdir`, `summarize`, `diff`, `baseline`, `snapshot`, `build_findings`, `bug_draft`, `run.audit`, `newlyFailing`, `newlyPassing`, `diffBase`, `clipDropped`, `contractChecked`, `severity`, `results.findings`.
- Out of scope: session 6 (the contract check itself; only the flag and the auto-enforcement switch are here), the dashboard that ranks by grade (session 10), calibration of thresholds (spec §8c item 8, done by the user on the first ten runs; `WINDOW_SLACK_S` is the one knob).
