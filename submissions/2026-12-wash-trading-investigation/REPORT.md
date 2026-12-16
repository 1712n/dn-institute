# Market Surveillance Investigation: Multi-Account Wash Trading and Microstructure Controls

Submission for issue #1236. Every figure, count, and statistical test below is regenerated deterministically by `code/run_investigation.py` and `code/make_charts.py` from the provided 7-day execution tape (`xms-challenge-data.csv`, SHA-256 `4de240c561fbc8c87d929693bb0c2d849a7a4dc10607b1103d2ba1c05d2f4414`). All timestamps are UTC. Findings are presented as evidence-weighted flags for internal compliance review, not legal verdicts of intent.

## Executive Summary

The dataset contains strong, statistically overwhelming evidence of targeted multi-account wash trading across 12 accounts organized into two distinct, non-overlapping schemes, even though direct single-account self-trades are zero (`0` of `634,866` trades). At the same time, the market as a whole is not systemically fabricated: confirmed Tier 1 direct wash trading totals `2,097` trades and `$2,618,879` in notional volume, representing `0.61%` of the `$429,234,829` weekly market total (`0.33%` of trades) and peaking at `3.57%` in a single hour (`2026-09-24 12:00 UTC`).

1. Tier 1 Scheme A (`K10` full-mesh wash ring, 10 accounts: `248, 1515, 1818, 2935, 4476, 6435, 6524, 7375, 9812, 10189`): All 45 of 45 possible pairs trade with one another across all 7 days for `1,623` internal trades (`$2,539,978`, `0.59%` of market notional). Internal crossings represent `67.9%` of the group's two-sided gross volume and `93.9%` of all passive maker volume the 10 accounts ever rest on the book. Under an hourly role-aware and side-aware configuration null model, aggregate trade lift is `58.5x` (`40.3x` to `114.3x` on every individual edge, every Benjamini-Hochberg `q < 1e-30`). Three accounts (`4476, 9812, 10189`) form an embedded high-intensity sub-triangle averaging `89.0` trades per pair vs `32.3` across the other 42 pairs. Most decisively, while every individual account ends the week with a large net inventory drift (`-5,822.4` to `+5,849.2` base units), the 10-account pooled sum across all `6,317` external trades lands on exact `0.0` (`0` hits in `200,000` Monte Carlo draws from active non-K10 accounts), with combined gross PnL of `+$81.50` on `$7,476,875` gross volume (net negative after any positive taker fee).
2. Tier 1 Scheme B (Pair `{58, 8240}`, 2 accounts): Zero bilateral trades during Days 1 to 3 and Days 6 to 7, followed by a sudden 48-hour campaign on Sep 24 and Sep 25 (`2026-09-24 00:00:04.792` to `2026-09-25 23:20:03.166`). Over those 48 hours, `{58, 8240}` executed `474` bilateral trades (`$78,900`, `378.6x` role-aware trade lift, `932.1x` volume lift, `0.99993` reciprocity, `p < 1e-300`). All `474` trades fall within `[-12s, +11s]` of exact 5-minute UTC clock boundaries (`470/474` or `99.2%` within `+/-10s`) and form `237` exact matched-size mirror pairs (`16.0` to `19.6` tokens passed back and forth) netting exact `0.0` base and a `$2.68` cash difference.
3. Tier 2 flags for escalation (ambiguous or non-wash anomalies): (a) Pair `{5968, 7572}` executed `$1,360,242` in two fills 12 minutes apart on Sep 22 while ephemeral account `7572` existed for only 14 minutes and completed an exact `100,000.0`-token round trip, though public resting-wall spillover to 5+ unrelated takers leaves a plausible non-collusive block-scalp alternative; (b) Account `5487` ran `610` rapid alternating `1.0`-token taker flips in 13 minutes (`556` exact-size flips `<= 5s`, losing `-$4.57` gross before fees) during the Sep 22 `$10.00` to `$10.27` rally and stopped `762 ms` before dumping `5,368.0` tokens (`$55,767`) across `$10.24` to `$10.49`; and (c) Cohort `G10` (10 synchronized accounts) cross one another `4.2x` above chance (`6.63%` internal share), but `99.4%` of their same-millisecond co-firings are in the same direction and all 10 end net short (`-4,375.5` tokens), pointing to a common-control copy-trading or grid-bot fleet lacking group-level self-trade prevention rather than an intentional wash ring.
4. False-positive controls: Five organic trading archetypes in this exact dataset trigger naive single-metric wash rules (mega market makers, an 8-shard passive market maker with `$31.3M` volume and `0.53%` internal leg share, clockwork `:11`/`:41` one-way TWAP buyers, deep liquidity walls hit by multi-maker whale sweeps, and small-clip passive makers distorted by volume-weighted denominators). Documenting these controls directly against Tier 1 separates real manipulation from normal orderbook microstructure.

