# dashboard.json

`scripts/rollup.py` writes it; `scripts/render.py` embeds it in the page. `roll_up()` is pure: the
same catalogue, results folder, golden result, state and `now` give the same JSON. The catalogue is
read only through `acceptance-verify/scripts/catalogue.py`. No release verdict is computed, no ticket
is filed, the catalogue is never written, and nothing from `run.json` `env` (or any credential) is
copied.

## Inputs

- **Results folder** (`--results <dir>`): for each `signed` row and each of its layers,
  `<dir>/<family>/<layer>/run.json` and `findings.json` (`<layer>` from the `api:`/`ui:` page label),
  or `<dir>/<family>/` when the row has one unlabelled page and one layer. A layer without a page for
  it maps to `<dir>/<family>/<layer>/`. `findings.json` may be absent; `findings.json` is read only
  when that layer's `run.json` is there. Rows that are not `signed` never read the folder.
- **Golden** (`--trx`, `--golden`): the `golden.load()` dict.
- **State** (`--state results/dashboard-state.json`): the `state.load()` dict (see below).

## Shape

```json
{
  "module": "payroll",
  "generated": "2026-11-30T12:00:00Z",
  "stateStore": "file",
  "counts": {
    "families": 4,
    "byStatus": { "no code": 1, "open": 1, "prepared": 0, "run": 0, "signed": 2 },
    "signedPass": 0, "signedFail": 1, "signedNoEvidence": 1
  },
  "matrix": [
    { "family": "tax-card-monthly-preview", "priority": 1, "oracle": "…", "status": "signed",
      "result": "no-evidence",
      "layers": [
        { "layer": "api", "state": "fail", "run": "r-2", "artifact": "https://claude.ai/artifact/…",
          "audit": { "valid": 11, "weak": 0, "invalid": 0, "notAPass": 1, "invalidSteps": [] },
          "flags": [] },
        { "layer": "ui", "state": "no-evidence", "run": "r-2", "artifact": null, "audit": null, "flags": [] }
      ] }
  ],
  "golden": { "available": true, "total": 11, "agree": 8, "known": 2, "failing": 1, "rate": 0.727,
              "cases": [], "findings": [], "rateText": "8 of 11 cases agree (73 %)" },
  "findings": [
    { "id": "b-step-1.4", "issue": "…", "severity": "wrong money", "…": "every findings.json field",
      "source": "acceptance", "family": "tax-card-monthly-preview", "layer": "api",
      "families": ["tax-card-monthly-preview", "overrides-reset"],
      "state": "open", "ticket": "", "reason": "", "isNew": true,
      "bugDraft": { "summary": "Bug: …", "repro": "…", "expected": "…", "actual": "…", "whereToStart": "…" } }
  ],
  "orphans": [ { "id": "gone-1", "state": "known", "ticket": "PAY-412", "reason": "", "updated": "…" } ],
  "newlyFailing": {
    "steps": [ { "family": "tax-card-monthly-preview", "layer": "api", "run": "r-2", "step": "3.2" } ],
    "findings": ["b-step-1.4"]
  },
  "warnings": ["tax-card-monthly-preview/ui: no-evidence (no tax-card-monthly-preview/ui/run.json)"],
  "nextSnapshot": { "findings": ["a-step-3.2", "b-step-1.4"], "families": { "tax-card-monthly-preview/api": "r-2" } }
}
```

### Fields

