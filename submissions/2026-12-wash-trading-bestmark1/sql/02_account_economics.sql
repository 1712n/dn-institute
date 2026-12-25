-- 02_account_economics.sql
-- Account-level trade volume, maker/taker role split, ending base inventory,
-- and pre-fee mark-to-market (MTM) PnL evaluated at the final tape price.

CREATE OR REPLACE TEMP VIEW v_account_legs AS
SELECT
    trade_seq,
    ts,
    DATE_TRUNC('day', ts) AS trade_day,
    buyer_id AS account_id,
    seller_id AS counterparty_id,
    'buy' AS side,
    CASE WHEN taker_side = 'buy' THEN 'taker' ELSE 'maker' END AS role,
    price,
    base_amount AS signed_base,
    base_amount AS abs_base,
    -quote_amount AS signed_cash,
    quote_amount AS abs_quote
FROM trades
UNION ALL
SELECT
    trade_seq,
    ts,
    DATE_TRUNC('day', ts) AS trade_day,
    seller_id AS account_id,
    buyer_id AS counterparty_id,
    'sell' AS side,
    CASE WHEN taker_side = 'sell' THEN 'taker' ELSE 'maker' END AS role,
    price,
    -base_amount AS signed_base,
    base_amount AS abs_base,
    quote_amount AS signed_cash,
    quote_amount AS abs_quote
FROM trades;

CREATE OR REPLACE TEMP VIEW v_account_ledger AS
WITH end_px AS (
    SELECT end_price FROM v_tape_overview
)
SELECT
    l.account_id,
    COUNT(*) AS n_trades,
    COUNT(DISTINCT l.counterparty_id) AS unique_counterparties,
    COUNT(DISTINCT l.trade_day) AS active_days,
    MIN(l.ts) AS first_ts,
    MAX(l.ts) AS last_ts,
    ROUND(SUM(l.abs_base), 6) AS total_base_volume,
    ROUND(SUM(l.abs_quote), 2) AS total_quote_volume,
    ROUND(SUM(CASE WHEN l.role = 'maker' THEN l.abs_quote ELSE 0.0 END), 2) AS maker_quote_volume,
    ROUND(SUM(CASE WHEN l.role = 'taker' THEN l.abs_quote ELSE 0.0 END), 2) AS taker_quote_volume,
    ROUND(100.0 * SUM(CASE WHEN l.role = 'maker' THEN l.abs_quote ELSE 0.0 END) / NULLIF(SUM(l.abs_quote), 0.0), 2) AS maker_share_pct,
    ROUND(SUM(l.signed_base), 6) AS net_base,
    ROUND(ABS(SUM(l.signed_base)) / NULLIF(SUM(l.abs_base), 0.0), 6) AS inventory_ratio,
    ROUND(SUM(l.signed_cash), 2) AS net_cash_usd,
    ROUND(SUM(l.signed_cash) + SUM(l.signed_base) * (SELECT end_price FROM end_px), 2) AS gross_mtm_pnl_usd,
    ROUND(
        10000.0 * (SUM(l.signed_cash) + SUM(l.signed_base) * (SELECT end_price FROM end_px))
        / NULLIF(SUM(l.abs_quote), 0.0),
        2
    ) AS gross_pnl_bps
FROM v_account_legs l
GROUP BY l.account_id;
