-- 03_bilateral_and_value_transfer.sql
-- 1) Reciprocal bilateral edge table for data-driven cluster discovery.
-- 2) Market-wide bilateral off-market value-transfer scan relative to a
--    local rolling 61-trade median reference price.

CREATE OR REPLACE TEMP VIEW v_trades_with_ref AS
SELECT
    trade_seq,
    ts,
    price,
    base_amount,
    quote_amount,
    taker_side,
    buyer_id,
    seller_id,
    user_maker_id,
    user_taker_id,
    MEDIAN(price) OVER (
        ORDER BY ts, trade_seq
        ROWS BETWEEN 30 PRECEDING AND 30 FOLLOWING
    ) AS rolling_med_price
FROM trades;

CREATE OR REPLACE TEMP VIEW v_bilateral_edges AS
WITH pair_agg AS (
    SELECT
        LEAST(buyer_id, seller_id) AS acct_a,
        GREATEST(buyer_id, seller_id) AS acct_b,
        COUNT(*) AS n_trades,
        SUM(CASE WHEN buyer_id < seller_id THEN 1 ELSE 0 END) AS n_a_buys,
        SUM(CASE WHEN buyer_id > seller_id THEN 1 ELSE 0 END) AS n_b_buys,
        SUM(base_amount) AS pair_base_vol,
        SUM(quote_amount) AS pair_quote_vol,
        SUM(
            CASE
                WHEN buyer_id = seller_id THEN 0.0
                WHEN buyer_id < seller_id THEN base_amount
                ELSE -base_amount
            END
        ) AS net_base_a,
        MIN(ts) AS first_ts,
        MAX(ts) AS last_ts
    FROM trades
    GROUP BY 1, 2
)
SELECT
    p.acct_a,
    p.acct_b,
    p.n_trades,
    p.n_a_buys,
    p.n_b_buys,
    ROUND(p.pair_base_vol, 6) AS pair_base_vol,
    ROUND(p.pair_quote_vol, 2) AS pair_quote_vol,
    ROUND(p.net_base_a, 6) AS net_base_a,
    ROUND(ABS(p.net_base_a) / NULLIF(p.pair_base_vol, 0.0), 6) AS pair_imbalance,
    ROUND(100.0 * p.pair_quote_vol / NULLIF(la.total_quote_volume, 0.0), 2) AS share_of_a_pct,
    ROUND(100.0 * p.pair_quote_vol / NULLIF(lb.total_quote_volume, 0.0), 2) AS share_of_b_pct,
    ROUND(100.0 * p.pair_quote_vol / NULLIF(LEAST(la.total_quote_volume, lb.total_quote_volume), 0.0), 2) AS max_side_share_pct,
    ROUND(100.0 * p.pair_quote_vol / NULLIF(GREATEST(la.total_quote_volume, lb.total_quote_volume), 0.0), 2) AS min_side_share_pct,
    la.total_quote_volume AS vol_a,
    lb.total_quote_volume AS vol_b,
    la.unique_counterparties AS deg_a,
    lb.unique_counterparties AS deg_b,
    p.first_ts,
    p.last_ts
FROM pair_agg p
JOIN v_account_ledger la ON la.account_id = p.acct_a
JOIN v_account_ledger lb ON lb.account_id = p.acct_b;

CREATE OR REPLACE TEMP VIEW v_value_transfer_scan AS
WITH edge_trades AS (
    SELECT
        LEAST(buyer_id, seller_id) AS acct_a,
        GREATEST(buyer_id, seller_id) AS acct_b,
        quote_amount,
        -- Positive signed_edge_to_a means acct_a gained relative to local median price
        -- (bought below median or sold above median).
        CASE
            WHEN buyer_id < seller_id THEN (rolling_med_price - price) * base_amount
            ELSE (price - rolling_med_price) * base_amount
        END AS signed_edge_to_a_usd,
        ABS(price - rolling_med_price) / NULLIF(rolling_med_price, 0.0) * 10000.0 AS abs_dev_bps
    FROM v_trades_with_ref
    WHERE buyer_id != seller_id
)
SELECT
    acct_a,
    acct_b,
    COUNT(*) AS n_trades,
    ROUND(SUM(quote_amount), 2) AS pair_quote_vol,
    ROUND(SUM(signed_edge_to_a_usd), 2) AS net_edge_to_a_usd,
    ABS(SUM(signed_edge_to_a_usd)) AS raw_abs_net_edge_usd,
    10000.0 * ABS(SUM(signed_edge_to_a_usd)) / NULLIF(SUM(quote_amount), 0.0) AS raw_abs_edge_bps,
    ROUND(ABS(SUM(signed_edge_to_a_usd)), 2) AS abs_net_edge_usd,
    ROUND(10000.0 * ABS(SUM(signed_edge_to_a_usd)) / NULLIF(SUM(quote_amount), 0.0), 2) AS abs_edge_bps,
    ROUND(MEDIAN(abs_dev_bps), 2) AS median_abs_dev_bps,
    ROUND(MAX(abs_dev_bps), 2) AS max_abs_dev_bps
FROM edge_trades
GROUP BY 1, 2
HAVING COUNT(*) >= 5 AND SUM(quote_amount) >= 20000.0
ORDER BY raw_abs_edge_bps DESC, raw_abs_net_edge_usd DESC;
