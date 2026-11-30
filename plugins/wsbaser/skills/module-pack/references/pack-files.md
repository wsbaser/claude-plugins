# Pack files: who writes what

A module's data pack lives in two repos. The **recipe** is written once per module, by this skill and the user. Everything else is **generated** by the harness skills from the recipe; editing it by hand is lost on the next run.

## Recipe (module-pack scaffolds, you fill)

| File | Repo | Holds | Read by |
|---|---|---|---|
| `tests/acceptance/<module>/rules.md` | FE | the functional areas under test (Scope) and the business rules: source, what the code does, the owner's decision, where each is verified | module-pack (invariants, oracle rows), acceptance-catalogue (`coverage.py`) |
| `tests/acceptance/<module>/domain/dossier.md` | FE | the research behind the rules, per area: sources read, quotes, worked examples, edge cases, what was not found | you, and anyone questioning a rule |
| `<Module>.Tests/Golden/oracle.yaml` | BE | module, `pureCore`, `inputType`, `tieBreaker`, the `sources` and how each is driven | calc-oracle, golden-tests |
| `<Module>.Tests/Golden/templates/input.json` | BE | one serialised input with `{{var}}` placeholders | calc-oracle |
| `<Module>.Tests/Golden/<Module>InvariantTests.cs` | BE | the L2 rules, hand-written once | `dotnet test` |
| csproj content item for `Golden/cases` | BE | copies the case files to the test output | golden-tests |
| `tests/acceptance/<module>/oracle/sources/sources.md` | FE | the researched sources and the tie-breaker reason | you, when writing `oracle.yaml` |
| `tests/acceptance/<module>/coverage-layout.json` | FE | where endpoints, validators, warnings, pages and dialogs live; not needed for modules with a built-in layout (payroll) | acceptance-catalogue (`coverage.py --layout`) |
| `data.seed` scripts (per family, optional) | FE | seed calls for a family page | acceptance-prepare |

## Generated

| File | Repo | Written by |
|---|---|---|
| `Golden/cases/*.json`, `Golden/fixtures/`, `Golden/reconciliation.md` | BE | calc-oracle |
| `Golden/GoldenCaseTests.cs`, `known.json`, `findings.md`, `mutation.log` | BE | golden-tests |
| `tests/acceptance/<module>/catalogue.md`, `why.md` | FE | acceptance-catalogue |
| `tests/acceptance/<module>/pages/<family>/run-data.json` and the runner page | FE | acceptance-prepare |
| results, evidence, `findings.json`, catalogue Status/Run/Signed | FE | acceptance-verify |
| dashboard page and `dashboard-state.json` | artifact | acceptance-dashboard |

## Order

`module-pack` (research, owner review of open rules, then the recipe) → `calc-oracle` (approve `reconciliation.md`) → `golden-tests` → `acceptance-catalogue` (approve the catalogue) → `acceptance-prepare` → `acceptance-verify` → `acceptance-dashboard`.
