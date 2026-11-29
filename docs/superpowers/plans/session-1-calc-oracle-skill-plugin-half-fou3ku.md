# Session 1: `calc-oracle` skill (plugin half) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build the generic skill `wsbaser:calc-oracle` in `plugins/wsbaser/skills/calc-oracle/`. It reads a module's `Golden/oracle.yaml`, drives the `http-calculator` and `worked-example` sources, reconciles disagreements against the tie-breaker, and writes `Golden/cases/<source>-<year>.json` and `Golden/reconciliation.md`. Every raw response is cached by request hash and dated.

**Architecture:** Small stdlib-only Python modules under `scripts/`, one responsibility each: YAML-subset loader, Decimal-safe JSON, golden-case model, schema checker, variable expansion, two drivers, reconciliation, case-file writer and report, and an orchestrator CLI. Nothing Icelandic is in code. RSK form field names, the mapping and the tie-breaker are data in `oracle.yaml`, and tests use a payroll-shaped test pack under `tests/fixtures/pack/`. Tests are `unittest` over recorded fixtures and make no outbound network calls. The redirect test uses a loopback `http.server`.

**Tech Stack:** Python 3.11 standard library only (`unittest`, `decimal`, `urllib`, `http.server`, `ast`, `hashlib`, `itertools`). PyYAML is **not installed**, so `oracle.yaml` is read by our own subset loader.

**Spec:** `docs/superpowers/specs/2026-11-04-payroll-release-verification-design.md`: §2, §3 "One harness, one data pack per module", §5 `calc-oracle`, §7, §8, §8a, §8c items 1 and 6. **Brief:** `roadmap.md`, sections "Names later sessions rely on" and "Session 1".

**Out of scope (report it, do not attempt):** the BE data pack (`Payroll Module/7C.Payroll.Tests/Golden/`: the real `oracle.yaml`, cases, fixtures, reconciliation.md). That repo is not in this environment. The FE source notes (`oracle-sources-official.md` and siblings) are absent too. Also out of scope: the VR, Efling (`workbook`) and `reference-model` drivers. They are designed in references and accepted by the schema, and the orchestrator reports them as `skipped: not implemented`. `reference-model` is session 12.

## Global Constraints

- Skill name `wsbaser:calc-oracle`, folder `plugins/wsbaser/skills/calc-oracle/`, invoked as `/wsbaser:calc-oracle <module>`; it asks for nothing environmental.
- Pack layout (fixed by roadmap): `<Module>.Tests/Golden/oracle.yaml`, `Golden/cases/*.json`, `Golden/fixtures/` (raw responses, dated), `Golden/reconciliation.md`.
- Golden case fields, exactly: `id` (`<source>-<rateYear>#<key>`, e.g. `rsk-2026#600000-4-100`), `source`, `sourceRef`, `retrievedAt`, `rateYear`, `kind` (`single` | `sequence`), `input`, `expected` (result paths → whole-krónur integers, e.g. `Totals.Tax`, `Totals.NetPay`, `EmployerCosts.Total`, `Lines[code=100].Amount`), `known` (optional), `decisions`.
- Source kinds: `http-calculator` | `workbook` | `worked-example` | `reference-model`.
- One request per case, cached in `fixtures/` by input hash with the retrieval date; never re-fetch an unchanged input (§7).
- Where two sources differ for one input: keep the tie-breaker's value, record both and the reason in the case's `decisions` and in `reconciliation.md`.
- Golden rows store the rate year (§7).
- Rounding to whole krónur is `ROUND_HALF_UP` (half away from zero), exact, zero tolerance (§8a).
- Tests: stdlib `unittest` only, no network, run with `python3 -m unittest discover -s plugins/wsbaser/skills/calc-oracle/tests -v`.
- Harness is generic (§3, §8a): no payroll or Icelandic names in `scripts/`. They appear only in test fixtures and references as examples.
- Commits: `feat(calc-oracle): <summary>`, ending with `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`. Never fix product code, never file tickets.

## Review Focus

- **`urllib` follows the 302 by default** and the `Location` query string (the whole result) is lost. `fetch_location` must not follow redirects. Pinned by `test_fetch_location_does_not_follow_redirect` (Task 5, loopback server).
- **A failed response must not be cached.** A 200 error page, a 500 or a missing `Location` must not be written as a fixture, or the cache is poisoned forever ("never re-fetch"). Pinned by `test_non_302_is_an_error_and_not_cached` (Task 5).
- **A failing or offline source must not wipe its cases or the `known` markers** that session 2 sets. Pinned by `test_source_with_errors_keeps_its_old_files` and `test_known_is_preserved_by_id` (Task 8).
- **Re-run with unchanged inputs:** zero requests and byte-identical case files (January refresh, §7). Pinned by `test_second_run_fetches_nothing_and_changes_no_case_file` (Task 9).
- **Icelandic number formats** in the Location (`186.444`, `4,5`, `186.444,50`) parsed as the wrong magnitude. Pinned by `test_parse_isk_formats` (Task 5).

## File Structure

```
plugins/wsbaser/skills/calc-oracle/
  SKILL.md                         Task 10
  references/oracle-yaml.md        Task 3   schema of oracle.yaml
  references/golden-case.md        Task 2   case fields and decisions shape
  references/drivers.md            Task 10  how each kind is driven; VR/Efling designs
  scripts/miniyaml.py              Task 1   YAML-subset loader
  scripts/jsonio.py                Task 1   Decimal-safe canonical JSON
  scripts/golden.py                Task 2   case ids, result paths, rounding, validation, hashes
  scripts/check_oracle.py          Task 3   oracle.yaml schema checker (CLI)
  scripts/expand.py                Task 4   var rows, derived vars, template rendering
  scripts/http_calculator.py       Task 5   http-calculator driver + fixture cache (+ record CLI)
  scripts/worked_example.py        Task 6   worked-example driver
  scripts/reconcile.py             Task 7   cross-source reconciliation
  scripts/casefiles.py             Task 8   write cases/*.json, preserve known
  scripts/report.py                Task 8   reconciliation.md
  scripts/oracle.py                Task 9   orchestrator CLI, pack discovery
  tests/test_<module>.py           one per script
  tests/fixtures/pack/Golden/      test pack: oracle.yaml, templates/monthly.json, fixtures/rsk/<hash>.json
plugins/wsbaser/README.md          Task 10  one command row
```

