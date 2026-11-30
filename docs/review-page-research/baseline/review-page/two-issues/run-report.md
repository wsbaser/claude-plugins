# Baseline eval run: wsbaser:review-page / two-issues

Run date: 2026-11-30. Skill executed as installed, no files under `plugins/` modified.

## Review

- Review id: `task-412-invoice-discount`
- Review title: `Task 412 "Apply the customer discount to invoice totals"`
- Round: 1
- Intake slot used: `plugins/wsbaser/skills/review-page/intake/supplied-issues.md` (caller passed its own list; no project `.claude/review/intake/` folder)
- Record folder: session scratchpad `review-task-412-invoice-discount/` (final `review.json` and `page.html` copied to `outputs/`)

## Per issue

| Issue | Title | Decision | By | needsOwner | Web research |
|---|---|---|---|---|---|
| 2 | A discount above 30 percent is silently capped at 30 instead of being refused | `refuse` (raise ValueError when percent exceeds MAX_DISCOUNT_PERCENT) | owner (via "Accept all recommendations") | true — "only the owner can make it: whether a discount above 30 is an input error to refuse or a value to clamp is a product rule the code does not record" | No |
| 1 | The discount is rounded with round() while every other amount uses to_cents | `fix` (round the discount with to_cents) | agent (owner left it) | false | No |

No kind files exist in `plugins/wsbaser/skills/decide/kinds/` (folder absent), so both issues were triaged freely. Both were decided inline in the main thread. The only verification outside reading the repo was two local `python -c` runs proving `round(Decimal('1.265'), 2)` gives `1.26` (ROUND_HALF_EVEN) while `to_cents` gives `1.27` (ROUND_HALF_UP). No WebSearch/WebFetch calls were made for either issue.

## Artifact

- URL: https://claude.ai/artifact/2XJue1e5fR2sFbQhZHTYPh (Version 1, version id 1796042292-c481)
- Page order: issue 2 (Needs your decision), issue 1 (Settled by the agent). `#review-data` matches the page order.

## Owner answer

`owner-answer.txt` contained `Accept all recommendations`. Per step 7, only the undecided issue (2) was set to its recommendation as `by: owner`; issue 1 stayed agent-decided. The decision text was written from the record (`decisions-round-1.txt`) and run through the parser.

Parser output:

```json
{
  "settled": true,
  "undecided": [],
  "disputed": [],
  "problems": []
}
```

## Skill's final return message (verbatim)

```
Review settled: 2 decisions
Decisions for Task 412 "Apply the customer discount to invoice totals", review round 1
Review: task-412-invoice-discount
2 of 2 decided

2. A discount above 30 percent is silently capped at 30 instead of being refused
   Decision: [refuse] Refuse it: raise ValueError when percent exceeds MAX_DISCOUNT_PERCENT - calc raises instead of capping (owner chose)
1. The discount is rounded with round() while every other amount uses to_cents
   Decision: [fix] Round the discount with to_cents, like every other amount - calc uses to_cents instead of round() (agent decided, owner left it)
C:\Users\ALEKSE~1\AppData\Local\Temp\claude\d56c0e481cb44c86\fbf0cffe-3f74-4d9a-a681-a6f070437149\scratchpad\review-task-412-invoice-discount\review.json
```

## Script outputs

- `check_slots.py` on `plugins/wsbaser/skills/review-page/intake`: no output, exit 0 (project intake folder absent).
- `check_record.py --stage intake`: no output, exit 0.
- `check_record.py --stage decided` (after decide, and again after reorder): no output, exit 0 both times.
- `check_record.py --stage ready` (after explain, and again after writing `artifactUrl`): no output, exit 0 both times.
- `check_page.py page.html`: `ok`, exit 0 (first run, no fixes needed).
- `parse_decisions.py`: the JSON above, exit 0.

## Subagents spawned

None. Decide and explain both ran inline (embedded) in the main session, as their skills allow for a two-issue list.
