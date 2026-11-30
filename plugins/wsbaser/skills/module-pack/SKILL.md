---
name: wsbaser:module-pack
description: Prepares a new module for the acceptance harness. It first researches exhaustively how the module's domain must work (law, standards, established practice, user expectations) for the functionality under test, writes the business rules with their sources, checks the code against each rule, and gets the owner's approval of every ambiguous rule through wsbaser:review-page. It then scaffolds the hand-written part of the data pack (rules.md, the research dossier, oracle.yaml with its pure core and input type, the input template, the invariant test class, the oracle source notes and a coverage layout) and reports what is still unfilled. Use for "/wsbaser:module-pack <module>", "set up the data pack for <module>", "research how <module> should work", "prepare <module> for calc-oracle", "add a module to the harness" or "what is left in the <module> pack". Run before calc-oracle.
---

# Module pack

Prepare a module so the harness skills can run on it. The skills hold no module logic: each module brings a data pack. Part of the pack is the **recipe**, which a person (or you, in this skill) writes once; the rest is **generated** by the skills. This skill writes and checks the recipe only. `<base>` is this skill's directory. Scripts are stdlib Python 3 (`python` below may be `python3`). Which file is written by whom: `<base>/references/pack-files.md`.

The recipe starts from what is correct, not from what the code does. The harness must catch business violations and give users the results they expect, so the rules are researched outside the code first (steps 2 to 5), and only then turned into tests (steps 6 to 10). Read `<base>/references/research.md` before step 2; it is the method for steps 2 to 5.

Input: `/wsbaser:module-pack <module>`, where `<module>` is a lowercase id such as `inventory` or `fixed-assets`. Ask the user for the BE repo path, the FE repo path, the countries whose law applies and which functionality this run is about; never store the paths.

## Steps

1. **Scaffold the research files.** `python <base>/scripts/scaffold.py init <module> --fe "<FE repo>"` writes `rules.md`, `domain/dossier.md` and the other FE files under `tests/acceptance/<module>/`. It writes only files that do not exist, prints `wrote` or `kept` for each and never overwrites.
2. **Scope.** List the functional areas under test in `rules.md` Scope, from the code, the specs and what the user asked for, including areas the domain requires and the code lacks. The user confirms the list.
3. **Research every area.** One research subagent per area, in parallel, on the Fable model (`model: "fable"` in the Agent tool), each working down the source ladder and the question list of `research.md` until the area's done criteria hold. Merge their sections into `domain/dossier.md`. Do not shorten this step: an area is done by its criteria, not by time spent.
4. **Derive the rules and check the code.** Write each rule into the `rules.md` table with its area and source, then read the code and fill Code (`agrees`, `differs`, `missing`). A rule the code breaks is a finding; the rule stays as the source says.
5. **Get the owner's approval of every ambiguous rule.** Collect the policy choices, source disagreements, possibly deliberate departures, user expectations and questions without a source, and invoke `wsbaser:review-page` through the Skill tool with them as caller-supplied issues (`research.md` section 5). Wait for `Review settled`, then write each decision into the table. Never decide an ambiguous rule yourself, and never go on to step 8 while a rule is `open`.
6. **Find the test project.** In the BE repo, the module's unit test project (the folder holding its `.csproj`, for example `Inventory Module/7c.Inventory.Tests`). Its folder name must end in `.Tests`, or `calc-oracle` cannot find the pack. If there is none, stop and tell the user; do not create a test project.
7. **Find the pure core.** The method that computes the module's numbers from one input object without I/O: no DbContext, repository, HTTP or clock. Read the module's calculation folders and the existing unit tests (what they call is usually the core). Show the user the candidates with `file:line`, the input type and the result type, and let them pick. If the numbers are only computed inside a method that writes to the database, say so: the module has no pure core yet, its golden cases must run at L3 (design section 3), and `--tests` is skipped.
8. **Scaffold the BE half.** The invariants are the rules marked `L2` in `rules.md`, not rules read from the code.
   `python <base>/scripts/scaffold.py init <module> --tests "<test project dir>" --pure-core <Namespace.Type.Method> --input-type <Namespace.Type> --invariant "<rule>" ... --fe "<FE repo>"`
   Put each generated test method name into the rule's Verified by cell (`L2 <Method>`).
9. **Fill the rest.**
   - `Golden/templates/input.json`: one serialised input of the input type, built the way the existing unit tests build one, with `{{var}}` where a case's values go.
   - `<Module>InvariantTests.cs`: write each L2 rule as a test against the pure core, run `dotnet test "<test project>" --filter <Module>InvariantTests`, and remove the `Skip` of each test that runs. A test that fails is a finding to report, not a test to weaken.
   - `oracle/sources/sources.md` and the `sources` of `oracle.yaml`, with the tie-breaker: the worked examples and calculators the dossier found. Expected numbers in a `worked-example` row are typed from the source document with `sourceRef` and `retrievedAt`, never from memory and never from the app. If a source is not at hand, leave the placeholder and say so.
   - The csproj content item for `Golden/cases` (`../golden-tests/references/generated-tests.md`).
   - `coverage-layout.json` (FE repo, modules without a built-in layout): the repo-relative folders of the endpoint classes, validators, warning constants, pages and dialogs, and the warnings file name. Check it with `python <base>/../acceptance-catalogue/scripts/coverage.py <module> <be> <fe> <any catalogue.md> --layout <file>`: exit 2 names a missing folder or an empty category.
10. **Status.** `python <base>/scripts/scaffold.py status <module> --tests "<test project dir>" --fe "<FE repo>"` prints `missing`, `todo (<n>)` or `ok` per file. For `rules.md` it lists every problem (an area without a rule or a dossier section, a rule without a source, an `open` decision, an `L2` test that does not exist) and every finding. It also runs calc-oracle's schema check on `oracle.yaml` and checks the csproj item. Repeat the steps that own each problem until it prints `pack: ready` (exit 0).
11. **Report and hand over.** The areas researched and the sources read per area; the rules, with how many are `standard` and how many the owner decided; **the findings** (every rule the code breaks or lacks, with `file:line` and the source paragraph), first in the report; the pure core chosen and why; what is still open and who must supply it. When the pack is ready, the next command is `/wsbaser:calc-oracle <module>`; do not run it yourself.

## Rules

- Rules come from sources outside the code. A rule read only from the code is not a rule; a rule without a source is an owner question.
- Never decide an ambiguous rule silently: it goes to the owner through `wsbaser:review-page`, and stays `open` until the review returns settled.
- Never overwrite a pack file; never write the generated part (`Golden/cases`, `fixtures/`, `GoldenCaseTests.cs`, `catalogue.md`, `why.md`, run pages). Those belong to calc-oracle, golden-tests, acceptance-catalogue and acceptance-prepare.
- Never invent an expected number or a source.
- Never change product code; a business violation or a missing pure core is reported, not fixed.
- No credentials or environment values in any pack file.
- `oracle.yaml` rows need a `rateYear` today (calc-oracle schema); a module whose numbers do not depend on a year still sets one, such as the year the source was published.
