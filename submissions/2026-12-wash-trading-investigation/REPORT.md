# Market Surveillance Investigation: Multi-Account Wash-Trading Indicators and Microstructure Controls

Submission for issue #1236. Headline numbers are written by `code/run_investigation.py` into `findings/*.csv`, and figures by `code/make_charts.py`, from the provided seven-day execution tape (`xms-challenge-data.csv`). All timestamps are UTC. These are flags for compliance review, not findings of intent.

## Summary

The tape contains no direct single-account self-trades (0 of 634,866 trades), but two multi-account patterns stand out that are hard to explain without common control. They involve 12 accounts in two separate groups. Together the flagged Tier 1 trades number 2,097 with $2,618,879 of notional, which is 0.61% of the $429,234,829 traded during the week (0.33% of trades), peaking at 3.57% in the hour starting 2026-09-24 12:00.

1. Tier 1, group K10 (accounts 248, 1515, 1818, 2935, 4476, 6435, 6524, 7375, 9812, 10189). All 45 possible pairs trade with each other: 1,623 internal trades, $2,539,978, an aggregate trade lift of 58.52x under an hourly role-aware null, and 40.32x on the weakest edge. Each account ends the week with a large net position, yet the ten positions sum to 0.0.
2. Tier 1, pair {58, 8240}. The two accounts trade with each other only on Sep 24 and Sep 25: 474 trades, $78,900, a trade lift of 378.62x. Of those fills, 468 of 474 (98.7%) fall within 10 seconds of a 5-minute UTC mark, in 237 matched-size round trips that net 0.0 tokens and $2.67 of cash.
3. Tier 2 flags with weaker or non-wash readings: a two-fill block cross between 5968 and the short-lived account 7572, a burst of alternating trades of about one token each by 5487 before a large sale, and a synchronized ten-account fleet (G10).
4. Five organic archetypes that trip single-metric wash rules are documented as false-positive controls.

![Market price, total hourly volume, and Tier 1 share of hourly notional](figures/fig1_market_overview_and_tier1_timeline.png)

## 1. Dataset profile and duplicate rows

| Metric | Value |
|-|-|
| Trade rows | 634,866 |
| Time span | 2026-09-21 00:00:02.652 to 2026-09-27 23:59:10.774 |
| Unique accounts | 10,631 (9,889 takers, 2,838 makers) |
| Direct self-trades (taker equals maker) | 0 |
| Price range (mean) | 8.52 to 10.95 (9.4401) |
| Base / notional volume | 45,303,000 tokens / $429,234,829 |
| Daily notional | $18.89M (Sep 26) to $114.91M (Sep 23) |
| Repeated identical rows | 6,696 extra rows in 3,859 groups |
| Accounts ending the week exactly flat | 4,715 of 10,631 (44.4%); 7.2% of accounts with 300 or more legs |

Zero direct self-trades is consistent with self-trade prevention applied per account.

### Why identical rows are kept

The CSV has no trade or order ids, so a sweeping order that takes several same-size slices from one maker in one millisecond produces identical rows. Removing them would leave 628,170 rows. The case for keeping them does not rely on the flagged groups. Duplicate rows touch 683 accounts outside K10. With the rows kept, 153 of those accounts close the week exactly flat; at the flat rate of untouched accounts in the same leg-count bucket, 156.6 would be expected. With the rows removed, 0 do. The touched accounts look like every other account only when the duplicates are counted as fills, so all primary metrics use the full 634,866 rows.

Tier 1 does not depend on this choice: on the deduplicated tape the screen tests 18,219 pairs and returns the same 46 edges in the same two components (K10 lift 58.54x, pair lift 376.14x), though K10's pooled net position moves from 0.0 to +738.4 tokens.

## 2. Method

Simple heuristics fail here: low individual net inventory flags every market maker, unstratified bilateral volume flags passive makers swept by whales, and volume-weighted lift over-flags small-clip pairs (section 5). The screen instead scores all 18,416 unordered pairs with at least 5 trades under an hourly role-aware, side-aware null that respects self-trade prevention. For every hour h and taker side s, each trade pairs one taker with one distinct maker. The expected trade count between accounts u and v is:

```
E_trades(u, v) = sum_{h, s} [ N_taker(u,h,s) * N_maker(v,h,s) / (N_tot(h,s) - N_maker(u,h,s))
                            + N_taker(v,h,s) * N_maker(u,h,s) / (N_tot(h,s) - N_maker(v,h,s)) ]
```