![Market price, total hourly volume, and Tier 1 direct wash share](figures/fig1_market_overview_and_wash_timeline.png)

## 1. Dataset Profile, Hygiene, and Duplicate-Row Verification

The execution tape spans exactly seven calendar days from `2026-09-21 00:00:02.652` to `2026-09-27 23:59:10.774 UTC` (`findings/summary_metrics.csv`).

| Metric | Value | Notes |
|---|---:|---|
| Total trade rows | 634,866 | 0 nulls, 0 non-positive prices or amounts, 0 out-of-order timestamps |
| Unique timestamps (ms) | 261,901 | Multiple fills per ms reflect single sweeping orders hitting resting levels |
| Unique accounts | 10,631 | Anonymized integer IDs 0 through 10,630 (9,889 takers; 2,838 makers) |
| Direct self-trades (`taker == maker`) | 0 | Consistent with venue-level single-account self-trade prevention (STP) |
| Price range (mean) | 8.5200 to 10.9500 (9.4401) | Highest volatility on Sep 22 (+11.6% in 12:00 UTC) and Sep 23 (10.95 high) |
| Total base / notional volume | 45,303,000 / $429,234,829 | Daily notional ranges from $18.89M (Sep 26) to $114.91M (Sep 23) |
| Identical-tuple rows | 6,696 extra rows (3,859 groups) | Verified as real split/iceberg sub-fills, not feed corruption (see below) |

### Why identical rows must not be blindly deduplicated

The CSV omits exchange trade IDs and order IDs, and `3,859` exact `(time_exchange, price, base_amount, taker_side, user_taker_id, user_maker_id)` tuples appear more than once (`6,696` extra rows, max multiplicity `75`, median size `11.0`, spread across `407` takers and `391` makers). On an orderbook without trade IDs, a single sweeping taker hitting multiple resting iceberg slices of the same size from the same maker at the same millisecond produces identical rows.

Two checks in `findings/sensitivity_checks.csv` confirm both data integrity and conclusion robustness:
- Dropping all `6,696` identical rows leaves Tier 1 detection unchanged (`K10` keeps exact `1,623` internal trades and `58.54x` trade lift across `45/45` pairs; `{58, 8240}` keeps exact `474` trades and `376.14x` lift).
- However, dropping those rows breaks `K10`'s pooled net base inventory from exact `0.0` to `+738.4` tokens. Because `K10`'s centralized inventory engine rebalanced those exact `738.4` tokens back to zero across its external trades, those repeated rows represent genuine exchange executions rather than ingestion duplicates. All primary metrics therefore retain all `634,866` rows.

## 2. Surveillance Methodology

Zero direct self-trades indicate that single-account self-matching is blocked at the matching engine, pushing any wash-trading operator toward multi-account coordination. Naive heuristics fail badly on this tape for three reasons:
1. Low individual net inventory (`|net_base| / gross_base`) flags every legitimate market maker while missing pooled multi-account rings where individual accounts drift `3%` to `8%`.
2. Unstratified bilateral volume and reciprocity flag giant passive makers swept repeatedly by whale takers (such as `544 <-> 7936` at `$2.25M` and `0.86` reciprocity).
3. Volume-weighted lift over-flags small-clip retail/maker pairs (`$40` to `$100` fills) because whale trades inflate hourly dollar denominators.

