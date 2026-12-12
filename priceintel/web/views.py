"""The dashboard's pages: HTML, the JSON API, and the validation of user input.

Routing is a pure function (``render``) that takes a path and the query parameters and returns a
``Response``. No sockets, no globals: the HTTP server in ``app.py`` only turns requests into those
two arguments, which means every page and every validation rule is unit-testable
(``tests/test_dashboard.py``).

Input handling follows one rule: **a value that is not understood is refused with a message, never
silently replaced by a default.** `?purpose=secret` returns 400 and says which purposes exist, rather
than quietly showing assessed data. The only values accepted are the ones the database actually
offers, which also keeps user input away from SQL - purposes, rules versions and categories are
checked against lists read from the database, and every query is parameterised.
"""
from dataclasses import dataclass
from html import escape

from priceintel.web import charts
from priceintel.web.data import (
    Databases,
    Selection,
    categories,
    comparison_rows,
    decision_table,
    hypothesis_rows,
    latest_analysis,
    model_rows,
    robustness_variants,
    daily_collection,
    headline,
    integrity,
    median_price_by_group,
    product_prices,
    purposes,
    quality_results,
    rules_versions,
    secret_shop_state,
)

PAGES = (("/", "Overview"), ("/decision", "What to look at"), ("/price-position", "Price position"),
         ("/analysis", "Analysis"), ("/models", "Models"), ("/coverage", "Coverage"),
         ("/changes", "Price changes"), ("/market", "Market and discounts"),
         ("/quality", "Data quality"))

