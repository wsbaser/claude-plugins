---
name: wsbaser:acceptance-verify
description: Runs an acceptance-prepare page for real. Given the link to an acceptance test runner artifact (built by wsbaser:acceptance-prepare), it performs every step in the test environment's UI or API, checks each Expect against what the app actually shows or returns, and records evidence (asserted expected-vs-actual checks, screenshots, a real-time screen recording of every UI step, API calls with bodies, the action trail, console output, links to the records it created). For every failure it traces the root cause in the code, proves it where it can, and proposes the fix as a diff, using wsbaser:decide when there is a real choice between fixes. It then republishes the same artifact with a Results tab, per-step proof and an Evidence gallery, so the user can trust the automated run instead of repeating it by hand and knows what to fix. Use whenever the user shares an acceptance-prepare artifact link and asks to run it, execute it, test it, verify the ticket, "do the testing for me", collect test evidence, re-run failed steps, find out why an acceptance step fails, or check whether a story can be closed — even if they don't say "verify".
---

# Acceptance verify

Take an acceptance-prepare page, do what it says in the real app, and put the proof back on the same page.

**You test the way the user would, and you do all of it yourself.** You have what they have: the login, the app, the API, the code. Every step the page asks for is yours to do, including its set-up. A step you haven't done is a hole in the verdict, and "blocked" or "needs a human" on the page reads to the user as work handed back to them. So when something resists, it is a problem to solve (see "When the app resists" below), not a status to write down.

The person reading the result was not watching. They decide from the page whether the ticket can close. So every claim on the page must be something they can check: an expected value next to the actual value read from the app, a screenshot of the moment, the recording of the step, the API exchange, a link to the record. A pass without proof is worth nothing to them. A fail with a clear cause saves them an hour.

The page is the companion skill's template (`../acceptance-prepare/assets/template.html`), now with automated results in it. You produce results files and evidence files; `scripts/finish.py` merges them, validates them, builds the page and plans the publish. Don't hand-write HTML.

## Inputs

- The artifact link (claude.ai/artifact/… or claude.ai/code/artifact/…), or a module with `--next` (see "Picking the next family"). Required.
- Optional scope: "only the failed steps", "only steps 3.2, 3.4", "phase 3", "skip the optional steps", "no video". A scope of steps ("only the failed steps", "only steps 3.2, 3.4", "phase 3") is expressed as a `--step` list: the ids of those steps, comma-separated (`--step 3.2,3.4`; for a phase, every step id of that phase).

Stage 4 of the acceptance flow is invoked as `/wsbaser:acceptance-verify <page> --layer api|ui --env <local | url+tenant>`. The page is republished after every phase. You may stop after any phase and continue later with `--resume`; `--step <id>` reruns one step, `--step <id>,<id>` a few. One family per run: a whole-module batch is not offered.

| Flag | Meaning | Carried by |
|---|---|---|
| `--layer api\|ui` | `api` runs the `api` and `sql` steps, `ui` runs the `ui` steps. An out-of-layer step with no earlier result gets a skip file with the summary `layer not in scope`; one that already has a result keeps it, and the run is partial. | `scripts/scope.py`, `scripts/step.py` |
| `--env local\|<url>+<tenant>` | Where the run happens: the local stack, or a deployed URL and tenant. The URL must carry a dev/test marker. | `scripts/scope.py` |
| `--resume` | Continue the run in the work folder with its recorded layer, env and steps. A step is done when `results/steps/<id>.json` exists; the others run again. `--step`, `--run-id` and `--family` cannot be combined with it. A recorded `"partial": true` is kept; when nothing is left to run, the run is not marked in progress again. | `scripts/scope.py` |
| `--step <id>` | Rerun that one step only, or a comma list of steps (`--step 3.2,3.4`), run in page order. Each id must exist and be in the `--layer`. The run is partial. | `scripts/scope.py` |
| `--next [--families a,b]` | Pick the next runnable family of a module's catalogue, optionally among the listed families. With `--layer`, only families whose catalogue `Layer` lists that layer. | `scripts/catalogue.py` |

**Arriving from a fix prompt.** A failed item on the page has a **Copy fix prompt** button. Its prompt asks for a fix, then this skill on the listed steps. Fix first (the prompt carries the failure, the root cause, the proposed fix with its diff, and the build), then run only those steps as a partial run (`"partial": true`) against a build that holds the fix: pass them to `scripts/scope.py` as one `--step` list (`--step 3.2,3.4`). A partial run still needs each step's starting state: recreate it the way the set-up phase does, with a new run suffix, rather than reusing leftovers whose state an earlier run changed.

