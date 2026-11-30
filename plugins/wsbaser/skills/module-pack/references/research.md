# Researching how a module must work

The harness is only as good as its idea of "correct". Rules read from the code test that the code does what it already does; they never catch a business violation. So the rules come first, from outside the code, and the code is checked against them. This research is the most important step of the pack: do it exhaustively, not to a time limit.

Two files hold the result, both in the FE repo under `tests/acceptance/<module>/`:

- `domain/dossier.md`: everything collected, per functional area, with exact references.
- `rules.md`: the Scope list and the rule table derived from the dossier.

## 1. Scope: the functionality under test

Research follows the functionality being tested, not the whole domain. Before searching, list the functional areas:

- Read the module's code (endpoints, handlers, calculation folders, pages, dialogs), its specs and tickets, and what the user said this run is about.
- Write each area as a Scope bullet in `rules.md`: `- <area-id>: what it does`, for example `- stock-receipt: receiving goods and creating cost layers`. Include areas the domain requires that the code lacks; they become `missing` findings.
- Show the list to the user and let them add, drop or narrow areas. An area is dropped only with their consent.

## 2. Collect, per area

Research every area on its own, in parallel where you can: one subagent per area, each given the area, the question list below, the source ladder and the dossier section format. Run every research subagent on the Fable model (`model: "fable"` in the Agent tool); if that model is not available, use the most capable one that is and say so in the report. Each subagent returns its dossier section; you merge them and remove duplicates. Checking the code against the rules (step 4) needs no particular model.

### Source ladder

Search the web and the project's documents, in this order of authority. Record every source in the dossier's **Sources read** table with a ref (`S1`, `S2`, ...), its link or location and the date read.

1. **Law and regulation** that applies in the module's market (tax, labour, accounting acts). Ask the user which countries apply.
2. **Standards**: accounting and reporting standards (IFRS/IAS, US GAAP/ASC, the national GAAP), industry standards (GS1 for item identity, ISO for units and currencies).
3. **Authoritative guidance**: the standard setter's or a Big Four firm's illustrative examples, regulator guidance, published textbook examples.
4. **Established practice**: how the leading products of the domain document the same behaviour, in their official manuals. At least three products. Practice shows what users will expect; it is not a standard.
5. **The users' expectations**: what the product's own specs, tickets, help pages and the owner say users rely on.

A forum post, a blog without sources or your own memory is never a source. Open and read the document itself; a search-result snippet is not a reading.

### Questions to answer for every area

- **Definitions**: every domain term the area uses, with its definition (dossier Glossary).
- **What must always hold?** Conservation (quantities, money, debits equal credits), totals equal the sum of their lines, a reversal restores the prior state, history is not rewritten.
- **What do the sources allow, require or forbid?** Allowed and forbidden methods, measurement rules, when a value must be written down or may be reversed, rounding and precision, required disclosures and reports.
- **Lifecycle**: what happens on create, change, cancel, reverse, close and reopen, and in which order documents may arrive.
- **Edge cases**: zero, negative and partial quantities, back-dated and late documents, returns, period close, currency and unit conversion, concurrent changes.
- **Worked examples**: every published example with numbers, with its exact reference. These become oracle rows.
- **What will a user check by hand?** The figure on a report, the balance after a posting, the number on a document: the result must match the user's own arithmetic by the standard method.
- **Known pitfalls**: errors the guidance or the product manuals warn about.

For example, an inventory costing area: IAS 2 allows FIFO and weighted average and forbids LIFO; cost of purchase includes duties and transport and deducts discounts; stock is measured at the lower of cost and net realisable value, and a write-down is reversed only up to the original cost; weighted average may be recalculated per receipt or per period (a policy choice, so an owner question).

### When an area is done

An area is finished only when all of these hold:

- every question above has an answer with a source ref, or an entry under **Searched and not found**;
- every rung of the source ladder was searched, and the dossier says so even where a rung had nothing;
- two further searches with different wording brought no new rule (saturation);
- a second pass read the area's code and found no behaviour without a rule (each such behaviour gets a rule or an owner question).

## 3. Derive the rules

Turn the dossier into rows of the `rules.md` table: one testable sentence per rule, its area, and in **Source** the dossier ref with the paragraph (`S2 §25`). A rule from a user expectation cites where it was stated. Every area ends with at least one rule.

## 4. Check the code against each rule

For each rule, read the code that does it and fill **Code** with `agrees`, `differs`, `missing` or `unknown`, followed by `file:line`. `differs` and `missing` are findings (business violations): report them, keep the rule as the source says, and never edit product code. A test written for a `differs` rule is expected to fail.

## 5. What goes to the owner

Send a rule to the owner through `/wsbaser:review-page` when any of these is true:

- the source allows more than one treatment (a policy choice);
- sources disagree, or a source is unclear for this case;
- the code differs from the source and it might be a deliberate product decision;
- the rule comes from a user expectation, not a document;
- no source was found for a rule that seems needed (everything under **Searched and not found**).

Do not send what a source settles: those are `standard`.

Hand review-page all such points at once, as caller-supplied issues (one point per rule, id `BR-<n>`, kind `business rule`), with the review id `<module>-business-rules` and pointers to `rules.md`, `domain/dossier.md` and the code lines. Each point states the rule, the options the sources allow, what the code does today and what each option means for the user's numbers. Wait until review-page returns `Review settled`. For each decision, write the chosen rule into the table with Decision `owner <review-id>#<issue-id>`, and put the review link under **Open questions**. Points still unsettled stay `open`, and the pack is not ready.

If an owner's decision contradicts a law or a standard's requirement, keep the decision, add a sentence to the rule saying which requirement it departs from, and name it in the report.

## 6. How each rule is verified

| Layer | Use when | Verified by |
|---|---|---|
| L1 golden | the rule produces numbers a worked example or calculator can give | `L1 <oracle source id>` |
| L2 invariant | the rule holds for every input of the pure core | `L2 <test method>` in `<Module>InvariantTests.cs` |
| L3 API/SQL | the rule is about stored state, postings or reversals | `L3 <what to check>`; the catalogue names the rule id |
| L4 UI | the rule is about what the user sees or is warned about | `L4 <what to check>`; the catalogue names the rule id |

One rule may use several layers. `acceptance-catalogue`'s coverage check fails until every L3 and L4 rule id is named in a family's Coverage bullet.
