# Session 10: acceptance-dashboard skill — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build `wsbaser:acceptance-dashboard` (`plugins/wsbaser/skills/acceptance-dashboard/`): a roll-up of a module's `catalogue.md`, each signed page's `run.json` and `findings.json`, and the BE golden results into one module page published as an artifact, with unittest roll-up tests.

**Architecture:** Four stdlib-Python scripts with one job each: `golden.py` (parse golden results), `state.py` (finding decisions and last-run snapshot in `results/dashboard-state.json`), `rollup.py` (pure roll-up of all inputs into one `dashboard.json`), `render.py` (embed `dashboard.json` into `assets/template.html`). The catalogue is read only through `../acceptance-verify/scripts/catalogue.py`. The page is a new template, not an extension of `generate-test-report` (decision below). SKILL.md is the flow an agent follows: collect inputs, roll up, render, publish, report.

**Tech Stack:** Python 3.11 standard library, `unittest`; one self-contained HTML template with vanilla JS (syntax-checked with `node --check`).

**Spec:** `docs/superpowers/specs/2026-11-04-payroll-release-verification-design.md` (§5 new skill 4 `acceptance-dashboard`; §6 goal "one dashboard"; §8b stage 7; §9 "dashboard rendering"). Fixed names: `roadmap.md`, "Names later sessions rely on" and "Session 10".

## Decision: new template, not an extension of `generate-test-report`

`generate-test-report` turns one conversation into a report: its data model (`scenarios[] / steps[] / screenshots[]`, base64-embedded images) is extracted from chat, and its template renders scenario drill-downs. The dashboard's inputs are already structured files, it has no screenshots of its own, and it needs what that template cannot give: a catalogue matrix, a ranking, per-finding state that persists between visits, and a diff against the last dashboard run. Extending would mean forking its data model and keeping two renderers in one file; a small new template with its own `dashboard.json` is simpler and matches how `acceptance-prepare` owns `assets/template.html`. SKILL.md states this decision and the report repeats it. Evidence stays a link to the run page (findings carry `evidence` links; the dashboard embeds no images).

## Global Constraints