To eliminate role mismatch, intraday regime clustering, and size-denominator bias simultaneously, we evaluate all `18,416` unordered counterparty pairs with at least `5` trades under an hourly role-aware, side-aware, STP-adjusted configuration null (`code/run_investigation.py`). For every hour `h` and `taker_side` `s` in `{BUY, SELL}`, a trade always pairs one taker with one distinct maker. The expected trade count and expected notional between accounts `u` and `v` are:

```
E_trades(u, v) = sum_{h, s} [ N_taker(u,h,s) * N_maker(v,h,s) / (N_tot(h,s) - N_maker(u,h,s))
                            + N_taker(v,h,s) * N_maker(u,h,s) / (N_tot(h,s) - N_maker(v,h,s)) ]
```

with the identical formula using notional volumes `V` for `E_vol(u, v)`. We score every pair with upper-tail Poisson p-values adjusted via Benjamini-Hochberg FDR (`q_value`), bilateral volume reciprocity `min(u->v, v->u) / max(u->v, v->u)`, and two-sided internal volume share `2 * V_internal / sum(V_gross_members)`.

We combine this statistical screen with five orthogonal forensic tests: graph component and clique extraction, individual vs pooled inventory conservation (tested via `200,000` Monte Carlo draws and exact `2^10` sign permutations), same-millisecond orderbook sweep and spillover reconstruction, clock-grid periodicity and exact matched-size reversal detection, and single-account rapid alternating taker churn detection.

![Role-aware null model screen across all 18,416 pairs with at least 5 trades](figures/fig2_null_model_volcano.png)

Figure 2 shows how cleanly the role-aware trade-lift screen separates the market. Across all `18,416` tested pairs, a wide empty gap sits between `lift = 10x` and `lift = 40x`. Applying a single transparent Tier 1 screen (`trade_lift >= 25x`, `reciprocity >= 0.35`, `obs_trades >= 20`, `q < 1e-10`) recovers exactly `46` pairs that decompose cleanly into two disconnected components: the `45` edges of `K10` and the single edge `{58, 8240}`. A complementary directed 3-cycle scan (`all 3 directed edges >= 12x lift and >= $5,000`) confirms zero hidden unidirectional wash rings outside `K10`.

## 3. Tier 1 Findings: High-Confidence Multi-Account Wash Trading

### 3.1 Scheme A: The 10-Account Full-Mesh Ring (`K10`)

Accounts `248, 1515, 1818, 2935, 4476, 6435, 6524, 7375, 9812, 10189` form a complete 10-node graph (`45/45` pairs present, density `1.00`) active throughout all 7 days (`2026-09-21 00:07:20` to `2026-09-27 23:56:49`). No 11th account belongs to the ring: the highest external counterparty share of any outside account trading with `K10` is `2.13%` (mega passive market maker `10416`). Full edge receipts are in `findings/k10_edge_matrix.csv`.

