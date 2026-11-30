# Run report: baseline decide / ui-question-gets-mockups

Eval prompt: decide how the cost field on the product card (src/ProductCard.tsx) should be shown; record at eval-workspaces/research-baseline/decide/ui-cost-field/review.json, stage intake -> decided.

## Per issue

### Issue 1 — How the cost field on the product card should be shown

- **Kind:** ui-ux (matched `kinds/ui-ux.md`, `when: the issue changes what a user sees or does on a screen`)
- **Stakes:** Medium — purchasing staff in Iceland and Germany misread an unlabelled raw price (no currency, no unit); per piece vs box of 100 is a 100x error
- **Mode:** radio, 3 real options, each with one `ui-mockup` block (same card, same data, numbered pins per the `ui-mockup` form)
  - `locale-code` — format in the viewer's locale with the ISO currency code and the unit ("1.234,50 EUR / box of 100")
  - `locale-symbol` — same but with the currency symbol ("1.234,50 € / box of 100")
  - `fixed-explicit` — one fixed explicit string for every viewer ("EUR 1,234.50 / box of 100")
- **Decision:** `locale-code`, **by: agent**, status decided
- **needsOwner:** false (ask-rule: clear winner on the evidence, one-commit revert, not a product-scope call, confidence medium not low)
- **Recommendation confidence:** medium; unverified list carries the Maersk claim (page 404, search summary only), the viewer-locale assumption, and the exact `currencyDisplay: "code"` output not shown on the opened MDN page

## Web research

Used: yes.

- WebSearch (1 query): `UX best practice displaying currency amounts international users ISO code vs symbol locale formatting` (standard mode)
- WebFetch:
  - https://designsystem.maersk.com/content/currency-and-pricing/ — **404**, not cited in sources
  - https://learn.microsoft.com/globalization/locale/currency-formats — opened, cited
  - https://polaris.shopify.com/foundations/formatting-localized-currency — **301 redirect** to generic Polaris API docs, abandoned, not cited
  - https://developer.mozilla.org/en-US/docs/Web/JavaScript/Reference/Global_Objects/Intl/NumberFormat — opened, cited

## Subagents

None. Single issue; decided inline in the main thread per SKILL.md section 4 ("Inline: evident issues and local questions...", "Never one subagent per issue").

## Skills consulted via the Skill tool

- `impeccable` (as `kinds/ui-ux.md` directs). Ran its context launcher (`impeccable.cmd context --target src/ProductCard.tsx`: NO_PRODUCT_MD, scoped request proceeds on code) and its detector (`impeccable.cmd detect --json src/ProductCard.tsx` -> `[]`, empty result on the one scanned file). Assessment ran inline as the delegated-run path in its critique reference allows (single-context, delegated read-only consultation; no snapshot persisted). Its Operate-mode critique (scanability, error prevention, Nielsen heuristics 2 and 5) reshaped the options: every option carries the unit, and the explicit locale-correct form was rated best for comparing supplier costs.

## Files read

- C:\dev\wsbaser.claude-plugins\plugins\wsbaser\skills\decide\SKILL.md
- C:\dev\wsbaser.claude-plugins\plugins\wsbaser\skills\review-page\references\record.md
- C:\dev\wsbaser.claude-plugins\plugins\wsbaser\skills\decide\references\ask-rule.md
- C:\dev\wsbaser.claude-plugins\plugins\wsbaser\skills\decide\kinds\code-design.md (frontmatter `when:` only)
- C:\dev\wsbaser.claude-plugins\plugins\wsbaser\skills\decide\kinds\product.md (frontmatter `when:` only)
- C:\dev\wsbaser.claude-plugins\plugins\wsbaser\skills\decide\kinds\ui-ux.md (full, matched)
- C:\dev\wsbaser.claude-plugins\plugins\wsbaser\skills\report-design\forms\ui-mockup.md
- C:\dev\wsbaser.claude-plugins\eval-workspaces\research-baseline\decide\ui-cost-field\review.json
- C:\dev\wsbaser.claude-plugins\eval-workspaces\research-baseline\decide\ui-cost-field\src\ProductCard.tsx
- C:\Users\AlekseiVolkov\.claude\skills\impeccable\reference\critique.md
- C:\Users\AlekseiVolkov\.claude\skills\impeccable\reference\critique-rubric.md

No project `.claude/review/kinds/` or `.claude/review/forms/` overrides existed in the workspace.

## Final check_record.py output

```
> python <skills>/review-page/scripts/check_record.py <workspace>/review.json --stage decided
(no output)
EXIT:0
```

(Intake check at the start also passed with no output.)
