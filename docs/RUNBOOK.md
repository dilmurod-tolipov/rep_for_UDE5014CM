# Running this project on a machine that has never seen it

Every command below was run on a clean clone of this repository into an empty
folder, and the timings and outputs are what those runs produced. Nothing here
is from memory. The procedure was carried out twice: on 11 December 2026, which
is when it exposed the stakeholder-query defect recorded in
`docs/evidence-register.md`, and again on 12 December 2026 against the committed
state, where query 01 and the dashboard's Price position page both returned
+411.6% in agreement with the report.

**You need:** Python 3.13 (`python --version` must say 3.13.x), Git, and an
internet connection for one step only (`pip install`). No accounts, no API keys,
no database server.

---

## The short path — nine minutes, no network after step 3

```
1. git clone https://github.com/dilmurod-tolipov/rep_for_UDE5014CM.git
2. cd rep_for_UDE5014CM
3. python -m venv .venv  &&  .venv\Scripts\activate  &&  pip install -r requirements.txt
4. python -m priceintel init-db
5. python -m pytest -q
6. python tools\load_snapshot.py data\snapshots\assessed-window --db data\replay.db
7. python -m priceintel refresh --db data\replay.db --no-collect
7b. python -m priceintel analyse --db data\replay.db --purpose assessed --replicates 5000
8. python -m priceintel dashboard --db data\replay.db        then open http://127.0.0.1:8000
```

Step 7b takes about three minutes and is optional: it writes the permutation tests and the nine
robustness checks, which `refresh` does not run, and which two sections of the dashboard's
Analysis page show.

Steps 6 and 7 are what "reproduce the analysis from its saved data" means: no
website is contacted, and the figures in the report come out of step 7.

---

## Step by step, with what you should see

### 1. Clone — about 90 seconds, 64 MB

```
git clone https://github.com/dilmurod-tolipov/rep_for_UDE5014CM.git
cd rep_for_UDE5014CM
git log --oneline -1
```

36 MB of the download is `data/snapshots/assessed-window/` — the committed
collected data. That is why the clone is not instant, and it is also what lets
every later step run offline.

On Windows, clone into a short path such as `C:\dev\`. pip can fail inside very
long folder paths.

### 2. The virtual environment — 9 seconds

```
python -m venv .venv
.venv\Scripts\activate
```

On macOS or Linux the second line is `source .venv/bin/activate`.

Your prompt should now begin with `(.venv)`. If it does not, every later command
must be run as `.venv\Scripts\python.exe -m ...` instead of `python -m ...`.

### 3. Dependencies — about 65 seconds, needs the internet

```
pip install -r requirements.txt
```

Every version is pinned, including the transitive ones, so this installs exactly
what the project was built and tested against: requests, beautifulsoup4, pytest,
numpy, scipy, scikit-learn. There is no plotting library — the dashboard draws
its own SVG.

A notice offering to upgrade pip is normal and can be ignored.

### 4. Create the databases — under a second

```
python -m priceintel init-db
```

Expected output: 15 migrations applied to `market_intel`, 10 shops loaded, then
3 migrations applied to `secret_shop` and 1 channel loaded. 18 migrations in
total, in order, each recorded with its SHA-256.

```
python -m priceintel db-info          # migrations, row counts, shop registry
python -m priceintel check-integrity  # prints: cross-database check: OK
```

`init-db` is safe to run again — applied migrations are skipped. If an applied
migration file has been edited it stops with an error, by design.

### 5. The test suite — about 45 seconds

```
python -m pytest -q
```

Expected: **338 passed**, in roughly one to two minutes (the suite was run
thirteen times while this runbook was written, always 338, between 57 s and
108 s depending on the machine's state). No test touches the network; the collection tests pass
a scripted fetcher that returns saved HTML, including real pages saved from the
four shops.

To see the two tests that demonstrate the operational tables working together:

```
python -m pytest -v tests\test_operational_core.py -k "real_order or one_transaction"
```

One writes across every operational table in a single transaction; the other
asserts a real order cannot contain a synthetic product, which a database
trigger refuses.

### 6. Load the committed snapshot — 8 seconds

```
python tools\load_snapshot.py data\snapshots\assessed-window --db data\replay.db
```

This builds a fresh database from the CSVs in the repository with foreign keys
enforced, and ends with `integrity: OK`. Expected row counts include 51 scrape
runs, 2,571 listings, 88,583 price observations and 10,117 reference offers.

### 7. Run the whole chain — about 4 seconds

```
python -m priceintel refresh --db data\replay.db --no-collect
```

Five stages, stopping at the first failure. Expected output:

```
1/5 collect     skipped (--no-collect): using the records already stored
2/5 classify    2571 listings, 1675 per item / 576 per bundle / 320 per stem
3/5 pipeline    build 2: 758 usable products of 2571
4/5 analyse     5 tests, 15 comparisons (6 displayed)
5/5 models      3 models scored, 6 figures written