Every test file starts like the existing skills' tests:
`HERE = pathlib.Path(__file__).parent; sys.path.insert(0, str(HERE.parent / "scripts"))`.

---

### Task 1: YAML subset loader and Decimal-safe JSON

**Files:**
- Create: `plugins/wsbaser/skills/calc-oracle/scripts/miniyaml.py`, `scripts/jsonio.py`
- Test: `tests/test_miniyaml.py`, `tests/test_jsonio.py`

**Interfaces:**
- Produces: `miniyaml.load(text: str) -> object`, `miniyaml.load_file(path) -> object`, `class YamlError(ValueError)` carrying `.line: int` (1-based), with the message prefixed `line N: `.
- Produces: `jsonio.dumps(obj) -> str` (indent 2, `ensure_ascii=False`, insertion key order, trailing `\n`; `Decimal` written as a plain JSON number via `format(d.normalize(), "f")`, and integral Decimals as ints), `jsonio.canonical(obj) -> str` (compact, `sort_keys`, the same number rule; used for hashing), `jsonio.loads(text) -> object` (`parse_float=Decimal`), `jsonio.load_file(path)`, `jsonio.write_file(path, obj)` (writes `dumps`, UTF-8, `\n` newlines).

Supported subset: block mappings and block sequences by indentation (spaces only), `- key: value` items, plain/single/double-quoted scalars, flow sequences `[a, b]` and flow mappings `{a: 1, b: x}` of scalars on one line, `#` comments outside quotes, blank lines. Scalars: `-?\d+` → int; `-?\d+\.\d+` → `Decimal`; `true`/`false` → bool; `null`/`~`/empty → None; anything else → str. Dates such as `2026-01-12` stay str. Rejected with `YamlError`: tabs in indentation, `|`, `>`, anchors `&`/aliases `*`, tags `!`, duplicate keys, multi-document `---`, bad indentation.

- [ ] **Step 1: Write the failing tests**

```python
class MiniYaml(unittest.TestCase):
    def test_nested_mapping_sequence_and_scalars(self):
        doc = load("module: payroll\npureCore:\n  type: A.B\n  method: Calculate\nsources:\n  - id: rsk\n    grid:\n      laun: [300000, 600000]\n      rate: 0.0435\n    rows:\n      - {laun: 1, ok: true}\n")
        self.assertEqual(doc["pureCore"], {"type": "A.B", "method": "Calculate"})
        self.assertEqual(doc["sources"][0]["grid"]["laun"], [300000, 600000])
        self.assertEqual(doc["sources"][0]["grid"]["rate"], Decimal("0.0435"))
        self.assertEqual(doc["sources"][0]["rows"][0], {"laun": 1, "ok": True})
    def test_quotes_comments_dates_and_nulls(self):
        doc = load('a: "x # y"  # c\nb: \'{{laun}}-{{pension}}\'\nd: 2026-01-12\ne:\nf: ~\n')
        self.assertEqual(doc, {"a": "x # y", "b": "{{laun}}-{{pension}}", "d": "2026-01-12", "e": None, "f": None})
    def test_rejects_unsupported_with_line_number(self):
        for text, line in (("a: |\n  x\n", 1), ("a: 1\nb: &x 2\n", 2), ("a:\n\tb: 1\n", 2), ("a: 1\na: 2\n", 2)):
            with self.assertRaises(YamlError) as cm: load(text)
            self.assertEqual(cm.exception.line, line, text)
```

```python
class JsonIo(unittest.TestCase):
    def test_decimal_round_trip_without_float(self):
        self.assertEqual(dumps({"r": Decimal("0.0435"), "n": Decimal("576000.00")}), '{\n  "r": 0.0435,\n  "n": 576000\n}\n')
        self.assertEqual(loads('{"r": 0.0435}')["r"], Decimal("0.0435"))
    def test_canonical_is_key_order_independent(self):
        self.assertEqual(canonical({"b": 1, "a": Decimal("2.50")}), canonical({"a": Decimal("2.5"), "b": 1}))
```

- [ ] **Step 2: Run to verify they fail**
Run: `python3 -m unittest discover -s plugins/wsbaser/skills/calc-oracle/tests -v`
Expected: FAIL / ERROR `ModuleNotFoundError: No module named 'miniyaml'`.

- [ ] **Step 3: Implement `miniyaml.py` and `jsonio.py`** to the interfaces above. Write the loader as a line-based recursive-descent parser over (indent, content) pairs.

- [ ] **Step 4: Run the tests**. Expected: all PASS.

- [ ] **Step 5: Commit**
```bash
git add plugins/wsbaser/skills/calc-oracle/scripts/miniyaml.py plugins/wsbaser/skills/calc-oracle/scripts/jsonio.py plugins/wsbaser/skills/calc-oracle/tests/test_miniyaml.py plugins/wsbaser/skills/calc-oracle/tests/test_jsonio.py
git commit -m "feat(calc-oracle): yaml subset loader and decimal-safe json"
```

---

### Task 2: Golden case model and its reference

**Files:**
- Create: `scripts/golden.py`, `references/golden-case.md`
- Test: `tests/test_golden.py`

