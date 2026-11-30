---
name: wsbaser:module-pack
description: Prepares a new module for the acceptance harness by scaffolding the hand-written part of its data pack (oracle.yaml with its pure core and input type, the input template, the invariant test class, the oracle source notes and a coverage layout) and reporting which placeholders are still unfilled. It finds the pure core and input type in the BE repo, proposes invariants, fills what the code can tell and asks for what only documents can tell. Use for "/wsbaser:module-pack <module>", "set up the data pack for <module>", "prepare <module> for calc-oracle", "add a module to the harness" or "what is left in the <module> pack". Run before calc-oracle.
---

# Module pack

Prepare a module so the harness skills can run on it. The skills hold no module logic: each module brings a data pack. Part of the pack is the **recipe**, which a person (or you, in this skill) writes once; the rest is **generated** by the skills. This skill writes and checks the recipe only. `<base>` is this skill's directory. Scripts are stdlib Python 3 (`python` below may be `python3`). Which file is written by whom: `<base>/references/pack-files.md`.

Input: `/wsbaser:module-pack <module>`, where `<module>` is a lowercase id such as `inventory` or `fixed-assets`. Ask the user for the BE repo path and the FE repo path at run time; never store them.

## Steps

1. **Find the test project.** In the BE repo, the module's unit test project (the folder holding its `.csproj`, for example `Inventory Module/7c.Inventory.Tests`). Its folder name must end in `.Tests`, or `calc-oracle` cannot find the pack. If there is none, stop and tell the user; do not create a test project.
2. **Find the pure core.** The method that computes the module's numbers from one input object without I/O: no DbContext, repository, HTTP or clock. Read the module's calculation folders and the existing unit tests (what they call is usually the core). Show the user the candidates with `file:line`, the input type and the result type, and let them pick. If the numbers are only computed inside a method that writes to the database, say so: the module has no pure core yet, its golden cases must run at L3 (design section 3), and `--tests` is skipped.
3. **Propose invariants.** Rules that hold for any input, read from the domain and the code: totals equal the sum of their lines, quantities are conserved, a reversal restores the prior state, debits equal credits, a value never falls when its driver rises, every warning constant has a triggering input. List them for the user to confirm, add or drop.
4. **Scaffold.**
   `python <base>/scripts/scaffold.py init <module> --tests "<test project dir>" --pure-core <Namespace.Type.Method> --input-type <Namespace.Type> --invariant "<rule>" ... --fe "<FE repo>"`
   It writes only files that do not exist and prints `wrote` or `kept` for each; it never overwrites. Without `--tests` it writes only the FE half, without `--fe` only the BE half.
5. **Fill what the code can tell.**
   - `Golden/templates/input.json`: one serialised input of the input type, built the way the existing unit tests build one, with `{{var}}` where a case's values go.
   - `<Module>InvariantTests.cs`: write each confirmed rule as a test against the pure core, run `dotnet test "<test project>" --filter <Module>InvariantTests`, and remove the `Skip` of each test that runs. A rule that fails is a finding to report, not a test to weaken.
   - The csproj content item for `Golden/cases` (`../golden-tests/references/generated-tests.md`).
   - `coverage-layout.json` (FE repo, modules without a built-in layout): the repo-relative folders of the endpoint classes, validators, warning constants, pages and dialogs, and the warnings file name. Check it with `python <base>/../acceptance-catalogue/scripts/coverage.py <module> <be> <fe> <any catalogue.md> --layout <file>`: exit 2 names a missing folder or an empty category.
6. **Ask for what only documents can tell.** The oracle sources (public calculators, published worked examples, textbook cases, a reference model) go into `oracle/sources/sources.md` and then into the `sources` of `oracle.yaml`, with the tie-breaker. Expected numbers in a `worked-example` row are typed from the source document with `sourceRef` and `retrievedAt`, never from memory and never from the app. If the user has no source yet, leave the placeholders and say so.
7. **Status.** `python <base>/scripts/scaffold.py status <module> --tests "<test project dir>" --fe "<FE repo>"` prints `missing`, `todo (<n>)` or `ok` per file, runs calc-oracle's schema check on `oracle.yaml`, and checks the csproj item. Repeat steps 5 and 6 until it prints `pack: ready` (exit 0).
8. **Report and hand over.** Files written or kept, the pure core chosen and why, the invariants with their test state, what is still open and who must supply it. When the pack is ready, the next command is `/wsbaser:calc-oracle <module>`; do not run it yourself.

## Rules

- Never overwrite a pack file; never write the generated part (`Golden/cases`, `fixtures/`, `GoldenCaseTests.cs`, `catalogue.md`, `why.md`, run pages). Those belong to calc-oracle, golden-tests, acceptance-catalogue and acceptance-prepare.
- Never invent an expected number or a source.
- Never change product code; a missing pure core is reported, not refactored.
- No credentials or environment values in any pack file.
- `oracle.yaml` rows need a `rateYear` today (calc-oracle schema); a module whose numbers do not depend on a year still sets one, such as the year the source was published.