STYLE = """
:root {
  --bg: #f7f5f2; --panel: #ffffff; --ink: #16151a; --muted: #6b6762; --line: #e4ded6;
  --soft: #f0ece6; --accent: #7d4f9c;
  --c1: #7d4f9c; --c2: #2f7383; --c3: #a86f2e; --c4: #8c6f5e; --c5: #4d6f43;
  --up: #a33f5b; --down: #2f7383; --pass: #2f7050; --warn: #a86f2e; --fail: #a33f5b;
  --maxw: 1480px;
  --shadow: 0 1px 2px rgba(20,16,10,.05), 0 6px 20px rgba(20,16,10,.045);
}
@media (prefers-color-scheme: dark) {
  :root:not([data-theme="light"]) {
    --bg: #131318; --panel: #1c1b21; --ink: #eeebe6; --muted: #a39d95; --line: #322f38;
    --soft: #24232b; --accent: #b48ad0;
    --c1: #b48ad0; --c2: #74b4c2; --c3: #d6a765; --c4: #bfa08c; --c5: #93b885;
    --up: #e0859a; --down: #74b4c2; --pass: #7fc49a; --warn: #d6a765; --fail: #e0859a;
    --shadow: 0 1px 2px rgba(0,0,0,.4), 0 6px 20px rgba(0,0,0,.25);
  }
}
* { box-sizing: border-box; }
html { -webkit-text-size-adjust: 100%; }
body { margin: 0; background: var(--bg); color: var(--ink);
       font: 16px/1.6 "Segoe UI", system-ui, -apple-system, "Helvetica Neue", sans-serif;
       font-variant-numeric: tabular-nums; }
.wrap { max-width: var(--maxw); margin: 0 auto; padding: 0 28px; }

/* ---- header and tabs ---------------------------------------------------- */
header { background: var(--panel); border-bottom: 1px solid var(--line);
         position: sticky; top: 0; z-index: 5; }
.brand { display: flex; align-items: baseline; gap: 14px; flex-wrap: wrap;
         padding: 18px 0 4px; }
h1 { font-size: 21px; font-weight: 650; letter-spacing: -.015em; margin: 0; }
.brand .where { color: var(--muted); font-size: 14px; }
nav { display: flex; flex-wrap: wrap; gap: 2px; margin-top: 10px; }
nav a { display: inline-block; padding: 9px 14px; color: var(--muted); text-decoration: none;
        font-size: 14.5px; border-radius: 8px 8px 0 0; border-bottom: 3px solid transparent; }
nav a:hover { color: var(--ink); background: var(--soft); }
nav a.on { color: var(--ink); font-weight: 600; border-bottom-color: var(--accent);
           background: var(--soft); }

/* ---- page furniture ----------------------------------------------------- */
main { padding-bottom: 40px; }
h2 { font-size: 22px; font-weight: 650; letter-spacing: -.015em; margin: 30px 0 4px; }
h3 { font-size: 15px; font-weight: 650; margin: 0 0 8px; letter-spacing: .01em; }
.sub { color: var(--muted); font-size: 15px; margin: 0 0 18px; }
.explain { background: var(--soft); border: 1px solid var(--line);
           border-left: 4px solid var(--accent); border-radius: 10px;
           padding: 16px 20px; margin: 0 0 20px; font-size: 14.5px; max-width: 1100px; }
.explain h3 { color: var(--accent); text-transform: uppercase; font-size: 12px;
              letter-spacing: .08em; }
.explain ul { margin: 0; padding-left: 20px; }
.explain li { margin: 5px 0; }
.explain li strong, .explain p strong { font-weight: 650; }
.explain p { margin: 6px 0; }
.lede { font-size: 16.5px; line-height: 1.55; margin: 0 0 10px; }
.headline { background: var(--panel); border: 1px solid var(--line);
            border-top: 4px solid var(--accent); border-radius: 14px;
            padding: 24px 28px; margin: 18px 0; box-shadow: var(--shadow); }
.headline .kicker { font-size: 12px; text-transform: uppercase; letter-spacing: .1em;
                    color: var(--muted); margin: 0 0 8px; }
.headline .answer { font-size: 30px; font-weight: 650; letter-spacing: -.02em; line-height: 1.2;
                    margin: 0 0 12px; }
.headline .answer em { font-style: normal; color: var(--accent); }
.headline p { margin: 0; font-size: 15.5px; max-width: 95ch; color: var(--ink); }
.headline .why { color: var(--muted); margin-top: 10px; }

/* ---- controls ----------------------------------------------------------- */
form.controls { display: flex; flex-wrap: wrap; gap: 14px; align-items: flex-end;
                background: var(--panel); border: 1px solid var(--line); border-radius: 12px;
                padding: 14px 18px; margin: 0 0 20px; box-shadow: var(--shadow); }
label { display: block; font-size: 12px; color: var(--muted); margin-bottom: 4px;
        text-transform: uppercase; letter-spacing: .06em; }
select, input[type=number] { padding: 8px 10px; border: 1px solid var(--line); border-radius: 8px;
                             background: var(--bg); color: var(--ink); font: inherit;
                             font-size: 15px; }
button { padding: 9px 18px; border: 0; border-radius: 8px; background: var(--accent); color: #fff;
         font: inherit; font-weight: 600; cursor: pointer; }
button:hover { filter: brightness(1.08); }

/* ---- cards -------------------------------------------------------------- */
.cards { display: grid; grid-template-columns: repeat(auto-fit, minmax(190px, 1fr)); gap: 14px;
         margin-bottom: 20px; }
.card { background: var(--panel); border: 1px solid var(--line); border-radius: 12px;
        padding: 16px 18px; box-shadow: var(--shadow); }
.card .n { font-size: 30px; font-weight: 650; letter-spacing: -.02em; line-height: 1.15; }
.card .k { font-size: 13px; color: var(--muted); margin-top: 2px; }

/* ---- panels, tables, charts --------------------------------------------- */
.panel { background: var(--panel); border: 1px solid var(--line); border-radius: 14px;
         padding: 20px 22px; margin: 16px 0; overflow-x: auto; box-shadow: var(--shadow); }
table { border-collapse: collapse; width: 100%; font-size: 14px; }
th, td { text-align: left; padding: 10px 16px 10px 0; border-bottom: 1px solid var(--line);
         white-space: nowrap; }
th { color: var(--muted); font-weight: 600; font-size: 12px; text-transform: uppercase;
     letter-spacing: .06em; border-bottom: 2px solid var(--line); }
tbody tr:nth-child(even) { background: color-mix(in srgb, var(--soft) 55%, transparent); }
tbody tr:hover { background: var(--soft); }
tbody tr:last-child td { border-bottom: 0; }
td.num, th.num { text-align: right; }
td strong { font-weight: 650; }
.chart { width: 100%; height: auto; display: block; }
.chart-title { font-size: 14px; fill: var(--ink); font-weight: 650; }
.tick { font-size: 12px; fill: var(--muted); }
.axis-label { font-size: 12px; fill: var(--muted); }
.axis { stroke: var(--line); stroke-width: 1; }
.grid { stroke: var(--line); stroke-width: 1; stroke-dasharray: 2 3; }
.muted-text { font-size: 14px; fill: var(--muted); }

/* ---- status, notes, footer ---------------------------------------------- */
.pill { font-size: 12px; font-weight: 600; padding: 3px 10px; border-radius: 999px; color: #fff;
        display: inline-block; white-space: nowrap; }
.pass { background: var(--pass); } .warn { background: var(--warn); } .fail { background: var(--fail); }
.note { color: var(--muted); font-size: 14px; }
.error { border-left: 3px solid var(--fail); padding-left: 12px; }
footer { color: var(--muted); font-size: 13px; line-height: 1.6; margin: 36px 0 44px;
         padding-top: 18px; border-top: 1px solid var(--line); max-width: 1100px; }
@media (max-width: 760px) {
  .wrap { padding: 0 16px; }
  nav a { padding: 8px 10px; font-size: 14px; }
  .card .n { font-size: 24px; }
  .panel { padding: 16px; }
}
"""


@dataclass
class Response:
    body: str
    status: int = 200
    content_type: str = "text/html; charset=utf-8"


class BadInput(ValueError):
    """User input that is not understood; answered with 400 and an explanation."""


# ---------------------------------------------------------------------------
# Input validation
# ---------------------------------------------------------------------------

def _int(params: dict, name: str, default: int, low: int, high: int) -> int:
    raw = params.get(name, [""])[0] or ""
    if not raw:
        return default
    try:
        value = int(raw)
    except ValueError:
        raise BadInput(f"{name} must be a whole number, not {raw!r}")
    if not low <= value <= high:
        raise BadInput(f"{name} must be between {low} and {high}, not {value}")
    return value


def _choice(params: dict, name: str, options: list[str], default: str) -> str:
    raw = params.get(name, [""])[0] or ""
    if not raw:
        return default
    if raw not in options:
        raise BadInput(f"{name}={raw!r} is not available; choose one of: {', '.join(options)}")
    return raw