| Account ID | Role in K10 | Total Legs | Gross Notional ($) | Internal K10 Vol ($) | Internal Share (%) | Net Base (tokens) | Inv Ratio | Taker Vol (%) | Gross MTM PnL ($) |
|---:|---|---:|---:|---:|---:|---:|---:|---:|---:|
| 4476 | Core-3 accelerator | 1,160 | 956,969 | 680,539 | 71.1% | -5,432.7 | 0.0536 | 61.5% | -2,175.4 |
| 10189 | Core-3 accelerator | 990 | 846,389 | 627,717 | 74.2% | -3,291.4 | 0.0367 | 64.1% | -1,072.1 |
| 9812 | Core-3 accelerator | 1,002 | 822,082 | 600,864 | 73.1% | +2,623.7 | 0.0302 | 58.8% | +1,056.6 |
| 1818 | Full-mesh pool | 992 | 753,361 | 492,359 | 65.4% | +3,242.0 | 0.0409 | 62.7% | +534.7 |
| 7375 | Full-mesh pool | 891 | 726,537 | 483,520 | 66.6% | -2,310.8 | 0.0301 | 63.1% | -240.9 |
| 6524 | Full-mesh pool | 893 | 715,113 | 476,229 | 66.6% | -5,822.4 | 0.0766 | 63.8% | -2,268.2 |
| 6435 | Full-mesh pool | 938 | 695,897 | 450,656 | 64.8% | +5,849.2 | 0.0792 | 66.6% | +2,048.2 |
| 2935 | Full-mesh pool | 839 | 676,247 | 435,484 | 64.4% | +3,131.5 | 0.0438 | 65.1% | +1,028.9 |
| 248 | Full-mesh pool | 850 | 648,856 | 422,880 | 65.2% | +4,250.9 | 0.0623 | 67.9% | +1,051.8 |
| 1515 | Full-mesh pool | 1,008 | 635,423 | 409,708 | 64.5% | -2,240.0 | 0.0331 | 67.3% | +117.9 |
| **K10 Combined** | **10-account pool** | **9,563** | **7,476,875** | **5,079,957 (2-sided)** | **67.9%** | **0.0** | **0.0000** | **63.8%** | **+81.5** |

Five independent lines of evidence establish coordinated wash trading in `K10`:

1. Overwhelming role-aware statistical excess on every edge: `K10` executed `1,623` internal trades (`$2,539,978` one-sided notional) against `27.73` expected trades (`$44,220` expected notional), an aggregate trade lift of `58.5x` and volume lift of `57.4x`. Every single one of the `45` edges individually exceeds `40.3x` trade lift (up to `114.3x` on `4476 <-> 10189`) with `q < 1e-30`.
2. Embedded Core-3 sub-triangle (`4476, 9812, 10189`): While all 42 pairs touching the other 7 accounts average `32.3` trades per pair (`26` to `40`), the 3 pairs among `{4476, 9812, 10189}` average `89.0` trades per pair (`110`, `83`, and `74`) consistently across all 7 days, with reciprocity `0.964` to `0.994`. Because Core-3's combined net position (`-6,100.4`) is offset to the tenth of a token by the other 7 accounts (`+6,100.4`), Core-3 and the other 7 accounts are definitively managed inside one single 10-account inventory pool rather than two separate rings.
3. Exact pooled inventory conservation across external trades: Internal trades inside any group cancel out mathematically, so the only way the 10 accounts' sum can equal `0.0` is if their `6,317` external trades (`$2,396,918` across hundreds of counterparties) net to exact `0.0`. Each individual account drifted by `2,240` to `5,849` tokens (fooling single-account flatness screens), yet the 10-account cumulative sum stayed pinned inside `[-1,471.4, +883.2]` all week and closed at exact `0.0` (Figure 3B). Across `200,000` Monte Carlo draws of 10 active non-K10 accounts with `|net_base| >= 500`, `0` summed within `+/-0.1` of zero (`p < 5e-6`), and only `2` of `1,024` sign permutations of K10's own exact magnitudes sum to zero (`p = 0.00195`).
4. Direct orderbook crossing and spillover mechanics: Out of `$2,703,681` in total passive maker volume posted by `K10`, `93.9%` (`$2,539,978`) was filled by another `K10` account, leaving only `6.1%` (`$163,703`) picked off by external takers. Conversely, `30.7%` (`1,722` of `5,601`) of `K10`'s external taker fills occurred on the exact same millisecond as an internal `K10` fill across `1,086` spillover sweeps (`319` where the internal fill executed strictly inside the external fill price, `498` at the same price, `269` deeper). A clear example occurs in the final 1.4 seconds of K10's activity on `2026-09-27`: at `23:56:47.958`, `4476` buys `150.2` from `9812` at `9.6909` (inside the external `9.6916` ask); `529 ms` later, `10189` buys `137.1` from `4476` at `9.6909` and spills `8.9` tokens into external makers `6176`/`6233` at `9.6916`; `888 ms` later, `9812` buys `146.2` from `10189` at `9.6909` and spills `43.5` tokens into `5914` at `9.6916` (`9812 -> 4476 -> 10189 -> 9812`).
5. Economic irrationality on raw trading PnL: Across `$7,476,875` gross volume (`$4,773,194` taker, `$2,703,681` maker), `K10` earned only `+$81.50` gross (`+0.11 bps`). Even at an institutional VIP fee of `2 bps` taker and `0 bps` maker, estimated fee drag is `$954.64` (net loss `-$873`); at `5 bps` taker and `2 bps` maker, fee drag reaches `$2,927.33`.