**Interfaces:**
- Consumes: `jsonio.canonical`.
- Produces:
  - `CASE_FIELDS = ("id","source","sourceRef","retrievedAt","rateYear","kind","input","expected","known","decisions")`, the key order used when writing.
  - `case_id(source: str, rate_year: int, key: str) -> str` returns `f"{source}-{rate_year}#{key}"`. `parse_case_id(id: str) -> tuple[str, int, str]` raises `ValueError` on a bad id. It splits on the first `#` and then on the last `-` of the left part.
  - `SOURCE_ID_RE = r"^[a-z][a-z0-9]*(-[a-z0-9]+)*$"`, `KEY_RE = r"^[A-Za-z0-9][A-Za-z0-9.,_+-]*$"`.
  - `is_result_path(p: str) -> bool` against `^Seg(\.Seg)*$`, where `Seg = [A-Z][A-Za-z0-9]*(\[[A-Za-z][A-Za-z0-9]*=[^\]\s]+\])?`. True for `Totals.Tax` and `Lines[code=100].Amount`; false for `totals.tax`, `Lines[100]`, `Totals..Tax`, `""`.
  - `round_krona(v: Decimal | int) -> int` with `ROUND_HALF_UP`.
  - `input_hash(obj) -> str` returns the first 16 hex chars of `sha256(canonical(obj))`.
  - `validate_case(case: dict) -> list[str]`: errors prefixed with the case id. Rules: exactly the `CASE_FIELDS` keys, with `known` optional and nothing else; `id` parses, and its source and year equal `source` and `rateYear`; `sourceRef` is a non-empty str; `retrievedAt` matches `YYYY-MM-DD` and is a real date; `rateYear` is an int in 2000–2100 (not bool); `kind` is in {`single`,`sequence`}; `input` is a dict; `expected` is a non-empty dict of result path → int (not bool); `known` is a non-empty str when present; `decisions` is a list of dicts.
- `decisions` entries are one of two shapes, documented in `golden-case.md`: `{"note": str}` (a source or row note), or a reconciliation decision `{"path", "kept": {"source","caseId","value"}, "others": [{"source","caseId","value"}], "reason": str, "documented": bool}`.

- [ ] **Step 1: Write the failing tests:** `test_case_id_round_trip` (`case_id("rsk",2026,"600000-4-100") == "rsk-2026#600000-4-100"`, and `parse_case_id` of it returns `("rsk",2026,"600000-4-100")`; also `parse_case_id("rsk-601-2026#a") == ("rsk-601",2026,"a")`; and `ValueError` for `"rsk#a"` and `"rsk-26x#a"`); `test_result_paths` (the true and false lists above); `test_round_krona_half_up` (`Decimal("0.5")→1`, `Decimal("1.5")→2`, `Decimal("2.5")→3`, `Decimal("-0.5")→-1`, `Decimal("186443.49")→186443`); `test_valid_case_has_no_errors` (a full case using the `rsk-2026#600000-4-100` values from Task 5); `test_validate_case_reports_each_rule` (one mutation per rule, asserting that some error mentions the field name); `test_input_hash_stable` (equal for `{"a":Decimal("1.0")}` and `{"a":1}`, 16 hex chars).
- [ ] **Step 2: Run to verify they fail.** Run the discover command. Expected: ERROR `No module named 'golden'`.
- [ ] **Step 3: Implement `golden.py`**, and write `references/golden-case.md`: every field with type and meaning, the id format and its regexes, the result-path grammar, the rounding rule, both `decisions` shapes, the fact that `known` is set by `wsbaser:golden-tests` and preserved by this skill, and a complete example case.
- [ ] **Step 4: Run the tests.** Expected: PASS.
- [ ] **Step 5: Commit** `feat(calc-oracle): golden case model` (stage `golden.py`, `test_golden.py`, `golden-case.md`).

---

### Task 3: `oracle.yaml` schema, checker and test pack

**Files:**
- Create: `scripts/check_oracle.py`, `references/oracle-yaml.md`, `tests/fixtures/pack/Golden/oracle.yaml`, `tests/fixtures/pack/Golden/templates/monthly.json`
- Test: `tests/test_check_oracle.py`

**Interfaces:**
- Consumes: `miniyaml.load_file`, `golden.is_result_path`, `golden.SOURCE_ID_RE`, `golden.KEY_RE`.
- Produces: `check(oracle: dict, golden_dir: Path | None = None) -> list[str]` (when `golden_dir` is given, it also checks that every `inputTemplate` file exists and is JSON); `IMPLEMENTED = {("http-calculator","form-urlencoded","location-query"), ("worked-example",None,None)}` and `is_implemented(source: dict) -> bool`. The CLI `python3 check_oracle.py <oracle.yaml>` prints `OK: <n> sources` and exits 0, or prints one error per line and exits 1. A `YamlError` prints `oracle.yaml line N: …` and exits 1.

Schema (write it into `oracle-yaml.md` with the test pack as the worked example):

| Key | Rule |
|---|---|
| `module` | non-empty str |
| `pureCore` | mapping `{type: str, method: str}` |
| `inputType` | non-empty str |
| `tieBreaker` | id of a source in `sources` |
| `knownDisagreements` | optional list of `{path: result path, sources: [2+ source ids], reason: non-empty str}` |
| `sources` | non-empty list; ids unique and matching `SOURCE_ID_RE` |
| source common | `id`, `kind`, `title` (str), optional `notes: [str]` |
| `http-calculator` | `request: {method: POST, url: https URL, encoding: form-urlencoded \| multipart, decimalSeparator?: "." \| ",", delaySeconds?: number ≥ 0 (default 1), preflight?: {url, fields: [str]}}`, `response: location-query \| json`, `inputTemplate` (path relative to the Golden dir), `key` (template string), `form` (mapping field → scalar or template string), at least one of `grid` (mapping var → non-empty list) / `rows` (list of var mappings), optional `rateYear` (int default), optional `derived` (mapping var → expression), `mapping` (non-empty mapping output name → result path) |
| `worked-example` | `inputTemplate`, optional `derived`, `rows`: non-empty list of `{key, sourceRef, retrievedAt (YYYY-MM-DD), vars (mapping, must yield rateYear), expected (result path → int), inputTemplate?, notes?: [str]}` |
| `workbook` | `workbook` (path), `inputs` (mapping), `outputs` (mapping) and `mapping`; accepted, not driven |
| `reference-model` | `model` (str), `sequences` (path), `mapping`; accepted, not driven (session 12) |

