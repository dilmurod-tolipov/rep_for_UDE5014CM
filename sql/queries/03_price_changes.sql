-- Q3. "Which competitor products changed price, and by how much?"
--     Asked by: the owner, who wants to know what moved rather than re-read a whole catalogue.
--
-- Returns each listing's most recent price change inside runs of :purpose: the observation where
-- the price differed from the one before it, with both prices and both timestamps. LAG() over the
-- observation history is the reason price_observations is append-only: the history is the evidence
-- for this answer.
--
-- It deliberately does not compare only the last two observations. That is what it did until
-- 12 December, and on the finished dataset it returned nothing at all: collection ran twice a day,
-- the last price move was on 23 November, and so every listing's final pair of observations was
-- identical. The page meant to answer "what moved?" sat empty while 411 listings had moved during
-- the window. Ranking a listing's changes by recency and keeping the newest one answers the
-- question that was asked.
--
-- Parameters: :purpose, :limit

WITH history AS (
    SELECT l.listing_id,
           s.operator_group,
           l.last_title,
           l.url,
           o.observed_at,
           o.price_uzs,
           LAG(o.price_uzs)   OVER (PARTITION BY l.listing_id
                                   ORDER BY o.observed_at, o.observation_id) AS previous_price_uzs,
           LAG(o.observed_at) OVER (PARTITION BY l.listing_id
                                   ORDER BY o.observed_at, o.observation_id) AS previous_observed_at,
           o.observation_id
    FROM price_observations o
    JOIN listings    l ON l.listing_id = o.listing_id
    JOIN shops       s ON s.shop_id    = l.shop_id
    JOIN scrape_runs r ON r.run_id     = o.run_id
    WHERE o.source_type = 'scrape' AND r.purpose = :purpose
),
changed AS (
    SELECT *,
           ROW_NUMBER() OVER (PARTITION BY listing_id
                              ORDER BY observed_at DESC, observation_id DESC) AS recency
    FROM history
    WHERE previous_price_uzs IS NOT NULL
      AND price_uzs <> previous_price_uzs
)
SELECT operator_group,
       last_title                     AS product,
       previous_observed_at           AS was_seen_at,
       previous_price_uzs             AS was_uzs,
       observed_at                    AS now_seen_at,
       price_uzs                      AS now_uzs,
       price_uzs - previous_price_uzs AS change_uzs,
       ROUND(100.0 * (price_uzs * 1.0 / previous_price_uzs - 1), 1) AS change_pct,
       url
FROM changed
WHERE recency = 1
ORDER BY ABS(price_uzs - previous_price_uzs) DESC
LIMIT :limit;