![K10 10x10 internal trade matrix and individual vs pooled cumulative inventory](figures/fig3_k10_clique_and_inventory_proof.png)

### 3.2 Scheme B: The 48-Hour Clockwork Mirror Pair (`{58, 8240}`)

Accounts `58` and `8240` operate a completely separate, simpler bilateral wash script that stands out as the #1 single pair in the entire dataset (`findings/pair_58_8240_trades.csv`).

- Clean on/off campaign boundary: On Sep 21, 22, 23, 26, and 27, accounts `58` and `8240` had `0` trades with each other while recording nearly identical external footprints (`156` trades / `$86,118` for `58` vs `155` trades / `$85,085` for `8240`, avg size `58.12` vs `58.06`, both ending the week at exact `0.0` net base). At `2026-09-24 00:00:04.792`, bilateral trading switched on abruptly and ran until `2026-09-25 23:20:03.166`, accounting for `83.5%` / `90.8%` (Sep 24) and `74.6%` / `69.4%` (Sep 25) of each account's daily volume (Figure 4A).
- Extreme statistical excess: `474` bilateral trades (`$78,900`) vs `1.25` expected trades (`$84.65` expected notional) yields `378.6x` role-aware trade lift, `932.1x` volume lift, `0.99993` reciprocity (`$39,448.8` vs `$39,451.5`), and `p < 1e-300`.
- Exact 5-minute clock schedule and mirror sizing: Every single bilateral fill (`474/474`) falls within `[-12s, +11s]` of a 5-minute UTC boundary (`:00, :05, :10, ...`), with `470/474` (`99.2%`) inside `+/-10s` against a `6.67%` uniform expectation (`median offset = 0.0s`, Figure 4B). Trades arrive in `237` exact matched-size round trips (e.g., `19.1` at `00:00:04` reversed by `19.1` at `00:05:02`, `19.3` at `00:10:02` reversed by `19.3` at `00:14:55`, sizes randomized between `16.0` and `19.6` tokens). Taker/maker roles alternate (`58` taker `258` times, `8240` taker `216` times), netting exact `0.0` base and a `$2.68` cash transfer across `$78,900` of churn.

![Pair 58 and 8240 daily switch-on campaign and 5-minute clock offset distribution](figures/fig4_pair_58_8240_clockwork.png)

## 4. Tier 2 Findings: Ambiguous and Secondary Anomalies Warranting Review

Three additional patterns warrant targeted internal review, each with materially lower certainty or a distinct non-wash mechanism relative to Tier 1 (`findings/flagged_clusters.csv`, `findings/flagged_accounts.csv`).

### 4.1 Two-Trade `$1.36M` Block Cross (`{5968, 7572}`)

Account `7572` appeared for only 14 minutes during the entire week (`2026-09-22 12:50:07` to `13:04:16`), selling exact `100,000.0` tokens (`$959,881`) and buying `100,086.4` tokens (`$959,823`, net `+86.4` tokens). Two fills with taker `5968` accounted for `70.9%` (`$1,360,242`) of `7572`'s volume: at `12:52:01.713`, `5968` bought `42,672.9` tokens (`$409,660`) from `7572` at `9.6000`; 12 minutes later at `13:04:16.795`, `5968` sold `99,122.2` tokens (`$950,582`) to `7572` at `9.5900` (`7.8x` role-aware hourly volume lift).

