# Payroll release verification — design

**Date:** 2026-11-04, revised 2026-11-29 · **Author:** Aleksei with Claude · **Status:** approved for planning; review page decisions applied 2026-11-29 (N1–N3, S1–S4 accepted; remaining cards not yet reviewed, defaults stand)

## 1. Intent

This design lives in the plugin repo because the skills are the deliverable; the module data packs live in the FE repo (`tests/acceptance/<module>/`) and the BE repo (`<Module>.Tests/Golden/`).

Payroll and Inventory were built fast and never verified in depth. Payroll ships next and is the second most important module after Finance; a wrong payslip in production damages the company's reputation in a way a UI glitch does not. The goal is zero functional bugs in Payroll at release, and a way of working — scenarios, skills, evidence — that keeps the application at that level afterwards and transfers to Inventory and the other modules.

The verification is agent-driven. Time is not the constraint; coverage, trustworthiness of the evidence and repeatability are.

Two existing skills are the starting point: `wsbaser:acceptance-prepare` (called acceptance-run before the rename; turns a ticket into a step-by-step runner page from `run-data.json`) and `wsbaser:acceptance-verify` (runs such a page for real, in the UI or the API, and republishes it with evidence). Both are ticket-shaped today. This design makes them module-shaped and adds what a ticket-shaped flow cannot provide: an independent source of correct numbers.

## 2. The problem both skills share

An acceptance page's Expect values come from the ticket and the code. Running it proves that the app agrees with its own code. For payroll, "correct" means a payslip that Skatturinn, the pension funds and an Icelandic accountant accept. Nobody on the team computes that by hand and no real Icelandic payslips are available, so without an external reference every run so far could pass on a wrong number.

That reference exists publicly and can be driven by a script. The catalogue is in the three files under `tests/acceptance/payroll/oracle/sources/` in the FE repo (`C:\dev\mainrontend`); the parts that matter:

| Source | What it gives | How it is driven |
|---|---|---|
| Skatturinn `POST https://reiknivelarws.rsk.is/StadgreidslaForm` | Official withholding calculator, years 2004–2026: skattstofn, tax before and after persónuafsláttur, net, mótframlag, tryggingagjald; takes pension %, séreign %, card %, spouse %, mótframlag % | Form-urlencoded POST, no token; every result in the 302 `Location` query string |
| RSK 6.01 circulars 2023–2026 | One fully worked skilagrein per year, weekly thresholds, per-period persónuafsláttur, tryggingagjald split | PDF, `pdftotext -layout` |
| VR `launasedill-{2023..2026}` | Union 0,7 %, séreign, orlofsstundir, six employer fund lines, hourly-rate derivation (÷167,94 / ÷159,27) | GET for `__RequestVerificationToken` + `ufprt`, then multipart POST; JSON back |
| Efling `calculators.efling.is` | Five kjarasamningur variants (SA, ríki, Rvk, sveitarfélög), orlof paid out vs banked, uppbætur; every formula readable | HyperFormula over `workbook.json`; runnable in Node |
| Gengi.is | Independent 2026 implementation with a ~100-union fee table and employer cost incl. tryggingagjald base = laun + mótframlag | Readable JS `d()` function; port it |
| fvb.is bookkeeper-exam payslip (2013) | Full payslip with hlunnindi, meðlag, three brackets, and a **balanced payroll journal** | Hand-entered golden row |
| hjukrun.is real state payslip (2015), fjarmalavit payslips (2017–2023), bland.is (2007), Payday reiknivél (2026) | Fixed cases: shift premiums and orlof lines; credit greater than tax; real single-bracket case; production vendor engine | Hand-entered golden rows |
| SA orlof and uppbót pages, VR orlofslaun, Kjarni "Reikna laun" | Orlof % by days (10,17–13,04), proration of uppbætur, part-month divisor 21,67 and the ≥22-working-day rule | Hand-entered rules and rows |

