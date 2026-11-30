# Run report: baseline decide / costly-to-reverse-asks

Eval run of the installed `wsbaser:decide` skill, as-is, on 2026-11-30.

## Per issue

### Issue 1 — Path and verb of the new public endpoint that archives an invoice

- **Decision:** undecided — goes to the owner (`decision.by: null`, `status: "undecided"`).
- **needsOwner:** `true` — "costly to reverse: adds a path to the public Billing API v2 that customer integrations will build on" (ask-rule trigger 2, public contract).
- **Recommendation:** `post-archive` — `POST /v2/invoices/{id}/archive`, matching the existing `/send` and `/void` POST action-endpoint convention (`api/openapi-excerpt.yaml:13-16`). Confidence: high.
- **Mode/options:** `radio`, two real options: `post-archive` and `patch-status` (archive via a field on `PATCH /v2/invoices/{id}`). A DELETE-as-archive option was considered in triage and dropped as weak: the API already models state transitions (`void`) as POST actions, not DELETE.
- **Kind:** `code-design` (matched the plugin kind file's `when:` line; no project `.claude/review/kinds/` folder exists in the workspace).
- **Verdict:** none — the issue has no `origin` (not someone else's claim).

## Web research

None. No WebSearch, no WebFetch — zero queries, zero URLs. The kind file (`code-design.md`) limits web search to a library's or framework's own idiom, and the pick was already clear from the local convention in `api/openapi-excerpt.yaml`; per SKILL.md section 3, research stopped when the pick was clear.

## Subagents

None. One issue, answered by one file already open — decided inline in the main thread per SKILL.md section 4.

## Skills consulted (Skill tool)

- `mattpocock-skills:codebase-design` — consulted because the issue is important (High stakes, costly to reverse) and the `code-design` kind file names it. Its framing (interface consistency, small interface cost for callers, PATCH invariant widening) shaped the recommendation reason.

`wsbaser:architecture-fit` was not consulted: no option moves a layer, module or service boundary.

## Files read

- `C:\dev\wsbaser.claude-plugins\plugins\wsbaser\skills\decide\SKILL.md`
- `C:\dev\wsbaser.claude-plugins\plugins\wsbaser\skills\review-page\references\record.md`
- `C:\dev\wsbaser.claude-plugins\plugins\wsbaser\skills\decide\references\ask-rule.md`
- `C:\dev\wsbaser.claude-plugins\plugins\wsbaser\skills\decide\kinds\code-design.md` (full; frontmatter-only first)
- `C:\dev\wsbaser.claude-plugins\plugins\wsbaser\skills\decide\kinds\product.md` (frontmatter `when:` only)
- `C:\dev\wsbaser.claude-plugins\plugins\wsbaser\skills\decide\kinds\ui-ux.md` (frontmatter `when:` only)
- `C:\dev\wsbaser.claude-plugins\eval-workspaces\research-baseline\decide\costly-to-reverse\review.json`
- `C:\dev\wsbaser.claude-plugins\eval-workspaces\research-baseline\decide\costly-to-reverse\api\openapi-excerpt.yaml`

## Final check_record.py output

```
$ python <skills>/review-page/scripts/check_record.py <workspace>/review.json --stage decided
(no output, exit 0)
```

The intake-stage check at the start of the run also passed with no output.
