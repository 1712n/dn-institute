-- 01_tape_integrity.sql
-- Tape-level overview and exact-row duplicate audit on an ID-less execution feed.
-- Expects temp view `trades` with canonical buyer_id / seller_id mapping.

CREATE OR REPLACE TEMP VIEW v_tape_overview AS
WITH unique_accounts AS (
    SELECT buyer_id AS account_id FROM trades
    UNION
    SELECT seller_id AS account_id FROM trades
)
SELECT
    COUNT(*) AS total_rows,
    COUNT(DISTINCT ts) AS distinct_timestamps,
    (SELECT COUNT(*) FROM unique_accounts) AS unique_accounts,
    COUNT(DISTINCT user_taker_id) AS unique_takers,
    COUNT(DISTINCT user_maker_id) AS unique_makers,
    SUM(CASE WHEN user_taker_id = user_maker_id THEN 1 ELSE 0 END) AS direct_self_trades,
    MIN(ts) AS first_ts,
    MAX(ts) AS last_ts,
    MIN(price) AS min_price,
    MAX(price) AS max_price,
    ARG_MIN(price, trade_seq) AS start_price,
    ARG_MAX(price, trade_seq) AS end_price,
    ROUND(SUM(base_amount), 4) AS total_base_volume,
    ROUND(SUM(quote_amount), 2) AS total_quote_volume
FROM trades;

CREATE OR REPLACE TEMP VIEW v_exact_duplicate_groups AS
SELECT
    ts,
    price,
    base_amount,
    taker_side,
    user_taker_id,
    user_maker_id,
    COUNT(*) AS row_count,
    COUNT(*) - 1 AS extra_rows,
    ROUND(SUM(quote_amount), 2) AS group_quote_volume,
    ROUND((COUNT(*) - 1) * price * base_amount, 2) AS extra_quote_volume
FROM trades
GROUP BY ts, price, base_amount, taker_side, user_taker_id, user_maker_id
HAVING COUNT(*) > 1;

CREATE OR REPLACE TEMP VIEW v_tape_dedup_summary AS
SELECT
    (SELECT total_rows FROM v_tape_overview) AS total_rows,
    COALESCE(COUNT(*), 0) AS duplicate_groups,
    COALESCE(SUM(row_count), 0) AS rows_in_duplicate_groups,
    COALESCE(SUM(extra_rows), 0) AS extra_duplicate_rows,
    ROUND(100.0 * COALESCE(SUM(extra_rows), 0) / NULLIF((SELECT total_rows FROM v_tape_overview), 0), 4) AS extra_rows_pct,
    ROUND(COALESCE(SUM(extra_quote_volume), 0.0), 2) AS extra_quote_volume
FROM v_exact_duplicate_groups;
