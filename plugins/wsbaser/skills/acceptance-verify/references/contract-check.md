# Request-contract check

## What it checks

Every request a `ui` step sent (the API calls `__av.end()` returned) is compared with the request contract of the module under test: the schema emitted from `7c.Contracts.<Module>`. A wrong field name, a missing required field, a wrong type, an enum sent as a name where the contract wants its number, a missing or unknown query parameter or a non-integer path parameter fails the step with cause `product`, and `failure.where` names the FE Infrastructure service that builds the request. Calls that match no route (auth, lookups, other modules) are listed in `contract.unmatched` and never fail the step.

## Producing the schema

Once per run, before the first phase with `ui` steps:

```
dotnet run --project <skill-dir>/scripts/contract_schema -- --assembly <path to 7c.Contracts.<Module>.dll> --out <workdir>/schema [--probe <dir>] [--routes <overlay.json>] [--module <name>]
```

It writes `<workdir>/schema/<module>.json` (`<module>` is the last dot segment of the assembly name, lowercased, unless `--module` is given) prints `<module>: <n> routes, <n> types, <n> enums, <n> validators -> <file>` and exits 0, or prints `error: <text>` and exits 2. Run it once per module the run touches.

**Where the DLL is.** The FE repo's NuGet package cache: `~/.nuget/packages/7c.contracts.<module>/<version>/lib/net*/7c.Contracts.<Module>.dll` (the version the FE references), or the BE repo's build output: `bin/Debug/net*/7c.Contracts.<Module>.dll`. If the emitter stops with `cannot resolve dependency <name>`, pass `--probe <dir>` with the folder that holds it (repeatable); the assembly's own folder is always probed.

**How routes are found.** Two rules, in this order of authority:

1. An attribute on a public type whose attribute type name ends in `RouteAttribute`, with constructor arguments `(string method, string template)` or `(string template)` plus an optional named `Method`. No method means `*` (any method).
2. `--routes <overlay.json>`: a JSON list of route entries in the schema's own route shape (`method`, `path`, `params`, `query`, `body`, optional `notInBody`). `method` is uppercased (`"post"` is `POST`). An entry replaces a reflected route with the same `method` + `path`, or is added. An overlay `body` that names a type the schema does not hold exits 2.

**How a DTO's properties split** for its route:

- a property whose JSON name equals a template parameter (case-insensitive) is a path param;
- a property with a `FromQueryAttribute` is a query param (the attribute's `Name` overrides the key);
- for `GET` and `DELETE` every other property is a query param too and `body` is `null`;
- otherwise the rest is the body: `body` is the DTO's type key and `notInBody` lists the path and query names, which a body does not carry.

A template parameter with no matching DTO property still appears in `params` (integer for `:int` and `:long` constraints, string otherwise).

**Required** means the C# `required` modifier, an attribute named `RequiredAttribute` or `JsonRequiredAttribute`, or a validator rule `NotNullValidator` / `NotEmptyValidator` on the property. A rule component under `.When(...)` / `.Unless(...)` (FluentValidation 11 sets `HasCondition` or `HasAsyncCondition` on it) does not make the property required. Validators are read by duck typing: a public non-abstract type whose base chain contains a generic `AbstractValidator<T>`, created with its parameterless constructor; an open generic validator (`PagedValidator<T> : AbstractValidator<T>`) is not read. One that cannot be created is skipped with a `warning:` line on stderr.

**Names and enums.** A JSON name is `JsonPropertyNameAttribute`'s argument, else camelCase. `[JsonIgnore]` drops a property only with no `Condition` or `Condition = Always`; `WhenWritingNull` and `WhenWritingDefault` properties stay in the schema, because clients still send them. An enum is `string`-encoded when the enum type (or the property) carries a `JsonConverter` whose argument type name starts with `JsonStringEnumConverter`, else `number`. `[Flags]` gives `flags: true`.

## The schema file

Deterministic: no timestamps or paths, types and enums sorted by key, routes by `(path, method)`, fields in declaration order. Flags that are false are omitted. The checked-in sample is `tests/fixtures/contract/schema/demo.json`:

```json
"routes": [{
  "method": "POST",
  "path": "api/demo/payslips/{employeeId:int}/preview",
  "params": { "employeeId": { "type": "integer" } },
  "query": { "period": { "type": "string", "required": true } },
  "body": "PreviewPayslipRequest",
  "notInBody": ["employeeId", "period"]
}],
"types": { "PreviewPayslipRequest": { "fields": {
  "grossPay": { "type": "number", "required": true },
  "kind": { "type": "enum", "enum": "PayKind", "required": true },
  "lines": { "type": "array", "items": { "type": "ref", "ref": "PayslipLine" } },
  "note": { "type": "string", "nullable": true } } } },
"enums": { "PayKind": { "encoding": "number", "values": { "Regular": 0, "Bonus": 1, "Overtime": 2 } } }
```

Field-spec vocabulary: `type` is one of `string`, `integer`, `number`, `boolean`, `enum`, `array`, `object`, `ref`, `any`; plus `enum` (enum key), `ref` (type key), `items` (field spec of an array), `values` (field spec of a dictionary), `format` (`uuid`, `date`, `date-time`, `byte`), `encoding` (field-level enum override), `required`, `nullable`. Type keys are simple type names, or full names when two emitted types share one.

## Validation rules

Matching is as lenient as ASP.NET Core: field and query names compare case-insensitively, and a URL may carry an origin and a gateway prefix (the template matches its trailing segments). A value `"[redacted]"` is never type-checked. Each violation is `{rule, request, route, at, expected, actual, message}`; `message` is `<METHOD> <path as sent>: <text>`.

| Rule | When | Text |
|---|---|---|
| `unknown-field` | a body field the type does not have | `unknown field "<at>" in <Type>`, plus ` (did you mean "<name>"?)` for a close name |
| `missing-field` | a required field is absent or null | `missing required field "<at>" in <Type>` |
| `wrong-type` | a value of another JSON kind (a numeric string is still a string) | `field "<at>" is <kind>, expected <type>` |
| `enum-as-string` | a JSON body sends the name of a number-encoded enum | `field "<at>" sends enum <Enum> as the name "<v>", expected its number (<n>)` |
| `enum-value` | a number or name that is not a member (skipped for `flags`) | `field "<at>" is <v>, not a value of enum <Enum>` |
| `missing-query` | a required query parameter is absent or empty | `missing required query parameter "<name>"` |
| `unknown-query` | a query parameter the route does not have | `unknown query parameter "<name>"`, plus did-you-mean |
| `path-param-type` | a path parameter that is not an integer where the route says integer | `path parameter "<name>" is "<v>", expected integer` |
| `bad-body` | the request body is text that is not JSON (at `(body)`) | `request body is not JSON` |

Notes. `at` is a JSON path (`lines[0].code`), `?<name>` for a query parameter, `{<name>}` for a path parameter. Query values use `wrong-type` and `enum-value`; the text starts `query parameter "<name>"` instead of `field "<at>"`. In the query a member name of the enum (any case) is accepted, because ASP.NET Core query binding accepts names; a non-member name is `enum-value`. `enum-as-string` applies to JSON bodies only. A body that is JSON but not an object is `wrong-type` at `(body)` (`request body is <kind>, expected <Type>`). An empty `req` on a body route is skipped (`capture.js` stores `""` for FormData and Blob bodies). `capture.js` pretty-prints a JSON body and cuts it at 200000 characters (`MAX`, no marker; `CAPTURE_MAX` in `contract.py`): a body that long which is not JSON was cut, so its body is not checked (its path and query still are) and the request is listed in `contract.uncheckedBodies` (`["<METHOD> <path>"]`, present only when there is one).

## On a step

```
python <skill-dir>/scripts/step.py <workdir> <run-id> <id> --key N --schema <workdir>/schema --fe <FE repo>
```

`--schema` is a file or a directory of `*.json` (default `<workdir>/schema/` when it holds any). `--fe` is the FE repo root, used to find the service. For a `ui` step with calls, `step.py` writes:

- `contractChecked: true` and `contract` (`{schema, checked, unmatched, violations}`, plus `uncheckedBodies` when a body was cut); on a `ui` step only `step.py` sets `contractChecked`, a draft's own value is dropped; a `ui` step with calls and no flag is audited `not-contract-checked`, invalid (see `references/evidence.md`);
- for each violation, a failed check `Request contract: <route> <at>`; the step becomes `fail`, and so does every AC in its `acs` (the check carries no `ac`);
- `cause` `product`, unless the draft says `known`;
- `failure`: `expected` and `actual` of the first violation, `diagnosis` `Request contract: <message>; <message>…`, and `failure.where`: the FE Infrastructure service file and line (`<path relative to FE root>:<line>`) that builds the route. A `where` in the draft's own `failure` wins. Fallbacks: `7c.FrontEnd.Infrastructure (pass --fe to locate the service)` without `--fe`, and `7c.FrontEnd.Infrastructure: no service found for <METHOD> <template>` when `--fe` finds none.

It prints `  contract: <n> checked, <n> violations, <n> unmatched (<schema file>)` one `  contract: <message>` line per violation, and `  contract: body of <METHOD> <path> cut at 200000 chars, not checked` per cut body. With no schema on disk the step keeps its computed status, gets no `contractChecked`, and prints `  needs: schema: no contract schema found; emit it with scripts/contract_schema (references/contract-check.md) and pass --schema`: emit the schema and rerun. An empty `--schema` directory stops with `error: <dir>: no *.json contract schema`, and a schema that fails to load with `error: <text>`. A draft's own `http` list is checked as stored; its bodies are excerpts, so a body cut short there can show up as `bad-body`.

## Checking by hand

```
python <skill-dir>/scripts/contract.py <schema file|dir> <raw.json>
```

`<raw.json>` is a step's raw file (`__av.end()` output), `{"result": …}` around it, or a bare list of calls. It prints one line per violation and `<n> checked, <n> violations, <n> unmatched`. Exit 0: none; 1: violations; 2: unreadable schema or input (`error: <text>` on stderr).

## Planted check

To see the gate work, copy a raw step file, rename one body field (`grossPay` to `grosPay`) and run `step.py` on it. The step fails and the message names the field:

```
POST /api/demo/payslips/42/preview: unknown field "grosPay" in PreviewPayslipRequest (did you mean "grossPay"?)
POST /api/demo/payslips/42/preview: missing required field "grossPay" in PreviewPayslipRequest
```

`tests/fixtures/contract/requests/misspelled-field.json` is such a file.

## Extending to the real assembly

When the first run on a real `7c.Contracts.<Module>` reports `0 routes` or misses endpoints, the routes are not declared the way rule 1 reads them. Either describe them in an overlay (`--routes`), or add a rule to `scripts/contract_schema/RouteReader.cs`. Cover either with a test in `tests/test_contract_schema.py`, using the test assembly under `tests/fixtures/contract/TestContracts`.