Unknown keys at any level are errors, which catches typos. Every var row (a grid product row, an explicit row, or the source-level `rateYear`) must yield a `rateYear`. The check is static: the grid has a `rateYear` key, or every row has one, or the source has one.

Test pack `tests/fixtures/pack/Golden/oracle.yaml`: module `payroll`; pureCore `_7C.Payroll.Calculation.PayrollCalculator` / `Calculate`; inputType `_7C.Payroll.Calculation.PayrollCalculationInput`; tieBreaker `rsk-601`; one knownDisagreement (`Totals.Tax`, `[rsk-601, rsk]`, "circular rounds per bracket; calculator sums then rounds"). Source `rsk`: http-calculator, url `https://reiknivelarws.rsk.is/StadgreidslaForm`, form-urlencoded, location-query, key `"{{laun}}-{{pension}}-{{card}}"`, grid `{rateYear: [2026], laun: [600000], pension: [4], card: [100]}`, derived `{pensionRate: "pension / 100", cardShare: "card / 100"}`. Its form carries all sixteen fields named in the roadmap (`LaunGreidast, Hjuskaparstada, Tekjuar, Launamanudur, Laun, LifeyrissjodurHlutfall, SereignHlutfall, NytingSkattkorts, NytingSkattkortsMaka, UppsafnadurPersonuafslattur, Orlof, Stettarfelag, Annad, MotframlagLifeyrissjodur, OkutaekjastyrkurUtan, IdgjaldSlysatryggingSjomanna`), with `Tekjuar: "{{rateYear}}"`, `Laun: "{{laun}}"`, `LifeyrissjodurHlutfall: "{{pension}}"`, `NytingSkattkorts: "{{card}}"`. Placeholder codes for the rest go in until Task 5 Step 1 replaces them with the live form's values. Its mapping is `{GreiddStadgreidsla: Totals.Tax, UtborgudLaun: Totals.NetPay, Lifeyrissjodur: "Lines[code=100].Amount"}`. Source `rsk-601`: worked-example with one row: key `600000-4-100`, `sourceRef: "test data mirroring the RSK calculator case"`, `retrievedAt: 2026-11-29`, vars `{rateYear: 2026, laun: 600000, pension: 4, card: 100}`, and expected `{Totals.Tax: 113952, Totals.NetPay: 462048}`. Add a second row `300000-4-100` with `Totals.Tax: 1` as a one-row synthetic check of the driver. Its `sourceRef` says it is synthetic. Source `efling`: kind `workbook`, minimal valid keys. `templates/monthly.json` is a small payroll-shaped object, e.g. `{"RateYear": "{{rateYear}}", "Card": {"Share": "{{cardShare}}"}, "Pension": {"Rate": "{{pensionRate}}"}, "Lines": [{"Code": 100, "Amount": "{{laun}}"}]}`.

- [ ] **Step 1: Write the failing tests:** `test_pack_oracle_is_valid` (`check(load_file(pack), pack_dir) == []`); `test_each_rule_reports` (subTests, one mutation each: tieBreaker not a source, duplicate source id, bad source id `RSK`, unknown kind, unknown key `mapings`, mapping target `totals.tax`, http url `http://…`, worked row `retrievedAt: 2026-13-01`, worked expected value `"113952"` (a str), no rateYear anywhere, knownDisagreement naming an unknown source, missing inputTemplate file when `golden_dir` is given). Each asserts that some error contains the offending path, e.g. `sources[0].mapping.GreiddStadgreidsla`. Also `test_is_implemented` (rsk → True, efling → False, an http source with `encoding: multipart` → False) and `test_cli_exit_codes` (`subprocess.run([sys.executable, check_oracle.py, pack])` returns 0 with `OK: 3 sources`, and a broken temp copy returns 1).
- [ ] **Step 2: Run to verify they fail.** Expected: ERROR `No module named 'check_oracle'`.
- [ ] **Step 3: Implement `check_oracle.py`**, write the test pack files and `references/oracle-yaml.md` (the table above, the template syntax from Task 4, the `derived` grammar, the fixture layout from Task 5, and the full test pack as the example).
- [ ] **Step 4: Run the tests.** Expected: PASS.
- [ ] **Step 5: Commit** `feat(calc-oracle): oracle.yaml schema and checker`.

---

### Task 4: Variable rows, derived variables and template rendering

**Files:**
- Create: `scripts/expand.py`
- Test: `tests/test_expand.py`

**Interfaces:**
- Produces:
  - `var_rows(source: dict) -> list[dict]`: the cartesian product of `grid` (keys in YAML order, values in list order) followed by the explicit `rows`. Each row gets the source-level `rateYear` when it lacks one, then `derived` is applied. Duplicate rows (equal dicts) are kept once.
  - `apply_derived(vars: dict, derived: dict) -> dict`: evaluates each expression in YAML order, so later expressions may use earlier ones. The grammar is numbers, var names, `+ - * /`, unary `-` and parentheses, parsed with `ast` and evaluated in `Decimal`. An integral result becomes an int. Any other node raises `TemplateError`.
  - `render(template, vars: dict)`: recursive over dict and list. A str that is exactly `{{name}}` becomes the typed value. A str with embedded `{{name}}` gets text substitution, with numbers formatted plainly (`format(normalize, "f")`). An unknown name raises `TemplateError("unknown variable 'x'")`.
  - `render_form(form: dict, vars: dict, decimal_separator: str = ".") -> dict[str, str]`: renders to strings and swaps `.` for the separator in numeric values.
  - `class TemplateError(ValueError)`.

