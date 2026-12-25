# Wash Trading Investigation: Economic, Accounting, and Tape-Integrity Forensics

## Executive summary

This report audits one week of spot trade executions (`xms-challenge-data.csv`, 2026-09-21 00:00:02.652 to 2026-09-27 23:59:10.774 UTC, 634,866 rows, 10,631 unique accounts, $429,234,828.54 in quote volume) to surface wash-trading risk flags for compliance review. There are zero direct self-trades (`user_taker_id = user_maker_id`) on the tape, so any coordinated volume recycling has to occur across multiple accounts.

Data-driven screening flags two clusters (12 accounts in total) for Tier 1 compliance review. Together their internal trades represent $2,618,878.69 in single-sided quote volume (0.61% of the $429.23M market) across 2,097 trades (0.33% of all executions). The same pipeline clears four high-activity false-positive controls, including an eight-account sharded market maker.

| Group | Status | Accounts | Internal trades | Member leg volume (USD) | Internal leg share | Pooled net base | Pre-fee MTM PnL (USD) | Hourly null enrichment |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| `RING_K10` | Tier 1 review flag | 10 | 1,623 | 7,476,875.03 | 67.94% | 0.000000 | +81.50 | 127.1x (p = 0.0005) |
| `PAIR_58_8240` | Tier 1 review flag | 2 | 474 | 329,003.01 | 47.96% | 0.000000 | -1,927.33 | 199.6x (p = 0.0005) |
| `MM8_SHARDED_LIQUIDITY_PROVIDER` | Cleared control | 8 | 403 | 31,310,415.80 | 0.53% | -3,021.00 | -77.97 | 0.20x |
| `SOLO_MM_10416` | Cleared control | 1 | 0 | 20,364,614.87 | 0.00% | +4,829.40 | +1,636.57 | 0.00x |

Member leg volume sums every member's individual volume (`2 * internal_quote_vol + external_quote_vol`), so internal leg share equals `2 * internal_quote_vol / member_leg_vol`.

Four empirical findings separate this investigation from a standard graph screen:

- Tape-integrity proof on exact duplicates: `RING_K10` has zero exact duplicate rows among its 1,623 internal trades and 125 extra repeated rows on external fills, all as taker sweeping major makers. Keeping those 125 rows produces an exact 0.000000 ending base inventory for the pooled ring; dropping them with naive deduplication creates a +738.4 token ($7,143.80) accounting error.
- Two distinct economic profiles: `RING_K10` operates as a break-even pooled account (+$81.50 pre-fee, or +0.11 bps of member leg volume and +0.34 bps of external volume) that takes liquidity on 93.17% of external flow and turns unprofitable under every standard CEX fee tier. By contrast, `PAIR_58_8240` loses -$1,927.33 (-58.58 bps of member leg volume, or -112.58 bps of external volume) before any fees while both accounts independently close at 0.000000 base.
- Verified negative result for value transfer: across 2,935 bilateral pairs with at least $20,000 in volume and 5 trades, zero pairs exceed both 25 bps and $500 in off-market edge relative to the local rolling median price.
- Cleared sharded liquidity provider: parallel-print timestamp matching isolates an eight-account maker cluster (`MM8`) that crosses internally at just 0.53% (0.20x hourly random-matching expectation), illustrating why naive timing heuristics misclassify multi-subaccount market makers.

All findings below are flags for compliance review, not legal verdicts. Trade-execution logs alone cannot establish common beneficial ownership or rule out cross-venue hedging without exchange-side records.

## Tape overview and why naive deduplication breaks accounting

The dataset contains six columns (`time_exchange`, `price`, `base_amount`, `taker_side`, `user_taker_id`, `user_maker_id`) with zero missing values. Across the seven days, price moves from 8.7389 at the open to 9.6747 at the close, ranging between 8.5200 and 10.9500. Total base volume is 45,302,999.9 tokens across 261,901 distinct millisecond timestamps (2.42 fills per active timestamp on average). Full tape-level audit numbers are stored in [tape_and_audit_summary.csv](outputs/tape_and_audit_summary.csv).

