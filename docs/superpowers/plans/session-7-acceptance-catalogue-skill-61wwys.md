# Session 7: acceptance-catalogue skill (plugin half) — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build `wsbaser:acceptance-catalogue` (SKILL.md flow, `scripts/coverage.py`, unittest tests over a fixture tree) so a module's `tests/acceptance/<module>/catalogue.md` is built from the four sources, kept complete by a coverage checker, and read and written only through `acceptance-verify/scripts/catalogue.py`.

**Architecture:** `catalogue.py` (owned by acceptance-verify) gains the three things this skill needs and nothing else: `upsert` (create or merge rows without touching user edits), a `## Coverage` section parser, and `next --status open`. `coverage.py` scans the BE and FE repos with a per-module layout (payroll built in, `--layout <json>` for other modules), reads the catalogue through `catalogue.py`, and prints every item no row names. SKILL.md is the flow an agent follows; it contains no Icelandic specifics beyond the payroll layout.

**Tech Stack:** Python 3.11 standard library only; `unittest`.

**Spec:** `docs/superpowers/specs/2026-11-04-payroll-release-verification-design.md` (§4 four sources and three suspects; §5 `acceptance-catalogue`; §8a "Unimplemented families stay in the catalogue"; §8b stage 2; §8c item 1 coverage checker; §9 priority rules left to the builder). Fixed names: `roadmap.md`, "Names later sessions rely on" and "Session 7".

## Global Constraints

- Python tests use standard-library `unittest`, no pytest, no third-party packages. Run from the repo root: `python -m unittest discover -s plugins/wsbaser/skills/acceptance-catalogue/tests -v` and `python -m unittest discover -s plugins/wsbaser/skills/acceptance-verify/tests -v`.
- Catalogue columns, exactly and in order: `Family | Layer | Priority | Oracle | Pages | Status | Run | Signed`. Status values, exactly: `no code`, `open`, `prepared`, `run`, `signed`. Unimplemented families stay in the catalogue with status `no code`.
- One parser: the skill never parses or writes catalogue Markdown itself; everything goes through `plugins/wsbaser/skills/acceptance-verify/scripts/catalogue.py`. If it lacks something, extend it there with a test (Task 1).
- The skill is generic; Icelandic or stock-specific content is data. The skill builds no pages and runs nothing: it ends by naming the first family to prepare (walking skeleton: `tax-card-monthly-preview`).
- Out of scope (not in this environment, `C:\dev\main\frontend`): the payroll `catalogue.md` and `why.md` in the FE repo. The skill documents how `why.md` is written; the file is not produced here. No Jira, no ticket filing, no product-code changes by the skill.
- Credentials never enter a catalogue, a fixture or a report.
- Commit messages: `feat(acceptance): <summary>` ending with the `Co-Authored-By:` trailer from the session's attribution reminder. Format only the files you changed. Artifact handle: this stage writes only repo paths listed below (plan, skill folder, `catalogue.py` and its tests, plugin README); nothing goes to `.reports/`.

## Decisions this plan makes (spec leaves them to the builder)

- **Where rows name code items.** The eight columns are fixed, so coverage lives in a `## Coverage` section after the table: one bullet per family, `` - `<family>`: Item, Item, … ``. An item is *named* when its identifier appears as a whole word in any table row line or in a Coverage bullet. A bullet whose family is not a row is an error (a typo must not silently cover anything).
- **Priority rules** (§9): `P1` the walking-skeleton family and families with an oracle id whose failure is wrong money; `P2` other implemented families that change state; `P3` implemented display-only families; `P4` settings and cosmetic; `no code` rows `P9`. Layer: comma list of `api`, `ui` (`sql` steps ride with `api`). Oracle: golden case id prefix (`rsk-2026`) or `—`. Pages empty until `acceptance-prepare` fills them.
- **Idempotent merge.** Re-running the skill on an existing catalogue appends missing families and coverage items only; an existing row's cells (including the user's Status, Run, Signed, Priority edits) are never rewritten.
- **Exit codes of `coverage.py`:** `0` zero misses, `1` misses printed, `2` usage or scan error.
- **Layout.** A layout is JSON: per category (`endpoints`, `validators`, `warnings`, `pages`, `dialogs`) a repo (`be` or `fe`), `dirs` (repo-relative), `glob`, and `pattern` (regex, group 1 is the identifier; `pages` and `dialogs` use the file stem and a `require` regex on the file content). The built-in `payroll` layout is the roadmap's paths with these patterns: endpoints `Payroll Module/7C.Payroll/Endpoints/**/*.cs`, `class\s+(\w+)`; validators `Payroll Module/7C.Payroll/**/*Validator*.cs`, `WithErrorCode\("([^"]+)"\)`; warnings `**/PayrollCalculationWarnings.cs`, `const\s+string\s+(\w+)`; FE `7c.FrontEnd.Shared/Modules/Payroll` and `Modules/HRM`, `**/*.razor`, pages require `@page`, dialogs are stems containing `Dialog`. The real repos are not here, so the fixture tree fixes the contract and the first run against the real repo may adjust the built-in layout (data, not code paths).

