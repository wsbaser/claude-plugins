# Session 2: `golden-tests` skill (plugin half) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build the generic skill `wsbaser:golden-tests` in `plugins/wsbaser/skills/golden-tests/`: a generator that turns a module's `Golden/oracle.yaml` and `Golden/cases/*.json` into the xUnit file `GoldenCaseTests.cs`, a findings tool, a mutation checker, `SKILL.md`, and `unittest` tests over a two-case fixture (one case known).

**Architecture:** Stdlib-only Python 3.11 under `scripts/`, one responsibility per file: `protocol.py` (the failure-line contract between the generated C# and the Python tools), `pack.py` (load and validate a Golden pack), `generate.py` (render `assets/GoldenCaseTests.cs.tmpl`), `findings.py` (failing log → `Golden/findings.md`, `mark-known`), `mutate.py` (mutation check with exact revert). The generated C# reads the case files at run time, so adding a `known` marker never needs regeneration. Nothing module-specific is in code or in the template; the pure core, input type and result paths all come from `oracle.yaml`. Scripts reuse calc-oracle's `golden`, `jsonio`, `miniyaml` and `check_oracle` from the sibling skill folder (the plugin ships both skills).

**Tech Stack:** Python 3.11 stdlib (`unittest`, `re`, `hashlib`, `subprocess`, `dataclasses`); generated C# targets net10.0, xunit 2.9.3, FluentAssertions 7.2.0, `System.Text.Json`.

**Spec:** `docs/superpowers/specs/2026-11-04-payroll-release-verification-design.md`: §3 (L1, L2), §4 (three suspects), §5 `golden-tests`, §8a, §8c items 4 and 5. **Brief:** `roadmap.md`, "Names later sessions rely on" and "Session 2". **Builds on:** `plugins/wsbaser/skills/calc-oracle/` (`references/oracle-yaml.md`, `references/golden-case.md`, `scripts/golden.py`, `scripts/check_oracle.py`, `scripts/jsonio.py`, `scripts/miniyaml.py`, `tests/fixtures/pack/`).

**Out of scope (report it, do not attempt):** everything that needs the BE repo (`C:\dev\main\backend`, not in this environment): generating into `Payroll Module/7C.Payroll.Tests/Golden/`, running `dotnet test`, the mutation run against `PayrollIncomeTax.cs`, `Golden/mutation.log`, real `Golden/findings.md`, the three suspects appearing as findings, and the hand-written `PayrollInvariantTests.cs` (design §3 L2). No `dotnet` is available here, so the generated C# is verified by structural tests only; the first BE run is where it compiles.

## Global Constraints

- Skill name `wsbaser:golden-tests`, folder `plugins/wsbaser/skills/golden-tests/`, invoked as `/wsbaser:golden-tests <module>`; environment-free (asks for nothing environmental).
- Generated test class `GoldenCaseTests` with theories `Golden_cases_match_the_oracle` and `Known_findings_still_reproduce`.
- Rounding: each app total rounded to whole krónur (`MidpointRounding.AwayFromZero`, same as `golden.round_krona`), equality, zero tolerance.
- Lines are matched by code: `Lines[code=100].Amount` picks the element whose `Code` equals `100`.
- Stack pins: `FluentAssertions` 7.2.0, `xunit` 2.9.3, `net10.0`; keep the repo's `TestVersionValidation.props`; the generator never edits a csproj or props file.
- Cases with a `known` field go to `Known_findings_still_reproduce`, which asserts the recorded wrong value still comes out and fails the day it changes.
- A failing case that is not known is written to `Golden/findings.md` (case id, expected with source, actual, result path, where in the calculation, severity `wrong money`). The skill never changes product code and never files a ticket.
- Mutation check: one-line change in the BE worktree, run `dotnet test <project> --filter GoldenCaseTests` with a forced rebuild (no incremental), require failures, revert exactly, run again; log written to `Golden/mutation.log`.
- Harness is generic (§3, §8a): no payroll or Icelandic names in `scripts/` or `assets/`.
- Tests: stdlib `unittest` only, no network, no `dotnet`: `python3 -m unittest discover -s plugins/wsbaser/skills/golden-tests/tests -v`.
- Commits: `feat(golden-tests): <summary>`, ending with `Co-Authored-By: Claude Sonnet 5.5 <noreply@anthropic.com>`. Format only files you changed.

## Review Focus

Most likely first; each has a test in the named task.

1. A case marked `known` with no recorded wrong value in `known.json` (or a `known.json` entry for a case that is not known, or whose recorded value equals the oracle's): generation must refuse with a clear error, not emit a suite that fails mysteriously. (Task 2)
2. No `known` cases at all, or no cases at all: xunit 2.9.3 fails a theory whose `MemberData` is empty, so the generated data methods must yield a sentinel that the test passes over. (Task 3)
3. A result path the app's result cannot resolve (wrong mapping, selector matching no element): must show as an `UNRESOLVED` mismatch, never a pass and never an unhandled exception; `findings.py` must report these as mapping problems, not findings. (Tasks 3, 4)
4. Mutation target text absent, present twice, spanning lines, or a stale backup from a crashed run: refuse before touching the file; and a crash or failing test run mid-way must still restore the file byte for byte (CRLF and BOM included). (Task 5)
5. Baseline already red (the expected suspect findings): "red on mutation" must mean new failures against the baseline, and a build error must be `INCONCLUSIVE`, never counted as detection. (Task 5)

---

## File structure

Create under `plugins/wsbaser/skills/golden-tests/`:

| File | Responsibility |
|---|---|
| `SKILL.md`, `references/generated-tests.md` | flow, rules; csproj item, `known.json`, failure-line and `findings.md` formats |
| `assets/GoldenCaseTests.cs.tmpl` | the C# template with `@@Namespace@@`, `@@CoreType@@`, `@@CoreMethod@@`, `@@InputType@@`, `@@MismatchKind@@`, `@@KnownChangedKind@@`, `@@UnresolvedToken@@` |
| `scripts/protocol.py` | failure-line constants, `Failure`, `format_line`, `parse_failures` |
| `scripts/pack.py` | `Pack`, `PackError`, `load_pack` |
| `scripts/generate.py` | `render`, `default_namespace`, `csproj_has_case_items`, CLI |
| `scripts/findings.py` | `finding_id`, `build_findings`, `append_new`, `mark_known`, CLI |
| `scripts/mutate.py` | `Mutation`, `apply_mutation`, `revert`, `run_check`, `dotnet_runner`, CLI |
| `tests/fixtures/pack/Golden/` | `oracle.yaml`, `templates/monthly.json`, `cases/rsk-2026.json` (two cases), `known.json` |
| `tests/test_*.py` | one file per script, plus `test_skill_md.py` |

---

### Task 1: Failure-line protocol

**Files:**
- Create: `scripts/protocol.py`, `tests/test_protocol.py`

**Interfaces:**
- Produces:
  - constants `MISMATCH = "GOLDEN-MISMATCH"`, `KNOWN_CHANGED = "KNOWN-CHANGED"`, `UNRESOLVED = "UNRESOLVED"`
  - `@dataclass(frozen=True) class Failure: kind: str; case_id: str; path: str; expected: int; actual: int | None` (`None` means unresolved)
  - `format_line(f: Failure) -> str` → `KIND|caseId|path|expected=N|actual=N` (`actual=UNRESOLVED` when `None`)
  - `parse_failures(text: str) -> list[Failure]`: every line matching, in order, deduplicated by `(kind, case_id, path)`; a line only counts when it starts (after whitespace) with the kind, so FluentAssertions' quoted echo of the same string is ignored.

- [ ] **Step 1: Write failing tests** in `tests/test_protocol.py` (sys.path insert of `../scripts`, as calc-oracle's tests do): `test_round_trip` (format then parse equals the Failure, negative numbers included); `test_unresolved_actual_is_none`; `test_parse_ignores_noise_and_quoted_echo` (text with dotnet console indentation, a `, but found 1 item(s):\n    "GOLDEN-MISMATCH|a#b|Totals.Tax|expected=1|actual=2"` echo, and an unrelated line yields exactly one Failure); `test_parse_dedupes_in_order`; `test_two_kinds_are_distinct`.
- [ ] **Step 2:** Run `python3 -m unittest discover -s plugins/wsbaser/skills/golden-tests/tests -v`. Expected: ImportError/FAIL.
- [ ] **Step 3: Implement** `protocol.py` as above (one compiled multiline regex).
- [ ] **Step 4:** Rerun; expected PASS.
- [ ] **Step 5: Commit** `feat(golden-tests): add the failure-line protocol`.

---

### Task 2: Pack loading and validation

**Files:**
- Create: `scripts/pack.py`, `tests/test_pack.py`, fixture pack under `tests/fixtures/pack/Golden/`

**Interfaces:**
- Consumes: calc-oracle `golden.validate_case`, `golden.is_result_path`, `check_oracle.check(oracle, golden_dir)`, `miniyaml.load_file`, `jsonio.load_file` (import via `sys.path.insert(0, <skills>/calc-oracle/scripts)` at the top of `pack.py`).
- Produces:
  - `class PackError(ValueError)` with `.errors: list[str]`
  - `@dataclass class Pack: golden_dir: Path; oracle: dict; cases: list[dict]` (kind `single`, sorted by id) `; skipped_sequences: list[str]; known: dict[str, dict[str, int]]` (case id → result path → recorded wrong value, from `Golden/known.json`, `{}` when absent)
  - `load_pack(golden_dir) -> Pack`, raising `PackError` listing **all** problems.

- [ ] **Step 1: Build the fixture** (copy calc-oracle's `tests/fixtures/pack/Golden/oracle.yaml` and `templates/monthly.json`; drop anything `check_oracle` rejects without its `fixtures/` or workbook files). `cases/rsk-2026.json`: two valid single cases, `rsk-2026#600000-4-100` (expected `Totals.Tax` 113952, `Totals.NetPay` 462048, `Lines[code=100].Amount` 24000) and `rsk-2026#300000-4-100` (expected `Totals.Tax` 62000, `Totals.NetPay` 225000, `known` `"F-a1b2c3"`). `known.json`: `{"rsk-2026#300000-4-100": {"Totals.Tax": 61990}}`. A test asserts every case in the fixture passes `golden.validate_case`.
- [ ] **Step 2: Write failing tests** in `tests/test_pack.py` (each error test copies the fixture to a temp dir and edits it): `test_loads_fixture` (2 cases, known map as above, no skipped); `test_sequence_cases_are_skipped_and_listed` (a third case `kind: sequence` lands in `skipped_sequences`, not in `cases`); `test_known_without_recorded_value_refused`; `test_known_json_entry_for_unknown_or_unmarked_case_refused`; `test_recorded_value_equal_to_expected_refused`; `test_recorded_path_not_in_expected_refused`; `test_duplicate_case_id_across_files_refused`; `test_invalid_case_refused_with_its_id`; `test_invalid_oracle_refused` (message prefixed `oracle.yaml:`); `test_no_cases_dir_or_empty_refused`; `test_path_with_pipe_refused` (a selector value containing `|` would break the failure-line format); `test_hostile_identifiers_refused` (`pureCore.type`, `pureCore.method` or `inputType` not matching `^[A-Za-z_][A-Za-z0-9_]*(\.[A-Za-z_][A-Za-z0-9_]*)*$` / a plain identifier for the method, e.g. `X; System.IO.File.Delete("a")`); `test_all_errors_reported_together`.
- [ ] **Step 3:** Run the new tests; expected FAIL (no `pack`).
- [ ] **Step 4: Implement** `load_pack`. Case files: every `cases/*.json` in name order, each must hold a list. `known.json` values must be ints (not bool).
- [ ] **Step 5:** Run; expected PASS.
- [ ] **Step 6: Commit** `feat(golden-tests): load and validate a golden pack`.

---

### Task 3: Generator and C# template

**Files:**
- Create: `assets/GoldenCaseTests.cs.tmpl`, `scripts/generate.py`, `tests/test_generate.py`

**Interfaces:**
- Consumes: `pack.load_pack`, `pack.PackError`, `protocol.MISMATCH/KNOWN_CHANGED/UNRESOLVED`, `jsonio.write_text`.
- Produces:
  - `default_namespace(core_type: str) -> str`: first two dot segments of `pureCore.type` plus `.Tests.Golden` (`_7C.Payroll.Calculation.PayrollCalculator` → `_7C.Payroll.Tests.Golden`); fewer than two segments raises `ValueError`.
  - `render(pack: Pack, namespace: str) -> str`: deterministic (no dates, no case data embedded), `\n` newlines, header `// <auto-generated> by wsbaser:golden-tests; regenerate, do not edit`.
  - `csproj_has_case_items(text: str) -> bool`: true when the text has a `<None Include=` (or `Content`) item with `CopyToOutputDirectory` covering `Golden\cases\*.json` and `Golden\known.json`.
  - CLI `generate.py <GoldenDir> [--out DIR] [--namespace NS] [--csproj PATH]`; `main(argv=None) -> int`. Writes `<out or GoldenDir>/GoldenCaseTests.cs` (not rewritten when bytes are equal), creates `<GoldenDir>/known.json` as `{}` only when absent, prints `generated GoldenCaseTests.cs: <n> cases (<k> known), <s> sequence cases skipped`; with `--csproj`, prints `WARNING: <path> has no content item for Golden\cases\*.json and Golden\known.json; add the item shown in references/generated-tests.md` when missing (exit stays 0). `PackError` → each error on its own line, exit 2.

**Template requirements** (the C# the implementer writes; no `dotnet` here, so keep it plain and conventional):
- `namespace @@Namespace@@;` class `GoldenCaseTests`, `using FluentAssertions; using Xunit; using System.Text.Json; using System.Globalization;`.
- Static loader reads every `*.json` under `Path.Combine(AppContext.BaseDirectory, "Golden", "cases")` and `Golden/known.json`; keeps only `kind == "single"`. Case ids are the theory argument (a string), and a static dictionary maps id to case, so test names show the id.
- `public static IEnumerable<object[]> GoldenCases` (cases without `known`) and `KnownCases` (cases with `known`). When a sequence is empty each yields one sentinel id `"<none>"` and the test method returns immediately on it.
- Input: `JsonSerializer.Deserialize(case.input.GetRawText(), typeof(global::@@InputType@@), options)` with `PropertyNameCaseInsensitive = true` and a `JsonStringEnumConverter`; then `global::@@CoreType@@.@@CoreMethod@@(input)`.
- Path resolver `Resolve(object root, string path)`: split on `.`; a segment `Name[field=value]` reads property `Name`, enumerates it, and picks the element whose property `Field` (first letter upper-cased) `ToString()` under invariant culture equals `value`; any miss returns `null`. Value converted with `Convert.ToDecimal(..., CultureInfo.InvariantCulture)`, rounded `Math.Round(v, 0, MidpointRounding.AwayFromZero)`.
- `[Theory] Golden_cases_match_the_oracle(string caseId)`: for each `expected` path compare with the rounded actual; collect lines `@@MismatchKind@@|<id>|<path>|expected=<n>|actual=<n or @@UnresolvedToken@@>`; then `lines.Should().BeEmpty("\n" + string.Join("\n", lines))`.
- `[Theory] Known_findings_still_reproduce(string caseId)`: want = `known.json[id][path]` when present, else `expected[path]`; every path must equal its want; lines use `@@KnownChangedKind@@`; same assertion.

- [ ] **Step 1: Write failing tests** in `tests/test_generate.py` over the Task 2 fixture: `test_render_is_deterministic_and_has_no_placeholders` (twice equal, no `@@`); `test_render_names_the_core_from_oracle_yaml` (contains `global::_7C.Payroll.Calculation.PayrollCalculator.Calculate(` and `typeof(global::_7C.Payroll.Calculation.PayrollCalculationInput)`); `test_render_has_both_theories_and_member_data` (`Golden_cases_match_the_oracle`, `Known_findings_still_reproduce`, `[Theory]`, `MemberData(nameof(GoldenCases))`, `MemberData(nameof(KnownCases))`); `test_render_pins_rounding_and_failure_format` (`MidpointRounding.AwayFromZero`, the three protocol constants appear exactly as `protocol` defines them); `test_render_does_not_embed_cases` (no case id in output, so a new `known` marker needs no regeneration); `test_render_has_sentinel_for_empty_data`; `test_default_namespace` (including the `ValueError` for a one-segment type); `test_csproj_check` (positive, negative, and a csproj with only the cases item); `test_cli_writes_file_and_creates_known_json_once` (second run leaves `known.json` content and the `.cs` mtime unchanged); `test_cli_summary_counts` (`2 cases (1 known)`); `test_cli_refuses_bad_pack_with_exit_2_and_writes_nothing`; `test_template_has_no_module_specific_names` (regex `\b(Payroll|rsk|Stadgreidsla|krónur)\b` over `assets/` and `scripts/*.py`).
- [ ] **Step 2:** Run; expected FAIL.
- [ ] **Step 3: Implement** the template and `generate.py` (plain `str.replace` of `@@Token@@`; fail if a token remains).
- [ ] **Step 4:** Run; expected PASS.
- [ ] **Step 5: Commit** `feat(golden-tests): generate GoldenCaseTests.cs from oracle.yaml and cases`.

---

### Task 4: Findings tool

**Files:**
- Create: `scripts/findings.py`, `tests/test_findings.py`

**Interfaces:**
- Consumes: `pack.load_pack`, `protocol.parse_failures`, `golden.input_hash`, `golden.CASE_FIELDS`, `jsonio`.
- Produces:
  - `finding_id(case_id: str, path: str) -> str` = `"F-" + golden.input_hash([case_id, path])[:6]`
  - `@dataclass class Finding: id; case_id; path; expected: int; actual: int; source: str; source_ref: str; retrieved_at: str`
  - `build_findings(pack: Pack, failures: list[Failure]) -> tuple[list[Finding], list[Failure], list[Failure]]` returning `(findings, unresolved, changed_known)`: findings are `MISMATCH` failures with a resolved actual whose case exists and is not known; `unresolved` are failures with `actual is None`; `changed_known` are `KNOWN_CHANGED` failures. A failure for a case id not in the pack raises `ValueError` naming it (stale log).
  - `append_new(findings_md: Path, pack: Pack, findings: list[Finding]) -> tuple[int, int]` (new, already listed): creates the file with a `# Findings` header when absent; appends only entries whose `## F-xxxxxx` heading is not present; never rewrites an existing entry (a hand-filled `Where` survives). Entry:
    ```
    ## F-3a9c1e: rsk-2026#600000-4-100 Totals.Tax
    - Case: `rsk-2026#600000-4-100`
    - Result path: `Totals.Tax`
    - Expected: 113952 (rsk; <sourceRef>; retrieved 2026-11-29)
    - Actual: 113950
    - Where: not yet located (pure core: <type>.<method>); fill in by reading the calculation
    - Severity: wrong money
    - Status: open
    ```
  - `mark_known(golden_dir: Path, fid: str) -> None`: parses the entry `fid` in `findings.md` (case, path, actual); sets the case's `known` (several findings on one case: sorted ids joined with `,`), rewrites that case file with `jsonio.write_file` keeping `CASE_FIELDS` order, and writes `known.json[case][path] = actual`. Raises `ValueError` for an unknown id, or when the entry's actual is not an integer. Idempotent.
  - CLI: `findings.py from-log <Golden> --log FILE [--log FILE ...]` (prints `new: n, already listed: m`, then a section `UNRESOLVED (mapping problem, not findings): ...` and `KNOWN CHANGED (remove the marker or re-record): ...` when non-empty; exit 0) and `findings.py mark-known <Golden> F-xxxxxx` (exit 2 with message on `ValueError`). Reading a log: `utf-8-sig`, errors replaced.

- [ ] **Step 1: Write failing tests** (temp copy of the Task 2 fixture; logs built with `protocol.format_line`): `test_finding_id_is_stable_and_prefixed`; `test_build_findings_splits_the_three_kinds`; `test_failure_of_known_case_with_mismatch_kind_is_not_a_finding` (a `GOLDEN-MISMATCH` for a known case id is ignored; those cases are not in that theory); `test_unknown_case_in_log_raises`; `test_append_new_writes_entry_with_spec_fields` (asserts the entry text above for the fixture's source `rsk` and its `sourceRef`); `test_append_is_idempotent_and_keeps_edits` (edit the `Where` line, append again: unchanged, `(0, 1)`); `test_mark_known_sets_case_and_known_json` (after `from-log` on a mismatch for the first fixture case: case file has `known`, `known.json` holds the recorded actual, and `load_pack` succeeds, i.e. generation would accept it); `test_mark_known_second_finding_joins_ids`; `test_mark_known_refuses_unknown_id`; `test_cli_from_log_reports_unresolved_separately` (output mentions `UNRESOLVED` and no entry is written for it).
- [ ] **Step 2:** Run; expected FAIL.
- [ ] **Step 3: Implement** `findings.py`.
- [ ] **Step 4:** Run; expected PASS.
- [ ] **Step 5: Commit** `feat(golden-tests): write findings from a failing run and mark them known`.

---

### Task 5: Mutation check

**Files:**
- Create: `scripts/mutate.py`, `tests/test_mutate.py`

**Interfaces:**
- Consumes: `protocol.parse_failures`.
- Produces:
  - `@dataclass class Mutation: file: Path; find: str; replace: str`
  - `class MutationError(ValueError)`
  - `apply_mutation(m: Mutation) -> str`: returns the SHA-256 of the original bytes. Refuses (`MutationError`, file untouched) when `find` or `replace` contains a newline, `find == replace`, `find` is not present, `find` occurs more than once, or `<file>.golden-mutate.bak` already exists (message says a previous run did not finish: restore with `git checkout -- <file>` and delete the backup). Otherwise copies the original to the `.bak`, then writes the replaced **bytes** (UTF-8; CRLF and BOM untouched).
  - `revert(m: Mutation, original_sha: str) -> None`: restores the bytes from the `.bak`, verifies the hash equals `original_sha` (raises otherwise), deletes the `.bak`.
  - `Runner = Callable[[], tuple[int, str]]` (exit code, combined output); `dotnet_runner(project: Path, test_filter: str = "GoldenCaseTests", dotnet: str = "dotnet") -> Runner` running `dotnet test <project> --filter <filter> --no-incremental`.
  - `run_check(m: Mutation, runner: Runner, log_path: Path, today: str) -> str` returning a verdict `DETECTED | NOT_DETECTED | INCONCLUSIVE | REVERT_DIFFERS`. Flow: baseline run (verdict `INCONCLUSIVE` and no mutation when its output has `error CS` or `Build FAILED`); apply; mutated run; `revert` in a `finally` (always, even if the runner raises); final run. A mutated run is *detected* when it has a failure key `(kind, case, path)` absent from the baseline, or a larger `Failed:\s+(\d+)` count than the baseline; a build error in the mutated run is `INCONCLUSIVE`. After revert the final run must have the same failure keys and failed count as the baseline, else `REVERT_DIFFERS`. The log (overwritten) is deterministic text: date, file, find and replace, baseline failures, mutated failures, new failures (all keys), revert status with hash, final failures, verdict.
  - CLI `mutate.py --file F --find TEXT --replace TEXT --project DIR --golden DIR [--filter GoldenCaseTests] [--today YYYY-MM-DD]`; `main(argv=None, runner=None) -> int`: exit 0 `DETECTED`, 1 `NOT_DETECTED` or `REVERT_DIFFERS`, 2 `INCONCLUSIVE` or a `MutationError` or missing `dotnet` (checked with `shutil.which` before anything is touched; skipped when a runner is injected). Log goes to `<golden>/mutation.log`.

- [ ] **Step 1: Write failing tests** using a fake runner that reads the target file (mutated text present → output with extra protocol lines): `test_detected_when_new_failures_appear_over_a_red_baseline` (baseline already has one `GOLDEN-MISMATCH`; verdict `DETECTED`, exit 0); `test_not_detected_when_failures_equal_baseline`; `test_failed_count_increase_alone_detects` (output `Failed!  - Failed:     3` vs `1`, no protocol lines); `test_build_error_is_inconclusive_not_detected` (mutated output has `error CS1002`; file reverted); `test_baseline_build_error_never_mutates`; `test_file_restored_byte_for_byte_with_crlf_and_bom` (compare bytes and SHA after a DETECTED run); `test_runner_exception_still_reverts_and_removes_backup`; `test_refuses_find_absent_twice_multiline_or_equal` (file bytes unchanged, no `.bak`); `test_refuses_stale_backup`; `test_final_run_differing_from_baseline_is_revert_differs`; `test_log_is_written_with_verdict_and_new_failures` (lines present; running twice with the same `--today` gives identical bytes); `test_main_exit_codes`; `test_dotnet_runner_builds_the_command` (patch `subprocess.run`; command contains `test`, the project, `--filter`, `--no-incremental`).
- [ ] **Step 2:** Run; expected FAIL.
- [ ] **Step 3: Implement** `mutate.py`.
- [ ] **Step 4:** Run; expected PASS.
- [ ] **Step 5: Commit** `feat(golden-tests): add the mutation check with exact revert`.

---

### Task 6: `SKILL.md`, reference, and skill-file tests

**Files:**
- Create: `SKILL.md`, `references/generated-tests.md`, `tests/test_skill_md.py`

**Interfaces:**
- Consumes: the CLIs of Tasks 3–5, calc-oracle's `scripts/oracle.py --find` and `scripts/check_oracle.py`.

- [ ] **Step 1: Write failing tests** in `tests/test_skill_md.py`, modelled on calc-oracle's: `test_frontmatter` (`name: wsbaser:golden-tests`, description ≤ 1024 chars, mentions `/wsbaser:golden-tests <module>`); `test_every_script_and_reference_named_in_skill_md_exists`; `test_skill_md_names_every_cli_subcommand` (`generate.py`, `findings.py from-log`, `findings.py mark-known`, `mutate.py`); `test_reference_documents_protocol` (contains the three protocol constants, `known.json`, the csproj item text, and the finding entry heading shape).
- [ ] **Step 2:** Run; expected FAIL.
- [ ] **Step 3: Write `SKILL.md`** (`<base>` = skill directory; flow as numbered steps, then Rules):
  1. Resolve the pack with calc-oracle's `oracle.py --module <m> --root <repo root> --find`; stop if none (exit 2), never invent one. 2. `check_oracle.py` must print `OK`. 3. `generate.py <Golden> --out <Golden> --csproj <test csproj>`; fix the csproj item by hand only if the warning appears and tell the user. 4. Run `dotnet test "<test project>" --filter GoldenCaseTests` and save the output to a file. 5. `findings.py from-log <Golden> --log <file>`; read `UNRESOLVED` output first (a mapping problem: fix the oracle mapping question with the user, do not file findings; if no suspect shows at all, check the mapping before trusting the suite, design §8c item 5); then fill each new finding's `Where` by reading the calculation (read-only). 6. Present findings; only when the user accepts one, run `findings.py mark-known <Golden> <id>`, then regenerate and rerun. 7. Mutation: in a clean BE worktree pick one numeric bracket threshold in the module's income-tax file by reading it, `mutate.py --file ... --find ... --replace ... --project ... --golden <Golden>`, report the verdict and `mutation.log`; the check must be `DETECTED` before the tests count as evidence. 8. Report: dotnet counts, mutation verdict, findings with case ids.
  Rules: never change product code (only `mutate.py` edits a product file, temporarily, and restores it); no tickets; nothing environmental asked or stored; keep `FluentAssertions` 7.2.0, `xunit` 2.9.3, `TestVersionValidation.props`; format only files you changed; never run the FE E2E suite; invariant tests (L2) are hand-written once per module, not generated; sequence cases are skipped until session 12; `known` markers are set only by `mark-known` on the user's say-so.
- [ ] **Step 4: Write `references/generated-tests.md`**: the csproj item (`<None Include="Golden\cases\*.json;Golden\known.json" CopyToOutputDirectory="PreserveNewest" />`), `known.json` shape and meaning, the failure-line format with the three constants, the `findings.md` entry, the `mutation.log` fields, and the namespace default.
- [ ] **Step 5:** Run the full suite: `python3 -m unittest discover -s plugins/wsbaser/skills/golden-tests/tests -v`; expected all PASS. Also run calc-oracle's suite to confirm it is untouched: `python3 -m unittest discover -s plugins/wsbaser/skills/calc-oracle/tests`.
- [ ] **Step 6: Commit** `feat(golden-tests): document the skill and its generated-test contract`.

---

## Self-review

- **Spec coverage:** generator (Task 3) with MemberData over case files copied as content, FluentAssertions, rounding, line selectors, known theory (Tasks 2–3); findings (Task 4); mutation with forced rebuild and exact revert and log (Task 5); skill and invocation (Task 6); fixture with two cases, one known (Task 2). Out of scope listed at the top.
- **Names:** `Failure`, `Pack`, `PackError`, `finding_id`, `Mutation`, `run_check` are used with the same signatures across tasks; protocol constants are defined once (Task 1) and injected into the template (Task 3).
- **Proportion:** code bodies are left to the implementer; only contracts, formats and test assertions are fixed here.
