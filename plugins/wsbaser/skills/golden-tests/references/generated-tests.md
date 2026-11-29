# The generated test class

`generate.py` renders `assets/GoldenCaseTests.cs.tmpl` into `GoldenCaseTests.cs` from `oracle.yaml` and `cases/*.json`. The cases are not compiled in: the class reads the case files and `known.json` at run time, so both must be copied to the output directory.

## csproj item

The test project needs this item (`generate.py --csproj` warns when it is missing). In an SDK-style project `None` items already include `*.json`, so update them:

```xml
<None Update="Golden\cases\*.json;Golden\known.json" CopyToOutputDirectory="PreserveNewest" />
```

In a non-SDK project (no implicit globbing) use `Include` instead:

```xml
<None Include="Golden\cases\*.json;Golden\known.json" CopyToOutputDirectory="PreserveNewest" />
```

Failures are raised with `Assert.Fail(string.Join("\n", lines))`, so every protocol line sits on its own line of the xunit message (possibly indented). Do not route them through FluentAssertions: it prepends `because ` to the first line and appends `, but found ...` to the last, which the parser rejects.

## Namespace

Default: the first two segments of `pureCore.type` plus `.Tests.Golden` (for type `A.B.C.Calc`: `A.B.Tests.Golden`). Override with `--namespace`. A type with fewer than two segments needs `--namespace`.

## Failure-line protocol

Each failing check prints one line, parsed by `findings.py` and `mutate.py` (constants live in `scripts/protocol.py`):

```
<KIND>|<case id>|<result path>|expected=<int>|actual=<int or UNRESOLVED>
```

| Kind | Meaning |
|---|---|
| `GOLDEN-MISMATCH` | An unmarked case returned another value than expected. A finding. |
| `KNOWN-CHANGED` | A case marked known now returns a value other than the one recorded in `known.json`. |
| `UNRESOLVED` | The result path did not resolve (`actual=UNRESOLVED`). A mapping problem, never a finding. |

Case ids and paths cannot contain `|`. Amounts are compared rounded half away from zero.

## known.json

`Golden/known.json` maps case id to result path to the actual value accepted as known:

```json
{ "<case id>": { "<result path>": 61990 } }
```

A known case is tested as a pinned theory: it passes while the calculation still returns the recorded value and reports `KNOWN-CHANGED` when it moves. `findings.py mark-known` writes the entry and adds the finding id to the case's `known` field in `cases/*.json`. Nothing else sets it.

## findings.md

Appended by `findings.py from-log`, one entry per mismatch, id `F-` plus 6 hex digits from the case id and path (stable across runs, so a rerun lists nothing twice):

```
## F-<id>: <case id> <result path>
- Case: `<case id>`
- Result path: `<result path>`
- Expected: <int> (<source>; <sourceRef>; retrieved <date>)
- Actual: <int>
- Where: not yet located (pure core: <type>.<method>); fill in by reading the calculation
- Severity: wrong money
- Status: open
```

`mark-known` reads `Case`, `Result path` and `Actual` from the entry, so keep those lines intact.

## mutation.log

Written by `mutate.py` to `<Golden>/mutation.log`:

```
date: <YYYY-MM-DD>
file: <product file>
find: <text>
replace: <text>
baseline failures:
  <kind>|<case id>|<path>
  failed count: <n>
note:
  baseline build error or no readable test result; nothing was mutated
mutated failures:
  ...
  failed count: <n>
new failures:
  ...
revert:
  ok, sha256 <hash>
final failures:
  ...
  failed count: <n>
verdict: <DETECTED | NOT_DETECTED | REVERT_DIFFERS | INCONCLUSIVE>
```

`failed count:` appears in the baseline, mutated and final sections. The `note:` section appears only when the baseline is inconclusive (build error or no readable result), and then nothing is mutated. When the restore fails the revert section reads `  FAILED: <err>` (log line `revert:` followed by `  FAILED: <err>`); the verdict is then `REVERT_DIFFERS` and the file may still be mutated. The runner does a forced rebuild (`dotnet build --no-incremental`, then `dotnet test --no-build`) so the mutated source is always compiled; a failed build is `INCONCLUSIVE`.

Exit codes: `DETECTED` 0, `NOT_DETECTED` and `REVERT_DIFFERS` 1, `INCONCLUSIVE` and refusals 2. `DETECTED` means the mutation produced a failure the baseline did not have. `INCONCLUSIVE` means a build error or unreadable result, in the baseline or the mutated run. `REVERT_DIFFERS` means the file or the final run does not match the baseline.
