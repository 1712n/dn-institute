# Market Surveillance Investigation: Wash Trading Analysis (Challenge #1236)

## Executive Summary

An independent market surveillance investigation of **634,866 trade executions** (`$429,234,828.54` quote volume across **10,631 unique accounts** and **109,283 trading pairs**) between **2026-09-21 and 2026-09-27** shows **no direct self-trading** (`user_taker_id == user_maker_id`: `0` trades), which is consistent with active single-account Self-Trade Prevention (STP), though STP cannot be proven from trade logs alone. However, multi-account network and statistical lift analysis flags **two high-priority coordinated trading structures** for further investigation alongside several lower-confidence anomalies:

1. **10-Account Coordinated Mesh (`CLUSTER_1`, High-Priority Flag):** Accounts `248, 1515, 1818, 2935, 4476, 6435, 6524, 7375, 9812, 10189` form a complete 45-pair mesh executing **1,623 internal trades (`$2,539,978.39`)**, representing **51.45%** of their single-counted total volume (`$4,936,896.64`) and **67.94%** of their two-sided turnover (`$7,476,875.03`; `64.4%-74.2%` per account). Their aggregate net inventory across the week is **0.0000** (`net-to-gross = 0.000000`), aggregate counterparty lift is **86.83x** (all 45 pairs are Bonferroni-significant at alpha = `9.15e-8`), and combined mark-to-market PnL across all internal and external trades is only **$81.50**.
2. **Periodic Ping-Pong Pair (`58 <-> 8240`, `CLUSTER_3`, High-Priority Flag):** Accounts `58` and `8240` executed **474 bilateral trades (`$78,900.30`)** over 2026-09-24 to 2026-09-25 (`47.96%` of their two-sided volume) at **2,503.04x** expected volume under independence, with **0.999966** directional balance and **0.000000** combined net inventory (`-$1,927.33` total MtM PnL including external fills). Trades occur on a ~5-minute schedule with paired identical base amounts (e.g., `19.1`, `19.3`, `19.5`, `19.2`, `17.4`).
3. **Additional Signals Requiring Review:** High-lift burst pair `797 <-> 1002` (`$543,709.65` in 9 trades over two brief bursts, `64.69x` lift), `58` zero-net accounts (`net-to-gross < 0.01`) incurring total MtM losses exceeding `-$1,000` (led by `6035` at `-$27,737.07` and `5389` at `-$25,102.09`), and `6,696` exact duplicate extra rows (`1.05%` of trades, `0.75%` of volume).
4. **False-Positive Separation:** An **8-account sharded market-making group** (`273, 951, 1424, 1698, 5688, 6155, 6176, 8826`, `$31.31M` combined two-sided volume / `3.65%` of market) exhibits near-identical per-account metrics (~21k trades, ~3,200 counterparties, ~5.2% taker share, `net-to-gross < 0.0022`). Crucially, they trade **only `$82,638.82` (0.53% two-sided) internally** (`Lift = 0.17x`), which is consistent with cross-account STP and external liquidity provision rather than wash trading.

---

## 1. Dataset Overview and Data Quality Assessment

- **Time Window:** `2026-09-21 00:00:02.652` to `2026-09-27 23:59:10.774` UTC (7 full days; `9,646` of `10,080` minutes active, `434` quiet minutes).
- **Volume and Price:** `634,866` trades (`330,175` SELL / `304,691` BUY taker-initiated), `45,302,999.90` base units, `$429,234,828.54` quote volume. Price ranged from `8.5200` to `10.9500` (median `9.3034`), peaking on Sep 23 alongside peak daily volume (`$114.91M`). See [`findings/daily_summary.csv`](findings/daily_summary.csv).
- **Completeness and Validity:** Zero nulls across all 6 columns; zero non-positive prices or quantities; `10,631` unique accounts (`9,889` takers, `2,838` makers, `2,096` both).
- **Exact Duplicate Rows (`6,696` extra rows / `1.05%`):** `10,555` total rows participate in exact `(time_exchange, price, base_amount, taker_side, user_taker_id, user_maker_id)` duplicate groups (`keep=False`); the `6,696` extra duplicate rows (`keep="first"`) account for `$3,213,511.90` (`0.75%`) of quote volume. These likely reflect same-millisecond multi-fill order splits or upstream feed duplication.
- **Deduplication Sensitivity Check:** Removing all `6,696` duplicate rows leaves `628,170` trades (`$426,021,316.64`). Neither `CLUSTER_1` (`1,623` internal trades) nor `58 <-> 8240` (`474` trades) changes after deduplication; `797 <-> 1002` drops from `9` to `8` trades (`2026-09-24T01:52:46.1530000` had two identical `7550.0` fills).

