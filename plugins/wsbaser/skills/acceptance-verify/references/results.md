# Results format

`finish.py` merges these files into the run data as a `results` object. The acceptance-prepare template renders that object, and `build.py` validates it.

## results/run.json

```json
{
  "id": "r-2026-11-01T1500",
  "by": "Claude Opus 5.5 (acceptance-verify)",
  "started": "2026-11-01T15:00:04Z",
  "finished": "2026-11-01T15:31:40Z",
  "env": {
    "target": "deployed", "app": "https://dev.my7c.is", "tenant": "martin",
    "user": "configured test account",
    "browser": "Chrome headless 1440×900",
    "builds": [ { "label": "FE", "value": "main @ 749706c (31 Oct)", "how": "footer version" },
                { "label": "BE", "value": "unknown", "how": "no version endpoint" } ]
  },
  "notes": "Anything the reader should know about the run as a whole (HTML).",
  "artifact": "https://claude.ai/artifact/…",
  "scope": { "layer": "api", "step": null, "family": "invoicing:posting", "resume": false },
  "partial": false
}
```

- `env.target` is `local` or `deployed`; `app` and `tenant` appear only for `deployed`. `scope` records `--layer`, `--step` (one id or the comma list as given), `--family` and `--resume`. Both are written by `scripts/scope.py`. This is the run record of where the run happened; the page's prepared run data (`meta`) never holds the environment, and no login or credential is stored anywhere (`scripts/scope.py` refuses an `--env` URL carrying a login, query or fragment).

- `artifact` is the page's own link (the one you publish to). Each failed step and failed issue gets a **Copy fix prompt** button whose prompt names this link, so the next session can re-run and republish the same page. `finish.py` carries it over from the earlier run when left out.

- `user` describes the account, e.g. "configured test account" or a role. It is never a password, and it is not an email address either unless the config says that's fine.
- `partial: true` re-runs only some steps. Earlier results of the other steps are kept, together with their published evidence.
- `suffix` is the run's record suffix (when it has one). The runner writes it in `run.json`; `finish.py` does not. `finish.py` adds `"audit"` (`{valid, weak, invalid, notAPass, invalidSteps}`), `newlyFailing` and `newlyPassing` (step ids against the previous run), and `diffBase` (`{id, finished}` of that run, or null). The baseline is `results/previous/run.json` (`{id, finished, steps: {<id>: <status>}}`), written by `finish.py --mark-published` for final runs only.
- `finish.py` adds `previous` (a short history of earlier runs) by itself.

## results/steps/&lt;id&gt;.json

```json
{
  "id": "3.7",
  "layer": "api",
  "status": "fail",
  "method": "asserted",
  "cause": "product",
  "started": "2026-11-01T15:21:03Z", "ms": 5200,
  "summary": "Refusal shows the raw code instead of a sentence.",
  "checks": [ { "what": "Banner text", "expected": "Stock has already been taken …", "actual": "ERR_STOCK_ENTRY_CONSUMED", "ok": false, "how": "DOM text of the toast" } ],
  "failure": { "expected": "…", "actual": "…", "diagnosis": "Backend renamed the code in PR 4237; the frontend maps only the old one.", "where": "ValidationMessageService.cs:186" },
  "shots": [ { "src": "evidence/r-…/3.7-1.webp", "cap": "Toast with the raw code", "kind": "failure", "at": "2026-11-01T15:21:06Z", "url": "/martin/inventory/inventory-posting?selectedJournal=52" } ],
  "video": { "src": "evidence/r-…/3.7.mp4", "dur": 6.2 },
  "actions": [ { "t": 1.4, "do": "click", "target": "button \"Reverse journal\"" } ],
  "http": [ { "method": "POST", "url": "/api/inventory/journals/52/reverse", "status": 409, "ok": true, "ms": 95, "key": true, "req": "{}", "res": "{ \"code\": \"ERR_STOCK_ENTRY_CONSUMED\" }", "full": "evidence/r-…/3.7-http-1.json" } ],
  "console": [ { "level": "error", "text": "…" } ],
  "tables": [ { "title": "Stock entries after reversal", "cols": ["Layer", "Qty", "Cost"], "rows": [["L1", "0", "120"]], "source": "GET /api/inventory/items/AT-REV1/layers" } ],
  "records": [ { "label": "Journal {J4}", "route": "inventory/inventory-posting?selectedJournal=[J4]", "kind": "created" } ],
  "values": { "ERRTXT": "ERR_STOCK_ENTRY_CONSUMED" },
  "notes": "Free text for anything unusual (HTML).",
  "backend": { "request": "mocked", "setup": "real", "why": "Activating on dev answers 500, so the on-state cannot be produced for real.", "mocks": { "request": ["GET /api/electronic-invoicing/status -> 1 (on)"] } },
  "retry": false
}
```

