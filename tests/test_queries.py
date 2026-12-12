"""The five stakeholder queries: each one runs, and each answers its question correctly on a small
dataset built so that the right answer is known by hand.

The fixture gives UZFLORA four bouquets: three at 200k / 300k / 400k and one discounted to 260k from
400k, which counts at its regular (old) price, so the competitor median is 350k. Secret has three
offers at 330k / 360k / 390k, median 360k, so Q1 must report +2.9% (360/350 - 1). One UZFLORA product
is observed twice at different prices, which also proves repeated observations are collapsed."""
import pytest

from priceintel import config
from priceintel.analysis.categories import classify_listings, load_rules
from priceintel.analysis.features import build_features
from priceintel.queries import QueryError, available, format_table, question_of, run
from priceintel.reference.offers import import_offers
from tests.conftest import TS, add_fetch, add_run, shop_id

QUERIES = available(config.QUERIES_DIR)


RULES_VERSION = load_rules(config.CATEGORY_RULES_FILE).version


def params(**over):
    base = {"rules_version": RULES_VERSION, "purpose": "test", "min_items": 3, "limit": 20,
            # The window every query that touches Secret's side must hold both sides to.
            # Wide enough to cover this fixture's dates; the real window is in config.
            "window_start": "2026-10-01", "window_end": "2026-11-30"}
    return base | over


def add_product(conn, run_id, fetch_id, title, price, *, shop="uzflora", slug, old=None,
                observed_at=TS, site_category="bukety", is_from=0):
    host = {"uzflora": "uzflora.com", "probuket": "pro-buket.uz"}[shop]
    listing_id = conn.execute(
        "INSERT INTO listings (shop_id, url, first_seen_run_id, first_seen_at, last_seen_at,"
        " last_title, site_category) VALUES (?, ?, ?, ?, ?, ?, ?)"
        " ON CONFLICT (shop_id, url) DO UPDATE SET last_seen_at = excluded.last_seen_at"
        " RETURNING listing_id",
        (shop_id(conn, shop), f"https://{host}/product/{slug}/", run_id, TS, observed_at, title,
         site_category)).fetchone()[0]
    conn.execute(
        "INSERT INTO price_observations (listing_id, run_id, fetch_id, observed_at, source_type,"
        " title, price_uzs, old_price_uzs, is_from_price)"
        " VALUES (?, ?, ?, ?, 'scrape', ?, ?, ?, ?)",
        (listing_id, run_id, fetch_id, observed_at, title, price, old, is_from))
    return listing_id


@pytest.fixture
def market(market_db, tmp_path):
    rules = load_rules(config.CATEGORY_RULES_FILE)
    first = add_run(market_db, purpose="test")
    fetch1 = add_fetch(market_db, first)
    for i, price in enumerate((200_000, 300_000, 400_000), start=1):
        add_product(market_db, first, fetch1, f"Букет {i}", price, slug=f"b{i}")
    add_product(market_db, first, fetch1, "Букет со скидкой", 260_000, slug="sale", old=400_000)
    # A second run: one product changes price, which Q3 must find and Q1 must collapse.
    second = add_run(market_db, purpose="test")
    fetch2 = add_fetch(market_db, second)
    add_product(market_db, second, fetch2, "Букет 1", 240_000, slug="b1",
                observed_at="2026-10-21T06:00:00Z")
    # Secret: three bouquet offers at 330k / 360k / 390k, so the median is 360k. Imported through
    # the real importer (CSV fallback shape) rather than inserted by hand.
    csv_path = tmp_path / "secret_offers.csv"
    lines = ["published_at,post_url,price_uzs,title"]
    for i, price in enumerate((330_000, 360_000, 390_000), start=1):
        lines.append(f"2026-11-0{i}T09:00:00,https://t.me/secret_flowersuz/90{i},{price},"
                     f"Букет Secret {i}")
    csv_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    import_offers(market_db, csv_path, exported_at="2026-11-21", consent_note="synthetic test data",
                  purpose="test", rules=rules)
    classify_listings(market_db, rules)
    # The queries read v_comparable_listings, which needs the price-unit features, so the fixture
    # runs the same two steps the pipeline does. Without this the comparable set is empty.
    build_features(market_db, rules)
    return market_db