Why this is Tier 2 rather than Tier 1: Orderbook tape around both fills shows `7572`'s resting walls were publicly exposed and partially hit by at least five unrelated accounts (`6754`, `3234`, `5914`, `9595` bought `~5,000+` tokens at `9.6000` in the `465 ms` before `5968`, and `7458` sold `521.8` tokens at `9.5900` `145 ms` before `5968`). Moreover, `5968`'s `13:04:16.795` sell swept past `7572`'s `9.5900` wall into unrelated maker `8143` at `9.5876` as price dropped to `9.53` within 8 seconds, and `5968` is an active `$7.79M` institutional taker (`603` counterparties, `80` active hours) that also executed `$305k` and `$271k` single blocks against `5010`. A KYC/IP linkage check between `5968` and `7572` is warranted to rule out a pre-arranged OTC cross, but non-collusive liquidity-wall scalping is an equally plausible explanation on trade data alone.

### 4.2 Single-Account Micro-Churning Ahead of Peak Distribution (`5487`, plus `595`)

On `2026-09-22` between `22:18:04` and `22:52:19`, account `5487` executed `610` 100%-taker trades (`306` buys / `304` sells, `302.8` vs `302.5` base units, median size `1.0` token), including `556` exact-size buy/sell reversals within `<= 5 seconds` (~`0.68s` cadence during the 13-minute peak burst from `22:39` to `22:52`). Because every fill crossed the bid-ask spread against `82` unrelated makers, the churn phase had guaranteed negative expected value (`-$4.57` gross cashflow before taker fees). Then, `762 ms` after the final churn print (`22:52:20.482`), `5487` switched cleanly to one-way selling, unloading `5,368.0` tokens (`$55,767`, `2,994` tokens within 3 minutes and `2,406` more at `00:14-00:18`) into the `$10.24` to `$10.49` local top (Figure 5A).

This is not bilateral wash trading (counterparties were `82` independent makers), so we classify it as a Tier 2 non-wash surveillance flag: potential tape-painting or momentum-baiting right at the `$10.00` breakout ahead of a `$55.8k` exit, balanced against the benign alternative of an automated liquidity/API spread-probe routine or buggy scalping bot prior to a manual liquidation. A much smaller single-account churner, account `595` (`40` alternating `1.3`-token flips in 3 minutes on Sep 22, `$1,046` volume, `-$0.84` PnL), is also logged in `findings/flagged_accounts.csv` as low priority (consistent with a small API test script).

### 4.3 Synchronized Multi-Account Bot Fleet With Incidental Crossing (`G10`)

Programmatic same-millisecond co-taker clustering (`>= 200` shared milliseconds, 8-core) isolates a 10-account cohort (`1126, 1312, 2335, 3192, 4823, 8635, 8665, 9260, 10407, 10503`) active primarily from Sep 21 `21:24` through Sep 24 `13:09`, all sharing median clip size `10.0` to `11.0` tokens and near-identical gross volume (`$143k` to `$205k` each). Naive volume-lift screens flag `G10` aggressively (`45/45` pairs cross, `18.5x` aggregate volume lift, `864` internal trades = `$60,685`).

Three diagnostics distinguish `G10` from an intentional wash ring like `K10` (Figure 5B):
1. Same-direction co-firing: When multiple `G10` accounts send taker orders on the exact same millisecond, `99.4%` of co-firing pairs are on the SAME side (both buying or both selling together).
2. Low internal share: Only `6.63%` of `G10`'s two-sided gross volume is internal (`4.23x` role-aware trade lift), vs `67.9%` (`58.5x`) in `K10`.
3. Directional net inventory: Every single `G10` account ended net short (`-143.6` to `-725.2`, combined `-4,375.5` tokens, `inv_ratio = 0.023`).

