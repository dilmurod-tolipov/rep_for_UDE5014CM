"""Command line: ``python -m priceintel <command>``."""
import argparse
import sys
from pathlib import Path

from priceintel import config
from priceintel.db import MigrationError, connect, init_market_db, init_secret_db


def cmd_init_db(args) -> int:
    try:
        m_applied, n_shops = init_market_db(args.db, config.MARKET_MIGRATIONS, config.SHOPS_FILE,
                                           config.CATEGORY_RULES_FILE)
        s_applied, n_channels = init_secret_db(args.secret_db, config.SECRET_MIGRATIONS,
                                               config.SECRET_SOURCES_FILE)
    except MigrationError as e:
        print(f"error: {e}")
        return 1
    for name, path, applied, extra in (
            ("market_intel", args.db, m_applied, f"shops loaded: {n_shops}"),
            ("secret_shop", args.secret_db, s_applied, f"Secret channels loaded: {n_channels}")):
        print(f"{name}: {path}")
        print(f"  migrations applied now: {', '.join(applied) if applied else 'none (already up to date)'}")
        print(f"  {extra}")
    return 0


def cmd_import_reference(args) -> int:
    """Import Secret's offers from one export of its public channel (reference, not primary data)."""
    from priceintel.analysis.categories import load_rules
    from priceintel.reference.offers import ImportError_, import_offers
    conn = _open_existing(args.db)
    if conn is None:
        return 1
    try:
        s = import_offers(conn, args.file, exported_at=args.exported_at,
                          consent_note=args.consent_note, purpose=args.purpose,
                          rules=load_rules(args.rules))
    except (ImportError_, FileNotFoundError) as e:
        print(f"error: {e}")
        return 1
    print(f"reference import {s.import_id} [{args.purpose}] from {args.file}")
    print(f"  posts read: {s.rows_read}  offers stored: {s.rows_stored}  skipped: {s.rows_skipped}")
    for line in s.skipped[:10]:
        print(f"  - {line}")
    if s.notes:
        print(f"  {len(s.notes)} stored offer(s) needed a note, e.g.:")
        for line in s.notes[:3]:
            print(f"  . {line}")
    return 0


def cmd_reference_report(args) -> int:
    """Table 2: distinct Secret offers per category, with reposts collapsed."""
    from priceintel.reference.offers import distinct_offers_by_category
    conn = _open_existing(args.db)
    if conn is None:
        return 1
    rows = distinct_offers_by_category(conn, since=args.since, until=args.until)
    if not rows:
        print("no reference offers imported yet")
        return 0
    window = f" ({args.since or 'start'} .. {args.until or 'now'})"
    print(f"distinct Secret offers per category{window}; reposts counted once")
    for r in rows:
        print(f"  {str(r['category'] or 'unclassified'):24} {r['n_offers']:>5}")
    print(f"  {'total':24} {sum(r['n_offers'] for r in rows):>5}")
    return 0


def cmd_refresh(args) -> int:
    """Collect, classify, clean and analyse: a new record all the way to the decision output.

    This is the end-to-end path the system is for. Each stage is the same code the individual
    commands run - `refresh` only sequences them and stops at the first stage that fails, so a
    half-updated dashboard is never shown as if it were current."""
    from priceintel.analysis import comparison, eda, hypothesis, models
    from priceintel.analysis.categories import load_rules
    from priceintel.analysis.features import build_features
    from priceintel.analysis.categories import classify_listings
    from priceintel.analysis.pipeline import build_dataset
    from priceintel.collect.runner import CollectError, collect

    conn = _open_existing(args.db)
    if conn is None:
        return 1
    rules = load_rules(args.rules)

    if args.collect:
        codes = [r["code"] for r in conn.execute(
            "SELECT code FROM shops WHERE is_active = 1 AND is_own_shop = 0 ORDER BY code")]
        try:
            summary = collect(conn, codes, purpose=args.purpose, triggered_by="manual",
                              max_pages=args.max_pages)
        except CollectError as e:
            print(f"error: {e}")
            return 1
        print(f"1/5 collect     run {summary.run_id} {summary.status}: "
              f"{summary.observations_saved} observations, "
              f"{summary.shops_collected}/{summary.shops_expected} groups")
        if summary.status == "failed":
            print("      collection failed; nothing downstream is rebuilt")
            return 2
    else:
        print("1/5 collect     skipped (--no-collect): using the records already stored")

    counts = classify_listings(conn, rules)
    units = build_features(conn, rules)
    print(f"2/5 classify    {sum(counts.values())} listings, "
          f"{units.get('per_item', 0)} per item / {units.get('per_bundle', 0)} per bundle / "
          f"{units.get('per_stem', 0)} per stem")

    try:
        run_id, stages = build_dataset(conn, purpose=args.purpose, rules_version=rules.version,
                                       window_start=args.window_start, window_end=args.window_end)
    except ValueError as e:
        print(f"error: {e}")
        return 1
    print(f"3/5 pipeline    build {run_id}: {stages.products_included} usable products "
          f"of {stages.products_in}")

    tests = hypothesis.groups_differ_within_category(
        comparison.competitor_prices(conn, run_id))
    hypothesis.store(conn, run_id, tests)
    results = comparison.run_comparison(conn, run_id, replicates=args.replicates)
    displayed = sum(1 for r in results if r.evidence == "displayed")
    print(f"4/5 analyse     {len(tests)} tests, {len(results)} comparisons ({displayed} displayed)")

    model_results = models.evaluate(conn, run_id)
    models.store(conn, run_id, model_results)
    figures = eda.write_figures(conn, run_id, args.figures)
    print(f"5/5 models      {len(model_results)} models scored, {len(figures)} figures written")

    from priceintel.web.data import decision_table
    ranked = [r for r in decision_table(conn, run_id) if r["evidence"] == "displayed"]
    decision = ranked[0] if ranked else None
    if decision:
        print(f"\ndecision output: look at {decision['category']} first - the dearest group's "
              f"median is {decision['spread_pct']:.0f}% above the cheapest, across "
              f"{decision['groups_compared']} groups with at least 10 usable products each "
              f"({decision['groups']})")
    else:
        print("\ndecision output: no category yet has two groups with at least 10 usable "
              "products; the dashboard's decision page shows why")
    print(f"the dashboard now serves this build: python -m priceintel dashboard")
    return 0