decision output: look at roses_mono first - the dearest group's median is 243%
above the cheapest, across 2 groups with at least 10 usable products each
```

The six figures are written to `docs/analysis/figures/`.

**`--no-collect` matters.** Without it, `refresh` starts scraping the four
websites. The approved collection window closed on 6 December 2026, so anything
collected now is labelled `dev` and is correctly excluded from every assessed
figure — it cannot corrupt the results, but it contacts live websites for no
reason. Use `--no-collect` unless you specifically want to watch the collector
work, in which case see the last section.

### 7b. The full analysis - about 3 minutes (optional, but needed for two sections of the dashboard)

`refresh` stops once the comparison is stored. The permutation tests and the nine robustness
checks are written by `analyse`, so run it too if you want the Analysis page complete:

```
python -m priceintel analyse --db data\replay.db --purpose assessed --replicates 5000
```

It prints the five hypothesis tests, the comparison, the three model scores and then the nine
robustness checks, ending with `drop_probuket ... 0 of 0 categories still differ` - the result the
report calls its most important limitation. Without this step the dashboard's Analysis page shows
"none recorded" under *Pairwise comparisons* and a single row under *Robustness checks*, and the
page says which command fills them.

### 8. The numbers the report quotes

These come out of step 7 and can be read straight from the database:

```
python -m priceintel query 01_price_position_by_category --db data\replay.db
python -m priceintel query 02_category_coverage --db data\replay.db
```

Verified reproduced on the clean clone:

| Figure | Value |
|---|---|
| Secret vs LOVEFLOWERS_NET, roses | +411.6%, 95% CI [313, 527] |
| Secret vs PROBUKET, roses | +49.3%, 95% CI [−4, 99] |
| Secret vs UZFLORA, unspecified bouquets | +224.7%, CI [134, 277] |
| Secret vs PROBUKET, unspecified bouquets | +44.5%, CI [−1, 83] |
| Kruskal–Wallis, unspecified bouquets | H = 34.45, ε² = 0.263 |
| Kruskal–Wallis, roses | H = 24.26, ε² = 0.048 |
| Ridge / tree / baseline, MAE UZS | 327,697 / 367,044 / 881,400 |
| Ridge / tree / baseline, MdAPE | 29.0% / 24.9% / 57.4% |

All five stakeholder queries can be listed with `python -m priceintel query`
(no arguments).

Query 01 and the dashboard's Price position page should agree with the table
above to the decimal. If they do not, something is wrong — they read the same
comparable set the analysis uses, and a disagreement between them was a real
defect found on 12 December 2026 (see `docs/ai-use-log.md`).

### 9. The dashboard

```
python -m priceintel dashboard --db data\replay.db
```

Then open **http://127.0.0.1:8000**. Nine pages: Overview, What to look at,
Price position, Analysis, Models, Coverage, Price changes, Market and discounts,
Data quality. All nine returned HTTP 200 on the clean clone, the slowest in
1.5 seconds. Timings vary by a factor of two or three depending on what the
operating system has cached; anything under a few seconds is normal.

Any query is also available as JSON:

```
http://127.0.0.1:8000/api/01_price_position_by_category.json
```

Stop the server with Ctrl+C. It binds to 127.0.0.1 only and answers GET and HEAD
only — it never writes to either database.

Add `--port 8099` if port 8000 is in use.

### 10. Secret's synthetic operational data

```
python -m priceintel fixtures --load
python -m priceintel check-integrity
python -m priceintel fixtures --clear
```

Loads 5 clients, 5 orders, 5 payments, 6 order items and 5 products, every row
flagged `is_synthetic = 1`. The shop takes orders by phone and keeps no digital
record, so these tables exist to demonstrate the schema; nothing in them reaches
any analysis, and the dashboard prints the synthetic count beside every total.

---

## Two things that look like failures and are not

**`python -m priceintel quality --db data\replay.db --purpose assessed` ends in
`overall: fail`.** Three of the thirteen rows fail, and all three are correct:

- `scheduled_slot_completion` — 72.2% against a 95% target. This is objective O1,
  and the report states plainly that it was missed. 39 of 54 elapsed scheduled
  slots reached every operator group and 5 slots never started at all.
- `freshness_days` and `group_freshness_days` — these measure the age of the
  newest observation, and they are designed to fail when collection has stopped.
  The snapshot's newest observation is 6 December 2026, so on a replay they fail
  by however many days have passed since. That is the check working: a silently
  dead scheduler must be visible. It is not a defect in the archived data.

Everything else passes, including `duplicate_observations = 0` and
`orphan_observations = 0`, which are the constraints proving themselves.

---

## If you do want to watch the collector run

```
python -m priceintel collect --shop probuket --max-pages 2
```

This contacts one live website. It reads `robots.txt` first and refuses the whole
shop for that run if it cannot be read; it waits the longer of the site's own
`Crawl-delay` and the configured delay between requests; it identifies itself in
the user agent with a link to this repository; and it logs every HTTP attempt,
including failures, to `fetch_log`.

Because the approved window has closed, the run is labelled `dev` and is excluded
from every assessed figure.

---

## Summary of timings on the test machine

| Step | Time |
|---|---|
| Clone | 1 min 29 s |
| Create venv | 9 s |
| `pip install` | 1 min 04 s |
| `init-db` | 0.4 s |
| `pytest` (338 tests) | 57 s |
| Load snapshot | 8 s |
| `refresh --no-collect` | 4.3 s |
| Dashboard, slowest page | 1.5 s |

Total, from nothing to a working dashboard showing the report's figures: about
three and a half minutes of commands, plus the clone and the install.
