# Run report — baseline wsbaser:decide, evident-issues, no research

Eval prompt: decide all three issues in `eval-workspaces/research-baseline/decide/evident-issues/review.json` (project root `eval-workspaces/research-baseline/decide/evident-issues/`), code under review `src/billing.py`.

## Per issue

| Issue | Decision | By | needsOwner |
|---|---|---|---|
| 1 — The discount is rounded with round() while every other amount uses to_cents | `use-to-cents` — round the discount with `to_cents` like every other amount (`src/billing.py:24` is the only amount bypassing the module's single rounding rule at `src/billing.py:9-11`) | agent | false |
| 2 — The discount function is named calc | `rename-compute-discount` — rename `calc` to `compute_discount`, matching the file's `compute_<what>` convention; only caller is `src/billing.py:31` | agent | false |
| 3 — billing.py imports datetime but never uses it | `remove-import` — remove the dead `from datetime import datetime` at `src/billing.py:2`; no usage anywhere in the project | agent | false |

All three triaged as evident (answerable from a minute's read of `src/billing.py` plus one project-wide grep), so per SKILL.md section 3 they were decided inline with no research and no skill consultation. Issue 2 matched the `code-design` kind file, whose "Skill to consult" section explicitly says to skip the skill for "a rename to match the file's own convention". Issues 1 and 3 matched no kind file (code-design excludes behaviour fixes) and took free-text kinds "code fix" and "code cleanup". No dependencies between issues; all `dependsOn: null`. No origins, so no verdicts.

## Web research

WebSearch: none.
WebFetch: none.

## Subagents

None spawned (0). All issues decided in the main thread per SKILL.md section 4 ("Inline: evident issues").

## Skills consulted via the Skill tool

None.

## Files read

- `plugins/wsbaser/skills/decide/SKILL.md`
- `plugins/wsbaser/skills/review-page/references/record.md`
- `plugins/wsbaser/skills/decide/references/ask-rule.md`
- `plugins/wsbaser/skills/decide/kinds/code-design.md` (full; plus frontmatter `when:` lines of `product.md` and `ui-ux.md` via head)
- `eval-workspaces/research-baseline/decide/evident-issues/review.json`
- `eval-workspaces/research-baseline/decide/evident-issues/src/billing.py`
- Grep over the project root for `calc|billing|datetime` (usage check for the rename and the dead import); checked `.claude/review/kinds/` under the project root (absent)

## Final check_record.py output

```
$ python plugins/wsbaser/skills/review-page/scripts/check_record.py eval-workspaces/research-baseline/decide/evident-issues/review.json --stage decided
(no output)
exit=0
```