@pytest.mark.parametrize("name", sorted(n for n in QUERIES if n[0].isdigit()))
def test_every_query_runs_and_states_its_question(market, name):
    columns, rows = run(market, QUERIES[name], params())
    assert columns, f"{name} returned no columns"
    assert question_of(QUERIES[name]).startswith("Q")
    format_table(columns, rows)        # must not raise on real output


def test_price_position_uses_regular_prices_and_the_minimum_evidence_rule(market):
    columns, rows = run(market, QUERIES["01_price_position_by_category"], params())
    row = dict(zip(columns, next(r for r in rows if r[0] == "bouquets_unspecified")))
    # Competitor median over 4 products: 200k, 300k, 400k and the discounted one at its OLD price
    # (400k) -> median 350k. Secret median 360k -> +2.9%.
    assert row["competitor_products"] == 4
    assert row["competitor_median_uzs"] == 350_000
    assert row["secret_median_uzs"] == 360_000
    assert row["difference_pct"] == pytest.approx(2.9, abs=0.05)
    assert row["evidence"] == "displayed"


def test_price_position_hides_a_comparison_with_too_little_evidence(market):
    columns, rows = run(market, QUERIES["01_price_position_by_category"], params(min_items=10))
    assert rows and all(dict(zip(columns, r))["evidence"] == "insufficient_evidence" for r in rows)


def test_coverage_counts_products_not_observations(market):
    columns, rows = run(market, QUERIES["02_category_coverage"], params())
    row = dict(zip(columns, rows[0]))
    assert row["n_products"] == 4 and row["secret_offers"] == 3
    assert row["verdict"] == "comparison can be displayed"


def test_price_changes_finds_the_one_product_that_moved(market):
    columns, rows = run(market, QUERIES["03_price_changes"], params())
    assert len(rows) == 1
    row = dict(zip(columns, rows[0]))
    assert (row["was_uzs"], row["now_uzs"], row["change_uzs"]) == (200_000, 240_000, 40_000)
    assert row["change_pct"] == pytest.approx(20.0)


def test_a_price_change_is_still_reported_after_later_unchanged_observations(market):
    """A move does not stop being a move because the price then held steady.

    The query used to compare only a listing's last two observations. Collection ran twice a day,
    so on the finished dataset - where the last price move came two weeks before the window closed
    - it returned nothing at all, and the dashboard page meant to answer "what moved?" sat empty
    while 411 listings had in fact moved.
    """
    # Two more runs that see "Букет 1" at the price it changed to: the move is now old news.
    for day in ("2026-10-22T06:00:00Z", "2026-10-23T06:00:00Z"):
        later = add_run(market, purpose="test")
        add_product(market, later, add_fetch(market, later), "Букет 1", 240_000, slug="b1",
                    observed_at=day)

    columns, rows = run(market, QUERIES["03_price_changes"], params())
    assert rows, "the earlier price change disappeared once the price held steady"
    row = dict(zip(columns, rows[0]))
    assert (row["was_uzs"], row["now_uzs"], row["change_uzs"]) == (200_000, 240_000, 40_000)


def test_collection_health_reports_runs_and_quarantine(market):
    columns, rows = run(market, QUERIES["04_collection_health"], params())
    row = dict(zip(columns, rows[0]))
    assert row["runs"] == 2 and row["records_quarantined"] == 0


def test_discounts_use_the_latest_observation_only(market):
    columns, rows = run(market, QUERIES["05_discounts_in_market"], params())
    row = dict(zip(columns, rows[0]))
    assert row["products"] == 4 and row["on_sale"] == 1
    assert row["mean_discount_pct"] == pytest.approx(35.0)


def test_a_missing_parameter_is_refused_rather_than_guessed(market):
    with pytest.raises(QueryError, match="needs parameter"):
        run(market, QUERIES["01_price_position_by_category"], {"purpose": "test"})


