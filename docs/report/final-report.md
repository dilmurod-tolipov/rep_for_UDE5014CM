# Competitive Price Intelligence for a Tashkent Flower Shop

> **DRAFT of 20 November 2026.** Every figure below is computed from assessed data collected
> 9–19 November 2026 and is reproducible by replaying the committed snapshot
> (`tools/load_snapshot.py data/snapshots/assessed-window --db data/report.db`, then
> `python -m priceintel analyse --db data/report.db --purpose assessed --replicates 5000`).
> Items that cannot be known yet are marked **[FINALISE]** and listed in `docs/report/TODO.md`.
> The submitted artefact is a PDF whose first page is the cover page below.

---

## Report cover page

| Required field | Value |
|---|---|
| University | University of Digital Economics and Agriculture (UDEA) |
| Module name | Data Science for Developers |
| Module code | UDE5014CM |
| Coursework type | Individual Coursework |
| Assessment | Assessment 2 — Individual Data Science and Database Development Project |
| Name of the work | Competitive Price Intelligence for a Tashkent Flower Shop |
| Student ID | 50000161 |
| Module Leader | Sanjar Bekov |
| Academic year and semester | 2026/27 — Semester 1 |
| Submission date and time | **[FINALISE]** DD December 2026, HH:MM, Asia/Tashkent |
| Main report word count | **[FINALISE]** (excluding references and appendices) |
| Coursework approval | Approved 3 November 2026 by University email from the Module Leader (subject: "Re: UDE5014CM Assessment 2 — updated method and Telegram collection route"); transcript in `docs/emails/2026-11-03-approval-decision.md` |
| GitHub repository URL | https://github.com/dilmurod-tolipov/rep_for_UDE5014CM |
| Assessed branch | `main` |
| Full final commit hash | **[FINALISE]** 40-character hash of the final commit |
| AI Use Declaration | Yes — full declaration in Report Section 6 |

---

## Contents

1. Introduction, Stakeholder Problem, Personalised Objectives and Rationale
2. Data Collection System, Database, Pipeline and Feature Engineering
3. Statistical Analysis, Modelling, Evaluation, Results and Interpretation
4. Integrated Application, Automated Testing and Reproducibility
5. Critical Evaluation, Ethics, Security and Scalability
6. Conclusion, Professional Communication, Referencing and AI Use
- References
- Appendix A — Checkpoint evidence register
- Appendix B — LO1, LO2 and LO5 evidence map
- Appendix C — Entity-relationship diagram
- Appendix D — Data-quality checks and selected test results
- Appendix E — AI Use Declaration log references

---

## Report Section 1: Introduction, Stakeholder Problem, Personalised Objectives and Rationale

**Stakeholder and problem.** Secret is a small flower, berry and houseplant shop in Tashkent, run
by a relative of a friend of mine. It has no ordering website and publishes its bouquets and
prices only on a public Telegram channel; I know this directly, because a friend and I built a
demonstration storefront and admin panel for the shop and offered it to the owner in person, and
he declined to adopt it (`docs/baseline/`). Tashkent has no published flower price index either,
so the shop has no dated evidence of where its prices sit against the shops its customers compare
it with. The decision this project supports is narrow: **which categories should
he examine first when reviewing prices.** It cannot recommend a price — it sees advertised prices
only, not demand or margin.

**Approved scope and boundaries.** The Module Leader approved the project on 3 November 2026 and set
the assessed collection window to 9 November – 6 December 2026 (`docs/approval/APPROVED-SCOPE.md`).
The design collects **primary data** from four independent competitor operator groups by reading
their public catalogues, and treats Secret's own prices as **reference data** from a single export
of the shop's public channel, taken once after the window closes (ADR-007, ADR-010). Four mirror sites are registered and never
crawled, so one operator cannot be counted four times (ADR-001). Observations are advertised
catalogue prices in UZS excluding delivery; promotions are recorded but analysed separately.

**Objectives and success criteria** (as approved; achievement is the state on 19 November):

| # | Objective | Success criterion | Achieved to date |
|---|---|---|---|
| O1 | Reliable collection | ≥95% of **scheduled** runs reach every group, counting any that never started | **Not met** — 39 of 54 slots (72.2%); 38 consecutive clean |
| O2 | Enough evidence | ≥300 listings from ≥4 independent sources | **Met** — 2,571 products, four groups |
| O3 | Valid comparison | ≥10 usable products each side (plan v2.0) | **Met in two categories** — roses and unspecified bouquets; three fall short on Secret's side |
| O4 | Honest evaluation | State whether a model beats the baseline | **Met** — both do (Section 3) |
| O5 | Decision support | Dashboard names the category to examine first | **Met** — `/decision`, CP4 |

