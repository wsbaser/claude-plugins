# Session 4: acceptance-verify execution modes and catalogue.py — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** acceptance-verify runs each step in the mode its `layer` names (api, sql or ui), takes the flags `--layer`, `--env`, `--resume`, `--step`, `--next` and `--families`, and owns `scripts/catalogue.py`, the only parser of a module's `catalogue.md`.

**Architecture:** The skill is agent-driven, so each flag becomes a small script the agent calls and a unit test can exercise. `step.py` gains `--layer` and leaves out clip handling for api and sql steps. A new `scripts/scope.py` turns `--layer/--step/--resume/--env` into a run plan: which steps to run, which to record as `skip`, where a resumed run picks up. It also writes `scope` and `env` into `results/run.json`. A new `scripts/catalogue.py` parses `catalogue.md`, picks the `--next` row and writes cells back. SKILL.md and the references describe the flow. `finish.py` and the template do not change.

**Tech Stack:** Python 3.11 standard library only; tests use `unittest` (no pytest in this environment).

**Spec:** `docs/superpowers/specs/2026-11-04-payroll-release-verification-design.md` (§5 acceptance-verify: "API mode per step", "One family per run; no batch", "Speed"; §8b stages 4 and 6; §7). Scope and fixed names: `roadmap.md`, sections "Names later sessions rely on" and "Session 4".

## Global Constraints

- Python tests use the standard library `unittest`; no pytest, no third-party packages.
- Tests run with: `python -m unittest discover -s plugins/wsbaser/skills/acceptance-verify/tests -v` (from the repo root).
- Catalogue columns, exactly and in order: `Family | Layer | Priority | Oracle | Pages | Status | Run | Signed`.
- Catalogue Status values, exactly: `no code`, `open`, `prepared`, `run`, `signed`.
- Step `layer` values: `api` | `ui` | `sql`. Verify flags: `--layer api|ui`, `--env <local | url+tenant>`, `--resume`, `--step <id>`, `--next`, `--families a,b`.
- An out-of-layer step is recorded as `skip` with reason exactly `layer not in scope`.
- One family per run; no whole-module batch. Publishing after every phase stays.
- Credentials never enter a page, run data, evidence or a report. Environment URL, tenant and login are run-time inputs and are never written into the page's run data.
- Deployed runs only against a URL that carries a dev/test marker (§7).
- The verification reports and never fixes product code or files tickets.
- Commit messages: `feat(acceptance): <summary>`, ending with `Co-Authored-By:` per the session's attribution reminder. Format only the files you changed.

## Decisions this plan makes (spec leaves them to the builder)

- **`--layer api` covers `api` and `sql` steps; `--layer ui` covers `ui` steps.** An sql step is a backend read, so it belongs to the backend pass. That way the two passes in the gate (`--layer api`, then `--layer ui`) cover all three layers together.
- **`--layer` needs a `layer` on every step.** If any step lacks one (a ticket page), `--layer` is an error and does not silently skip steps. Without `--layer`, a step with no layer runs as `ui`, as it does today.
- **A layer-scoped run keeps earlier results.** An out-of-layer step that already has a result in the page (`run-data.json` `results.steps`) keeps it, and the run becomes `partial: true`. Only an out-of-layer step with no earlier result gets a `skip` file. So the UI pass does not erase the API pass.
- **`--env` syntax:** `local`, or `<url>+<tenant>` split at the last `+` (`https://dev.my7c.is+martin`). The URL must be http(s) and contain one of `dev`, `test`, `staging`, `uat`, `localhost`, `127.0.0.1`.
- **`--resume` reuses the work folder and the run id from `results/run.json`.** Done means the step has a `results/steps/<id>.json` file (a `skip` file counts). A raw file without a step file does not count. The run continues with the first in-scope step that has no step file; its phase is the resume phase. The recorded `--layer` and `--env` apply; passing different ones is an error.
- **A new run (not `--resume`) needs an empty `results/steps/`.** A `--step` rerun starts from a fresh `extract.py` work folder (the page already holds the earlier results), and its run is `partial: true`.
- **Priority** is `P<n>` or `<n>`, with lower first and file order breaking ties. **Pages** holds entries separated by `,` or `<br>`. Each entry may carry an `api:` / `ui:` prefix, and a markdown link `[t](url)` resolves to its url.
- **After a `--next` run's final publish,** `catalogue.py mark-run` sets the row's Status to `run` and its Run cell to the run id. It never touches `signed`, `Signed`, `open` or `no code` rows; sign-off stays the user's.