def cmd_analyse(args) -> int:
    """Run the whole analysis on the newest dataset: figures, tests, comparison, models, robustness."""
    from priceintel.analysis import comparison, eda, hypothesis, models, robustness
    conn = _open_existing(args.db)
    if conn is None:
        return 1
    row = conn.execute(
        "SELECT pipeline_run_id, purpose, window_start, window_end, products_included"
        " FROM pipeline_runs WHERE purpose = ? ORDER BY pipeline_run_id DESC LIMIT 1",
        (args.purpose,)).fetchone()
    if row is None:
        print(f"error: no {args.purpose} dataset; run `python -m priceintel pipeline` first")
        return 1
    run_id = row["pipeline_run_id"]
    print(f"analysis of pipeline run {run_id} [{row['purpose']}], window {row['window_start']}"
          f"..{row['window_end']}, {row['products_included']} usable products\n")

    figures = eda.write_figures(conn, run_id, args.figures)
    print(f"exploratory figures ({len(figures)}):")
    for path in figures:
        print(f"  {path}")

    print("\nsummary by category and operator group:")
    print(f"{'category':22}{'group':18}{'n':>5}{'median UZS':>13}{'IQR UZS':>12}{'outliers':>9}")
    for r in eda.summary_statistics(conn, run_id):
        print(f"{r['category']:22}{r['operator_group']:18}{r['n_products']:>5}"
              f"{r['median_uzs']:>13,}{r['iqr_uzs']:>12,}{r['outliers']:>9}")

    prices = comparison.competitor_prices(conn, run_id)
    tests = hypothesis.groups_differ_within_category(prices)
    for category in sorted({c for c, _ in prices}):
        tests.extend(hypothesis.pairwise_within_category(prices, category))
    # Secret's offers must be filtered to the same window as the competitor prices (ADR-007).
    secret = comparison.secret_prices(conn, window_start=row["window_start"],
                                      window_end=row["window_end"])
    for (category, group), group_prices in sorted(prices.items()):
        tests.append(hypothesis.secret_versus_group(secret.get(category, []), group_prices,
                                                    category, group))
    hypothesis.store(conn, run_id, tests)
    print(f"\nhypothesis tests ({len(tests)} stored):")
    for t in tests:
        if t.method == "kruskal_wallis":
            p_text = "n/a" if t.p_value is None else f"p={t.p_value:.4f} (Holm {t.p_adjusted:.4f})"
            print(f"  {t.scope:24} {p_text:28} {t.conclusion[:70]}")

    results = comparison.run_comparison(conn, run_id, min_items=args.min_items,
                                        replicates=args.replicates)
    displayed = [r for r in results if r.evidence == "displayed"]
    print(f"\nprice-position comparison: {len(displayed)} displayed of {len(results)}"
          f" (bootstrap B={args.replicates:,})")
    if not displayed:
        print("  every comparison is insufficient evidence: no category has the required number"
              " of items on both sides (run `import-reference` if the export is not loaded)")

    model_results = models.evaluate(conn, run_id)
    models.store(conn, run_id, model_results)
    print(f"\nmodels ({len(model_results)}), grouped cross-validation by listing:")
    table = {(r["model_name"], r["metric"]): r["value"]
             for r in models.comparison_table(conn, run_id) if r["scope"] == "all"}
    print(f"{'model':28}{'MAE UZS':>14}{'MdAPE %':>11}")
    for name in ("category_median_baseline", "ridge", "decision_tree"):
        if (name, "mae_uzs") in table:
            print(f"{name:28}{table[(name, 'mae_uzs')]:>14,.0f}{table[(name, 'mdape_pct')]:>11.1f}")
    baseline = table.get(("category_median_baseline", "mae_uzs"))
    if baseline:
        better = [n for n in ("ridge", "decision_tree")
                  if table.get((n, "mae_uzs"), float("inf")) < baseline]
        print(f"  {'improves on the baseline: ' + ', '.join(better) if better else 'the baseline is not beaten'}")

    if not args.skip_robustness:
        checks = robustness.run_all(conn, run_id, window_start=row["window_start"],
                                    window_end=row["window_end"])
        print(f"\nrobustness checks ({len(checks)}):")
        for c in checks:
            shift = "" if c.median_shift_pct is None else f"  medians move {c.median_shift_pct:.1f}%"
            print(f"  {c.variant:22} {c.description:48}{shift}")
            print(f"    {c.note}")
    return 0