**Analytical questions, rationale and value.** (Q1) Within a category, do the operator groups
advertise the same price level? (Q2) How far is Secret's median from each competitor's, with an
uncertainty interval? (Q3) What predicts a listing's price, and can a model beat a category-median
baseline? Q1 and Q3 are answered here from system-collected data; Q2 is implemented and tested but
reports `insufficient_evidence` until Secret's export is imported — stated, not estimated.

## Report Section 2: Data Collection System, Database, Pipeline and Feature Engineering

**Collection method and provenance.** The collector (`priceintel/collect/`) is written from scratch
in Python 3.13 over the standard library plus `requests` and `BeautifulSoup`. It reads `robots.txt` before every crawl, through a hand-written
parser rather than `urllib.robotparser`, which ignores `*` wildcards and would have mis-read three
of the four sites, then requests only allowed paths with a 5-6 s delay and an identifying agent. GitHub Actions
runs it twice a day and derives the run's `purpose` from the date, so assessed and development data
cannot be confused by hand (ADR-005). Every HTTP attempt is logged with its status, size, duration
and SHA-256 content hash; every observation points at the fetch that produced it, the run, and the
run's git commit plus a dirty flag, and a `CHECK` constraint refuses an assessed run from modified
code. Across the whole window the system made 5,590 logged requests (5,525
returning HTTP 200) in 51 assessed runs, storing 88,583 observations of 2,571 distinct products
against an approved target of 300. Records failing validation are not discarded but written to
`rejected_records` with the rule that failed: 1,174 of 89,757 parsed records (1.3%), 1,100 of
them because the shop advertised no price.

**Database design.** Two SQLite databases, drawn in Appendix C. `market_intel` holds the collection
chain `shops` -> `listings` -> `price_observations`, with `scrape_runs`, `fetch_log` and
`rejected_records` recording how each row came to exist, the derived analysis tables, dated
`shop_delivery_terms`, and Secret's `reference_offers`; `secret_shop` holds Secret's catalogue and
its operational core. Every table is `STRICT`, so SQLite's permissive typing cannot store a string
in a price column, and integrity is enforced by the schema rather than by application code. The constraints that carry the most weight are `UNIQUE (listing_id, run_id)`, which makes a re-run
idempotent and a duplicate observation structurally impossible; a partial unique index allowing
only one active canonical domain per operator group, so one business cannot be counted four times
(ADR-001); and `NOT NULL` `is_synthetic` on every operational table, propagated by triggers, so a
fabricated row cannot pass as real. SQLite cannot enforce a foreign key between two files, so the single link between the
databases - one shared category vocabulary - is checked in code by the pipeline, by every dashboard
page load, by `check-integrity` and by the tests. Schema changes are numbered migrations whose SHA-256 is stored
on application; retrieval is through five named stakeholder queries and a JSON API. Two parts of the schema hold no real rows and are built so that cannot be faked: Secret's
operational rows are declared fixtures, and `shop_delivery_terms` ships empty because an invented
fee would be fabricated evidence about a named business (ADR-009). 

Secret's own prices are reference data, not primary: one Telegram Desktop export of the shop's
public channel, taken on 7 December. Of 17,002 posts, 10,117 carried a price the extractor
recognised and 6,885 did not, almost all because the post advertises no price at all. Reposts
are collapsed by normalised title, which leaves **120 distinct Secret offers inside the
window**. The import records the file's SHA-256, the export date and the basis for use.

**Cleaning, transformation and features.** `python -m priceintel pipeline` builds one analysis row
per product and records every decision it makes: of 2,571 products, 119 matched no analysis
category, 298 are priced per stem and so are not comparable with whole arrangements, 1,396 advertise
only a starting price ("от"), and 50 were flagged as outliers - leaving **758 usable products**.
Three choices were corrected after seeing real data. Starting prices are **kept and labelled**, not
dropped: dropping them silently removed most of the largest operator group. Outliers are **flagged,
never removed**, and judged within one category and one operator group, because judging them across
all groups flagged all 19 of one shop's rose bouquets; the median absolute deviation falls back to
IQR/1.349 when it is zero. Nothing is imputed. Features derive the price unit, stem count, size and flower types from the title and composition
text, using a versioned, **price-independent** rules file whose SHA-256 is registered in the
database and whose loader rejects any rule key it does not recognise, so price cannot reach the
feature that decides comparability. Leakage is prevented structurally - splits are grouped so every
observation of a listing falls in one fold, the baseline and all preprocessing are fitted on
training folds only, and reference offers cannot reach a model matrix, which a test proves.