def selection_from(params: dict, db: Databases) -> Selection:
    available_purposes = purposes(db.market)
    versions = rules_versions(db.market) or [""]
    purpose = _choice(params, "purpose", available_purposes,
                      "assessed" if "assessed" in available_purposes else available_purposes[0])
    rules_version = _choice(params, "rules", versions, versions[0])
    category = _choice(params, "category", [""] + categories(db.market, rules_version), "")
    return Selection(purpose=purpose, rules_version=rules_version,
                     min_items=_int(params, "min_items", 10, 1, 1000),
                     category=category,
                     limit=_int(params, "limit", 20, 1, 500))


# ---------------------------------------------------------------------------
# HTML building blocks
# ---------------------------------------------------------------------------

def _controls(path: str, db: Databases, sel: Selection, *, with_category=False,
              with_min_items=False, with_limit=False) -> str:
    def options(values, chosen, blank=None):
        out = [f'<option value=""{" selected" if chosen == "" else ""}>{escape(blank)}</option>'] \
            if blank else []
        out += [f'<option value="{escape(v)}"{" selected" if v == chosen else ""}>{escape(v)}</option>'
                for v in values]
        return "".join(out)

    bits = [f'<form class="controls" method="get" action="{escape(path)}">',
            '<div><label for="purpose">Data</label>'
            f'<select id="purpose" name="purpose">{options(purposes(db.market), sel.purpose)}'
            '</select></div>',
            '<div><label for="rules">Category rules</label>'
            f'<select id="rules" name="rules">{options(rules_versions(db.market), sel.rules_version)}'
            '</select></div>']
    if with_category:
        bits.append('<div><label for="category">Category</label><select id="category" '
                    f'name="category">{options(categories(db.market, sel.rules_version), sel.category, "all categories")}'
                    '</select></div>')
    if with_min_items:
        bits.append('<div><label for="min_items">Minimum items to display</label>'
                    f'<input id="min_items" type="number" name="min_items" min="1" max="1000" '
                    f'value="{sel.min_items}"></div>')
    if with_limit:
        bits.append('<div><label for="limit">Rows</label>'
                    f'<input id="limit" type="number" name="limit" min="1" max="500" '
                    f'value="{sel.limit}"></div>')
    bits.append('<button type="submit">Update</button></form>')
    return "".join(bits)


def _table(columns: list[str], rows: list[tuple], *, highlight: str = "") -> str:
    if not rows:
        return '<p class="note">No rows for this selection.</p>'
    numeric = [all(isinstance(r[i], (int, float)) or r[i] is None for r in rows)
               for i in range(len(columns))]
    head = "".join(f'<th class="{"num" if numeric[i] else ""}">{escape(c.replace("_", " "))}</th>'
                   for i, c in enumerate(columns))
    body = []
    for row in rows:
        cells = []
        for i, value in enumerate(row):
            text = "" if value is None else (f"{value:,}" if isinstance(value, int) else str(value))
            if highlight and columns[i] == highlight:
                klass = {"displayed": "pass", "pass": "pass", "warn": "warn",
                         "fail": "fail"}.get(str(value), "warn")
                text = f'<span class="pill {klass}">{escape(str(value))}</span>'
            else:
                text = escape(text)
            cells.append(f'<td class="{"num" if numeric[i] else ""}">{text}</td>')
        body.append("<tr>" + "".join(cells) + "</tr>")
    return (f'<div class="panel"><table><thead><tr>{head}</tr></thead>'
            f'<tbody>{"".join(body)}</tbody></table></div>')


def _spread(values: list[float]) -> str:
    """Minimum, quartiles, median and maximum under a distribution chart.

    A histogram of one skewed category can look like a single bar, which says little; the numbers
    below it say how wide the range really is. On the development data this is how the per-stem rose
    listings (about 18,000 UZS) became visible beside whole bouquets costing millions."""
    if not values:
        return ""
    ordered = sorted(values)
    def at(fraction):
        return ordered[min(int(fraction * (len(ordered) - 1)), len(ordered) - 1)]
    stats = (("min", ordered[0]), ("25%", at(0.25)), ("median", at(0.5)), ("75%", at(0.75)),
             ("max", ordered[-1]))
    cells = " &nbsp;·&nbsp; ".join(f"{label} <strong>{value:,.0f}</strong>" for label, value in stats)
    return f'<p class="note">UZS: {cells}</p>'


def _explain(*points: str, heading: str = "How to read this page") -> str:
    """The short plain-English note at the top of a page.

    A reader who has not built the system cannot be expected to know what a category median is, or
    why a cell says "insufficient evidence". Each page therefore states, in ordinary words, what
    question it answers, how to read its numbers, and the one thing it does not prove. The text is
    written here rather than in a template so it sits beside the code that produces the figures.
    """
    items = "".join(f"<li>{point}</li>" for point in points)
    return f'<div class="explain"><h3>{escape(heading)}</h3><ul>{items}</ul></div>'


def _page(path: str, title: str, subtitle: str, body: str, *, status: int = 200,
          explain: str = "") -> Response:
    nav = "".join(f'<a href="{escape(href)}"{" class=\"on\"" if href == path else ""}>'
                  f'{escape(label)}</a>' for href, label in PAGES)
    html = (f'<!doctype html><html lang="en"><head><meta charset="utf-8">'
            f'<meta name="viewport" content="width=device-width, initial-scale=1">'
            f'<title>{escape(title)} - Secret price intelligence</title>'
            f'<style>{STYLE}</style></head><body>'
            f'<header><div class="wrap">'
            f'<div class="brand"><h1>Competitive price intelligence</h1>'
            f'<span class="where">Secret, a flower shop in Tashkent &middot; '
            f'four competitor operator groups &middot; 9 November - 6 December 2026</span></div>'
            f'<nav>{nav}</nav></div></header><main class="wrap">'
            f'<h2>{escape(title)}</h2><p class="sub">{subtitle}</p>{explain}{body}'
            f'<footer>Data collected by this project\'s own scrapers. Secret\'s own offers are '
            f'reference data, imported from an export of its public channel, and are never used in '
            f'any model. '
            f'Figures describe the sampled shops and window only.</footer>'
            f'</main></body></html>')
    return Response(html, status)