## Review Focus

- A catalogue cell holding `\|`, a markdown link, `<br>` or uneven spacing, or a row with no trailing pipe, must parse to the same row values (Task 1: `test_cells_with_escaped_pipe_link_and_br`, `test_row_without_trailing_pipe`).
- `--next` when every row is `signed`, `open` or `no code` must say "no prepared or run family" with exit 2, not crash or pick a signed row (Task 1: `test_next_none_left`, `test_cli_next_none_exit_2`).
- A run killed between `__av.end()` and `step.py` leaves `raw/<id>.json` without `steps/<id>.json`. `--resume` must rerun that step (Task 3: `test_resume_reruns_step_with_raw_only`).
- `--layer` on a ticket page whose steps have no `layer` must fail with a message and write no skip files (Task 3: `test_layer_on_page_without_layers_is_error`).
- `--env` with a production-looking URL, or a URL without a tenant, must be refused before anything is written (Task 3: `test_env_production_url_refused`, `test_env_missing_tenant_refused`).

---

### Task 1: `scripts/catalogue.py` — the single catalogue parser

**Files:**
- Create: `plugins/wsbaser/skills/acceptance-verify/scripts/catalogue.py`
- Create: `plugins/wsbaser/skills/acceptance-verify/tests/helpers.py`
- Create: `plugins/wsbaser/skills/acceptance-verify/tests/fixtures/catalogue.md`
- Test: `plugins/wsbaser/skills/acceptance-verify/tests/test_catalogue.py`

**Interfaces:**
- Produces (Task 4 documents them; session 7 reuses them):
  - `COLUMNS: tuple[str, ...]` = the 8 column names; `STATUSES: tuple[str, ...]` = the 5 status values; `RUNNABLE = ("prepared", "run")`.
  - `class CatalogueError(ValueError)`. Messages name the 1-based line number where one applies.
  - `@dataclass(frozen=True) class Row: family: str, layer: str, priority: int, oracle: str, pages: tuple[str, ...], status: str, run: str, signed: str, line: int` (`line` is the 0-based index into `text.splitlines()`).
  - `parse(text: str) -> list[Row]`, `load(path) -> list[Row]`
  - `next_row(rows: list[Row], families: list[str] | None = None) -> Row | None`
  - `page_for(row: Row, layer: str | None = None) -> str`
  - `set_cells(text: str, family: str, **cells: str) -> str` (keys are lowercase column names: `status`, `run`, `signed`, …)
  - `mark_run(text: str, family: str, run_id: str) -> str`
  - CLI: `catalogue.py <catalogue.md> rows` (JSON list of rows) · `next [--families a,b] [--layer api|ui]` (JSON `{family, priority, status, page}`; exit 2 with `no prepared or run family` on stderr when none) · `mark-run <family> <run-id>` (rewrites the file in place). Errors print `error: …` and exit 1.
- `helpers.py` produces `SKILL_DIR`, `SCRIPTS`, `FIXTURES` and puts `SCRIPTS` on `sys.path`, the way `acceptance-prepare/tests/helpers.py` does. It also provides `run_script(name: str, *args) -> (int, str, str)` (returncode, stdout, stderr) via `subprocess` with `sys.executable`.

- [ ] **Step 1: Write the fixture and failing tests**

`fixtures/catalogue.md`, laid out so line numbers are fixed:
- line 1 is `# Payroll catalogue`;
- line 2 is blank;
- line 3 is a one-line paragraph;
- line 4 is blank;
- line 5 is the header and line 6 the separator;
- lines 7–11 are the rows below, in this order;
- line 12 is blank, and line 13 is a trailing paragraph.