def cmd_pipeline(args) -> int:
    """Rebuild the analysis dataset from the collected observations."""
    from priceintel.analysis.categories import load_rules
    from priceintel.analysis.pipeline import build_dataset, dataset_summary
    conn = _open_existing(args.db)
    if conn is None:
        return 1
    rules_version = args.rules_version or load_rules(args.rules).version
    try:
        run_id, counts = build_dataset(conn, purpose=args.purpose, window_start=args.window_start,
                                       window_end=args.window_end, rules_version=rules_version)
    except ValueError as e:
        print(f"error: {e}")
        return 1
    print(f"pipeline run {run_id} [{args.purpose}] window {args.window_start}..{args.window_end}"
          f" rules {rules_version}")
    print("  observations read          {:>7,}".format(counts.observations_in))
    print("  - starting prices dropped  {:>7,}".format(counts.observations_from_price))
    print("  = observations used        {:>7,}".format(counts.observations_used))
    print("  products summarised        {:>7,}".format(counts.products_in))
    print("  - no analysis category     {:>7,}".format(counts.products_no_category))
    print("  - priced per stem          {:>7,}".format(counts.products_per_stem))
    print("  = products included        {:>7,}".format(counts.products_included))
    print("  outliers flagged (kept)    {:>7,}".format(counts.products_outliers_flagged))
    print()
    print(f"{'category':22}{'group':18}{'products':>9}{'outliers':>9}{'min UZS':>12}{'max UZS':>12}")
    for row in dataset_summary(conn, run_id):
        print(f"{row['category']:22}{row['operator_group']:18}{row['n_products']:>9}"
              f"{row['outliers']:>9}{row['min_price_uzs']:>12,}{row['max_price_uzs']:>12,}")
    return 0


def cmd_query(args) -> int:
    """Run one of the stakeholder queries in sql/queries/, or list them."""
    from priceintel.queries import QueryError, available, format_table, question_of, run
    queries = available(config.QUERIES_DIR)
    if args.list or not args.name:
        print("stakeholder queries (sql/queries/):")
        for name, path in sorted(queries.items()):
            if name[0].isdigit():
                print(f"  {name}")
                print(f"      {question_of(path)}")
        return 0
    if args.name not in queries:
        print(f"error: no query {args.name!r}; use --list")
        return 1
    conn = _open_existing(args.db)
    if conn is None:
        return 1
    params = {"rules_version": args.rules_version, "purpose": args.purpose,
              "min_items": args.min_items, "limit": args.limit,
              "window_start": config.APPROVED_WINDOW_START,
              "window_end": config.APPROVED_WINDOW_END}
    if params["rules_version"] is None:
        from priceintel.analysis.categories import load_rules
        params["rules_version"] = load_rules(args.rules).version
    try:
        columns, rows = run(conn, queries[args.name], params)
    except QueryError as e:
        print(f"error: {e}")
        return 1
    print(question_of(queries[args.name]))
    print(f"[purpose={args.purpose}, rules={params['rules_version']}, min_items={args.min_items}]")
    print()
    print(format_table(columns, rows))
    return 0


def cmd_quality(args) -> int:
    """Run the data-quality checks and record them in data_quality_checks."""
    from priceintel.quality import run_checks
    conn = _open_existing(args.db)
    if conn is None:
        return 1
    rules_version = args.rules_version
    if rules_version is None:
        from priceintel.analysis.categories import load_rules
        rules_version = load_rules(args.rules).version
    results = run_checks(conn, purpose=args.purpose, rules_version=rules_version,
                         store=not args.no_store)
    width = max(len(r.check_name) for r in results)
    print(f"data-quality checks [purpose={args.purpose}, rules={rules_version}]")
    for r in results:
        target = "" if r.threshold is None else f" (threshold {r.threshold:g} {r.unit})"
        print(f"  {r.status.upper():4} {r.check_name.ljust(width)} {r.measured:>10,.2f} {r.unit}{target}")
        if r.detail:
            print(f"       {r.detail}")
    worst = "fail" if any(r.status == "fail" for r in results) else (
        "warn" if any(r.status == "warn" for r in results) else "pass")
    print(f"  overall: {worst}")
    return 0 if worst != "fail" else 4