# ---------------------------------------------------------------------------
# Pages
# ---------------------------------------------------------------------------

def page_overview(db: Databases, sel: Selection) -> Response:
    h = headline(db.market, sel)
    cards = "".join(
        f'<div class="card"><div class="n">{value:,}</div><div class="k">{escape(label)}</div></div>'
        for label, value in (("distinct competitor products", h["products"]),
                             ("price observations", h["observations"]),
                             ("collection runs", h["runs"]),
                             ("operator groups", h["groups"]),
                             ("Secret offers inside the window", h["secret_offers"]),
                             ("records quarantined", h["quarantined"])))
    labels, series = daily_collection(db.market, sel)
    cats, medians = median_price_by_group(db.market, sel)
    state = secret_shop_state(db)
    problems = integrity(db)
    synthetic = state.get("synthetic", {})
    shop_rows = "".join(
        f"<tr><td>{escape(t)}</td><td class='num'>{n:,}</td>"
        f"<td class='num'>{synthetic[t]:,}</td></tr>" if t in synthetic else
        f"<tr><td>{escape(t)}</td><td class='num'>{n:,}</td><td class='num'>-</td></tr>"
        for t, n in state.get("counts", {}).items())
    body = (f'{_controls("/", db, sel)}'
            f'<div class="cards">{cards}</div>'
            f'<p class="note">Newest observation: {escape(str(h["newest"] or "none yet"))}. '
            f'Showing <strong>{escape(sel.purpose)}</strong> data under category rules '
            f'<strong>{escape(sel.rules_version)}</strong>. Secret\'s export holds '
            f'{h["secret_offers_all"]:,} distinct offers over four years of its channel; the '
            f'{h["secret_offers"]:,} published inside the approved window are the only ones any '
            f'comparison uses, so both sides cover the same four weeks.</p>'
            # Two charts, not one: observations and a percentage share no axis, and drawing them
            # together would flatten the success rate against a much larger count.
            f'<div class="panel">{charts.line_chart(labels, {"observations saved": series["observations saved"]}, title="Observations saved per day", value_label="observations")}</div>'
            f'<div class="panel">{charts.line_chart(labels, {"page success %": series["page success %"]}, title="Pages fetched and parsed per day", value_label="% of requested pages")}</div>'
            f'<div class="panel">{charts.grouped_bars(cats, medians, title="Median regular price by category and operator group", value_label="UZS")}</div>'
            f'<h2>Both databases</h2>'
            f'<div class="panel"><p class="note">market_intel holds the collected market data; '
            f'secret_shop holds the shop\'s own operational tables. Secret has no ordering system, '
            f'so every operational row here is a declared synthetic fixture and none '
            f'of it reaches the price analysis. The cross-database check below runs on every page '
            f'load, because SQLite cannot enforce a foreign key between two files.</p>'
            + (f'<table><thead><tr><th>secret_shop table</th><th class="num">rows</th>'
               f'<th class="num">of which synthetic</th></tr></thead>'
               f'<tbody>{shop_rows}</tbody></table>' if shop_rows else
               '<p class="note">secret_shop database not found.</p>')
            + ('<p class="note"><span class="pill pass">cross-database check OK</span></p>'
               if not problems else
               '<p class="error">' + "<br>".join(escape(p) for p in problems) + '</p>')
            + '</div>')
    return _page("/", "Overview", "Is the system collecting, and what does the market look like?",
                 body,
                 explain=_explain(
                     "The six figures below count what this system gathered itself from four "
                     "competitors' public catalogues. Every one of them can be traced back to the "
                     "web request, the collection run and the version of the code that produced it.",
                     "<strong>Observations are not products.</strong> One bouquet seen twice a day "
                     "for four weeks is one product and about 56 observations.",
                     "The two line charts show the health of collection, not prices: how much was "
                     "saved each day, and what share of the pages asked for were actually fetched "
                     "and read. A line that drops to the floor means a shop went quiet.",
                     "Secret's own offers are counted separately and never enter a model. They are "
                     "reference data from one export of the shop's public channel."))


def page_price_position(db: Databases, sel: Selection) -> Response:
    question, columns, rows = db.query("01_price_position_by_category", sel)
    shown = [r for r in rows if r[columns.index("evidence")] == "displayed"]
    chart = charts.bar_chart(
        [f"{r[columns.index('category')]} / {r[columns.index('operator_group')]}" for r in shown],
        [float(r[columns.index("difference_pct")]) for r in shown],
        title="Secret's median price against each competitor group",
        value_label="% difference", diverging=True)
    body = (f'{_controls("/price-position", db, sel, with_min_items=True)}'
            f'<p class="note">{escape(question)} A row is only drawn when both sides have at least '
            f'{sel.min_items} items; the table shows every pair with its counts, so an absent bar is '
            f'visible as insufficient evidence rather than missing.</p>'
            f'<div class="panel">{chart}</div>'
            f'{_table(columns, rows, highlight="evidence")}'
            f'<p class="note">Positive means Secret advertises higher. Differences may reflect '
            f'bouquet size, composition or presentation, so they do not show that equivalent '
            f'bouquets are over- or under-priced.</p>')
    return _page("/price-position", "Price position",
                 "100 × (Secret median ÷ competitor median − 1), per category and operator group",
                 body,
                 explain=_explain(
                     "One row per category and competitor: how far Secret's typical advertised "
                     "price sits above or below that shop's, as a percentage.",
                     "<strong>Positive means Secret advertises higher.</strong> +100% is twice the "
                     "price; +400% is five times it.",
                     "A bar is drawn only where both sides have enough comparable products. "
                     "Anything thinner is marked <em>insufficient evidence</em> and left without a "
                     "number, rather than guessed at.",
                     "This compares what the two shops <em>advertise</em>, not like-for-like "
                     "bouquets. A larger or more elaborate bouquet shows up here as a higher "
                     "price, so a gap is a reason to look, not proof of overpricing."))