Because the feed has no `trade_id` or `order_id`, identical tuples (`time_exchange`, `price`, `base_amount`, `taker_side`, `user_taker_id`, `user_maker_id`) occur 3,859 times across the market (10,555 rows in duplicate groups, or 6,696 extra rows equal to 1.0547% of the tape). A common preprocessing instinct on an ID-less CSV is to call `drop_duplicates()` before running analytics. Inventory conservation on `RING_K10` tests that assumption directly.

Inside `RING_K10`, there are zero exact duplicate rows across all 1,623 internal trades (0.0000%). All 125 extra repeated rows associated with the ring occur on external trades (53 duplicate groups, 178 total rows out of 6,317 external fills). On every single one of those 178 rows (100.0%), a `RING_K10` account is the taker sweeping equal-sized resting limit orders posted by large liquidity providers: maker 5914 accounts for 75 rows (58 extra), 3074 for 34 rows (28 extra), 6233 for 27 rows (15 extra), 10416 for 18 rows (10 extra), and 8168 for 12 rows (7 extra).

Inventory accounting provides strong internal consistency evidence on whether those 125 rows are real executions or feed glitches. When all 6,317 external rows are kept, `RING_K10`'s pooled external base position stays bounded inside [-1,471.4, +883.2] tokens trade-by-trade all week and closes on September 27 at exactly 0.000000 tokens (within 1e-9 floating-point precision). Dropping the 125 repeated rows breaks conservation immediately, leaving a phantom long balance of +738.4 tokens worth $7,143.80 at the week-end price. Without exchange-side `trade_id` and `order_id` logs, feed retransmission cannot be ruled out with absolute certainty from the CSV alone, so confirming distinct child order IDs is included in the exchange data request below. The same audit on `PAIR_58_8240` shows zero duplicate rows on either internal or external fills. Full counts are in [dedup_integrity_proof.csv](outputs/dedup_integrity_proof.csv).

![RING_K10 pooled inventory conservation under full tape versus naive deduplication](figures/fig1_k10_pooled_inventory_and_dedup.png)

When a market sweep hits multiple equal-sized child limit orders from the same resting maker in the same millisecond on an ID-less feed, the exchange emits identical rows. For `RING_K10`, blind deduplication deletes genuine fills and corrupts downstream inventory and PnL ledgers. All calculations in this report keep the full raw tape intact.

## Methodology

The pipeline separates declarative SQL transformations (`sql/01_tape_integrity.sql` through `sql/04_price_impact_and_controls.sql`) from deterministic statistical testing and plotting (`src/pipeline.py`, `src/plots.py`). DuckDB executes single-threaded (`SET threads = 1`) over a sorted temporary `trades` table so repeated runs produce byte-identical CSVs. No suspect account IDs are hardcoded in the discovery or plotting code.

Buyer and seller mapping follows exchange execution conventions: when `taker_side = 'buy'`, `user_taker_id` is the buyer and `user_maker_id` is the seller; when `taker_side = 'sell'`, those roles reverse. Schema validation rejects null or non-positive prices, non-positive sizes, or unexpected `taker_side` values. Each account's pre-fee gross mark-to-market (MTM) PnL equals cumulative signed quote cash plus ending net base inventory valued at the closing trade price (9.6747). For a cluster that closes flat (net base = 0.000000), MTM PnL equals exact realized cash PnL with zero closing-price sensitivity.

Cluster discovery runs in two steps. First, `sql/03_bilateral_and_value_transfer.sql` extracts reciprocal bilateral edges (at least 3 buys in each direction and at least $5,000 in pair volume) where the pair accounts for at least 2.0% of both accounts' total volume. Requiring mutual concentration stops high-volume market makers (6233, 5914, 10416) from bridging unrelated retail traders into giant hub components. Second, Python computes connected components and flags any component with at least 40.0% internal leg share, at least 100 internal trades, and pooled ending inventory ratio (`|pooled_net_base| / external_base_volume`) at or below 1.0%. On this dataset, those rules select exactly `RING_K10` and `PAIR_58_8240`.