def cmd_snapshot(args) -> int:
    """Write a committed CSV snapshot of the collected data, with provenance and a manifest."""
    from priceintel.snapshot import write_snapshot
    conn = _open_existing(args.db)
    if conn is None:
        return 1
    out = Path(args.out) if args.out else config.SNAPSHOT_DIR / f"{args.purpose}-{args.label or 'latest'}"
    result = write_snapshot(conn, out, purpose=args.purpose,
                            include_reference=args.include_reference, label=args.label)
    print(f"snapshot of {args.purpose} data -> {result.directory}")
    for table, n in result.rows.items():
        print(f"  {table:22} {n:>7,} rows")
    print(f"  commit {result.commit[:10]}{' (dirty)' if result.dirty else ''}; manifest written")
    if result.dirty:
        print("  note: the working tree was modified, so this snapshot is not reproducible from a"
              " commit; commit first for assessed snapshots")
    return 0


def cmd_dashboard(args) -> int:
    """Serve the dashboard over both databases."""
    from priceintel.web.app import serve
    if not Path(args.db).exists():
        print(f"error: {args.db} does not exist; run `python -m priceintel init-db` first")
        return 1
    secret = Path(args.secret_db) if Path(args.secret_db).exists() else None
    return serve(args.db, secret, host=args.host, port=args.port)


def cmd_fixtures(args) -> int:
    """Load or remove Secret's synthetic operational data (clients, orders, payments, staff)."""
    from priceintel.secret.fixtures import FixtureError, clear_fixtures, load_fixtures, synthetic_counts
    conn = _open_existing(args.secret_db)
    if conn is None:
        return 1
    try:
        if args.clear:
            removed = clear_fixtures(conn)
            total = sum(removed.values())
            print(f"removed {total} synthetic row(s)" if total else "nothing to remove")
            for table, n in removed.items():
                if n:
                    print(f"  {table:24} {n}")
            return 0
        if args.load:
            counts = load_fixtures(conn, args.file)
            print(f"loaded synthetic demonstration data from {args.file}")
            for table, n in counts.items():
                print(f"  {table:24} {n}")
            print("every row is is_synthetic = 1 and is excluded from the price analysis")
            return 0
        counts = synthetic_counts(conn)
        total = sum(counts.values())
        print(f"{args.secret_db}: {total} synthetic row(s)"
              + ("" if total else " (use --load to add the demonstration data)"))
        for table, n in counts.items():
            print(f"  {table:24} {n}")
        return 0
    except FixtureError as e:
        print(f"error: {e}")
        return 1
    finally:
        conn.close()


def cmd_record_delivery_terms(args) -> int:
    """Record one shop's published delivery terms, as read from its own page on a given date."""
    import sqlite3
    conn = _open_existing(args.db)
    if conn is None:
        return 1
    shop = conn.execute("SELECT shop_id, is_mirror FROM shops WHERE code = ?",
                        (args.shop,)).fetchone()
    if shop is None:
        codes = [r[0] for r in conn.execute("SELECT code FROM shops ORDER BY code")]
        print(f"error: unknown shop {args.shop!r}; known: {', '.join(codes)}")
        return 1
    try:
        conn.execute(
            "INSERT INTO shop_delivery_terms (shop_id, observed_on, source_url, delivery_fee_uzs,"
            " free_delivery_threshold_uzs, same_day, zone_note, raw_text, recorded_by)"
            " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (shop["shop_id"], args.observed_on, args.source_url, args.fee, args.free_over,
             None if args.same_day is None else int(args.same_day), args.zone_note, args.raw_text,
             args.recorded_by))
    except sqlite3.IntegrityError as e:
        print(f"error: {e}")
        return 1
    print(f"recorded {args.shop} delivery terms as read on {args.observed_on}")
    for r in conn.execute("SELECT * FROM v_shop_delivery_terms_latest ORDER BY code"):
        fee = "not stated" if r["delivery_fee_uzs"] is None else f"{r['delivery_fee_uzs']:,} UZS"
        free = ("not stated" if r["free_delivery_threshold_uzs"] is None
                else f"free over {r['free_delivery_threshold_uzs']:,} UZS")
        print(f"  {r['code']:13} {r['observed_on']}  fee {fee}; {free}")
    conn.close()
    return 0


def cmd_check_integrity(args) -> int:
    from priceintel.integrity import cross_db_orphans
    market, secret = _open_existing(args.db), _open_existing(args.secret_db)
    if market is None or secret is None:
        return 1
    problems = cross_db_orphans(market, secret)
    print("cross-database check: OK" if not problems else f"{len(problems)} problem(s):")
    for p in problems:
        print(f"  ! {p}")
    return 0 if not problems else 3


