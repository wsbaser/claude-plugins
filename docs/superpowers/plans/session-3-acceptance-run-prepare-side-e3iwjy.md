# Session 3: acceptance-prepare family scope — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Extend `wsbaser:acceptance-prepare` so it can prepare a page for a catalogue family (`meta.scope`, step `layer`, `key[].oracle`, `data.seed` with a dry run, `expect.model`) while ticket-shaped pages keep building unchanged.

**Architecture:** New checks live in a new `scripts/family_checks.py` that `build.py::validate` calls; the domain-from-file loader (`scripts/why.py`) and the seed dry run (`scripts/seed.py`) are separate small modules. The template (`assets/template.js.txt`, `assets/template.html`) renders the layer badge, oracle id, expected-state table and seed log from the run data. All new behaviour is covered by stdlib `unittest` tests with JSON fixtures; no network, no browser.

**Tech Stack:** Python 3.11 stdlib (`unittest`, `subprocess`, `hashlib`, `json`), the existing JS template (checked with `node --check` when node exists).

**Spec:** `docs/superpowers/specs/2026-11-04-payroll-release-verification-design.md` (§5 "Existing skills, extended" → acceptance-prepare; §8b stage 3). Roadmap: `roadmap.md`, "Session 3" and "Names later sessions rely on".

## Global Constraints