To measure whether internal matching could arise by chance, the pipeline runs both a week-wide null model and an hour-stratified null model (2,000 Monte Carlo draws, fixed seed 42). Inside each 1-hour bucket, the stratified test holds trade sizes and each cluster's maker and taker trade counts fixed, draws internal match counts from the exact hypergeometric distribution, and samples taker trade sizes without replacement. Stratifying by hour controls for synchronized trading bursts. Because the hypergeometric draw permits same-account matches under the null while the live tape has zero direct self-trades, reported enrichment ratios are slightly conservative (especially for two-account pairs).

Price-integrity checks compare every fill against a local rolling 61-trade median (30 preceding and 30 following trades ordered by `(ts, trade_seq)`). Post-trade price impact is computed in `src/pipeline.py` as the median signed return in the taker's direction at 10s, 60s, and 300s. Bilateral value transfer is scanned across all 2,935 pairs with at least $20,000 in pair volume and 5 trades. Synthetic unit tests in `tests/test_pipeline.py` verify the multi-fill deduplication failure, non-zero maker/taker fee arithmetic, figure generation, and a positive control confirming that an injected 80 bps bilateral transfer pair is detected by `v_value_transfer_scan`.

## Tier 1 flag 1: RING_K10 (break-even pooled volume recycling)

`RING_K10` comprises 10 accounts (`248, 1515, 1818, 2935, 4476, 6435, 6524, 7375, 9812, 10189`) active across all seven days from 2026-09-21 00:11:43 to 2026-09-27 23:56:49 UTC. Together they generate $7,476,875.03 in member leg volume: 1,623 internal trades ($2,539,978.39 single-sided, or $5,079,956.78 in member legs) and 6,317 external trades ($2,396,918.25). Internal trades account for 67.94% of the ring's total leg volume (64.40% to 74.16% per account).

Random matching cannot account for this internal concentration. Expected internal quote volume under the week-wide null is $17,585.60 (144.4x observed enrichment). Under the stricter hour-stratified null, expected internal volume is $19,983.50, placing observed internal volume at 127.1x chance expectation (p = 0.0005; zero of 2,000 draws reached observed volume).

The accounting ledger shows that these 10 accounts behave as one centrally managed inventory pool rather than 10 independent traders. Individually, members end the week with large offsetting token balances spanning -5,822.4 tokens (account 6524) to +5,849.2 tokens (account 6435), and individual pre-fee MTM PnL spreads from -$2,268.16 to +$2,048.23. Across all 10 accounts combined, every internal transfer cancels, the external base balance closes at 0.000000, and combined pre-fee PnL collapses to +$81.50 (+0.11 bps of member leg volume, or +0.34 bps of external volume). Account-level details are in [flagged_accounts_ledger.csv](outputs/flagged_accounts_ledger.csv).

Execution roles narrow the economic motive further. Inside `RING_K10`, maker and taker legs are equal by definition ($2,539,978.39 each). On external trades, however, the ring is overwhelmingly aggressive: 93.17% of external quote volume ($2,233,215.10 across 5,601 trades) is executed as taker, compared with 6.83% ($163,703.15 across 716 trades) as passive maker. Combining internal and external flow yields $4,773,193.49 in taker leg volume (63.84%) versus $2,703,681.54 in maker leg volume (36.16%).

That 63.84% taker skew makes `RING_K10` unprofitable under every standard exchange fee tier, even with deep institutional maker rebates:

| Fee schedule (maker / taker bps) | Estimated fees (USD) | Net PnL after fees (USD) | Net PnL (bps of leg vol) | Profitable? |
|---|---:|---:|---:|---:|
| Zero-fee pair / full waiver (0.0 / 0.0) | 0.00 | +81.50 | +0.11 | Yes |
| Deep institutional MM rebate (-1.0 / +1.5) | 445.61 | -364.11 | -0.49 | No |
| Institutional MM tier (-0.5 / +1.5) | 580.79 | -499.29 | -0.67 | No |
| High VIP tier (0.0 / +1.5) | 715.98 | -634.48 | -0.85 | No |
| Mid VIP tier (+0.5 / +2.0) | 1,089.82 | -1,008.32 | -1.35 | No |
| Standard Pro tier (+1.0 / +3.0) | 1,702.33 | -1,620.83 | -2.17 | No |
| Retail tier (+2.0 / +5.0) | 2,927.33 | -2,845.83 | -3.81 | No |

![Individual account dispersion versus pooled break-even and CEX fee sensitivity](figures/fig2_individual_vs_pooled_pnl.png)

Even with a -1.0 bps maker rebate paired with a +1.5 bps taker fee, the ring loses -$364.11 for the week; at Standard Pro rates (+1 / +3 bps), fees reach $1,702.33. Meanwhile, `RING_K10` internal prints sit closely at market (1.54 bps median absolute deviation from the local 61-trade median versus 1.91 bps for the rest of the market) and leave no directional footprint (+0.11 bps at 10s, +0.46 bps at 60s, -0.54 bps at 300s). This profile points toward risk-controlled volume manufacturing under a zero-fee arrangement, rebate distortion, or off-exchange liquidity KPI rather than price manipulation.

## Tier 1 flag 2: PAIR_58_8240 (loss-bearing bilateral volume generation)

Accounts 58 and 8240 display a different economic anomaly. Both accounts trade externally across all seven days (156 external trades for account 58 totaling $86,117.62; 155 external trades for account 8240 totaling $85,084.80), then execute a concentrated burst of 474 bilateral trades between themselves over 47 hours from 2026-09-24 00:00:04 to 2026-09-25 23:20:03 UTC ($78,900.30 single-sided, $157,800.60 in member legs).

Those 474 internal trades split symmetrically: 237 buys by account 58 against 8240 and 237 buys by account 8240 against 58, with an exact 0.000000 internal base imbalance. Internal flow represents 47.96% of the pair's $329,003.01 member leg volume (47.81% for 58, 48.11% for 8240). Even after stratifying by hour to control for the 48-hour burst window, expected random overlap is only $395.21, placing observed internal volume at 199.6x the hourly null (504.9x week-wide; p = 0.0005 in both tests).

Unlike `RING_K10`, `PAIR_58_8240` loses money before paying any trading fees. Both accounts end the week individually flat at 0.000000 base tokens while booking substantial negative pre-fee PnL: account 58 finishes at -$1,383.32 (-83.83 bps on $165,017.92 volume) and account 8240 finishes at -$544.01 (-33.17 bps on $163,985.10 volume), for a combined gross loss of -$1,927.33 (-58.58 bps of member leg volume, or -112.58 bps of external volume). Internal PnL transfer between the two accounts is just $2.67, so virtually the entire loss comes from adverse external fills incurred while staying flat.

Across all seven fee schedules in [fee_sensitivity_matrix.csv](outputs/fee_sensitivity_matrix.csv), including zero-fee trading, `PAIR_58_8240` remains deeply negative (-$1,927.33 at 0 / 0 bps down to -$2,040.45 at retail +2 / +5 bps). Internal prints again track prevailing market prices closely (2.16 bps median absolute deviation; post-trade impact +0.32 bps at 10s, +1.64 bps at 60s, -1.77 bps at 300s). Repeatedly crossing 237 matched buy/sell pairs in 48 hours while booking -58.58 bps pre-fee on flat ending inventory is difficult to reconcile with standalone spot market making or arbitrage, making this pair a high-priority compliance review flag alongside `RING_K10`.

## Price-integrity audit and negative result on bilateral value transfer