def cmd_db_info(args) -> int:
    if not Path(args.db).exists():
        print(f"error: {args.db} does not exist; run `python -m priceintel init-db` first")
        return 1
    conn = connect(args.db)
    print(f"database: {args.db}")
    for r in conn.execute("SELECT version, filename, applied_at FROM schema_migrations ORDER BY version"):
        print(f"  migration {r['version']}  {r['filename']}  applied {r['applied_at']}")
    tables = [r["name"] for r in conn.execute(
        "SELECT name FROM sqlite_master WHERE type = 'table' AND name NOT LIKE 'sqlite_%' ORDER BY name")]
    print("  rows per table:")
    for t in tables:
        n = conn.execute(f'SELECT COUNT(*) FROM "{t}"').fetchone()[0]
        print(f"    {t:22} {n}")
    print("  shops:")
    for r in conn.execute(
            "SELECT code, operator, is_active, robots_status FROM shops ORDER BY is_active DESC, code"):
        state = "active  " if r["is_active"] else "inactive"
        print(f"    {r['code']:13} {state} robots={r['robots_status']:15} operator={r['operator']}")
    conn.close()
    return 0


def _open_existing(path):
    if not Path(path).exists():
        print(f"error: {path} does not exist; run `python -m priceintel init-db` first")
        return None
    return connect(path)


def cmd_collect(args) -> int:
    from priceintel.collect.runner import CollectError, collect
    conn = _open_existing(args.db)
    if conn is None:
        return 1
    codes = args.shop
    if args.all:
        codes = [r["code"] for r in conn.execute(
            "SELECT code FROM shops WHERE is_active = 1 AND is_own_shop = 0 ORDER BY code")]
    if not codes:
        print("error: give --shop CODE (repeatable) or --all")
        return 1
    try:
        s = collect(conn, codes, purpose=args.purpose, triggered_by=args.trigger,
                    max_pages=args.max_pages)
    except CollectError as e:
        print(f"error: {e}")
        return 1
    print(f"run {s.run_id} [{args.purpose}] status={s.status}")
    print(f"  pages ok/requested: {s.pages_ok}/{s.pages_requested}  robots-skipped: {s.robots_skipped}")
    print(f"  observations saved: {s.observations_saved}  duplicates skipped: {s.duplicates_skipped}"
          f"  rejected (quarantined): {s.records_rejected}")
    for e in s.errors[:10]:
        print(f"  ! {e}")
    return 0 if s.status in ("success", "partial") else 2


def cmd_listings(args) -> int:
    conn = _open_existing(args.db)
    if conn is None:
        return 1
    sql = "SELECT * FROM v_latest_prices WHERE 1 = 1"
    params: list = []
    if args.shop:
        sql += " AND shop = ?"
        params.append(args.shop)
    if args.run:
        sql += " AND run_id = ?"
        params.append(args.run)
    sql += " ORDER BY observed_at DESC, listing_id DESC LIMIT ?"
    params.append(args.limit)
    rows = conn.execute(sql, params).fetchall()
    if not rows:
        print("no observations yet")
        return 0
    print(f"{'shop':10} {'price UZS':>11} {'old':>11} {'observed (UTC)':20} {'run':>4} {'purpose':8} title / url")
    for r in rows:
        old = f"{r['old_price_uzs']:,}" if r["old_price_uzs"] else ""
        price = ("от " if r["is_from_price"] else "") + f"{r['price_uzs']:,}"
        print(f"{r['shop']:10} {price:>11} {old:>11} {r['observed_at']:20} {r['run_id']:>4} "
              f"{r['purpose']:8} {r['title'][:45]}\n{'':66}{r['url']}")
    return 0


def cmd_classify(args) -> int:
    """Assign categories to stored listings from the versioned rules file."""
    from priceintel.analysis.categories import RulesError, classify_listings, load_rules
    conn = _open_existing(args.db)
    if conn is None:
        return 1
    try:
        rules = load_rules(args.rules)
        counts = classify_listings(conn, rules, shop_codes=args.shop or None)
        from priceintel.analysis.features import build_features
        units = build_features(conn, rules, shop_codes=args.shop or None)
    except RulesError as e:
        print(f"error: {e}")
        return 1
    print(f"rules {rules.version} ({rules.source_file}, sha256 {rules.sha256[:12]}...)")
    print(f"listings classified: {sum(counts.values())}")
    for code in rules.categories:
        if counts.get(code):
            print(f"  {code:22} {counts[code]:>5}")
    excluded = counts.get("out_of_scope", 0) + counts.get("unclassified", 0)
    print(f"  (excluded from analysis: {excluded} = out_of_scope + unclassified)")
    print("what one price buys:")
    for unit in ("per_item", "per_bundle", "per_stem"):
        if units.get(unit):
            print(f"  {unit:22} {units[unit]:>5}")
    print(f"  (per_stem listings are reported separately, never pooled into a category median)")
    return 0