## Review Focus

- A layout directory that does not exist, or a category that finds zero items, must be an error (exit 2), never "zero misses" — a wrong repo path must not look like full coverage. (Task 2)
- An identifier that is only a prefix or substring of a named one (`PayrollRun` vs `PayrollRunEndpoint2`) must not count as named. (Task 2)
- A Coverage bullet naming an unknown family (typo) is an error, not silent coverage. (Task 2)
- `upsert` on a hand-edited catalogue, including CRLF line endings and pipes inside cells, keeps every existing cell and line ending byte-for-byte and stays parseable. (Task 1)
- Repo paths with spaces (`Payroll Module/...`) and `.razor` files with a UTF-8 BOM are scanned correctly. (Task 2)

## File Structure

- Modify: `plugins/wsbaser/skills/acceptance-verify/scripts/catalogue.py` — add `upsert`, `coverage_map`, `statuses` filter on `next_row`, CLI `upsert` and `next --status`.
- Modify/Create tests: `plugins/wsbaser/skills/acceptance-verify/tests/test_catalogue_upsert.py` (new), fixture `tests/fixtures/upsert_entries.json`.
- Create: `plugins/wsbaser/skills/acceptance-catalogue/SKILL.md`
- Create: `plugins/wsbaser/skills/acceptance-catalogue/scripts/coverage.py`
- Create: `plugins/wsbaser/skills/acceptance-catalogue/references/families.md` (family naming, layer, priority, status rules, row example, why.md shape)
- Create: `plugins/wsbaser/skills/acceptance-catalogue/tests/helpers.py`, `test_coverage.py`, `test_skill_docs.py`, `fixtures/tree/{be,fe}/…`, `fixtures/catalogue.md`
- Modify: `plugins/wsbaser/README.md` (one table row)

---

### Task 1: `catalogue.py` — `upsert`, Coverage section, `next --status`

**Files:**
- Modify: `plugins/wsbaser/skills/acceptance-verify/scripts/catalogue.py` (module docstring, new functions, `_main`)
- Create: `plugins/wsbaser/skills/acceptance-verify/tests/test_catalogue_upsert.py`

**Interfaces:**
- Consumes: existing `parse`, `set_cells`, `_find_table`, `_raw_cells`, `_escape`, `COLUMNS`, `STATUSES`, `CatalogueError`, `next_row(rows, families=None, layer=None)`.
- Produces:
  - `upsert(text: str, entries: list[dict], title: str = "Catalogue") -> str` — `entries` items: `family`, `layer`, `priority` (`"P2"` or `2`), `oracle` (default `—`), `status` (default `open`), optional `pages`, `run`, `signed`, `covers` (list[str]). Empty/whitespace `text` renders a fresh file (`# <title>`, the table, `## Coverage`). Otherwise appends rows for families not already present after the last table row, and merges `covers` into the family's Coverage bullet (creating the bullet, or the section at end of file). Existing rows are never rewritten; the file's line ending is reused for new lines. Raises `CatalogueError` on a bad status/priority or duplicate family within `entries`.
  - `coverage_map(text: str) -> dict[str, list[str]]` — family → items from the `## Coverage` bullets (`` - `family`: a, b ``); `{}` when no section; raises `CatalogueError` naming a bullet family that is not a row.
  - `next_row(rows, families=None, layer=None, statuses=RUNNABLE)` — new optional `statuses` tuple (validated against `STATUSES`).
  - CLI: `catalogue.py <path> upsert <entries.json>` (creates the file when absent, otherwise rewrites in place); `catalogue.py <path> next --status open` (output unchanged shape; with `open`, `page` is `""` when the row has no page instead of an error).