In market surveillance, coordinated trades generally serve either to inflate reported volume at market prices or to transfer funds between two accounts through repeated off-market pricing. Both mechanisms were tested directly on the tape.

Panel A of Figure 3 compares absolute price deviations against the local rolling 61-trade median across `RING_K10` internal prints, `PAIR_58_8240` internal prints, and the rest of the market. Median deviations sit in a tight band (1.54 bps, 2.16 bps, and 1.91 bps), as do 90th-percentile deviations (7.76 bps, 8.03 bps, and 7.72 bps). Neither flagged cluster prints materially off-market to shift cash internally.

To test whether any other bilateral pair on the venue conducts trade-based value transfer, `sql/03_bilateral_and_value_transfer.sql` evaluates every pair with at least $20,000 in quote volume and 5 trades (2,935 qualifying pairs). For each trade, signed price edge to the lower-ID account `acct_a` is `(rolling_med_price - price) * base_amount` when `acct_a` buys and `(price - rolling_med_price) * base_amount` when `acct_a` sells. Summing signed edge across all trades in a pair yields both net USD transfer and transfer rate in bps of pair volume.

![Price deviation distribution and market-wide bilateral value-transfer negative result](figures/fig3_price_deviation_and_value_transfer.png)

Zero of the 2,935 qualifying pairs fall into the upper-right materiality zone requiring both at least 25 bps edge rate and at least $500 in net USD edge. The highest-rate pair (accounts 4023 and 7458) registers 27.87 bps on only $21,963.65 of volume, which equals $61.22 in total edge. The largest USD edge across the market (accounts 544 and 7936) is $1,150.05 on $2,251,211.62 of volume, or 5.11 bps, consistent with normal bid-ask spread capture. Because the synthetic unit test in `tests/test_pipeline.py` confirms that `v_value_transfer_scan` catches an injected 80 bps ($240) bilateral transfer pair, the zero-hit live result is a verified negative finding rather than a detector failure.

## Negative controls and cleared false positives

Four high-activity patterns in the dataset commonly trigger naive wash-trading or manipulation screens and are cleared in [negative_controls_and_cleared.csv](outputs/negative_controls_and_cleared.csv).

First, parallel-print matching (`sql/04_price_impact_and_controls.sql`) identifies trades where two or more distinct maker accounts fill at the exact same millisecond, price, base amount, and taker side. Ranking all 2,838 makers by parallel-fill count reveals a sharp cliff: eight accounts (`273, 951, 1424, 1698, 5688, 6155, 6176, 8826`) cluster tightly between 991 and 1,070 parallel maker fills each (8,167 fills total), while the 9th-ranked account drops immediately to 206 fills. These eight accounts behave as near-identical operational twins: each executes 20,896 to 21,511 trades, $3.88M to $3.96M in quote volume ($31,310,415.80 combined member leg volume), and 92.63% to 93.17% passive maker share. Despite sharing quoting infrastructure, their internal crossing across the eight accounts is only 403 trades ($82,638.82 single-sided, or 0.53% of member leg volume, equal to 0.20x the hourly random-matching null), and their pooled ending inventory is -3,021.0 base tokens rather than zero. This signature is consistent with a legitimate sharded multi-subaccount liquidity provider rather than a wash ring.

![Parallel-print cliff and Tier 1 review flag separation against cleared liquidity providers](figures/fig4_sharded_mm_false_positive_control.png)

Second, solo market maker 10416 executes 90,705 trades ($20,364,614.87 volume) at 99.98% passive maker share with zero self-trades, positive pre-fee MTM PnL (+$1,636.57), and directional ending inventory (+4,829.4 tokens). Third, large directional pair 9543 and 7936 executes 37 bilateral fills totaling $1,054,430.64 (7.34% of their combined $28.73M leg volume): account 9543 is a pure taker accumulating large directional inventory (+41,193.7 net base) against passive liquidity provider 7936 (90.46% maker share, +64,952.2 net base), with no inventory recycling. Fourth, extreme single-trade price deviations (82 prints at or above 60 bps from the local median across the week, peaking market-wide on 2026-09-22 with 41 of 82 prints) do not point to single-pair off-market pricing: the most frequent taker on those prints (account 7458, 10 prints up to 133.8 bps) executes across 7 distinct maker IDs, a pattern consistent with market-order sweeps, although order-book depth and maker independence cannot be verified without L2 and KYC data.

