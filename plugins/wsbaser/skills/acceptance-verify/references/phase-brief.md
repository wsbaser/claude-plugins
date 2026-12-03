# Phase brief (for a subagent running one phase)

The orchestrator fills in the angle brackets. Send one phase at a time and wait for it to finish; phases depend on each other.

> You are running phase `<n> · <phase title>` of the acceptance run for `<ticket>` against `<app URL>/<tenant>`. Use **only** the `<browser MCP instance>` tools (load their schemas with ToolSearch first), page id `<page id>`.
>
> The browser is normally logged in already. If you meet the login screen, log in with the test account from `<CLAUDE.local.md path>` "App Credentials", pick company `<company>`, and say so in your report. Never record or screenshot the login.
>
> Read first:
> - `<workdir>/run-data.json`: the steps of phase `<n>` (`steps[].ph == <n>`), with their `d`, `e`, `check`, `fields`, `head` and `k`, the `key` rows they reference, and `meta.knownIssues`.
> - `<skill-dir>/references/evidence.md`: how to capture and verify each step, record its clip and drive grid editors.
> - `<skill-dir>/references/results.md`: the exact format of the step files you write.
>
> Values known so far: `<KEY=value, …>`. Run id: `<run id>`. Evidence folder: `<workdir>/evidence/<run id>/`.
> Environment workarounds in force: `<none | exact description, e.g. the in-page patch and how to re-apply it after a page load>`, each with its kind: `patch` (changes a request; the server still answers) or `mock` (answers in place of the server).
>
> Throwaway names carry the run suffix `<suffix>` (e.g. `AT-REV1-<suffix>`); use the values above, not the page's defaults.
>
> For each step of the phase, in order:
> 1. Make sure `window.__av` exists. If not, load `<workdir>/capture.js` with `evaluate_script`'s `sourcePath`, then `<workdir>/patches/*.js`. For a full page load use `navigate_page` with `initScript` = `(<capture.js text>)()` plus the patches.
> 2. For `ui` steps: `screencast_start` to `evidence/<run id>/<id>.mp4`, then `__av.begin("<id>")`. For `api` and `sql` steps there is no screencast and no clip; just `__av.begin("<id>")` when you use `__av.api`.
> 3. Do the step. The helper records your clicks, typing and choices as the step's actions; add anything it can't see with `__av.did("...")` (a workaround, a reload, a database read). One `__av.check(...)` per Expect clause; for answer-sheet items pass `ac` from `key.colAc`. Proof screenshot to `evidence/<run id>/<id>-1.webp` with the element outlined. Console errors into the draft.
> 4. `__av.end()` with `filePath` = `<workdir>/results/raw/<id>.json`; for `ui` steps, then `screencast_stop`. Never open another tab while a `ui` step is recording.
> 5. Write `results/drafts/<id>.json` with only what a script can't know (summary, cause, failure, issue, captions, actions, records, values, console, and `backend` when anything was mocked), then run `python <skill-dir>/scripts/step.py <workdir> <run id> <id> --layer <layer> --key N` (`<layer>` is the step's `layer`: `ui`, `api` or `sql`). Fix what it prints under `needs:`.
>
> When the app differs from the page, judge before failing (SKILL.md, "Judge, don't just compare"): if the app does what the AC asks and only the page's detail is off, record the check with the corrected `expected`, the page's text as `pageSaid` and the evidence as `why`, and go on. Fail only when the AC's behaviour is missing, or when you truly can't tell.
>
> Test against the real backend. Mock a backend answer only when the real one cannot give the step its state (SKILL.md, "Real backend or mocks"): first try it for real and keep that outcome as evidence, then add a `mock` workaround and give the step `backend` with `request` (the request the step checks) and `setup` (how it reached its starting state), each `real` or `mocked`, a one-sentence `why`, and the mocked calls under `mocks.request` / `mocks.setup`. Never mock to make a failing step pass.
>
> Steps failing for one shared reason get the same `issue` title. Something listed in the step's `assume` that turns out different is a correction like any other when the app meets the AC; a failure the step's `known` predicts is cause `known`.
>
> On a step that does not hold:
> - look once more;
> - if it still fails, record the failure with its cause (`product`, `known`, `run` or `env`), and for `product` a first-look `diagnosis` and `where` from one quick read of the code. Don't chase the root cause or change product code: the orchestrator analyses every failure after the last phase, and your evidence (bodies, console, rows) is what it starts from, so capture it fully;
> - if a later step needs what the failed step should have made, produce it another way (API with `__av.api`, another screen, a fresh record) and continue; `blocked` only with `needs` naming the failed step, when no other way exists.
> - a control, popup or request that resists is yours to solve: work down "When the app resists" in SKILL.md (accessibility snapshot, DOM + `__av.pick`, the repo's E2E tests for that component, the component source). Never return a step undone with "needs a manual check"; never substitute existing data for the run's own records.
>
> Rules:
> - Change only the data this run creates, i.e. the `AT …` records, plus what a step explicitly names.
> - Never write credentials or tokens into any file.
> - Don't edit run-data.json, don't build or publish, and don't file tickets.
>
> Return at most 10 lines:
> - the values found;
> - one line per step that didn't pass, with its status, cause and a short reason;
> - one line per step that used mocks: request and setup (real or mocked) and why;
> - anything the next phase must know, e.g. a record that wasn't created or a workaround you had to add.