![Market Timeline and 10-Account Cluster Activity](figures/fig1_market_and_suspicious_timeline.png)

---

## 2. Investigative Methodology

Because single-account self-trading is absent (`0` trades), surveillance focuses on **multi-account coordination**, **statistical counterparty over-concentration**, and **inventory-neutral churn**:

1. **Inventory Neutrality (`net_to_gross`):**
   `net_to_gross_i = |BuyBase_i - SellBase_i| / (BuyBase_i + SellBase_i)`
   Values near `0` indicate no directional position accumulation. While normal for market makers, `net_to_gross ~ 0` combined with narrow counterparty concentration is a primary wash-trading indicator.
2. **Bilateral Balance Ratio:** For undirected pair `(u1, u2)`, let `B_12` be quote volume bought by `u1` from `u2` and `B_21` be quote volume bought by `u2` from `u1`:
   `balance_ratio = min(B_12, B_21) / (total_quote_12 / 2)` in `[0, 1]`.
3. **Counterparty Lift and Multiple-Testing Control:** Raw counterparty share is confounded by market hubs (e.g., `6233` accounts for `12.24%` of all market volume). Under an independence null model where account `i` has market volume share `s_i`, expected bilateral quote volume is `E[Q_12] = 2 * s_1 * s_2 * Q_total`, and `Lift_12 = Q_12 / E[Q_12]`. We test trade-count excess via one-sided exact binomial tests using the role-specific null probability `p_12 = P(taker=u1)*P(maker=u2) + P(taker=u2)*P(maker=u1)` with a **Bonferroni-corrected threshold** `alpha = 0.01 / 109,283 = 9.15e-8`.
4. **Graph Community Detection:** Undirected graphs constructed from Bonferroni-significant pairs with `Lift >= 20x`, `balance_ratio >= 0.50`, `bilateral_min_quote >= $10,000`, and `trades >= 3` isolate closed trading rings and evaluate cluster-level `single_counted_internal_share`, `two_sided_internal_share`, `cluster_net_to_gross`, and `cluster_total_mtm_pnl_quote`.

---

## 3. Key Findings

### 3.1 `CLUSTER_1`: 10-Account Coordinated Mesh (High-Priority Flag)

Ten accounts (`248, 1515, 1818, 2935, 4476, 6435, 6524, 7375, 9812, 10189`) form a **complete 45-edge mesh**: every account trades bilaterally with all 9 other members. Key evidence ([`findings/flagged_clusters.csv`](findings/flagged_clusters.csv), [`findings/flagged_accounts.csv`](findings/flagged_accounts.csv)):