| Field | Rule |
|---|---|
| `status` | `pass`, `fail`, `blocked` (its starting state cannot exist because step `needs` failed; requires `needs`), `skip` (optional step left out on purpose), `manual` (only for a step the page marks `human`). `blocked` and `manual` stay "to do" for the reader. |
| `layer` | `ui`, `api` or `sql`, from the step; `step.py` writes it. `api` and `sql` steps have no `video`; an `api` step's proof is `http`, a `sql` step's is a `tables` entry whose `source` starts with `SQL:`. |
| `method` | `asserted` (checks compare values read from the page or API), `observed` (judged from a screenshot you looked at), `manual`. `asserted` requires checks. |
| `skip` | A `skip` step may also be written by `scripts/scope.py` for a step outside `--layer` that has no earlier result: summary exactly `layer not in scope`. A step that already has a result keeps it. |
| `cause` | Required on `fail`: `product`, `known`, `run`, `env`. Optional on `blocked`. |
| `needs` | Required on `blocked`: the id of the earlier step whose failure makes this one impossible. |
| `summary` | One sentence of what was seen, plain language; required on fail, blocked and manual. |
| `checks` | `actual` is exactly what the app showed. A `pass` cannot contain a check with `ok: false`. A check whose expectation was corrected during the run carries `pageSaid` (the page's original text) and `why` (the evidence for the correction); `expected` is then the corrected value. |
| `failure` | Expected/actual for the headline (left out on screen when a failing check already shows the same pair), `diagnosis` (the runner's first look), `where` (`file:line`). On blocked/manual it says why / what to check. `rootCause` and `fix` are added by `finish.py` from `results/rca.json` (`references/root-cause.md`); don't write them into step files. |
| `shots` | First entry is the proof and is shown large. `kind`: `proof`, `context`, `detail`, `before`, `after`, `failure`. |
| `video` | The step's own recording: `src` and `dur` in seconds (end clock − start clock). Leave it out when the step has no UI to record. |
| `http` | The step's API calls. The draft may list them as `calls` (method, url, status, ms, req, res), which `step.py` redacts and adds to the helper's raw calls. `ok` overrides the colour for an expected error status. `key: true` shows the call outside the folded trail. |
| `console` | `[]` means captured and clean; leave the field out when not captured. |
| `tables` | Data reads: `title`, `cols`, `rows`, `source` (`"GET /api/…"` or `"SQL: SELECT …"`). `key: true` shows the table with the proof on the step instead of in the folded trail; use it for the read that proves the Expect. |
| `records` | `route` is an app path; `[KEY]` resolves from field values. `label` may use `{KEY}` tokens. |
| `values` | Field keys from `data.groups`. They prefill Test data, so later routes and steps resolve. |
| `acs` | One verdict per AC (`{"AC1": "pass", "AC2": "fail"}`) for a step that covers several ACs. `step.py` derives it from checks that carry `ac`. The AC roll-up uses it instead of the step's overall status. |
| `issue` | Short title shared by every step that fails for the same reason; the Results tab groups them into one item. |
| `workarounds` | Names of the run's workarounds (`run.json` `workarounds`) that touched this step: patches and mocks. |
| `backend` | Two answers, each `real` or `mocked`: `request` (did the real backend answer the request the step checks; a mocked one proves the frontend's handling, not the backend) and `setup` (did the step reach its starting state for real; a mocked one e.g. made a screen reachable). A mocked part needs `why` (one plain sentence: why the real backend could not be used) and its calls under `mocks.request` / `mocks.setup` (each call and what it answered). `step.py` writes `{"request": "real", "setup": "real"}` for a pass or fail whose draft has none, unless a `mock` workaround touched the step; then it asks for one. `build.py` refuses both `real` on a step a `mock` workaround touched. The page shows a **Request: real / mocked** tag on every step and a **Setup mocked** tag when set-up was faked (a click opens the why and the calls), a note under the summary, counts on the Results tab, and marks each AC that passes only on a mocked request. |

`run.json` may also carry `"inProgress": true` (a progress publish after a phase: the verdict reads "Run in progress", and steps without a result are not flagged) and `"workarounds": [{ "name": "journal-date", "what": "fills the journal date the deployed frontend leaves out", "kind": "patch" }, { "name": "einv-status-stub", "what": "answers GET /electronic-invoicing/status with 1 (on)", "kind": "mock" }]`. `kind` is `patch` (changes what the app sends; the real server still answers) or `mock` (answers in place of the server); a workaround without `kind` is treated as a mock. `step.py` redacts `backend.why` and `backend.mocks` like `http`.

Step fields added by the audit and findings: `audit` (`{ "grade": "valid|weak|invalid", "reasons": [{ "code", "text" }] }`, written by `finish.py`), `clipDropped` (why `clipcheck.py --apply` removed a clip), `contractChecked` (`true`, written by `step.py` once the step's requests were checked against the contract; a draft's `contractChecked` is dropped on `ui` steps and passed through on `api` and `sql` steps) and `"contract"` (`{ "schema", "checked", "unmatched": ["<METHOD> <path>"], "violations": [{ "rule", "request", "route", "at", "expected", "actual", "message" }] }`, plus `"uncheckedBodies": ["<METHOD> <path>"]` when capture.js cut a body, written by `step.py`; see `references/contract-check.md`) and `severity` (`wrong money`, `wrong state`, `wrong message` or `cosmetic`; default `wrong state`; set in the step draft, read for `product` failures).

## results/findings.json

`results.findings` in the page and `results/findings.json` on disk: one entry per `product` issue (a failing step with no `issue` gets `step-<id>`), written by `finish.py`:
`{ id, issue, severity, steps, violates, expected: {text, source}, actual, repro: {step, title, instruction, data}, evidence, where, families, rootCause, bugDraft: {summary, repro, expected, actual, whereToStart} }`. `severity` is the worst of the grouped steps; `families` adds each rca entry's optional `affects`; `bugDraft.summary` starts `Bug:`. The page's **Copy bug draft** button copies the draft; filing it is the user's.

## results/rca.json

The root-cause analysis and proposed fix per failed issue, written after the last phase. Format and rules: `references/root-cause.md`.

## What step.py reads

- `results/raw/<id>.json`: `window.__av.end()` as saved by `evaluate_script` (`id`, `started`, `ended`, `ms`, `checks`, `calls`).
- `results/drafts/<id>.json`: any field of the table above that a script can't know, plus `captions`, `kinds` and `shotMeta` (`[{ "at", "url" }]`) for the shots in order. Draft fields win over derived ones.

All paths are relative to the work folder, and the page is published from there, so the same paths work in the artifact.
