# Roadmap: acceptance harness for Payroll and Inventory

One session per row. Each session is a fresh Claude Code session started with the prompt in its block, run in the repo named in the row. A session ends with a commit and a short report; the **gate** says what you check before starting the next session. No session starts the next one's scope.

**Design:** `docs/superpowers/specs/2026-11-04-payroll-release-verification-design.md` (this repo).
**Review page:** https://claude.ai/artifact/FuYdKKwUCAWd94U7HVxWgb (cards with your verdicts; the store holds them).
**Repos:** plugin `C:\dev\wsbaser.claude-plugins` (skills), FE `C:\dev\main\frontend` (module catalogue, pages, oracle source notes), BE `C:\dev\main\backend` (golden cases, generated tests).

Every session writes its own task plan with `superpowers:writing-plans` into `docs/superpowers/plans/` of the repo it works in, then executes it task by task with tests first. Commit messages follow `feat(<scope>): <summary>` and end with the `Co-Authored-By:` trailer of the model running the session, as the session's attribution reminder gives it. Python tests use the standard library `unittest` (no pytest in this environment); JavaScript tests use `node --test`.

## Order and gates

| # | Session | Repo | Produces | Gate (you check) |
|---|---|---|---|---|
| 0 | Apply review decisions | plugin | design doc updated from the review store; rename settled | design diff read |
| 1 | `calc-oracle` + payroll oracle pack | plugin, BE | skill, drivers with fixture tests, `Golden/oracle.yaml`, first golden cases, reconciliation report | reconciliation report read; golden set approved |
| 2 | `golden-tests` + payroll L1/L2 | plugin, BE | skill, generated xUnit golden + invariant tests, mutation check, L1 findings | suite red on mutation; findings read |
| 3 | Prepare-side harness (`acceptance-run`) | plugin | `meta.scope`, step `layer`, `key.oracle`, `data.seed` + dry run, `expect.model`; `build.py` checks; tests | `build.py` refuses the bad fixtures, accepts the good one |
| 4 | Verify-side execution modes | plugin | `api` / `sql` steps without browser, `--layer`, `--env`, `--resume`, `--step`, `--next`; tests | canary-lite run of three steps locally |
| 5 | Evidence audit, regression diff, findings | plugin | `audit.py`, `newlyFailing`/`newlyPassing`, `findings.json` + Findings cards; "offer only" filing; tests | synthetic bad evidence grades `invalid` |
| 6 | Contract check | plugin, FE | schema emitter for Contracts DTOs, request validation in `step.py`, `failure.where` at the FE service; tests | planted wrong field name is caught |
| 7 | `acceptance-catalogue` + payroll catalogue | plugin, FE | skill, coverage checker, `tests/acceptance/payroll/catalogue.md` | catalogue edited and approved |
| 8 | Walking skeleton | FE, BE, plugin | one family through stages 3–6, API then UI, locally | one family signed off with valid evidence |
| 9 | Canary page and planted bugs | plugin, FE, BE | canary run-data, resume and rerun checks, planted-bug detection | every expected outcome matched |
| 10 | `acceptance-dashboard` | plugin | skill, module page from signed-off rows + golden results + findings | dashboard shows the skeleton family and the golden results |
| 11 | Operate: payroll families | FE, BE | every family prepared, run, audited, signed off; dashboard | release decision from the dashboard |
| 12 | Inventory pack + harness additions | plugin, BE | reference FIFO model, sequence cases, `reference-model` kind, `expect.model` checks, `invariants: after-each-step`, `concurrent` | model agrees with existing tests and textbook cases |
| 13 | Operate: inventory | FE, BE | catalogue, skeleton, families, dashboard | release decision |

Before session 0: finish your verdicts on the review page. Session 0 on an empty store only records "defaults stand".

Sessions 1–2 come before 3–6 because the numbers lane finds the most expensive bugs and needs none of the browser harness.

## Names later sessions rely on

Fixed here so sessions can be run in isolation.

