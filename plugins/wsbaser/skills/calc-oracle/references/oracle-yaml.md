# oracle.yaml schema

`<Module>.Tests/Golden/oracle.yaml` declares the sources of truth for one calculation module.
Check it with `python3 scripts/check_oracle.py <oracle.yaml>` (prints `OK: <n> sources` or one
error per line, with paths such as `sources[0].mapping.GreiddStadgreidsla`). Unknown keys at any
level are errors. The file uses the YAML subset of `scripts/miniyaml.py`: `{{...}}` template
strings and result paths containing `[` (such as `Lines[code=100].Amount`) must be quoted;
dotted plain keys such as `Totals.Tax: 113952` are fine.

## Top level

| Key | Rule |
|---|---|
| `module` | non-empty str |
| `pureCore` | mapping `{type: str, method: str}` |
| `inputType` | non-empty str |
| `tieBreaker` | id of a source in `sources` |
| `knownDisagreements` | optional list of `{path: result path, sources: [2+ source ids], reason: non-empty str}` |
| `sources` | non-empty list; ids unique and matching `^[a-z][a-z0-9]*(-[a-z0-9]+)*$` |

## Sources

Common: `id`, `kind`, `title` (str), optional `notes: [str]`. `kind` is one of the four below.

| Kind | Keys |
|---|---|
| `http-calculator` | `request: {method: POST, url: https URL, encoding: form-urlencoded \| multipart, decimalSeparator?: "." \| ",", delaySeconds?: number >= 0 (default 1), preflight?: {url, fields: [str]}}`, `response: location-query \| json`, `inputTemplate` (path relative to the Golden dir), `key` (template string), `form` (mapping field to scalar or template string), at least one of `grid` (non-empty mapping var to non-empty list) / `rows` (list of var mappings), optional `rateYear` (int default), optional `derived` (mapping var to expression), `mapping` (non-empty mapping output name to result path) |
| `worked-example` | `inputTemplate`, optional `derived`, `rows`: non-empty list of `{key, sourceRef, retrievedAt (YYYY-MM-DD), vars (mapping, must yield rateYear), expected (result path to int), inputTemplate?, notes?: [str]}` |
| `workbook` | `workbook` (path), `inputs` (mapping), `outputs` (mapping) and `mapping`; accepted, not driven |
| `reference-model` | `model` (str), `sequences` (path), `mapping`; accepted, not driven (session 12) |

Driven today: `http-calculator` with `form-urlencoded` + `location-query`, and `worked-example`.

Every var row (a grid product row, an explicit row, or the source-level `rateYear`) must yield a
`rateYear`. The check is static: the grid has a `rateYear` key, or every row has one, or the
source has one (a `rateYear` in `derived` also counts).

Result paths are dotted segments starting with a capital letter, an optional selector per segment
(`Totals.Tax`, `Lines[code=100].Amount`). Mapping targets and `expected` keys are result paths.

## Template syntax

A string that is exactly `{{name}}` becomes the typed value of var `name`. A string with embedded
`{{name}}` is text substitution, with numbers formatted plainly. An unknown name is an error.
Templates apply to `inputTemplate` JSON, `key` and `form` values.

## `derived` grammar

Numbers, var names, `+ - * /`, unary `-` and parentheses, evaluated in Decimal in YAML order
(a derived var may use earlier ones). An integral result becomes an int.

## Fixture layout

`Golden/fixtures/<source-id>/<requestHash>.json`, keys in order: `source, method, url, form,
requestHash, retrievedAt, status, location`, plus an optional `provenance`. `requestHash` is the
first 16 hex chars of sha256 of the canonical JSON of `{method, url, form}`, where `form` is the
rendered string form.

## Worked example: the test pack

`tests/fixtures/pack/Golden/oracle.yaml`, with `templates/monthly.json`:

```yaml
module: payroll
pureCore:
  type: _7C.Payroll.Calculation.PayrollCalculator
  method: Calculate
inputType: _7C.Payroll.Calculation.PayrollCalculationInput
tieBreaker: rsk-601
knownDisagreements:
  - path: Totals.Tax
    sources: [rsk-601, rsk]
    reason: circular rounds per bracket; calculator sums then rounds
sources:
  - id: rsk
    kind: http-calculator
    title: RSK withholding calculator
    request:
      method: POST
      url: https://reiknivelarws.rsk.is/StadgreidslaForm
      encoding: form-urlencoded
    response: location-query
    inputTemplate: templates/monthly.json
    key: "{{laun}}-{{pension}}-{{card}}"
    grid:
      rateYear: [2026]
      laun: [600000]
      pension: [4]
      card: [100]
    derived:
      pensionRate: "pension / 100"
      cardShare: "card / 100"
    form:
      LaunGreidast: "1"
      Hjuskaparstada: "1"
      Tekjuar: "{{rateYear}}"
      Launamanudur: "1"
      Laun: "{{laun}}"
      LifeyrissjodurHlutfall: "{{pension}}"
      SereignHlutfall: "0"
      NytingSkattkorts: "{{card}}"
      NytingSkattkortsMaka: "0"
      UppsafnadurPersonuafslattur: "0"
      Orlof: "0"
      Stettarfelag: "0"
      Annad: "0"
      MotframlagLifeyrissjodur: "0"
      OkutaekjastyrkurUtan: "0"
      IdgjaldSlysatryggingSjomanna: "0"
    mapping:
      GreiddStadgreidsla: Totals.Tax
      UtborgudLaun: Totals.NetPay
      Lifeyrissjodur: "Lines[code=100].Amount"
  - id: rsk-601
    kind: worked-example
    title: Worked examples mirroring the RSK calculator
    inputTemplate: templates/monthly.json
    derived:
      pensionRate: "pension / 100"
      cardShare: "card / 100"
    rows:
      - key: 600000-4-100
        sourceRef: "test data mirroring the RSK calculator case"
        retrievedAt: 2026-11-29
        vars: {rateYear: 2026, laun: 600000, pension: 4, card: 100}
        expected:
          Totals.Tax: 113952
          Totals.NetPay: 462048
      - key: 300000-4-100
        sourceRef: "synthetic one-row check of the driver"
        retrievedAt: 2026-11-29
        vars: {rateYear: 2026, laun: 300000, pension: 4, card: 100}
        expected:
          Totals.Tax: 1
  - id: efling
    kind: workbook
    title: Efling payroll workbook
    workbook: workbooks/efling.xlsx
    inputs:
      laun: B2
    outputs:
      tax: C10
    mapping:
      tax: Totals.Tax
```

The form codes other than the four set from vars are placeholders until live values are recorded.