- [ ] **Step 1: Write the failing tests** in `test_catalogue_upsert.py` (import `catalogue` through `helpers`, as `test_catalogue.py` does):
  - `test_fresh_render_parses`: `upsert("", [two entries, one `no code` P9, one with covers])` → `parse()` gives 2 rows with the given priorities/statuses/layers; `coverage_map()` returns the covers.
  - `test_idempotent`: `upsert(upsert("", E), E) == upsert("", E)`.
  - `test_existing_rows_untouched`: start from `tests/fixtures/catalogue.md`, call `upsert` with an entry for existing `journal` (different layer, priority `P1`, status `no code`) plus a new family `salary-components`; `journal`'s line is byte-identical, `salary-components` is appended directly after the last table row, the trailing paragraph is still after it.
  - `test_crlf_and_pipes_preserved`: same input with every `\n` replaced by `\r\n`; result contains no bare `\n`; an entry whose oracle is `a|b` is stored escaped and `parse()` returns `a|b`.
  - `test_coverage_merge`: two upserts adding different items for the same family produce one bullet with both items, in order, no duplicates.
  - `test_coverage_unknown_family_raises`: `coverage_map` on text whose bullet names `` `typo-family` `` raises `CatalogueError` containing `typo-family`.
  - `test_next_status_open`: on the fixture, `next_row(rows, statuses=("open",)).family == "journal"`; `statuses=("bogus",)` raises `CatalogueError`.
  - `test_cli_upsert_creates_and_next_open`: run `catalogue.py` via `run_script` on a temp path: `upsert entries.json` exits 0 and creates the file; `next --status open` prints JSON with the lowest-priority open family; on a catalogue with no open row exits 2.
  - `test_bad_entry`: status `done` → `CatalogueError`; duplicate family in entries → `CatalogueError`.

- [ ] **Step 2: Run to verify failure**
  Run: `python -m unittest discover -s plugins/wsbaser/skills/acceptance-verify/tests -p "test_catalogue_upsert.py" -v`
  Expected: errors/failures (`upsert` not defined).

- [ ] **Step 3: Implement** the functions above in `catalogue.py`. Row rendering: `| <family> | <layer> | P<n> | <oracle> | <pages joined ", "> | <status> | <run> | <signed> |` with `_escape` on every cell. Insert new row lines after `_find_table`'s last row index; add the Coverage section/bullets by line editing, preserving the detected line ending (`\r\n` if the first line ends with it). Update the module docstring with the two commands, the `## Coverage` format and the `--status` option. Do not change behaviour of existing commands when `--status` is absent.

- [ ] **Step 4: Run the full acceptance-verify suite**
  Run: `python -m unittest discover -s plugins/wsbaser/skills/acceptance-verify/tests -v`
  Expected: all pass, including the pre-existing `test_catalogue.py`.

- [ ] **Step 5: Commit**
  ```bash
  git add plugins/wsbaser/skills/acceptance-verify/scripts/catalogue.py plugins/wsbaser/skills/acceptance-verify/tests/test_catalogue_upsert.py
  git commit -m "feat(acceptance): catalogue.py upsert, Coverage section and next --status"
  ```

---

### Task 2: `coverage.py` and the fixture tree

