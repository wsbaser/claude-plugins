# Root cause and fix

A failed step tells the reader *that* the ticket isn't done. This part tells them *why*, and what to change. The person deciding whether to close the ticket should leave the page knowing which line is wrong, how sure the runner is, and which change it recommends. The **Copy fix prompt** button then hands all of that to a fresh session, so the fix starts from the analysis instead of repeating it.

## What gets analysed

- One analysis per **issue**, not per step: steps that share an `issue` title share one root cause.
- Every `product` failure. Required: `finish.py` refuses a final build where a `product` step of this run has no root cause.
- A `run` failure when the code can settle whether the app or the page is wrong. Usually it can, and the answer often turns the failure into a correction or a `product` failure.
- An `env` failure whose cause lives in the repo (a config value, a missing migration, a seed script). Leave out an `env` failure that is purely the environment's (an expired account, a server down).
- Not `known` failures: a filed issue already owns them.

## 1. Trace backwards from the evidence

Start from what the run recorded: the failing check's expected and actual, the API exchange with its bodies, console errors, the database rows on a local run, the screenshot. Then walk back one hop at a time, from the symptom to the code that produced it, and from that code to the decision that made it wrong.

- **Locate the layer first.** The API response tells you which side is wrong. Right data in the response but wrong on screen: frontend (mapping, binding, formatting). Wrong data in the response but stored right: the read path. Stored wrong: the write path. Rejected request: the request the frontend built, or the contract.
- **Read the code, don't guess from names.** Open the file behind `failure.where`, the component, the handler, the mapper. Follow the actual value through the calls.
- **Ask why until you reach a decision.** "The toast shows `ERR_STOCK_ENTRY_CONSUMED`" is the symptom. "`ValidationMessageService` has no entry for that code" is closer. "PR 4237 renamed the code in the backend; the frontend map still has the old name" is the root cause: a change someone made, and the place where the two sides stopped agreeing.
- **Find where it came from.** `git log -p` / `git blame` on the lines, and the branch's diff against its base (`git diff <base>...HEAD -- <path>`), say whether the ticket's own work introduced it or it was already there. That matters to the reader: a regression from this branch belongs to the ticket; an old defect may not.
- **Check the neighbours.** The same mistake often sits next door (the other dialog that uses the same component, the other enum mapping). Name them in the root cause; the fix should cover them or say why not.

## 2. Prove it

A root cause is a claim. Give it the cheapest proof that settles it, and say what the proof was.

| Proof | When |
|---|---|
| The run's own workaround | The run already patched around the failure (a temporary code change, an in-page request patch) and the step then passed. That is an experiment; cite it. |
| A local experiment | The run is local (or a local build is already serving). Make the candidate change in the worktree, rebuild, repeat the step's failing check in the browser or with `__av.api`, then **revert** and confirm `git status` shows the worktree as it was. Keep the `git diff` of the change before reverting: it becomes the proposed patch. |
| A test | The repo has tests for that code: a failing test that the change makes pass proves both. Run it, don't commit it. |
| A data read | On a local run, the rows say whether the write or the read is wrong. |
| Code reading only | Nothing above is available. Say so; confidence is then at most `medium`. |

Never leave the worktree changed, never commit, never push. The branch stays exactly the build the run tested; the page proposes the fix, it doesn't apply it.

`confidence`: `high` when an experiment or a test confirmed it, `medium` when the code clearly shows it but nothing ran, `low` when it's the best explanation found but something doesn't fit. Say what doesn't fit.

## 3. Propose the fix

List the real ways to fix it, usually one to three. Typical pairs: fix the source vs adapt the consumer; a narrow fix for this screen vs fixing the shared component; change the frontend vs change the contract. For each, note the files it touches, the effort and the risk (what else uses that code). Never add a weak option to make a choice look fair.

Then pick:

- **One real option, or one that clearly beats the rest** (cheap to undo, no product question in it): pick it yourself and give the reason in a sentence.
- **Two or more real options with a genuine trade-off**, or a fix that changes a contract, stored data or what the user sees beyond what the AC asks: use the **`wsbaser:decide`** skill (below). It sizes the research, consults the skill that fits (code design, UI/UX, product) and decides whether the owner must choose.

Write the patch for the chosen option as a unified diff, ideally the `git diff` you kept from the experiment. Keep it to this failure, in the repo's own style, and include the neighbours the root cause named. When the fix spans repos (frontend and backend), give one diff per repo. If no fix can be proposed (the cause is outside the code, or the analysis didn't get far enough), say why in `notProposed` instead of inventing one.

### Using wsbaser:decide