def test_the_secret_side_is_held_to_the_window(market):
    """Both sides of the price-position query must cover the same dates.

    They did not: the Secret CTE read v_reference_distinct_offers with no date filter, so on the
    real export it took a median over four years of posts while the competitor side covered the
    28-day window. Running the query during viva practice is what exposed it - it reported 1,460
    Secret offers where the report said 24."""
    columns, rows = run(market, QUERIES["01_price_position_by_category"], params())
    inside = {r[columns.index("secret_offers")] for r in rows}
    assert inside == {3}, "all three fixture offers are inside the wide window"

    # Now a window that ends before the offers were published: Secret's side must empty out.
    _, narrow = run(market, QUERIES["01_price_position_by_category"],
                    params(window_start="2026-10-01", window_end="2026-10-31"))
    assert all(r[columns.index("secret_offers")] == 0 for r in narrow), (
        "an offer published outside the window cannot count towards the comparison")


def test_the_queries_count_only_products_the_comparison_can_use(market, tmp_path):
    """A single-stem rose must not enter the rose-bouquet median, in SQL as well as in Python.

    This reproduces a real defect. Query 01 joined `listing_categories`, so it counted every
    classified listing: on the assessed data it reported 670 rose products at a median of
    275,000 UZS and Secret +783.6%, where the analysis uses the 465 comparable ones at 475,000
    and reports +411.6%. The dashboard's Price position page runs this query, so it contradicted
    its own Analysis page. Both queries now read `v_comparable_listings`.
    """
    run_id = add_run(market, purpose="test")
    fetch = add_fetch(market, run_id)
    # Three rose bundles: median 700,000. These are the comparable products.
    for i, price in enumerate((600_000, 700_000, 800_000), start=1):
        add_product(market, run_id, fetch, f"Букет из 25 роз {i}", price, slug=f"rb{i}",
                    site_category="rozy")
    # Three single stems in the same category, an order of magnitude cheaper. Comparable: no.
    for i, price in enumerate((20_000, 25_000, 30_000), start=1):
        add_product(market, run_id, fetch, f"Роза красная {i}", price, slug=f"rs{i}",
                    site_category="rozy")
    rules = load_rules(config.CATEGORY_RULES_FILE)
    classify_listings(market, rules)
    build_features(market, rules)

    # Secret needs rose offers of its own, or query 01's inner join drops the category.
    csv_path = tmp_path / "secret_roses.csv"
    lines = ["published_at,post_url,price_uzs,title"]
    for i, price in enumerate((900_000, 1_000_000, 1_100_000), start=1):
        lines.append(f"2026-11-1{i}T09:00:00,https://t.me/secret_flowersuz/95{i},{price},"
                     f"Букет из 25 роз Secret {i}")
    csv_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    import_offers(market, csv_path, exported_at="2026-11-21", consent_note="synthetic test data",
                  purpose="test", rules=rules)

    columns, rows = run(market, QUERIES["01_price_position_by_category"], params())
    roses = dict(zip(columns, next(r for r in rows if r[0] == "roses_mono")))
    assert roses["competitor_products"] == 3, "single stems were counted as rose bouquets"
    assert roses["competitor_median_uzs"] == 700_000, "a stem price moved the bouquet median"

    columns, rows = run(market, QUERIES["02_category_coverage"], params())
    coverage = dict(zip(columns, next(r for r in rows if r[0] == "roses_mono")))
    assert coverage["n_products"] == 3


def test_coverage_does_not_promise_a_comparison_the_analysis_cannot_make(market):
    """A product advertised only as "from X" has no firm price, so it can never enter a median.

    Counting it made query 02 answer "comparison can be displayed" for a cell the analysis
    reported as insufficient_evidence - on the assessed data, 70 listings of which 1 was usable.
    """
    run_id = add_run(market, purpose="test")
    fetch = add_fetch(market, run_id)
    # Inserted with the flag set: `price_observations` is append-only, so it cannot be set later.
    for i in range(1, 6):
        add_product(market, run_id, fetch, f"Букет от-цена {i}", 150_000, slug=f"from{i}",
                    is_from=1)
    rules = load_rules(config.CATEGORY_RULES_FILE)
    classify_listings(market, rules)
    build_features(market, rules)

    columns, rows = run(market, QUERIES["02_category_coverage"], params())
    row = dict(zip(columns, next(r for r in rows if r[0] == "bouquets_unspecified")))
    # The fixture's four firm-priced bouquets, and not the five starting-price-only ones.
    assert row["n_products"] == 4
