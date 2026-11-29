---
name: wsbaser:golden-tests
description: Turns a module's approved golden cases (Golden/oracle.yaml plus Golden/cases/*.json) into a generated xUnit class, GoldenCaseTests.cs, runs it, writes failing cases to findings.md and marks accepted ones as known, then proves the suite can fail by mutating one numeric threshold in the calculation and restoring it exactly. Use for "/wsbaser:golden-tests <module>", "generate the golden tests", "run the golden suite", "mutation check" or "file findings from the golden run". Run calc-oracle first.
---

# Golden tests

Generate and run the golden test class for a module, record what fails, and prove the suite can catch a wrong number. `<base>` is this skill's directory. All scripts are stdlib Python 3.11 and need nothing from the environment. Contract of the generated class: `<base>/references/generated-tests.md`.

Input: a module name (`/wsbaser:golden-tests <module>`). The golden cases must already be approved (`wsbaser:calc-oracle`).

## Steps

1. **Resolve the pack.** Run calc-oracle's `python3 <calc-oracle base>/scripts/oracle.py --module <m> --root <repo root> --find`. It prints the `Golden/` directory (`<Golden>` below). If it reports no pack (exit 2), stop and tell the user what was searched; never invent a pack.
2. **Check the schema.** `python3 <calc-oracle base>/scripts/check_oracle.py <Golden>/oracle.yaml` must print `OK: <n> sources`. Otherwise report the errors and stop.
3. **Generate.** `python3 <base>/scripts/generate.py <Golden> --out <Golden> --csproj <test csproj>`. It writes `GoldenCaseTests.cs` (and an empty `known.json` if missing) and prints the case counts. If it prints `WARNING: ... has no content item`, add the item from `references/generated-tests.md` to the csproj by hand and tell the user. Options: `--namespace` overrides the derived one.
4. **Run.** `dotnet test "<test project>" --filter GoldenCaseTests` and save the whole output to a file.
5. **Findings.** `python3 <base>/scripts/findings.py from-log <Golden> --log <file>`. Read the `UNRESOLVED` output first: it is a mapping problem (a result path the calculation does not return), not a finding. Fix the oracle mapping question with the user and file nothing for it. If no suspect shows at all on a first run, check the mapping before trusting the suite (design section 8c item 5). Then, for each new entry in `<Golden>/findings.md`, fill in `Where` by reading the calculation (read-only). `KNOWN CHANGED` output means a known case now returns another value: ask the user whether to remove the marker or re-record.
6. **Present the findings.** Only when the user accepts one, run `python3 <base>/scripts/findings.py mark-known <Golden> <id>`, then regenerate (step 3) and rerun (step 4).
7. **Mutation check.** In a clean BE worktree, read the module's income-tax file and pick one numeric bracket threshold. Run `python3 <base>/scripts/mutate.py --file <product file> --find <text> --replace <text> --project <test project> --golden <Golden>`. It prints the verdict and writes `<Golden>/mutation.log`. Report both. The verdict must be `DETECTED` before the tests count as evidence; anything else means the suite cannot see that number (or the run was inconclusive), so say so.
8. **Report.** dotnet counts (passed, failed, skipped), the mutation verdict, and the findings with their case ids.

## Rules

- Never change product code. Only `mutate.py` edits a product file, temporarily, and restores it; if it reports the revert differs, stop and tell the user.
- No tickets; nothing environmental asked or stored.
- Keep `FluentAssertions` 7.2.0, `xunit` 2.9.3 and `TestVersionValidation.props` as they are.
- Format only the files you changed.
- Never run the frontend E2E suite.
- Invariant tests (L2) are hand-written once per module, not generated.
- Sequence cases are skipped until session 12; the generator reports how many.
- `known` markers are set only by `findings.py mark-known`, on the user's say-so.