def page_coverage(db: Databases, sel: Selection) -> Response:
    question, columns, rows = db.query("02_category_coverage", sel)
    prices = product_prices(db.market, sel)
    title = (f"Price distribution - {sel.category}" if sel.category
             else "Price distribution - all categories")
    body = (f'{_controls("/coverage", db, sel, with_category=True, with_min_items=True)}'
            f'<p class="note">{escape(question)}</p>'
            f'{_table(columns, rows, highlight="verdict")}'
            f'<div class="panel">{charts.histogram(prices, title=title, value_label="regular price, UZS")}'
            f'{_spread(prices)}</div>'
            f'<p class="note">{len(prices):,} distinct products in this selection, each counted once '
            f'at its median regular price. Listings showing only a "from" price are excluded. The '
            f'axis is linear and the data is not trimmed, so a single-stem listing priced beside '
            f'whole bouquets is visible as the long tail it is rather than hidden by a log scale.</p>')
    return _page("/coverage", "Coverage",
                 "What is there enough evidence to compare, and how are prices spread?", body,
                 explain=_explain(
                     "Which comparisons the data can actually support: how many usable products "
                     "each shop has in each category, and whether that clears the minimum.",
                     "The histogram shows how individual product prices are spread. Most products "
                     "are inexpensive and a few cost millions, which is why every figure in this "
                     "dashboard uses the <strong>median</strong> - the middle price - rather than "
                     "the average, which one costly bouquet would drag upwards.",
                     "Products advertising only a \"from\" price are left out, because a starting "
                     "price is not a price. On this data that removes more than half of them."))


def page_changes(db: Databases, sel: Selection) -> Response:
    question, columns, rows = db.query("03_price_changes", sel)
    chart = charts.bar_chart(
        [str(r[columns.index("product")])[:28] for r in rows[:12]],
        [float(r[columns.index("change_pct")]) for r in rows[:12]],
        title="Largest price moves", value_label="% change", diverging=True)
    body = (f'{_controls("/changes", db, sel, with_limit=True)}'
            f'<p class="note">{escape(question)} Each row is one listing\'s latest price change: '
            f'the observation where its price differed from the observation before it, so nothing '
            f'here is a new product.</p>'
            f'<div class="panel">{chart}</div>{_table(columns, rows)}')
    return _page("/changes", "Price changes", "What moved, and by how much?", body,
                 explain=_explain(
                     "Each listing's most recent price change: what it cost, what it costs now, "
                     "and when it moved. Negative is a price cut.",
                     "Nothing here is a new product: a listing has to have been seen twice, at two "
                     "different prices, to appear. A price that moved and then held steady still "
                     "counts - the move is reported with the date it happened.",
                     "A short promotion and a permanent repricing look identical from outside, so "
                     "treat a large move as something to check rather than a strategy change."))


def page_market(db: Databases, sel: Selection) -> Response:
    question, columns, rows = db.query("05_discounts_in_market", sel)
    chart = charts.bar_chart(
        [f"{r[columns.index('operator_group')]} / {r[columns.index('category')]}" for r in rows[:12]],
        [float(r[columns.index("on_sale_pct")] or 0) for r in rows[:12]],
        title="Share of products on sale", value_label="% of products")
    body = (f'{_controls("/market", db, sel)}'
            f'<p class="note">{escape(question)} Only the latest observation of each product is '
            f'used. Conditional promotions and delivery terms are recorded as flags, not folded into '
            f'a price.</p>'
            f'<div class="panel">{chart}</div>{_table(columns, rows)}')
    return _page("/market", "Market and discounts", "Who is discounting, and how deeply?", body,
                 explain=_explain(
                     "Which shops advertise sale prices, on what share of their products, and how "
                     "deep the discount is.",
                     "Only each product's most recent observation counts, so a product is never "
                     "counted twice.",
                     "\"On sale\" means the shop itself shows a struck-through price. Conditional "
                     "offers, such as free delivery above some amount, are recorded as flags and "
                     "never folded into the price."))