- Skills: `wsbaser:calc-oracle`, `wsbaser:golden-tests`, `wsbaser:acceptance-catalogue`, `wsbaser:acceptance-dashboard`, `wsbaser:acceptance-verify`, and `wsbaser:acceptance-run` (renamed in session 0 if card N1 says so; the roadmap below writes `acceptance-run`, read it as the settled name).
- Module pack in the BE repo: `<Module>.Tests/Golden/oracle.yaml`, `Golden/cases/*.json`, `Golden/fixtures/` (raw responses, dated), `Golden/reconciliation.md`. For payroll: `Payroll Module/7C.Payroll.Tests/Golden/`.
- Golden case fields: `id` (`<source>-<rateYear>#<key>`, e.g. `rsk-2026#600000-4-100`), `source`, `sourceRef`, `retrievedAt`, `rateYear`, `kind` (`single` | `sequence`), `input` (the pure core's input, serialised; `PayrollCalculationInput` for payroll), `expected` (result paths to whole-krónur integers, e.g. `Totals.Tax`, `Totals.NetPay`, `EmployerCosts.Total`, `Lines[code=100].Amount`), `known` (finding id, optional), `decisions` (reconciliation notes).
- Generated test classes: `GoldenCaseTests` with theories `Golden_cases_match_the_oracle` and `Known_findings_still_reproduce`; `PayrollInvariantTests`. Rounding: each app total rounded to whole krónur, equality, zero tolerance.
- Module pack in the FE repo: `tests/acceptance/<module>/catalogue.md`, `tests/acceptance/<module>/pages/<family>/run-data.json`, `tests/acceptance/<module>/oracle/sources/*.md`. Catalogue columns: `Family | Layer | Priority | Oracle | Pages | Status | Run | Signed`. Status values: `no code`, `open`, `prepared`, `run`, `signed`. One parser for it: `plugins/wsbaser/skills/acceptance-verify/scripts/catalogue.py` (session 4); every later skill reads and writes the catalogue through it.
- Run-data additions: `meta.scope` (`ticket` | `family`), step `layer` (`api` | `ui` | `sql`), `key[].oracle` (golden case id), `data.seed` (path of a seed script), step `expect.model` (object).
- Verify flags: `--layer api|ui`, `--env <local | url+tenant>`, `--resume`, `--step <id>`, `--next`, `--families a,b`, `--only-failed`.
- Results additions: per step `audit: { grade: valid|weak|invalid, reasons: [] }`; `run.json` gets `newlyFailing`, `newlyPassing`; `results/findings.json` (one entry per `issue`, with severity `wrong money | wrong state | wrong message | cosmetic`, evidence links, `where`, affected families, and `bugDraft`).
- Standing rules in every session: the verification reports and never fixes product code or files tickets; environment, tenant, login, branch and scope are run-time inputs; credentials never enter a page, run data, evidence or a report; one family per run, no whole-module batch; `FluentAssertions` 7.2.0 and `Moq` 4.18.4 stay pinned in the BE; format only the files you changed; never run the FE E2E suite as a gate.

---

## Session 0: Apply review decisions

Repo: plugin. Small.

```
Read C:\dev\wsbaser.claude-plugins\roadmap.md (section "Session 0") and the design doc docs/superpowers/specs/2026-11-04-payroll-release-verification-design.md.

Read the review decisions from the review page store with the ArtifactData tool: url https://claude.ai/artifact/FuYdKKwUCAWd94U7HVxWgb, action list, collection "reviews"; then collection "suggestions". Each review doc has decision (accept|change|reject), note, choice.

Apply them to the design doc: an accepted card changes nothing; a "change" card is rewritten with the note applied; a rejected card's idea is removed or replaced and the removal is recorded in section 8 as a decision with the date; every suggestion becomes either a design change or an entry under section 9 with the reason it waits. Settle the rename from card N1 (choice field): if acceptance-run is renamed, rename the skill folder, its name: frontmatter, every reference in acceptance-verify's SKILL.md and references, the relative paths in acceptance-verify/scripts/finish.py and extract.py, and roadmap.md. Keep the design doc the single source; do not edit the review page.

If the reviews collection is empty, say so, make no change beyond recording "review open, defaults stand" in the design doc header, and stop.

Commit as feat(acceptance): apply review decisions to the harness design. Report: each card id with what changed in the doc, the settled skill name.
```

Gate: read the design diff. Everything after this assumes the doc is final.

---

## Session 1: `calc-oracle` and the payroll oracle pack

Repo: plugin (skill), BE (data pack, on a branch `feature/payroll-golden-oracle`).

```
Read C:\dev\wsbaser.claude-plugins\roadmap.md (sections "Names later sessions rely on" and "Session 1") and the design doc docs/superpowers/specs/2026-11-04-payroll-release-verification-design.md, sections 2, 3 ("One harness, one data pack per module"), 5 (calc-oracle), 7, 8, 8c items 1 and 6.

Build the skill wsbaser:calc-oracle in plugins/wsbaser/skills/calc-oracle/ (SKILL.md, references/oracle-yaml.md, references/golden-case.md, scripts/, tests/ with unittest), and the payroll data pack in the BE repo at "Payroll Module/7C.Payroll.Tests/Golden/" (oracle.yaml, cases/, fixtures/, reconciliation.md).

Scope:
- oracle.yaml schema: module, pureCore (type and method, e.g. _7C.Payroll.Calculation.PayrollCalculator.Calculate), inputType, tieBreaker, sources[] each with kind (http-calculator | workbook | worked-example | reference-model), how it is driven, input grid or hand rows, and a mapping from the source's output names to result paths. Validate with scripts/check_oracle.py.
- Driver http-calculator for Skatturinn: POST https://reiknivelarws.rsk.is/StadgreidslaForm, form-urlencoded (LaunGreidast, Hjuskaparstada, Tekjuar, Launamanudur, Laun, LifeyrissjodurHlutfall, SereignHlutfall, NytingSkattkorts, NytingSkattkortsMaka, UppsafnadurPersonuafslattur, Orlof, Stettarfelag, Annad, MotframlagLifeyrissjodur, OkutaekjastyrkurUtan, IdgjaldSlysatryggingSjomanna); result is the 302 Location query string (Skattstofn, ReiknudStadgreidsla, GreiddStadgreidsla, UtborgudLaun, Motframlag, Tryggingagjaldsstofn, Tryggingagjald, Personuafslattur, Lifeyrissjodur, Sereignarsjodur, FradratturAlls). One request per case, cached in fixtures/ by input hash with the retrieval date; never re-fetch an unchanged input. Details and caveats are in the FE repo: C:\dev\main\frontend\tests\acceptance\payroll\oracle\sources\oracle-sources-official.md (and the two sibling files).
- Driver worked-example: hand-entered rows (RSK 6.01 circular examples 2023–2026, the fvb.is exam payslip with its journal, hjukrun.is 2015, fjarmalavit, Payday) typed from the source files into cases with sourceRef and retrievedAt.
- The VR and Efling drivers are designed in references but implemented only if time allows; the reference-model kind is defined in the schema and left for session 12.
- Reconciliation: where two sources give different numbers for one input, keep the tie-breaker's value, record both and the reason in the case's decisions and in reconciliation.md.
- Output: Golden/cases/<source>-<year>.json arrays of cases as defined in the roadmap ("Golden case fields"); input is a serialised PayrollCalculationInput (see "Payroll Module/7C.Payroll/Calculation/PayrollCalculationInput.cs", PayrollCardInput.cs, PayrollTaxDefinitionInput.cs, PayrollLevyRatesInput.cs; the worked-example test "Payroll Module/7C.Payroll.Tests/Calculation/PayrollCalculatorWorkedExampleTests.cs" and PayrollCalculationTestData.cs show how inputs are built today). Include the three suspect classes from design section 4 as cases: part-month start, séreign at the cap, spouse share.
- Tests, no network: parsers over recorded fixtures must produce the values read by hand from the 2026 circular; the RSK calculator fixture for Laun=600000 with 4 % pension and 100 % card must parse to Skattstofn 576000, ReiknudStadgreidsla 186444, GreiddStadgreidsla 113952, UtborgudLaun 462048.
- The skill is invoked as /wsbaser:calc-oracle <module>; it asks for nothing environmental.

Use superpowers:writing-plans first, then execute task by task with tests first; commit per task in each repo (BE on the branch named above). Report: number of cases per source, every reconciliation decision, what was not implemented and why.
```

Gate: read `Golden/reconciliation.md`. Approve the golden set or name the cases to drop.

---

## Session 2: `golden-tests` and the payroll L1/L2 tests

Repo: plugin (skill), BE (branch `feature/payroll-golden-oracle`).

```
Read C:\dev\wsbaser.claude-plugins\roadmap.md ("Names later sessions rely on", "Session 2") and the design doc, sections 3 (L1, L2), 4 (three suspects), 5 (golden-tests), 8a, 8c items 4 and 5.

Build the skill wsbaser:golden-tests in plugins/wsbaser/skills/golden-tests/ and generate the payroll tests in "Payroll Module/7C.Payroll.Tests/Golden/" (BE branch feature/payroll-golden-oracle, which already holds Golden/oracle.yaml and Golden/cases/).

Scope:
- Generator scripts/generate.py: from oracle.yaml and the cases, write GoldenCaseTests.cs with a [Theory] Golden_cases_match_the_oracle fed by MemberData over the case files (copied to the output as content), deserialising input into the inputType, calling the pureCore, rounding each expected result path to whole krónur and asserting equality (FluentAssertions 7.2.0, xunit 2.9.3, net10.0; keep the repo's TestVersionValidation.props). Cases with a known field go to Known_findings_still_reproduce, which asserts the recorded wrong value still comes out and fails the day it changes. Lines are matched by code (Lines[code=100].Amount).
- PayrollInvariantTests.cs, hand-written once from design section 3 L2: lines sum to gross; net = paid-out − employee pension − tax − union dues − other deductions; employer cost = pension + funds + levy; tax never falls when gross rises (grid of gross values); two half periods equal one full period within rounding; journal debits equal credits; each PayrollCalculationWarnings constant has a triggering input.
- Mutation check scripts/mutate.py: in the BE worktree, apply a one-line change to a bracket threshold in "Payroll Module/7C.Payroll/Calculation/PayrollIncomeTax.cs", run dotnet test "Payroll Module/7C.Payroll.Tests" --filter GoldenCaseTests, require failures, revert exactly, run again, require green-or-known. Write the log next to the tests as Golden/mutation.log. Run with a forced rebuild (no incremental).
- Findings: a failing case that is not known is written to Golden/findings.md as a finding (case id, expected with source, actual, result path, where in the calculation, severity wrong money); the skill never changes product code and never files a ticket. The three suspects of design section 4 are expected to appear here; if none does, check the mapping before trusting the suite.
- Tests for the generator (unittest, fixtures with two cases, one known) in the skill folder.
- Invoked as /wsbaser:golden-tests <module>; environment-free.

Use superpowers:writing-plans first, then execute with tests first; commit per task. Report: dotnet test counts, mutation log result, every finding with its case id.
```

Gate: `Golden/mutation.log` shows red on mutation. Read `Golden/findings.md`; mark the findings you accept as `known` (the session shows how) and decide which become tickets. Do not merge the BE branch yet; it is merged with session 11.

---

## Session 3: prepare-side harness (`acceptance-run`)

Repo: plugin.

```
Read C:\dev\wsbaser.claude-plugins\roadmap.md ("Names later sessions rely on", "Session 3") and the design doc sections 5 (acceptance-run) and 8b stage 3. Read plugins/wsbaser/skills/acceptance-run/SKILL.md, references/run-data.md, scripts/build.py and assets/template.js.txt before changing them.

Extend acceptance-run without breaking ticket-shaped pages:
- meta.scope = ticket | family. For family: input is <module>:<family> from tests/acceptance/<module>/catalogue.md of the app repo; the ac tab lists the family's assertions; the Why-it-exists tab is read from tests/acceptance/<module>/why.md when present instead of being researched again.
- Step field layer (api | ui | sql); the template shows a small badge; build.py requires layer on every step of a family page.
- key[].oracle: build.py warns "numeric Expect without oracle" for any numeric answer-sheet value without one; the template shows the oracle id beside the value.
- data.seed: a script path (Python) run by scripts/seed.py <workdir> --env <url|local> --dry-run, which performs the seed calls with the app login taken from the run-time config, then deletes what it created, and writes seed-dryrun.log; build.py embeds the log on the page's How-it-works tab. The password never enters the log.
- expect.model on a step: an object the page shows as the expected state table; build.py validates it is an object.
- Update references/run-data.md and SKILL.md: the skill takes a ticket or <module>:<family>; environment values are asked at run time and never stored in the page.
- Tests (unittest) in plugins/wsbaser/skills/acceptance-run/tests/: fixtures for a valid family page, a page with a numeric Expect lacking oracle (warning), a step without layer on a family page (error), a credential in run data (error; build.py already refuses it, but no test covers it yet: write the test).

Use superpowers:writing-plans first, then execute with tests first; commit per task. Report: the new fields, the build.py messages added, what the template shows.
```

Gate: run `python plugins/wsbaser/skills/acceptance-run/scripts/build.py` on the good and the bad fixtures; messages as the report says.

---

## Session 4: verify-side execution modes

Repo: plugin.

```
Read C:\dev\wsbaser.claude-plugins\roadmap.md ("Names later sessions rely on", "Session 4") and the design doc sections 5 (acceptance-verify: one family per run, API mode per step) and 8b stages 4 and 6. Read plugins/wsbaser/skills/acceptance-verify/SKILL.md, references/, scripts/step.py, finish.py, extract.py, capture.js.txt before changing them.

Extend acceptance-verify:
- Step modes by layer: api steps run through __av.api or curl with no screencast and no clip; sql steps read through verify-backend's api.py sql and store the rows as the step's tables entry; ui steps unchanged. step.py accepts --layer and skips clip handling for api and sql.
- Flags: --layer api|ui restricts the run to steps of that layer (other steps are recorded as skip with reason "layer not in scope"); --env <local | url+tenant> names where the run happens and is written to run.json env; --resume continues a run from the last complete phase using the existing results/steps files; --step <id> reruns one step as a partial run; --next reads tests/acceptance/<module>/catalogue.md through scripts/catalogue.py (the catalogue parser, owned here: parses the columns and Status values fixed in "Names later sessions rely on", exposes rows and a next-row selection; session 7 reuses it), picks the first row whose Status is prepared or run by Priority, runs exactly that one page and stops; --families a,b limits --next to those rows.
- Publishing after every phase stays; a whole-module batch is not added.
- SKILL.md: section 8b's stage 4 wording; the skill asks for environment values at run time; the user may stop after any phase.
- Tests (unittest): step.py in api mode writes no clip fields; --resume skips steps that have results; catalogue.py parsing and --next selection over a fixture catalogue.

Use superpowers:writing-plans first, then execute with tests first; commit per task. Report: flags, files changed, how --resume decides what to skip.
```

Gate: a three-step throwaway page (one `api`, one `sql`, one `ui`) run locally with `--layer api` then `--layer ui`; `run.json` shows the layer scope and the env.

---

## Session 5: evidence audit, regression diff, findings

Repo: plugin.

```
Read C:\dev\wsbaser.claude-plugins\roadmap.md ("Names later sessions rely on", "Session 5") and the design doc sections 5 (acceptance-verify: Evidence audit, Regression diff, Findings not fixes), 8 (report, never fix), 8b stage 5, 8c items 1 and 8. Read acceptance-verify's scripts/finish.py, references/results.md, references/root-cause.md and the template's results rendering first.

Add to acceptance-verify:
- scripts/audit.py <workdir>: grades every step's evidence valid | weak | invalid with reasons: no expected-vs-actual pair on an asserted pass (invalid); proof screenshot timestamp outside the step's begin..end window (invalid); ui step whose captured requests were not contract-checked once session 6 exists (weak until then, invalid after); records not carrying the run's AT suffix (invalid); clip that clipcheck dropped (weak); any credential-looking string in evidence (invalid, and finish.py refuses). Written into each step file as audit and summarised in run.json; a run with any invalid step is shown as "not a pass" on the Results tab whatever the step statuses.
- Regression diff in finish.py: compare with the previous run.json of the same page (kept as results/previous/run.json on publish) and set newlyFailing and newlyPassing; the Results tab lists them first.
- results/findings.json built by finish.py from the issue groups and rca.json: one entry per issue with severity (wrong money | wrong state | wrong message | cosmetic, chosen by the runner in the draft, default wrong state), the oracle or AC violated, expected with its source, actual, reproducing step and data, evidence links, where, affected families, bugDraft (summary starting "Bug:", repro, expected, actual, where to start). The template renders a Findings section with one card per entry and a Copy bug draft button. The existing "Copy fix prompt" stays, and SKILL.md says the fix is applied only when the user asks; filing a ticket is offered in the report and never done by the skill.
- Tests (unittest) over synthetic run.json and step files: each invalid reason triggers; a clean run grades valid; the diff over two synthetic runs; findings.json shape.

Use superpowers:writing-plans first, then execute with tests first; commit per task. Report: the grading rules as implemented, the findings.json shape, template changes.
```

Gate: the synthetic bad-evidence fixtures grade `invalid` for the reason named; the clean fixture grades `valid`.

---

## Session 6: contract check

Repo: plugin, FE (read-only use of the Contracts packages).

```
Read C:\dev\wsbaser.claude-plugins\roadmap.md ("Names later sessions rely on", "Session 6") and the design doc section 3 (FE/BE seam) and section 5 (Contract check). Read acceptance-verify's scripts/capture.js.txt (how requests are captured) and step.py.

Add the request-contract check:
- scripts/contract_schema/: a small dotnet console project (net10.0) that loads a 7c.Contracts.* assembly from the FE repo's package cache or the BE repo's build output, reflects the request DTOs, validators and endpoint routes, and writes schema/<module>.json: for each route, method, path template, query parameters, body fields with types, required flags and enum encodings. Document the invocation in references/contract-check.md.
- In step.py: for a ui step, validate each captured request against the schema (unknown field, missing required field, wrong type, enum sent as name where a number is expected, missing query parameter); a violation fails the step with cause product and failure.where naming the FE Infrastructure service that built the request (search 7c.FrontEnd.Infrastructure for the route constant). Record contractChecked: true on the step so audit.py can grade.
- Tests (unittest) with a small checked-in schema fixture and captured-request fixtures: one valid, one with a misspelled field, one with an enum as string, one missing a query parameter.
- Planted check: change one field name in a copy of a captured request fixture and show the failure message names the field.

Use superpowers:writing-plans first, then execute with tests first; commit per task. Report: how the schema is produced, the validation rules, the failure message shape.
```

Gate: the misspelled-field fixture fails with the field named; the valid fixture passes.

---

## Session 7: `acceptance-catalogue` and the payroll catalogue

Repo: plugin (skill), FE (catalogue, on a branch `feature/acceptance-payroll`).

```
Read C:\dev\wsbaser.claude-plugins\roadmap.md ("Names later sessions rely on", "Session 7") and the design doc sections 4 (four sources, three suspects), 5 (acceptance-catalogue), 8a (no code rows), 8b stage 2, 8c item 1 (coverage checker).

Build the skill wsbaser:acceptance-catalogue in plugins/wsbaser/skills/acceptance-catalogue/ and produce C:\dev\main\frontend\tests\acceptance\payroll\catalogue.md on the FE branch feature/acceptance-payroll.

Scope:
- SKILL.md flow: read the module's domain (for payroll, the Icelandic payroll month: company set-up, employee onboarding, monthly preview, overrides and reset, changes over time, year rollover, journal, register sync); list from the BE repo every endpoint class under "Payroll Module/7C.Payroll/Endpoints", every validator error code, every PayrollCalculationWarnings constant, every SalaryComponentType × base flag; list from the FE repo every page and dialog under 7c.FrontEnd.Shared/Modules/Payroll and Modules/HRM; map the golden case classes from the BE Golden/cases; mine tests/BddScenarios/Payroll and HRM, the BE test files and the FE E2E and unit tests that mention payroll. Merge into one row per family with Layer, Priority and Oracle; families the code does not implement get Status "no code". Write tests/acceptance/payroll/why.md once (the module's "Why it exists" text for family pages).
- scripts/coverage.py <module> <be repo> <fe repo> <catalogue>: lists every endpoint class, validator code, warning constant, page and dialog that no catalogue row names. Zero misses is the exit criterion; misses are printed.
- The catalogue columns and Status values are fixed in the roadmap ("Names later sessions rely on"). The skill does not build pages; it ends by naming the first family to prepare (walking skeleton: "tax-card-monthly-preview").
- Read and write catalogue.md through acceptance-verify's scripts/catalogue.py (built in session 4); do not write a second parser. If the catalogue needs something catalogue.py lacks, extend it there with a test.
- Tests (unittest): coverage.py over a fixture tree with one missing endpoint; the generated catalogue.md parses with catalogue.py.

Use superpowers:writing-plans first, then execute with tests first; commit per task. Report: families by layer and status, coverage.py result, the first family to prepare.
```

Gate: read and edit `catalogue.md`: families missing, priorities wrong, `no code` rows you want kept or dropped. Nothing runs before this is approved.

---

## Session 8: walking skeleton

Repo: FE (branch `feature/acceptance-payroll`), BE (local stack via `7c:verify-backend`), plugin (fixes to the harness as they surface).

```
Read C:\dev\wsbaser.claude-plugins\roadmap.md ("Session 8") and the design doc section 8b (stages 3–6) and 8c item 2.

Take the family tax-card-monthly-preview from C:\dev\main\frontend\tests\acceptance\payroll\catalogue.md through every stage once, on the smallest unit:
1. /wsbaser:acceptance-run payroll:tax-card-monthly-preview (API page: three steps, layers api and sql, Expects with oracle ids from Golden/cases, data.seed, seed dry run against the local stack). Stop; show me the page.
2. On my go: /wsbaser:acceptance-verify <page> --layer api --env local. Stop after the run; show the Results tab and the audit grades.
3. On my go: the UI page for the same family (three ui steps, contract check on), then /wsbaser:acceptance-verify <page> --layer ui --env local.
4. Sign-off: set the catalogue row Status, Run and Signed as I say.
Every harness defect met on the way is a finding against the harness: fix it in the plugin repo in its own commit with a test, then continue. Environment values: the local stack through verify-backend (ask me for anything else). Never fix product code; product defects become findings on the page.

Report after each stage: what ran, what the audit graded, harness defects fixed.
```

Gate: one family signed off with every step graded `valid`; the harness fixes committed.

---

## Session 9: canary page and planted bugs

Repo: plugin (canary fixture and fixes), FE and BE scratch worktrees for the planted bugs.

```
Read C:\dev\wsbaser.claude-plugins\roadmap.md ("Session 9") and the design doc section 8c items 3 and 4.

Canary: build plugins/wsbaser/skills/acceptance-verify/tests/canary/run-data.json for the payroll module with steps whose outcome is known by construction: one that must pass, one with a deliberately wrong Expect that must fail (cause product), one known, one blocked (needs a failed step), one sql, one api. Run it with /wsbaser:acceptance-verify against the local stack. Required: statuses exactly pass / fail / known / blocked, audit grades as expected, and no credential anywhere in the evidence. Kill the run after phase 2, run again with --resume: identical results. Run the whole page again: run.json shows no newlyFailing. Record the three runs in tests/canary/README.md.

Planted bugs, in scratch worktrees that are deleted afterwards: (a) BE: move one bracket threshold in "Payroll Module/7C.Payroll/Calculation/PayrollIncomeTax.cs" by 1000 kr, run dotnet test --filter GoldenCaseTests: must go red; run the skeleton API page against that build: must fail on the preview step with cause product and a finding of severity wrong money. (b) FE: rename one field in the payroll card request built in 7c.FrontEnd.Infrastructure; run the skeleton UI page: the contract check must fail that step with failure.where at the changed service. Revert both worktrees; confirm with git status.

A harness that misses a planted bug is a finding on the harness: fix it in the plugin repo with a test before the session ends. Never commit the planted changes.

Report: the canary table (expected vs got per step), the resume and rerun results, both planted bugs with what caught them.
```

Gate: every expected outcome matched; worktrees clean.

---

## Session 10: `acceptance-dashboard`

Repo: plugin.

```
Read C:\dev\wsbaser.claude-plugins\roadmap.md ("Names later sessions rely on", "Session 10") and the design doc sections 5 (acceptance-dashboard), 6 (goals: one dashboard), 8b stage 7. Read plugins/wsbaser/skills/generate-test-report/ to decide whether to extend it or build a new template; say which and why. Load the artifact-capabilities skill first and check the roster for the db capability; if it is not available, keep finding state in a local results/dashboard-state.json, say so in the report, and ask me before going on.

Build wsbaser:acceptance-dashboard in plugins/wsbaser/skills/acceptance-dashboard/. Inputs: tests/acceptance/<module>/catalogue.md (signed rows only feed the matrix; other rows show as open), each signed page's results/run.json and findings.json (read from the published artifact with the Artifact tool, or from a local results folder named at run time), and the BE Golden results (dotnet test trx or the generated Golden/findings.md). Output: one module page published as an artifact: family × layer × status matrix; oracle agreement rate from the golden results; findings ranked by severity with evidence links and Copy bug draft; which findings are known with a ticket, dismissed, or open (state kept in the page's db capability, written by you on the page); newly failing since the last dashboard run. The dashboard never files tickets.

Tests (unittest): the roll-up over a fixture catalogue with two signed rows and one open row, two run.json files and one findings.json: matrix counts, ranking order, newly failing.

Use superpowers:writing-plans first, then execute with tests first; commit per task. Report: inputs read, the page's sections, the decision on generate-test-report.
```

Gate: the dashboard shows the skeleton family and the golden results; findings ranked.

---

## Session 11: operate payroll

Repo: FE (branch `feature/acceptance-payroll`), BE (branch `feature/payroll-golden-oracle`, merged when the suite is green-or-known).

Not an implementation session. Repeat per family, API layer first, then UI, until the catalogue has no open row:

```
/wsbaser:acceptance-run payroll:<family>
```
Read the page; approve.
```
/wsbaser:acceptance-verify <page> --layer api --env local
```
Read the Results tab and the audit; order reruns with `--step <id>`; sign the row off in `catalogue.md`.
```
/wsbaser:acceptance-verify <page> --layer ui --env <local | dev URL + tenant>
```
Same. Then:
```
/wsbaser:acceptance-dashboard payroll
```
`--next` picks the first unsigned family for you. Before the release: stages 4–7 again for every family against the release candidate with `--env` pointing at it. Product defects are findings; you decide tickets from the dashboard.

Gate: release decision.

---

## Session 12: Inventory pack and harness additions

Repo: plugin (harness additions), BE (branch `feature/inventory-golden-oracle`).

```
Read C:\dev\wsbaser.claude-plugins\roadmap.md ("Names later sessions rely on", "Session 12") and the design doc section 3 ("One harness, one data pack per module"), 8c item 7, 9. Read "Inventory Module/CONTEXT.md", ICostingMethod, IStockLedger and the tests under "Inventory Module/7c.Inventory.Tests" in the BE repo.

Build the Inventory data pack and the harness features it needs:
- Reference model: a small in-memory FIFO ledger in "Inventory Module/7c.Inventory.Tests/Golden/ReferenceLedger.cs" (receipt, stock-out taking oldest entries first with frozen cost, return, settlement as a value entry, reversal restoring the prior state, one posting per source). Validate it against hand-entered textbook FIFO and weighted-average cases (IAS 2 style, sources cited) and against the expectations already in 7c.Inventory.Tests; where model and app disagree on a case the existing tests cover, the model is wrong.
- calc-oracle: implement the reference-model kind (runs the model over the operation sequences in oracle.yaml, writes sequence cases: operations in order, expected ledger state after each). Golden/oracle.yaml for inventory with pureCore the ICostingMethod plan.
- golden-tests: sequence cases replay through the pure core where it exists; otherwise the case is marked layer L3 and listed for the catalogue.
- acceptance-run: expect.model computed by the model at build time for sql steps against INVProductCostLayers, INVProductCostLayerConsumptions, INVStockPostings.
- acceptance-verify: invariants: after-each-step runs the module's invariant SQL from oracle.yaml after every step (quantity conservation per product; stored totals equal the sum of consumptions; frozen cost never changes; reversal restores prior state; one posting per StockSource; value entries balance against the Finance journal); concurrent runs marked steps at the same time.
- Tests (unittest and xUnit) for each addition; mutation check for the inventory golden tests.

Use superpowers:writing-plans first, then execute with tests first; commit per task. Report: model validation results, cases per kind, harness additions.
```

Gate: the model agrees with the existing tests and the textbook cases; mutation red.

---

## Session 13: operate inventory

Run session 7 for `inventory` (catalogue, FE branch `feature/acceptance-inventory`), then session 8 with the family the catalogue names first, then session 11's loop for inventory, then the dashboard.

Gate: release decision.
