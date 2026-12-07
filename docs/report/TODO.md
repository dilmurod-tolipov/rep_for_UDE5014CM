# What the report still needs

The report is `docs/report/final-report.md`; the submitted PDF is built from it by
`python tools/build_report.py --commit <hash> --submitted "<date, time>"`.

## Done

| # | Item | When |
|---|---|---|
| 1 | Collection window closed; final dataset — 51 assessed runs, 88,583 observations | 6 Dec |
| 2 | Secret's channel exported and imported — 120 distinct in-window offers | 7 Dec |
| 3 | Q2 answered; every figure in the report re-run on the final data | 7 Dec |
| 4 | Reference rows added to the committed snapshot, so the repo reproduces Q2 | 7 Dec |
| 5 | Clean-checkout verification: 335 tests, replay, refresh, dashboard over HTTP | 7 Dec |
| 6 | Trimmed to ~3,800 words; ER diagram in Appendix C | 7 Dec |

## Left for you, at submission

1. Rebuild the PDF on the day you submit, so the cover page carries that date:
   `python tools/build_report.py --commit <final hash> --submitted "14 December 2026, 18:00, Asia/Tashkent"`
2. Open `docs/report/final-report.pdf`, check the first page, upload it to the LMS.
3. Prepare for the viva.

## Non-blocking, before submission

- **Word budget.** Sections 1-6 are **4,188** words against "approximately 3,500" - Section 3 grew
  when Q2 landed and is now the long one. Trim Section 3's method restatement and Section 6's
  conclusion before the AI declaration, which carries a full mark.
- **Figures.** Decide which of the six SVGs in `docs/analysis/figures/` go into the PDF. The brief
  requires clearly labelled visualisations in Section 3 and penalises unanalysed screenshots, so each
  one included must be referred to in the text.
- **Appendix A** is a reproduction of `docs/evidence-register.md`; regenerate it after the final
  commit so the four hashes and test counts match.
- **PDF build.** First page must be the cover page. A missing or unclear mandatory cover-page field
  caps the report at 10/20; a missing or invalid repository URL or final commit hash is 0/100 overall.
- **Built after cp4 (ADR-009):** the `secret_shop` operational core with synthetic fixtures, and
  dated `shop_delivery_terms`. Two things remain owed in the report: `shop_delivery_terms` is
  still **empty** until each competitor's delivery page is read and recorded with
  `record-delivery-terms`, and `product_matches` is deliberately not built (ADR-009 gives the
  reason, and Section 2 says so).
- **Still not built, and a statement is owed in Section 5 if they stay that way:** the ER
  diagram and the normalisation rationale (neither is required by the brief, which asks for
  entities, keys and constraints to be *explained*), and a dated backup/restore evidence run -
  the commands and tests exist, the written evidence does not.
- **Viva (40 marks).** Every method choice in `priceintel/analysis/hypothesis.py`, the cleaning
  decisions in `pipeline.py`, and every database constraint must be mine to explain and modify.