def page_quality(db: Databases, sel: Selection) -> Response:
    results = quality_results(db.market, sel)
    question, columns, rows = db.query("04_collection_health", sel)
    if results:
        checks = "".join(
            f'<tr><td><span class="pill {escape(r["status"])}">{escape(r["status"])}</span></td>'
            f'<td>{escape(r["check_name"].replace("_", " "))}</td>'
            f'<td class="num">{r["measured"]:,.2f}</td>'
            f'<td class="num">{"" if r["threshold"] is None else f"{r['threshold']:,.2f}"}</td>'
            f'<td>{escape(r["unit"])}</td><td>{escape(r["detail"] or "")}</td></tr>'
            for r in results)
        checks_html = (f'<div class="panel"><table><thead><tr><th></th><th>check</th>'
                       f'<th class="num">measured</th><th class="num">threshold</th><th>unit</th>'
                       f'<th>detail</th></tr></thead><tbody>{checks}</tbody></table>'
                       f'<p class="note">Recorded {escape(results[0]["run_at"])}; re-run with '
                       f'<code>python -m priceintel quality</code>.</p></div>')
    else:
        checks_html = ('<p class="note">No checks recorded for this data yet. Run '
                       '<code>python -m priceintel quality</code>.</p>')
    body = (f'{_controls("/quality", db, sel)}{checks_html}'
            f'<h2>Collection health</h2><p class="note">{escape(question)}</p>'
            f'{_table(columns, rows)}')
    return _page("/quality", "Data quality",
                 "Is the dataset fit for the planned analysis, and is collection healthy?", body,
                 explain=_explain(
                     "Each row is an automated check, with what was measured and the threshold "
                     "agreed before collection started.",
                     "These are the checks as they stood when they last ran, which is why the "
                     "freshness rows read zero days here: they were recorded while collection was "
                     "still going. Re-run <code>python -m priceintel quality</code> against this "
                     "archived window today and those rows turn red, because they measure whether "
                     "collection is still alive and the window has closed. "
                     "<strong>A red <span class=\"pill fail\">fail</span> does not always mean "
                     "the data is wrong.</strong>",
                     "<code>scheduled_slot_completion</code> fails for a real reason. Collection "
                     "missed slots in its first week, so 39 of 54 scheduled runs (72.2%) reached "
                     "every shop against a 95% target. That objective is reported as missed rather "
                     "than quietly dropped.",
                     "Records that failed validation are quarantined with the rule each one broke, "
                     "never deleted, so the rejects can be inspected."))


# ---------------------------------------------------------------------------
# Routing
# ---------------------------------------------------------------------------



def _no_analysis(path: str, title: str, sel: Selection, db: Databases) -> Response:
    """What an analysis page says before the pipeline has run: how to build it, not a blank page."""
    return _page(path, title, "No analysis has been built for this data yet",
                 f'{_controls(path, db, sel)}'
                 '<p class="note">Run the pipeline and the analysis:</p>'
                 '<div class="panel"><code>python -m priceintel pipeline --purpose '
                 f'{escape(sel.purpose)}</code><br>'
                 '<code>python -m priceintel analyse --purpose '
                 f'{escape(sel.purpose)}</code></div>')


def page_decision(db: Databases, sel: Selection) -> Response:
    """The decision-support output: the page the owner actually acts on."""
    build = latest_analysis(db.market, sel)
    if build is None:
        return _no_analysis("/decision", "What to look at", sel, db)
    rows = decision_table(db.market, build["pipeline_run_id"], min_items=sel.min_items)
    shown = [r for r in rows if r["evidence"] == "displayed"]
    chart = charts.bar_chart(
        [r["category"] for r in shown], [float(r["spread_pct"]) for r in shown],
        title="How far apart the sampled shops are, by category",
        value_label="% between the dearest and cheapest group median")
    comparisons = comparison_rows(db.market, build["pipeline_run_id"])
    displayed = [c for c in comparisons if c["evidence"] == "displayed"]

    body = [_controls("/decision", db, sel, with_min_items=True)]
    if shown:
        top = shown[0]
        # The single answer, given the weight it deserves: a reader who looks at nothing else on
        # this dashboard should still leave knowing which category to examine and why.
        body.append(
            f'<div class="headline"><p class="kicker">Look at this first</p>'
            f'<p class="answer">{escape(top["category"].replace("_", " "))} '
            f'&mdash; <em>{top["spread_pct"]:.0f}% apart</em></p>'
            f'<p>The shops selling this disagree more than in any other category. Across '
            f'{top["groups_compared"]} operator groups and {top["products"]:,} products, the '
            f'dearest shop\'s typical price is <strong>{top["spread_pct"]:.0f}%</strong> above the '
            f'cheapest &mdash; {top["cheapest_uzs"]:,} against {top["dearest_uzs"]:,} UZS.</p>'
            f'<p class="why">Where rival shops disagree this sharply about what a thing costs, a '
            f'price is worth checking. Where they all agree closely, there is little room to '
            f'argue. This says where to look, not what to charge.</p></div>')
    body.append(f'<div class="panel">{chart}</div>')
    if not shown:
        body.append('<p class="error">No category has two operator groups with enough usable '
                    'products to compare. The table below shows why.</p>')
    body.append(_table(["category", "groups", "products", "cheapest_uzs", "dearest_uzs",
                        "spread_pct", "evidence"],
                       [(r["category"], r["groups"] or "-", r["products"] or 0,
                         r["cheapest_uzs"], r["dearest_uzs"], r["spread_pct"], r["evidence"])
                        for r in rows], highlight="evidence"))
    body.append(f'<p class="note">Only groups with at least {sel.min_items} usable products are '
                f'compared, the same minimum every displayed comparison uses. Without it the '
                f'ranking is set by whichever category happens to hold one expensive product.</p>')
    body.append(
        f'<p class="note">Secret\'s own position: '
        + (f'{len(displayed)} comparison(s) displayed.' if displayed else
           'not available for any category. Secret\'s offers are imported once from an export of '
           'its public channel taken after the collection window closes; where a category has '
           'fewer offers or competitor products than the minimum, its comparison reads '
           'insufficient evidence. The figures above compare the sampled competitors with each '
           'other.')
        + ' Differences describe the observed assortments of these shops in this window; they do not '
          'show that equivalent bouquets are priced differently.</p>')
    return _page("/decision", "What to look at",
                 "Which categories warrant a closer look, and why", "".join(body),
                 explain=_explain(
                     "This is the one page the system exists to produce. It answers a single "
                     "question: <strong>of all the things this shop sells, which should its owner "
                     "examine first?</strong>",
                     "Categories are ranked by how far apart the competing shops' typical prices "
                     "are. Where rival shops disagree sharply about what a thing costs, a price is "
                     "worth checking; where they all agree, there is little room to argue.",
                     "A category appears only if at least two shops have enough comparable "
                     "products in it. Without that rule the ranking would be set by whichever "
                     "category happened to contain one unusually expensive item - which is "
                     "exactly what an earlier version of this page did.",
                     "It says where to look, not what to charge. The system sees advertised "
                     "prices only - never demand, cost or margin."))


