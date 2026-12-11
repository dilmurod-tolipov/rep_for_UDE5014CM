-- Q2. "Which categories do I have enough evidence to talk about at all?"
--     Asked by: the owner, before trusting any comparison, and by me when deciding what to display.
--
-- One row per category and competitor group: distinct products, distinct Secret offers, and whether
-- the pair clears the minimum of :min_items on both sides. Counting is over listings and offer
-- groups, never over observations or posts, so repeated snapshots and reposts cannot inflate it.
--
-- "Products" means the products the comparison can actually use, so this query's verdict agrees
-- with what `comparison_results` displays: v_comparable_listings drops per-stem, unclassified and
-- out-of-scope products (ADR-008), and the EXISTS clause requires at least one firm price, because
-- a product advertised only as "from X" never enters a median. Counting every listing instead said
-- "comparison can be displayed" for a cell holding 70 listings of which the analysis could use 1.
--
-- Parameters: :rules_version, :purpose, :min_items, :window_start, :window_end

WITH competitor AS (
    SELECT v.category, v.operator_group, COUNT(DISTINCT v.listing_id) AS n_products
    FROM v_comparable_listings v
    WHERE v.rules_version = :rules_version
      AND EXISTS (SELECT 1 FROM price_observations o
                  JOIN scrape_runs r ON r.run_id = o.run_id
                  WHERE o.listing_id = v.listing_id
                    AND r.purpose = :purpose
                    AND o.is_from_price = 0)
    GROUP BY v.category, v.operator_group
),
secret AS (
    SELECT category, COUNT(*) AS n_offers
    FROM v_reference_distinct_offers
    -- Same window as the competitor side, for the same reason (ADR-007).
    WHERE date(first_published_at) BETWEEN date(:window_start) AND date(:window_end)
    GROUP BY category
)
SELECT c.category,
       c.operator_group,
       c.n_products,
       COALESCE(s.n_offers, 0) AS secret_offers,
       CASE WHEN c.n_products >= :min_items AND COALESCE(s.n_offers, 0) >= :min_items
            THEN 'comparison can be displayed'
            WHEN c.n_products <  :min_items AND COALESCE(s.n_offers, 0) <  :min_items
            THEN 'too few on both sides'
            WHEN c.n_products <  :min_items
            THEN 'too few competitor products'
            ELSE 'too few Secret offers' END AS verdict
FROM competitor c
LEFT JOIN secret s ON s.category = c.category
ORDER BY c.category, c.operator_group;