- Python tests use standard-library `unittest`, no pytest, no third-party packages. Run from the repo root: `python -m unittest discover -s plugins/wsbaser/skills/acceptance-dashboard/tests -v` (and the other skills' suites stay green: `acceptance-verify`, `acceptance-catalogue`, `acceptance-prepare`, `golden-tests`).
- One catalogue parser: the dashboard never parses catalogue Markdown; it imports `plugins/wsbaser/skills/acceptance-verify/scripts/catalogue.py` (`parse`, `layers_of`, `page_for`, `STATUSES`, `CatalogueError`). Catalogue columns `Family | Layer | Priority | Oracle | Pages | Status | Run | Signed`; statuses exactly `no code`, `open`, `prepared`, `run`, `signed`.
- **Only `signed` rows feed the matrix results; every other row shows as its own status (`no code`, `open`, `prepared`, `run`).** `no code` rows stay visible; whether one blocks the release is the user's call, so the page computes no release verdict.
- Severities exactly, in rank order: `wrong money`, `wrong state`, `wrong message`, `cosmetic`.
- **The dashboard never files tickets, never edits product code, never edits `catalogue.md`.** Finding decisions (`open` | `known` with a ticket reference the user typed | `dismissed` with a reason) are recorded state only.
- **Finding state:** the page's `db` capability when the artifact roster offers it (load the `artifact-capabilities` skill first and check the roster); otherwise `results/dashboard-state.json`. Which one was used is said in the page header and in the final report. If `db` is unavailable, do not stop to ask (this run is unattended): use the file and report it.
- Credentials never enter `dashboard.json`, the page, state or a report. Environment URL, tenant and results folder are run-time inputs and are not stored in the page beyond what `run.json` already published (`env.target`, `scope`).
- Commit messages: `feat(acceptance): <summary>` ending with the `Co-Authored-By:` trailer from the session's attribution reminder. Format only files you changed. Artifact handle `session-10-acceptance-dashboard-skill-0jyou4`: this plan writes only the plan file; execution writes only the skill folder, a README row, and (when run for real) its output under a `session-10-acceptance-dashboard-skill-0jyou4/` subfolder (e.g. `.reports/session-10-acceptance-dashboard-skill-0jyou4/dashboard.json`, `dashboard.html`).

## Input contracts (fixed here; tasks build to them)

- **Results folder** (run-time argument `--results <dir>`; Claude fills it from the published artifacts with the Artifact tool when the pages are artifacts): for each signed row and each of its pages, `<dir>/<family>/<layer>/run.json` and `<dir>/<family>/<layer>/findings.json` (`<layer>` from the `api:`/`ui:` page label; `<dir>/<family>/` when the row has one unlabelled page). `findings.json` may be absent (no product failure) but `run.json` may not: a signed row with no `run.json` is reported `no-evidence` and counted as not passing.
- **`run.json`** fields used (format: `acceptance-verify/references/results.md`): `id`, `finished`, `partial`, `inProgress`, `scope.layer`, `audit {valid, weak, invalid, notAPass, invalidSteps}`, `newlyFailing[]`, `newlyPassing[]`, `artifact`.
- **`findings.json`** entries: `{id, issue, severity, steps, violates, expected, actual, evidence, where, families, bugDraft{summary,repro,expected,actual,whereToStart}}`.
- **Golden results** (any combination of): `--trx <file>` (dotnet test TRX: theory display names `…GoldenCaseTests.Golden_cases_match_the_oracle(caseId: "<id>")` and `…Known_findings_still_reproduce(caseId: "<id>")`; the `<none>` sentinel case is ignored); `--golden <dir>` (`Golden/findings.md` entries `## F-xxxxxx: <case> <path>` with `Case`, `Result path`, `Expected`, `Actual`, `Where`, `Severity`, `Status` lines as `golden-tests/references/generated-tests.md` writes them, and `Golden/known.json`).
- **State file** `results/dashboard-state.json`: `{"version": 1, "findings": {"<id>": {"state": "open|known|dismissed", "ticket": "", "reason": "", "updated": "<ISO>"}}, "snapshot": {"generated": "<ISO>", "findings": ["<id>"], "families": {"<family>/<layer>": "<run id>"}}}`.

## Review Focus

- A signed row whose `run.json` is missing, or whose `Run` column id differs from `run.json` `id`, must show as `no-evidence` / `stale-run`, never as passing. (Task 3)
- Golden results absent or empty must give "no golden results" (null rate), never 100%; a TRX with only the `<none>` sentinel counts zero cases. (Task 1)
- A finding id appearing in both `findings.json` and `dashboard-state.json` with a state, a state entry for a finding that no longer exists, and an unknown state string: the first applies, the second is kept but flagged `orphan`, the third is an error. (Tasks 2, 3)
- `known` without a ticket text or `dismissed` without a reason must be refused, so "known" cannot become a silent hide. (Task 2)
- A page's embedded JSON containing `</script>`, `<!--` or U+2028 (from `actual` text copied off a screen) must not break the page. (Task 4)

## File Structure

- Create: `plugins/wsbaser/skills/acceptance-dashboard/SKILL.md` — the flow and the template decision.
- Create: `scripts/golden.py`, `scripts/state.py`, `scripts/rollup.py`, `scripts/render.py`.
- Create: `assets/template.html` — the page; reads `window.__DASHBOARD__`.
- Create: `references/dashboard-json.md` — the `dashboard.json` shape and the state-storage rules.
- Create: `tests/helpers.py`, `test_golden.py`, `test_state.py`, `test_rollup.py`, `test_render.py`, `test_skill_docs.py`, `fixtures/…`.
- Modify: `plugins/wsbaser/README.md` (one table row).

---

### Task 1: `golden.py` — golden results reader

**Files:**
- Create: `plugins/wsbaser/skills/acceptance-dashboard/scripts/golden.py`
- Create: `tests/helpers.py` (puts `scripts/` and `../../acceptance-verify/scripts` on `sys.path`; exports `SKILL_DIR`, `FIXTURES`, `run_script(name, *args) -> (rc, out, err)`, same shape as `acceptance-catalogue/tests/helpers.py`)
- Create: `tests/fixtures/golden/results.trx` (12 `UnitTestResult`s: 8 passed + 1 failed `Golden_cases_match_the_oracle`, 2 passed + 0 failed `Known_findings_still_reproduce`, one `<none>` sentinel passed), `tests/fixtures/golden/Golden/findings.md` (two entries, one `Status: open` severity `wrong money`, one `Status: known`), `tests/fixtures/golden/Golden/known.json`
- Test: `tests/test_golden.py`

**Interfaces:**
- Produces:
  - `parse_trx(path) -> dict` → `{"cases": {<caseId>: {"match": "pass|fail|None", "known": "pass|fail|None"}}}`; uses `xml.etree.ElementTree`, ignores the namespace, ignores `<none>`; raises `GoldenError(ValueError)` on unparseable XML.
  - `parse_findings(path) -> list[dict]` → `{id, case, path, expected, actual, where, severity, status}` (ints for expected/actual, text for the rest; severity validated against the four values).
  - `load(trx=None, golden_dir=None) -> dict` → `{"available": bool, "total": int, "agree": int, "known": int, "failing": int, "rate": float|None, "cases": [...], "findings": [...]}`. Rule: a case **agrees** when its match theory passed; **known** when its known theory exists (it does not appear in the match theory); **failing** when its match theory failed. `rate = agree / total` where `total = agree + known + failing`, `None` when `total == 0`. Known cases count as disagreeing: they are pinned wrong answers.
  - CLI: `golden.py [--trx f] [--golden dir]` prints the `load` result as JSON; exit 2 and `error: …` on a bad file.
  - `class GoldenError(ValueError)`.

- [ ] **Step 1: Write the failing tests** in `test_golden.py`:
  - `test_trx_counts`: fixture TRX → `agree == 8`, `failing == 1`, `known == 2`, `total == 11`, `rate == 8/11` (assertAlmostEqual); the `<none>` row is not a case.
  - `test_no_inputs_is_not_available`: `load()` → `available False`, `rate is None`, `total 0`.
  - `test_sentinel_only_trx`: a TRX with only the `<none>` case → `rate is None`, `available True`, `total 0`.
  - `test_findings_md_parsed`: fixture → two entries with `id` starting `F-`, `severity "wrong money"`, ints for `expected`/`actual`, `status` `open` / `known`.
  - `test_bad_severity_and_bad_xml_raise`: severity `urgent` → `GoldenError`; `"<not xml"` TRX → `GoldenError`.
  - `test_cli_json_and_error_exit`: valid args exit 0 with JSON; missing file exit 2, stderr starts `error:`.
- [ ] **Step 2: Run to verify failure**
  Run: `python -m unittest discover -s plugins/wsbaser/skills/acceptance-dashboard/tests -p "test_golden.py" -v`
  Expected: ImportError/failures (`golden` missing).
- [ ] **Step 3: Implement** `golden.py` to the interface above (regex over `testName` for `Golden_cases_match_the_oracle\(caseId: "(.*)"\)` and `Known_findings_still_reproduce\(…\)`; line-based parse of `findings.md` entries split on `^## F-`).
- [ ] **Step 4: Run to verify pass** — same command; Expected: all PASS.
- [ ] **Step 5: Commit**
  ```bash
  git add plugins/wsbaser/skills/acceptance-dashboard
  git commit -m "feat(acceptance): dashboard golden results reader"
  ```

---

### Task 2: `state.py` — finding decisions and the last-run snapshot

**Files:**
- Create: `scripts/state.py`
- Test: `tests/test_state.py`

**Interfaces:**
- Produces:
  - `STATES = ("open", "known", "dismissed")`; `class StateError(ValueError)`.
  - `load(path) -> dict` — returns `{"version": 1, "findings": {}, "snapshot": {}}` when the file is absent; raises `StateError` on bad JSON, wrong `version`, or an unknown state string.
  - `save(path, state) -> None` — writes sorted-key, 2-space JSON with LF endings, creating parent folders; atomic (write temp file then `os.replace`).
  - `decide(state, finding_id, decision, ticket="", reason="", now=None) -> dict` — returns a new state; `known` requires non-blank `ticket`, `dismissed` requires non-blank `reason`, `open` clears both; `now` is an ISO string defaulting to UTC now; `StateError` otherwise.
  - `with_snapshot(state, generated, finding_ids, family_runs) -> dict` — replaces `snapshot` with `{"generated", "findings": sorted ids, "families": {"<family>/<layer>": "<run id>"}}`.
  - CLI: `state.py <file> decide <finding-id> open|known|dismissed [--ticket T] [--reason R]`; `state.py <file> show`. This is the path for the file fallback; with the `db` capability the page writes the same record shape.

- [ ] **Step 1: Write the failing tests** in `test_state.py`:
  - `test_load_absent_is_empty`; `test_save_load_round_trip` (in a temp dir, nested path).
  - `test_known_requires_ticket` and `test_dismissed_requires_reason` (whitespace-only also refused); `test_open_clears_ticket_and_reason`.
  - `test_unknown_state_in_file_raises`: file with `"state": "fixed"` → `StateError`.
  - `test_snapshot_replaces_and_sorts`.
  - `test_cli_decide_then_show`: `decide F-1 known --ticket PAY-12` exits 0; `show` prints JSON containing `PAY-12`; `decide F-1 known` (no ticket) exits 1 with `error:`.
- [ ] **Step 2: Run to verify failure** (`-p "test_state.py"`); Expected: failure, module missing.
- [ ] **Step 3: Implement** `state.py` to the interface; no ticket-tracker calls of any kind (it stores the text the user typed).
- [ ] **Step 4: Run to verify pass**; Expected: PASS.
- [ ] **Step 5: Commit** `feat(acceptance): dashboard finding state file`.

---

### Task 3: `rollup.py` — the roll-up and its tests

**Files:**
- Create: `scripts/rollup.py`
- Create fixtures under `tests/fixtures/rollup/`: `catalogue.md` (two `signed` rows — `tax-card-monthly-preview` layers `api, ui` with pages `api: …/aaa, ui: …/bbb`, run `r-2`; `overrides-reset` layer `api`, one unlabelled page, run `r-1` — plus one `open` row `journal`, plus one `no code` row `payroll-run`), `results/tax-card-monthly-preview/api/run.json` (`id r-2`, `audit.notAPass 1`, `newlyFailing ["3.2"]`), `results/overrides-reset/run.json` (`id r-1`, clean, `newlyFailing []`), `results/tax-card-monthly-preview/api/findings.json` (three findings: `wrong state`, `wrong money`, `cosmetic`, ids `a-step-3.2`, `b-step-1.4`, `c-step-5.1`; the `wrong money` one lists `families: ["tax-card-monthly-preview", "overrides-reset"]`), `state.json` (finding `c-step-5.1` `dismissed` with a reason, finding `gone-1` `known` with ticket), and a prior `snapshot` listing only `a-step-3.2` with `tax-card-monthly-preview/api` → run `r-1`. Note: the `ui` page has no `run.json` on purpose.
- Test: `tests/test_rollup.py`

**Interfaces:**
- Consumes: `catalogue.parse`, `catalogue.layers_of`, `catalogue.page_for` (labelled lookups raise `CatalogueError`; treat as "no page for that layer"), `golden.load` result dict (Task 1), `state.load` dict (Task 2).
- Produces:
  - `SEVERITY_RANK = {"wrong money": 0, "wrong state": 1, "wrong message": 2, "cosmetic": 3}`.
  - `roll_up(catalogue_text: str, results_dir: Path | None, golden_result: dict, state: dict, module: str, now: str) -> dict` — pure; the `dashboard.json` shape documented in `references/dashboard-json.md`:
    - `module`, `generated`, `stateStore` (`"file"` default; the caller overrides to `"db"`).
    - `matrix`: one entry per catalogue row: `family, priority, oracle, status, layers: [{layer, state, run, artifact, audit}]`. A layer `state` is: row status when the row is not `signed`; for `signed`: `no-evidence` (no `run.json`), `stale-run` (catalogue `Run` ≠ `run.json` `id`), `in-progress`/`partial` flag kept as `flags`, `fail` (open product findings affecting this family, or `audit.notAPass > 0`), else `pass`. A layer the row does not have is omitted.
    - `counts`: `{"families": n, "byStatus": {<each status>: n}, "signedPass": n, "signedFail": n, "signedNoEvidence": n}` — computed from the matrix rows (a row is fail/no-evidence if any of its layers is).
    - `golden`: the `golden.load` dict, plus `rateText` (`"8 of 11 cases agree (73 %)"`, or `"no golden results"`).
    - `findings`: ranked list (severity rank, then state `open` < `known` < `dismissed`, then id); each: the finding fields, `source` (`acceptance` | `golden`), `state`, `ticket`, `reason`, `isNew` (id not in `state.snapshot.findings`), `family`/`families`, and `bugDraft` — golden entries get a synthesized draft (`summary` `Bug: <case> <path>`, expected, actual, `whereToStart` = `where`). Findings are deduplicated by id across layers.
    - `orphans`: state entries whose id is in no current finding (kept in state, listed here).
    - `newlyFailing`: `{"steps": [{family, layer, run, step}], "findings": [id…]}` — steps from a `run.json` `newlyFailing` only when that run id differs from `state.snapshot.families["<family>/<layer>"]` (a run already seen by the last dashboard does not repeat); findings = `isNew` ids that are `open`.
    - `warnings: [str]` — each `no-evidence`/`stale-run`, each orphan, golden unavailable.
  - `RollupError(ValueError)` for an unknown severity in a `findings.json` or an unknown state.
  - CLI: `rollup.py <module> <catalogue.md> --results <dir> [--trx f] [--golden dir] [--state file] [--out dashboard.json] [--store file|db]`. Reads the catalogue through `catalogue.py` only; prints a one-line summary (`<n> families, <m> findings (<k> open), <j> newly failing`) and exit 0; `error: …` exit 2 on bad input. With `--state`, after writing it saves a new snapshot through `state.with_snapshot` **only when `--save-snapshot` is passed** (SKILL.md passes it after a successful publish, so a failed publish does not consume "newly failing").

- [ ] **Step 1: Write the failing tests** in `test_rollup.py` (fixture copied to a temp dir where a test edits it):
  - `test_matrix_counts`: `counts.families == 4`, `byStatus == {"no code":1,"open":1,"prepared":0,"run":0,"signed":2}`. Layer states: `tax-card-monthly-preview` api = `fail` (`audit.notAPass` 1), ui = `no-evidence` (no `run.json`); `overrides-reset` = `fail` (the `wrong money` finding names it in `families`). Row precedence is `no-evidence` over `fail` over `pass`, so `signedNoEvidence == 1` (tax-card), `signedFail == 1` (overrides-reset), `signedPass == 0`. `journal` and `payroll-run` show their own status and no results.
  - `test_ranking_order`: finding ids in order `b-step-1.4` (wrong money), `a-step-3.2` (wrong state), `c-step-5.1` (cosmetic, dismissed).
  - `test_state_applied_and_orphan`: `c-step-5.1.state == "dismissed"` with its reason; `gone-1` appears in `orphans` and in `warnings`; other findings `state == "open"`.
  - `test_newly_failing`: `a-step-3.2.isNew == False`; `b-step-1.4.isNew == True`; `newlyFailing.findings == ["b-step-1.4"]`; run `r-2` differs from the snapshot's `r-1` so step `3.2` is listed; after saving a snapshot whose `families` holds `r-2` and re-running, the steps list is empty.
  - `test_stale_run_and_no_evidence`: edit the catalogue `Run` for `overrides-reset` to `r-0` → layer state `stale-run`; delete its `run.json` → `no-evidence`; both produce warnings; neither counts as `signedPass`.
  - `test_unsigned_rows_never_read_results`: put a `run.json` with a failing audit under `journal/`; `journal`'s layer state stays `open` and `counts.signedFail` is unchanged.
  - `test_golden_unavailable_rate_text` (`"no golden results"`) and `test_golden_rate_text` (using `golden.load` fixture result: `"8 of 11 cases agree (73 %)"`); golden findings merge into `findings` with `source == "golden"` and a bug draft starting `Bug:`.
  - `test_unknown_severity_raises` (`RollupError`) and `test_cli_writes_dashboard_json` (exit 0, valid JSON, summary line printed; `--save-snapshot` writes the state file; missing catalogue → exit 2).
- [ ] **Step 2: Run to verify failure** (`-p "test_rollup.py"`); Expected: failures, `rollup` missing.
- [ ] **Step 3: Implement** `roll_up` and the CLI. Layer-to-results mapping: a catalogue page label (`api`/`ui`) gives the folder; an unlabelled single page maps to `<family>/` directly and the layer name is the row's only layer. Findings affecting a family: those under its own folder plus any finding anywhere whose `families` names it. Write `references/dashboard-json.md` from the shape above in the same step.
- [ ] **Step 4: Run to verify pass**, then the whole acceptance-verify, acceptance-catalogue and golden-tests suites; Expected: all PASS.
- [ ] **Step 5: Commit** `feat(acceptance): dashboard roll-up of catalogue, runs, findings and golden results`.

---

### Task 4: `render.py` and `assets/template.html`

**Files:**
- Create: `scripts/render.py`, `assets/template.html`
- Test: `tests/test_render.py`

**Interfaces:**
- Consumes: `dashboard.json` shape (Task 3, `references/dashboard-json.md`).
- Produces: `render(dashboard: dict, template_text: str) -> str` replaces the single marker `/*__DASHBOARD_JSON__*/null` in the template with the JSON assigned to `window.__DASHBOARD__`, escaping `</` as `<\/`, `<!--` as `<\!--`, U+2028/2029 as ` `/` `; raises `ValueError` if the marker is missing or appears twice. CLI: `render.py dashboard.json [--out dashboard.html]`.
- Template sections, in this order, each with an `id`: `#summary` (counts, `stateStore` note: "Finding state is kept in: <db | results/dashboard-state.json>", golden rate), `#matrix` (family × layer table, status badge per cell; `no code`, `open`, `prepared`, `run` shown muted, `signed` coloured by `pass` / `fail` / `no-evidence` / `stale-run`; link to `artifact` when present), `#new` (newly failing steps and findings), `#findings` (ranked cards: severity badge, issue, expected/actual, `where`, evidence links, **Copy bug draft** button copying `bugDraft` as text, state selector `open|known|dismissed` with ticket/reason fields), `#golden` (rate and the known/failing case list), `#warnings`.
- State behaviour in the template JS: functions `loadState()`, `saveDecision(id, decision, ticket, reason)`. When `window.claude` exposes the `db` capability the functions use it (exact call shapes: load the `artifact-capabilities` skill and copy from its typed definitions; do not guess); otherwise decisions apply in memory and the page shows a **Copy state JSON** button that copies the `findings` object in the `dashboard-state.json` shape, so the user can save it; `known` without ticket and `dismissed` without reason are refused in the UI with the same messages as `state.py`. The template never renders ticket-creation controls and never calls a tracker.

- [ ] **Step 1: Write the failing tests** in `test_render.py`:
  - `test_marker_replaced_once`: rendered output contains `window.__DASHBOARD__ =` followed by the JSON, and no leftover marker.
  - `test_dangerous_strings_escaped`: a finding whose `actual` is `"</script><!--  "` renders with none of the raw sequences inside the script block; `json.loads` of the extracted payload round-trips the original text.
  - `test_missing_or_duplicate_marker_raises`.
  - `test_template_has_sections`: the shipped template contains ids `summary`, `matrix`, `new`, `findings`, `golden`, `warnings`, and the strings `Copy bug draft`, `Copy state JSON`, `dashboard-state.json`; it contains no `file a ticket`/`createJira`-style text (assert none of `jira`, `ticket creation` case-insensitively except the `ticket` input label).
  - `test_template_js_parses`: extract the `<script>` body to a temp file; `node --check` passes (`skipUnless(shutil.which("node"))`, same pattern as `acceptance-prepare/tests/test_template_js.py`).
  - `test_end_to_end_render_of_rollup_fixture`: run `rollup.roll_up` on the Task 3 fixture then `render`; output is non-empty HTML and contains `b-step-1.4`.
- [ ] **Step 2: Run to verify failure**; Expected: failures, `render` missing.
- [ ] **Step 3: Implement** `render.py`, then write `assets/template.html` (single file, no external requests, light/dark via `prefers-color-scheme`, matrix and ranked cards; follow the `artifact-design` skill for layout). Load `artifact-design` and `artifact-capabilities` before writing the template.
- [ ] **Step 4: Run to verify pass**; Expected: all PASS.
- [ ] **Step 5: Commit** `feat(acceptance): dashboard template and renderer`.

---

### Task 5: `SKILL.md`, docs test, README row

**Files:**
- Create: `plugins/wsbaser/skills/acceptance-dashboard/SKILL.md`
- Modify: `plugins/wsbaser/README.md` (add after the `acceptance-catalogue` row: `| /wsbaser:acceptance-dashboard | Roll a module's signed acceptance runs, findings and golden results into one release-gate page |`)
- Test: `tests/test_skill_docs.py`

**Interfaces:**
- Consumes: script CLIs of Tasks 1–4.
- Produces: SKILL.md with frontmatter `name: wsbaser:acceptance-dashboard` and a `description` ≤ 1024 chars naming triggers (`/wsbaser:acceptance-dashboard <module>`, "release gate", "acceptance dashboard", "roll up the runs"). Body, in order:
  1. Inputs asked at run time: module, FE repo (catalogue at `tests/acceptance/<module>/catalogue.md`), results folder (or "fetch from the artifacts"), BE `Golden` folder and/or TRX path. Nothing stored.
  2. Capability check: load `artifact-capabilities`, read the roster; `db` present → state in the page's db (`--store db`); absent → `results/dashboard-state.json` and say so in the page and the report; do not stop to ask.
  3. Fetch: for each `signed` row (`catalogue.py <catalogue> rows`), read each page's `results/run.json` and `findings.json` with the Artifact tool into the results-folder layout above (skip the fetch when a local results folder was given).
  4. Run `rollup.py`, read its warnings and fix inputs (never edit evidence); `render.py`; publish with the Artifact tool; then rerun `rollup.py … --save-snapshot` so "newly failing" is measured from this publish.
  5. Report: inputs read (counts and paths), the page's sections, state store used and why, the template decision (new template, with the reason above), and an explicit line: "No tickets were filed."
  6. Rules: never files tickets or edits product code or `catalogue.md`; `no code` rows are shown, not judged; no release verdict is computed.
  7. Walking-skeleton gate (roadmap): the page shows `tax-card-monthly-preview` and the golden results, with findings ranked.

- [ ] **Step 1: Write the failing tests** in `test_skill_docs.py` (same shape as `acceptance-catalogue/tests/test_skill_docs.py`): frontmatter name and description length; every `scripts/*.py` and `references/*.md` path named in SKILL.md exists; required phrases `catalogue.py`, `rollup.py`, `render.py`, `--save-snapshot`, `dashboard-state.json`, `artifact-capabilities`, `No tickets were filed`, `generate-test-report`, and each of `catalogue.STATUSES`; SKILL.md does not contain the words `file the ticket`; the README contains the new row.
- [ ] **Step 2: Run to verify failure**; Expected: failures (SKILL.md missing).
- [ ] **Step 3: Write SKILL.md and the README row** to the outline above (steps are commands with arguments; no prose the scripts already enforce).
- [ ] **Step 4: Run every suite**
  Run: `for s in acceptance-dashboard acceptance-verify acceptance-catalogue acceptance-prepare golden-tests; do python -m unittest discover -s plugins/wsbaser/skills/$s/tests -v || break; done`
  Expected: all PASS.
- [ ] **Step 5: Commit** `feat(acceptance): acceptance-dashboard skill and README row`.

---

## Self-Review

- **Spec coverage:** matrix family × layer × status (Task 3 `matrix`, Task 4 `#matrix`); only signed rows feed it (Task 3 test `unsigned_rows_never_read_results`); oracle agreement rate from golden results (Task 1, `golden.rateText`); findings ranked with evidence and **Copy bug draft** (Tasks 3, 4); known / dismissed / open state in the db capability or `results/dashboard-state.json` with the report line (Tasks 2, 4, 5); newly failing since the last dashboard run (Task 3 test, `--save-snapshot`); golden `known` rows listed (Task 4 `#golden`); never files tickets (Global Constraints, Task 4 test, Task 5 report line); decision on `generate-test-report` (section above, SKILL.md, report); unittest roll-up tests over a fixture of two signed rows, one open row, two `run.json` and one `findings.json` (Task 3).
- **Type consistency:** `golden.load` dict (Task 1) is the `golden_result` argument of `roll_up` (Task 3); `state.load`/`with_snapshot` (Task 2) are what the CLI uses; `dashboard.json` keys are the ones `render` and the template read.
- **Interpretation recorded:** `run.json` on disk carries audit grades and diffs but not per-step status counts, so a signed layer is `pass`/`fail` from `audit.notAPass` and affecting findings, not from step totals. If the first real run shows this is too coarse, add a `counts` field in `finish.py` as its own change; it is out of this session.