`G10` therefore fits a single-operator copy-trading, grid, or signal-chasing bot fleet whose accounts simultaneously hit identical market triggers and occasionally cross sibling resting limit orders because STP is enforced per account rather than per beneficial owner. It warrants compliance review for unintentional cross-account self-matching, not classification as a deliberate wash ring.

![Account 5487 churn-to-dump timeline and Clone-8 vs G10 vs K10 cohort comparison](figures/fig5_tier2_anomalies_5487_and_g10.png)

## 5. False-Positive Controls: Separating Legitimate Activity From Wash Trading

A surveillance framework is only as trustworthy as its false-positive rate. Five real cohorts in `xms-challenge-data.csv` trigger classic single-metric wash heuristics yet show clear signatures of legitimate trading (`findings/false_positive_controls.csv`).

| Control Archetype | Representative Accounts | Naive Rule Triggered | Forensic Proof of Legitimacy |
|---|---|---|---|
| Mega Market Makers | `6233, 5914, 10416, 6994` | `$20.4M-$105.1M` vol; `0.2%-1.8%` inv ratio; `54%-69%` recip | `2,591-5,920` counterparties (`HHI 0.005-0.009`); avoid crossing peer MMs (`6233-5914` lift `0.30`); positive gross PnL (`+$1.5k` to `+$138.1k`) |
| Sharded Passive MM (`Clone-8`) | `273, 951, 1424, 1698, 5688, 6155, 6176, 8826` | 8 near-identical accounts (`$3.88M-$3.96M` each, `$31.3M` total, `0.995` hourly cosine, `0.00%-0.22%` inv) | `92.9%` passive maker across `~3,200` organic counterparties each; internal crossing is only `403` trades (`$82.6k` = `0.53%` of two-sided group vol, `0.21x` trade lift) |
| Clockwork One-Way TWAPs | `1357, 9719, 4425, 3456, 7125, 2078` | Market-wide `+35%` trade spikes at seconds `:11` and `:41` (`27,617` trades vs `10,470` avg other sec) | `99.9%-100.0%` one-directional inventory (`inv_ratio 0.999-1.000`; e.g. `1357` bought `5,416` vs `2` sells); top 3 buyers (`7,211` fills) explain `>100%` of the `:11`/`:41` excess (Figure 6A) |
| Whale Sweeps & Fixed Clips | `7936` vs `544, 9543, 679`; `3234, 4022, 1878` | `$2.25M` bilateral (`544-7936`), `0.86-0.94` recip; `481.9` clip x `2,159` fills (`3234`) | Same-ms sweep reconstruction shows `544` swept a median of `86` fills across dozens of makers simultaneously (`7936` sits deep on book; role-aware lift drops to `1.1x-6.0x`); `3234`'s `481.9` clip filled `501` distinct takers |
| Small-Clip Volume-Lift Bias | `10340, 5478, 8186, 1131` | Extreme hourly volume lift (`55.7x` on `1131-10340`, `38.2x` on `8186-10340`) and `0.79-0.89` recip | Giant whale trades dilute dollar denominators; role-aware trade lift drops to `5.3x-7.1x` (Figure 6B), `10340` is `99.9%` passive maker (`1,628` counterparties), and taker direction is `936/937` one-way |

The `Clone-8` control is especially instructive alongside `K10` and `G10` (Figure 5B): multi-account infrastructure alone (`8` accounts running identical code with `0.995` hourly volume correlation across `167` hours, plus smaller passive maker pairs `6212/9885` and `4455/7710` with `0` crossings) is normal institutional practice for API rate-limit or margin sharding when accounts stay passive and avoid crossing one another (`0.21x` trade lift).

![False-positive controls: TWAP explanation of :11/:41 spike and volume-lift vs trade-lift bias](figures/fig6_false_positive_controls.png)