def cmd_category_report(args) -> int:
    """Table 1: distinct listings per category and operator group, for one rules version."""
    from priceintel.analysis.categories import coverage_rows, load_rules
    conn = _open_existing(args.db)
    if conn is None:
        return 1
    version = args.rules_version or load_rules(args.rules).version
    rows = coverage_rows(conn, version, purpose=args.purpose)
    if not rows:
        print(f"no classifications for rules version {version}; run `classify` first")
        return 0
    operators = sorted({r["operator"] for r in rows})
    categories = sorted({r["category"] for r in rows})
    n = {(r["operator"], r["category"]): r["n_listings"] for r in rows}
    own = {r["operator"] for r in rows if r["is_own_shop"]}
    scope = f", purpose={args.purpose}" if args.purpose else ""
    print(f"distinct listings per category and operator group (rules {version}{scope})")
    print(f"{'category':22}" + "".join(f"{o[:13]:>15}" for o in operators) + f"{'total':>8}")
    for cat in categories:
        cells = "".join(f"{n.get((o, cat), 0):>15,}" for o in operators)
        print(f"{cat:22}{cells}{sum(n.get((o, cat), 0) for o in operators):>8,}")
    print(f"{'total':22}" + "".join(
        f"{sum(n.get((o, c), 0) for c in categories):>15,}" for o in operators))
    for o in operators:
        if o in own:
            print(f"note: {o} is the own shop (reference data), not a competitor group")
    return 0


def cmd_runs(args) -> int:
    conn = _open_existing(args.db)
    if conn is None:
        return 1
    rows = conn.execute("SELECT * FROM scrape_runs ORDER BY run_id DESC LIMIT ?", (args.limit,)).fetchall()
    for r in rows:
        print(f"run {r['run_id']:>4} {r['started_at']} {r['purpose']:8} {r['triggered_by']:9} "
              f"{r['status']:8} pages {r['pages_ok']}/{r['pages_requested']} "
              f"obs {r['observations_saved']} rejected {r['records_rejected']} "
              f"commit {r['git_commit'][:10]}{' (dirty)' if r['git_dirty'] else ''}")
    return 0


def cmd_backup(args) -> int:
    from priceintel.backup import backup_db
    out = Path(args.out)
    for src in (args.db, args.secret_db):
        if not Path(src).exists():
            print(f"error: {src} does not exist")
            return 1
        info = backup_db(Path(src), out / Path(src).name)
        total = sum(info["rows"].values())
        print(f"{Path(src).name}: integrity={info['integrity']} rows={total} sha256={info['sha256'][:16]}... -> {info['path']}")
    return 0


