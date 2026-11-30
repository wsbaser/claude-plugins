# Session 6: request-contract check (plugin half) — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** For every `ui` step, `acceptance-verify` checks each captured request against a JSON schema emitted from a `7c.Contracts.*` assembly; a violation fails the step with cause `product` and `failure.where` at the FE Infrastructure service that built the request, and the step records `contractChecked: true` so `audit.py` can grade it.

**Architecture:** A dependency-free .NET 10 console project (`scripts/contract_schema/`) loads a Contracts assembly by reflection and writes `schema/<module>.json` (routes, request types, enums). A pure-Python module (`scripts/contract.py`) loads the schema, matches a captured call to a route and lists violations; it also finds the FE Infrastructure service for a route. `step.py` runs it for `ui` steps and turns violations into failing checks, `cause`, `failure` and `contract`. No real Contracts assembly is available here, so the emitter is proven on a small test assembly whose emitted schema is the checked-in fixture the validator tests use.

**Tech Stack:** .NET SDK 10 (C#, `net10.0`, no NuGet packages — the build must work offline), Python 3.11 standard library, `unittest`.

**Spec:** `docs/superpowers/specs/2026-11-04-payroll-release-verification-design.md` (§3 "The FE/BE seam", §5 acceptance-verify "Contract check", §5 "Not built" — no separate skill, §8c items 1 and 4, §9 "JSON-schema generator… reflection over the assembly"). Scope and fixed names: `roadmap.md`, "Names later sessions rely on" and "Session 6". This plan covers the plugin half only; the FE repo is used read-only and not at all in this session.

## Global Constraints

- Python tests use standard-library `unittest`; no pytest, no third-party packages. Run from the repo root: `python -m unittest discover -s plugins/wsbaser/skills/acceptance-verify/tests -v`. All 154 existing tests stay green.
- The emitter is `net10.0`, `OutputType Exe`, no `PackageReference` (offline build). It reads attributes by type **name** through `CustomAttributeData`, so it needs no reference to ASP.NET, FluentValidation or the Contracts' own attribute types.
- A violation fails the step with cause `product` and `failure.where` naming the FE Infrastructure service (`<path relative to FE root>:<line>`). Every `ui` step whose calls were checked gets `contractChecked: true`.
- The verification reports and never fixes product code or files tickets. Credentials never enter a schema, a step file or a message: violation messages quote field names and values from bodies `capture.js.txt` already redacted; a value `"[redacted]"` is never type-checked.
- `.NET` build output never enters git: add `bin/` and `obj/` ignores for `plugins/**/` to the repo `.gitignore`.
- Commit messages: `feat(acceptance): <summary>` ending with the `Co-Authored-By:` trailer from the session's attribution reminder. Format only the files you changed.
- Test fixtures for this session live under `plugins/wsbaser/skills/acceptance-verify/tests/fixtures/contract/`.

## Decisions this plan makes (spec §9 leaves them to the builder)

- **Reflection, not a source generator.** Loaded with a collectible `AssemblyLoadContext` whose `Resolving` handler probes the assembly's own folder and every `--probe <dir>`.
- **Where routes come from** (the real Contracts layout is not in this tree; these rules are documented in `references/contract-check.md` and the first real run, session 8, extends them):
  1. An attribute on a public type whose attribute type name ends in `RouteAttribute`, with constructor args `(string method, string template)` or `(string template)` plus an optional named `Method`. No method means `*` (any).
  2. `--routes <overlay.json>`: a JSON list of route entries in the schema's own route shape; an entry replaces a reflected one with the same `method` + `path`. An overlay `body` naming a type not in `types` is an error (exit 2).
- **How a DTO's properties split** for its route: a property whose JSON name equals a template parameter (case-insensitive) is a path param; a property carrying an attribute named `FromQueryAttribute` (named arg `Name` overrides the key) is a query param; for `GET` and `DELETE` every other property is a query param too and `body` is `null`; otherwise the rest is the body, `body` = the DTO's type key, and `notInBody` lists the path and query names.
- **Required:** the C# `required` modifier (`RequiredMemberAttribute`), an attribute named `RequiredAttribute` or `JsonRequiredAttribute`, or a validator rule `NotNullValidator` / `NotEmptyValidator` on the property. **Validators** are read by duck typing: a public non-abstract type whose base chain contains a generic type named ``AbstractValidator`1``, created with its parameterless constructor and enumerated; each item has a string `PropertyName` and an enumerable `Components`, each with `Validator.Name`. This is FluentValidation 11's shape; the test assembly carries a stub with the same shape. A validator that cannot be created is skipped with a `warning:` line on stderr.
- **JSON names:** `JsonPropertyNameAttribute`'s argument, else camelCase (first letter lowered); `JsonIgnoreAttribute` drops the property. **Enum encoding:** `string` when the enum type (or the property, as a field-level `encoding`) carries `JsonConverterAttribute` whose argument type name starts with `JsonStringEnumConverter`; else `number`. `[Flags]` gives `flags: true`.
- **Which types are emitted:** every type that carries a route attribute, every validator's target type, and every type and enum they reference, transitively. Nothing else (so attributes, validators, the FluentValidation stub and unrelated classes stay out).
- **Type keys:** a type's simple name; when two emitted types share a simple name, both are keyed by full name.
- **Matching is lenient where ASP.NET Core is:** body field names and query names compare case-insensitively; a URL may carry an origin and extra leading segments (gateway prefix) — the template matches the trailing segments. Numbers sent as JSON strings are still `wrong-type` (the contract says number; the plan errs on reporting).
- **Unmatched calls** (auth, lookups, other modules) are listed in `contract.unmatched` and never fail the step.
- **Schema location for `step.py`:** `--schema <file|dir>`, else `<workdir>/schema/` when it holds `*.json`. No schema → no check, no `contractChecked`, a `needs: schema` line. **FE root:** `--fe <dir>`; without it `failure.where` is `7c.FrontEnd.Infrastructure (pass --fe to locate the service)`.

## Schema shape (the contract between Tasks 1–4)

`schema/<module>.json`, `<module>` = the assembly name's last dot segment lowercased unless `--module` is given. Deterministic: no timestamps or paths, types and enums sorted by key, routes by `(path, method)`, fields in declaration (`MetadataToken`) order, 2-space indent, `\n` line ends, trailing newline. Flags that are false are omitted.

Field spec: `type` ∈ `string | integer | number | boolean | enum | array | object | ref | any`; with `enum` (enum key), `ref` (type key), `items` (field spec, arrays), `values` (field spec, dictionaries), `format` (`uuid`, `date`, `date-time`, `byte`), `encoding` (field-level enum override), `required`, `nullable`. Mapping: `string`/`char`/`TimeSpan`/`TimeOnly` → string; `Guid` → string+uuid; `DateOnly` → string+date; `DateTime`/`DateTimeOffset` → string+date-time; `byte[]` → string+byte; all integral types → integer; `float`/`double`/`decimal` → number; `bool` → boolean; enums → enum; arrays and `IEnumerable<T>` → array; `IDictionary<string,T>` → object; `object`/`JsonElement`/`JsonNode` → any; a type from the loaded assembly → ref; anything else → any. `Nullable<T>` and nullable reference types (`NullabilityInfoContext`) → `nullable: true`.

The checked-in fixture `tests/fixtures/contract/schema/demo.json` is exactly the emitter's output for the test assembly of Task 1:

```json
{
  "schemaVersion": 1,
  "module": "demo",
  "assembly": "7c.Contracts.Demo",
  "routes": [
    {
      "method": "GET",
      "path": "api/demo/payslips",
      "params": {},
      "query": {
        "period": { "type": "string", "required": true },
        "kind": { "type": "enum", "enum": "PayKind", "nullable": true },
        "page": { "type": "integer" }
      },
      "body": null
    },
    {
      "method": "POST",
      "path": "api/demo/payslips/{employeeId:int}/preview",
      "params": { "employeeId": { "type": "integer" } },
      "query": { "period": { "type": "string", "required": true } },
      "body": "PreviewPayslipRequest",
      "notInBody": ["employeeId", "period"]
    }
  ],
  "types": {
    "ListPayslipsRequest": { "fields": {
      "period": { "type": "string", "required": true },
      "kind": { "type": "enum", "enum": "PayKind", "nullable": true },
      "page": { "type": "integer" } } },
    "PayslipLine": { "fields": {
      "code": { "type": "integer", "required": true },
      "amount": { "type": "number" },
      "refId": { "type": "string", "format": "uuid", "nullable": true } } },
    "PreviewPayslipRequest": { "fields": {
      "employeeId": { "type": "integer" },
      "period": { "type": "string", "required": true },
      "grossPay": { "type": "number", "required": true },
      "kind": { "type": "enum", "enum": "PayKind", "required": true },
      "currency": { "type": "enum", "enum": "Currency" },
      "lines": { "type": "array", "items": { "type": "ref", "ref": "PayslipLine" } },
      "note": { "type": "string", "nullable": true },
      "hours": { "type": "number" },
      "apiToken": { "type": "string", "nullable": true } } }
  },
  "enums": {
    "Currency": { "encoding": "string", "values": { "ISK": 0, "EUR": 1 } },
    "PayKind": { "encoding": "number", "values": { "Regular": 0, "Bonus": 1, "Overtime": 2 } }
  }
}
```

(Write the file with the emitter's real formatting — one key per line — once Task 1 produces it; the content above is what it must hold.)

## Violations (the contract between Tasks 2 and 4)

`check_call` returns a list of dicts `{rule, request, route, at, expected, actual, message}`: `request` = `"<METHOD> <url path as sent>"` (no origin, no query), `route` = `"<METHOD> <template>"`, `at` = JSON path (`lines[0].code`), `?<name>` for query, `{<name>}` for path. `message` = `"<request>: <text>"` with `<text>` exactly:

| rule | text | expected | actual |
|---|---|---|---|
| `unknown-field` | `unknown field "<at>" in <Type>` + ` (did you mean "<name>"?)` when `difflib.get_close_matches(cutoff=0.75)` finds one | `a field of <Type>` | `<at>` |
| `missing-field` | `missing required field "<at>" in <Type>` | `<at> present` | `absent` (or `null`) |
| `wrong-type` | `field "<at>" is <json kind>, expected <type>` | `<type>` | the JSON kind (`string`, `number`, `integer`, `boolean`, `null`, `object`, `array`) |
| `enum-as-string` | `field "<at>" sends enum <Enum> as the name "<v>", expected its number (<n>)` (`(<n>)` dropped when the name is not a member) | `<n>` or `a number of <Enum>` | `"<v>"` |
| `enum-value` | `field "<at>" is <v>, not a value of enum <Enum>` (skipped for `flags`) | `one of <values>` | `<v>` |
| `missing-query` | `missing required query parameter "<name>"` | `?<name>=…` | `absent` |
| `unknown-query` | `unknown query parameter "<name>"` + did-you-mean as above | `a query parameter of <route>` | `<name>` |
| `path-param-type` | `path parameter "<name>" is "<v>", expected integer` | `integer` | `"<v>"` |
| `bad-body` | `request body is not JSON` | `JSON body of <Type>` | first 80 chars |

Query values use the same `wrong-type`, `enum-as-string` and `enum-value` rules with `at` = `?<name>` and the text starting `query parameter "<name>"` instead of `field "<at>"`.

## Review Focus

- A captured URL with an origin (`https://localhost:7001/api/...`) or a gateway prefix (`/gw/api/...`) must still match its route — a miss would silently mark every call `unmatched`. Pinned in Task 2 (`test_absolute_and_prefixed_urls_match`).
- PascalCase or differently-cased field and query names (`GrossPay`, `Period`) bind in ASP.NET Core and must not be reported. Pinned in Task 2 (`test_case_insensitive_names`).
- A secret-named field that capture.js redacted to `"[redacted]"` must not raise `wrong-type`, and no message may carry a credential. Pinned in Task 2 (`test_redacted_value_is_not_type_checked`).
- A ui step with calls but no schema on disk must keep its computed status, get no `contractChecked`, and print `needs: schema` — never pass as checked. Pinned in Task 4 (`test_no_schema_leaves_step_unchecked`).
- A route constant shared by two services, or a prefix that is a substring of a longer route, must pick the service for the exact template, not the first file alphabetically. Pinned in Task 3 (`test_exact_template_beats_prefix`).

---

### Task 1: Contract schema emitter and the test assembly

**Files:**
- Create: `plugins/wsbaser/skills/acceptance-verify/scripts/contract_schema/ContractSchema.csproj`
- Create: `plugins/wsbaser/skills/acceptance-verify/scripts/contract_schema/Program.cs` (CLI, load context, writing)
- Create: `plugins/wsbaser/skills/acceptance-verify/scripts/contract_schema/TypeReader.cs` (types, fields, enums, required, nullability)
- Create: `plugins/wsbaser/skills/acceptance-verify/scripts/contract_schema/RouteReader.cs` (route attributes, param/query/body split, overlay)
- Create: `plugins/wsbaser/skills/acceptance-verify/scripts/contract_schema/ValidatorReader.cs` (duck-typed validators)
- Create: `plugins/wsbaser/skills/acceptance-verify/tests/fixtures/contract/TestContracts/TestContracts.csproj` (`net10.0` class library, `AssemblyName` `7c.Contracts.Demo`, `RootNamespace` `SevenC.Contracts.Demo`)
- Create: `plugins/wsbaser/skills/acceptance-verify/tests/fixtures/contract/TestContracts/Contracts.cs`
- Create: `plugins/wsbaser/skills/acceptance-verify/tests/fixtures/contract/TestContracts/FluentValidationStub.cs`
- Create: `plugins/wsbaser/skills/acceptance-verify/tests/fixtures/contract/schema/demo.json`
- Create: `plugins/wsbaser/skills/acceptance-verify/tests/test_contract_schema.py`
- Modify: `.gitignore` (add `plugins/**/bin/` and `plugins/**/obj/`)

**Interfaces:**
- Produces: CLI `dotnet run --project <skill>/scripts/contract_schema -- --assembly <path.dll> [--probe <dir>]... [--routes <overlay.json>] [--module <name>] [--out <dir>]` (default `--out schema`); writes `<out>/<module>.json`; prints `<module>: <n> routes, <n> types, <n> enums, <n> validators -> <path>`; exit 2 with an `error:` line for a missing assembly, an unresolved dependency (naming it and suggesting `--probe`) or a bad overlay. The schema file shape above. The fixture `tests/fixtures/contract/schema/demo.json`.

The test assembly (`Contracts.cs`), namespace `SevenC.Contracts.Demo`, declares exactly what `demo.json` describes:
- `ContractRouteAttribute(string method, string template)` and `FromQueryAttribute { string? Name }`;
- `enum PayKind { Regular = 0, Bonus = 1, Overtime = 2 }`; `[JsonConverter(typeof(JsonStringEnumConverter))] enum Currency { ISK, EUR }`;
- `[ContractRoute("POST", "api/demo/payslips/{employeeId:int}/preview")] PreviewPayslipRequest` with, in this order: `int EmployeeId`; `[FromQuery] required string Period`; `required decimal GrossPay`; `PayKind Kind`; `Currency Currency`; `List<PayslipLine> Lines`; `string? Note`; `[JsonPropertyName("hours")] double HoursWorked`; `string? ApiToken`; `[JsonIgnore] string Internal`;
- `PayslipLine` with `required int Code`, `decimal Amount`, `Guid? RefId`;
- `[ContractRoute("GET", "api/demo/payslips")] ListPayslipsRequest` with `required string Period`, `PayKind? Kind`, `int Page`;
- `PreviewPayslipValidator : FluentValidation.AbstractValidator<PreviewPayslipRequest>` whose constructor does `RuleFor(x => x.Kind).NotNull()`.

`FluentValidationStub.cs` (namespace `FluentValidation`) is the minimum shape the emitter reads: `AbstractValidator<T> : IEnumerable<Rule>`, `RuleFor(Expression<Func<T, object?>>)` returning a builder whose `NotNull()` / `NotEmpty()` add a `Rule { string PropertyName; IEnumerable<Component> Components }` with `Component.Validator.Name` = `"NotNullValidator"` / `"NotEmptyValidator"`.

- [ ] **Step 1: Write the failing test** `tests/test_contract_schema.py`, class `ContractSchemaEmitter`, decorated `@unittest.skipUnless(shutil.which("dotnet"), "dotnet SDK not installed")`. `setUpClass`: temp dir; `dotnet build tests/fixtures/contract/TestContracts -o <tmp>/asm -v q` and `dotnet build scripts/contract_schema -o <tmp>/emitter -v q` (timeout 600 s each, assert return code 0 with output in the message); helper `emit(*args)` runs `dotnet <tmp>/emitter/ContractSchema.dll --assembly <tmp>/asm/7c.Contracts.Demo.dll --out <out> *args`. Tests:
  - `test_emits_the_checked_in_fixture`: rc 0; `json.loads(<out>/demo.json) == json.loads(fixtures/contract/schema/demo.json)`; also the bytes are identical (determinism and formatting); stdout contains `demo: 2 routes, 3 types, 2 enums, 1 validators`.
  - `test_twice_is_byte_identical`: two runs into two dirs give identical bytes.
  - `test_module_flag_names_the_file`: `--module payroll` writes `<out>/payroll.json` whose `"module"` is `payroll`.
  - `test_overlay_adds_route`: overlay `[{"method":"DELETE","path":"api/demo/payslips/{id:int}","params":{"id":{"type":"integer"}},"query":{},"body":null}]` → that route is in `routes`, sorted after the GET list route.
  - `test_overlay_unknown_body_type_fails`: overlay with `"body": "NoSuchType"` → rc 2, stderr contains `NoSuchType`.
  - `test_missing_assembly_fails`: `--assembly <tmp>/nope.dll` → rc 2, stderr starts with `error:`.
- [ ] **Step 2: Run it, expect failure**
  Run: `python -m unittest discover -s plugins/wsbaser/skills/acceptance-verify/tests -p test_contract_schema.py -v`
  Expected: errors — the emitter project does not exist (build fails in `setUpClass`).
- [ ] **Step 3: Write the test assembly** (`TestContracts.csproj`, `Contracts.cs`, `FluentValidationStub.cs`) as listed above, and confirm `dotnet build tests/fixtures/contract/TestContracts -o <scratch>` succeeds.
- [ ] **Step 4: Implement the emitter** in the four C# files following "Decisions" and "Schema shape". Write JSON with `System.Text.Json`'s `Utf8JsonWriter` (`Indented = true`) and replace `\r\n` with `\n` before writing. `ApiToken` is emitted like any string; the emitter never reads values.
- [ ] **Step 5: Produce the fixture** by running the emitter on the test assembly with `--out plugins/wsbaser/skills/acceptance-verify/tests/fixtures/contract/schema`, then read `demo.json` and check it holds exactly the content in "Schema shape" (fix the emitter, not the fixture, on any difference).
- [ ] **Step 6: Run the tests, expect PASS**, plus the full suite (154 + 6 pass).
- [ ] **Step 7: Commit**
```bash
git add .gitignore plugins/wsbaser/skills/acceptance-verify/scripts/contract_schema plugins/wsbaser/skills/acceptance-verify/tests/fixtures/contract/TestContracts plugins/wsbaser/skills/acceptance-verify/tests/fixtures/contract/schema plugins/wsbaser/skills/acceptance-verify/tests/test_contract_schema.py
git commit -m "feat(acceptance): emit request-contract schema from a Contracts assembly"
```
Check `git status` shows no `bin/` or `obj/` before committing.

---

### Task 2: Request validation against the schema (`contract.py`)

**Files:**
- Create: `plugins/wsbaser/skills/acceptance-verify/scripts/contract.py`
- Create: `plugins/wsbaser/skills/acceptance-verify/tests/fixtures/contract/requests/valid.json`
- Create: `plugins/wsbaser/skills/acceptance-verify/tests/fixtures/contract/requests/misspelled-field.json`
- Create: `plugins/wsbaser/skills/acceptance-verify/tests/fixtures/contract/requests/enum-as-string.json`
- Create: `plugins/wsbaser/skills/acceptance-verify/tests/fixtures/contract/requests/missing-query.json`
- Create: `plugins/wsbaser/skills/acceptance-verify/tests/test_contract.py`

**Interfaces:**
- Consumes: the schema shape and `demo.json` (Task 1).
- Produces, in `scripts/contract.py`:
  - `load_schema(path: str | Path) -> list[dict]` — a file, or a directory's `*.json` sorted by name; each item is one module schema with `"_file"` set to the file name. Raises `ValueError` naming the file on bad JSON or a `schemaVersion` other than 1.
  - `match_route(schemas: list[dict], method: str, url: str) -> tuple[dict, dict, dict] | None` — `(schema, route, path_params)`; path params URL-decoded.
  - `check_call(schemas: list[dict], call: dict) -> list[dict] | None` — `None` when no route matches; else the violation list (table "Violations"). `call` is a captured call: `{method, url, req, …}`, `req` a JSON string, `""` or a dict.
  - `check_calls(schemas: list[dict], calls: list[dict]) -> dict` — `{"schema": "<comma-joined _file names>", "checked": <matched count>, "unmatched": ["<METHOD> <path>"…], "violations": [...]}`.
  - CLI: `python contract.py <schema file|dir> <calls.json>` (a list of calls, or `__av.end()` output with `calls`, or `{"result": …}`) prints one line per violation (`message`) and `<checked> checked, <n> violations, <n> unmatched`; exit 1 when there are violations, 0 otherwise.

The four request fixtures are `__av.end()` outputs for step `2.1` of `fixtures/three-layer/run-data.json`: `{"id": "2.1", "started": "2026-11-01T15:20:00Z", "ms": 4200, "checks": [{"what": "Gross on screen", "expected": "600000", "actual": "600000", "ok": true, "how": "DOM text"}], "actions": [{"do": "click", "target": "button \"Preview\""}], "calls": [...]}`. `valid.json` calls:
1. `POST https://localhost:7001/api/demo/payslips/42/preview?period=2026-11`, `req` = `{"grossPay": 600000, "kind": 1, "currency": "ISK", "lines": [{"code": 100, "amount": 600000}], "note": null, "hours": 173.33, "apiToken": "[redacted]"}` (as capture.js stores it: a 2-space-indented JSON string), status 200, `res` `"{}"`;
2. `GET /api/demo/payslips?period=2026-11&kind=1&page=1`, `req` `""`, status 200, `res` `"[]"`;
3. `GET /api/lookups/companies`, `req` `""`, status 200, `res` `"[]"`.

The other three are `valid.json` with one change each: `misspelled-field.json` renames `grossPay` to `grosPay` in call 1; `enum-as-string.json` sends `"kind": "Bonus"` in call 1; `missing-query.json` drops `?period=2026-11` from call 1.

- [ ] **Step 1: Write the failing tests** in `tests/test_contract.py` (`schemas = load_schema(FIXTURES / "contract" / "schema" / "demo.json")`, `calls(name)` reads a request fixture's `calls`):
  - `test_valid_fixture_has_no_violations`: `check_calls` → `checked == 2`, `violations == []`, `unmatched == ["GET /api/lookups/companies"]`.
  - `test_misspelled_field`: violations have rules `["unknown-field", "missing-field"]` (that order: unknown before missing); the first `at == "grosPay"` and `message == 'POST /api/demo/payslips/42/preview: unknown field "grosPay" in PreviewPayslipRequest (did you mean "grossPay"?)'`; the second `at == "grossPay"`.
  - `test_enum_as_string`: one violation, `rule == "enum-as-string"`, `at == "kind"`, `expected == "1"`, `actual == '"Bonus"'`, message ends `sends enum PayKind as the name "Bonus", expected its number (1)`.
  - `test_missing_query`: one violation, `rule == "missing-query"`, `at == "?period"`, message ends `missing required query parameter "period"`.
  - `test_wrong_type_nested_path`: call 1 with `lines[0].code = "100"` → `wrong-type`, `at == "lines[0].code"`, message ends `field "lines[0].code" is string, expected integer`.
  - `test_float_for_integer_and_null_value_type`: `lines[0].code = 100.5` → `wrong-type`; `lines[0].amount = null` → `wrong-type` (`is null, expected number`); `note = null` → no violation.
  - `test_required_null_is_missing`: `grossPay: null` → `missing-field` with `actual == "null"`.
  - `test_enum_value_out_of_range`: `kind: 7` → `enum-value`; `currency: "GBP"` → `enum-value`; `currency: "isk"` and `currency: 0` → no violation (string-encoded enums accept any-case names and numbers).
  - `test_query_enum_as_string_and_unknown_query`: call 2 with `kind=Bonus` → `enum-as-string` at `?kind`; with `perod=2026-11` instead of `period` → `unknown-query` (did you mean `"period"`) and `missing-query`.
  - `test_path_param_type`: `POST /api/demo/payslips/abc/preview?period=2026-11` → `path-param-type` at `{employeeId}`.
  - `test_bad_body`: `req = "not json"` on call 1 → `bad-body`; `req = ""` on call 2 (GET) → no violation.
  - `test_absolute_and_prefixed_urls_match` (Review Focus): `https://host:7001/api/demo/payslips?period=x` and `/gw/api/demo/payslips?period=x` both match the GET route; `/api/demo/payslipsX` does not; `DELETE /api/demo/payslips` does not.
  - `test_case_insensitive_names` (Review Focus): body `GrossPay` instead of `grossPay`, query `Period=2026-11` → no violations.
  - `test_redacted_value_is_not_type_checked` (Review Focus): call 1 with `"hours": "[redacted]"` → no violation; no message in any test contains `[redacted]` replaced by another value.
  - `test_query_value_url_decoded`: `period=2026%2D11` → no violation; `page=1%2E5` → `wrong-type` at `?page`.
  - `test_load_schema_dir_and_errors`: a temp dir with `demo.json` and a copy as `other.json` loads two schemas; a file with `"schemaVersion": 2` raises `ValueError` mentioning the file name.
  - `test_cli_exit_codes`: `run_script("contract.py", demo.json, valid.json)` → rc 0, stdout ends `2 checked, 0 violations, 1 unmatched`; with `misspelled-field.json` → rc 1 and stdout contains `"grosPay"`.
- [ ] **Step 2: Run, expect failure**
  Run: `python -m unittest discover -s plugins/wsbaser/skills/acceptance-verify/tests -p test_contract.py -v`
  Expected: `ModuleNotFoundError: No module named 'contract'`.
- [ ] **Step 3: Write the four request fixtures** as specified.
- [ ] **Step 4: Implement `scripts/contract.py`** per "Decisions" and "Violations". Route matching: split the URL path (`urllib.parse.urlsplit`, strip leading `/`), compare the template's segments against the path's trailing segments; `{name}`, `{name:constraint}` and `{name?}` match one segment (a `:int` constraint or a param spec of type `integer` requires `^-?\d+$`, else `path-param-type`); route method `*` matches any; among several matches pick the most literal segments. Body walk: for `ref` look up `types[ref].fields`, report unknown fields before missing ones, ignore `notInBody` names at the top level, never type-check the exact string `"[redacted]"`. Query: `parse_qs(keep_blank_values=True)`; a field spec of type `array` checks every value, any other spec checks the last one.
- [ ] **Step 5: Run the tests, expect PASS**, plus the full suite.
- [ ] **Step 6: Commit**
```bash
git add plugins/wsbaser/skills/acceptance-verify/scripts/contract.py plugins/wsbaser/skills/acceptance-verify/tests/fixtures/contract/requests plugins/wsbaser/skills/acceptance-verify/tests/test_contract.py
git commit -m "feat(acceptance): validate captured requests against the contract schema"
```

---

### Task 3: Find the FE Infrastructure service for a route

**Files:**
- Modify: `plugins/wsbaser/skills/acceptance-verify/scripts/contract.py`
- Create: `plugins/wsbaser/skills/acceptance-verify/tests/fixtures/contract/fe/src/7c.FrontEnd.Infrastructure/Routes/DemoRoutes.cs`
- Create: `plugins/wsbaser/skills/acceptance-verify/tests/fixtures/contract/fe/src/7c.FrontEnd.Infrastructure/Services/PayslipService.cs`
- Create: `plugins/wsbaser/skills/acceptance-verify/tests/fixtures/contract/fe/src/7c.FrontEnd.Infrastructure/Services/PayslipListService.cs`
- Create: `plugins/wsbaser/skills/acceptance-verify/tests/fixtures/contract/fe/src/7c.FrontEnd.Web/Pages/Decoy.cs`
- Modify: `plugins/wsbaser/skills/acceptance-verify/tests/test_contract.py`

**Interfaces:**
- Consumes: route dicts from `match_route` (Task 2).
- Produces: `find_service(fe_root: str | Path, route: dict) -> str | None` — `"<posix path relative to fe_root>:<1-based line>"` or `None`.

Algorithm: scan `*.cs` under every directory named `7c.FrontEnd.Infrastructure` below `fe_root` (skip `bin`, `obj`), files sorted by relative path. For each string literal (`"…"`, `$"…"`, `@"…"`) normalise: strip a leading `/`, replace every `{…}` with `{}`, lower-case. Normalise the template the same way. A literal equal to the template scores 2; a literal starting with the template's static prefix (text before the first `{`, at least one `/` long) scores 1. Take the highest score, first in file/line order. If that file's name ends in `Service.cs`, return its location. Else, if the line declares `const string <Name> =`, return the first line in an Infrastructure `*Service.cs` file that contains `<Name>` as a whole word; no such use → the constant's own location. No literal → `None`.

Fixtures: `DemoRoutes.cs` declares `public const string Payslips = "api/demo/payslips";` and `public const string PreviewPayslip = "api/demo/payslips/{0}/preview";`. `PayslipService.cs` uses `DemoRoutes.PreviewPayslip` in its preview method (and `DemoRoutes.Payslips` nowhere). `PayslipListService.cs` uses `DemoRoutes.Payslips`. `Decoy.cs` (outside Infrastructure) holds the literal `"api/demo/payslips/{employeeId}/preview"` and must never be returned.

- [ ] **Step 1: Write the failing tests** in `test_contract.py`, class `FindService` (`FE = FIXTURES / "contract" / "fe"`, routes taken from `demo.json`):
  - `test_preview_route_names_the_service_using_the_constant`: result matches `^src/7c\.FrontEnd\.Infrastructure/Services/PayslipService\.cs:\d+$` and that line of the file contains `PreviewPayslip`.
  - `test_exact_template_beats_prefix` (Review Focus): the GET `api/demo/payslips` route → `PayslipListService.cs:<line>` whose line contains `Payslips` (the preview literal shares its prefix and must not win).
  - `test_literal_outside_infrastructure_is_ignored`: a temp FE root holding only a copy of `Decoy.cs` → `None`.
  - `test_unknown_route_is_none`: a route `{"method": "GET", "path": "api/other/x"}` → `None`.
- [ ] **Step 2: Run, expect failure** (`AttributeError`/`ImportError` on `find_service`).
- [ ] **Step 3: Write the FE fixture files and implement `find_service`.**
- [ ] **Step 4: Run the tests, expect PASS**, plus the full suite.
- [ ] **Step 5: Commit**
```bash
git add plugins/wsbaser/skills/acceptance-verify/scripts/contract.py plugins/wsbaser/skills/acceptance-verify/tests/fixtures/contract/fe plugins/wsbaser/skills/acceptance-verify/tests/test_contract.py
git commit -m "feat(acceptance): locate the FE Infrastructure service behind a route"
```

---

### Task 4: Contract check in `step.py` for `ui` steps

**Files:**
- Modify: `plugins/wsbaser/skills/acceptance-verify/scripts/step.py` (usage docstring, flags, the check after `calls` are gathered, printed lines)
- Create: `plugins/wsbaser/skills/acceptance-verify/tests/test_step_contract.py`

**Interfaces:**
- Consumes: `load_schema`, `check_calls`, `find_service` (Tasks 2–3).
- Produces: `step.py <workdir> <run-id> <step-id> … [--schema <file|dir>] [--fe <dir>]`. For a `ui` step with at least one call (raw `calls` plus draft `calls`; a draft's own `http` list when it has one — its `req` strings are the excerpt, used as is) and a schema found, the step file gets:
  - `contractChecked: true` and `contract: {schema, checked, unmatched, violations}` (from `check_calls`);
  - per violation, an appended check `{"what": "Request contract: <route> <at>", "expected": <expected>, "actual": <actual>, "ok": false, "how": "scripts/contract.py against <schema>"}` (`route`, `at`, `expected`, `actual` from the violation; `<schema>` = `contract.schema`);
  - when there are violations: `status: "fail"` (whatever the checks or draft said), `cause: "product"` unless the draft's cause is `known`, and `failure` = the draft's `failure` merged over `{"expected": <first.expected>, "actual": <first.actual>, "diagnosis": "Request contract: " + "; ".join(messages), "where": <where>}` — the draft's keys win except `where`, which is set only when the draft has none. `<where>` = `find_service(--fe, route of the first violation)`, else `7c.FrontEnd.Infrastructure: no service found for <route>` when `--fe` was given, else `7c.FrontEnd.Infrastructure (pass --fe to locate the service)`.
  - printed: `  contract: <checked> checked, <n> violations, <n> unmatched (<schema>)` and one `  contract: <message>` line per violation.
  - `api` and `sql` steps are never checked (no `contract`, no `contractChecked` from step.py). A draft's own `contractChecked` still passes through as today.
  - A `ui` step with calls and no schema: no `contract`, status as computed, line `  needs: schema: no contract schema found; emit it with scripts/contract_schema (references/contract-check.md) and pass --schema`.
  - A schema that fails to load: exit with `error: <ValueError text>`.

- [ ] **Step 1: Write the failing tests** `tests/test_step_contract.py`, class `StepContract`. `setUp`: temp workdir with `fixtures/three-layer/run-data.json` and `results/run.json` `{"id": "r-1", "finished": "2026-11-01T15:30:00Z"}`; helper `step(fixture, *args)` copies `fixtures/contract/requests/<fixture>.json` to `results/raw/2.1.json`, runs `step.py <wd> r-1 2.1 --schema <demo.json> --fe <fixtures/contract/fe> *args`, returns `(rc, out, err, step file)`.
  - `test_valid_request_passes_and_is_marked_checked`: rc 0; `status == "pass"`; `contractChecked is True`; `contract["checked"] == 2`, `contract["violations"] == []`, `contract["unmatched"] == ["GET /api/lookups/companies"]`; `"cause" not in step`; stdout has `contract: 2 checked, 0 violations, 1 unmatched`.
  - `test_misspelled_field_fails_with_field_and_service`: `status == "fail"`, `cause == "product"`, `contractChecked is True`; `failure["where"]` matches `^src/7c\.FrontEnd\.Infrastructure/Services/PayslipService\.cs:\d+$`; `"grosPay"` in `failure["diagnosis"]` and in stdout; a check with `ok` false and `what` starting `Request contract: POST api/demo/payslips/{employeeId:int}/preview` exists; the original passing check is kept.
  - `test_enum_as_string_fails`: `status == "fail"`, `contract["violations"][0]["rule"] == "enum-as-string"`.
  - `test_missing_query_fails`: `status == "fail"`, `contract["violations"][0]["at"] == "?period"`.
  - `test_planted_field_rename_names_the_field` (roadmap "Planted check"): copy `valid.json`, rename `hours` to `hoursWorked` in call 1's `req` in the copy, run step.py on it → `status == "fail"` and stdout contains `unknown field "hoursWorked" in PreviewPayslipRequest`.
  - `test_known_cause_and_draft_where_are_kept`: draft `{"cause": "known", "failure": {"where": "Handwritten.cs:1"}}` with `misspelled-field` → `cause == "known"`, `failure["where"] == "Handwritten.cs:1"`.
  - `test_without_fe_where_says_how_to_locate`: run without `--fe` → `failure["where"] == "7c.FrontEnd.Infrastructure (pass --fe to locate the service)"`.
  - `test_schema_from_workdir`: copy `demo.json` to `<wd>/schema/demo.json`, run without `--schema` → `contractChecked is True`.
  - `test_no_schema_leaves_step_unchecked` (Review Focus): no `--schema`, no `<wd>/schema` → `status == "pass"`, `"contractChecked" not in step`, `"contract" not in step`, stdout contains `needs: schema`.
  - `test_api_step_is_not_checked`: raw `misspelled-field.json` saved as `results/raw/1.1.json`, run step `1.1` with `--schema` → `status == "pass"`, no `contract`, no `contractChecked`.
  - `test_audit_grades_checked_ui_step_valid`: after `test_valid_request_passes…`'s run, `run_script("audit.py", wd)` → stdout contains `2.1 [ui]:` and not `not-contract-checked`.
  - `test_finish_finding_carries_where`: misspelled run, a draft with `summary`, then `finish.py <wd>` (no `rca.json`; `results/run.json` as in `test_audit_finish.py`'s `setUp`, `{"id": "r-1", "finished": "2026-11-01T15:30:00Z"}`) → rc 0 and `results/findings.json` has one entry whose `where` matches the PayslipService path.
- [ ] **Step 2: Run, expect failure**
  Run: `python -m unittest discover -s plugins/wsbaser/skills/acceptance-verify/tests -p test_step_contract.py -v`
  Expected: failures (`contractChecked` missing; unknown flag ignored).
- [ ] **Step 3: Implement** in `step.py`: parse `--schema` / `--fe` with the existing `opt()`; run the check after `r["http"]` and the draft fields are set and before the status-dependent `needs:` lines; update the module docstring's usage line and add a `contract` bullet to "Fills in by itself".
- [ ] **Step 4: Run the tests, expect PASS**, plus the full suite (existing `test_step_layers.py` and `test_audit_finish.py` unchanged and green).
- [ ] **Step 5: Commit**
```bash
git add plugins/wsbaser/skills/acceptance-verify/scripts/step.py plugins/wsbaser/skills/acceptance-verify/tests/test_step_contract.py
git commit -m "feat(acceptance): contract-check ui step requests in step.py"
```

---

### Task 5: Document the contract check

**Files:**
- Create: `plugins/wsbaser/skills/acceptance-verify/references/contract-check.md`
- Modify: `plugins/wsbaser/skills/acceptance-verify/SKILL.md` (set-up before the first phase with `ui` steps; "Each step, five moves" move 5)
- Modify: `plugins/wsbaser/skills/acceptance-verify/references/results.md` (step field `contract`; `contractChecked` written by `step.py`)
- Modify: `plugins/wsbaser/skills/acceptance-verify/references/evidence.md` ("Evidence audit" row `not-contract-checked`: invalid, because `scripts/contract_schema` ships with the skill; `AV_CONTRACT_ENFORCED=1` stays documented)
- Modify: `plugins/wsbaser/skills/acceptance-verify/tests/test_skill_docs.py`

**Interfaces:**
- Consumes: the CLI of Task 1, `contract.py` CLI and rules of Task 2, `find_service` of Task 3, `step.py` flags and fields of Task 4.

`references/contract-check.md` sections, in order: **What it checks** (one paragraph: every request a `ui` step sent, against the schema emitted from `7c.Contracts.<Module>`; unmatched calls are listed, never failed); **Producing the schema** (the exact command `dotnet run --project <skill-dir>/scripts/contract_schema -- --assembly <path to 7c.Contracts.<Module>.dll> --out <workdir>/schema [--probe <dir>] [--routes <overlay.json>] [--module <name>]`; where to find the DLL: the FE repo's NuGet package cache `~/.nuget/packages/7c.contracts.<module>/<version>/lib/net*/` or the BE repo's `bin/Debug/net*/` build output; once per run, before the first phase with `ui` steps; how routes are found — the two rules and the overlay — and the split of path/query/body; the required rules; enum encoding); **The schema file** (the field-spec vocabulary, a short excerpt of `demo.json`); **Validation rules** (the "Violations" table: rule, when, message text); **On a step** (`--schema`, `--fe`, what `step.py` writes: `contractChecked`, `contract`, the failing checks, `cause: product`, `failure.where` and its two fallback texts; the `needs: schema` line); **Checking by hand** (`python <skill-dir>/scripts/contract.py <schema> <raw.json>` and its exit codes); **Planted check** (rename one body field in a copy of a raw step file and rerun `step.py`: the failure message names the field — show the misspelled-field message from Task 2 verbatim); **Extending to the real assembly** (when routes come out empty: add an overlay or a rule in `RouteReader.cs`; tests in `tests/test_contract_schema.py`).

- [ ] **Step 1: Write the failing test** in `test_skill_docs.py`, `test_contract_check_docs`: `references/contract-check.md` contains `dotnet run --project`, `--assembly`, `--out <workdir>/schema`, `--routes`, `--probe`, every rule code (`unknown-field`, `missing-field`, `wrong-type`, `enum-as-string`, `enum-value`, `missing-query`, `unknown-query`, `path-param-type`, `bad-body`), `failure.where`, `contractChecked`, `cause` `product`, `needs: schema`; `SKILL.md` contains `references/contract-check.md`, `--schema` and `--fe`; `references/results.md` contains `"contract"`.
- [ ] **Step 2: Run it, expect failure**
  Run: `python -m unittest discover -s plugins/wsbaser/skills/acceptance-verify/tests -p test_skill_docs.py -v`
- [ ] **Step 3: Write `references/contract-check.md` and the SKILL.md / results.md / evidence.md edits.** SKILL.md stays short: one set-up bullet ("Emit the contract schema once per run before the first phase with `ui` steps: `references/contract-check.md`; it needs the run-time location of the Contracts DLL and of the FE repo") and, in move 5, `step.py … --key N --schema <workdir>/schema --fe <FE repo>` with one sentence on what a violation does.
- [ ] **Step 4: Run the full suite, expect PASS.** Also run `dotnet build plugins/wsbaser/skills/acceptance-verify/scripts/contract_schema -o <scratch>` once more and the documented `dotnet run --project … -- --assembly <scratch test assembly> --out <scratch>` command verbatim, to prove the documented invocation works.
- [ ] **Step 5: Commit**
```bash
git add plugins/wsbaser/skills/acceptance-verify/references plugins/wsbaser/skills/acceptance-verify/SKILL.md plugins/wsbaser/skills/acceptance-verify/tests/test_skill_docs.py
git commit -m "feat(acceptance): document the request-contract check"
```

Session report (after Task 5): how the schema is produced (command, route rules, required rules), the validation rules table, the failure message shape (`<METHOD> <path>: <text>` and the step's `failure`), and that the gate passes: `test_misspelled_field_fails_with_field_and_service` and `test_valid_request_passes_and_is_marked_checked`.