Notional volumes give the expected volume. Each pair gets its trade lift (observed over expected), reciprocity min(u->v, v->u) / max(u->v, v->u), an upper-tail Poisson p-value and a Benjamini-Hochberg q-value. Fills inside one sweep are not independent, so the p and q values are ranking scores, not calibrated error rates. Tier 1 rests on effect size.

The Tier 1 screen is trade_lift >= 25, reciprocity >= 0.35, obs_trades >= 20 and q < 1e-10. It returns 46 edges in two components: the 45 edges of K10 and the single edge {58, 8240}. Among pairs that pass the reciprocity and trade-count gates, the highest trade lift outside Tier 1 is 11.24x (pair 6233-10021), against 40.32x for the weakest Tier 1 edge. The gap exists only after the gates; without them, pairs where one taker sweeps one maker's ladder within milliseconds also reach high lift (BACKGROUND rows in `findings/flagged_pairs.csv`).

![Role-aware trade lift against reciprocity for pairs with at least 5 trades](figures/fig2_null_model_volcano.png)

### Robustness of the screen

| Variant | K10 aggregate trade lift | K10 weakest edge | {58, 8240} trade lift |
|-|-|-|-|
| Hourly strata, one observation per fill (headline) | 58.52 | 40.32 | 378.62 |
| Hourly strata, one observation per event | 63.87 | 43.03 | 314.37 |
| 5-minute strata, per fill | 31.25 | 23.02 | 65.74 |
| 1-minute strata, per fill | 13.18 | 9.69 | 13.62 |

An event is one (taker, maker, millisecond, side) combination. At event level 14,745 pairs have 5 or more events, and the screen returns the same 46 edges in the same two components.

The headline lifts depend on the hourly bucket. With 5-minute strata the weakest K10 edge (23.02x) falls below the 25x gate; with 1-minute strata it is 9.69x and the pair lift is 13.62x. Finer strata partly condition on the coordination itself (two accounts that trade with each other are active in the same minutes), so the 1-minute figures are a floor. The 1-minute strata absorb co-activity that lasts a minute or longer, so the lift that remains comes from matching at a finer scale. With the same four gates the screen returns 39 edges at 5-minute strata, still in two components of 10 and 2 accounts, and 0 at 1-minute strata. The ranking holds at every width: among pairs passing the reciprocity and trade-count gates, the highest lift outside Tier 1 is 7.86x at 5 minutes (6233-8556) and 5.51x at 1 minute (7375-8168), below the weakest K10 edge at the same width. The weakest Tier 1 edge keeps a log10 p of -26.7 after a Bonferroni correction over every possible pair of the 10,631 accounts.

Gate sensitivity. `findings/gate_sensitivity.csv` reruns the screen with one gate changed at a time. The same 46 edges and no others pass with the lift gate at 15 or 40, the reciprocity gate at 0.1 or 0.2, and the q gate at 1e-5 or 1e-20. Loosening further admits few pairs: a lift gate of 10 admits 1 (6233-10021), a trade-count gate of 10 or 5 admits 1 (1878-3405), and removing the reciprocity gate admits 4, all with reciprocity below 0.1. Tightening drops Tier 1 edges without admitting others: a reciprocity gate of 0.5 keeps 41 and a trade-count gate of 30 keeps 34.

Permutation check. `code/permutation_null.py` shuffles the maker labels among the events of each (1-minute, side) stratum 1,000 times. Every account keeps its taker and maker event counts in every stratum. Self-matches created by a shuffle are removed by swapping makers inside the stratum (about 1,324.8 of 521,788 events per shuffle; no stratum fell back to its observed order), so the sampler is approximately, not exactly, uniform. The statistic for each shuffle is the largest lift reached by any pair with at least 20 events. Its maximum over the shuffles is 3.01x and its median is 1.99x, against 9.53x for the weakest Tier 1 edge at the same unit and strata (1515-4476). No shuffle reaches it (family-wise p <= 0.001), and no Tier 1 edge reaches its observed event count in any shuffle. The check calibrates the tail of this one null and does not by itself single out Tier 1: of the 3,533 observed pairs with at least 20 events, 72 exceed the shuffle maximum, the 46 Tier 1 edges and 26 others led by 7375-8168 at 5.32x. Tier 1 is separated from those 26 by lift rank and the gates above, not by the shuffle.

## 3. Tier 1: strongest wash-trading indicators

### 3.1 K10, a ten-account full mesh

The ten accounts are active from 2026-09-21 00:07:20 to 2026-09-27 23:56:49 and trade with one another on all 45 pairs (edges in `findings/k10_edge_matrix.csv`). Among outside accounts with 3 or more legs against K10, the largest share of own notional traded against K10 is 2.13% (10416, a large passive market maker), so by this measure no eleventh account stands out.