def page_analysis(db: Databases, sel: Selection) -> Response:
    build = latest_analysis(db.market, sel)
    if build is None:
        return _no_analysis("/analysis", "Analysis", sel, db)
    run_id = build["pipeline_run_id"]
    tests = hypothesis_rows(db.market, run_id)
    group_tests = [t for t in tests if t["method"] == "kruskal_wallis"]
    pairwise = [t for t in tests if t["method"] == "permutation_median_difference"]
    comparisons = comparison_rows(db.market, run_id)
    variants = robustness_variants(db.market, run_id)

    stages = (f'<div class="panel"><p class="note">Dataset built '
              f'{escape(build["built_at"])} from window {escape(build["window_start"])} to '
              f'{escape(build["window_end"])} under category rules '
              f'{escape(build["rules_version"])}.</p>'
              f'<table><tbody>'
              f'<tr><td>observations read</td><td class="num">{build["observations_in"]:,}</td></tr>'
              f'<tr><td>starting prices, not used as prices</td>'
              f'<td class="num">{build["observations_from_price"]:,}</td></tr>'
              f'<tr><td>products summarised</td><td class="num">{build["products_in"]:,}</td></tr>'
              f'<tr><td>excluded: no analysis category</td>'
              f'<td class="num">{build["products_no_category"]:,}</td></tr>'
              f'<tr><td>excluded: priced per stem</td>'
              f'<td class="num">{build["products_per_stem"]:,}</td></tr>'
              f'<tr><td>excluded: only a starting price</td>'
              f'<td class="num">{build["products_starting_price_only"]:,}</td></tr>'
              f'<tr><td><strong>usable products</strong></td>'
              f'<td class="num"><strong>{build["products_included"]:,}</strong></td></tr>'
              f'<tr><td>outliers flagged (kept)</td>'
              f'<td class="num">{build["products_outliers_flagged"]:,}</td></tr>'
              f'</tbody></table></div>')

    def test_table(rows, caption):
        if not rows:
            # "none recorded" was all this said, which reads as "the test found nothing" when the
            # real cause is almost always that `refresh` was run and `analyse` was not: refresh
            # stops at the comparison, so the permutation tests and the robustness variants are
            # never written. Say which command fills the section.
            return (f'<p class="note">{escape(caption)}: none recorded. These are written by '
                    f'<code>python -m priceintel analyse</code>, which <code>refresh</code> does '
                    f'not run - refresh stops once the comparison is stored.</p>')
        columns = ["scope", "statistic", "p_value", "p_adjusted", "effect_name", "effect_size",
                   "n_observations"]
        values = [(r["scope"],
                   None if r["statistic"] is None else round(r["statistic"], 3),
                   None if r["p_value"] is None else round(r["p_value"], 5),
                   None if r["p_adjusted"] is None else round(r["p_adjusted"], 5),
                   r["effect_name"], None if r["effect_size"] is None else round(r["effect_size"], 3),
                   r["n_observations"]) for r in rows]
        return f'<h2>{escape(caption)}</h2>' + _table(columns, values)

    conclusions = "".join(
        f'<li><strong>{escape(t["scope"])}</strong>: {escape(t["conclusion"])}<br>'
        f'<span class="note">assumptions checked: {escape(t["assumptions"])}</span></li>'
        for t in group_tests)

    body = (f'{_controls("/analysis", db, sel)}{stages}'
            f'{test_table(group_tests, "Do the operator groups price a category alike?")}'
            f'<div class="panel"><ul>{conclusions}</ul></div>'
            f'{test_table(pairwise[:12], "Pairwise comparisons (permutation tests, Holm corrected)")}'
            f'<h2>Price position against Secret</h2>'
            + _table(["category", "operator_group", "n_products", "n_secret_offers",
                      "difference_pct", "ci_low_pct", "ci_high_pct", "evidence"],
                     [(c["category"], c["operator_group"], c["n_products"], c["n_secret_offers"],
                       None if c["difference_pct"] is None else round(c["difference_pct"], 1),
                       None if c["ci_low_pct"] is None else round(c["ci_low_pct"], 1),
                       None if c["ci_high_pct"] is None else round(c["ci_high_pct"], 1),
                       c["evidence"]) for c in comparisons], highlight="evidence")
            + f'<h2>Robustness checks</h2>'
            + _table(["variant", "categories", "rows_stored", "displayed"],
                     [(v["variant"], v["categories"], v["rows_stored"], v["displayed"])
                      for v in variants])
            + '<p class="note">Intervals are 95% percentile bootstrap intervals over resampled '
              'products. They describe the four sampled operator groups and this collection window, '
              'not the Tashkent market.</p>')
    return _page("/analysis", "Analysis",
                 "The hypothesis tests, the comparison and the robustness checks", body,
                 explain=_explain(
                     "The statistics behind the headline, in order: whether the shops price a "
                     "category alike, how far apart any two of them are, where Secret sits, and "
                     "whether the answers survive being poked at.",
                     "<strong>p-value:</strong> the chance of seeing a gap this large if the shops "
                     "really did price alike. Below 0.05 is treated as evidence of a real "
                     "difference. <strong>Holm corrected</strong> means the figure is adjusted for "
                     "testing several categories at once, which would otherwise manufacture a "
                     "result by chance.",
                     "<strong>The interval is the honest part.</strong> \"+49% [-4, 99]\" means "
                     "the best estimate is 49% dearer, but the data is consistent with anything "
                     "from slightly cheaper to twice the price. An interval that crosses zero "
                     "means the two shops cannot be told apart on this evidence.",
                     "The robustness table matters more than the p-values: <strong>drop one "
                     "operator group and every significant result disappears</strong>, because "
                     "only that group has enough comparable products in both categories."))