## 1. Load the run

1. Read the artifact with the Artifact tool (`action: "read"`). The result names the saved file holding the full page and says whether the user can edit it ("writer"). If they cannot, you will publish a new artifact at the end. Say so in the report.
2. Make a work folder in the scratchpad, e.g. `<scratchpad>/<ticket>-verify/`. Then run:
   ```bash
   python <skill-dir>/scripts/extract.py <saved page> <workdir>
   ```
   It writes `run-data.json` and prints the phases, steps, ACs, known issues and any earlier automated run.
   Then decide what runs, and run only the steps it lists, plus the set-up (below):
   ```bash
   python <skill-dir>/scripts/scope.py <workdir> --env <local | url+tenant> --run-id <id> --layer api|ui
   python <skill-dir>/scripts/scope.py <workdir> --resume      # later, after stopping
   ```
   It writes `results/run.json` (`env.target`, `scope`) and a skip file (`layer not in scope`) for each out-of-layer step that has no result yet. Add `--step <id>` to rerun a single step, or `--step <id>,<id>` for several.
   Set-up still runs on a layer-scoped, step or resumed run: phase 0 (or `data.seed`) rebuilds the starting state the listed steps need, even when its own steps are out of the layer (on a family page they are usually `api`, so a `--layer ui` pass keeps their earlier results). Do the set-up to recreate the data, but don't write step files over the kept results; see "Arriving from a fix prompt" above.
3. Read the whole run before touching the app: every step's Do, Expect, `head` (deviation), `k` (backend) and `check` rows, the answer sheet (`key`), `how.deviations`, `meta.knownIssues` and the ACs. A deviation or known issue tells you, before you start, which failures are already explained.

## 2. Environment and safety

### Have everything the run needs before it starts

The environment URL, tenant and login are asked at run time (the login from `## Acceptance Testing` in `CLAUDE.local.md` when present). What is recorded where:
- The environment is never stored in the page's prepared run data (the `meta` the page is built from): a family page's `meta` carries no environment (acceptance-prepare refuses one), and on an older ticket page `meta.appBase` / `meta.alias` are only a fallback default, so `--env` wins. A verify run never writes an environment into the page's `meta`.
- The login and any credential are never stored anywhere: not in the page, run data, `run.json` or evidence. `scripts/scope.py` refuses an `--env` URL that carries a login, query or fragment.
- The run record (`run.json` `env`) names where the run happened: `target`, plus `app` and `tenant` for a deployed run. `--env` is `local` or `<url>+<tenant>`; `scripts/scope.py` writes that record.

A run that discovers halfway through that it has no login, or tests the wrong build, wastes the whole run. So check once, up front, that you have each of these:

| Needed | Where it usually is |
|---|---|
| App URL of the test environment | `## Acceptance Testing` in `CLAUDE.local.md`, the project's `CLAUDE.md`, `meta.appBase` (ticket pages only; `--env` wins) |
| Login (user and password) | `CLAUDE.local.md` ("App Credentials" or `## Acceptance Testing`) |
| Company / tenant | the same, or `meta.alias` (ticket pages only; `--env` wins) |
| Which build to test, when the work isn't deployed | the same; otherwise the page's report names the branch |
| How to run the stack locally (only when the work isn't deployed) | backend: `verify-backend`'s `env.py` (below); frontend: `launchSettings.json`; anything else under `## Acceptance Testing` → "Local stack" |
| API base URL, only when the page has API steps | the app's own config (`appsettings*.json`) |

Read the project's `CLAUDE.md` and the repo root's `CLAUDE.local.md`, including their `@` imports. Values in the config must match `meta.appBase` and `meta.alias` when the page has them (ticket pages only); `--env` wins over both.

**Missing or conflicting values: ask, then remember.** If you cannot proceed without a value (missing or conflicting), ask the user for it in one round before touching the app. Use one question per call, with the likely answers as options (e.g. the URL from the page and the one from the config when they disagree) and let the user type their own. Then save the answers in `CLAUDE.local.md` at the repo root under `## Acceptance Testing`, so the next run doesn't ask again:

```markdown
## Acceptance Testing
- App URL: https://dev.example.com
- Company: Demo
- Login: tester@example.com / <password>
- Unmerged work: build the branch's worktree and serve it on http://localhost:7000 against the dev API
```

- Add to the section; never rewrite other sections of the file. If the value already exists elsewhere in the file (an "App Credentials" section), point to it ("Login: from App Credentials above") instead of copying it.
- `CLAUDE.local.md` holds a password, so it must stay out of git. Check `git check-ignore CLAUDE.local.md`; if it isn't ignored, add it to `.git/info/exclude` (local, not committed) and say so in the report.
- The password goes nowhere else: not into run data, evidence, notes or the report.

Ask only for what is truly missing: anything you can find yourself (the API base in the app's config, the branch from the page) you look up instead. If you cannot proceed without user input, ask; never stop or write a "blocked" page instead.

Invoking this skill is permission to run the page's own steps against the configured test environment. That includes the throwaway `AT …` data the steps create and their clean-up phase. Stop and ask before going further in these cases:
- The URL looks like production (no dev/test/staging/uat/localhost marker, and the config doesn't call it a test environment).
- A step would change data the run didn't create, and the page doesn't name that data as the step's own. Ask before touching it, or create the run's own copy and use that; say so on the step.

Credentials never appear in evidence. Don't record or screenshot the login, and start recordings after it. Strip `Authorization`, `Cookie` and `Set-Cookie` headers. Replace tokens and passwords in bodies with `[redacted]`. `build.py` refuses run data that looks like it contains a credential.

## 3. Pre-flight

- **Is the work deployed? Check each repo, before any step.** A run against an environment that lacks the work only produces a page of environment failures: in one run the dev API didn't have the PR's backend, so drafts failed and most steps were blocked, and the verdict said "re-run once it is deployed". Check instead of finding out:
  1. For each repo with the ticket's work (the page's report names the PRs and branches), note the commit that holds it.
  2. Ask the environment what it runs: an app footer, a `/version` or `/health` endpoint, a response header. Compare with that commit.
  3. When it reports no version, probe for the change itself, once and read-only: a new endpoint, a new response field or error code (one `GET`, or the API's OpenAPI document), a new screen or label. Pick something from the PR's diff that only exists with the work.
  4. Deployed in every repo: test the environment. Missing in any repo: run that repo locally (next point). Say in `run.notes` which it was and how you know.
- **Not deployed: run it locally.** Test the build that holds the work, not the one that happens to be deployed.
  - **Frontend only:** build the branch's worktree and serve it against the test environment's API.
  - **Backend involved: reuse `verify-backend`'s environment** (the `7c:verify-backend` skill; its scripts are in `<7c plugin>/skills/verify-backend/scripts/`, found through the skill list's base directory or the plugin cache). It already solves the hard parts: a SQL Server container on the branch's own volume (it refuses a shared database), every migration, local-only config and secrets, and the API as a process. From the backend branch's worktree:
    ```bash
    python <vb>/env.py preflight          # read-only; exit 1 names each blocker and its fix
    python <vb>/env.py setup              # idempotent; never overwrites the developer's values
    python <vb>/env.py start              # lite: API on http://localhost:5199; --mode aspire for Dapr/pub-sub work
    python <vb>/env.py status             # api_stale: true means old code: stop, then start
    ```
    The local login is its dev user, `dev@7c.local` on company `IS000001` (password in `vb_common.py`; local-only). Its `references/troubleshooting.md` covers a failed start; read it before improvising. A fresh volume starts nearly empty, so phase 0 also creates any lookup a step needs (a customer, a period), through the app.
  - **A project without `verify-backend`:** run the backend from its worktree as its `CLAUDE.md` says, on a local database only. Never apply a branch's migrations to a shared database; if a shared one is all there is and the branch changes its schema, ask first.
  - **Frontend against the local backend:** serve the frontend worktree (the branch's, or `main` when the frontend isn't part of the work) with an untracked `7c.FrontEnd.Web/wwwroot/appsettings.Development.json` holding `{ "apiBaseUrl": "http://localhost:5199/" }`; the dev server loads it over `appsettings.json`. Check `git check-ignore` on it (the 7C frontend already ignores it); if it isn't ignored, add it to `.git/info/exclude`. Delete it when the run ends. The local API allows any origin, so nothing else changes.
  - **Database for evidence:** in the same backend worktree, `python <vb>/api.py new-run --scope <ticket>` once, then `python <vb>/api.py sql "SELECT … FROM [{{SCHEMA}}].[Table] WHERE …"` for each read. It resolves the company schema, never prints the SQL password, and writes its own evidence file, from which you take the rows for the step's `tables` entry.
  - Start every other process (the frontend) detached, so the agent harness doesn't reap it: `Start-Process … -PassThru` on Windows, `nohup setsid …` elsewhere. Wait for its ready line, check it serves the worktree you mean, keep the PID. Build before starting, never while it runs.
  - Record each build under `env.builds` (`BE: feature/x @ 1a2b3c (local, :5199)`), and say in `run.notes` that the run was local and why.
  - **When the run ends**, even BLOCKED or failed: stop the frontend you started, delete the `appsettings.Development.json` you added, and run `python <vb>/env.py stop` (it stops only what it started, refuses while another verify-backend run uses the branch, and keeps the branch volume for the next start).
  - Only when the stack truly can't be started here, after `preflight` and the troubleshooting guide, stop before phase 0 and report exactly what is missing. Don't run the steps against an environment that lacks the work.
- **Plan the automation.** The mode comes from each step's `layer`:
  - `ui`: browser actions, unchanged;
  - `api`: an HTTP request, using the step's `code` snippet, sent with the app's own login (`__av.api`, below) or curl, with no screencast and no clip;
  - `sql`: a read through verify-backend's `api.py sql`, with no screencast and no clip; the rows become the step's `tables` entry.

  There is no "manual" plan. The only steps a human must do are the ones the page itself marks `human` (something outside the browser and the API: a real inbox or phone, paper, a device, another company's system). They get `status: "manual"` with the page's reason. Every other step is yours, including visual judgements: look at the screenshot and record `observed`.
- **Set-up is not optional.** Phase 0 (or whatever creates the run's own data) always runs. Never swap the run's throwaway records for existing data: the expected values, the answer sheet and every later check are about those records, so a run on other data proves little and blocks half the page. If creating the data fails, that is the first problem to solve (see "When the app resists").
- **Emit the contract schema once per run, before the first phase with `ui` steps:** `references/contract-check.md`. It needs the run-time location of the Contracts DLL and of the FE repo (`--fe`).
- **Unique throwaway names.** Names the page gives its throwaway data (`AT-REV1`, `AT journal`) collide with an earlier run's leftovers: a second run found the item already there and had to improvise. Give every name the run's short suffix, e.g. `AT-REV1-1101a` for run `r-2026-11-01T1700`, and put each renamed value in the first step's `values`. Values prefill Test data, so every later step and link uses the new name.
- **Assumptions and known failures.** A step's `assume` lists what the page took from the code without seeing it in the app; those are the first places to expect a correction (see "Judge, don't just compare"). A step's `known` names an issue it is expected to fail on; such a failure is cause `known`.
- **Browser.** Use a headless browser, unless the user says otherwise. Open an isolated page and set the viewport to 1440×900. Log in and pick the tenant. For a phone-size step use the browser tool's `emulate` with the page's width (e.g. 390×844, mobile, touch); a resized window stops at about 500 px.

## 4. Run the steps

Run the phases in order. Each one builds on the data the previous one created.

**You orchestrate; subagents run the phases.** If you can start subagents, give each phase to one subagent, one after another, never in parallel. Use the brief in `references/phase-brief.md`. Your own context stays free for judging results, deciding on workarounds and writing the report. A run of 27 steps done in a single context took 100 minutes and left no room for judgement. Run the phases yourself only when you cannot start subagents, or when the whole run has fewer than about 8 steps.

**After login, install the page helper.** Copy `scripts/capture.js.txt` into the work folder as `capture.js` and load it with `evaluate_script`'s `sourcePath` (the browser tool reads files only from its allowed roots: the scratchpad, not the plugin folder; if that fails, pass the text as the function). For every full page load use `navigate_page` with `initScript` set to `(<capture.js text>)()` followed by any patch, so the helper, the patch and a running ticker are back before the app starts. Prefer in-app navigation anyway; it keeps the API log. The helper gives `window.__av`:
- `begin(id)`: drops older API calls, starts the ticker, opens the step's check list;
- `check(what, target, expected, { how, ac, mode })`: reads the element (a selector or `{ text }`), compares it with the Expect wording (whitespace-normalised, `contains` by default) and keeps the check;
- `end()`: stops the ticker and returns timing, checks and the step's API calls in one object;
- `api(method, path, body)`: sends a request with the same `Authorization` header the app itself last used, so API steps run as the logged-in user. The header stays in page memory only; it is never returned, logged or written anywhere. Call it after the app has made at least one API request (any screen load does);
- `did(text)`: adds an action the recorder can't see (a workaround applied, a reload, a database read). Clicks, typing, choices, keys, page changes and `api()` calls are recorded by themselves and come back from `end()` as the step's `actions`;
- `pick(inputSelector, text)`: types into a dropdown and clicks the option whose text is exactly `text`, for dropdowns whose options render outside the accessibility tree;
- `outline(selector, text)` / `clear()` for the proof shot, `text(selector)` and `has(text)` for reads, `take({ keep })` for the raw API log, `uncheck(i)` to drop a wrong check.

**Each step, five moves.** For every `ui` step (`api` and `sql` steps skip `screencast_start`/`screencast_stop` and call `step.py … --layer <layer>`):
1. `screencast_start` to `evidence/<run-id>/<id>.mp4`, then `__av.begin("<id>")`.
2. Do the step, then one `check` per Expect clause. For a `check` step add one per answer-sheet item with `ac` = `key.colAc[i]`, so a wrong price fails only the AC it belongs to.
3. Proof screenshot to `evidence/<run-id>/<id>-1.webp` (more as `-2`, `-3`).
4. `__av.end()` saved with `evaluate_script`'s `filePath` to `results/raw/<id>.json`, then `screencast_stop`.
5. Write `results/drafts/<id>.json` only for what a script can't know (summary, cause, failure, issue, captions, records, values, actions), then `python <skill-dir>/scripts/step.py <workdir> <run-id> <id> --key N --schema <workdir>/schema --fe <FE repo>`. A request that breaks the contract fails the step as a product bug and names the FE service (`references/contract-check.md`). It writes `results/steps/<id>.json`: status from the checks, per-AC verdicts, shots, clip, redacted API calls.

The screencast stores a frame only when the screen changes. The ticker keeps it changing, so the clip plays in real time. Never open a second tab while recording: it damaged every clip of a phase.

The step file exists before the next step starts, so a crash loses nothing and a re-run can resume. `references/evidence.md` covers each kind of evidence for UI, API and mixed steps, and how to choose the screenshot that proves the step.

**After each phase:**
1. Only for a phase that contains `ui` steps (`api` and `sql` steps have no clip): check the clips: `python <skill-dir>/scripts/clipcheck.py <workdir>`, open the printed `file:///…/clipcheck.html` in a page that is not recording, wait for the title `done`, save `() => window.__clipcheck` to `results/clipcheck.json`, then `clipcheck.py <workdir> --apply results/clipcheck.json`. It drops damaged clips and fixes compressed ones, with a note on the step. A problem found here is fixed in the next phase (restart the ticker, no second tab), not discovered by the reader.
2. Publish the progress: `run.json` with `"inProgress": true`, then section 6 below (no root-cause analysis yet; it comes once, after the last phase). The page says "Run in progress: 9 of 27 steps done". The user sees results while the run goes on and never has to ask for status. The user may stop after any phase and continue with `--resume`.

**When the environment blocks every step** (for example, the deployed frontend and backend disagree), first try a workaround that keeps the user's path real. A workaround is a `patch` (it changes what the app sends; the real server still answers) or a `mock` (it answers in place of the server); give each its `kind` in `run.json` `workarounds`. For a request the app sends wrong or incomplete, copy `scripts/patch.js.txt` to `<workdir>/patches/<name>.js` and fill in its rule: it already decodes Blazor's byte bodies, only fills what is missing, and counts what it changed (`window.__avPatch_<name>.hits()`). Load it after the helper, and in every `initScript`. If it works:
- mark the first affected step `fail` with cause `env`;
- describe the workaround exactly in `run.notes`, and name it in `workarounds` on each step it touched;
- carry on.

If no workaround keeps the test meaningful, stop and report.

### Real backend or mocks

The reader decides from the page how far to trust each pass, and a pass on a mocked answer proves much less than one on the real backend: it shows the frontend handles that answer, not that the backend gives it. So every step says which it was, and a mocked one says why.

- **Real backend first.** Do every step against the real server. Mock an answer only when the real backend cannot give the step its state: a dependency that fails in this environment (the provider answers 500), a state the UI cannot produce (a provider rejection), or one you may not produce on shared data. "It was faster" is not a reason.
- **Try it for real before mocking, and keep that outcome.** What the real backend did (the 500, the generic toast) goes on the step as a `detail` shot and in its notes. It is often a finding of its own.
- **Never mock to make a failing step pass.** If the real backend gives the wrong answer, the step fails with that answer.
- **Record it on the step**, in the draft's `backend`, as two separate answers, each `real` or `mocked`:
  - `request`: the request whose answer the step checks (the status read behind the banner, the save behind the button). This one decides how far the pass can be trusted;
  - `setup`: how the step reached its starting state (e.g. a faked `GET /onboarding` that makes a wizard step reachable).

  Both `real` is the default `step.py` writes. A mocked part needs `why`, one plain sentence the reader understands without the notes ("Activating on dev answers 500, so the on-state cannot be produced for real"), and its calls under `mocks.request` or `mocks.setup`, each with what it answered (`GET /electronic-invoicing/status -> 1 (on)`). Format: `references/results.md`.

The page then shows a **Request: real** or **Request: mocked** tag on every step, plus a quieter **Setup mocked** tag when the set-up was faked; a click on either opens a popup with the why and the mocked calls. The Results tab counts the steps per kind and marks each AC that passes only on a mocked request, so a mocked pass never reads as a backend proof.

**Verify, don't eyeball.**
- Read the expected text or value from the DOM, or from the API response, and compare it to the Expect wording, normalising only whitespace. Record each comparison as a check with `expected`, `actual` (exactly as read), `ok` and `how`.
- A step whose every Expect clause is a check is `asserted`.
- Use `observed` only when the Expect is visual (a layout, a colour, an icon) and you judged it from a screenshot you actually looked at. Say what you looked at.
- `actual` is always what the app showed, never what you hoped for.

**Judge, don't just compare.** The page was written before anyone ran it, from the ticket and the code. Some of its details will be wrong: a value sent as `0` where the page wrote `SALES`, wording quoted from another moment, numbers the form can't take, an answer-sheet value an earlier step already changed. Nobody could have known that in advance, and it is fine. What isn't fine is failing a working feature over it, or passing a broken one.

So when what you see differs from the page, stop and decide which of the two is wrong, using what is in front of you: the AC and the ticket, the contract and the code, what the app shows elsewhere, what an earlier step changed, and on a local run the database (what was actually stored tells you whether the screen or the write is wrong).
- **The app does what the AC asks; the page's detail was off.** Correct the expectation and go on. Record the check with the corrected value as `expected`, the page's text as `pageSaid` and the evidence as `why` (`"0 is StockMovementType.SALES; every enum in this API is sent as a number"`). The check holds and the step can pass. Corrections are never silent: the step and the Results tab show each one, and they feed the next version of the page.
- **The app does not do what the AC asks.** That is a failure, whatever the page said. Cause `product`, or `known` when a filed issue covers it.
- **The page can't be followed as written** (a value the form won't accept, a record that no longer exists). Adapt: pick the nearest input that tests the same thing, work out what the app should then show, and check that. Say what you changed on the step.
- **You can't tell.** Fail with cause `run` and write down what would settle it. This should be rare; look at the code first.

The test is always the AC, not the page's wording of it. Never correct an expectation to make a step pass when the behaviour the AC asks for is missing.

**One reason, one item.** Steps that fail for the same reason share an `issue`, a short title such as "Strip wording differs from the page". The Results tab then shows one item with all its steps as chips, instead of six red cards the reader takes for six problems.

### When a step does not hold

1. Look once more. Wait for the network to go idle or the text to appear, then read again. If it holds now, it is a pass with `"retry": true`. The page shows that honestly.
2. If it still fails, capture failure evidence:
   - a full-page screenshot;
   - console errors;
   - the API calls behind the action, with the bodies.
3. Classify the `cause`:
   - `product`: the app is wrong;
   - `known`: it matches a known issue or a deviation the page already flags;
   - `run`: you couldn't settle whether the app or the page is right (see "Judge, don't just compare"; a page detail you could settle is a correction, not a failure).
   - `env`: data or permissions in the environment. A missing deploy is not a cause here: pre-flight already moved the run to a local build.

   For `product`, take one quick look at the code named in the step's `k` or `how` text and give `failure.diagnosis` and `failure.where` (`file:line`). That is a first look; the full root-cause analysis comes after the run (section 5).
4. Decide what this does to later steps. If they need what this step should have produced, produce it another way (the API with the app's login, another screen, a fresh record) and carry on; say on the later step how its starting state was made. `blocked` is only for a later step whose starting state truly cannot exist without this one, and it names that step in `needs` (e.g. `"needs": "3.5"`). `build.py` refuses a `blocked` step without it.

### Where the run happens decides what you can see

Pre-flight settled where the run happens. Use everything that place gives you.

- **Test environment (deployed):** you see what a user sees, plus the API with the app's login. Server-side effects are checked through read endpoints.
- **Local run:** you also have the database the local backend writes to. Use it, read-only:
  - **Evidence.** For every step whose Expect is about stored data (a posting, a stock ledger row, a status, a total), read the rows the step wrote and add them as a `tables` entry with `source: "SQL: <query>"` (with `key: true` when that read is what proves the step, so it shows next to the screenshot), and as checks where the Expect names a value (`how: "SQL: dbo.X.Col for row 34"`). A screenshot shows what the app displays; the row shows what it stored. Together they prove the whole slice.
  - **Analysis.** When a step fails, look at the rows before deciding the cause: stored right and shown wrong points at the frontend or the read query; stored wrong points at the write path. Name the table and row in `failure.diagnosis`.
  - **Rules.** Only `SELECT`. Scope every query to the run's own records (their ids, the run's suffix) and the company's schema. Never set up or repair data through SQL: the app makes the data, the database only confirms it. Mask personal data and secrets in what you keep. Keep each table small (the rows that prove the point, a few columns).
  - **Access.** Through `verify-backend`'s `api.py sql` (see "Not deployed: run it locally"): it targets the branch's own container and the company schema and keeps the password out of the output. The connection string never goes into evidence.

Say in `run.notes` which of the two it was, so the reader knows how deep the evidence goes.

### When the app resists

A control you can't operate, a screen you can't reach, a request that isn't authorised: these are the runner's problems, never the user's. Work down this list and stop at the first that works:
1. The accessibility snapshot: `click`, `fill`, `press_key` by uid.
2. The DOM: find the element with `evaluate_script` (portals, popups and grid cells often sit outside the accessibility tree), then click, type or press keys on it. `__av.pick` covers dropdowns.
3. How the repo's own E2E tests drive that component (search the test project for the component or its CSS class): they encode the waits and retries it needs.
4. The component's source: which event commits the value (blur, Enter, a click on the option, a debounce), then reproduce exactly that.
5. For set-up only (data a step needs, not the action it tests): the API with the app's login.

Write what worked into the app notes so the next run starts with it. If all five fail, the step is `fail`, cause `run`, with every approach you tried in `failure.diagnosis`. That is honest about whose problem it is, and it stays red until someone fixes the runner or the app.

**Before finishing, count.** Every step has a result; no `blocked` without a failed `needs` step; no `manual` the page didn't mark `human`; no step passed on data other than the run's own; every pass or fail has a `backend` with `request` and `setup`, and each mocked part a `why` and its calls. If any of these fail, go back and do the step.

## 5. Root cause and fix

A red step without a cause leaves the reader to start the investigation over. So once every step has a result, and before the final build, find out why each failure happens and propose the fix. Follow `references/root-cause.md`; in short:

1. **One analysis per issue**: every `product` failure (required), plus `run` and in-repo `env` failures the code can settle. Not `known` ones.
2. **Trace backwards** from the recorded evidence (failing check, API bodies, console, rows) to the line that produces the wrong value, and from there to the change that made it wrong: this branch or something older (`git blame`, the branch's diff against its base). Root cause is the decision in the code, not the symptom on screen.
3. **Prove it** the cheapest way that settles it: the run's own workaround, a local experiment (change, rebuild, repeat the failing check, then revert so the worktree is exactly as tested), a test, a data read. Record the proof and a confidence.
4. **Propose the fix**: list the real options, write the chosen one as a diff. One clear option: pick it yourself. A genuine trade-off, or a fix that changes a contract, stored data or what the user sees: use **`wsbaser:decide`** on all such issues at once; it researches, picks, and marks the few that need the owner.
5. Write `results/rca.json`. `finish.py` puts each root cause and fix on its steps; the page shows them under the failure and the **Copy fix prompt** carries them.

Give each issue to a subagent when there are several (they read code in parallel; run local experiments one at a time, since they share the worktree and the served build). Never leave product code changed, never commit: the page proposes, the fix prompt applies.

## 6. Finish, preview, publish

1. Write `results/run.json` (`scripts/scope.py` has already written its `env.target` and `scope`; keep them): run id, the run's record `suffix` when it has a per-run suffix (the audit checks created records against it), who ran it, start and end time, environment, builds, runner notes and `artifact` (the link you publish to; the page's **Copy fix prompt** buttons put it in the prompt they copy). Follow `references/results.md`. Step recordings sit on their steps, not here. For a re-run of only some steps, set `"partial": true`, so earlier results and their published files are kept. Set `"inProgress": true` for the publishes after each phase, and leave it out of the last one.
2. Build:
   ```bash
   python <skill-dir>/scripts/finish.py <workdir>
   ```
   Fix every `error:`. It checks that every referenced file exists, that every fail has a cause, that a step a `mock` workaround touched is not marked `real` and that every mocked step says why, that every `product` failure of this run has a root cause, and that nothing looks like a credential. It writes the page and `publish.json`.
   It also grades each step's evidence (`scripts/audit.py`, also runnable alone: `python <skill-dir>/scripts/audit.py <workdir>`; set `AV_CONTRACT_ENFORCED=1` to force the contract rule), marks `newlyFailing` / `newlyPassing` against the previous run, and writes `results/findings.json`. Read its `audit:`, `diff:` and `findings:` lines. A `product` failure takes `severity` (`wrong money`, `wrong state`, `wrong message`, `cosmetic`; default `wrong state`) from the step draft.
3. Preview the page locally in the headless browser. A local copy needs `<!doctype html><meta charset="utf-8">` prepended, and a local static server so the evidence paths resolve. Check:
   - the Results tab;
   - one passed and one failed step on the Run tab;
   - a screenshot opened in the viewer, zoomed;
   - a step's recording, which must play in real time.

   Fix what looks wrong once.
4. Publish to the **same artifact** with the Artifact tool:
   - `url` = the artifact link;
   - `file_path` = the built page;
   - `root` = the work folder;
   - `files` = the first batch from `publish.json`.

   Publish any further batches to the same `url` and `file_path` with the next `files` map. A batch can include `null` entries; they remove the earlier run's files. When `batches` is empty, publish the page alone.
5. After every batch succeeded: `python <skill-dir>/scripts/finish.py <workdir> --mark-published`. The next publish then sends only new or changed files. Batches stay under 12 MB; one 42 MB publish failed with ECONNRESET.

### 6a. Read the audit

Every `invalid` step is rerun or explained, never argued away; a run with any `invalid` step is **not a pass** on the Results tab whatever the step statuses say. `weak` steps are listed with their reason. Grades and reason codes: `references/evidence.md`, "Evidence audit". Newly failing steps are regressions against the previous run: look at them first.

## Picking the next family (`--next`)

With a module instead of a page, the catalogue chooses the page:

1. `python <skill-dir>/scripts/catalogue.py tests/acceptance/<module>/catalogue.md next [--families a,b] --layer <layer>` prints the best runnable family (`prepared` or `run`, lowest priority first) and its page. With none left it exits 2 with `no prepared or run family`.
2. Run that one page and stop. One family per run; a whole-module batch is not offered.
3. After the final publish: `python <skill-dir>/scripts/catalogue.py tests/acceptance/<module>/catalogue.md mark-run <family> <run-id>`.

Sign-off (Status `signed`, `Signed`) is the user's; never set it.

## 7. Report

Lead with the verdict and the link. Then, in a few lines:
- each AC: pass, fail or not complete, and for a pass that rests only on mocked steps, say so;
- the backend behind the run: how many steps real, set-up mocked and mocked, and for each mocked step the one-line why;
- every failure, with its cause and the one-line expected vs actual;
- for each analysed issue: the root cause in a sentence with its confidence, the proposed fix (`file:line`), whether it was verified, and any fix choice that waits for the owner;
- any `human` steps from the page, with what to check (there should be none of your own making);
- what was not verified, and why;
- the records the run created.

- newly failing and newly passing steps against the previous run, and the audit result (any `invalid` step makes the run not a pass);
- the findings by severity (`results/findings.json`), and for each: "Draft: Copy bug draft on the page".

For each `product` failure, offer to file a bug sub-task under the story (summary starting `Bug:`, with repro, expected, actual, the AC, the evidence link, the root cause and the proposed fix). Add it to `meta.knownIssues` and republish only after the user has filed it and says so. Filing a ticket is offered in the report and never done by this skill. Apply a proposed fix only when the user asks.

## What makes the evidence trustworthy

These principles shaped the page. Keep them when you adapt.

- **Proof of doing, proof of seeing, a way to check yourself.** The action trail and the recording show the step was done. The checks and screenshots show what was seen. Links to the created records let the reader look for themselves.
- **What the reader needs first, the rest one click away.** A reviewer reads a step in this order: did it hold, what went wrong, what was actually done, the proof, why, what to change. On the Run tab each step leads with its status, the summary and what went wrong; then "What the runner did" (the recorded actions beside the step's instruction, screenshots in place); then the checks (a passed step folds them into one line, a failed one shows only those that did not hold); then the proof screenshot with the step's recording, then the key API call. A failed step then shows its root cause and its proposed fix as two panels of their own, each in its own colour (red is only for what went wrong): the summaries and the Copy fix prompt button are visible, the trace, proof, patch and alternatives open on request. The rest of the trail (all API calls, data reads, console, records) is folded under the step and stays closed until the reader digs. The Evidence tab only regroups the same material for browsing.
- **Honest labels.** `asserted`, `observed` and `manual` tell the reader how much weight a pass carries, and `backend` (`request` and `setup`, each real or mocked, with the why) whether the server or a mock gave the answer. `retried`, `blocked` and `cause` stop a flaky or environmental problem from posing as a product verdict, or the other way round.
- **The reader's word wins.** Marks the user makes on the page override the automated ones, and a new automated run clears marks made against the old run.