| Family | Layer | Priority | Oracle | Pages | Status | Run | Signed |
|---|---|---|---|---|---|---|---|
| `payroll-run` | api | P1 | — | | no code | | |
| tax-card-monthly-preview | api, ui | P2 | rsk-2026 | api: https://claude.ai/artifact/aaa, ui: https://claude.ai/artifact/bbb | prepared | | |
| overrides-reset | api | P1 | — | [page](https://claude.ai/artifact/ccc) | signed | r-1 | 2026-11-20 |
| year-rollover | api | P3 | rsk-2026 | https://claude.ai/artifact/ddd | run | r-2 | |
| journal | ui | 2 | — | https://claude.ai/artifact/eee | open | | |

Tests in `test_catalogue.py` (`class Catalogue(unittest.TestCase)`):
- `test_parse_rows`: 5 rows; `rows[0].family == "payroll-run"` (backticks stripped); `rows[1].priority == 2`; `rows[1].pages == ("api: https://claude.ai/artifact/aaa", "ui: https://claude.ai/artifact/bbb")`; `rows[2].run == "r-1"`; `rows[4].priority == 2`.
- `test_next_by_priority`: `next_row(rows).family == "tax-card-monthly-preview"` (P2 prepared beats P3 run; the P1 rows are `no code` and `signed`).
- `test_next_tie_keeps_file_order`: give `year-rollover` priority `P2` via `set_cells` and reparse. `next_row` is still `tax-card-monthly-preview`.
- `test_next_families_limits`: `next_row(rows, ["year-rollover", "journal"]).family == "year-rollover"`.
- `test_next_unknown_family_is_error`: `CatalogueError` whose message contains `unknown families: nope`.
- `test_next_none_left`: set every row's Status to `signed`. `next_row` returns `None`.
- `test_page_for_layer`: on the `tax-card-monthly-preview` row, `page_for(row, "ui")` is `https://claude.ai/artifact/bbb` and `page_for(row, "api")` is `…/aaa`. `page_for(row)` with no layer raises `CatalogueError` containing `several pages`.
- `test_page_for_link_and_single`: `overrides-reset` gives `https://claude.ai/artifact/ccc`; `year-rollover` with `layer="ui"` gives `…/ddd` (one unlabelled page serves any layer).
- `test_page_for_no_page`: `payroll-run` raises an error containing `has no page`.
- `test_bad_status_names_line`: replace `open` with `opened`. The error contains `line 11` and `opened`.
- `test_missing_table`: `parse("# nothing\n")` raises an error containing `no catalogue table`.
- `test_wrong_cell_count` and `test_duplicate_family`: each raises `CatalogueError`.
- `test_bad_priority`: `high` raises an error containing `Priority`.
- `test_cells_with_escaped_pipe_link_and_br`: an Oracle cell `a \| b` parses to `a | b`. A Pages cell `[x](https://claude.ai/artifact/1)<br>ui: https://claude.ai/artifact/2` gives two pages, and `page_for(row, "ui")` returns the second.
- `test_row_without_trailing_pipe`: a row line with no closing `|` parses like the same row with one.
- `test_set_cells_preserves_rest`: after `set_cells(text, "journal", status="prepared")`, only that row's line differs from the original. Every other line, including the text before and after the table, is byte-identical. An Oracle cell holding `|` is written back as `\|`.
- `test_mark_run`: `mark_run` on `tax-card-monthly-preview` with `r-9` gives Status `run` and Run `r-9`. On `overrides-reset` (signed), `open` or `no code` it raises `CatalogueError`.
- `test_cli_next` / `test_cli_next_none_exit_2` / `test_cli_mark_run`: `run_script("catalogue.py", <tmp copy>, "next", "--layer", "ui")` exits 0 and its stdout JSON has `page == "https://claude.ai/artifact/bbb"`. The all-signed copy exits 2. `mark-run` rewrites the tmp file, and `load` sees the new Status.

- [ ] **Step 2: Run, expect failure**

Run: `python -m unittest discover -s plugins/wsbaser/skills/acceptance-verify/tests -p "test_catalogue.py" -v`
Expected: ERROR, `ModuleNotFoundError: No module named 'catalogue'`.

- [ ] **Step 3: Implement `catalogue.py`**

- The table is the first block of `|` lines whose header cells equal `COLUMNS`; the separator line follows it.
- Split cells on unescaped `|` (`re.split(r"(?<!\\)\|", …)`), strip the leading and trailing empty pieces, unescape `\|`, and trim.
- `—`/`-`/empty are kept as the literal cell text (no special meaning beyond Pages).
- Pages splits on `,` and `<br>` (case-insensitive, also `<br/>`) and drops empties.
- `page_for` strips an `api:`/`ui:` label and resolves `[t](url)` to `url`.
- `set_cells` validates `status` against `STATUSES` and rewrites only the row's line as `| ` + ` | `.join(cells) + ` |`.

The module docstring states the columns, the status values, the CLI, and that every later skill reads and writes the catalogue through this module.

- [ ] **Step 4: Run, expect pass**

Run: same command. Expected: all `test_catalogue` tests OK.

- [ ] **Step 5: Commit**

```bash
git add plugins/wsbaser/skills/acceptance-verify/scripts/catalogue.py plugins/wsbaser/skills/acceptance-verify/tests
git commit -m "feat(acceptance): catalogue.py, the single catalogue parser with --next selection"
```

---

### Task 2: step modes by layer in `step.py`

**Files:**
- Modify: `plugins/wsbaser/skills/acceptance-verify/scripts/step.py` (docstring; `main()` lines 41–123)
- Create: `plugins/wsbaser/skills/acceptance-verify/tests/fixtures/three-layer/run-data.json`
- Test: `plugins/wsbaser/skills/acceptance-verify/tests/test_step_layers.py`

**Interfaces:**
- Consumes: `helpers.run_script`, `helpers.FIXTURES` (Task 1); `http_evidence.entries(calls, wd, run_id, sid, key, ok)` (existing).
- Produces:
  - `step.py <workdir> <run-id> <step-id> [--layer api|sql|ui] [--key …] [--ok …] [--draft …]`.
  - `LAYERS = ("api", "sql", "ui")` and `step_layer(step: dict, flag: str | None) -> str` (raises `SystemExit("error: …")` on mismatch or unknown value).
  - Every step file now carries `"layer"`.
- The fixture `three-layer/run-data.json` is also used by Task 3. It is a family page (`meta.scope: "family"`, `meta.ticket: "payroll:canary-lite"`, `meta.family: "payroll:canary-lite"`) with phases 1 and 2 and steps `1.1` (`layer: "api"`, ph 1), `1.2` (`layer: "sql"`, ph 1) and `2.1` (`layer: "ui"`, ph 2), each with `d` and `e` text and `ac: ["AC1"]`. Copy the minimal required top-level keys from `acceptance-prepare/tests/fixtures/family-good.json`.

- [ ] **Step 1: Write the failing tests** (`class StepLayers(unittest.TestCase)`; each test copies the fixture into a temp workdir)

- `test_api_step_writes_no_clip`: the workdir holds `evidence/r-1/1.1.mp4` (any bytes) and `results/raw/1.1.json` with `ms: 4000`, one passing check and one call `{method:"GET", url:"/api/x", status:200, ms:12, req:"", res:"{}"}`. After `step.py <wd> r-1 1.1 --layer api`, `steps/1.1.json` has no `video` key, `layer == "api"`, `status == "pass"`, and `len(http) == 1`. Stdout contains no `needs: actions`.
- `test_layer_defaults_from_run_data`: the same call without `--layer` gives `layer == "api"` and no `video`.
- `test_sql_step_tables_from_draft`: there is no raw file. The draft has `tables: [{title, cols:["Id"], rows:[["7"]], source:"SQL: SELECT Id FROM [{{SCHEMA}}].[X]"}]` and one check. The step file has that table with `key: true` (set when no table has `key`), no `video`, and `status == "pass"`.
- `test_sql_step_without_sql_table_prints_needs`: a draft with a check but no table. Stdout contains `needs: tables` and `api.py sql`.
- `test_api_step_calls_from_draft`: no raw; the draft `calls` uses the call shape above, with `res` containing `"password": "x"`. The step file `http[0].res` contains `[redacted]` and not `"x"`.
- `test_api_step_without_call_prints_needs`: an api draft with checks but no calls. Stdout contains `needs: http`.
- `test_ui_step_unchanged`: `2.1` with an mp4 and a raw `ms: 3000` gets `video == {"src": "evidence/r-1/2.1.mp4", "dur": 3.0}` and `layer == "ui"`.
- `test_layer_mismatch_is_error`: `1.1 --layer ui` exits non-zero with `error:` and `layer` in its output, and writes no step file.
- `test_step_without_layer_is_ui`: remove `layer` from `2.1` in the copied run-data. The step file has `layer == "ui"`.

- [ ] **Step 2: Run, expect failure**

Run: `python -m unittest discover -s plugins/wsbaser/skills/acceptance-verify/tests -p "test_step_layers.py" -v`
Expected: FAIL. `video` is present for 1.1 and the `layer` key is missing.

- [ ] **Step 3: Implement in `step.py`**

- `step_layer`: the declared `step["layer"]`, else `ui`. A `--layer` flag that differs from a declared layer is an error: `error: step 1.1 is layer api; --layer ui does not match`.
- For `api`/`sql`: never set `video`.
- Calls: `raw.calls + draft.calls` go through `entries()`. The draft key `calls` is consumed here and not copied verbatim; draft `http` stays allowed and wins when present.
- `sql`: if no `tables` entry has a `source` starting with `SQL:`, print `needs: tables: put the rows read with verify-backend's api.py sql into results/drafts/<id>.json as a tables entry with source "SQL: …"`. Otherwise mark the first SQL table `key: true` when no table has `key`.
- `api`: no `http` prints `needs: http: …`.
- The `needs: actions` warning applies to `ui` steps only.
- Write `r["layer"]`.
- The summary line names the layer (`1.1 [api]: pass (…)`).
- Update the docstring with the modes.

- [ ] **Step 4: Run, expect pass**

Run: same command, then the whole suite (`-p "test_*.py"`). Expected: all OK.

- [ ] **Step 5: Commit**

```bash
git add plugins/wsbaser/skills/acceptance-verify/scripts/step.py plugins/wsbaser/skills/acceptance-verify/tests
git commit -m "feat(acceptance): api and sql step modes in step.py without clips"
```

---

### Task 3: `scripts/scope.py` — `--layer`, `--env`, `--step`, `--resume`

**Files:**
- Create: `plugins/wsbaser/skills/acceptance-verify/scripts/scope.py`
- Test: `plugins/wsbaser/skills/acceptance-verify/tests/test_scope.py`

**Interfaces:**
- Consumes: the `three-layer` fixture (Task 2); `helpers.run_script`.
- Produces:
  - `class ScopeError(ValueError)`
  - `LAYER_SCOPE = {"api": {"api", "sql"}, "ui": {"ui"}}`
  - `parse_env(text: str) -> dict`, which returns `{"target": "local"}` or `{"target": "deployed", "app": url, "tenant": tenant}`
  - `@dataclass class Plan: run: list[str]; skip: list[str]; keep: list[str]; resume_phase: int | None; values: dict; partial: bool`
  - `plan(data: dict, done: dict[str, dict], *, layer: str | None = None, step: str | None = None, resume: bool = False) -> Plan`. `data` is run-data.json, whose `results.steps` holds the earlier results. `done` maps a step id to its `results/steps/<id>.json`.
  - CLI: `scope.py <workdir> --env <local|url+tenant> --run-id <id> [--layer api|ui] [--step <id>] [--family <module:family>]`, or `scope.py <workdir> --resume [--layer …] [--env …]`. It writes the `skip` step files (`{"id", "status": "skip", "layer", "summary": "layer not in scope"}`) and merges into `results/run.json`: `id`, `env` (merged into an existing env object; `app`/`tenant` only for deployed), `scope: {"layer", "step", "family", "resume"}`, `partial` (only when true) and `inProgress: true`. Other run.json keys stay as they are. It prints `run <id>`, `steps: …`, `skip (layer not in scope): …`, `kept from the earlier run: …`, `resume from phase N` and `values: {json}`. Errors print `error: …` and exit 1, before any file is written.

- [ ] **Step 1: Write the failing tests** (`class Scope(unittest.TestCase)`)

Unit tests on `plan` / `parse_env`:
- `test_layer_api_runs_api_and_sql`: `plan(data, {}, layer="api")` gives `run == ["1.1", "1.2"]`, `skip == ["2.1"]`, and `partial is False`.
- `test_layer_ui_keeps_earlier_results`: `data["results"]["steps"]` holds `1.1` and `1.2` results. `plan(data, {}, layer="ui")` gives `run == ["2.1"]`, `skip == []`, `keep == ["1.1", "1.2"]`, and `partial is True`.
- `test_layer_on_page_without_layers_is_error`: delete every step's `layer`. `layer="api"` raises a `ScopeError` containing `layer`. Through the CLI, no file exists under `results/steps/` and there is no `results/run.json`.
- `test_no_layer_runs_all`: `run == ["1.1", "1.2", "2.1"]`.
- `test_step_partial`: `plan(data, {}, step="1.2")` gives `run == ["1.2"]` and `partial is True`. `step="9.9"` raises an error containing `no step 9.9`. `step="2.1", layer="api"` raises an error containing `not in layer`.
- `test_resume_skips_steps_with_results`: with `done = {"1.1": {...pass, values:{"A":"1"}}, "1.2": {...}}`, `plan(data, done, resume=True)` gives `run == ["2.1"]`, `resume_phase == 2` and `values == {"A": "1"}`.
- `test_resume_reruns_step_with_raw_only`: `done = {"1.1": …}` only. `run == ["1.2", "2.1"]` and `resume_phase == 1`.
- `test_resume_counts_skip_files`: with `layer="api"` and `done` holding `1.1`, `1.2` and a `skip` file for `2.1`, `run == []` and `resume_phase is None`.
- `test_resume_with_step_is_error`.
- `test_env_local` / `test_env_deployed`: `parse_env("https://dev.my7c.is+martin") == {"target": "deployed", "app": "https://dev.my7c.is", "tenant": "martin"}`.
- `test_env_production_url_refused`: `https://my7c.is+martin` raises an error containing `dev/test marker`.
- `test_env_missing_tenant_refused`: `https://dev.my7c.is` raises an error containing `tenant`. `ftp://dev.x+t` and `` raise too.

CLI tests:
- `test_cli_layer_writes_skip_and_run_json`: `scope.py <wd> --env local --run-id r-1 --layer api` exits 0. `steps/2.1.json == {"id": "2.1", "status": "skip", "layer": "ui", "summary": "layer not in scope"}`. `run.json` has `id == "r-1"`, `env.target == "local"`, `scope.layer == "api"`, `inProgress is True`, and no `partial`.
- `test_cli_preserves_run_json_keys`: an existing `run.json` holding `{"by": "x", "env": {"builds": [1]}}` keeps `by` and `env.builds`.
- `test_cli_new_run_refuses_nonempty_steps`: a leftover `steps/1.1.json` without `--resume` exits 1 with `fresh work folder` in stdout.
- `test_cli_resume`: run `--layer api`. Write `steps/1.1.json` by hand. Run `--resume`: it exits 0, and stdout contains `steps: 1.2` and `resume from phase 1`. `run.json.id` is still `r-1`. `--resume --layer ui` exits 1 (`recorded layer api`). `--resume` with no `run.json` exits 1 (`nothing to resume`).
- `test_cli_env_refused_writes_nothing`: `--env https://my7c.is+t --run-id r-1` exits 1, and `results/` has no files.

- [ ] **Step 2: Run, expect failure**

Run: `python -m unittest discover -s plugins/wsbaser/skills/acceptance-verify/tests -p "test_scope.py" -v`
Expected: ERROR, `No module named 'scope'`.

- [ ] **Step 3: Implement `scope.py`**

Follow the "Decisions" section above.
- In-scope steps are taken in `data["steps"]` order.
- `values` are merged from the `done` step files in step order.
- The CLI checks every input and computes the plan before writing anything.
- On `--resume`, `layer`, `env` and `run id` come from `run.json` `scope`/`env`/`id`. A different `--layer` or `--env` value is an error.
- The module docstring states how `--resume` decides what to skip: a step is done when its `results/steps/<id>.json` exists.

- [ ] **Step 4: Run, expect pass**

Run: the whole suite. Expected: all OK.

- [ ] **Step 5: Commit**

```bash
git add plugins/wsbaser/skills/acceptance-verify/scripts/scope.py plugins/wsbaser/skills/acceptance-verify/tests/test_scope.py
git commit -m "feat(acceptance): scope.py for --layer, --env, --step and --resume"
```

---

### Task 4: SKILL.md stage 4 wording and references

**Files:**
- Modify: `plugins/wsbaser/skills/acceptance-verify/SKILL.md` ("Inputs" lines 16–21, §1 "Load the run", §2 environment table and "ask, then remember", §3 "Plan the automation", §4 "Each step, five moves" and "After each phase", §6 step 1, and a new short section "Picking the next family (`--next`)")
- Modify: `plugins/wsbaser/skills/acceptance-verify/references/results.md` (run.json `env.target`, `scope`; step `layer`; `skip` with `layer not in scope`; draft `calls`)
- Modify: `plugins/wsbaser/skills/acceptance-verify/references/evidence.md` ("API steps (BE-only)": no screencast or clip; new "SQL steps" paragraph)
- Modify: `plugins/wsbaser/skills/acceptance-verify/references/phase-brief.md` (step 2 only for ui steps; pass `--layer`)
- Test: `plugins/wsbaser/skills/acceptance-verify/tests/test_skill_docs.py`

**Interfaces:**
- Consumes: the CLIs of `catalogue.py` (Task 1), `step.py --layer` (Task 2) and `scope.py` (Task 3), exactly as their Interfaces blocks state.

- [ ] **Step 1: Write the failing doc tests** (`class SkillDocs(unittest.TestCase)`, reading the files as text)

- `test_stage4_command`: SKILL.md contains `/wsbaser:acceptance-verify <page> --layer api|ui --env <local | url+tenant>`.
- `test_every_flag_documented`: SKILL.md contains each of `--layer`, `--env`, `--resume`, `--step <id>`, `--next`, `--families`, `layer not in scope`, `scripts/scope.py`, `scripts/catalogue.py` and `mark-run`.
- `test_no_batch_and_stop_after_phase`: SKILL.md contains `whole-module batch` (stated as not offered) and `stop after any phase`.
- `test_env_asked_at_run_time`: SKILL.md contains `asked at run time` and `never stored in the page`.
- `test_results_reference`: results.md contains `"scope"`, `"target"`, `"layer"` and `layer not in scope`.
- `test_evidence_reference`: evidence.md's API section contains `no screencast`, and the file contains `api.py sql`.

- [ ] **Step 2: Run, expect failure**

Run: `python -m unittest discover -s plugins/wsbaser/skills/acceptance-verify/tests -p "test_skill_docs.py" -v`
Expected: FAIL on the missing strings.

- [ ] **Step 3: Edit the docs**

**SKILL.md**

- *Inputs:* the page link, or a module with `--next`. Add a flag table with one line per flag, giving its meaning and the script that carries it. Quote §8b stage 4 as the invocation: page republished after every phase, the user may stop after any phase and continue with `--resume`, and `--step <id>` reruns one step. A whole-module batch is not offered; one family per run.
- *Environment (§2):* environment URL, tenant and login are asked at run time (login from `## Acceptance Testing` in `CLAUDE.local.md` when present) and never stored in the page. `--env` names the place, and `scope.py` records it in `run.json`.
- *§1:* after `extract.py`, run `scope.py` and run only the steps it lists.
- *§3 Plan the automation:* the mode comes from each step's `layer`:
  - `api` runs through `__av.api` or curl, with no screencast and no clip;
  - `sql` reads through verify-backend's `api.py sql`, and the rows become the step's `tables` entry;
  - `ui` is unchanged.
- *§4:* the five moves are for ui steps. Api and sql steps skip `screencast_start`/`stop` and call `step.py … --layer <layer>`.
- *Picking the next family:*
  1. `catalogue.py tests/acceptance/<module>/catalogue.md next [--families a,b] --layer <layer>` picks the page;
  2. run that one page and stop;
  3. after the final publish, `catalogue.py … mark-run <family> <run-id>`.

  Sign-off (Status `signed`, `Signed`) is the user's.

**References**

- results.md: show `env.target` and `scope` in the run.json example, `layer` in the step example, and add the rules rows.
- evidence.md: API steps get no screencast and no clip; add a SQL steps paragraph.
- phase-brief.md: step 2 applies to ui steps only, and `step.py` takes `--layer`.

Keep the existing prose otherwise untouched.

- [ ] **Step 4: Run, expect pass**

Run: `python -m unittest discover -s plugins/wsbaser/skills/acceptance-verify/tests -v`, then `python -m unittest discover -s plugins/wsbaser/skills/acceptance-prepare/tests` (unchanged, must stay green). Expected: all OK in both.

- [ ] **Step 5: Commit**

```bash
git add plugins/wsbaser/skills/acceptance-verify/SKILL.md plugins/wsbaser/skills/acceptance-verify/references plugins/wsbaser/skills/acceptance-verify/tests/test_skill_docs.py
git commit -m "feat(acceptance): document execution modes, run flags and --next in acceptance-verify"
```
