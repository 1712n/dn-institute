# Wash-trading screening: one week of executions, single pair (21-27 Sep 2026)

## Conclusion
The data does **not** prove wash trading. There are no self-trades. The strongest lead is accounts **2224 and 8515**, which look coordinated and repeatedly flip sides, but they never trade with each other. It warrants account-linkage review (medium confidence). Fifteen other accounts reverse their own taker flow far more often than a shuffled baseline (low confidence).

## Data
634,866 fills, 10,631 accounts, turnover about 429.2M in quote currency. No missing values. 6,696 rows are exact duplicates; without a trade ID they cannot be told apart from equal partial fills, so they are kept.

![Daily turnover](results/fig1_daily_turnover.png)

## Method
1. **Self-trades:** taker equals maker.
2. **Pair excess:** volume per account pair against 200 shuffles of makers within the same hour and taker side. Screen: ratio above 5 and two-way balance above 0.8.
3. **Timing:** one-to-one matching of opposite trades (size within 1%, within 10 minutes), compared with 2,000 shuffles of (size, side) across the same timestamps within a day. Benjamini-Hochberg correction over all eligible pairs or accounts. Tested where the observed share is at least 30%.
4. **Order level:** fills with the same taker, millisecond and side are merged into one order, then test 3 is repeated per taker.
5. **Shared sizes:** orders of 1,000+ units and 5+ fills, not a multiple of 10, identical across two accounts within one hour.

## Findings
### 1. Accounts 2224 and 8515 (priority 1)
- Both send orders of exactly 6,832.8 and 9,074.9 units. The pair has 26 such matching order combinations across these two sizes. Under the same filter only one other pair (2026-5179) shares two sizes, with 2 combinations.
- On 22 Sep from 20:00 they alternate large buys and sells, often within a minute of each other.
- 2224 ends the week nearly flat (net/gross 2.5%), 8515 less so (7.9%).
- Their taker volume is about 1.97M (0.46% of weekly turnover), and about 1.58M of it falls in one hour, roughly 28% of market turnover in that hour.
- Main makers against them: 6233 (27%) and 2284 (17%).
- Direct trades between 2224 and 8515: **none**.

![Episode](results/fig2_episode_2224_8515.png)

**Hypothesis:** one controller or one program drives both accounts and generates turnover against resting liquidity.
**Alternatives:** legitimate execution split across sub-accounts, copy trading, or a shared UI size preset.
**To confirm:** KYC/device/IP linkage, funding flows, order and cancel logs, and any relationship with makers 6233 and 2284.

### 2. Taker accounts that reverse their own flow (priority 2)
Fifteen accounts pass the corrected timing test (q < 0.05; for 1131 the excess is negligible, 31% against 28%), for example 92 (76% reversed against a 12% baseline, median 3 s) and 6099 (87% against 35%, 2 s). Counterparties are spread out (top counterparty 8-21%), which argues against a closed loop. Scalping, stop/take-profit logic or cross-venue arbitrage explain this equally well.

![Taker cycles](results/fig4_taker_cycles.png)

2224 and 8515 are not in this test: each has fewer than the 20 orders required.

### 3. Pairs with excess mutual volume (monitoring only)
113 of 804 eligible pairs pass the screen, carrying 9.8% of turnover (9.9% without duplicates). This is **not** an estimate of wash volume.

![Pairs](results/fig3_pairs.png)

**No pair survives the corrected timing test.** For example, 2224-6233 reverses 84% of its volume within 10 minutes, but the shuffled baseline is already 73% (p = 0.05, q = 1.0). The raw share alone is misleading.

## False positives considered
- **Account 6233** appears in many top pairs. It has very high volume and a near-flat position, consistent with a liquidity provider or large algorithm; its role cannot be established here.
- **Clock-driven accounts** (`results/clockwork_accounts.csv`) submit on a 30-second grid, mostly in one direction, which resembles scheduled execution rather than wash trading.
- **Round order sizes** recur across unrelated accounts, so they are excluded from the shared-size test.

## Limitations
- No orders, cancels, account ownership, fees or other venues: intent and common control cannot be established.
- One week and one pair.
- Row order inside a millisecond may not be execution order: many same-timestamp sweeps are not price-monotonic.
- Thresholds (10 minutes, 1%, 5x, 0.8, 30%) are judgment calls and were not sensitivity-tested.
- The 2224/8515 lead was found by exploring this dataset, not by a pre-registered test, and has no formal significance level.
- Rings longer than two accounts were only checked for exact-size three-account cycles during exploration; none were found.

## Outputs
`findings.csv` (prioritised accounts), `pair_metrics.csv`, `taker_cycles.csv`, `shared_order_sizes.csv`, `episode_2224_8515.csv`, `clockwork_accounts.csv`, `summary.csv`.
