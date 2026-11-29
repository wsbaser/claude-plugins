# Golden case

One JSON file per source holds an array of cases under `Golden/cases/`. Written by `scripts/casefiles.py`, validated by `golden.validate_case`. Keys are written in this order:

| Field | Type | Meaning |
|---|---|---|
| `id` | str | `<source>-<rateYear>#<key>`. Unique across the pack. |
| `source` | str | Source id from `oracle.yaml`; must equal the source part of `id`. |
| `sourceRef` | str, non-empty | Where the value came from: a request URL, workbook sheet and cell, or document reference. |
| `retrievedAt` | str `YYYY-MM-DD` | Real calendar date the value was retrieved. |
| `rateYear` | int 2000-2100 | Rate year the case is valid for (golden rows store it); must equal the year part of `id`. |
| `kind` | `single` or `sequence` | One calculation, or an ordered series of them. |
| `input` | dict | Input to the pure calculation core. |
| `expected` | non-empty dict | Result path to whole-number integer. Booleans and non-integers are rejected. |
| `known` | non-empty str, optional | Marker that the product is known to differ. Set by `wsbaser:golden-tests`; this skill only preserves it (by case id) and never sets or clears it. |
| `decisions` | list of dicts | Notes and reconciliation decisions, see below. Empty list when none. |

No other keys are allowed.

## Id format

`<source>-<rateYear>#<key>`. Split on the first `#`; then split the left part on its last `-`, so a source id may itself contain dashes (`rsk-601-2026#a` is source `rsk-601`).

- Source: `^[a-z][a-z0-9]*(-[a-z0-9]+)*$`
- Rate year: four digits
- Key: `^[A-Za-z0-9][A-Za-z0-9.,_+-]*$`

## Result paths

`^Seg(\.Seg)*$` where `Seg = [A-Z][A-Za-z0-9]*(\[[A-Za-z][A-Za-z0-9]*=[^\]\s]+\])?`. A segment is a capitalised member name with an optional selector `[field=value]` that picks a list element.

Valid: `Totals.Tax`, `Lines[code=100].Amount`. Invalid: `totals.tax`, `Lines[100]`, `Totals..Tax`, empty.

## Rounding

Values are whole numbers. Rounding uses `ROUND_HALF_UP` (half away from zero): 0.5 gives 1, 2.5 gives 3, -0.5 gives -1, 186443.49 gives 186443. Comparison is exact with zero tolerance. `golden.round_krona` implements it.

## Input hash

`golden.input_hash(obj)` is the first 16 hex characters of `sha256` of the compact, sorted-key canonical JSON of `obj`. Decimals are normalised, so `1.0` and `1` hash alike. It names cached fixtures.

## Decisions

Each entry has one of two shapes.

A note on the source or row:

```json
{"note": "Calculator rounds the credit before applying it"}
```

A reconciliation decision, recorded when two sources differ for one input; the tie-breaker's value is kept. Only cases of different sources are reconciled: when one source has several cases with the same input and different values (the input model cannot tell them apart), they keep their own values and `reconciliation.md` lists them under "Input collisions". A duplicate case id within a source fails that source.

```json
{
  "path": "Totals.Tax",
  "kept": {"source": "rsk", "caseId": "rsk-2026#600000-4-100", "value": 113952},
  "others": [{"source": "workbook", "caseId": "workbook-2026#600000-4-100", "value": 113953}],
  "reason": "Tie-breaker source wins",
  "documented": true
}
```

`path` is a result path, `reason` a str, `documented` a bool; `kept` and each of `others` carry exactly `source`, `caseId`, `value`.

## Example

```json
{
  "id": "rsk-2026#600000-4-100",
  "source": "rsk",
  "sourceRef": "https://example.test/calc?laun=600000&pension=4",
  "retrievedAt": "2026-11-29",
  "rateYear": 2026,
  "kind": "single",
  "input": {"laun": 600000, "pension": 4, "creditUsed": 100},
  "expected": {
    "Totals.Tax": 113952,
    "Totals.NetPay": 462048,
    "Lines[code=100].Amount": 24000
  },
  "decisions": []
}
```