| Field | Rule |
|---|---|
| `stateStore` | `file` (finding state in `results/dashboard-state.json`) or `db` (the page's `db` capability); `roll_up` writes `file`, the CLI `--store` only records the configured value. The page header shows the store actually used at runtime, not this field. |
| `matrix[]` | One entry per catalogue row, in file order. `layers` holds only the layers the row's `Layer` cell lists (`api` before `ui`). |
| layer `state` | Not `signed`: the row status (`no code`, `open`, `prepared`, `run`). `signed`: `no-evidence` (no `run.json`), `stale-run` (catalogue `Run` ≠ `run.json` `id`), `fail` (an `open` acceptance finding affects this layer, or `audit.notAPass > 0`), else `pass`. |
| layer `run`, `artifact`, `audit` | From `run.json` when read (`run` is its `id`); otherwise `run` is the catalogue `Run` cell and the other two are `null`. |
| layer `flags` | `in-progress` (`run.json` `inProgress`) and `partial`; shown, they do not change `state`. |
| row `result` | `signed` rows only (else `null`): the first of `no-evidence`, `stale-run`, `fail`, `pass` that any layer has. A signed row with no layer is `no-evidence`. |
| `counts` | `families` = rows; `byStatus` has every catalogue status; `signedPass` / `signedFail` / `signedNoEvidence` count signed rows by `result` (`stale-run` counts as `signedNoEvidence`: its evidence is not for the signed run). |
| findings affecting a layer | Those in its own folder's `findings.json`, plus any finding from another family's folder whose `families` names it. |
| `golden` | The `golden.load()` dict plus `rateText`: `"<agree> of <total> cases agree (<n> %)"`, or `"no golden results"` when unavailable or there are no cases (never 100 %). |
| `findings[]` | Acceptance findings (deduplicated by id across layers: first folder wins for `family`/`layer`, `families` are merged, the worst severity kept) and golden findings (`source: "golden"`, `family: null`, `families: []`, `case`, `path`, `goldenStatus`, and a synthesized `bugDraft`: `summary` `Bug: <case> <path>`, `expected`, `actual`, `whereToStart` = `where`). Ranked by severity (`wrong money`, `wrong state`, `wrong message`, `cosmetic`), then state (`open`, `known`, `dismissed`), then id. |
| finding `state`, `ticket`, `reason` | From the state store when it has the id; otherwise `open` (a golden finding without a stored decision takes its `Status` when that is `known` or `dismissed`). |
| `isNew` | The id is not in the state's `snapshot.findings`. |
| `orphans` | Stored decisions whose id is in no current finding. They stay in the state; each is also a warning. |
| `newlyFailing.steps` | Each `run.json` `newlyFailing` step, only when that run id differs from `snapshot.families["<family>/<layer>"]` (a run the last dashboard already showed does not repeat). |
| `newlyFailing.findings` | Ids that are `isNew` and `open`. |
| `warnings` | Each `no-evidence` and `stale-run` layer, each orphan, and golden results unavailable or empty. |
| `nextSnapshot` | What `--save-snapshot` stores: every current finding id and `{"<family>/<layer>": "<run id>"}` for each `run.json` read. |

Errors (`RollupError`, CLI `error: …` exit 2): an unknown severity in a `findings.json`, an unknown
state in the state store, a `run.json`/`findings.json` that is not valid JSON, a missing catalogue,
results folder, `--trx` or `--golden` path.

## State storage

- **File** (`results/dashboard-state.json`, `scripts/state.py`):
  `{"version": 1, "findings": {"<id>": {"state": "open|known|dismissed", "ticket": "", "reason": "", "updated": "<ISO>"}}, "snapshot": {"generated": "<ISO>", "findings": ["<id>"], "families": {"<family>/<layer>": "<run id>"}}}`.
  `known` needs the ticket text the user typed and `dismissed` a reason; nothing calls a ticket tracker.
- **db**: the page's `db` capability, when the artifact roster offers it, holds the same records; the
  CLI is run with `--store db` to record it. The rollup reads decisions only from the `--state` file, so
  before a roll-up the `dashboard/state` doc is moved into that file with `state.py <file> import <json>`.
- The snapshot is written only with `--save-snapshot` (after a successful publish), so a failed
  publish does not use up "newly failing".

## CLI

```
rollup.py <module> <catalogue.md> --results <dir> [--trx f] [--golden dir] [--state file]
          [--out dashboard.json] [--store file|db] [--save-snapshot]
```

Prints `<n> families, <m> findings (<k> open), <j> newly failing`, where `<j>` counts newly failing
steps plus newly failing findings. With `--out` the summary goes to stdout; without it the JSON goes
to stdout and the summary to stderr.