## Alternative explanations and limitations

Trade-execution logs establish statistical and accounting anomalies, not intent or common control. Several benign or contractual explanations remain open until checked against venue records:

- Authorized market-making or liquidity-program rebates: `RING_K10` could belong to an institutional desk under a custom zero-fee or volume-rebate contract where subaccounts crossed on the public book because self-trade prevention (STP) was not configured across linked IDs.
- Cross-venue arbitrage or hedging: a desk hedging spot fills on a derivatives exchange or another spot venue can book break-even or negative spot-only PnL (`PAIR_58_8240`) while earning positive net PnL across venues, though cross-venue hedging alone does not explain 237 matched bilateral trades between the same two IDs inside 48 hours at 199.6x hourly expectation.
- Omnibus, prime-broker, or exchange QA traffic: institutional omnibus subaccounts or internal exchange test bots can generate synchronized activity and flat net positions without manipulative intent.

Four methodological limitations apply to the tape and detector design:

- Discovery blind spots: our reciprocal-edge (at least 2.0% mutual concentration) and pooled flat-inventory (at most 1.0% ratio) criteria target closed rings and bilateral pairs. They will not catch directed one-way cycles (`A -> B -> C -> A` without reciprocal edges), large sparse rings whose pairwise shares fall below 2.0%, or wash trading combined with substantial net directional accumulation.
- Scope of the deduplication proof: inventory conservation proves that `RING_K10`'s 125 extra repeated external rows (1.9% of the 6,696 market-wide extra rows) are real multi-fills; it does not audit the remaining 6,571 repeated rows across unrelated accounts.
- Rolling median self-inclusion: the 61-trade rolling median includes a pair's own prints, so a contiguous burst of more than 30 consecutive off-market prints could pull its own reference price and reduce measured edge.
- Missing microstructure and account fields: the CSV lacks `trade_id`, `order_id`, order submit/cancel timestamps, L2 order-book depth, opening balances prior to 2026-09-21 00:00:00 UTC, and actual fee tiers. Without order timestamps, spoofing and layering cannot be evaluated.

## Recommended exchange data request for compliance review

To confirm or clear the 12 flagged accounts (`RING_K10` and `PAIR_58_8240`), compliance should request the following exchange records for 2026-09-21 through 2026-09-27 UTC:

| Priority | Exchange record | Target accounts | What it confirms or clears |
|---|---|---|---|
| High | KYC / UBO, master-subaccount links, API key IDs, IP and device fingerprints | All 10 `RING_K10` accounts; 58 and 8240 | Establishes whether accounts share common beneficial ownership, execution servers, or corporate control. |
| High | Actual fee schedule, maker rebates, and MM or volume-incentive contracts | `RING_K10` and 58, 8240 | Tests whether `RING_K10` operated under a fee waiver or rebate tier and whether `PAIR_58_8240` targeted a volume-tier unlock or competition. |
| Medium | Internal transfers, deposits, and withdrawals (including shared wallet addresses) | `RING_K10` and 58, 8240 | Explains how `RING_K10` rebalanced its -5,822 to +5,849 individual base offsets off-book to keep the pooled desk flat. |
| Medium | Full order-level logs (`trade_id`, `order_id`, STP group setting, submit/cancel times) | `RING_K10`, 58/8240, and `MM8` (baseline) | Confirms whether the 125 repeated `RING_K10` external rows came from distinct child maker orders and whether STP was disabled or bypassed across linked accounts. |
