# Competitive Price Intelligence for a Tashkent Flower Shop

UDE5014CM Data Science for Developers, Assessment 2. Student: Dilmurod Tolipov (50000161).

A data system that helps the owner of **Secret** (a Tashkent flower, berry and houseplant shop)
see how Secret's prices compare with a sample of competitors, and which product categories
warrant further investigation. It collects its own primary data: a polite, scheduled scraper
reads public competitor catalogues every 12 hours, and Secret's own prices are recorded through
Secret's admin system.

## Status

| Stage | Tag | State |
|---|---|---|
| Pre-approval demo (reused, not assessed) | `baseline-demo` | done |
| CP1 collection MVP (Week 7) | `cp1` | done - `1cd776dccf36874c03a1b1302659cbaa27cdefe6` |
| CP2 reliable collection and data quality (Week 8) | `cp2` | done - `35ba26068f1a61331d9fcd8f387037b02c4db638` |
| CP3 statistical analysis (Week 9) | `cp3` | done - `82b5f29b6e986fb3b32900f9dc4c0d8d1fed326d` |
| CP4 integrated system and dashboard (Week 10) | `cp4` | done - `7341057c4e00410c5504c1ff9962b1c582057186` |
| Final report (due 14 December) | - | draft in `docs/report/` ([what it still needs](docs/report/TODO.md)) |

## Repository layout

```
priceintel/      Python package: database layer and command line (python -m priceintel)
sql/market_intel numbered schema migrations for the market database (001_core.sql, ...)
sql/secret_shop  numbered schema migrations for Secret's catalogue and operational core
config/          shops.json: shop registry with compliance status (ADR-001);
                 secret_fixtures.json: Secret's synthetic operational data (ADR-009)
tests/           automated tests; all test data is synthetic and stays in temp databases
tools/recon/     dev-only reconnaissance scripts (not assessed collection)
data/            local databases (git-ignored); committed snapshots go in data/snapshots/
docs/            approval record, decisions (ADRs), compliance checks, evidence register, AI log
storefront/      React demo storefront + admin (pre-approval baseline, see docs/baseline)
```

## Setup

**Marking this project on a machine that has never seen it?** `docs/RUNBOOK.md` is a
step-by-step walkthrough — every command in it was run on a clean clone, with the
expected output and timings recorded, and it reaches the report's figures without
contacting any website.

Requires Python 3.13 and Git. No API keys or accounts are needed.