| Account | Gross notional ($) | Internal K10 volume ($) | Internal share | Net base (tokens) | Gross MTM PnL ($) |
|-|-|-|-|-|-|
| 4476 | 956,969 | 680,539 | 71.1% | -5,432.7 | -2,175.4 |
| 10189 | 846,389 | 627,717 | 74.2% | -3,291.4 | -1,072.1 |
| 9812 | 822,082 | 600,864 | 73.1% | +2,623.7 | +1,056.6 |
| 1818 | 753,361 | 492,359 | 65.4% | +3,242.0 | +534.7 |
| 7375 | 726,537 | 483,520 | 66.6% | -2,310.8 | -240.9 |
| 6524 | 715,113 | 476,229 | 66.6% | -5,822.4 | -2,268.2 |
| 6435 | 695,897 | 450,656 | 64.8% | +5,849.2 | +2,048.2 |
| 2935 | 676,247 | 435,484 | 64.4% | +3,131.5 | +1,028.9 |
| 248 | 648,856 | 422,880 | 65.2% | +4,250.9 | +1,051.8 |
| 1515 | 635,423 | 409,708 | 64.5% | -2,240.0 | +117.9 |
| K10 pooled | 7,476,875 | | 67.9% | 0.0 | +81.5 |

Five lines of evidence point to coordinated trading inside K10:

1. Effect size on every edge. Aggregate trade lift is 58.52x (volume lift 57.44x), and each of the 45 edges passes the screen on its own, from 40.32x up to 114.3x (4476-10189).
2. A denser core. Accounts 4476, 9812 and 10189 average 89.0 trades per pair among themselves against 32.3 across the other 42 pairs. The three do not net to zero on their own; only the ten together do, which points to one pool with a busier core rather than two rings.
3. Pooled inventory. Internal trades cancel inside the group, so the pooled position is set only by K10's 6,317 external trades. Individual accounts end between 2,240.0 and 5,849.2 tokens from flat, yet the pooled position stays between -1,471.4 and +883.2 tokens all week and closes at 0.0 (Figure 3B). One flat account is unremarkable: 44.4% of all accounts close at exactly 0.0, though only 7.2% of accounts with 300 or more legs do. What stands out is ten non-flat accounts pooling to zero. In 200,000 Monte Carlo draws of ten accounts from the 242 non-K10 accounts with 300 or more legs and an absolute net position of at least 500 tokens, 0 summed to within 0.1 token of zero (95% upper bound on the hit rate: 1.5e-5).
4. Internal fills of resting orders. Another K10 account fills 93.9% of the maker volume K10 rests on the book, and 30.7% of K10's external taker fills (1,722 of 5,601) share a millisecond with an internal fill, across 1,086 sweeps (internal fill at a better price in 319, the same price in 498, a worse price in 269).
5. Economics. On $7,476,875 of gross volume K10 earned +$81.50 gross, against illustrative fees of $954.64 (2 bps taker, 0 bps maker) to $2,927.33 (5 bps taker, 2 bps maker).

![K10 internal trade matrix and individual versus pooled cumulative inventory](figures/fig3_k10_clique_and_pooled_inventory.png)

### 3.2 Pair {58, 8240}, a two-day clockwork schedule

Accounts 58 and 8240 form a separate bilateral pattern (`findings/pair_58_8240_trades.csv`).

- On/off boundary. On the five days other than Sep 24 and Sep 25, the two accounts never trade with each other, while each keeps an external footprint: 124 trades ($64,905) for 58 and 113 trades ($63,646) for 8240. Bilateral trading starts at 2026-09-24 00:00:04.792 and stops at 2026-09-25 23:20:03.166 (Figure 4A).
- Effect size. The 474 bilateral trades ($78,900) give a trade lift of 378.62x (314.37x as events) and reciprocity of 0.99993. The volume lift rests on a very small expected notional, so trade lift is the better measure.
- Clock schedule and mirror sizes. 468 of 474 fills (98.7%) fall within 10 seconds of a 5-minute UTC mark and all 474 within 12 seconds; offsets run from -11.844 to +11.296 seconds, median 0.06 seconds (Figure 4B). The trades form 237 matched-size round trips of 16.0 to 19.6 tokens, netting 0.0 tokens and $2.67 of cash.
- Each account also ends the week at 0.0 net base, which given the 44.4% base rate is weak evidence on its own.

![Pair 58 and 8240 daily campaign and 5-minute clock offsets](figures/fig4_pair_58_8240_clockwork.png)

## 4. Tier 2: weaker or non-wash anomalies for review