**Difficult conditions and corrections.** Three failures are on the record, each with its issue,
fix and test in the evidence register. Scheduled collection failed silently for eleven days in
October, because expired artifacts could not be distinguished from a failed download (`1cd776d`).
Early runs lost an entire operator group to `robots.txt` timeouts yet reported success, because the
skipped shop's pages were never requested and so never counted; migration 011 records groups
expected and reached, and 11 runs were re-marked `partial` (`88b75d2`). On 13 November the largest
site redesigned its theme: pages returned 200, the parser found nothing, and every aggregate measure
stayed green - so the parser now reads both layouts and a **per-group** freshness check fails on the
first run a source goes quiet (`60949a5`). 

## Report Section 3: Statistical Analysis, Modelling, Evaluation, Results and Interpretation

**Exploratory analysis.** Six labelled figures are generated by `python -m priceintel analyse` into
`docs/analysis/figures/` (coverage, median price, price distribution, observations per day,
the spread between groups, and discounting). They show a market whose advertised
prices are extremely right-skewed: within usable products the roses category spans
25,000–31,031,000 UZS, and skewness inside a single group reaches 6.2. Coverage is also very uneven: 484 of the 758 usable products are
mono-flower roses, and 2,346 of the 2,571 collected come from one operator group.

**Hypothesis test (Q1).** For each category, H0 is that the operator groups' price distributions are
the same, tested by Kruskal–Wallis (Kruskal and Wallis, 1952) across groups holding at least ten
usable products, with Holm correction across categories (Holm, 1979) and ε² as the effect size. Two
categories qualified and both reject H0: unspecified bouquets, H = 34.45, p = 4.4 × 10⁻⁹ (Holm-adjusted
8.8 × 10⁻⁹), ε² = 0.263, n = 129; mono-flower roses, H = 24.26, p = 8.4 × 10⁻⁷, ε² = 0.048, n = 484.
Assumptions are recorded with each result rather than assumed: for bouquets the group shapes are
comparable (skewness 3.9 and 5.9; IQR/median 1.07 and 0.69), so the result reads as a difference in
level, while for roses the shapes differ, so it is reported as stochastic dominance, not a median
difference. Pairwise permutation tests (10,000 permutations) size the gap: in bouquets PROBUKET's
median is 965,840 UZS above UZFLORA's (p = 1.0 × 10⁻⁴, probability of superiority 0.84), and in roses
PROBUKET is 1,152,350 UZS above LOVEFLOWERS_NET (p = 2.0 × 10⁻⁴, probability of superiority 0.17). Three categories report
**insufficient evidence** with the reason, which is designed behaviour, not a failure.

**Secret's price position (Q2).** The approved estimand is 100 x (Secret median / competitor
median - 1) per category and operator group, with a percentile bootstrap interval (B = 5,000)
in which Secret's sample is drawn once per replicate and reused across that category's groups,
so the intervals share one draw. Both sides are restricted to the same 28 days. Two categories
clear ten usable products on each side; the other three fail on Secret's side, and potted
plants has no Secret offer in the window at all.

| Category | Against | Secret | Competitor | Difference | 95% CI |
|---|---|---|---|---|---|
| Roses and mono-bouquets | LOVEFLOWERS_NET | 2,430,000 | 475,000 | **+412%** | [313, 527] |
| Roses and mono-bouquets | PROBUKET | 2,430,000 | 1,627,350 | +49% | [-4, 99] |
| Roses and mono-bouquets | pooled | | | **+231%** | [165, 294] |
| Bouquets, unspecified | UZFLORA | 2,515,000 | 774,612 | **+225%** | [134, 277] |
| Bouquets, unspecified | PROBUKET | 2,515,000 | 1,740,452 | +45% | [-1, 83] |
| Bouquets, unspecified | pooled | | | **+135%** | [71, 174] |