**Files:**
- Create: `plugins/wsbaser/skills/acceptance-catalogue/scripts/coverage.py`
- Create: `plugins/wsbaser/skills/acceptance-catalogue/tests/helpers.py` (puts `scripts/` and `../../acceptance-verify/scripts` on `sys.path`; `run_script(*args)` returning `(rc, stdout, stderr)`; `FIXTURES`)
- Create: `plugins/wsbaser/skills/acceptance-catalogue/tests/fixtures/tree/be/Payroll Module/7C.Payroll/Endpoints/{GetPreviewEndpoint.cs,SaveOverrideEndpoint.cs,ResetOverrideEndpoint.cs}` (each one `public class <Name> : Endpoint`; add one non-class `public record SaveOverrideRequest` in `SaveOverrideEndpoint.cs`), `…/7C.Payroll/Validators/TaxCardValidator.cs` (two `.WithErrorCode("PAYROLL_TAX_CARD_INVALID")` / `"PAYROLL_SHARE_RANGE"`), `…/7C.Payroll/Calculation/PayrollCalculationWarnings.cs` (`public const string CreditUnused = "…"; public const string PartMonth = "…";`)
- Create: `tests/fixtures/tree/fe/7c.FrontEnd.Shared/Modules/Payroll/{PreviewPage.razor (`@page "/payroll/preview"`), OverrideDialog.razor (BOM-prefixed, no `@page`), Helper.razor (no `@page`, not a dialog: must be ignored)}`, `…/Modules/HRM/EmployeePage.razor` (`@page`)
- Create: `tests/fixtures/catalogue.md` (rows via `catalogue.upsert` output style; covers all items except `ResetOverrideEndpoint`)
- Create: `tests/test_coverage.py`

**Interfaces:**
- Consumes: `catalogue.load(path)`, `catalogue.coverage_map(text)`, `catalogue.parse` (Task 1), `catalogue.CatalogueError`.
- Produces: in `coverage.py`:
  - `LAYOUTS: dict[str, dict]` with `"payroll"` as described in "Decisions".
  - `scan(layout: dict, be: Path, fe: Path) -> dict[str, list[str]]` — category → sorted unique identifiers; raises `CoverageError(ValueError)` when a `dirs` entry is missing or a category finds zero items.
  - `named_tokens(catalogue_path: Path) -> set[str]` — whole-word tokens (`[A-Za-z0-9_#.\-]+`) from the table row lines and the Coverage bullets (via `catalogue.py`); raises `CatalogueError` on an unknown Coverage family.
  - `misses(found: dict, named: set[str]) -> dict[str, list[str]]` — items not in `named`, per category.
  - CLI: `coverage.py <module> <be repo> <fe repo> <catalogue> [--layout layout.json]`. Prints one line per miss `MISSING <category>: <identifier>` then `coverage: <n> missing`; with zero prints `coverage: complete (<counts per category>)`. Exit codes 0/1/2 as in "Decisions"; errors print `error: …` to stderr.

- [ ] **Step 1: Write the failing tests** in `test_coverage.py` (fixture tree and catalogue copied to a temp dir where a test edits them):
  - `test_scan_finds_all_categories`: `scan(LAYOUTS["payroll"], be, fe)` equals endpoints `[GetPreviewEndpoint, ResetOverrideEndpoint, SaveOverrideEndpoint]` (no `SaveOverrideRequest`), validators `[PAYROLL_SHARE_RANGE, PAYROLL_TAX_CARD_INVALID]`, warnings `[CreditUnused, PartMonth]`, pages `[EmployeePage, PreviewPage]`, dialogs `[OverrideDialog]` (BOM file; `Helper` absent).
  - `test_cli_reports_exactly_the_missing_endpoint`: CLI over the fixture exits 1; stdout contains `MISSING endpoints: ResetOverrideEndpoint` and `coverage: 1 missing`, and no other `MISSING` line.
  - `test_cli_complete_after_naming_it`: add `ResetOverrideEndpoint` to a Coverage bullet through `catalogue.upsert` in the temp catalogue → exit 0, stdout starts `coverage: complete`.
  - `test_each_category_miss_is_reported` (subTest per category): remove one validator code / warning / page / dialog name from the temp catalogue → that single `MISSING <category>: <name>` line.
  - `test_whole_word_only`: temp catalogue names `ResetOverrideEndpointV2` but not `ResetOverrideEndpoint` → still reported missing.
  - `test_missing_dir_is_error`: `be` pointed at an empty temp dir → exit 2, stderr starts `error:` and names the missing directory; stdout has no `complete`.
  - `test_zero_items_is_error`: layout (via `--layout` JSON file) whose endpoints glob matches no file → exit 2.
  - `test_unknown_coverage_family_is_error`: Coverage bullet `` - `no-such-family`: X `` → exit 2, stderr names it.
  - `test_unknown_module_without_layout`: module `inventory` and no `--layout` → exit 2 with `no built-in layout`; with a `--layout` file it runs.
  - `test_path_with_space_and_bom` is covered by the fixture (`Payroll Module`, BOM dialog); assert in `test_scan_finds_all_categories`.