These carry lower certainty or a different mechanism (`findings/flagged_clusters.csv`, `findings/flagged_accounts.csv`).

### 4.1 Two-fill block cross between 5968 and 7572

This pair was found by inspecting the largest prints, not by the screen. Account 7572 traded only from 2026-09-22 12:50:07 to 13:04:16, 14 minutes in the whole week. It sold 100,000.0 tokens and bought 100,086.4 (net +86.4). Two fills against taker 5968 make up 70.9% of 7572's volume ($1,360,242): at 12:52:01.713, 5968 bought 42,672.9 tokens from 7572 at 9.6000, and at 13:04:16.795 it sold 99,122.2 tokens back to 7572 at 9.5900 (role-aware hourly volume lift 7.81x).

Why this is Tier 2: 7572's resting liquidity was public. In the second before the 9.6000 fill, 28 other takers hit it at the same price for 5,615.7 tokens; before the 9.5900 fill, 2 did so for 626.1 tokens. 5968's second order swept past 7572's level down to 9.5871, and 5968 is a large active taker ($7.79M gross, 603 counterparties). Trade data supports either a pre-arranged cross or a large taker scalping a public wall.

### 4.2 Single-account churn before a sale (5487, plus 595)

The churn rule counts a flip when a taker fill follows the same account's previous taker fill with the same size, the opposite side and a gap of 5 seconds or less. Ranked by flip count, 5487 is largest under this rule with 556 flips over the week, followed by 595 with 39; no other account has more than 15.

On 2026-09-22 from 22:18:04.934 to 22:52:19.720 (34.2 minutes), 5487 made 610 taker fills of about one token each, 605 of them from 22:39:39.581, including 549 flips (median gap 0.74 seconds) against 72 makers, for a net cash flow of -$4.57 before fees. After 22:52:20, a split time fixed by inspection, it sold 2,962.0 tokens until 22:54:25.117, then 2,406.0 more from 2026-09-23 00:14:34.557 to 00:18:24.591, or 5,368.0 tokens ($55,767) at prices from 10.2540 to 10.4930 (Figure 5A). A few one-token alternations continue past the split, and in all 5487 bought 6 times after it (167.0 tokens), with a last trade at 2026-09-24 12:25:39.389.

This is not bilateral trading. It is a non-wash flag: possible tape painting or momentum baiting ahead of a sale, against the benign reading of an automated probe or misconfigured scalper. Account 595 is much smaller (1.3-token flips; busiest on 2026-09-22 with 49 trades over 5.2 minutes, $589.96; 83 trades and $1,125.70 gross over the week) and is logged as low priority.

### 4.3 Synchronized fleet with incidental crossing (G10)

Same-millisecond co-taker clustering (pairs sharing at least 200 milliseconds of taker activity, then an 8-core) isolates ten accounts: 1126, 1312, 2335, 3192, 4823, 8635, 8665, 9260, 10407 and 10503, active from 2026-09-21 15:23:43.985 to 2026-09-24 13:09:02.541, each with $143k to $205k gross. All 45 pairs cross 5 or more times: 864 internal trades ($60,685), trade lift 4.23x, volume lift 18.46x.

Three diagnostics separate G10 from K10 (Figure 5B):

1. Same-direction co-firing: 99.38% of their same-millisecond co-firings (11,460 of 11,531) are on the same side.
2. Low internal share: 6.63% of G10's two-sided gross volume is internal, against 67.9% for K10.
3. Directional inventory: all ten accounts meeting the 200 ms rule end net short, from -143.6 to -725.2 tokens each and -4,375.5 combined.

This is consistent with one operator running a copy-trading or grid bot across accounts that hit the same triggers and sometimes fill a sibling's resting order because self-trade prevention works per account. It warrants review for unintentional cross-account matching, not classification as a wash ring. The cohort boundary is soft: at a looser cut of 100 shared milliseconds the same rule returns a 19-account component (the eight Clone-8 accounts, 6233 and ten others) and a 12-account component (G10 plus 4197 and 8459). That cut merges unrelated cohorts, so the 200 ms cut is kept; the accounts it adds were not analysed further.

![Account 5487 churn-to-sale timeline and Clone-8, G10 and K10 comparison](figures/fig5_tier2_anomalies_5487_and_g10.png)

## 5. False-positive controls

Five cohorts trip single-metric wash rules yet look like ordinary trading (`findings/false_positive_controls.csv`).