Official sources disagree among themselves in small ways (summed-then-rounded vs per-bracket rounding, 869.898 vs 869.904, children born 2010 vs 2011, VIRK 0,10 vs 0,13). Each disagreement is a documented decision in the oracle, with the RSK circular as the tie-breaker because it is what the filing is checked against.

## 3. Shape of the verification

Four layers. A scenario runs at the lowest layer that can prove it; a higher layer never re-proves what a lower one already did.

| Layer | Proves | Where it runs | Speed | Tooling |
|---|---|---|---|---|
| **L1 Golden / differential** | `PayrollCalculator.Calculate(PayrollCalculationInput)` produces the oracle's numbers for thousands of inputs | BE unit test, `7C.Payroll.Tests` | seconds | new `calc-oracle` skill generates rows; data-driven xUnit test replays them |
| **L2 Invariants** | Rules that hold for any input: lines sum to gross; net = paid-out − employee pension − tax − union − other deductions; employer cost = pension + funds + levy; tax never falls when gross rises; two half-periods equal a full period within rounding; journal debits equal credits; every warning code has a triggering input | BE unit test | seconds | property-style xUnit tests written once, kept next to the golden test |
| **L3 API scenarios** | The workflow through the endpoints: set-up, employee onboarding, monthly preview, overrides and reset, changes over time, year rollover, validation and error codes, permissions (`Roles`), persistence, idempotency; stored rows checked by SQL | Local BE + branch database via `7c:verify-backend` | minutes per page | `acceptance-prepare` pages with `code` steps; `acceptance-verify` in API mode |
| **L4 UI scenarios** | What the screen adds: a typed value reaches the right request field; a response value shows in the right cell with the right format; validation messages are sentences not raw codes; navigation, refresh, dialogs, spreadsheet editing, translations, role-dependent visibility | Local FE against local BE for unmerged work; deployed dev for the release candidate | slow | `acceptance-prepare` pages with UI steps; `acceptance-verify` in UI mode with request-contract checks |

The FE/BE seam gets its own check inside L4: every request the UI sends during a run is compared with the Contracts DTO (field names, enum encoding, required fields, route and query parameters), and every value shown is compared with the response that produced it. That is where rushed work typically breaks — a wrong field, an enum sent as a string, a missing query parameter — and neither a BE test nor a screenshot catches it.

### Where each kind of scenario runs

The environment is a run-time input: the user names it when invoking a skill (local stack, a dev or UAT URL with tenant and login, a branch to build). The design only fixes which layer belongs where.

- **Local BE + DB (verify-backend branch volume):** L1, L2, every L3 page, and the destructive or bulk scenarios (year rollover, register sync against a fake skilagrein source, two hundred employees, concurrent overrides). Isolated, repeatable, SQL evidence available.
- **Local FE + local BE:** every L4 page for work that is not deployed; contract checks.
- **A deployed environment:** one smoke page per screen, real identity and roles, configuration that only exists there (Blob-served translations, environment flags), read-only integration with the real skilagrein.is sync, and the full L4 catalogue once on the release-candidate build. Deployed runs prove deployment and configuration, not business rules.

### Priority order

1. L1 and L2 first. A calculation bug is the most expensive kind and the cheapest to find.
2. L3 for every endpoint family, run and fixed to green locally.
3. L4 for every screen, run locally, then the deployed pass on the release candidate.
4. The same catalogue re-run per PR (affected families only) and in full before each release; the oracle refreshed every January.

### One harness, one data pack per module

The skills are the harness and know nothing about payroll. Everything Icelandic or stock-specific is data in the module's pack: `oracle.yaml`, golden cases, the catalogue. Inventory follows Payroll on the same skills.