- [ ] **Step 1: Write the failing tests:** `test_grid_product_order` (grid `{a:[1,2], b:[3]}` + rows `[{a:9,b:9}]` gives `[{a:1,b:3},{a:2,b:3},{a:9,b:9}]`); `test_source_rate_year_and_derived` (`rateYear: 2026`, derived `{pensionRate: "pension / 100"}` on `pension: 4` gives `pensionRate == Decimal("0.04")`, `rateYear == 2026`); `test_derived_rejects_calls` (`"__import__('os')"` and `"a ** 2"` raise `TemplateError`); `test_render_typed_and_embedded` (`render({"x":"{{laun}}","k":"{{laun}}-{{pension}}"}, {"laun":600000,"pension":4}) == {"x":600000,"k":"600000-4"}`); `test_render_unknown_var`; `test_render_form_strings_and_separator` (`render_form({"R":"{{r}}","L":"{{l}}"}, {"r":Decimal("0.5"),"l":600000}, ",") == {"R":"0,5","L":"600000"}`).
- [ ] **Step 2: Run to verify they fail.**
- [ ] **Step 3: Implement `expand.py`.**
- [ ] **Step 4: Run the tests.** Expected: PASS.
- [ ] **Step 5: Commit** `feat(calc-oracle): variable rows and templates`.

---

### Task 5: `http-calculator` driver, fixture cache and the RSK Laun=600000 fixture

**Files:**
- Create: `scripts/http_calculator.py`, `tests/fixtures/pack/Golden/fixtures/rsk/<requestHash>.json`, `tests/fixtures/rsk-location-600000-4-100.txt` (the raw Location string)
- Modify: `tests/fixtures/pack/Golden/oracle.yaml` (the form codes from the live form)
- Test: `tests/test_http_calculator.py`

**Interfaces:**
- Consumes: `expand.var_rows`, `expand.render`, `expand.render_form`, `golden.case_id`, `golden.round_krona`, `golden.validate_case`, `jsonio.*`.
- Produces:
  - `parse_isk(s: str) -> Decimal`. Strip spaces, NBSP and a trailing `kr`/`kr.`. If both `.` and `,` occur, `.` is thousands and `,` is decimal. With only `,`, it is decimal. With only `.`, it is thousands when every group after the first is exactly 3 digits, otherwise decimal. Raise `ValueError` on empty or non-numeric input.
  - `parse_location(location: str) -> dict[str, Decimal | str]`: the query after `?` via `urllib.parse.parse_qsl(keep_blank_values=True)`. Values that `parse_isk` accepts become Decimal, the rest stay str.
  - `request_hash(method: str, url: str, form: dict[str,str]) -> str`: `golden.input_hash({"method","url","form"})`.
  - `fetch_location(url: str, form: dict[str,str], timeout: float = 30) -> tuple[int, str | None]`: POST form-urlencoded with an opener whose `HTTPRedirectHandler.redirect_request` returns `None`. Catch `HTTPError` and return `(e.code, e.headers.get("Location"))`. The User-Agent is the generic `calc-oracle/1`.
  - `fixture_path(golden_dir: Path, source_id: str, rhash: str) -> Path` is `golden_dir/"fixtures"/source_id/f"{rhash}.json"`. The fixture JSON keys, in order: `source, method, url, form, requestHash, retrievedAt, status, location`. An optional `provenance` (str) is allowed.
  - `@dataclass DriveResult: cases: list[dict]; fetched: int = 0; cached: int = 0; errors: list[str] = field(default_factory=list); status: str = "driven"`.
  - `drive(source: dict, golden_dir: Path, today: str, *, fetch=fetch_location, offline: bool = False, sleep=time.sleep) -> DriveResult`. For each var row: render the form, hash it, and use the cache if the fixture exists (no fetch). Otherwise, when offline, record the error `"<key>: cache miss <hash> (offline)"`. Otherwise fetch, sleeping `delaySeconds` between live requests but not before the first. Only `status == 302` with a Location is written as a fixture, with `retrievedAt = today`. Anything else is the error `"<key>: HTTP <status>, no result (not cached)"`. Parse the Location, then map each `mapping` output to `round_krona(value)`. A missing or non-numeric mapped output is a row error. The case is `{id: case_id(id, rateYear, render(key)), source: id, sourceRef: f"{url} fixtures/{id}/{hash}.json", retrievedAt: fixture's, rateYear, kind: "single", input: render(inputTemplate JSON, vars), expected, decisions: [{"note": n} for n in source.notes]}`. It must pass `validate_case`, or the row becomes an error. Raises nothing for row-level problems.
  - CLI: `python3 http_calculator.py record <oracle.yaml> <source-id> '<vars-json>'` drives exactly that one var row (with `derived` applied) against the live calculator, writes the fixture into the oracle's Golden dir, and prints the fixture path and the parsed Location.

- [ ] **Step 1: Record the fixture (one live request, once).** Read the field codes for monthly pay, single, 100 % card and no spouse from the live form page (`curl -s https://reiknivelarws.rsk.is/StadgreidslaForm`, or the site root if that 404s on GET). Write them into the test pack `form`. Implement just enough of `http_calculator.py` for `record` (helpers plus CLI). Then run `python3 plugins/wsbaser/skills/calc-oracle/scripts/http_calculator.py record plugins/wsbaser/skills/calc-oracle/tests/fixtures/pack/Golden/oracle.yaml rsk '{"rateYear":2026,"laun":600000,"pension":4,"card":100}'`. Copy the Location into `tests/fixtures/rsk-location-600000-4-100.txt`.
  **Fallback** (network down, form unreadable, or live values ≠ Skattstofn 576000 / ReiknudStadgreidsla 186444 / GreiddStadgreidsla 113952 / UtborgudLaun 462048): write the fixture by hand with `"provenance": "transcribed from roadmap.md Session 1 (2026 circular values); live recording unavailable or different on <date>"` and `location: "/Stadgreidsla?Skattstofn=576000&ReiknudStadgreidsla=186444&GreiddStadgreidsla=113952&UtborgudLaun=462048&Lifeyrissjodur=24000&Personuafslattur=72492"`. Keep any differing live recording as `tests/fixtures/rsk-location-600000-4-100.live.txt`, and put the difference in the session report. Never edit the pinned values to match.