| Control archetype | Representative accounts | Naive rule triggered | Why it is likely benign |
|-|-|-|-|
| Large market makers | 6233, 5914, 10416, 6994 | $20M to $105M volume; inventory ratio 0.20% to 1.80%; reciprocity 54% to 69% | 2,591 to 5,920 counterparties (HHI 0.005 to 0.009); they rarely cross each other (6233-5914 trade lift 0.41, 6233-10416 0.68); positive spread PnL (+$1.5k to +$138.1k) |
| Sharded passive market maker (Clone-8) | 273, 951, 1424, 1698, 5688, 6155, 6176, 8826 | Eight near-identical accounts ($3.88M to $3.96M each, $31.3M combined, mean hourly cosine 0.9945, net inventory 0.00% to 0.22%) | 92.9% passive across about 3,210 counterparties each; internal crossing is 403 trades ($82.6k, 0.53% of two-sided group volume, trade lift 0.21x) |
| Clockwork one-way TWAPs | 1357, 9719, 4425, 3456, 7125, 2078 | Market-wide trade spikes at seconds :11 and :41 (14,031 and 13,586 trades, +34.0% and +29.8% against an average of 10,469.8 for other seconds) | Inventory ratio 0.999 to 1.000 (1357 bought 5,416 times against 2 sells); the listed accounts' 7,211 taker fills at those two seconds are 108% of the excess (Figure 6A) |
| Whale sweeps and fixed clips | 7936 against 544, 9543, 679; 3234 | $2.25M bilateral (544-7936), reciprocity 0.86 to 0.94; a 481.9-token clip repeated 2,159 times (3234) | the median 544-7936 fill is part of a same-millisecond sweep of 84 fills across many makers, reaching 7936's deep walls; 3234's clip filled 501 distinct takers |
| Small-clip volume-lift bias | 10340, 5478, 8186, 1131 | Hourly volume lift of 38.2x (8186-10340) and 55.7x (1131-10340), reciprocity 0.79 to 0.89 | Whale trades dilute dollar denominators for small clips (median fill $45.9 to $46.6); role-aware trade lift is 5.3x to 7.1x (Figure 6B); 10340 is 99.9% passive with 1,628 counterparties; 8186 is the taker in 936 of the 937 trades of pair 8186-10340 |

Clone-8 is purely passive through Sep 24 (0 taker fills from Sep 21 to Sep 24) and also takes liquidity from 2026-09-25 08:41:46.615 on (8,931 taker fills, $2.22M), yet still crosses itself below chance.

![TWAP explanation of the :11 and :41 spike, and volume lift against trade lift for small-clip pairs](figures/fig6_false_positive_controls.png)

## 6. Strength of evidence, alternatives and limitations

### Evidence and alternative explanations

Tier 1. Both patterns are strong on the data available: effect size at fill and event level on all 45 K10 edges, K10 filling most of its own resting orders, ten non-flat inventories pooling to 0.0, and for {58, 8240} a two-day run on a 5-minute clock with matched-size reversals. Both are hard to explain without common control. Possible motives include fee-rebate or volume-tier farming, a contracted market maker padding volume targets across sub-accounts, and trading-competition farming (which would fit {58, 8240}). If the accounts share a beneficial owner the volume would not be bona fide in any of these cases, but trade data alone cannot show common ownership.

Tier 2. Each reading needs exchange-internal data to resolve.

### Limitations

1. No identity, funding, order-book, cancellation or fee data. Beneficial ownership cannot be checked, spoofing can only be inferred from fills, and the K10 fee figures are illustrative.
2. Seven days without opening balances, so PnL is reliable only for accounts that start and end flat.
3. No exchange trade ids. Identical rows are judged real through the flat-rate comparison in section 1.
4. Bucket dependence. The lifts shrink at 5-minute and 1-minute strata, and the weakest K10 edge drops below the 25x gate at 5 minutes. An hourly null alone cannot separate coordinated trading from accounts that are merely active in the same few minutes.
5. Uncalibrated scores. Poisson p and BH q values rank pairs but do not control error rates. The permutation check calibrates one null only (event level, 1-minute strata).
6. Choices made by inspection. The control cohorts and the pair {5968, 7572} were chosen by inspection during exploration and then fixed in the code. The churn rule and the 200 ms co-fire cut are single choices.
7. Detection floor. A ring with fewer than 20 trades on each edge would not be flagged.

### Recommended compliance next steps

1. Run KYC, IP, API-key and funding linkage checks on the K10 accounts and on 58 and 8240, and check enrolment in rebate tiers, liquidity programs or a promotion covering Sep 24 and Sep 25.
2. Pull order-lifecycle logs for K10, to test whether resting orders were placed shortly before a sibling took them, and for 5487 around its churn phase.
3. Check beneficial-owner links for 5968 and 7572 and for G10; if G10 shares common control, apply self-trade prevention at the owner level.