| | Payroll | Inventory |
|---|---|---|
| Pure core named in `oracle.yaml` | `PayrollCalculator.Calculate` | `ICostingMethod` plan (picks the entries a movement takes from and their value; writes nothing). `IStockLedger` writes rows and is tested at L3. |
| Oracle kinds | `http-calculator` (RSK, VR), `workbook` (Efling), `worked-example` (circulars, payslips) | `reference-model` (a small in-memory FIFO ledger in `7c.Inventory.Tests`), `worked-example` (textbook FIFO and weighted-average cases, IAS 2) |
| Invariants | lines sum to gross; the net formula; employer cost; journal balances; every warning triggered | quantity conservation per product; stored totals equal the sum of `INVProductCostLayerConsumptions`; a frozen cost never changes; a reversal restores the prior state exactly; one posting per `StockSource`; value entries balance against the Finance journal |
| Complex behaviour | part month, credit carry, year rollover | sequences receipt, sale, return, settlement, reversal; the Sales `postToInventory` event; posting-request retry; month lock; concurrent postings |
| Files | `7C.Payroll.Tests/Golden/`, `tests/acceptance/payroll/` | `7c.Inventory.Tests/Golden/`, `tests/acceptance/inventory/` |

Harness features Inventory needs and Payroll does not: golden *sequence cases* (operations in order, expected ledger state after each) beside single-input cases; `golden-tests` replays a sequence through the pure core where one exists and otherwise sends the family to L3; a prepared step may carry `expect.model`, the expected state computed by the module's reference model when the page is built, with the oracle id attached, checked by `sql` steps against the ledger tables; verify can run the module's invariants (SQL from `oracle.yaml`) after every step (`invariants: after-each-step`) and can run marked steps concurrently (`concurrent`) for the posting races.

## 4. Scenario preparation

Scenarios are not derived from tickets. They come from four sources, merged into one catalogue per module:

1. **The domain month.** What an Icelandic payroll clerk does: company set-up (salary tax definition and brackets, levy rates, pension funds, unions, salary components with their base flags, payroll tables); employee onboarding (tax card and its share, payroll card, pension fund and séreign, union, orlof entitlement, start date); the monthly preview, overrides and reset; changes over time (new tax card mid-year, raise mid-month, start on the 15th, leaving, unused credit carried, a December bonus); year rollover (new brackets and credit on 1 January); the journal; the register sync. Each node is a scenario family.
2. **The code.** Every endpoint, every validator error code, every `PayrollCalculationWarnings` constant, every `SalaryComponentType` × base-flag combination (`Withholding`, `PensionFund`, `LabourUnion`, `VacationPay`, `SocialSecurityTax`, `FinancialActivitiesTax`), every FE page and dialog under `Modules/Payroll` and `Modules/HRM`. Each is at least one step somewhere.
3. **The oracle.** Each golden case class is a scenario: zero-tax floor, bracket boundary ± 1 kr, séreign at the 4 % cap, spouse share, part-month start, unused credit, orlof paid out vs banked, hlunnindi in the tax base but not the pension base.
4. **What already exists.** `tests/BddScenarios/Payroll/*` and `HRM/*`, the 43 BE test files (including `PayrollCalculatorWorkedExampleTests`), and the FE E2E and unit tests that mention payroll. The catalogue records what they cover so the new pages fill gaps instead of duplicating.

The catalogue is a file, `tests/acceptance/payroll/catalogue.md`, one row per family: name, layer, oracle source, the pages that implement it, status. It is the module's coverage map and the input to the runs.

Three suspects already visible in the code become the first L1 cases: `CreditAvailable` prorates persónuafsláttur by `PayrollPartPeriod.Factor` (calendar days ÷ days in month) while RSK prorates by days ÷ 365 and Kjarni prorates salary by working days ÷ 21,67; the rounding convention in `PayrollIncomeTax` versus the circular's per-bracket rounding; and `PayrollCardInput` has no spouse-share or children's-rate input.

## 5. Skills

### Existing skills, extended

