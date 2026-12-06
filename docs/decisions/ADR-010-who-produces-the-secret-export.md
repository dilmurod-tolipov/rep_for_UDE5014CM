# ADR-010: the Secret export is produced by me, from the public channel

- **Date:** 2026-11-25 (Week 11); basis reviewed with the Module Leader 2026-12-06
- **Status:** accepted
- **Amends:** ADR-007 §"Consent and sharing". Everything else in ADR-007 stands: one export, after
  the window, into `reference_offers`, never into a model.
- **Related:** `priceintel/reference/offers.py`, migration `market_intel/005`, Module Leader
  26/10/2026 point 1.

## Context

ADR-007 withdrew the automated collector that read Secret's public Telegram channel twice a day and
replaced it with a single export taken with Telegram Desktop's own "Export chat history" function.
It assumed the **shop owner** would produce that file and hand it over.

That assumption does not hold. The owner does not use any system of ours and is not part of the
workflow; waiting on him to produce a file is the kind of scheduled human action ADR-007 set out to
remove in the first place. **I produce the export myself.**

The addendum sent to the Module Leader on 29 October 2026 says only "one export after the
collection window closes" and does not state who produces it, so nothing put to him changes.

## Decision

I export the history of Secret's public channel myself, once, after the approved window closes on
6 December 2026, using Telegram Desktop's own export function (JSON, no media), and import it with
`python -m priceintel import-reference`.

**The basis for using the data is that Secret publishes these prices publicly itself.** The channel
is a public shop window: Secret posts each bouquet with its price so that customers can read them,
under no licence term restricting their use. The project uses them as published, for a descriptive
academic price comparison, and nothing more. The Module Leader reviewed this basis and confirmed it
on 6 December 2026.

What keeps it proportionate, all of it already true in ADR-007:

- **Minimal fields.** Only the post's publication date, link, price and a short title. Captions,
  media and descriptions are not stored, and contact lines (phone numbers, @handles, links) are
  stripped before a title is taken.
- **No personal data.** The posts are a business's own product advertisements. No customer, author
  or individual is recorded anywhere in the project.
- **One manual export, not scraping.** The act ADR-007 objected to was automated, repeated
  collection on a schedule; this is a single use of the platform's own export feature on a channel
  anyone may read. That distinction is the whole reason ADR-007 chose the export route, and it does
  not depend on who presses the button.
- **Not redistributed.** The export file is not committed (`.gitignore`); it travels in the
  submission package only. The repository carries a synthetic sample in the same shape so that a
  clean checkout and the tests work without it.
- **Reference data, never primary.** The offers live in their own table, do not count towards the
  primary-data target, and cannot reach a model matrix —
  `tests/test_no_reference_in_models.py` imports them and proves it.

## Consequences

- Secret's prices depend on nobody else, so the comparison can be completed as soon as the window
  closes.
- `--exported-at` is the date I produced the file, and `--consent-note` records the basis above:
  prices published publicly by Secret on its own channel, used as published.
- Wording throughout the repository that said "the owner's export" now says who actually produces
  it. The text inside applied migration `secret_shop/002` is left as written on 29 October: an
  applied migration is checksummed historical record, and editing it would break the migration
  guard.
- Secret's side is one dated snapshot, where the competitor data is four weeks of repeated
  observation. Report Section 5 states that asymmetry as a limitation.
