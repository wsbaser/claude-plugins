---
name: wsbaser:acceptance-catalogue
description: Builds a module's acceptance catalogue, the list of scenario families to acceptance-test, and checks that it covers every endpoint, validator error code, warning, page and dialog in the code. It gathers the domain month, the code, the oracle and the existing tests, merges them into catalogue rows, runs a coverage check until nothing is missing, writes a one-time why.md and stops for the user's approval. Use for "/wsbaser:acceptance-catalogue <module>", "build the catalogue", "scenario families", "coverage map" or "what should we acceptance-test for <module>".
---

# Acceptance catalogue

Turn a module into an approved list of scenario families, one catalogue row each, with proof that no endpoint, error code, warning, page or dialog was forgotten. `<base>` is this skill's directory. Scripts are stdlib Python 3 (`python` below may be `python3`).

Input: `/wsbaser:acceptance-catalogue <module>`. Ask the user for the BE repo path and the FE repo path at run time; never store them. The catalogue lives in the FE repo at `tests/acceptance/<module>/catalogue.md`. Naming, layer, priority and status rules are in `<base>/references/families.md`.

The catalogue is read and written only through `<base>/../acceptance-verify/scripts/catalogue.py` (below: `catalogue.py`). Rule: never edit the table by hand, and never write a second parser.

## Steps

1. **Gather the sources.**
   - The business rules: when `rules.md` lies next to the catalogue (written by `wsbaser:module-pack` from domain research and the owner's decisions), read it first. Every rule verified at L3 or L4 must be reachable from a family, with its id (`BR-<n>`) in that family's `covers`; a rule whose Code is `missing` gets a `no code` family, and a rule whose Code is `differs` gets a family expected to fail. Name families for what the rule promises the user, not for how the code does it today.
   - The domain month: read the module's domain docs and code and list its nodes. For payroll: company set-up, employee onboarding, monthly preview, overrides and reset, changes over time, year rollover, journal, register sync.
   - The code: endpoint classes, validator error codes, warning constants, every `SalaryComponentType` crossed with each base flag (`Withholding`, `PensionFund`, `LabourUnion`, `VacationPay`, `SocialSecurityTax`, `FinancialActivitiesTax`), FE pages and dialogs. `coverage.py` needs an existing catalogue, so after a first draft `upsert` (step 2) run it (step 3) to list the exact code items as misses, then fold them into families.
   - The oracle: each golden case class under `Golden/cases` becomes or joins a family, with its id prefix in Oracle. The three suspects in the spec (§4: credit proration, rounding convention, missing spouse-share and children's-rate inputs) must be reachable from some family.
   - What exists: grep `tests/BddScenarios/<Module>` and `HRM`, BE test files and FE E2E or unit tests that mention the module. Record what they already cover in the approval report so new pages fill gaps, and where it names code items, in the family's Coverage bullet via `covers`. Never put prose into `covers` or Oracle.
2. **Merge into rows.** One row per family: Layer, Priority and Oracle by the rules in references. Families with no endpoint, page or handler get status `no code` (P9) (payroll run, posting, payslips and year rollover today); they stay in the catalogue. Statuses are `no code`, `open`, `prepared`, `run`, `signed` (meanings in references); new rows default to `open`. Write an entries JSON in the scratchpad, a list of objects with `family`, `layer`, `priority`, and optionally `oracle`, `status` (default `open`), `pages`, `covers`, and apply it:
   `python <base>/../acceptance-verify/scripts/catalogue.py <catalogue> upsert <entries.json>`
   `upsert` creates the file when absent, appends only new families and merges `covers`. Re-running never overwrites a row's existing cells, so the user's edits survive.
3. **Coverage.** `python <base>/scripts/coverage.py <module> <be> <fe> <catalogue>` (only `payroll` has a built-in layout; any other module needs `--layout f.json`, shape in `<base>/references/families.md`). With a `rules.md` next to the catalogue it also lists `MISSING rules: BR-<n>` for each L3 or L4 rule no family names. The first run on a draft lists everything not yet named. Add each miss to a family's `covers`, or add a family, via `upsert`, and rerun until `coverage: complete`. Exit 1 lists misses. Exit 2 is a layout or path error: fix it, do not ignore it.
4. **why.md.** Write `tests/acceptance/<module>/why.md` once when it is absent: the real-life domain behind the module, in plain language, shaped as in references. Never rewrite an existing one.
5. **Stop for approval.** Show the families by layer and status and the coverage result. The user edits and approves the list and its order; nothing runs before that. This skill does not build pages and does not call `acceptance-prepare`.
6. **Name the first family.** `python <base>/../acceptance-verify/scripts/catalogue.py <catalogue> next --status open`. For payroll the walking skeleton is `tax-card-monthly-preview`; give it P1 and never `no code`: `next --status open` returns the lowest-priority-number open row (ties go to the first in file order) and exits 2 when no open row remains. `upsert` only appends, so put the skeleton family first among the P1 entries in the entries JSON. If it already exists and is not the first P1 row, flag it at the approval stop so the user reorders it. Then tell the user the next command: `/wsbaser:acceptance-prepare <module>:<family>`.

## Report

Families by layer and status, the coverage result, the first family to prepare.

## Rules

- Never put credentials or tokens in the catalogue, `why.md` or entries files.
- A miss is never waved through: coverage ends at `coverage: complete` or the report says what is missing.
- Do not rename existing families; the later skills key on them.
