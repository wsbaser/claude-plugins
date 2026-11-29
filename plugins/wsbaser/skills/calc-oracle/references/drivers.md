# Drivers

One driver per source `kind` in `oracle.yaml` (schema: `oracle-yaml.md`). Built today: `http-calculator` and `worked-example`. `workbook`, `reference-model` and the VR variant of `http-calculator` are designed only, below.

## http-calculator (built)

`scripts/http_calculator.py`. Sends `request.method` to `request.url`, `encoding: form-urlencoded`, with the rendered `form` fields. `response: location-query` reads the result from the query string of the 302 `Location` header. Redirects are not followed (the result lives only in that header). Only a 302 whose `Location` holds every mapped output as a number is a result; anything else is an error and is never cached. Fixtures are written atomically (tmp file, then rename), so an interrupted run leaves no partial fixture; a fixture that cannot be read is a row error naming its path.

- **Fixtures.** `Golden/fixtures/<source-id>/<requestHash>.json`, keys `source, method, url, form, requestHash, retrievedAt, status, location` (+ optional `provenance`). `requestHash` = first 16 hex chars of sha256 of the canonical JSON of `{method, url, form}`. The cache is write-once: `drive` finds the fixture by hash and never rewrites it.
- **Politeness.** `request.delaySeconds` (default 1) between live requests; cache hits do not wait.
- **`record` CLI.** `python3 scripts/http_calculator.py record <oracle.yaml> <source-id> '<vars-json>'` renders one request from the vars, fetches it live and writes its fixture, replacing any old one. Use it only to replace a fixture the user agrees is bad; `drive` fetches new inputs itself.
- **Number parsing.** `parse_isk` treats a dot-only number as thousands only when every group after the first has 3 digits and the first group is 1-3 digits without a leading zero: `576.000` reads as 576000, but `0.035` as 0.035 and `1234.500` as 1234.5. The calculator writes `.` as its decimal mark in the Location (`LifeyrisjodurProsenta=0.04`). A fraction such as `1.500` is still read as 1500; mapped outputs are whole numbers, so this is safe today, but take care if you map a fractional output.

Caveats of the RSK driver (the example pack):

- **Pension field.** `LifeyrissjodurHlutfall` takes a fraction with a comma (`0,04`), not a percent. The pack sends `"{{pensionRate}}"` with `request.decimalSeparator: ","`. Sending `4` was read as 400 % and returned zeros.
- **Live recording.** `fixtures/rsk/0c96386cfa8f0940.json` in the test pack was recorded live on 2026-11-29 and reproduces Skattstofn 576000, ReiknudStadgreidsla 186444, GreiddStadgreidsla 113952 and UtborgudLaun 462048.
- **Anti-forgery token.** The live form carries `__RequestVerificationToken`. The POST works without it today. If the site starts enforcing it, `request.preflight` (already in the schema) is the planned hook (see VR).

## worked-example (built)

`scripts/worked_example.py`. No request: each entry of `rows` is a hand-entered case with `key`, `sourceRef`, `retrievedAt`, `vars` (must yield `rateYear`) and `expected` (result path to int). `inputTemplate` and `derived` work as for the calculator.

- RSK 6.01 circulars: extract the text with `pdftotext -layout <file>.pdf -`, then type the example's figures into a row; `sourceRef` names the circular, page and example number.
- Payslips: typed by hand from the document, `sourceRef` naming the payslip. Never from memory.

## Designed, not implemented

### VR (http-calculator, multipart + JSON)

A form that needs a fresh token per request and answers with JSON.

- **Schema keys that already exist:** `request.preflight: {url, fields: [str]}`, `request.encoding: multipart`, `response: json`, `mapping` (output name to result path).
- **The driver would add:** a preflight GET of `preflight.url` that collects the named fields (`__RequestVerificationToken`, `ufprt`) from the page and any cookies, and sends them with the real request; a multipart body encoder (boundary, one part per `form` field); a JSON response reader where `mapping` values are JSON paths into the body; a fixture holding the JSON body instead of `location`. The request hash must exclude the volatile token fields. `check_oracle.py` already accepts these keys; `oracle.py` skips the source as "not implemented" until then.

### Efling workbook

Drives a spreadsheet the union publishes.

- **Schema keys that already exist:** `workbook` (path), `inputs` (cell map), `outputs` (cell map), `mapping`.
- **The driver would add:** a Node helper that loads the workbook (converted once to `workbook.json`) into HyperFormula (Node is available), sets the `inputs` cells from the rendered vars, reads the `outputs` cells and maps them to result paths; a Python wrapper calling it with subprocess; cache entries keyed by input hash and workbook file hash, so a new workbook version re-evaluates; `sourceRef` as sheet and cell. No network, so no politeness delay.

### reference-model (session 12)

Sequence cases produced by a reference implementation.

- **Schema keys that already exist:** `model` (str), `sequences` (path), `mapping`.
- **The driver would add:** a reader for the `sequences` file; one case of `kind: sequence` per entry, where `input` is the ordered series of calculations and `expected` the results of the final step; a runner for the model named by `model`; and `reconcile`/`casefiles` support for sequence ids. Designed in session 12.