## 6. Strength of Evidence, Alternative Explanations, and Data Limitations

### Evidence assessment and plausible alternative explanations

- **Tier 1 (`K10` and `{58, 8240}`) - High Confidence:** The joint convergence of role-aware statistical excess (`58.5x` across all `45/45` pairs and `378.6x` on `{58, 8240}`, all `q < 1e-30`), exact `0.0` pooled inventory conservation across external rebalancing (`0/200,000` random draws), `93.9%` internal maker fill capture in `K10`, and `99.2%` 5-minute clock-grid adherence with `237` exact mirror-size reversals in `{58, 8240}` cannot be explained by independent trading or passive market making. The most plausible non-malicious economic motivations are (1) fee-rebate or volume-tier farming (if the venue offers negative maker rebates or monthly volume-tier fee cliffs that subsidize taker fees), (2) a contracted market maker artificially padding volume KPIs across sub-accounts to satisfy a token-issuer liquidity agreement, or (3) promotional trading-competition farming (especially plausible for `{58, 8240}`'s exact 48-hour Sep 24 to 25 run). Under standard market surveillance standards, all three still represent non-bona-fide wash volume because beneficial ownership does not change.
- **Tier 2 (`{5968, 7572}`, `5487`, `G10`) - Moderate / Ambiguous Confidence:** Trade-execution records alone cannot separate a pre-arranged OTC cross from a public liquidity-wall scalp in `{5968, 7572}`, nor separate deliberate momentum-baiting from an API spread-probe in `5487`, nor distinguish a single-owner bot fleet from third-party copy-trading software in `G10`. All three require exchange-internal metadata to resolve.

### Limitations of this dataset and analysis

1. **No identity or funding metadata:** Anonymized user IDs (`0` to `10,630`) prevent confirming shared beneficial ownership via KYC records, IP addresses, API keys, device fingerprints, or on-chain deposit/withdrawal clusters.
2. **No order-book, order-ID, or cancellation logs:** We observe only executed fills, not resting order dwell times, order-to-trade ratios, or cancelled spoof walls. Spoofing, layering, and passive order lifetimes inside `K10` can only be inferred indirectly from same-millisecond spillover fills.
3. **No fee tier or rebate schedule:** Fee-burn estimates (`$955` at `2 bps` taker to `$2,927` at `5/2 bps` for `K10`) use illustrative institutional tiers; if the venue paid zero fees or negative maker rebates to these accounts, the wash operators may have operated near breakeven or at a rebate profit.
4. **Seven-day window without opening balances:** Pre-Sep 21 inventory is unobserved. Individual account MTM PnL is therefore exact only for accounts starting flat (like `K10` pooled or `{58, 8240}`), and accounts starting with prior holdings (like `5487`'s `5,368`-token exit) cannot have full cost-basis PnL reconstructed.
5. **No exchange trade IDs:** Identical-tuple fills (`6,696` rows) had to be validated forensically via inventory conservation rather than deduplicated by a unique match identifier.

### Recommended internal compliance next steps

1. Run KYC, IP, API-key, and deposit/withdrawal linkage checks immediately on the 10 `K10` accounts (`248, 1515, 1818, 2935, 4476, 6435, 6524, 7375, 9812, 10189`) and pair `{58, 8240}`, and inspect whether any of these accounts enrolled in fee-rebate tiers, volume-based liquidity programs, or a Sep 24 to 25 trading promotion.
2. Pull full order-lifecycle logs (placement, cancel, and fill timestamps) for `K10` to confirm sub-second passive-post-then-sibling-sweep timing, and for `5487` around `2026-09-22 22:39-22:55 UTC` to determine whether the `610` micro-flips coincided with resting order manipulation.
3. Check beneficial-owner linkage on `{5968, 7572}` (focused on the Sep 22 `12:50-13:04` fills) and on the `G10` synchronized fleet; if `G10` shares common control, enforce group-level self-trade prevention rather than single-account STP.