- **Internal Concentration:** `1,623` internal trades totaling **`$2,539,978.39`** (`67.94%` of the group's combined volume; `64.4%` to `74.2%` per member).
- **Zero Aggregate Inventory:** Individual accounts accumulate small positive or negative net base positions (`-5,822` to `+5,849` units), which **cancel to `0.0000` across the 10 accounts** (`cluster_net_to_gross = 0.000000`).
- **Statistical Significance:** Aggregate lift is **86.83x** (individual pair lifts range from `67x` to `189x`), with `balance_ratio` between `0.76` and `0.997`.
- **Negligible Economic PnL:** Combined mark-to-market PnL across all internal and external trades (`cluster_total_mtm_pnl_quote`) is `$81.50` across `$2.54M` of internal volume, consistent with synthetic volume generation rather than profit-seeking trading.
- **Temporal Persistence:** Active across all 7 days (`88` to `379` internal trades/day), tracking market volume rather than a single isolated incident.
- **Alternative Explanation:** Could represent 10 sub-accounts of a single market-making desk rebalancing inventory internally without cross-account STP; however, `67.94%` internal share is extraordinarily high compared to the 8-account sharded MM (`0.53%`).

![10-Account Wash Cluster Internal Trading Matrix](figures/fig3_cluster10_network_heatmap.png)

### 3.2 `CLUSTER_3`: Periodic Ping-Pong Pair `58 <-> 8240` (High-Priority Flag)

Accounts `58` and `8240` executed **474 trades (`$78,900.30`)** between `2026-09-24 00:00:04` and `2026-09-25 23:20:03`:
- **Extreme Lift and Balance:** `Lift = 2,503.04x` (Bonferroni `p < 1e-8`), `balance_ratio = 0.999966`, `47.96%` of their combined volume, and `cluster_net_to_gross = 0.000000` (`-$1,927.33` MtM PnL).
- **Deterministic Bot Signature:** Executions occur on a ~5-minute cadence (`00:00`, `00:05`, `00:10`, `00:15`, ...) with **paired identical base sizes** (`19.1 / 19.1`, `19.3 / 19.3`, `19.5 / 19.5`, `19.2 / 19.2`, `17.4 / 17.4`) alternating BUY and SELL directions.
- **Alternative Explanation:** Automated periodic TWAP/rebalancing between two desks on a thin book; however, exact paired reversal sizes on a 5-minute clock strongly warrant KYC/IP review.

### 3.3 Other High-Lift Pairs and Fee-Burning Zero-Net Accounts (Medium-Priority Review)

- **Pair `797 <-> 1002` (Manual Burst Review):** `9` trades (`8` deduplicated) totaling `$543,709.65` (`$243,832.33` matched bilateral, `balance_ratio = 0.897`, `Lift = 64.69x`) concentrated in two ~3-second bursts on Sep 22 (`22:18:44-47`) and Sep 24 (`01:52:46-48`). Note: because of the small trade count (`n = 9`), this pair does not pass the trade-count Bonferroni threshold and is therefore excluded from `suspicious_pairs.csv`, but is flagged in `flagged_accounts.csv` for manual review.
- **Large Bilateral Block `5968 <-> 7572`:** `2` trades (`$1,360,241.74`) within 12 minutes on Sep 22 (`42,672.9` BUY and `99,122.2` SELL), representing `70.86%` of account `7572`'s weekly volume (`net_to_gross = 0.000432`). Excluded from `suspicious_pairs.csv` due to `trades = 2 < 3`, but flagged for OTC/cross-trade review.
- **Zero-Net Negative-PnL Accounts:** `58` accounts with `total_quote >= $100K` and `net_to_gross < 0.01` lost more than `$1,000` MtM (e.g., `6035` lost `-$27,737.07` over 10.8h; `5389` lost `-$25,102.09` over 4.7h; `8614` lost `-$21,283.20` with `99.5%` taker share). While consistent with aggressive volume-churning, this can also arise from stop-loss liquidation or failed directional/arbitrage strategies.

![Top 15 High-Lift Bilateral Pairs](figures/fig4_high_lift_pairs.png)

---

## 4. Distinguishing Suspicious Activity from Legitimate Trading (False Positives)

Naive heuristics (e.g., flagging low `net_to_gross`, high `top1_cp_share`, or repeated clip sizes) would falsely implicate legitimate market participants:

1. **Central Market Makers (`6233`, `5914`, `10416`, `7936`, `3234`):** Account `6233` (`$105.09M`, `12.24%` of market) trades with **2,791 unique counterparties** (`top1_cp_share = 2.92%`). Smaller accounts that happen to trade against `6233` naturally show high `top1_cp_share` (e.g., `7541` at `71.17%`), yet the pair lift with `6233` is only `~5.8x`, far weaker than isolated rings (`67x-2,503x`). Similarly, repeated non-round clip sizes such as `481.9` (`$9.92M`, `2,159/2,168` fills from maker `3234`) and `706.1` (`$3.36M`, `452/453` fills from maker `6233`) represent **automated iceberg/clip-size quoting** filled by hundreds of distinct takers.
2. **8-Account Sharded Market Maker (`273, 951, 1424, 1698, 5688, 6155, 6176, 8826`):** Each account executes `20,896-21,511` trades (`$3.88M-$3.96M`), interacts with `3,178-3,257` counterparties, maintains `5.0%-5.5%` taker share, and ends near zero net inventory (`net_to_gross < 0.0022`). Although their near-identical statistical profiles are consistent with a coordinated multi-account setup (`$31.31M` combined, `3.65%` of market; ownership cannot be verified from trade logs alone), they trade **only `$82,638.82` (0.53% two-sided) internally (`Lift = 0.17x`)**, nearly 6x *less* than random chance. This pattern is consistent with **cross-account STP** and legitimate multi-account market making rather than wash trading.

![Counterparty Diversification Separates Market Makers From Wash Suspects](figures/fig2_mm_vs_suspects_scatter.png)

---

## 5. Limitations and Recommendations

- **Limitations:** Trade-only data lacks order-book depth, cancelled/unfilled orders, fee tiers/rebates (crucial to evaluate whether `-$27K` MtM losses are offset by maker rebates), and off-chain metadata (IP, API keys, KYC/beneficial ownership).
- **Recommended Next Steps:**
  1. **Immediate KYC / API / IP Audit:** Escalate `CLUSTER_1` (10 accounts) and `58 <-> 8240` for beneficial-ownership and infrastructure overlap checks.
  2. **Review Burst and Block Anomalies:** Inspect `797 <-> 1002` and `5968 <-> 7572` against order-book snapshots at those timestamps to rule out pre-arranged crosses.
  3. **Verify Fee-Tier Economics:** Cross-reference high-turnover zero-net accounts (`5389`, `6035`, `541`, `2421`) against fee schedules to test for rebate-farming incentives.
