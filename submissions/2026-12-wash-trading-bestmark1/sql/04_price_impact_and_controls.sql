-- 04_price_impact_and_controls.sql
-- 1) Parallel-print maker cluster detection (identifies sharded multi-subaccount
--    liquidity providers that share identical timestamp, price, size, and side).
-- 2) Trade-level price deviation audit to separate order-book sweeps from
--    off-market wash prints.

CREATE OR REPLACE TEMP VIEW v_parallel_print_keys AS
SELECT
    ts,
    price,
    base_amount,
    taker_side,
    COUNT(*) AS n_rows,
    COUNT(DISTINCT user_maker_id) AS n_distinct_makers
FROM trades
GROUP BY ts, price, base_amount, taker_side
HAVING COUNT(*) >= 2 AND COUNT(DISTINCT user_maker_id) >= 2;

CREATE OR REPLACE TEMP VIEW v_parallel_maker_summary AS
SELECT
    t.user_maker_id AS account_id,
    COUNT(*) AS parallel_maker_fills,
    ROUND(SUM(t.quote_amount), 2) AS parallel_quote_volume,
    l.n_trades AS total_trades,
    l.total_quote_volume,
    l.maker_share_pct,
    l.net_base,
    l.gross_mtm_pnl_usd
FROM trades t
JOIN v_parallel_print_keys p
  ON t.ts = p.ts
 AND t.price = p.price
 AND t.base_amount = p.base_amount
 AND t.taker_side = p.taker_side
JOIN v_account_ledger l
  ON l.account_id = t.user_maker_id
GROUP BY
    t.user_maker_id,
    l.n_trades,
    l.total_quote_volume,
    l.maker_share_pct,
    l.net_base,
    l.gross_mtm_pnl_usd
ORDER BY parallel_maker_fills DESC;

CREATE OR REPLACE TEMP VIEW v_price_deviation_events AS
SELECT
    trade_seq,
    ts,
    price,
    ROUND(rolling_med_price, 6) AS rolling_med_price,
    ROUND(10000.0 * (price - rolling_med_price) / NULLIF(rolling_med_price, 0.0), 2) AS signed_dev_bps,
    ROUND(10000.0 * ABS(price - rolling_med_price) / NULLIF(rolling_med_price, 0.0), 2) AS abs_dev_bps,
    base_amount,
    ROUND(quote_amount, 2) AS quote_amount,
    taker_side,
    buyer_id,
    seller_id,
    user_maker_id,
    user_taker_id
FROM v_trades_with_ref;