`decide` works on a `review.json` (the review-page record; field names in `<skills>/review-page/references/record.md`, where `<skills>` is the parent folder of this skill's directory). Batch every issue that needs it into one record:

```json
{
  "schema": 1,
  "review": { "id": "s7c1-5460-fixes", "title": "Fixes for S7C1-5460 acceptance failures", "round": 1 },
  "issues": [
    { "id": "bill-dialog-crash", "title": "Bill dialog crashes on open (unknown component parameters)", "round": 1, "origin": null }
  ]
}
```

Save it as `<workdir>/rca/review-<id>/review.json`, then invoke the skill with the path and, as context, per issue: the root cause, the evidence and `file:line` references, the candidate fixes you found with their diffs, and the ticket's ACs. `decide` fills `options`, `recommendation`, `stakes`, `needsOwner` and `needsOwnerReason`. Copy them into `fix`: its options become `fix.options` (dispute options left out), the recommendation becomes `chosen` and `reason`, and `needsOwner` / `needsOwnerReason` carry over. Write the diff for the recommended option if it isn't one you already have.

When `needsOwner` is true, the page still shows the recommendation, marked as waiting for the owner, and the fix prompt asks the fixer to confirm the choice before applying it. If `decide` isn't installed, pick with the same judgement and say in `reason` that you decided without it.

## Write it to be read at a glance

The page shows three panels per failure: **What went wrong** (red: expected, actual), **Root cause** (neutral: summary, the numbered trace from symptom to source, then Origin / Elsewhere / Proof / Code rows) and **Proposed fix** (blue: summary, the patch, then Why this / Verified / Instead of rows and the Copy fix prompt button). The Results tab shows the summaries as Root cause and Fix rows under Expected and Actual. So:

- `rootCause.summary` and `fix.summary` are what most readers read and nothing else. One or two plain sentences each; the summary names the defect, the fix summary names the change.
- Each `chain` entry is one hop, one sentence, evidence in it. The first entry is the symptom, the last the source; the page marks both.
- Write file references as `path/File.ext:line` in the text; the page sets them as code. Use `<code>` for identifiers (`<code>IsReadonly</code>`).
- Don't repeat the expected/actual in the root cause, or the root cause in the fix: each panel says its own thing.
- `verified` states what was run and what it showed. If nothing ran, leave it empty; the page then says "Not verified by running it".

## Severity

Give each `product` step draft a `severity`: `wrong money`, `wrong state`, `wrong message` or `cosmetic` (default `wrong state`). It orders the findings and goes into the bug draft; issues shared by several steps take the worst.

## results/rca.json

One entry per analysed issue. `finish.py` copies `rootCause` and `fix` into `failure` on every step the entry names (by `issue` title, or by `steps`).

```json
[
  {
    "issue": "Bill dialog crashes on open (unknown component parameters)",
    "steps": ["0.2"],
    "rootCause": {
      "summary": "The payment-method select passes two parameters InputSelectComponent doesn't declare, so Blazor throws when the form renders.",
      "chain": [
        "New on the bill list opens the error screen instead of the form (0.2, screenshot 1)",
        "AppErrorBoundary caught InvalidOperationException: InputSelectComponent has no property 'ValueExpression' (console)",
        "PurchaseInvoiceSliderDialog.razor:333 passes ValueExpression and IsDisabled",
        "InputSelectComponent declares IsReadonly and ValueFieldName instead (InputSelectComponent.razor.cs:41-58)"
      ],
      "origin": "Introduced by this branch: commit ed5dbc04b added the select, written against the InputSelect API of another library.",
      "where": ["7c.FrontEnd.Shared/Modules/Expenses/Pages/PurchaseInvoice/Dialogs/PurchaseInvoiceSliderDialog.razor:333"],
      "neighbours": "No other caller passes these parameters (searched the solution).",
      "proof": "The run's workaround razor-param-fix (drop ValueExpression, rename IsDisabled to IsReadonly) made the form open; every later step ran on it.",
      "confidence": "high"
    },
    "fix": {
      "summary": "Drop ValueExpression and pass IsReadonly instead of IsDisabled on the payment-method select.",
      "options": [
        { "id": "A", "label": "Use the component's own parameters at the call site", "why": "One-line change; matches every other InputSelectComponent use." },
        { "id": "B", "label": "Add ValueExpression and IsDisabled to InputSelectComponent", "why": "Widens a shared component for one caller; two names for one thing." }
      ],
      "chosen": "A",
      "reason": "A fixes the caller that is wrong; B grows a shared API to accept a mistake.",
      "needsOwner": false,
      "needsOwnerReason": "",
      "verified": "Applied in the worktree, step 0.2 re-checked: the form opens and the draft saves. Reverted; git status clean.",
      "diff": "--- a/7c.FrontEnd.Shared/.../PurchaseInvoiceSliderDialog.razor\n+++ b/...\n@@ -330,7 +330,6 @@\n-    ValueExpression=\"() => Model.PaymentMethod\"\n-    IsDisabled=\"@IsReadOnly\"\n+    IsReadonly=\"@IsReadOnly\"\n"
    }
  }
]
```

| Field | Rule |
|---|---|
| `affects` | Optional list of other families this root cause also breaks. Carried onto the failure and into the finding's `families`. |
| `issue` / `steps` | At least one. `issue` matches the steps' `issue` title exactly; `steps` lists ids. Both together: the union. |
| `rootCause.summary` | Required. One or two sentences naming the defect and why it happens, not the symptom. |
| `rootCause.chain` | Symptom first, cause last, one hop per entry, each with its evidence (`file:line`, a request, a row). |
| `rootCause.origin` | Where it came from: this branch (commit), an earlier change, a contract mismatch between repos. |
| `rootCause.where` | `file:line` list. The first entry replaces `failure.where` when that is empty. |
| `rootCause.proof` / `confidence` | Required. `confidence` is `high`, `medium` or `low` (see "Prove it"). |
| `fix.summary` | Required unless `notProposed` says why there is no fix. |
| `fix.options` / `chosen` / `reason` | `chosen` names one of `options` when options are given. |
| `fix.needsOwner` / `needsOwnerReason` | From `decide`'s ask rule; a reason is required when true. |
| `fix.verified` | How the fix was shown to work, or empty. Never claim it without having run it. |
| `fix.diff` | Unified diff of the chosen option, one block per repo (prefix each with `# repo: <name>` when there are several). |