**`acceptance-prepare`** (renamed from acceptance-run, review card N1 accepted 2026-11-29: the skill prepares a page and runs nothing) gains a second input beside the ticket: a scenario family from the catalogue. Changes:
- `meta.scope` is `ticket` or `family`; for a family the `ac` tab lists the family's assertions instead of Jira ACs, and the "Why it exists" tab is written once per module and shared.
- Each step carries `layer` (`api`, `ui`, `sql`). The template already supports `code` snippets; `layer` lets verify choose its mode per step instead of per page.
- `key` rows carry `oracle`: the source and case id the expected value came from (`"oracle": "rsk-2026#600000-4-100"`), so an Expect is traceable to a reference and not to the code. `build.py` warns on a numeric Expect without one.
- `data.seed`: phase 0 may be a script (API calls with the run's suffix) instead of click-steps, so a family's set-up takes seconds. The build ends with a seed dry run against the environment given: it creates and deletes the run's data, and the log becomes part of the page (stage 3 gate in §8b).
- `expect.model` on a step: the expected state computed by the module's reference model at build time, with the oracle id attached (Inventory).
- Credentials, app URL and tenant come from `## Acceptance Testing` in `CLAUDE.local.md` as today.

**`acceptance-verify`** gains:
- **API mode per step.** Steps with `layer: api` run through `__av.api` or curl, without a browser recording. Steps with `layer: sql` read through `verify-backend`'s `api.py sql`.
- **Contract check.** For every UI step the captured request is validated against a JSON schema generated from the `7c.Contracts.Payroll` DTOs (a script in the skill emits the schema from the assembly); unknown, missing or mistyped fields fail the step with cause `product` and `failure.where` pointing at the FE Infrastructure service.
- **One family per run; no batch.** A run is one prepared page. The page is republished after every phase; the run can be stopped after any phase and continued with `--resume`; `--step <id>` reruns one step; `--next` picks the first unsigned family of the catalogue by priority, runs exactly that one and stops. A whole-module batch is not offered: each stage ends in an artefact the user checks before the next spends time on top of it (§8b).
- **Evidence audit.** `finish.py` grades every step's evidence `valid`, `weak` or `invalid` with the reason: no expected-vs-actual pair; screenshot outside the check's time window; request not contract-checked; data not the run's own `AT ` records; video that does not play; a credential string anywhere. A run with an `invalid` grade is not a pass whatever the step statuses say. Grades appear on the Results tab and in `run.json`; the dashboard ranks by them.
- **Invariants and concurrency.** `invariants: after-each-step` runs the module's invariant SQL from `oracle.yaml` after every step; `concurrent` runs marked steps at the same time.
- **Regression diff.** `finish.py` compares the run with the previous run on the same page and marks `newlyFailing` and `newlyPassing`; the Results tab shows them first.
- **Speed.** No video for API steps; `clipcheck` only for UI phases.
- **Findings, not fixes.** A `product` failure never leads to a code change or a ticket by the skill. It becomes a *finding*: one card per root cause (the existing `issue` grouping), carrying the oracle or AC it violates, expected vs actual with the source of the expected value, the exact step and data that reproduce it, the evidence (check table, screenshot, API exchange, SQL rows), `failure.where` in the code, the payslip lines and families it affects, a severity (wrong money, wrong state, wrong message, cosmetic), and a ready-to-paste bug draft (summary starting `Bug:`, repro, expected, actual, where to start). The user reads the finding and decides whether to file it. The current "offer to file a sub-task" stays an offer and is never taken automatically.

### New skills

1. **`calc-oracle`.** Reads the module's `oracle.yaml` — the sources with their kind (`http-calculator`, `workbook`, `worked-example`, `reference-model`), how each is driven, the input grid or the operation sequences, the tie-breaker source, and the mapping from each source's output names to the result type's fields — then: drives the calculators and workbooks, runs the reference model, merges the hand-entered rows; reconciles disagreements between sources against the tie-breaker (the RSK circular for payroll) and records each decision; writes `Golden/*.json` and a reconciliation report, with every raw response cached by input hash and dated. Re-run every January and whenever a source changes.
2. **`golden-tests`.** From the golden cases (single-input rows and sequence cases), writes or refreshes the data-driven xUnit test in the module's test project (`7C.Payroll.Tests`) that replays every case through the pure core named in `oracle.yaml` (`PayrollCalculator.Calculate`) and asserts `Totals`, `EmployerCosts`, `Lines` and `JournalLines`, and the invariant tests of L2. Runs a mutation check once (a deliberately wrong bracket must turn the suite red) before the tests count as evidence. A row that fails is a finding like any other (see "Findings, not fixes"); once the user has seen it, the row gets `known: <finding id>` and moves to a second theory, `Known_findings_still_reproduce`, which fails the day the behaviour changes so the marker is removed. CI stays green on known findings without hiding them; the dashboard lists every `known` row.
3. **`acceptance-catalogue`.** Builds the catalogue for a module from the four sources in §4: reads the domain, lists endpoints, validators, warning codes, component flags, pages and dialogs, mines the existing tests, maps the oracle classes, and writes `catalogue.md` with a layer and a priority per family. Then calls `acceptance-prepare` once per family.
4. **`acceptance-dashboard`** (an extension of `generate-test-report` if that is simpler). Rolls every page's results up into one module page: family × layer × status, oracle agreement rate, the findings ranked by severity with their evidence and bug drafts, which of them the user has already filed (`known` with a ticket) or dismissed, and what is newly failing since the last run. This is the release gate artefact and the place where the user decides on tickets.

### Not built

- A separate contract-check skill: it lives inside `acceptance-verify` because the captured requests are already there.
- FE-side arithmetic checks: the UI shows what the API returns; one display step per screen on a golden row is enough.
- A new E2E test project: Playwright E2E stays a separate, deliberate step; acceptance pages are the evidence of record for the release.

## 6. Goals, non-goals, anti-goals

**Goals**
- Every payroll number the app produces is checked against an external reference, not against the code.
- Every endpoint, error code, warning, page and dialog in Payroll appears in at least one run with evidence.
- The release decision is made from one dashboard, not from memory.
- A PR touching payroll can re-run its families in minutes; the whole catalogue in hours, unattended.
- The same skills and catalogue shape apply to Inventory next (its oracle is stock-ledger invariants: layer quantities and costs sum, quantity conservation across movements, FIFO order).

**Non-goals**
- Performance and load testing beyond a sanity check of a 200-employee preview.
- Verifying skilagrein.is submission end to end: no sandbox exists; the register sync is tested against a fake source locally and read-only against the real one on dev.
- Replacing the existing unit and E2E suites.

**Anti-goals** (a technically green result that still fails)
- Pages that pass because their Expect values were copied from the code.
- Evidence a reader cannot check: a pass without an expected-vs-actual pair, a screenshot of the wrong moment, a video that plays compressed.
- A run that silently substitutes existing data for its own throwaway records.
- Oracle rows nobody can trace to a source and a date.

## 7. Constraints

- Local stacks only through `7c:verify-backend` (branch volume, never a shared database). Deployed runs only against environments whose URL carries a dev/test marker.
- Credentials never enter a page, a run file or evidence; `build.py` already refuses them.
- Throwaway data is prefixed `AT ` plus a run suffix.
- External calculators are rate-limited by politeness: one request per case, cached by input hash; the oracle run is not repeated for unchanged inputs.
- Golden rows store the rate year; a row is only replayed against a tax definition of the same year.

## 8. Decisions made in the conversation

- No accountant and no real Icelandic payslips are available (the team's own are Spanish); the oracle is public calculators and worked examples.
- Scenarios are bounded by the domain and the code, not by Jira tickets.
- Agents run the verification; elapsed time is not a planning constraint.
- The RSK 6.01 circular is the tie-breaker when official sources disagree.
- The verification reports; it never fixes code and never files tickets. Each product defect is presented as a finding with evidence and a ready bug draft, and the user decides whether to create the ticket.
- One family per run, a gate after every stage, evidence audited before a run counts; no whole-module batch (2026-11-29).
- The harness is generic; a module brings a data pack. Inventory follows Payroll on the same skills (2026-11-29).
- The harness is itself tested before it tests the app: script unit tests, a walking skeleton, a canary page, planted bugs (2026-11-29, §8c).
- Review of the design page, 2026-11-29: cards N1, N2, N3, S1, S2, S3, S4 accepted without change; no suggestions were added. Cards not yet reviewed (H, P, R, V, K, C, X, B groups) stand as written.
- The skill acceptance-run is renamed acceptance-prepare (card N1, accepted with the recommended name, 2026-11-29). Its template's browser storage key keeps the old prefix so saved state of published pages survives.

## 8a. Calls made after the builder check (Claude's, open to correction)

- **Unimplemented families stay in the catalogue.** The domain month includes a payroll run, posting, payslips and year rollover; the code today has a per-employee preview, line overrides, cards, tables, components, settings and register sync, and no run, post or payslip endpoint. Those families appear in `catalogue.md` with status `no code`, so the gap is visible on the dashboard. Whether a `no code` row blocks the release is decided at the dashboard, not in this design. The 200-employee sanity check becomes "200 previews in sequence" until a run exists.
- **L1 compares whole krónur, exactly.** `PayrollCalculator` returns unrounded decimals; the circular and the filing work in whole krónur, rounded per bracket. The golden test rounds each app total to whole krónur and asserts equality with the oracle row; tolerance is zero. A ±1 kr difference caused by summed-then-rounded versus per-bracket rounding therefore fails and is reported as a finding against the app, because the RSK circular is the tie-breaker (§2). Rows the input model cannot express (spouse share, children's rate) are included and expected to fail until the model carries them.
- **Files split by consumer.** Golden rows and `oracle.yaml` live in the BE repo at `Payroll Module/7C.Payroll.Tests/Golden/`, because the test replays them and the January refresh is a BE PR. The catalogue, the pages' `run-data.json` files and the source catalogues live in the FE repo under `tests/acceptance/payroll/`, where the acceptance skills and the `## Acceptance Testing` config already are.
- **All four new skills go in the `wsbaser` plugin,** next to `acceptance-prepare` and `acceptance-verify`, so `finish.py`'s relative imports keep working. The Icelandic specifics are data (`oracle.yaml`, golden rows, the source catalogues) in the repos, not code in the skills: `payroll-oracle` is built as `calc-oracle` from the start, driven by the YAML, and `golden-tests` replays rows through a pure function named in the same YAML.

## 8b. How the skills are run

Every skill takes the module and, where it touches an app, the environment as arguments; nothing about an environment is baked into a skill or a page. Each stage is one command that produces one artefact the user checks; no stage starts the next by itself.

| Stage | Command | Artefact the user checks | Gate |
|---|---|---|---|
| 0 Oracle | `/wsbaser:calc-oracle payroll` | reconciliation report: every source disagreement, the decision, raw responses cached with date | the golden set is approved |
| 1 Golden tests | `/wsbaser:golden-tests payroll` | generated tests, mutation log (a wrong bracket turned the suite red), `dotnet test` result | red on mutation; green or `known` on every row |
| 2 Catalogue | `/wsbaser:acceptance-catalogue payroll` | `tests/acceptance/payroll/catalogue.md`: families, layer, priority, `no code` | the list and its order are edited and approved; nothing runs before |
| 3 Prepare one family | `/wsbaser:acceptance-prepare payroll:<family>` | the page: steps, Expects with oracle ids, seed dry-run log against the environment | the scenario is read and approved |
| 4 Execute one family | `/wsbaser:acceptance-verify <page> --layer api\|ui --env <local \| url+tenant>` | page republished after every phase; stop after any phase, `--resume` later; `--step <id>` reruns one step | the run finished |
| 5 Evidence audit | automatic, in `finish.py` | per step `valid` / `weak` / `invalid` with the reason | no `invalid`; otherwise reruns are ordered |
| 6 Sign-off | the user, in `catalogue.md` | the row gets status, run id, date, evidence link | only signed-off rows feed the dashboard |
| 7 Dashboard | `/wsbaser:acceptance-dashboard payroll` | roll-up of signed-off runs, open findings, families still open | release decision |

Stages 3 to 6 repeat per family, API layer first, then UI. `--next` picks the first unsigned family by priority, runs exactly that one and stops.

Afterwards:
- **Per PR touching the module:** stage 1 by itself in BE CI; stages 3 to 6 for the affected families; stage 7.
- **Before a release:** stages 4 to 7 for every family on the release candidate, `--env` pointing at it.
- **Each January:** stages 0 and 1 with the new year's rates, then stage 7.
- **Inventory:** the same stages with its own `oracle.yaml` and catalogue.

What each skill asks for at run time and never stores in a page: environment URL, tenant, login (from `## Acceptance Testing` in `CLAUDE.local.md` when present), branch or worktree to build, and scope (`--families`, `--layer`, `--only-failed`, `--next`, `--step`).

## 8c. Testing the harness

The harness is tested the way it tests the app: known answers, planted bugs, smallest slice first. Build order follows the numbering: 1 to 4 on payroll, then widen the families, then 7, then 2 to 4 again for Inventory.

1. **Script unit tests** (`pytest` inside each skill folder, no network): oracle drivers parse recorded fixtures (saved RSK 302 query strings, VR JSON, the Efling workbook) to values read by hand from the 6.01 circular; `audit.py` over synthetic `run.json` files, where a missing expected-vs-actual pair, a screenshot outside the check window, a request without contract check and non-`AT ` data must each grade `invalid`; the regression diff over two synthetic runs; a catalogue coverage checker that lists every class under `Endpoints/`, every validator code and every `PayrollCalculationWarnings` constant missing from `catalogue.md`.
2. **Walking skeleton.** One family, "tax card + monthly preview": one RSK golden row, one golden test, one L3 page with three steps, one L4 page with three steps, a dashboard with one row. Every stage gate exercised once on the smallest unit before any widening.
3. **Canary page.** A prepared page whose outcome is known by construction: one step that must pass, one with a deliberately wrong Expect that must fail, one `known`, one blocked, one `sql` step, one `api` step. Run locally, then on the environment given. Verify must report exactly pass / fail / known / blocked and the audit must grade each as expected. Killed after phase 2 and continued with `--resume`: identical results. Rerun whole: the diff shows nothing newly failing.
4. **Planted bugs.** In a scratch worktree, one bracket threshold in `PayrollIncomeTax` and one field name in an FE Infrastructure request are changed. Golden tests must go red; the L3 page must fail on the right step; the contract check must fail with `failure.where` at the changed service; the finding must carry severity "wrong money" and the right affected families. A harness that misses a planted bug is itself a finding.
5. **Natural positives.** The three code suspects of §4 must surface as L1 findings. If none do, the oracle mapping is wrong before the app is.
6. **Oracle self-consistency.** The RSK calculator against the RSK circular's worked example; VR against RSK on shared fields. Disagreement beyond the documented decisions is a driver bug, not a finding.
7. **Inventory reference model.** Validated against hand-entered textbook FIFO cases and against expectations already in `7c.Inventory.Tests`; model and app disagreeing on a case the existing tests cover means the model is wrong.
8. **Calibration.** For the first ten runs the user opens three random steps' evidence each; the audit is tuned until its grade matches that judgement.

## 9. Left to the builder

- Exact `oracle.yaml` schema and the input grid density (how many gross values per bracket, which years).
- Whether the Efling workbook is driven in Node or ported; whether Gengi is ported or only used for spot checks.
- The JSON-schema generator for Contracts DTOs: reflection over the assembly, or a source generator.
- Catalogue priority rules and how a family's status is updated after a batch run.
- Dashboard rendering: reuse of `generate-test-report` versus a new template.
- `audit.py` thresholds: what makes a screenshot "at the check moment", how a weak grade is told from an invalid one.
- The reference model's shape for Inventory (C# in the test project versus a script) and how far it follows `ICostingMethod`.
- How the catalogue ties into the BE CI pipeline (L1/L2 run on every PR by virtue of living in `7C.Payroll.Tests`; L3/L4 remain agent-run until a runner exists).