- [ ] **Step 2: Write the failing tests**

```python
PINNED = {"Skattstofn": 576000, "ReiknudStadgreidsla": 186444, "GreiddStadgreidsla": 113952, "UtborgudLaun": 462048}

def test_rsk_600000_4pct_card100_parses_to_circular_values(self):
    values = parse_location((FIX / "rsk-location-600000-4-100.txt").read_text().strip())
    for name, want in PINNED.items():
        self.assertEqual(round_krona(values[name]), want, name)

def test_drive_uses_cache_and_never_fetches(self):
    def boom(*a, **k): raise AssertionError("fetched")
    r = drive(rsk_source(), PACK, "2026-12-01", fetch=boom)
    self.assertEqual((r.fetched, r.cached, r.errors), (0, 1, []))
    c = r.cases[0]
    self.assertEqual(c["id"], "rsk-2026#600000-4-100")
    self.assertEqual(c["expected"]["Totals.Tax"], 113952)
    self.assertEqual(c["expected"]["Totals.NetPay"], 462048)
    self.assertEqual(c["retrievedAt"], fixture["retrievedAt"])   # not "2026-12-01"
    self.assertEqual(validate_case(c), [])
```

Also: `test_parse_isk_formats` (`"576000"→576000`, `"576.000"→576000`, `"186.444,50"→Decimal("186444.50")`, `"4,5"→Decimal("4.5")`, `"0.0435"→Decimal("0.0435")`, `"-1.234"→-1234`, `"1 234 kr."→1234`, and `ValueError` for `""` and `"abc"`); `test_miss_fetches_once_writes_dated_fixture_and_sleeps_between` (temp copy of the pack with the fixture removed and a grid of two `laun` values; the fake fetch returns `(302, location)`; asserts fetched 2, both fixture files exist with `retrievedAt == "2026-12-01"`, `sleep` called exactly once with `delaySeconds`, and a second `drive` fetches 0); `test_non_302_is_an_error_and_not_cached` (fake fetch returns `(200, None)` and then `(500, None)`; errors name the key; no fixture file is written); `test_offline_miss_is_an_error`; `test_missing_mapped_output_is_a_row_error`; `test_fetch_location_does_not_follow_redirect` (a loopback `http.server` on port 0 whose `do_POST` returns 302 with `Location: /r?Laun=1` and records the body; asserts `(302, "/r?Laun=1")`, that the body has `Laun=600000`, and that the server never saw a GET to `/r`).
- [ ] **Step 3: Run to verify the new tests fail.** Expected: FAIL / ERROR on `drive` and `parse_isk`.
- [ ] **Step 4: Implement the rest of `http_calculator.py`.** Sources whose `is_implemented` is False are not this function's concern (Task 9 skips them).
- [ ] **Step 5: Run the tests.** Expected: PASS.
- [ ] **Step 6: Commit** `feat(calc-oracle): http-calculator driver with dated fixture cache` (include the fixture files and the oracle.yaml form update).

---

### Task 6: `worked-example` driver

**Files:**
- Create: `scripts/worked_example.py`
- Test: `tests/test_worked_example.py`

**Interfaces:**
- Consumes: `expand.apply_derived`, `expand.render`, `golden.*`, `http_calculator.DriveResult` (reused as the common result type).
- Produces: `drive(source: dict, golden_dir: Path) -> DriveResult`. One case per row: `id = case_id(source.id, vars.rateYear, row.key)`, `sourceRef`/`retrievedAt` from the row, `input = render(row.inputTemplate or source.inputTemplate, apply_derived(vars, source.derived))`, `expected` = the row's expected as ints, `decisions = [{"note": n} for n in source.notes + row.notes]`, `kind: "single"`. A row that fails `validate_case` or rendering is an error naming its key. `fetched` and `cached` stay 0.