def page_models(db: Databases, sel: Selection) -> Response:
    build = latest_analysis(db.market, sel)
    if build is None:
        return _no_analysis("/models", "Models", sel, db)
    rows = model_rows(db.market, build["pipeline_run_id"])
    if not rows:
        return _no_analysis("/models", "Models", sel, db)
    overall = {(r["model_name"], r["metric"]): r["value"] for r in rows if r["scope"] == "all"}
    names = sorted({r["model_name"] for r in rows})
    chart = charts.bar_chart(
        names, [overall.get((n, "mae_uzs"), 0.0) for n in names],
        title="Mean absolute error by model (lower is better)", value_label="UZS")
    baseline = overall.get(("category_median_baseline", "mae_uzs"))
    better = [n for n in names if n != "category_median_baseline"
              and overall.get((n, "mae_uzs"), float("inf")) < (baseline or float("inf"))]
    verdict = (f"{', '.join(better)} improve on the category-median baseline."
               if better else "No model improves on the category-median baseline, which is a valid "
                              "result and is reported as one.")
    by_scope = [(r["scope"], r["model_name"], r["metric"], round(r["value"], 1)) for r in rows]
    body = (f'{_controls("/models", db, sel)}'
            f'<div class="panel">{chart}<p class="note">{escape(verdict)} Models are trained on '
            f'competitor data only and scored under grouped cross-validation, so every observation '
            f'of one listing stays in a single fold and no model is scored on a product it trained '
            f'on. Secret\'s reference offers never enter training, tuning or evaluation.</p></div>'
            + _table(["scope", "model_name", "metric", "value"], by_scope))
    return _page("/models", "Models",
                 "A category-median baseline against ridge and a decision tree", body,
                 explain=_explain(
                     "One question: can a model predict what a bouquet is advertised at better "
                     "than simply quoting the middle price of its category? The category median is "
                     "the baseline every model has to beat.",
                     "<strong>MAE</strong> is the average error in UZS and <strong>MdAPE</strong> "
                     "the typical error as a percentage of the real price. Lower is better for "
                     "both, and they can disagree: a model can be good on cheap bouquets and lose "
                     "badly on a few very expensive ones.",
                     "Nothing price-derived is used as an input - only category, shop, whether the "
                     "price is per stem or per bouquet, stem count, size and flower type.",
                     "Every split is grouped by listing, so the same product can never be in both "
                     "the training and the test data. Without that a model scores well by "
                     "remembering prices it has already seen."))


HANDLERS = {"/": page_overview, "/decision": page_decision, "/price-position": page_price_position,
            "/analysis": page_analysis, "/models": page_models, "/coverage": page_coverage,
            "/changes": page_changes, "/market": page_market, "/quality": page_quality}


def render(path: str, params: dict, db: Databases) -> Response:
    """Turn a path and query parameters into a response. The HTTP server does nothing else."""
    import json

    try:
        sel = selection_from(params, db)
    except BadInput as e:
        return _page(path, "Invalid input", "The request was not understood",
                     f'<p class="error">{escape(str(e))}</p>'
                     f'<p class="note"><a href="/">Back to the overview</a></p>', status=400)

    if path.startswith("/api/"):
        name = path[len("/api/"):].removesuffix(".json")
        matches = [k for k in db.queries if k == name or k.endswith(name)]
        if not matches:
            return Response(json.dumps({"error": f"unknown query {name!r}",
                                        "available": sorted(k for k in db.queries
                                                            if k[0].isdigit())}, indent=2),
                            404, "application/json; charset=utf-8")
        question, columns, rows = db.query(matches[0], sel)
        payload = {"query": matches[0], "question": question, "selection": sel.as_params(),
                   "columns": columns, "rows": [dict(zip(columns, r)) for r in rows]}
        return Response(json.dumps(payload, indent=2, ensure_ascii=False), 200,
                        "application/json; charset=utf-8")

    handler = HANDLERS.get(path)
    if handler is None:
        return _page(path, "Not found", "No such page",
                     '<p class="note"><a href="/">Back to the overview</a></p>', status=404)
    return handler(db, sel)
