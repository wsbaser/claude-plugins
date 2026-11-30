---
name: wsbaser:acceptance-dashboard
description: Rolls a module's signed acceptance runs, findings and golden-test results into one release-gate page published as an artifact. It reads the catalogue, each signed page's run.json and findings.json and the BE golden results, shows a family by layer by status matrix, the oracle agreement rate, ranked findings with a Copy bug draft button and what is newly failing since the last dashboard run. It never files tickets and computes no release verdict. Use for "/wsbaser:acceptance-dashboard <module>", "release gate", "acceptance dashboard", "roll up the runs" or "where do we stand on <module> acceptance".
---

# Acceptance dashboard

One page that answers "can we release `<module>`?" from evidence: the catalogue matrix, the golden agreement rate, the findings ranked, and what changed since the last dashboard. `<base>` is this skill's directory. Scripts are stdlib Python 3 (`python` below may be `python3`). The catalogue is read only through `<base>/../acceptance-verify/scripts/catalogue.py` (below: `catalogue.py`); never write a second parser. The `dashboard.json` shape is in `<base>/references/dashboard-json.md`.

Template decision: the page is a new template (`<base>/assets/template.html`), not an extension of `generate-test-report`. That skill turns one conversation into a report (scenarios, steps and base64 screenshots extracted from chat). The dashboard's inputs are already structured files, it has no screenshots of its own, and it needs a catalogue matrix, a ranking, per-finding state that persists between visits and a diff against the last dashboard run. Extending it would mean forking its data model and keeping two renderers in one file. Evidence stays a link to the run page; the dashboard embeds no images.

## Steps

1. **Ask for the inputs at run time; store none.** The module; the FE repo (catalogue at `tests/acceptance/<module>/catalogue.md`); the results folder, or "fetch from the artifacts"; the BE `Golden` folder and/or the TRX path of the golden test run.
2. **Capability check.** Load the `artifact-capabilities` skill and read the roster. `db` present: the page keeps finding decisions in its db, one document `dashboard/state` shaped `{version: 1, findings: {...}}`; use `--store db` below. `db` absent: use `<results>/dashboard-state.json` (`--store file`, the default) and say so in the page header and in the report. Do not stop to ask. `--store` only records the configured value; the page header shows the store actually used at runtime.
3. **Fetch.** Skip this when a local results folder was given. Otherwise, for each row with Status `signed` in `python <base>/../acceptance-verify/scripts/catalogue.py <catalogue> rows`, read each page's `results/run.json` and `findings.json` with the Artifact tool (`action: read`, `path`) and save them as `<results>/<family>/<layer>/run.json` and `findings.json` (`<results>/<family>/` when the row has one unlabelled page). `findings.json` may be absent when the run had no product failure; `run.json` may not. Rows that are not signed are never fetched.
   State file location: one stable path, `<results>/dashboard-state.json`, where `<results>` is the user-chosen results folder reused between runs (not a throwaway fetch folder). Reuse the same file every run.
4. **Roll up.** In the db flow, first import the saved decisions: read the `dashboard/state` doc of the previously published dashboard with `ArtifactData` (state file = `<results>/dashboard-state.json`; `get`, collection `dashboard`, doc `state`), save it to a JSON file and run `python <base>/scripts/state.py <state-file> import <that-file>`. Decisions made on the page reach the roll-up's matrix and counts only after this import. Then `python <base>/scripts/rollup.py <module> <catalogue> --results <results> [--trx <file>] [--golden <Golden dir>] --state <results>/dashboard-state.json --store <file|db> --out <out>/dashboard.json`. `--state` is required whenever `--save-snapshot` is used, in db mode too. Read its warnings (`no-evidence`, `stale-run`, orphan decisions, missing golden results) and fix the inputs, for example fetch the missing run, point at the right TRX or run `wsbaser:golden-tests`. Never edit evidence or `catalogue.md` to make a warning go away. Exit 2 is an input error (bad JSON, unknown severity, missing path): fix it, do not ignore it. Status values (`no code`, `open`, `prepared`, `run`, `signed`) are shown as they are; `no code` rows stay visible and are not judged.
5. **Finding decisions** the user dictates (known with the ticket text they typed, dismissed with a reason): with the file store, `python <base>/scripts/state.py <results>/dashboard-state.json decide <finding-id> known --ticket "<text>"` or `dismissed --reason "<text>"`, then rerun step 4. With the db store the page writes them itself; import them as in step 4 before the next roll-up.
6. **Render and publish.** `python <base>/scripts/render.py <out>/dashboard.json --out <out>/dashboard.html`, then publish `dashboard.html` with the Artifact tool, to the previous dashboard's artifact url (same url) when one exists, because a new url has an empty db and loses the decisions; pass the `db` capability (config per `artifact-capabilities`) only when the roster offered it. Then rerun step 4 with `--save-snapshot` added, so "newly failing" is measured from this publish. `nextSnapshot` in `dashboard.json` is what it stores; a failed publish never saves it.
7. **Report.**

## Output location

Files of a real run go under a `session-10-acceptance-dashboard-skill-0jyou4/` subfolder, for example `.reports/session-10-acceptance-dashboard-skill-0jyou4/dashboard.json` and `dashboard.html`.

## Report

- Inputs read: catalogue path and family count, run.json and findings.json counts with their paths, golden source (TRX and/or Golden folder) or "no golden results".
- The page's sections: matrix, golden agreement, findings ranked, newly failing, golden known rows.
- State store used (db or `results/dashboard-state.json`) and why.
- Template decision: new template, not `generate-test-report`, because the inputs are already structured, there are no screenshots, and the page needs a matrix, ranking, persistent finding state and a diff against the last run.
- The artifact link, and the line: "No tickets were filed."

## Rules

- Never file tickets, never edit product code, never edit `catalogue.md`. Finding decisions are recorded state only.
- Only `signed` rows feed matrix results; every other row shows as its own status.
- No release verdict is computed; whether a `no code` or failing row blocks the release is the user's call.
- Never put credentials or tokens in `dashboard.json`, the page, state or the report.
- Walking-skeleton gate (roadmap): for payroll, the page shows `tax-card-monthly-preview` and the golden results, with findings ranked. If either is missing, the report says so.