def cmd_restore(args) -> int:
    from priceintel.backup import restore_db
    src = Path(args.backup_dir)
    for dest in (args.db, args.secret_db):
        backup = src / Path(dest).name
        if not backup.exists():
            print(f"error: {backup} not found")
            return 1
        info = restore_db(backup, Path(dest))
        print(f"restored {dest} from {backup}: integrity={info['integrity']} rows={sum(info['rows'].values())}")
    return 0


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="python -m priceintel", description=__doc__)
    sub = p.add_subparsers(dest="command", required=True)

    s = sub.add_parser("init-db", help="create/upgrade both databases and load shops and Secret's channel")
    s.add_argument("--db", type=Path, default=config.MARKET_DB)
    s.add_argument("--secret-db", type=Path, default=config.SECRET_DB)
    s.set_defaults(func=cmd_init_db)

    s = sub.add_parser("import-reference",
                       help="import Secret's offers from the channel export (reference data)")
    s.add_argument("file", help="Telegram Desktop export (result.json) or a CSV price log")
    s.add_argument("--db", type=Path, default=config.MARKET_DB)
    s.add_argument("--rules", type=Path, default=config.CATEGORY_RULES_FILE)
    s.add_argument("--exported-at", required=True, help="date the export file was produced (YYYY-MM-DD)")
    s.add_argument("--consent-note", required=True,
                   help="the basis for using these prices academically, recorded with the import (ADR-010)")
    s.add_argument("--purpose", choices=["dev", "assessed"], default="dev")
    s.set_defaults(func=cmd_import_reference)

    s = sub.add_parser("reference-report", help="Table 2: distinct Secret offers per category")
    s.add_argument("--db", type=Path, default=config.MARKET_DB)
    s.add_argument("--since", help="first publication date to include (YYYY-MM-DD)")
    s.add_argument("--until", help="last publication date to include (YYYY-MM-DD)")
    s.set_defaults(func=cmd_reference_report)

    s = sub.add_parser("refresh", help="collect, classify, clean and analyse in one command")
    s.add_argument("--db", type=Path, default=config.MARKET_DB)
    s.add_argument("--rules", type=Path, default=config.CATEGORY_RULES_FILE)
    s.add_argument("--purpose", choices=["dev", "assessed", "test"], default="assessed")
    s.add_argument("--window-start", default=config.APPROVED_WINDOW_START)
    s.add_argument("--window-end", default=config.APPROVED_WINDOW_END)
    s.add_argument("--figures", default="docs/analysis/figures")
    s.add_argument("--replicates", type=int, default=5000)
    s.add_argument("--max-pages", type=int, default=150)
    s.add_argument("--no-collect", dest="collect", action="store_false",
                   help="rebuild from the records already stored, without fetching")
    s.set_defaults(func=cmd_refresh, collect=True)

    s = sub.add_parser("analyse", help="EDA figures, hypothesis tests, comparison, models,"
                                      " robustness")
    s.add_argument("--db", type=Path, default=config.MARKET_DB)
    s.add_argument("--purpose", choices=["dev", "assessed", "test"], default="assessed")
    s.add_argument("--figures", default="docs/analysis/figures")
    s.add_argument("--min-items", type=int, default=10)
    s.add_argument("--replicates", type=int, default=5000, help="bootstrap replicates (plan: 5,000)")
    s.add_argument("--skip-robustness", action="store_true")
    s.set_defaults(func=cmd_analyse)

    s = sub.add_parser("pipeline", help="rebuild the analysis dataset (cleaning, transformation,"
                                       " features, splits)")
    s.add_argument("--db", type=Path, default=config.MARKET_DB)
    s.add_argument("--rules", type=Path, default=config.CATEGORY_RULES_FILE)
    s.add_argument("--rules-version")
    s.add_argument("--purpose", choices=["dev", "assessed", "test"], default="assessed")
    s.add_argument("--window-start", default=config.APPROVED_WINDOW_START)
    s.add_argument("--window-end", default=config.APPROVED_WINDOW_END)
    s.set_defaults(func=cmd_pipeline)

    s = sub.add_parser("query", help="run a stakeholder query from sql/queries/")
    s.add_argument("name", nargs="?", help="query name, e.g. price_position_by_category")
    s.add_argument("--list", action="store_true", help="list the queries and their questions")
    s.add_argument("--db", type=Path, default=config.MARKET_DB)
    s.add_argument("--rules", type=Path, default=config.CATEGORY_RULES_FILE)
    s.add_argument("--rules-version", help="default: the version of the current rules file")
    s.add_argument("--purpose", choices=["dev", "assessed", "test"], default="assessed")
    s.add_argument("--min-items", type=int, default=10,
                   help="minimum offers and products for a displayed comparison (plan: 10)")
    s.add_argument("--limit", type=int, default=20)
    s.set_defaults(func=cmd_query)

    s = sub.add_parser("quality", help="run the data-quality checks and record the results")
    s.add_argument("--db", type=Path, default=config.MARKET_DB)
    s.add_argument("--rules", type=Path, default=config.CATEGORY_RULES_FILE)
    s.add_argument("--rules-version")
    s.add_argument("--purpose", choices=["dev", "assessed", "test"], default="assessed")
    s.add_argument("--no-store", action="store_true", help="print only, do not record the results")
    s.set_defaults(func=cmd_quality)

    s = sub.add_parser("snapshot", help="write a committed CSV snapshot of the collected data")
    s.add_argument("--db", type=Path, default=config.MARKET_DB)
    s.add_argument("--out", help="default: data/snapshots/<purpose>-<label>")
    s.add_argument("--purpose", choices=["dev", "assessed", "test"], default="assessed")
    s.add_argument("--label", default="", help="e.g. cp2 or 2026-11-29")
    s.add_argument("--include-reference", action="store_true",
                   help="also export Secret's reference offers (submission package only)")
    s.set_defaults(func=cmd_snapshot)

    s = sub.add_parser("dashboard", help="serve the dashboard (both databases) on localhost")
    s.add_argument("--db", type=Path, default=config.MARKET_DB)
    s.add_argument("--secret-db", type=Path, default=config.SECRET_DB)
    s.add_argument("--host", default="127.0.0.1")
    s.add_argument("--port", type=int, default=8000)
    s.set_defaults(func=cmd_dashboard)

    s = sub.add_parser("fixtures",
                       help="load, clear or count Secret's synthetic operational data")
    s.add_argument("--secret-db", type=Path, default=config.SECRET_DB)
    s.add_argument("--file", type=Path, default=config.SECRET_FIXTURES_FILE)
    g = s.add_mutually_exclusive_group()
    g.add_argument("--load", action="store_true", help="insert the synthetic demonstration data")
    g.add_argument("--clear", action="store_true", help="remove synthetic rows (real rows are kept)")
    s.set_defaults(func=cmd_fixtures)

    s = sub.add_parser("record-delivery-terms",
                       help="record a shop's published delivery terms, read from its own page")
    s.add_argument("shop", help="shop code, e.g. probuket")
    s.add_argument("--db", type=Path, default=config.MARKET_DB)
    s.add_argument("--observed-on", required=True, help="date the page was read (YYYY-MM-DD)")
    s.add_argument("--source-url", required=True, help="the page the terms were read from")
    s.add_argument("--raw-text", required=True, help="the sentence on the page, quoted")
    s.add_argument("--recorded-by", required=True, help="who read the page")
    s.add_argument("--fee", type=int, help="delivery fee in UZS; omit if the page does not say")
    s.add_argument("--free-over", type=int, help="free-delivery threshold in UZS, if stated")
    s.add_argument("--same-day", type=int, choices=[0, 1], help="1 if same-day delivery is offered")
    s.add_argument("--zone-note", help="districts or zones the terms apply to")
    s.set_defaults(func=cmd_record_delivery_terms)

    s = sub.add_parser("check-integrity", help="cross-database orphan check")
    s.add_argument("--db", type=Path, default=config.MARKET_DB)
    s.add_argument("--secret-db", type=Path, default=config.SECRET_DB)
    s.set_defaults(func=cmd_check_integrity)

    s = sub.add_parser("backup", help="consistent, verified copies of both databases")
    s.add_argument("--out", default="data/backups/latest")
    s.add_argument("--db", type=Path, default=config.MARKET_DB)
    s.add_argument("--secret-db", type=Path, default=config.SECRET_DB)
    s.set_defaults(func=cmd_backup)

    s = sub.add_parser("restore", help="replace both databases with a verified backup")
    s.add_argument("backup_dir")
    s.add_argument("--db", type=Path, default=config.MARKET_DB)
    s.add_argument("--secret-db", type=Path, default=config.SECRET_DB)
    s.set_defaults(func=cmd_restore)

    s = sub.add_parser("db-info", help="show migrations, row counts and shops")
    s.add_argument("--db", type=Path, default=config.MARKET_DB)
    s.set_defaults(func=cmd_db_info)

    s = sub.add_parser("collect", help="scrape competitor catalogues into market_intel")
    s.add_argument("--db", type=Path, default=config.MARKET_DB)
    s.add_argument("--shop", action="append", default=[], help="shop code, e.g. uzflora (repeatable)")
    s.add_argument("--all", action="store_true", help="all active competitor shops")
    s.add_argument("--purpose", choices=["dev", "assessed"], default="dev",
                   help="'assessed' only after approval, from committed code (default: dev)")
    s.add_argument("--trigger", choices=["manual", "scheduled"], default="manual")
    s.add_argument("--max-pages", type=int, default=60, help="safety cap per shop")
    s.set_defaults(func=cmd_collect)

    s = sub.add_parser("listings", help="show the latest price of each collected listing")
    s.add_argument("--db", type=Path, default=config.MARKET_DB)
    s.add_argument("--shop")
    s.add_argument("--run", type=int, help="only listings whose latest observation is from this run")
    s.add_argument("--limit", type=int, default=20)
    s.set_defaults(func=cmd_listings)

    s = sub.add_parser("classify", help="assign analysis categories to stored listings (text only)")
    s.add_argument("--db", type=Path, default=config.MARKET_DB)
    s.add_argument("--rules", type=Path, default=config.CATEGORY_RULES_FILE)
    s.add_argument("--shop", action="append", default=[], help="shop code (repeatable; default: all)")
    s.set_defaults(func=cmd_classify)

    s = sub.add_parser("category-report", help="Table 1: distinct listings per category and operator")
    s.add_argument("--db", type=Path, default=config.MARKET_DB)
    s.add_argument("--rules", type=Path, default=config.CATEGORY_RULES_FILE)
    s.add_argument("--rules-version", help="report an older rules version instead of the current file")
    s.add_argument("--purpose", choices=["dev", "assessed", "test"],
                   help="only listings observed in runs of this purpose")
    s.set_defaults(func=cmd_category_report)

    s = sub.add_parser("runs", help="show recent collection runs")
    s.add_argument("--db", type=Path, default=config.MARKET_DB)
    s.add_argument("--limit", type=int, default=10)
    s.set_defaults(func=cmd_runs)
    return p


def _use_utf8(stream) -> None:
    """Make a console stream able to print the data this project collects.

    Most product titles are Russian or Uzbek. A Windows console still defaults to a legacy code
    page, where printing one of those titles raises UnicodeEncodeError and the command dies with a
    traceback instead of an answer - which is exactly what `query 03_price_changes` did on
    12 December, on a machine with no PYTHONIOENCODING set. Reconfiguring here fixes every
    subcommand at once; errors="replace" means an unprintable character degrades to "?" rather
    than taking the whole command down.
    """
    try:
        stream.reconfigure(encoding="utf-8", errors="replace")
    except (AttributeError, ValueError):  # already wrapped, or not a real stream (tests, pipes)
        pass


def main(argv=None) -> int:
    _use_utf8(sys.stdout)
    _use_utf8(sys.stderr)
    args = build_parser().parse_args(argv)
    return args.func(args)