- Skill folder is `plugins/wsbaser/skills/acceptance-prepare/` (renamed from acceptance-run in Session 0; nothing named `acceptance-run` is renamed here except that the template's localStorage key `acceptance-run:` stays, so saved marks survive).
- Python tests use the standard library `unittest` (no pytest); run from the worktree root: `python3 -m unittest discover -s plugins/wsbaser/skills/acceptance-prepare/tests -v`.
- Scripts hold no module specifics (nothing Payroll/Icelandic); the module's data is input.
- Environment URL, tenant and login are asked at run time and never stored in a page, run data or log; the password never enters `seed-dryrun.log`.
- `meta.scope` values: `ticket` | `family`; step `layer` values: `api` | `ui` | `sql`; family input is `<module>:<family>` from `tests/acceptance/<module>/catalogue.md`; shared "Why it exists" text is `tests/acceptance/<module>/why.md`.
- Oracle id form (from the roadmap): `<source>-<rateYear>#<key>`, e.g. `rsk-2026#600000-4-100`.
- `build.py` message for the oracle warning contains exactly `numeric Expect without oracle`.
- Ticket-shaped pages (no `meta.scope`, or `ticket`) must build exactly as before: new errors fire only on family pages or on malformed new fields.
- Commit messages: `feat(acceptance): <summary>`, ending with the `Co-Authored-By:` trailer from the session's attribution reminder.

## Review Focus

- A ticket page that sets `layer` to a bad value (`"db"`) → error, not silent (Task 2).
- `domain.file` pointing at a missing `why.md`, or one with no `json` block → one clear `error:` line, no traceback (Task 5).
- Seed script that fails midway or hangs → partial creations are still cleaned up, the log says `result: failed`, the build refuses it; hang ends at `--timeout` (Task 6).
- Password echoed by a seed script's own output or traceback → redacted in the log; an empty password must not blank the whole log (Task 6).
- `data.seed.script` escaping the workdir (`../x.py`, absolute path) → error; and a seed script edited after its dry run → build refuses the stale log (Task 6).
- `expect` / `expect.model` that is a string, list or null → error; numeric detection treats `186 444`, `4 %`, `1.234,5`, `-5` as numeric and `200 OK`, `AT1` as not (Tasks 3–4).

## File Structure

- Create `scripts/family_checks.py` — pure functions `check_scope`, `check_layers`, `check_oracles`, `check_expect`, each `(d) -> (errors, warnings)`.
- Create `scripts/why.py` — `load_domain(path) -> dict` (reads `why.md`).
- Create `scripts/seed.py` — seed dry-run CLI and `check_log`.
- Modify `scripts/build.py` — call the checks, resolve `domain.file`, embed the seed log, add `base_dir`.
- Modify `assets/template.html` (CSS) and `assets/template.js.txt` (rendering).
- Modify `SKILL.md`, `references/run-data.md`.
- Create `tests/` (all test files and `tests/fixtures/`) — all paths below are relative to `plugins/wsbaser/skills/acceptance-prepare/`.

---

### Task 1: Test scaffold, fixtures, and regression pins

**Files:**
- Create: `tests/test_build_regression.py`, `tests/fixtures/ticket-good.json`, `tests/fixtures/family-good.json`, `tests/fixtures/credential-in-run-data.json`, `tests/helpers.py`

**Interfaces:**
- Produces: `helpers.load(name) -> dict` (reads `tests/fixtures/<name>.json`); `helpers.run_build(fixture_name, tmp) -> (exit_code, stdout)` (runs `python3 scripts/build.py <fixture copied into tmp> <tmp>/out.html` as a subprocess, so seed logs/why files next to the fixture can be copied too); `helpers.SKILL_DIR`; `sys.path` insertion of `scripts/` so tests can `import build, family_checks, why, seed`.
- Fixtures: `ticket-good.json` is a minimal ticket page (meta, domain with one `<svg` figure, 2 phases, 2 steps, `ac`, `data` with one field) that builds today. `family-good.json` is the *target good family page*: `meta.scope="family"`, `meta.family="payroll:monthly-preview"`, `meta.ticket="payroll:monthly-preview"`, 3 steps (layers `api`, `sql`, `ui`), `ac` with two assertions, `key` with one row whose items are numeric and carry `oracle: "rsk-2026#600000-4-100"`, one step with `expect: {"model": {...}, "oracle": "rsk-2026#600000-4-100"}`, and `domain: {"figures":[…svg…]}` inline; no `data.seed` yet (Task 6 adds a seeded variant). `credential-in-run-data.json` is `ticket-good.json` plus `"k": "Authorization: Bearer abcdefghijklmnopqrstuvwxyz0123456789"`-style text in one step's `k`.

- [ ] **Step 1: Write failing tests** in `tests/test_build_regression.py`:
  - `test_ticket_good_builds`: `run_build("ticket-good")` exits 0, stdout contains `built `, output html exists.
  - `test_credential_in_run_data_is_refused`: `run_build("credential-in-run-data")` exits 1, stdout contains `error: looks like a bearer token`.
  - `test_family_good_validates_clean_today_is_not_asserted`: skip — instead `test_family_good_fixture_loads` asserts `load("family-good")["meta"]["scope"] == "family"` (pins the fixture).
- [ ] **Step 2: Run** `python3 -m unittest discover -s plugins/wsbaser/skills/acceptance-prepare/tests -v` → fails (missing fixtures/helpers).
- [ ] **Step 3: Write `helpers.py` and the three fixtures** as described. Make `ticket-good.json` pass the current `build.validate` with zero errors.
- [ ] **Step 4: Run tests** → all PASS (credential test passes against existing `SECRETS`; this is the missing coverage the roadmap calls out).
- [ ] **Step 5: Commit** `git add plugins/wsbaser/skills/acceptance-prepare/tests && git commit -m "feat(acceptance): test scaffold and fixtures for acceptance-prepare"`

---

### Task 2: `meta.scope`, step `layer`, family `ac`, layer badge

**Files:**
- Create: `scripts/family_checks.py`, `tests/test_scope_layer.py`, `tests/fixtures/family-step-no-layer.json`
- Modify: `scripts/build.py` (call checks inside `validate`), `assets/template.html` (CSS), `assets/template.js.txt` (`renderStage`, `renderRail`)

**Interfaces:**
- Produces: `family_checks.check_scope(d: dict) -> tuple[list[str], list[str]]` and `family_checks.check_layers(d: dict) -> tuple[list[str], list[str]]`; `family_checks.is_family(d) -> bool` (`d["meta"].get("scope") == "family"`); constant `LAYERS = ("api", "ui", "sql")`.
- Messages (errors): `meta.scope must be 'ticket' or 'family'`; `meta.family is required on a family page and must look like <module>:<family>` (regex `^[a-z0-9][a-z0-9-]*:[a-z0-9][a-z0-9-]*$`); `family page needs ac: the family's assertions`; `step <id>: layer is required on a family page (api, ui or sql)`; `step <id>: layer '<v>' is not one of api, ui, sql` (any page).
- Consumes: `build.validate(d, out_dir, published)` — insert calls after the step loop and extend `errors`/`warnings`.

- [ ] **Step 1: Write failing tests** (`test_scope_layer.py`), using `build.validate(load(...))`:
  - `test_family_good_has_no_errors` → `errors == []`.
  - `test_scope_other_value_is_error` (`scope="series"`).
  - `test_family_without_family_id_is_error`, `test_family_id_must_be_module_colon_family` (`"payroll"`).
  - `test_family_without_ac_is_error`.
  - `test_family_step_without_layer_is_error`: fixture `family-step-no-layer.json` (copy of family-good with `layer` removed from step `1.2`); `run_build` exits 1 and stdout has `step 1.2: layer is required on a family page`.
  - `test_ticket_step_without_layer_is_fine`; `test_ticket_step_with_bad_layer_is_error` (`"db"`); `test_ticket_good_unchanged_warnings` (warnings equal those before this task: compare against a literal captured from the run).
  - `test_template_shows_layer_badge`: `template.js.txt` text contains `s.layer` and `layer-` and `template.html` contains `.layer`.
- [ ] **Step 2: Run** → FAIL (no module).
- [ ] **Step 3: Implement** `check_scope` / `check_layers` in `family_checks.py` per the messages above; wire into `validate`. Default scope is `ticket` when absent.
- [ ] **Step 4: Template** — in `renderStage` add `<span class="layer layer-<layer>">api|ui|sql</span>` to the `.acs` div of the step head when `s.layer` is set; in `renderRail` add the same small badge to each rail row; add `.layer`, `.layer-api`, `.layer-ui`, `.layer-sql` CSS in `template.html` next to `.opt` (small uppercase pill, three distinct muted colours that meet existing contrast variables).
- [ ] **Step 5: Run tests** → PASS. Also `node --check` is added in Task 7; for now sanity: `python3 plugins/wsbaser/skills/acceptance-prepare/scripts/build.py plugins/wsbaser/skills/acceptance-prepare/tests/fixtures/family-good.json /tmp/x.html` (use the scratchpad dir) exits 0.
- [ ] **Step 6: Commit** `feat(acceptance): meta.scope and step layer for family pages`

---

### Task 3: `key[].oracle` and the numeric-Expect warning

**Files:**
- Create: `tests/test_oracle.py`, `tests/fixtures/family-numeric-no-oracle.json`
- Modify: `scripts/family_checks.py`, `scripts/build.py`, `assets/template.js.txt` (`keyCell`, `expectTable`, `renderKey`), `assets/template.html` (CSS `.orc`)

**Interfaces:**
- Produces: `family_checks.check_oracles(d) -> (errors, warnings)`; `family_checks.is_numeric(text: str) -> bool`.
- Rules: `key.rows[].oracle` is an optional string; an `items[]` entry may carry its own `oracle` that overrides the row's. Present-but-blank/non-string → error `key row '<step>': oracle must be a non-empty string`. For **family pages only**, each item that is numeric and has no effective oracle adds warning `key row '<step>': numeric Expect without oracle` (one per row, not per item). An item is numeric when `text` is numeric, or when `v` names a field whose `value` is numeric. `is_numeric`: strip ASCII/NBSP spaces, a trailing `%`, `kr`, `ISK` (case-insensitive), then match `^[-+]?\d[\d.,]*$`.

- [ ] **Step 1: Write failing tests**:
  - `test_is_numeric`: True for `"186 444"`, `"186444"`, `"4 %"`, `"1.234,5"`, `"-5"`, `"113952 kr"`; False for `"200 OK"`, `"AT1"`, `"Lines[code=100].Amount"`, `""`.
  - `test_family_good_has_no_oracle_warning`.
  - `test_numeric_without_oracle_warns`: fixture `family-numeric-no-oracle.json`; `build.validate` warnings contain a string with `numeric Expect without oracle` and the row id; `run_build` still exits 0 and prints `warning: key row`.
  - `test_item_level_oracle_overrides_row`; `test_blank_oracle_is_error`; `test_ticket_page_never_gets_oracle_warning` (ticket-good with a numeric item → no such warning).
  - `test_template_shows_oracle`: `template.js.txt` contains `.oracle` and class `orc`.
- [ ] **Step 2: Run** → FAIL.
- [ ] **Step 3: Implement** `is_numeric` and `check_oracles`; wire into `validate`.
- [ ] **Step 4: Template** — `keyCell` and `expectTable` append `<span class="orc">oracle: <id></span>` (esc'd, monospace, muted) beside the value using `c.oracle || row.oracle`; both functions need the row passed in (`keyCell(c, r)`; `expectTable` already has `r`).
- [ ] **Step 5: Run tests** → PASS.
- [ ] **Step 6: Commit** `feat(acceptance): oracle ids on answer-sheet rows and numeric-Expect warning`

---

### Task 4: `expect.model`

**Files:**
- Create: `tests/test_expect_model.py`
- Modify: `scripts/family_checks.py`, `scripts/build.py`, `assets/template.js.txt` (`renderStage`), `assets/template.html` (CSS)

**Interfaces:**
- Produces: `family_checks.check_expect(d) -> (errors, warnings)`.
- Shape: step field `expect` is an object `{"model": <object>, "oracle": <optional non-empty string>}`. Errors: `step <id>: expect must be an object`; `step <id>: expect.model must be an object`; `step <id>: expect.oracle must be a non-empty string`. `expect` present without `model` → error `step <id>: expect needs a model`. Valid on any scope.
- Rendering: after the Expect block in `renderStage`, when `s.expect.model` exists render `<div class="blk model"><span class="blk-l">Expected state</span><table class="acct">…` — one row per model key; scalar value shown as text, object value shown as `k: v · k: v`; `expect.oracle` shown with the `orc` span.

- [ ] **Step 1: Write failing tests**: `test_valid_model_ok` (family-good has one); `test_expect_string_is_error`, `test_expect_list_is_error`, `test_expect_null_is_error`, `test_model_list_is_error`, `test_model_missing_is_error`, `test_blank_expect_oracle_is_error`; `test_template_renders_model` asserts `template.js.txt` contains `Expected state` and `s.expect`.
- [ ] **Step 2: Run** → FAIL.
- [ ] **Step 3: Implement** `check_expect`, wire into `validate`.
- [ ] **Step 4: Template** rendering as described (escape all values with `esc`).
- [ ] **Step 5: Run tests** → PASS.
- [ ] **Step 6: Commit** `feat(acceptance): expect.model expected-state table`

---

### Task 5: Shared "Why it exists" from `why.md`

**Files:**
- Create: `scripts/why.py`, `tests/test_why.py`, `tests/fixtures/why-good.md`, `tests/fixtures/family-why-file.json`
- Modify: `scripts/build.py`

**Interfaces:**
- Produces: `why.load_domain(path: pathlib.Path) -> dict` raising `why.WhyError(str)` with a message that names the path; `build.resolve_domain(d: dict, base_dir: pathlib.Path | None) -> list[str]` (returns errors, replaces `d["domain"]` in place).
- Format of `why.md`: free markdown for humans, plus exactly one fenced block opened with ```` ```json domain ```` containing the `domain` object (`figures`, `main`, `side`). Run data opts in with `"domain": {"file": "<path relative to run-data.json, or absolute>"}`. `build.build` and `main` pass `base_dir = run-data.json's parent`; `validate` still runs the existing figure/svg check on the loaded domain.
- Errors: `domain.file: '<path>' not found`; `domain.file: no \`\`\`json domain block in '<path>'`; `domain.file: block in '<path>' is not valid JSON (<msg>)`; `domain.file needs the run-data file's location` (when `base_dir` is None).

- [ ] **Step 1: Write failing tests**: `test_load_domain_returns_object`; `test_missing_file`, `test_no_block`, `test_invalid_json`, `test_two_blocks_is_error` (`WhyError`); `test_build_uses_domain_file` (`family-why-file.json` builds, output html contains a string from the why-good figure; the fixture's `domain` is only `{"file": "why-good.md"}`); `test_missing_why_file_is_one_error_line` (subprocess: exit 1, stdout has `error: domain.file`, no `Traceback`).
- [ ] **Step 2: Run** → FAIL.
- [ ] **Step 3: Implement** `why.load_domain` (regex for the fence, `json.loads`) and `resolve_domain`, called at the start of `build.build` and the CLI path before `validate`.
- [ ] **Step 4: Run tests** → PASS.
- [ ] **Step 5: Commit** `feat(acceptance): read the shared Why-it-exists domain from why.md`

---

### Task 6: `data.seed` and `scripts/seed.py` dry run

**Files:**
- Create: `scripts/seed.py`, `tests/test_seed.py`, `tests/fixtures/seed_ok.py`, `tests/fixtures/seed_fail_midway.py`, `tests/fixtures/seed_hang.py`, `tests/fixtures/family-seeded.json`
- Modify: `scripts/build.py`, `assets/template.js.txt` (`renderHow`), `assets/template.html` (`#how-seed` section + CSS)

**Interfaces:**
- Run data: `data.seed = {"script": "<path relative to the workdir>", "note": "<optional one line>"}`.
- Seed script contract (documented in `references/run-data.md`): run as `python <script> seed` or `python <script> cleanup`, cwd = workdir, env vars `ACCEPTANCE_BASE`, `ACCEPTANCE_ALIAS` (optional), `ACCEPTANCE_USER`, `ACCEPTANCE_PASSWORD`, `ACCEPTANCE_SUFFIX`. `seed` prints one line `CREATED <json>` per record as it creates it. `cleanup` reads the JSON array of those records from stdin (reverse creation order) and deletes them.
- CLI: `python scripts/seed.py <workdir> --env <url|local> --dry-run [--timeout SECONDS]` (default 120). Without `--dry-run` exit 2 with `only --dry-run is implemented here; live seeding belongs to acceptance-verify`. `--env local` requires `ACCEPTANCE_BASE` already set; a URL sets `ACCEPTANCE_BASE`. Missing `ACCEPTANCE_BASE`/`ACCEPTANCE_USER`/`ACCEPTANCE_PASSWORD` → exit 2 naming the missing variable names only.
- Functions: `seed.run_dry_run(workdir: Path, env: str, timeout: int = 120, environ: Mapping = os.environ) -> bool` (writes `<workdir>/seed-dryrun.log`, returns success); `seed.check_log(log_text: str, script_path: Path) -> list[str]` (errors).
- Behaviour: reads `<workdir>/run-data.json` for `data.seed.script`; rejects absolute paths or paths resolving outside the workdir (`data.seed.script must be a relative path inside the workdir`); suffix `DRY` + 4 random hex; runs `seed` (subprocess with timeout), collects `CREATED` records even when seed exits non-zero or times out, **always** runs `cleanup` with whatever was collected, then writes the log. Every captured output line is passed through redaction that replaces the non-empty password value with `[redacted]`. Log format, one item per line: `seed dry run`, `script: <relative path>`, `sha256: <hex of script bytes>`, `env: local` or `env: remote` (never the URL), `suffix: <s>`, `> seed (exit <n>)` with indented output, `created: <n>`, `> cleanup (exit <n>)` with indented output, `result: ok` (only when both exits are 0 and no timeout) else `result: failed`.
- `build.validate` (with `base_dir`): when `data.seed` is present, errors `data.seed.script must be a relative path inside the workdir`, `data.seed.script '<p>' not found`, `data.seed has no seed-dryrun.log next to run-data.json; run scripts/seed.py <workdir> --env <url|local> --dry-run`, `seed dry run failed (see seed-dryrun.log)`, `seed script changed after the dry run; run it again` (sha mismatch). The log text also goes through the existing `SECRETS` scan. On success `build` stores `d["how"]["seedLog"] = {"script": <path>, "text": <log text>}` (creating `how` if absent) in the payload copy only.

- [ ] **Step 1: Write failing tests** (`test_seed.py`, `environ` dict injected, workdir a temp dir with the fixture run-data and script copied in):
  - `test_dry_run_ok`: `seed_ok.py` prints two `CREATED` lines on seed and `cleanup got 2 records` on cleanup; assert returns True, log has `created: 2`, `cleanup got 2 records`, `result: ok`, `env: remote`, and does not contain the base URL.
  - `test_password_never_in_log`: `seed_fail_midway.py` prints the password in a line and in a traceback-like line; password `s3cr3t-pw`; log lacks it and has `[redacted]`.
  - `test_failure_midway_still_cleans_up`: `seed_fail_midway.py` creates 1 record then exits 1 → log has `result: failed`, `cleanup got 1 records`, function returns False.
  - `test_hang_times_out`: `seed_hang.py` sleeps; `timeout=1` → `result: failed`, log mentions `timed out`, still runs cleanup.
  - `test_empty_password_does_not_blank_log`: password `""` → `run_dry_run` exits via the missing-variable path (exit 2) naming `ACCEPTANCE_PASSWORD`.
  - `test_script_escape_rejected`: `../evil.py` and an absolute path.
  - `test_env_local_needs_base`; `test_without_dry_run_flag_exits_2` (CLI subprocess).
  - Build side: `test_build_refuses_missing_log`, `test_build_refuses_failed_log`, `test_build_refuses_stale_log` (edit script after dry run), `test_build_embeds_log` (`family-seeded.json` + a log produced by `run_dry_run` in the test; the output html contains `seed dry run` and `result: ok`), `test_log_with_bearer_token_is_refused`.
  - `test_template_renders_seed_log`: `template.js.txt` contains `seedLog`; `template.html` contains `how-seed`.
- [ ] **Step 2: Run** → FAIL.
- [ ] **Step 3: Implement** `scripts/seed.py` and the `build.py` hooks per the interface block. Use `subprocess.run([sys.executable, "-I"…` is **not** used (the seed script is user code that may import siblings): run `[sys.executable, script, mode]` with `cwd=workdir`, `timeout`, `capture_output`, stdout+stderr merged.
- [ ] **Step 4: Template** — `renderHow` renders `D.how.seedLog` as a `<div class="sec" id="how-seed"><h2>Seed dry run</h2><pre class="seed-log">…</pre></div>` (escaped text; `{ }` not token-filled); `template.html` gets the container and `.seed-log` CSS (mono, scrollable, max-height). Make sure the How tab appears when only `seedLog` exists (`if (D.how)` already holds because build creates `how`).
- [ ] **Step 5: Run tests** → PASS.
- [ ] **Step 6: Commit** `feat(acceptance): data.seed with a dry-run script and embedded log`

---

### Task 7: Docs, template syntax check, gate run

**Files:**
- Create: `tests/test_skill_docs.py`, `tests/test_template_js.py`
- Modify: `SKILL.md`, `references/run-data.md`

**Interfaces:** consumes everything above; produces no code.

- [ ] **Step 1: Write failing tests**:
  - `test_template_js_parses`: skip unless `shutil.which("node")`; write `template.js.txt` to a temp `.js` file and run `node --check`; assert exit 0.
  - `test_skill_md_names_new_inputs`: `SKILL.md` contains `meta.scope`, `<module>:<family>`, `why.md`, `seed.py`, `catalogue.md`, `layer`, `oracle`, `expect.model`; frontmatter `description` ≤ 1024 chars and `name: wsbaser:acceptance-prepare`.
  - `test_every_script_and_reference_named_in_skill_md_exists` (same pattern as `calc-oracle/tests/test_skill_md.py`).
  - `test_run_data_md_documents_fields`: `references/run-data.md` contains `meta.scope`, `layer`, `oracle`, `data.seed`, `expect`, `domain.file`, `ACCEPTANCE_PASSWORD`.
  - `test_scripts_have_no_module_specifics`: new scripts contain no `payroll`/`Icelandic` words (case-insensitive).
- [ ] **Step 2: Run** → FAIL on docs tests.
- [ ] **Step 3: Update `SKILL.md`**: frontmatter description mentions "a ticket or `<module>:<family>`"; Inputs section takes the ticket **or** `<module>:<family>`; add a "Family pages" section: read the row in `tests/acceptance/<module>/catalogue.md` and use its assertions as the `ac` tab; read the Why tab from `tests/acceptance/<module>/why.md` via `domain.file` when present, otherwise research once and offer to save it there as the ```` ```json domain ```` block; every step gets `layer`; every numeric answer-sheet value gets `oracle`; `data.seed` and the dry run command `python <skill-dir>/scripts/seed.py <workdir> --env <url|local> --dry-run` (login from `## Acceptance Testing` exported as the `ACCEPTANCE_*` variables for the call, never written to the page); workflow step 7 gains "run the seed dry run before building a family page". State that environment values are asked at run time and never stored in the page.
- [ ] **Step 4: Update `references/run-data.md`**: `meta.scope`/`meta.family`; step `layer` and `expect`; `key` rows' `oracle` (and item override); `domain.file` and the `why.md` format; `data.seed`, the seed script contract, env variables, log format; list of new `build.py` messages.
- [ ] **Step 5: Run the full suite** `python3 -m unittest discover -s plugins/wsbaser/skills/acceptance-prepare/tests -v` → all PASS.
- [ ] **Step 6: Gate run** (record results for the report): `python3 plugins/wsbaser/skills/acceptance-prepare/scripts/build.py <fixture> <scratchpad>/out.html` for `family-good` (exit 0, no warnings), `family-numeric-no-oracle` (exit 0, `warning: … numeric Expect without oracle`), `family-step-no-layer` (exit 1), `credential-in-run-data` (exit 1), `ticket-good` (exit 0).
- [ ] **Step 7: Commit** `feat(acceptance): document family scope in acceptance-prepare`

---

## Self-Review

- **Spec/roadmap coverage:** `meta.scope` + family `ac` + shared why (Tasks 2, 5, 7); `layer` + badge (2); `key.oracle` + warning + display (3); `expect.model` (4); `data.seed` + `seed.py --dry-run` + log embedded + password never logged (6); `build.py` checks and unittest fixtures incl. credential test (1–7); SKILL.md/run-data.md updates, runtime-only environment values (7); ticket pages keep building (Task 1 pin, Task 2 `test_ticket_good_unchanged_warnings`, ticket-only no-oracle-warning test in 3).
- **Decisions made here:** oracle warning applies to family pages only (ticket pages carry numeric field values such as account numbers and would drown in warnings); `expect` is an object `{model, oracle}` separate from the string `e`; the seed script contract (`CREATED` lines, `cleanup` on stdin, `ACCEPTANCE_*` variables) and the log's `env: local|remote` (no URL) are fixed in Task 6; `why.md` carries its `domain` as a ```` ```json domain ```` block because the tab needs structured figures. Catalogue parsing is not built (Session 4 owns `catalogue.py`).
- **Type consistency:** `check_scope/check_layers/check_oracles/check_expect` all return `(errors, warnings)`; `base_dir` is the same keyword on `validate`, `build`, `resolve_domain`.