On Windows, clone into a short path (e.g. `C:\dev\`): pip can fail inside very long folder paths.

```bash
python -m venv .venv
.venv\Scripts\activate        # Windows  (macOS/Linux: source .venv/bin/activate)
pip install -r requirements.txt
```

## Database

```bash
python -m priceintel init-db     # creates data/market_intel.db + data/secret_shop.db, loads shops and Secret's channel
python -m priceintel db-info     # migrations, row counts, shop registry
```

`init-db` is safe to run again: applied migrations are skipped and shops are upserted.
If an applied migration file is edited, `init-db` stops with an error (checksums are stored
in `schema_migrations`); schema changes go in a new numbered file.

What the database enforces itself (`sql/market_intel/001_core.sql`):

| Rule | How |
|---|---|
| Correct types | `STRICT` tables |
| Prices positive and plausible; old price above current price | `CHECK` |
| One observation per listing per run (idempotent re-runs) | `UNIQUE (listing_id, run_id)` |
| Every scraped price points at the HTTP request it came from, in the same run and shop | `CHECK` + trigger `trg_price_obs_fetch_matches_run` |
| Evidence cannot be edited or deleted | append-only triggers on `price_observations` and `fetch_log` |
| Secret's own prices only on the own shop, never mixed with scraped rows | trigger `trg_price_obs_source_matches_shop` |
| Assessed runs only from committed, unmodified code | `CHECK` on `scrape_runs` |
| A shop can only be active if robots.txt allowed it | `CHECK` on `shops` |

## Collecting competitor prices

```bash
python -m priceintel collect --shop uzflora               # one shop, purpose=dev (default)
python -m priceintel collect --all --purpose assessed     # only after approval, from committed code
python -m priceintel listings --limit 20                  # latest price of each listing (retrieval)
python -m priceintel listings --run 1                     # what a given run collected
python -m priceintel runs                                 # run history: status, pages, commit
```

What one run does (`priceintel/collect/runner.py`):

1. Records a `scrape_runs` row with purpose, trigger, git commit and whether the code was modified.
2. Reads the shop's `robots.txt` (logged in `fetch_log`). Wildcard rules such as `/*?*` are applied
   (`priceintel/collect/robots.py`); if robots.txt cannot be read, the shop is not crawled.
3. Fetches catalogue pages one by one, at least 5 s apart (or the site's Crawl-delay if longer),
   with an identifying user agent. Network errors, 429 and 5xx are retried up to 3 times; every
   attempt is logged with HTTP status, size, SHA-256 of the content and timing.
4. Parses product cards (`priceintel/collect/parsers/`), validates each record
   (`priceintel/collect/validate.py`) and stores valid ones as listings + price observations.
   Invalid records go to `rejected_records` with the rule that failed and the raw payload.
5. Marks the run `success` (>= 80% of pages fetched and parsed), `partial` or `failed`.

Parsers: `uzflora` (WooCommerce cards), `probuket` (three currencies on one card - the UZS span is
the one read), `loveflowers` (section pages; `/shop/` now builds its grid with a disallowed ajax
endpoint), `kamilas` (catalogue is built in the browser, so the collector follows the sitemap the shop
publishes and reads the schema.org Product block on each product page).

One domain per operator group is collected; mirrors are registered and never crawled
(`docs/compliance/source_groups.md`).

## Approved collection window

Approved by the Module Leader on **3 November 2026**. Assessed collection runs from **9 November to
6 December 2026**, twice a day at 08:00 and 20:00 Asia/Tashkent (56 runs; at least 54 must succeed).
The scheduled workflow works the purpose out from the date, so a run outside the window is `dev` and
cannot become assessed data. Submission deadline: **14 December 2026**.

## Analysis categories

Categories are defined by a versioned rules file that is committed and tagged **before** any analysis
run, and are derived from text only - the product title, the section part of the URL and the shop's own
section slugs. Price, old price and sale state are never read; price-band slugs (`nedorogie-czvety`),
promotion slugs (`aktsii-*`, `topsale`) and occasion slugs (`8-marta`) are deliberately ignored
(ADR-006).

```bash
python -m priceintel classify --shop uzflora      # assign categories from config/category_rules.v1.json
python -m priceintel category-report --purpose dev  # Table 1: distinct listings per category and operator
```

## Secret's own tables, and other shops' delivery terms

Secret has no ordering system - a storefront and admin panel were offered to the shop and
declined - so its operational tables (`clients`, `addresses`, `orders`,
`order_items`, `payments`, `admin_users`) hold **declared synthetic fixtures** only. Every row has
`is_synthetic = 1`, triggers refuse a row whose flag disagrees with its parent, a real order cannot
contain a synthetic product, and the dashboard prints an "of which synthetic" column beside each
count. None of it reaches the price analysis (ADR-009).

```bash
python -m priceintel fixtures                  # how many synthetic rows are loaded
python -m priceintel fixtures --load           # load the demonstration data
python -m priceintel fixtures --clear          # remove it (real rows are kept)
```

`shop_delivery_terms` records competitors' published delivery terms, dated, append-only, and is
**never seeded**: an invented fee would be fabricated evidence about a real business. Readings are
entered from each shop's own page, with the URL, the date read and the quoted sentence.

```bash
python -m priceintel record-delivery-terms probuket --observed-on 2026-11-21 --source-url https://pro-buket.uz/dostavka/ --raw-text "Доставка 30 000 сум" --recorded-by "D. Tolipov" --fee 30000
```

`classify` also builds `listing_features`: what one price buys (`per_item`, `per_bundle` with the
stated stem count, or `per_stem`), any stated size, and the flower types named in the text. Per-stem
listings are excluded from category medians - loveflowers sells single stems at 18,000 UZS in the
same section as 2,500,000 UZS bundles - and are reported separately.

Each assignment records the rules version, the SHA-256 of the rules file, which rule fired and on what
evidence (`listing_categories`). Re-running `classify` is idempotent; a new `rules_version` adds a new
set of assignments instead of overwriting the old one. Listings that no rule matches are stored as
`unclassified` and reported as a count - they are excluded from the analysis, never dropped.

## Dashboard

```bash
python -m priceintel dashboard            # http://127.0.0.1:8000/
python -m priceintel dashboard --port 8731
```

Six pages over **both** databases - overview, price position, coverage, price changes, market and
discounts, data quality - plus a JSON API at `/api/<query name>.json` for every stakeholder query.
The pages are driven by the same `sql/queries/*.sql` files as the command line, so a number on a page
and a number in the report have one source.

It is built on the standard library (`http.server`) with hand-written inline SVG charts, so nothing
beyond the pinned dependencies is needed to run it. Input is validated against what the database
actually holds: `?purpose=banana` returns 400 and lists the real options rather than silently showing
something else. The dashboard only ever reads; the cross-database integrity check runs on every load
of the overview page and is shown there.

## The analysis pipeline

```bash
python -m priceintel pipeline --purpose assessed      # cleaning, transformation, features, splits
```

One command rebuilds everything the analysis reads, and records how it was built. The cleaning
decisions are explicit and each is counted in `pipeline_runs`, so the arithmetic in the report adds
up:

| Decision | Why |
|---|---|
| Starting prices ("от 550 000") are not used as prices | they are not the price of one identified product. The product is **kept** with `exclusion_reason = 'starting_price_only'` and its lower bound, because loveflowers publishes one on 230 of its 354 cards and dropping them silently would remove most of the largest competitor |
| Per-stem listings are excluded from category medians | 18,000 UZS for one gerbera is not an assortment price |
| Products with no analysis category are excluded | and counted, never guessed into a category |
| Outliers are flagged, not removed | by median absolute deviation within a category **and one operator group**; the robustness check re-runs without them |
| Missing values are never imputed | a missing stem count stays NULL |
| One product, one value | the median of its observations in the window, so twice-daily snapshots cannot weight a product more heavily |

Splits are written once per build: grouped folds (every observation of a listing in one fold),
leave-one-operator-group-out, and a chronological hold-out.

## End to end

```bash
python -m priceintel refresh      # collect -> classify -> clean -> analyse -> decision
python -m priceintel dashboard    # read it
```

`refresh` runs the whole chain in order and stops at the first stage that fails, so the dashboard is
never half-updated. It ends by printing the decision: which category to look at first, and why. Add
`--no-collect` to rebuild everything from the records already stored.

## The analysis

```bash
python -m priceintel analyse --purpose assessed        # figures, tests, comparison, models, checks
python -m priceintel analyse --skip-robustness         # quicker, for a look during collection
```

It writes six labelled SVG figures to `docs/analysis/figures/`, stores every hypothesis test with its
assumptions and effect size, stores the comparison with percentile bootstrap intervals (B = 5,000,
whole products resampled, one Secret draw reused across a category's groups), evaluates a
category-median baseline against ridge and a decision tree with grouped cross-validation by listing,
and runs eight robustness checks. Everything is recorded in the database, so a figure in the report
traces to the build that produced it.

Statistical choices and why: rank-based and resampling methods throughout, because prices are
strongly right-skewed and group sizes differ by an order of magnitude; Holm correction across
categories; effect sizes beside every p-value; intervals described as covering the four sampled
groups and the collection window, never the Tashkent market.

## Reproducing from saved data

```bash
python tools/load_snapshot.py data/snapshots/assessed-window --db data/replay.db
python -m priceintel pipeline --db data/replay.db --purpose assessed
```

A committed snapshot is enough on its own: it carries the collected data, the runs that produced it,
the category vocabulary, the rules file's version and SHA-256, and the analysis dataset. The replay
loads it with foreign keys enforced and the pipeline re-runs on it, which is what "reproduce the
analysis from its saved data" means in practice.

## Stakeholder queries, data quality and snapshots

```bash
python -m priceintel query --list                      # the five questions and their files
python -m priceintel query price_position_by_category --purpose assessed
python -m priceintel quality --purpose assessed        # recorded in data_quality_checks
python -m priceintel snapshot --purpose assessed --label cp2   # CSV + MANIFEST.md under data/snapshots/
```

The queries live in `sql/queries/*.sql`, one file per stakeholder question, each with the question and
how to read the result in its header. They take named parameters (`:purpose`, `:rules_version`,
`:min_items`), and `query` refuses to run one with a parameter missing rather than guessing a default.
SQLite has no `median()`, so each median is computed by numbering the rows and averaging the middle
one or two.

`quality` runs nine checks over the stored data - data target, completed runs, run success rate,
quarantine rate, unclassified rate, price-outlier rate, freshness, duplicate observations and orphan
observations - and records every result in `data_quality_checks` with its threshold and status, so the
report can show how healthy the data was on the day the analysis ran.

`snapshot` writes the committed evidence of collection: CSV exports of the shops, runs, fetch log,
listings, price observations, quarantine, categories and quality checks for one purpose only, plus a
`MANIFEST.md` with row counts, each file's SHA-256 and the collecting commit. Secret's reference
offers are exported only with `--include-reference`, for the submission package.

## Secret's offers (reference data, not primary data)

Secret's own offers are **reference data**: they are imported from one export taken with
Telegram Desktop, kept in their own table, and never written into `price_observations` or used by any
model (ADR-007). Reading the channel automatically was withdrawn on 2026-10-29.

```bash
python -m priceintel import-reference path/to/result.json     --exported-at 2026-12-07 --consent-note "Prices published publicly by Secret on its own channel; one export, post date/link/price/title only (ADR-010)"
python -m priceintel reference-report --since 2026-11-02 --until 2026-11-29   # Table 2
```

The import records the file's SHA-256, strips contact lines, groups reposts (same title and price
within 14 days) under one `offer_group_id`, and is idempotent: re-importing a longer export adds only
the new posts. The real export is not committed; `tests/fixtures/telegram_export_synthetic.json` is a
synthetic file in the same shape so the tests and a clean checkout work without it.

## Tests

```bash
python -m pytest
```

## Ethics in one paragraph

Only public product information is collected (title, price, old price, availability, URL, time).
No personal data, images or descriptions are stored. robots.txt is honoured on every run, requests
are rate-limited and identified, and every record keeps its source URL. Any customer, order or payment
records in `secret_shop` are synthetic, flagged `is_synthetic`, and never used in the analysis.
See `docs/compliance/`.
