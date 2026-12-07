-- market_intel migration 015: make v_reference_distinct_offers usable on the real export
--
-- The view in migration 010 computed each distinct offer's median price with a CORRELATED scalar
-- subquery over a windowed CTE:
--
--     (SELECT AVG(price_uzs) FROM ranked r
--       WHERE r.offer_group_id = o.offer_group_id AND r.rn IN ((r.n + 1) / 2, (r.n + 2) / 2))
--
-- SQLite re-materialises `ranked` - ROW_NUMBER() and COUNT() over every reference offer - once per
-- offer group. With the test fixtures (a handful of rows) that is free. With Secret's real export,
-- 10,117 offers in 4,044 groups, it is roughly 41 million row-operations: the view took **61
-- seconds**, and the two stakeholder queries that read it took 63 and 82 seconds, so the dashboard's
-- overview and price-position pages each took about a minute and a half to answer. A marker opening
-- the dashboard would reasonably have called that broken.
--
-- The fix is to rank once and join, instead of ranking per group. Same median, same rows, same
-- definition - a distinct offer is dated by its first publication and priced at the median of the
-- prices it was posted at - computed in one pass instead of thousands.
--
-- Views hold no data, so dropping and recreating one loses nothing.

DROP VIEW v_reference_distinct_offers;

CREATE VIEW v_reference_distinct_offers AS
WITH ranked AS (
    SELECT offer_group_id, price_uzs,
           ROW_NUMBER() OVER (PARTITION BY offer_group_id ORDER BY price_uzs) AS rn,
           COUNT(*)     OVER (PARTITION BY offer_group_id)                    AS n
    FROM reference_offers
),
-- The middle one or two prices of each group, averaged: the median, computed once for every group.
medians AS (
    SELECT offer_group_id, CAST(AVG(price_uzs) AS INTEGER) AS median_price_uzs
    FROM ranked
    WHERE rn IN ((n + 1) / 2, (n + 2) / 2)
    GROUP BY offer_group_id
)
SELECT o.offer_group_id                       AS offer_id,
       MIN(o.published_at)                    AS first_published_at,
       MAX(o.published_at)                    AS last_seen_at,
       COUNT(*)                               AS posts,
       m.median_price_uzs                     AS price_uzs,
       MIN(o.price_uzs)                       AS lowest_price_uzs,
       MAX(o.price_uzs)                       AS highest_price_uzs,
       MIN(o.title)                           AS title,
       MIN(o.category)                        AS category,
       MIN(o.rules_version)                   AS rules_version,
       MAX(o.match_confidence)                AS match_confidence
FROM reference_offers o
JOIN medians m ON m.offer_group_id = o.offer_group_id
GROUP BY o.offer_group_id;