**Secret is the dearest shop in this comparison.** Against the two budget operators the gap is
large and the interval is far from zero: its median rose bouquet is roughly five times
LOVEFLOWERS_NET's and its median unspecified bouquet more than three times UZFLORA's, and
permutation tests agree (Holm-adjusted p = 0.0001 in both). Against PROBUKET, the one premium
operator, the picture is different and must be read carefully: the point estimates are +49%
and +45%, but **both bootstrap intervals include zero** while the permutation tests reject at
5% (p = 0.007 and p = 0.033). The two disagree because they ask different questions of a small,
skewed sample - 19 and 35 competitor products against 27 and 24 Secret offers. The honest
reading is that Secret is clearly dearer than the budget shops and **not distinguishable from
PROBUKET** on this evidence.

**What the comparison does not establish.** A category median compares the *assortments* two shops
advertise, not two equivalent products. Secret's posts rarely name a flower type and never a stem
count, so no per-product matching is attempted (`product_matches` is deliberately not built,
ADR-009): a 243% gap in roses may reflect larger bouquets, better stems or more elaborate
presentation at the dearer shop as much as a higher price for the same thing. That is why the output
is "look here first" and not "you are overpriced".

**Models (Q3).** Target: a product's median advertised price. Features: category, operator group,
price unit, stem count, size and flower-type indicators — nothing price-derived. Baseline: the
category median, fitted on training folds only. Comparators: ridge regression (Hoerl and Kennard,
1970) and a decision tree (Breiman et al., 1984), both from scikit-learn (Pedregosa et al., 2011),
each tuned on an inner split of the training folds. Validation is 5-fold cross-validation grouped by listing, with
leave-one-group-out and chronological splits also stored. Pooled results:

| Model | MAE (UZS) | MdAPE (%) |
|---|---|---|
| Category-median baseline | 881,400 | 57.4 |
| Ridge regression | 327,697 | 29.0 |
| Decision tree | 367,044 | 24.9 |

Both beat the baseline. Ridge is better on absolute error, the tree on relative error — consistent
with a skewed target in which the tree isolates the cheapest segment well but is penalised on a few
very expensive bouquets. Error analysis by category shows where they are weak: for potted plants both models are far worse than
anywhere else, on 17 products — too few to report as a finding.

**Robustness and uncertainty.** Nine checks run with the analysis. Dropping each operator group in
turn is the decisive one: **removing PROBUKET leaves no category with two qualifying groups, so every
significant result disappears.** Removing LOVEFLOWERS_NET or UZFLORA leaves one testable category,
which still differs; so does restricting to products whose price unit the shop stated rather than
inferred. Excluding the flagged outliers leaves both results significant. The window-half check
cannot yet discriminate, as all current products were first seen in the first half. The ninth check
asks whether the findings are an artefact of which shops happened to answer, since eleven runs lost
a group. Restricted to the 24 days on which **every** group reported - 4.7% of
regular-price observations discarded and every product re-priced from those days alone, no
product being lost because each was seen on at least one of them - both categories still differ
and no category median moves at all. The conclusions do not depend on the incomplete days.

**Interpretation against the decision.** The honest reading is narrow. Two categories show that these
sampled shops demonstrably do not price alike, with a spread in roses of 243% between the dearest and
cheapest qualifying group, and that is what the dashboard tells the owner to examine first. But the
result rests on one shop, it describes four sampled operators over eleven days rather than the
Tashkent market, and it says nothing about whether **Secret** is dear or cheap, because
Secret's prices are not in the dataset and, on the evidence available, cannot be. It names a category to inspect; it is not evidence that changing a price would raise revenue.

## Report Section 4: Integrated Application, Automated Testing and Reproducibility

**Architecture and workflow.** The system is one Python package with five stages joined by the
database: `collect` → `classify` → `pipeline` → `analyse` → the dashboard. `python -m priceintel
refresh` runs the chain in order and **stops at the first stage that fails**, so a half-updated
dashboard is never presented as current, and prints the decision at the end. The principal
input-to-output workflow is: a competitor publishes a price → the scheduled collector stores it with
provenance → cleaning and feature extraction make it comparable → tests and models re-run → the
dashboard's "What to look at" page ranks the categories and the owner reads which one to examine,
with the evidence one click away on the Analysis and Models pages. The dashboard is a stdlib
`http.server` application with inline SVG charts and no front-end build step; routing is a pure
function, which is why most of it is testable without a running server, and where no analysis has
been built it names the command to run instead of showing a blank page.

