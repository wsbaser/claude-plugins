---
when: the issue is which business rule a module must follow: a treatment the standard leaves open, sources that disagree, code that departs from a standard, or a user expectation without a document
---

# Business rule

## Signals

The issue states a rule about what the system must compute, store or show, and the question is which rule is correct for this product, not how to code it. Typical points: a standard that allows several methods (costing formula, rounding, when a value is recalculated), two sources that give different numbers, code that does something other than the standard says, an expectation users have that no document states.

## Research

- Read the rule's sources as cited in the issue (law, standard, authoritative examples) and the code lines the issue names. Quote the paragraph that allows or forbids each option.
- Look up how the leading products in the domain document the same behaviour, in their official manuals; this is what users will expect.
- Work one small example through each option, with the numbers, so the owner sees what changes for the user.

Keep each link for `recommendation.sources`.

## Skill to consult

`wsbaser:explain-domain` when the installed skill list has it and the owner may not know the domain term.

## Attributes and options

Every option carries these attributes:

- **Allowed by**: the law or standard paragraph that permits it, or "not allowed" with the paragraph that forbids it.
- **What the user sees**: the numbers of the worked example under this option.
- **Code today**: whether the code already does this (agrees), does something else (differs) or has nothing (missing).

An option the law or a standard forbids may be listed only to show it is rejected. `needsOwner` is true for every policy choice and for every case where the code differs and it may be deliberate.