- [ ] **Step 2: Run to verify failure**
  Run: `python -m unittest discover -s plugins/wsbaser/skills/acceptance-catalogue/tests -p "test_coverage.py" -v`
  Expected: FAIL/ERROR (`coverage` module missing).

- [ ] **Step 3: Implement** `coverage.py`. Read source files with `encoding="utf-8-sig"`; skip `bin`, `obj`, `node_modules`; use `Path.glob` per `dirs` entry; regex `finditer` per file; pages require `@page` in content, dialogs are stems containing `Dialog` (a dialog with `@page` counts as dialog only). Named tokens are compared as exact whole tokens, case-sensitive.

- [ ] **Step 4: Run to verify pass**
  Run: `python -m unittest discover -s plugins/wsbaser/skills/acceptance-catalogue/tests -v`
  Expected: all pass.

- [ ] **Step 5: Commit**
  ```bash
  git add plugins/wsbaser/skills/acceptance-catalogue
  git commit -m "feat(acceptance): coverage checker for the module catalogue"
  ```

---

### Task 3: SKILL.md, references, README, doc tests

**Files:**
- Create: `plugins/wsbaser/skills/acceptance-catalogue/SKILL.md`
- Create: `plugins/wsbaser/skills/acceptance-catalogue/references/families.md`
- Create: `plugins/wsbaser/skills/acceptance-catalogue/tests/test_skill_docs.py`
- Modify: `plugins/wsbaser/README.md` (add a row next to `calc-oracle`: `/wsbaser:acceptance-catalogue` — build a module's acceptance catalogue and check its coverage)

**Interfaces:**
- Consumes: `catalogue.py` CLI (`upsert`, `rows`, `next --status open`), `coverage.py` CLI (Task 2).
- Produces: the skill invoked as `/wsbaser:acceptance-catalogue <module>`; frontmatter `name: wsbaser:acceptance-catalogue`, `description` ≤ 1024 chars, triggers on "build the catalogue", "scenario families", "coverage map", "what should we acceptance-test for <module>".

- [ ] **Step 1: Write the failing tests** in `test_skill_docs.py`:
  - frontmatter name and description length ≤ 1024 (as `calc-oracle/tests/test_skill_md.py`).
  - every `scripts/*.py` and `references/*.md` path named in SKILL.md exists; SKILL.md names `../acceptance-verify/scripts/catalogue.py` and that path resolves.
  - SKILL.md contains: `catalogue.py`, `upsert`, `coverage.py`, `no code`, `why.md`, `tax-card-monthly-preview`, `next --status open`, `nothing runs before`, and each of the five Status values.
  - `references/families.md` lists the columns exactly as `catalogue.COLUMNS` joined by ` | ` and every value of `catalogue.STATUSES`.
  - SKILL.md has no hand-edit instruction for the table (`never edit the table`) and does not mention writing pages or running steps beyond naming the first family (`does not build pages`).
  - A worked example row in `references/families.md` (the fenced table) parses with `catalogue.parse` after being wrapped with a title.

- [ ] **Step 2: Run to verify failure**
  Run: `python -m unittest discover -s plugins/wsbaser/skills/acceptance-catalogue/tests -p "test_skill_docs.py" -v`
  Expected: FAIL (files missing).

- [ ] **Step 3: Write `SKILL.md`** (frontmatter + flow; imperative, under ~150 lines). Flow sections, in order:
  1. *Inputs*: `<module>`; BE repo and FE repo paths asked at run time (never stored); catalogue path `tests/acceptance/<module>/catalogue.md` in the FE repo; `references/families.md` for naming and priority rules.
  2. *Gather the four sources* (spec §4): (1) the domain month — read the module's domain docs/code and list its nodes (for payroll: company set-up, employee onboarding, monthly preview, overrides and reset, changes over time, year rollover, journal, register sync); (2) the code — endpoint classes, validator error codes, warning constants, every `SalaryComponentType` × base flag (`Withholding`, `PensionFund`, `LabourUnion`, `VacationPay`, `SocialSecurityTax`, `FinancialActivitiesTax`), FE pages and dialogs; run `coverage.py` early to get the exact lists; (3) the oracle — each golden case class under `Golden/cases` becomes or joins a family, with its id prefix in Oracle; the three suspects (§4) must be reachable from some family; (4) what exists — grep `tests/BddScenarios/<Module>` and `HRM`, BE test files, FE E2E/unit tests mentioning the module, and record what they already cover in the family's note so new pages fill gaps.
  3. *Merge into rows*: one row per family; Layer, Priority (rules in references), Oracle; `no code` for families with no endpoint, page or handler (payroll run, posting, payslips, year rollover today) — they stay; write an entries JSON in the scratchpad and apply it with `python ../acceptance-verify/scripts/catalogue.py <catalogue> upsert <entries.json>`; never edit the table by hand and never write a second parser; re-running never overwrites a row's existing cells.
  4. *Coverage*: `python scripts/coverage.py <module> <be> <fe> <catalogue>`; add each miss to a family's `covers` (or add a family) and rerun until `coverage: complete`; exit 1 lists misses, exit 2 is a layout or path error to fix, not to ignore.
  5. *why.md*: write `tests/acceptance/<module>/why.md` once when absent (the module's "Why it exists" text for family pages: the real-life domain behind the module, plain language); never rewrite an existing one. Shape in `references/families.md`.
  6. *Stop for approval*: show families by layer and status and the coverage result; the user edits and approves the list and order; nothing runs before. The skill does not build pages and does not call `acceptance-prepare`.
  7. *End by naming the first family to prepare*: `python ../acceptance-verify/scripts/catalogue.py <catalogue> next --status open`; for payroll the walking skeleton is `tax-card-monthly-preview` (give it P1); then tell the user the next command `/wsbaser:acceptance-prepare <module>:<family>`.
  Report format: families by layer and status, coverage result, first family.

- [ ] **Step 4: Write `references/families.md`**: the columns line, Status meanings, the priority rules from "Decisions", layer and oracle conventions, the `## Coverage` bullet format, a worked three-row example (one `no code` P9), and the `why.md` shape (title, "What the module does in the real world", "Who does what each month", "Why the numbers matter", ≤ 1 page, no code references).

- [ ] **Step 5: Add the README row**, then run both suites.
  Run: `python -m unittest discover -s plugins/wsbaser/skills/acceptance-catalogue/tests -v && python -m unittest discover -s plugins/wsbaser/skills/acceptance-verify/tests -v`
  Expected: all pass.

- [ ] **Step 6: End-to-end check** (in the scratchpad, not committed): build an entries JSON for the Task 2 fixture tree, `upsert` it into a new file, run `coverage.py` → `coverage: complete`, `catalogue.py rows` parses, `next --status open` names the P1 family.

- [ ] **Step 7: Commit**
  ```bash
  git add plugins/wsbaser/skills/acceptance-catalogue plugins/wsbaser/README.md
  git commit -m "feat(acceptance): acceptance-catalogue skill flow and references"
  ```

---

## Self-review

- **Spec coverage:** four sources and suspects → SKILL.md step 2 (Task 3); endpoint/validator/warning/flag/page/dialog listing → `coverage.py` + flow (Tasks 2–3; flag combos are a flow step, not scanned, since they are enum×flag pairs with no file to scan); `no code` rows → Decisions + Task 3 flow; Layer/Priority/Oracle → families.md; `why.md` once → Task 3 step 5; coverage exit criterion (zero misses, misses printed) → Task 2; read/write only via `catalogue.py` → Task 1 and test in Task 3; unittest over fixture tree with one missing endpoint and generated catalogue parsing → Tasks 2 and 3 (step 6, doc test); ends naming first family → Task 3 flow. Report items (families by layer/status, coverage result, first family) are in SKILL.md.
- **Not done here, by scope:** the payroll `catalogue.md` and `why.md` and the FE branch `feature/acceptance-payroll`; the built-in payroll layout patterns are untested against the real repos.
- **Type consistency:** `upsert`, `coverage_map`, `next_row(..., statuses=)` are defined in Task 1 and used under those names in Tasks 2–3.