**Testing.** **331 automated tests pass** (`python -m pytest -q`), spanning unit tests of the robots
parser, price validation, category rules and feature extraction; data-validation tests for invalid,
boundary and failure cases (out-of-range prices, missing prices, a currency served in USD, a run
refused from modified code, a shop that returns 200 with no products); and 14 end-to-end tests in
`tests/test_end_to_end.py`. The central one is the checkpoint's own claim: it collects from a scripted
fetcher standing in for the four shops, reads the decision, lets one shop double its prices, collects
again, and asserts that the decision the dashboard shows moves with it — everything downstream of
the fetcher is the real code. The reason to trust these tests is that they have caught real defects:
a classifier reading a URL product slug as a section, the silent-source condition that went unnoticed
for five runs, and the decision page's single-product ranking defect.

**Reproducibility.** Repository `https://github.com/dilmurod-tolipov/rep_for_UDE5014CM`, assessed
branch `main`, full final commit hash **[FINALISE]**. No API key, account or paid service is needed.
From a clean checkout: `python -m venv .venv`, `pip install -r requirements.txt` (pinned),
`python -m priceintel init-db`, `python -m pytest -q`, then either `python -m priceintel refresh` to
collect live or — the route a marker should prefer, because it needs no network and reproduces the
reported numbers — `python tools/load_snapshot.py data/snapshots/assessed-window --db data/report.db`
followed by `python -m priceintel refresh --db data/report.db --no-collect` and
`python -m priceintel dashboard`. The snapshot is committed CSV with a manifest and a SHA-256 per
file, and a round-trip test asserts it is self-contained, after an earlier version was found not to
be. This procedure was run from a clean `git worktree` checkout of `cp4` on 20 November: 276 tests
passed, replay reported `integrity: OK`, and the decision reproduced as *"look at roses_mono first —
the dearest group's median is 243% above the cheapest"*. **[FINALISE: repeat from a clean checkout of
the final commit and record the date and result.]**

## Report Section 5: Critical Evaluation, Ethics, Security and Scalability

**Technical and methodological limits.** The sample is four operator groups over eleven days of a
28-day window, and it is badly unbalanced: 91% of collected products come from one group, while
another publishes prices for only seven. Of 2,571 products just 758 are usable, mainly because 1,396
advertise a starting price only — so the usable set is not a random sample of the market but the
subset whose shops publish a definite price, which plausibly skews towards simpler, standardised
items. Every significant result depends on one shop: dropping PROBUKET removes them all, and only two
of five categories could be tested. Advertised prices are not transaction prices, and nothing here
measures demand or margin. The models are evaluated on unseen listings rather than a future period, so their numbers are not
forecast accuracy. Secret's side of the comparison rests on a single export rather than on
repeated collection, so it is a snapshot of what the shop had published by that date and carries
none of the provenance the competitor data does.
**Adoption is not evidence here either.** The shop declined an earlier offer of a storefront and
admin panel, and has not asked for this system; the value claimed throughout is therefore
*available* rather than realised, and the honest test of it would be whether a shop that adopted it
changed a price it would not otherwise have examined. Nothing in this report demonstrates that.

**Ethics, legality and privacy.** Only public catalogue pages are read, `robots.txt` obeyed before every
crawl, and the one site that disallows crawling is never crawled. No personal data is collected
anywhere: the data are product titles and prices, no real customer or order record exists, and a
real client could not be stored without recorded consent while the only contact column is the
last four digits of a phone number. A
prior design that scraped Secret's own public Telegram channel twice a day was withdrawn and the
data deleted after the Module Leader questioned whether it was primary data; the replacement is a
single manual export of that public channel, storing only each post's date, link, price and short
title, with contact lines stripped and no personal data at all. The prices are Secret's own, published by the shop on its public
channel for customers to read, and are used here as published and in that minimal form; the
Module Leader reviewed the basis and confirmed it (ADR-010). The audit that found the scheduler still calling the
withdrawn collector for eleven days was disclosed in writing rather than quietly fixed. Remaining
exposure: a site's terms may change after the date recorded in
`docs/compliance/`, and the export, once imported, is commercially sensitive pricing in a local
database. **Security.** The system has no users, no credentials and no
listener beyond a localhost dashboard, which removes most of the attack surface rather than
defending it; the dashboard bounds every query parameter and parameterises all SQL. It binds to
`127.0.0.1` and must not be exposed as-is: with no authentication, publishing it would publish the
owner's price position.