- [ ] **Step 1: Write the failing tests:** `test_pack_rows_become_cases` (ids `rsk-601-2026#600000-4-100` and `rsk-601-2026#300000-4-100`; the first has expected `{Totals.Tax: 113952, Totals.NetPay: 462048}`, `retrievedAt "2026-11-29"`, and an input equal to the http driver's input for the same vars, compared through `input_hash`); `test_row_notes_go_to_decisions`; `test_row_with_unknown_var_is_an_error_not_a_crash`.
- [ ] **Step 2: Run to verify they fail.**
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run the tests.** Expected: PASS.
- [ ] **Step 5: Commit** `feat(calc-oracle): worked-example driver`.

---

### Task 7: Reconciliation against the tie-breaker

**Files:**
- Create: `scripts/reconcile.py`
- Test: `tests/test_reconcile.py`

**Interfaces:**
- Consumes: `golden.input_hash`.
- Produces: `reconcile(cases: list[dict], oracle: dict) -> tuple[list[dict], list[dict]]`. It returns the cases (copies, same order) and the decisions list. The algorithm:
  1. Group cases by `(rateYear, input_hash(input))`.
  2. In every group, for every result path present in ≥ 2 cases whose values are not all equal, pick the winner. The winner is the tie-breaker's case if one in the group has the path. Otherwise it is the case whose source comes first in `oracle.sources` order, and on equal source the smallest id.
  3. Every case in the group that has the path gets `expected[path] = winner value`, plus the decision appended to its `decisions`: `{"path", "kept": {source, caseId, value}, "others": [{source, caseId, value} for each case whose original value differed], "reason", "documented"}`.
  4. `reason` and `documented=True` come from the first `knownDisagreements` entry with the same path whose `sources` contain both the winner's source and every other source involved. Otherwise the reason is `"tie-breaker <id>"` (or `"source order: <id> listed first"`), with `documented=False`.
  5. The returned decisions list holds one entry per (group, path), each also carrying `"caseIds": [...]`.
- Equal values produce no decision. Paths present in only one case are untouched.

- [ ] **Step 1: Write the failing tests:** `test_tie_breaker_value_wins_and_both_recorded` (an rsk case with Tax 113953 and an rsk-601 case with Tax 113952 for the same input; both end up with 113952; each case has one decision with kept `rsk-601`=113952 and others `rsk`=113953; documented True with the pack's reason); `test_undocumented_disagreement_is_flagged` (NetPay differs: documented False, reason `"tie-breaker rsk-601"`); `test_no_tie_breaker_uses_source_order`; `test_agreement_and_different_inputs_make_no_decision`; `test_input_is_not_mutated` (the originals are unchanged).
- [ ] **Step 2: Run to verify they fail.**
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run the tests.** Expected: PASS.
- [ ] **Step 5: Commit** `feat(calc-oracle): reconcile sources against the tie-breaker`.

---

### Task 8: Case files and the reconciliation report

**Files:**
- Create: `scripts/casefiles.py`, `scripts/report.py`
- Test: `tests/test_casefiles.py`, `tests/test_report.py`

**Interfaces:**
- Consumes: `golden.CASE_FIELDS`, `golden.validate_case`, `golden.parse_case_id`, `jsonio.*`, `DriveResult`.
- Produces:
  - `write_case_files(golden_dir: Path, cases: list[dict], rewrite_sources: set[str]) -> WriteReport`, with `@dataclass WriteReport: written: list[Path]; deleted: list[Path]; removed_known: list[tuple[str, str]]; invalid: list[str]`.
    - Only sources in `rewrite_sources` are touched. Task 9 passes the driven sources with zero errors, so a source with errors keeps its old files untouched.
    - For each touched source, read the existing `cases/<source>-*.json` files, collect `known` by id, and copy `known` onto the new case with the same id.
    - Write one file per `(source, rateYear)`: the cases sorted by id, fields in `CASE_FIELDS` order, `expected` keys sorted, written with `jsonio.write_file`.
    - Delete the touched source's files for years that no longer have cases. Report every dropped id that had `known` in `removed_known`.
    - Cases failing `validate_case` are not written. Their errors go to `invalid`.
  - `render_reconciliation(oracle: dict, results: dict[str, DriveResult], decisions: list[dict], write: WriteReport, today: str) -> str`. Markdown with these parts:
    - title `# Reconciliation — <module>`
    - a line with the date, the tie-breaker and the pureCore
    - `## Sources` table `Source | Kind | Status | Cases | Fetched | Cached | Errors`, with status `driven`, `skipped: not implemented` or `failed`
    - `## Decisions` table `Cases | Path | Kept | Others | Reason`
    - `## Undocumented disagreements` (decisions with `documented` False, headed "check the driver before trusting these (design §8c item 6)", or "None.")
    - `## Errors`
    - `## Removed cases that had a known finding`
    - `## Fixtures` (per source, the retrieval date range of its cases)
    - Empty sections say `None.`

- [ ] **Step 1: Write the failing tests:** `test_writes_one_sorted_file_per_source_year` (file `cases/rsk-2026.json` is a JSON array; its bytes equal `jsonio.dumps` of the sorted cases); `test_known_is_preserved_by_id` (the existing file has `known: "F-3"` on `rsk-2026#600000-4-100`; after rewrite the case still has it, and the key order puts `known` before `decisions`); `test_source_with_errors_keeps_its_old_files` (rsk not in `rewrite_sources`: the file is byte-identical and its mtime unchanged); `test_dropped_known_case_is_reported`; `test_invalid_case_is_not_written`; `test_report_sections` (the rendered text contains each heading, one Decisions row naming `Totals.Tax`, the efling row with `skipped: not implemented`, and `None.` under Errors when there are none).
- [ ] **Step 2: Run to verify they fail.**
- [ ] **Step 3: Implement both modules.**
- [ ] **Step 4: Run the tests.** Expected: PASS.
- [ ] **Step 5: Commit** `feat(calc-oracle): case files and reconciliation report`.

---

### Task 9: Orchestrator CLI and pack discovery

**Files:**
- Create: `scripts/oracle.py`
- Test: `tests/test_oracle.py`

**Interfaces:**
- Consumes: every module above.
- Produces:
  - `find_pack(root: Path, module: str) -> Path`: the `Golden` dir of the single `**/*.Tests/Golden/oracle.yaml` under `root` whose `module` equals `module` case-insensitively. It skips `.git`, `bin`, `obj` and `node_modules`. None found raises `LookupError` listing the modules seen. More than one raises `LookupError` listing the paths.
  - `run(golden_dir: Path, today: str, *, offline=False, only: set[str] | None = None, fetch=fetch_location, sleep=time.sleep) -> int`. It does the following in order:
    1. Load the oracle and run `check(oracle, golden_dir)`. On errors, print them and return 2.
    2. Drive each source, or only those in `only`. Non-implemented sources get `DriveResult([], status="skipped: not implemented")`, and a source with errors gets `status="failed"`.
    3. Run `reconcile` over all driven cases, including cases read back from the existing case files of sources not driven in this run. This keeps reconciliation whole when `--sources` limits the drive.
    4. Call `write_case_files` with `rewrite_sources` = driven sources with no errors.
    5. Write `golden_dir/"reconciliation.md"`.
    6. Print one summary line per source (`rsk: driven, 1 cases, 0 fetched, 1 cached, 0 errors`) and return 1 if any source failed, else 0.
  - CLI: `python3 oracle.py (<golden-dir> | --module <name> [--root .]) [--offline] [--today YYYY-MM-DD] [--sources a,b]`, where `--today` defaults to `date.today().isoformat()`.

- [ ] **Step 1: Write the failing tests** (each on a `tempfile` copy of `tests/fixtures/pack`):
  - `test_end_to_end_offline_on_pack`: returns 0; `cases/rsk-2026.json` and `cases/rsk-601-2026.json` exist and every case passes `validate_case`; `reconciliation.md` lists efling as `skipped: not implemented`.
  - `test_second_run_fetches_nothing_and_changes_no_case_file`: the fetch raises; the case-file bytes are identical across both runs.
  - `test_failed_source_returns_1_and_keeps_files`: the fixture is deleted and the run is offline.
  - `test_bad_oracle_returns_2`.
  - `test_find_pack`: a temp tree `A/X.Tests/Golden/oracle.yaml` (module payroll) and `B/Y.Tests/Golden/oracle.yaml` (module inventory) resolves `PAYROLL`; an unknown module and a duplicate payroll both raise `LookupError`.
  - `test_cli_module_flag`: a subprocess with `--module payroll --root <tmp> --offline --today 2026-12-01` exits 0.
- [ ] **Step 2: Run to verify they fail.**
- [ ] **Step 3: Implement `oracle.py`.**
- [ ] **Step 4: Run the full suite.** Run the discover command. Expected: all tests PASS, and no test opens a non-loopback socket.
- [ ] **Step 5: Commit** `feat(calc-oracle): orchestrator and pack discovery`.

---

### Task 10: `SKILL.md`, drivers reference and README

**Files:**
- Create: `plugins/wsbaser/skills/calc-oracle/SKILL.md`, `references/drivers.md`
- Modify: `plugins/wsbaser/README.md` (Commands table: one row)
- Test: `tests/test_skill_md.py`

**Interfaces:**
- Consumes: the CLIs `oracle.py`, `check_oracle.py` and `http_calculator.py record`, plus the three references.

Content to write:
- `SKILL.md` frontmatter: `name: wsbaser:calc-oracle` and a `description` (one paragraph, ≤ 1024 chars). The description says it builds a module's golden oracle cases from `oracle.yaml`: drives public calculators and worked examples, caches dated raw responses, reconciles against the tie-breaker, and writes `Golden/cases/*.json` and `Golden/reconciliation.md`. It triggers on "/wsbaser:calc-oracle <module>", "refresh the oracle", "January rate refresh", "regenerate golden cases", or "a source changed".
- `SKILL.md` body: `<base>` = skill dir.
  1. Resolve the pack with `--module`. A missing pack means stop and say what was searched; never invent a pack.
  2. Run `check_oracle.py`, and fix the YAML if it is the user's request.
  3. Run `oracle.py --module <m>` (online; cache hits never refetch).
  4. Read `reconciliation.md` and report: cases per source, every decision, undocumented disagreements as probable driver bugs (§8c.6), skipped sources and why.
  5. The gate is the user reading `reconciliation.md` and approving the golden set; never start `golden-tests`.

  Rules: no product code changes, no tickets, nothing environmental asked or stored, one request per case, never delete fixtures, `known` is owned by golden-tests. Adding a hand-entered row means typing it from the source file into a `worked-example` source with `sourceRef` (document, page, example number) and `retrievedAt`. Point to the references for the schema.
- `references/drivers.md`: `http-calculator` (form-urlencoded + location-query as built; the fixture layout and hashing; politeness `delaySeconds`; `record` CLI); `worked-example` (as built; RSK 6.01 circulars via `pdftotext -layout`, payslips typed by hand); **designed, not implemented:** VR (`request.preflight` GET collecting `__RequestVerificationToken` and `ufprt`, then `encoding: multipart`, `response: json` with JSON paths in `mapping`), Efling `workbook` (HyperFormula over `workbook.json` in Node, `inputs` cell map, `outputs` cell map; Node is available), and `reference-model` (session 12, sequence cases). For each one, list what the driver would add to the code and which schema keys already exist.
- README row: `` | `/wsbaser:calc-oracle` | Build a module's golden oracle cases from its oracle.yaml: drive public calculators and worked examples, cache dated responses, reconcile against the tie-breaker, write Golden/cases and reconciliation.md | ``.

- [ ] **Step 1: Write the failing test** `tests/test_skill_md.py`:
  - `test_frontmatter`: the file starts with `---`, `name: wsbaser:calc-oracle`, and a description of ≤ 1024 chars.
  - `test_every_script_and_reference_named_in_skill_md_exists`: regex `scripts/\w+\.py` and `references/[\w-]+\.md` over SKILL.md; each path exists.
  - `test_scripts_have_no_module_specifics`: the scripts contain none of `Payroll`, `rsk`, `Stadgreidsla` or `krónur` (case-insensitive word match; `krona` in a function name is allowed).
- [ ] **Step 2: Run to verify it fails** (SKILL.md missing).
- [ ] **Step 3: Write `SKILL.md`, `references/drivers.md`** and the README row.
- [ ] **Step 4: Run the full suite.** Expected: all PASS. Then run `python3 plugins/wsbaser/skills/calc-oracle/scripts/check_oracle.py plugins/wsbaser/skills/calc-oracle/tests/fixtures/pack/Golden/oracle.yaml`. Expected: `OK: 3 sources`.
- [ ] **Step 5: Commit** `feat(calc-oracle): skill instructions and driver designs`.

---

## Session report (after Task 10)

State the following:
- the test count from the final discover run;
- whether the Laun=600000 fixture is a live recording or transcribed (and any live/pinned difference);
- that the BE pack (real `oracle.yaml`, cases per source, the three suspect cases, the `reconciliation.md` for payroll) was not built because the BE repo is absent;
- that VR, Efling and reference-model are designed only, in `references/drivers.md`.

There are no reconciliation decisions on real data to report.
