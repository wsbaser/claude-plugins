---
when: the reader will ask why the code under discussion exists, and history names the commit, PR, ticket or comment that introduced it
---

# Provenance

## When it fits

Use it when the issue is about code whose reason for existing is not obvious from reading it: the owner's first question will be "why did we implement this in the first place?", and the answer is in history, not in the code. Build it from what `git log -S` or `git blame` on the cited lines actually returns, plus the PR, ticket or review comment those commits point at. Do not use it for code introduced by the change under review itself (its reason is the review), and never fill it from memory: every item is something you looked up.

## How to build it

Block: `{ "form": "provenance", "items": [ { "kind": "commit" | "pr" | "ticket" | "comment", "ref": "a3f81c2", "summary": "TICKET-42: retry transient gateway errors with a fixed delay", "url": "https://..." } ] }`.

- `kind` says what the pointer is; `ref` is its short name (abbreviated hash, PR number, ticket key, comment author and date).
- `summary` is one line saying what that item contributes: the commit subject, the PR title, the sentence of the comment that asked for this.
- `url` is the Azure DevOps or GitHub link for a PR, ticket or comment; empty for a local-only commit.
- Order items from the origin outward: the commit that introduced the lines, then the PR that merged it, then the ticket or comment that asked for it. Two or three items answer the question; a full history does not belong here.

## On the page

A compact list, one line per item, at the end of the explanation and outside any fold: it is short, and it is the only pointer to why the code exists. Markup: `<div class="prov">`, a small heading (`.ph`, same style as the recommendation box's `.rh`: `--fs-xs`, uppercase, `--muted`), then one `<p class="prov-row">` per item: the kind as a muted word, the `ref` in `--font-mono`, the summary as plain text, and the `url` as a link shortened like any other source (host and last segment, full URL in `title`). No nested `<div>`. On a decision page it renders inside the issue's explanation exactly like this; the copied decision text and the DOM contract are untouched by it.