**Scalability, maintainability and operations.** SQLite at twice-daily writes is comfortable at this scale
and would remain so at ten times it, though the append-only observation table would need archival
within a year. The real fragility is not volume but **source drift**: collection depends on four third-party HTML layouts,
and one redesign silently emptied the largest source for five runs. The per-group freshness check now
catches that class of failure on the first run, which is the most valuable piece of operational
engineering in the project. Prioritised improvements: import Secret's export and complete the comparison, which is the
project's purpose; alert on a failing quality check rather than only recording it, since the
13-day silent failure was found by hand; and widen the sample to more operators publishing
definite prices, which is what would make more than two categories testable. 

## Report Section 6: Conclusion, Professional Communication, Referencing and AI Use

**Conclusion.** Objectives O2–O5 were met: the system collects its own primary data (2,571 distinct products, 88,583
observations, each traceable to its request, run and commit), and produces a dated
answer to the owner's question of where to look — two categories in which the sampled shops
demonstrably do not price alike, a 243% spread in roses, and three where the evidence is explicitly
too thin. Both models beat the category-median baseline (MAE 368,570 UZS, MdAPE 25.1%, against
850,985 UZS and 57.2%). O1 was **not** met: 39 of 54 elapsed scheduled runs reached every operator
group, 72.2% against the approved 95%, counting five slots that never started at all, from
`robots.txt` timeouts and a site redesign; both were fixed and the last 38 runs are clean, but
with 15 failed slots on the record the target would have needed 300 slots to recover, more than
the window holds. Q2 is answered: Secret prices at the top of this sample, roughly five
times LOVEFLOWERS_NET on roses and three times UZFLORA on bouquets, and not distinguishable
from PROBUKET. The main limitation on that answer is that Secret's side is a single dated
snapshot of 120 offers against four weeks of collected competitor prices. The recommendation is to treat the
findings as a statement about four sampled shops and act on them only as a prompt to inspect a
category.

**Development story.** The four checkpoints are git tags, each runnable from a clean checkout: `cp1`
(`1cd776d`, 187 tests) collection MVP; `cp2` (`35ba260`, 215 tests) reliable collection, quality
checks and cleaning; `cp3` (`82b5f29`, 259 tests) the statistics; `cp4` (`7341057`, 276 tests) the
integrated system. Appendix A links each decision and failure to its evidence: Telegram collection withdrawn
(ADR-007), the approval clarifications implemented before collection began (ADR-008), the
dishonest run status (migration 011), the silent parser breakage and the single-product decision
ranking. Two tags were moved after landing on the
wrong commit, documented rather than rewritten out of the history.

**AI Use Declaration.** AI assistance was material and is declared. **Google AI Studio (Gemini)**
scaffolded the pre-approval React demo storefront, disclosed as existing work and not checkpoint
evidence. **Claude Code (Opus)** was used throughout the assessed work: to review the proposal
against the brief, to write the collector, migrations, category rules, feature extraction, cleaning
pipeline, statistics, dashboard and tests, and to draft documentation and emails for my review. I directed the design decisions, chose the hypothesis
design, and sent all correspondence myself. AI output was verified, not accepted: by tests (331, several written to reproduce a defect before
fixing it), by running the code against live pages, and by mutation checks in which a deliberately
broken rule was confirmed to fail tests. Errors
caught that way are logged — a classifier reading a URL slug as a section, a potted orchid read as a
single cut stem, an outlier rule that flagged all 19 of one shop's rose bouquets, and a permutation
test whose passing was a lucky seed. It also declined twice: to invent Secret's prices, and to write
unverified counts into correspondence. The dated, per-commit record is `docs/ai-use-log.md`.

---

## References

Breiman, L., Friedman, J.H., Olshen, R.A. and Stone, C.J. (1984) *Classification and Regression
Trees*. Belmont, CA: Wadsworth.

Efron, B. and Tibshirani, R.J. (1993) *An Introduction to the Bootstrap*. New York: Chapman & Hall.

Hoerl, A.E. and Kennard, R.W. (1970) 'Ridge regression: biased estimation for nonorthogonal
problems', *Technometrics*, 12(1), pp. 55–67.

