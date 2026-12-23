# Market Surveillance Investigation: Wash Trading Analysis (Issue #1236)

## 1. Executive Summary

An independent market surveillance investigation was conducted on one week of anonymized trade execution data (`634,866` trades across `10,631` unique accounts from `2026-09-21 00:00:02` to `2026-09-27 23:59:10` UTC; `45,302,999.9` base units and `$429,234,828.54` quote volume at VWAP `9.4748`). Direct single-account self-matches (`user_taker_id == user_maker_id`) are absent (`0` trades), indicating exchange Self-Trade Prevention (STP) or upstream filtering. Any wash trading in this market therefore requires multi-account coordination or single-account churning against external resting liquidity.

The data contains strong statistical and microstructural evidence of potential multi-account wash trading, alongside three distinct Tier 2 behavioral anomalies that require different operational dispositions. To avoid inflating headline exposure, Tier 1 wash-trading flags are reported strictly separately from Tier 2 operational and watchlist items:

- **Tier 1 (High-Confidence Wash Trading Flags): `2` cases, `12` accounts, `2,097` trades, `276,888.5` base (`$2,618,878.69` quote, `0.6112%` of total market volume).**
  - **Case 1 (`CASE_1_K10_RING`, `10` accounts):** Complete `45/45` clique generating `1,623` internal trades (`268,427.3` base, `$2,539,978.39`, `0.5925%` of market), representing `67.86%` of the group's total gross volume. Excess internal matching persists across all time strata (`45.9x` at 15m, `13.0x` at 1m, `5.0x` at 10s, `1.50x` at 1s). While individual accounts finish with net positions from `-5,822.4` to `+5,849.2` base, the combined net inventory across all 10 accounts and `6,317` external trades balances to exactly `0.00` base (`pooled_flatness = 1.000000`, VWAP PnL `$81.50` or `0.11 bps`).
  - **Case 2 (`CASE_2_PAIR_58_8240`, `2` accounts):** `474` direct trades (`8,461.2` base, `$78,900.30`, `0.0187%` of market, `48.37%` of both accounts' weekly volume) strictly confined to a 48-hour window (`Sep 24` to `Sep 25`). All `237/237` sequential non-overlapping pairs match exact clip sizes (`16.0` to `19.6` base) and reverse direction at a `300.04s` median cadence (`200.6x` group 15m lift, `193.3x` permutation lift), producing `0.00` net flow and `-$1,927.33` (`-58.58 bps`) pre-fee loss.
- **Tier 2 (Moderate / Operational / Watchlist Flags): `3` cases, `23` accounts, `2,236` pattern trades, `17,679.3` base (`$172,850.89` quote, `0.0390%` of total market volume).**
  - **Case 3 (`CASE_3_MICRO_CHURN`, Account `5487`):** `611` exact `1.0`-unit alternating BUY/SELL taker fills (`0.74s` median round-trip latency, `-$1.41` gross loss before fees) interleaved with a `5,364.5`-unit directional liquidation on `Sep 22` to `Sep 23`. Flagged for tape-painting or execution-bot review rather than multi-account wash trading.
  - **Case 4 (`CASE_4_MM_SUBACCOUNT_FLEET`, `8` accounts):** Structurally identical market-maker sub-accounts (`3.65%` of total market volume, hourly cosine `> 0.997`) with `0` internal trades for `4.4` days until simultaneous aggressive taking started on `Sep 25`, producing `403` incidental cross-fills (`8,527.6` base, `0.52%` internal share, `0.23x` 15m lift). Flagged as an operational cross-sub-account STP gap, not intentional wash trading.
  - **Case 5 (`CASE_5_SYNC_CLIP_FLEET`, `14` accounts):** Synchronized fixed-clip (`{10, 11, 12}`) bot fleet firing in `669` one-second bursts (`99.6%` one-sided) during volatile minutes (`1,222` internal trades, `8,540.7` base, `7.02%` internal share). Its `3.68x` 15m lift collapses to `1.09x` at a 1-second stratum, indicating shared copy-trading or grid-bot collisions rather than targeted wash trading.
- **Negative Surveillance Result (Off-Market Price Prints / Value Transfer):** Screening all `634,866` trades for isolated reverting price deviations (`>= 30 bps` within `+/- 2s`) yielded `102` prints (`35` at `>= 50 bps`), of which `90.2%` occurred during the `20%` intraday volatility cascades on `Sep 22` and `Sep 23`. Total implied shift across all `102` trades is `$876.24`, and `0` pairs repeated across `>= 3` distinct timestamps. There is no evidence of bilateral off-market value transfers.

All findings below are presented as evidence-based escalation flags rather than definitive legal determinations of common beneficial ownership. Structured outputs are provided in [findings/cases_summary.csv](findings/cases_summary.csv), [findings/flagged_accounts.csv](findings/flagged_accounts.csv), [findings/flagged_pairs.csv](findings/flagged_pairs.csv), [findings/flagged_trades_evidence.csv](findings/flagged_trades_evidence.csv), and [findings/audit_and_sensitivity.csv](findings/audit_and_sensitivity.csv).

| Case ID | Tier | Accounts | Flagged Trades | Flagged Base | Market Share | Internal / Pattern Share | Pooled Flatness | Lift (15m / 1m / 1s) | Primary Disposition |
| :--- | :--- | ---: | ---: | ---: | ---: | ---: | ---: | :---: | :--- |
| `CASE_1_K10_RING` | Tier 1 - High | 10 | 1,623 | 268,427.3 | 0.5925% | 67.86% | 1.0000 | 45.9x / 13.0x / 1.50x | Escalate: coordinated wash ring |
| `CASE_2_PAIR_58_8240` | Tier 1 - High | 2 | 474 | 8,461.2 | 0.0187% | 48.37% | 1.0000 | 200.6x / 13.0x / 2.53x | Escalate: 5-min ping-pong wash pair |
| `CASE_3_MICRO_CHURN` | Tier 2 - Moderate | 1 | 611 | 611.0 | 0.0013% | 9.95% | 0.1530 | n/a (single acct) | Review: sub-second tape-painting / bot |
| `CASE_4_MM_SUBACCOUNT_FLEET` | Tier 2 - Operational | 8 | 403 | 8,527.6 | 0.0188% | 0.52% | 0.9991 | 0.23x / 0.31x / 0.86x | Operational: cross-sub-account STP gap |
| `CASE_5_SYNC_CLIP_FLEET` | Tier 2 - Watchlist | 14 | 1,222 | 8,540.7 | 0.0189% | 7.02% | 0.9942 | 3.68x / 2.16x / 1.09x | Watchlist: synchronized clip-bot fleet |

![Market Overview and Flagged Activity](figures/fig1_market_overview_and_anomalies.png)

---

## 2. Data Audit and Market Context

The input file (`xms-challenge-data.csv`, `34,417,375` bytes, SHA-256 `4de240c561fbc8c8...`) contains six columns (`time_exchange`, `price`, `base_amount`, `taker_side`, `user_taker_id`, `user_maker_id`) with zero nulls and strictly non-decreasing timestamps (`330,175` SELL and `304,691` BUY taker executions). Across `10,631` active accounts, `9,889` act as takers, `2,838` act as makers, and `2,096` act in both roles. Price ranges from `8.52` to `10.95`, with activity dominated by a two-day volatility expansion on `Sep 22` (`19.4%` range, `10.71M` base) and `Sep 23` (`21.0%` range, `11.61M` base), which together account for `49.3%` of weekly base volume. Liquidity is concentrated in broad market makers: the top six passive/hybrid liquidity providers (`6233`, `5914`, `6994`, `7936`, `10416`, `8168`) account for `25.9%` of market leg volume, led by Account `6233` (`12.26%`).

Three data-audit checks shaped the surveillance design (full log in [findings/audit_and_sensitivity.csv](findings/audit_and_sensitivity.csv)):

1. **Zero Direct Self-Trades:** `user_taker_id == user_maker_id` equals `0` across all `634,866` rows, establishing that surveillance must target multi-account pairs, rings, and single-account churning against external makers.
2. **Exact Duplicate Rows (`6,696` excess rows):** These `10,555` rows (`1.66%` of fills) are a subset of `50,527` rows sharing exact `(time_exchange, price, taker_side, user_taker_id, user_maker_id)` across differing clip sizes. They cluster heavily in large makers (`3074`, `1878`, `5914`, `10416`, `6233`) at standard small resting sizes (`1.0`, `1.1`, `141.0`), consistent with resting multi-order or iceberg split fills when `trade_id` and `order_id` are omitted. Zero exact duplicate rows occur inside `CASE_1_K10_RING`, `CASE_2_PAIR_58_8240`, or `CASE_3_MICRO_CHURN`, and Section 6 verifies complete stability after deduplication.
3. **First-Digit (Benford) Audit Note:** Quote-amount first digits show a Mean Absolute Deviation of `0.0337` against Benford's law. Inspection confirms this is a benign artifact of fixed retail and bot clip sizes (`1.0` to `1.3`, `5.0`, `10.0` to `12.0` base) trading near price `9` to `10` (elevating digits `1` and `4`). Benford deviation is therefore excluded from the flagging pipeline to avoid false positives.

---

## 3. Methodology

All cases and benchmark controls in `src/run_investigation.py` are discovered algorithmically from raw executions without hardcoded account IDs. The framework combines four complementary layers:

1. **Account-Level Behavioral and Inventory Profiling:** For all `10,631` accounts, we compute gross base/quote volume, net base delta, inventory flatness (`1 - |net_base| / gross_base`), taker volume share, counterparty concentration (Herfindahl-Hirschman Index `HHI` and effective number of counterparties `exp(H)` where `H` is Shannon entropy of counterparty volume shares), VWAP mark-to-market PnL (`cash + net_base * vwap_all`), inter-trade cadence regularity (fraction of positive inter-trade intervals in `[29.8s, 30.2s]`), fixed-clip share in `{10, 11, 12}`, and rapid exact-size taker round-trip counts (`<= 60s`).
2. **STP-Enforced, Time- and Side-Stratified Permutation Null Model:** Naive pairwise lift over global volume shares produces severe false positives whenever two unrelated participants trade during the same volatile hours or hold asymmetric maker/taker roles. We evaluate all `18,432` active unordered pairs (`trades >= 5` or `base_vol >= 20,000`) using `500` vectorized Monte Carlo permutations stratified jointly by `(15-minute bucket, taker_side)` (`1,316` strata). Within every permutation, maker IDs are shuffled strictly inside each `(time_bucket, taker_side)` stratum and every `taker == maker` collision is resolved via within-stratum non-self swaps (`1,277,164` self-fixes, `0` unresolved), preserving the exchange STP constraint. To prevent Monte Carlo floor saturation (`p_min = 1 / 501 = 0.002`) during multiple-testing adjustment, we compute exact Poisson upper-tail p-values anchored on the STP-enforced expected counts (`exp_trades_15m`) and apply Benjamini-Hochberg FDR (`bh_fdr_q_15m`).
3. **Multi-Scale Time-Stratum Lift Decay (`15m -> 1m -> 10s -> 1s`):** Even a 15-minute null can be inflated when a fleet of bots fires simultaneously during 1-second news or volatility bursts. For each multi-account cluster `G`, we compute exact STP-adjusted expected internal matches across progressively tighter `(time_bucket, taker_side)` strata:
   `E[intra] = sum_s sum_{i in G} t_{i,s} * (M_s - m_{i,s}) / max(N_s - m_{i,s}, 1)`
   where `N_s` is total trades in stratum `s`, `M_s` is total group maker fills, and `t_{i,s}`, `m_{i,s}` are member `i`'s taker and maker fills in stratum `s`. Genuine counterparty coordination retains lift above `1.0x` down to 10-second and 1-second strata, whereas co-timed volatility bursts collapse toward `1.0x`.
4. **Graph Clustering, Ping-Pong Latency, and Off-Market Screening:**
   - Tier 1 wash candidates are isolated as connected components of the high-affinity reciprocal graph (`trades >= 15`, `lift_15m >= 10`, `bh_fdr_q_15m <= 0.001`, `perm_p_15m <= 0.01`, `role_reciprocity >= 0.40`, `min_share >= 0.03`).
   - Ping-pong round-trip latency measures consecutive opposing trades of each pair within `<= 600s` and `<= 10%` relative size difference, plus sequential non-overlapping cycle matching and account-level rapid exact-size taker reversals (`<= 60s`).
   - Synchronized fleets are surfaced via hourly volume profile cosine (`>= 0.99` among high-volume full-week accounts) and fixed-clip concentration (`>= 45%` in `{10, 11, 12}` with `>= 500` trades).
   - Off-market value transfers are screened via isolated reverting price spikes (`>= 30 bps` away from both immediate neighbors within `+/- 2s` in the same direction) and 1-minute median deviations.

![Pairwise Null Model and Multi-Scale Stratum Lift](figures/fig2_pair_null_model_and_multiscale.png)

---

## 4. Findings by Evidence Tier

### 4.1 Tier 1, Case 1: Coordinated 10-Account Wash Ring (`CASE_1_K10_RING`)

**Accounts (`10`):** `248`, `1515`, `1818`, `2935`, `4476`, `6435`, `6524`, `7375`, `9812`, `10189`.

**Evidence Summary:**
- **Sealed Complete Clique (`45/45` edges):** Every possible unordered pair among these 10 accounts executed `26` to `110` direct trades over all seven days (`1,623` internal trades, `268,427.3` base, `$2,539,978.39` quote, `0.5925%` of total market volume). No eleventh account trades with `>= 5` members at `>= 5%` of its own volume. Internal trades account for `67.86%` of the group's gross leg volume (`64.30%` to `74.10%` per member), led by an inner triad (`4476-10189`: `110` trades, `83.6x` lift; `9812-10189`: `83` trades, `59.3x` lift; `4476-9812`: `74` trades, `46.2x` lift). Every single edge achieves `perm_p = 0.002` (`0/500` permutations exceeded observed) and `bh_fdr_q <= 7.4e-30`.
- **Sustained Multi-Scale Excess Affinity:** Group internal lift remains elevated across every tightening of the STP-adjusted time-and-side null: `45.91x` (15m), `12.98x` (1m), `5.04x` (10s), and `1.50x` (1s). Activity persists across both halves of the week (`1,046` internal fills at `50.5x` lift in `Sep 21-23`; `577` internal fills at `39.3x` lift in `Sep 24-27`).
- **Exact Zero Pooled Inventory:** Individually, every account appears directionally imbalanced at week-end, holding between `-5,822.4` (`6524`) and `+5,849.2` (`6435`) net base (individual flatness `0.9208` to `0.9699`). Because internal trades cancel algebraically across the group, the pooled net position equals the sum of all `6,317` external fills (`254,241.4` base). That sum is exactly `0.00000000` base (`pooled_flatness = 1.000000`), and combined VWAP PnL across `$7.5M` of gross leg turnover is near zero (`+$81.50`, `0.11 bps`).
- **Microstructure Asymmetry:** Internal fills have a median clip size of `145.5` base (mean `165.4`, IQR `94.3` to `211.7`), `4.1x` larger than the same accounts' external fills (median `25.1`, mean `40.25`). Internal prints occur at prevailing market prices (`0.39 bps` median 5-second deviation vs `0.87 bps` market-wide), correlate strongly with hourly market turnover (`r = 0.71`), and account for up to `80.8%` of 1-minute market volume when active (`p90 = 20.9%`).

![K10 Complete Clique Matrix and Pooled Inventory](figures/fig3_k10_clique_and_pooled_inventory.png)

**Plausible Alternative Explanations and Assessment:**
A plausible alternative explanation is a shared multi-account market-maker risk engine operating across 10 sub-accounts (for example, to satisfy a volume SLA or maximize tiered maker rebates), where centralized treasury management would naturally produce the observed `0.00` pooled net inventory. However, this hypothesis does not explain why `67.86%` of the desk's volume is self-matched internally across all `45/45` pairs at `4.1x` larger clip sizes and `13.0x` (1m) / `5.0x` (10s) excess affinity. By direct comparison, the confirmed 8-sub-account market maker in Case 4 (`Fleet-8`) has only `0.52%` internal volume and `0.23x` 15m lift. Even if the operator is a designated liquidity provider under an exchange incentive program, `67.86%` internal turnover constitutes material artificial volume inflation and warrants immediate Tier 1 compliance escalation.

### 4.2 Tier 1, Case 2: Bilateral 5-Minute Clockwork Wash Pair (`CASE_2_PAIR_58_8240`)

**Accounts (`2`):** `58`, `8240`.

**Evidence Summary:**
- **Localized 48-Hour Episode with Extreme Lift:** Accounts `58` and `8240` executed `474` direct trades (`8,461.2` base, `$78,900.30` quote, `0.0187%` of market) exclusively between `2026-09-24 00:00:04` and `2026-09-25 23:20:03` (`240` trades on `Sep 24`, `234` on `Sep 25`, and `0` direct trades on the other five days). Direct trading accounts for `48.27%` of Account `58` and `48.46%` of Account `8240` weekly volume (`role_reciprocity = 0.9114`, `258` vs `216` taker fills). Under the 500-run STP-enforced null, `2.452` trades were expected (`193.3x` MC lift, `z = 311.0`, `perm_p = 0.002`, `bh_fdr_q < 1e-300`); multi-scale STP lift remains `200.55x` (15m), `13.03x` (1m), `3.73x` (10s), and `2.53x` (1s).
- **Deterministic 5-Minute Ping-Pong Cycles:** Partitioning the `474` chronologically ordered fills into `237` sequential non-overlapping pairs `(2k, 2k+1)` reveals that `237/237` (`100.0%`) match exact `base_amount` (uniformly distributed between `16.0` and `19.6` base) and reverse direction, returning net flow to `0.00` after every two-trade cycle. Median cycle latency is `300.04s` (IQR `297.28s` to `306.44s`), with a clean harmonic peak near `600s` (`p90 = 596.57s`) whenever one scheduled 5-minute slot was intercepted by external liquidity.
- **Non-Economic Outcome:** Net intra-pair base flow is `0.00` on `Sep 24` and `0.00` on `Sep 25`, with only `$2.67` net cash transfer across `$78,900.30` of internal turnover and `0.00 bps` median price deviation from the 5-second market median. Both accounts also close their external weekly positions to exactly `0.00` net base while incurring `-$1,927.33` (`-58.58 bps`) combined VWAP loss before trading fees (`-83.83 bps` for `58`, `-33.17 bps` for `8240`).

**Plausible Alternative Explanations and Assessment:**
The tight `300s` schedule and small notional size (`~$165` per trade) could stem from an automated QA/integration test script or a misconfigured twin-account rebalancing bot. Regardless of intent, `237/237` exact-size self-reversing cycles at negative pre-fee PnL represent clear non-economic wash turnover and warrant Tier 1 escalation to verify ownership and halt the bot.

### 4.3 Tier 2, Case 3: Single-Account Sub-Second Micro-Churn (`CASE_3_MICRO_CHURN`)

**Account (`1`):** `5487`.

**Evidence Summary:**
Between `2026-09-22 22:18:04` and `23:08:41` UTC, Account `5487` submitted `611` aggressive taker fills of exactly `1.0` base (`305` BUY at mean price `10.1295`, `306` SELL at mean price `10.1249`, net `-1.0` base, gross pre-fee loss `-$1.41`). These trades fire as rapid alternating BUY/SELL sequences against `82` dispersed external makers (`601` consecutive exact-size reversals within `60s`, median round-trip latency `0.74s`). Notably, this 50-minute burst is interleaved directly around Account `5487`'s directional liquidation of `5,364.5` base (`2,958.5` sold between `22:41` and `22:54`, plus `2,406.0` sold at `00:14` to `00:18` on `Sep 23`).

![Ping-Pong Round-Trip Microstructure for Pair (58, 8240) and Account 5487](figures/fig4_pingpong_microstructure.png)

**Plausible Alternative Explanations and Assessment:**
Because `5487` interacts with dispersed resting makers (`top1_cpty_share = 18.09%` with broad MM `10416`) rather than a coordinated counterparty, this is not classic bilateral wash trading. Plausible explanations include deliberate tape-painting (printing rapid minimum-clip ticks to trigger momentum algorithms or inflate trade-count indicators during an exit) or a malfunctioning execution script / API latency probe. Moderate-confidence Tier 2 review of order/cancel logs is warranted.

### 4.4 Tier 2, Case 4: Multi-Account Market Maker Fleet with Cross-Sub-Account STP Gap (`CASE_4_MM_SUBACCOUNT_FLEET`)

**Accounts (`8`):** `273`, `951`, `1424`, `1698`, `5688`, `6155`, `6176`, `8826`.

**Evidence Summary:**
These eight accounts are unmistakably operated by a single entity: every account executes `20,896` to `21,511` trades across `167/168` hours, `409.8k` to `417.9k` gross base (combined `3,306,095.2` gross leg base = `3.65%` of total market volume), flatness `0.9978` to `1.0000`, `3,178` to `3,257` unique counterparties (`eff_n_cpty` `588` to `621`), and pairwise hourly volume cosine similarity `> 0.997`.

Crucially, for the first `4.4` days (`Sep 21` through `Sep 24`), all eight accounts operated purely passively (`0` taker trades on `Sep 21-24`, `0` internal cross-fills). Starting `2026-09-25 08:41` UTC, all eight sub-accounts simultaneously began sending aggressive taker orders (up to all eight hitting the book in the same millisecond `72` times), producing `403` internal cross-fills across all `28/28` pairs (`8,527.6` base, `$82,638.82` quote) from `Sep 25 09:18` through `Sep 27 23:18`.

**Why Operational Review, Not Tier 1 Wash Trading:**
Internal fills represent only `0.52%` of the fleet's gross volume, and every internal pair is strongly under-represented relative to chance (`group 15m lift = 0.23x`, `1m = 0.31x`, `10s = 0.49x`, `1s = 0.86x`; individual pair `z = -5.25` to `-8.30`, `perm_p = 1.0`). Rather than attempting to match one another, these eight sub-accounts behave like a legitimate institutional market maker splitting API rate limits or order-book slots across sub-accounts whose exchange STP configuration is enforced only per individual account ID rather than at the master-entity level.

### 4.5 Tier 2, Case 5: Synchronized Fixed-Clip Bot Fleet (`CASE_5_SYNC_CLIP_FLEET`)

**Accounts (`14`):** `1126`, `1312`, `2335`, `3192`, `4197`, `4823`, `8459`, `8635`, `8665`, `9260`, `9707`, `10197`, `10407`, `10503`.

**Evidence Summary:**
Across all `14` accounts, `49.5%` to `65.4%` of fills occur at exact base quantities of `10.0`, `11.0`, or `12.0`. Members fire together in `669` one-second taker bursts (`>= 4` members simultaneously), of which `666/669` (`99.6%`) are strictly one-sided in the same direction during sharp price swings (median 1-minute price range `45.8 bps` vs `15.4 bps` market-wide). They generate `1,222` internal trades (`8,540.7` base, `$84,024.33`, `7.02%` of group volume), mostly on `Sep 22-23`, with combined VWAP PnL of `-$14,516.12` (`-61.94 bps`).

**Why Watchlist / Low Wash Confidence:**
At a coarse 15-minute stratum, simultaneous participation during volatility bursts creates an apparent `3.68x` internal lift. However, tightening the STP-adjusted stratum to `1` second reduces lift to `1.09x` (indistinguishable from random matching among orders arriving in the same second). Combined with `99.6%` same-direction bursts and broad external counterparties (`eff_n_cpty` `79` to `158`), the pattern is consistent with copy-trading accounts, a shared third-party momentum/grid bot, or retail API clients whose resting orders collide incidentally during volatile breakouts. Retained on Tier 2 Watchlist for API-broker attribution rather than escalated as wash trading.

### 4.6 Negative Check: Off-Market Price Prints and Value Transfer

To screen for non-wash manipulation such as bilateral value transfers or price painting, every execution was compared against its immediate preceding and following trades (`+/- 2s`) and its 1-minute rolling median. Across `634,866` trades:
- `102` trades exhibited an isolated reverting deviation `>= 30 bps` (`35` at `>= 50 bps`, maximum `133.8 bps`, maximum 1-minute median deviation `224.9 bps`).
- `90.2%` of these `102` prints occurred during the `20%` intraday volatility cascades on `Sep 22` and `Sep 23` (thin-book spread bounce during rapid sweeps), with total implied value shift of only `$876.24` across the entire week.
- `0` unordered pairs repeated an isolated `>= 30 bps` print across `>= 3` distinct timestamps (maximum `2` distinct timestamps and `$10.20` implied shift for the highest-frequency pair `4022-7244`; maximum single-pair shift `$437.65` from a single volatility sweep).

Conclusion: no credible evidence of bilateral off-market value transfers exists in this dataset.

---

## 5. False-Positive Controls and Separation from Legitimate Activity

High inventory flatness (`> 95%`), large bilateral volume, or strict clockwork periodicity frequently trigger naive wash-trading screens on legitimate participants. Ten non-flagged benchmark controls are documented alongside flagged accounts in [findings/flagged_accounts.csv](findings/flagged_accounts.csv) and [findings/flagged_pairs.csv](findings/flagged_pairs.csv):

| Control Group | Example Accounts | Gross Base | Flatness | Eff. Cptys `exp(H)` | Top-1 Share | VWAP PnL (bps) | Why Cleared (Not Flagged as Wash) |
| :--- | :--- | ---: | ---: | ---: | ---: | ---: | :--- |
| Broad Market Makers (`n=6`) | `6233`, `5914`, `10416`, `6994`, `7936`, `8168` | 2.03M to 11.11M | 0.974 to 0.998 | 95.0 to 603.3 | 2.8% to 9.1% | -21.7 to +22.8 | Broad organic counterparty base (`HHI <= 0.024`); large MM-to-MM pairs sit at/below null (`6233-10416` lift `0.68x`). |
| Active Flat Taker (`n=1`) | `7244` | 1.10M | 0.9998 | 180.6 | 7.1% | +3.96 | 100% taker across `994` makers, profitable pre-fee (`+$4,113`), zero role reciprocity (`0.00`) with top maker `5212`. |
| Block Liquidity Wall (`n=1`) | `7572` (vs `5968`) | 200.1k | 0.9996 | 3.6 | 70.9% | +4.56 | Two block fills (`42.7k` at `9.60`, `99.1k` at `9.59`) executed at market price amidst dozens of competing fills (`0.60x` lift, `p = 0.85`). |
| 30s Clockwork TWAPs (`n=2` ctrl; `68` total) | `1357`, `4991` | 13.0k, 111.9k | 0.0006, 0.0000 | 24.8, 28.2 | 18.1%, 17.9% | -262.6, +655.0 | `> 99.5%` exact `30.0s` spacing (drives market second-of-minute spikes at `:11`/`:41`), but purely directional execution. Even the `37` two-sided 30s accounts share only `11` intra-group fills total. |

![Behavioral Separation vs Controls and Fleet-8 Regime Switch](figures/fig5_controls_and_fleet8.png)

---

## 6. Sensitivity Analysis and Data Limitations

### 6.1 Robustness Checks

Full quantitative results are logged in [findings/audit_and_sensitivity.csv](findings/audit_and_sensitivity.csv):

- **Deduplication Sensitivity (`6,696` exact duplicate rows removed):** `CASE_1_K10_RING` (`1,623` trades, `45.74x` 15m lift, `12.87x` 1m, `5.01x` 10s) and `CASE_2_PAIR_58_8240` (`474` trades, `199.41x` 15m lift, `12.99x` 1m, `3.72x` 10s) are unaffected. `CASE_5_SYNC_CLIP_FLEET` remains `1.10x` at 1s and `CASE_4_MM_SUBACCOUNT_FLEET` remains `0.25x` at 15m (`401` trades).
- **Temporal Split Stability (`H1: Sep 21-23` vs `H2: Sep 24-27`):** `CASE_1_K10_RING` is persistent across both halves (`1,046` trades / `50.5x` lift in H1; `577` trades / `39.3x` lift in H2). `CASE_2_PAIR_58_8240` is strictly an H2 episode (`0` in H1; `474` / `203.1x` in H2). `CASE_4_MM_SUBACCOUNT_FLEET` has `0` internal fills in H1 and `403` (`0.23x` lift) in H2 after the `Sep 25` taker transition.
- **FDR Threshold Sensitivity:** Varying the Benjamini-Hochberg cutoff across `q <= 0.01`, `q <= 0.001`, and `q <= 1e-6` on the high-affinity reciprocal screen returns the exact same `46` edges (`45` K10 edges plus `(58, 8240)`).

### 6.2 Limitations of the Data and Analysis

1. **No Beneficial Ownership or Infrastructure Metadata:** Without KYC records, entity ownership links, IP addresses, device fingerprints, API keys, or deposit/withdrawal graphs, behavioral and statistical evidence can only establish high-probability coordination flags, not legal proof of single-party control.
2. **No Order-Book, Order-ID, or Cancellation Logs:** Absence of `trade_id`, `order_id`, resting L2 depth, and cancelled orders prevents testing for spoofing, layering, queue jumping, or inside-spread pre-arranged crossing, and leaves exact-row duplicates distinguishable only statistically.
3. **Anonymized Venue and Instrument:** Without venue identity, fee/rebate schedules, or external reference price feeds, we cannot verify cross-venue arbitrage, spot-to-perpetual hedging, or exact net PnL after maker rebates and VIP fee discounts.
4. **Seven-Day Boundary Window:** Net base position measures inventory change strictly inside `Sep 21-27`, not opening or closing wallet balances, and cannot capture longer-horizon campaigns outside the observation window.

---

## 7. Recommended Compliance Escalation Steps

To confirm or clear each flag using internal exchange records, surveillance and compliance teams should prioritize the following checks:

1. **Tier 1 Immediate Escalation (`CASE_1_K10_RING` and `CASE_2_PAIR_58_8240`):** Pull KYC/UBO records, shared deposit/withdrawal addresses, internal transfer ledgers, IP/device logs, and API key metadata for the 10 K10 accounts and pair `(58, 8240)`. Check whether K10 accounts are enrolled in a market-maker SLA, rebate tier, or trading-volume incentive program, and inspect order-entry latency between maker post and taker fill for the `1,623` K10 internal fills and `474` `(58, 8240)` fills.
2. **Tier 2 Operational Remediation (`CASE_4_MM_SUBACCOUNT_FLEET`):** Verify whether the 8 accounts belong to one institutional market-making entity; if confirmed, enable group-level (cross-sub-account) STP to prevent incidental self-matches triggered after `Sep 25 09:18`.
3. **Tier 2 Targeted Review (`CASE_3_MICRO_CHURN` and `CASE_5_SYNC_CLIP_FLEET`):** Pull order submission and cancellation logs for Account `5487` between `2026-09-22 22:15` and `23:15` UTC to distinguish intentional tape painting from a faulty execution loop. For the `14` `CASE_5` accounts, check API broker/copy-trading platform tags to confirm whether they share a third-party execution service.