Holm, S. (1979) 'A simple sequentially rejective multiple test procedure', *Scandinavian Journal of
Statistics*, 6(2), pp. 65–70.

Koster, M., Illyes, G., Zeller, H. and Sassman, L. (2022) *Robots Exclusion Protocol*. RFC 9309.
Internet Engineering Task Force. Available at: https://www.rfc-editor.org/rfc/rfc9309 (Accessed:
20 November 2026).

Kruskal, W.H. and Wallis, W.A. (1952) 'Use of ranks in one-criterion variance analysis', *Journal of
the American Statistical Association*, 47(260), pp. 583–621.

Pedregosa, F. et al. (2011) 'Scikit-learn: machine learning in Python', *Journal of Machine Learning
Research*, 12, pp. 2825–2830.

SQLite Consortium (2026) *STRICT Tables*. Available at: https://www.sqlite.org/stricttables.html
(Accessed: 20 November 2026).

Vargha, A. and Delaney, H.D. (2000) 'A critique and improvement of the CL common language effect size
statistic of McGraw and Wong', *Journal of Educational and Behavioral Statistics*, 25(2), pp. 101–132.

Wirth, R. and Hipp, J. (2000) 'CRISP-DM: towards a standard process model for data mining', in
*Proceedings of the 4th International Conference on the Practical Applications of Knowledge Discovery
and Data Mining*, pp. 29–39.

---

## Appendix A — Checkpoint evidence register

Reproduced from `docs/evidence-register.md` in the assessed repository, which holds the four
checkpoint states with full commit hashes, the substantive change and verified test results at each,
the value statement per checkpoint, and nine requirement/defect → issue → implementation →
verification → closure chains.

## Appendix B — LO1, LO2 and LO5 evidence map

| LO | Evidence | Where |
|---|---|---|
| LO1 data-mining lifecycle | ADR-001–008, approval record, four checkpoint records | Sections 1, 5, 6; `docs/decisions/` |
| LO2 database and collection | Two schemas with STRICT tables and constraints, 13 migrations, provenance chain, ten recorded quality checks, five stakeholder queries, snapshot replay | Section 2, 4; CP1, CP2 |
| LO5 statistical analysis | Kruskal–Wallis with Holm and assumption checks, permutation tests, bootstrap B = 5,000, baseline plus two models under grouped CV, eight robustness checks | Section 3; CP3 |

## Appendix C — Entity-relationship diagram

`docs/analysis/figures/er_diagram.svg`, one page, generated by `python tools/er_diagram.py` and
checked against the live schema by `tests/test_er_diagram.py`. It is laid out by what the data
**is**, so the three kinds cannot be confused: collected competitor data (primary), derived analysis
tables, Secret's reference offers, and the synthetic operational core. The keys and constraints that
matter are explained in Section 2.

## Appendix D — Data-quality checks and selected test results

Twelve checks on the final assessed dataset, recorded as 15 rows because per-group freshness is
measured once per operator group. Collection closed on 6 December 2026: products collected 2,571
(threshold 300) **pass**; runs completed 51 (threshold 50) **pass**; scheduled-slot completion
72.2% (threshold 95%) **fail** — 39 of 54 elapsed slots, five of which never started; run
success rate of the runs that started 78.4% **warn**; consecutive complete runs 38 (reported, not
judged); quarantine rate 1.3% (≤5%) pass; unclassified rate 4.6% (≤25%) pass; price-outlier
rate 1.2% (≤2%) pass; freshness 0.75 days and per-group freshness, four groups, all pass;
duplicate observations 0 pass; orphan observations 0 pass. Overall **fail**, on the one
reliability criterion.

The last scheduled slot is worth naming, because it shows the measure working. It fired seven
hours late, at 03:23 Tashkent on 7 December, by which time the local date had passed the approved
window — so the workflow labelled that run `dev` and its data is excluded. The slot counts as
not completed, which is the honest reading: it produced no assessed data.

Full test output, run logs and per-run coverage are in the repository rather than here:
`python -m pytest -q` (331 passing), `docs/evidence-register.md`, and the `v_run_coverage` view.

## Appendix E — AI Use Declaration log references

`docs/ai-use-log.md` — 21 dated entries from 21 September to 20 November 2026, each naming the tool,
purpose, output, the check applied and the commit.
