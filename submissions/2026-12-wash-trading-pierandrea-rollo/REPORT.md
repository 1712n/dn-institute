# Potential wash trading: investigation report

By Pierandrea Rollo. Analysis completed on 27 December 2026 for [challenge #1236](https://github.com/1712n/dn-institute/issues/1236).

## Executive summary

The data contains evidence that warrants a possible wash-trading investigation, but it does not establish manipulation. Two cases take priority: ten accounts repeatedly trading within a tightly connected group, and accounts 58 and 8240 repeatedly reversing equal quantities about five minutes apart.

The behavioral patterns are well supported by the execution records. Their cause is less certain. Common ownership, intent and actual account balances are unknown. Legitimate trading programs remain plausible, and source-data ambiguities materially weaken attribution in the two-account case. No volume is classified as confirmed wash trading.

Group names such as G02 are references assigned by this analysis. They are not names supplied in the dataset and do not imply common ownership.

The ten-account group is referenced as G02 below. Additional checks identify opposite-direction trading close together in time between 3044 and 10228, despite no direct trades, and regular alternating activity by 5487. These are separate leads, not additional confirmed wash-trading cases.

| Accounts | Main evidence | Assessment |
| --- | --- | --- |
| G02: 248, 1515, 1818, 2935, 4476, 6435, 6524, 7375, 9812, 10189 | 1,623 internal trades, 67.86% of member base turnover internal, small internal individual net flows and chronological quantity-compatible cycles | Priority review of recurring coordinated circulation. Legitimate related desks and similar algorithms remain alternatives. |
| 58, 8240 | 474 direct trades; 237 disjoint exact reversal pairs; median reversal delay 300.04 seconds | Validate source provenance first. Every trade has an outside feed witness. |
| 3044, 10228 | 60 indirect opposite-side matches, near-equal quantities, median delay 2.5225 seconds | Coordination lead. Hedging and feed construction remain plausible. |
| 5487 | Two episodes of 178 and 430 execution bundles with 100% side alternation | Possible automation, insufficient on its own to establish wash trading. |
| 1997 | 202 fills at one timestamp; only 11 distinct original row configurations | Data-quality review before chronological classification. |

G02 and 58-8240 internal trades total 2,618,878.68693 quote units, 0.6101% of market notional. This is the scope of two priority relationships, **not manipulated volume**. Results from overlapping matching methods or windows must not be added together.

## Dataset and integrity

The supplied data covers one pair over 21-27 September 2026: 634,866 executions, 10,631 account IDs and 109,283 unordered account pairs. Each execution counted once gives 45,302,999.9 base units and 429,234,828.53669 quote units. There are no invalid rows under normalization checks and no equal maker/taker IDs. This does not exclude different IDs belonging to one owner.

Assets, venue and timezone are unspecified. Quote units must not be called USD or USDT. Timestamps are used without timezone conversion. Row references include the CSV header as row 1; they are not exchange execution IDs. Added timestamp zeros do not imply greater measurement precision.

Source SHA256: `4de240c561fbc8c87d929693bb0c2d849a7a4dc10607b1103d2ba1c05d2f4414`.

Quantities are exactly representable in tenths and prices in ten-thousandths. Scaled integers preserve quantity, allocation and notional precision; statistical summaries use floating point. All original rows are retained. The 6,696 identical occurrences beyond the first are examined separately: without execution IDs, deduplication cannot be assumed correct.

## Method

All accounts and pairs are profiled for roles, net buying/selling, concentration, timing and reciprocal matching. A weekly zero net alone is common: 522 of 1,949 accounts with at least 30 fills, and 4,715 accounts overall, have exactly zero base bought minus sold.

The exploratory reciprocal graph retains pairs with at least 10 executions, directional imbalance at most 20%, and pair base turnover at least 3% of each account's gross base turnover. Its 47 edges form six disjoint candidate components, G01-G06, containing 34 accounts. These are candidate groups, not established entities. Separate concentration and fast-reversal screens produce 12 bilateral leads. Thresholds were explored on this dataset, not calibrated on fraud labels.

Capacity-constrained FIFO matching consumes opposite-direction quantities within 1, 10, 60, 300, 3,600 and 86,400 seconds. Its share counts both matched legs over pair base volume. Chronological seller-to-buyer triangles consume residual quantities on all three legs, with strictly increasing times and 60/300/3,600-second limits. No quantity is reused within a scenario. The triangle algorithm is greedy, order-dependent and not exhaustive; it does not maximize total cycle volume or cover longer paths. Compatible allocations do not trace the same fungible assets.

The main conditional reference preserves account maker/taker counts within five-minute window x taker side x quantity decade. Expected group internal fills are `sum_s(maker_G,s * taker_G,s / total_s)`. There are 999 fixed-seed hypergeometric draws. The model permits hypothetical self-matches and omits order limits, prices, queue priority, simultaneous availability and parent-order fragmentation. Observed/expected ratios are model contrasts, not probabilities of fraud. They do not calibrate the full initial group-selection process.

Additional checks include direction shuffles within day x exact quantity x maker; approximate disjoint matched peers; all-counterparty position paths; deduplication; tied versus strict chronology; 1/5/60-minute reference windows; and 27 graph settings. Some shuffles are immobile and some peer sets are too small for inference. The [extended report](docs/extended-analysis.en.md) explains the separate global indirect-flow screen and its temporal references.

![Observed internal executions and the conditional reference](outputs/investigation/figures/01-group-reference.svg)

## G02: recurring internal circulation

The ten accounts trade internally on all seven days: 1,623 executions, 268,427.3 base and 2,539,978.38946 quote. All 45 member pairs trade. Internal volume is 67.86% of member gross base turnover, approximately 64.3-74.1% individually.

Individual internal net residuals range in absolute value from 1.5 to 249.9 base, each below 0.5% of individual internal gross turnover. Their absolute sum is 0.1869% of combined internal account-leg turnover. This differs from the group internal net, which is mechanically zero.

The five-minute reference expects 192.03 fills against 1,623 observed, 8.45x; its 99th percentile is 218. At one minute the ratio falls to 3.95x. Deduplication leaves the internal count unchanged. Five-minute chronological triangles allocate 11.71% of internal base; one-hour triangles allocate 44.78%. These are algorithm-specific compatible quantities, not confirmed wash volume.

Example, 27 September:

| Source row | Time | Seller -> buyer | Base | Price |
| --- | --- | --- | ---: | ---: |
| 603811 | 07:13:39.816 | 6524 -> 10189 | 586.9 | 10.026 |
| 603831 | 07:13:49.086 | 10189 -> 9812 | 596.9 | 10.014 |
| 603840 | 07:13:50.067 | 9812 -> 6524 | 571.4 | 10.014 |

The allocation is 571.4 base per leg within 10.251 seconds. Original fill sizes differ and prices change; absence of risk is not established.

All ten accounts remain together across 27 graph settings. Discovery on the first three days recovers the same group, with 1,046 internal fills followed by 577 in the last four days. This is recurrence, not an untouched holdout: exploration already used the full week.

![G02 directed trading quantities and net flow with all counterparties](outputs/investigation/figures/03-group-network-and-balances.svg)

Contrary evidence matters: all-counterparty individual net/gross ratios are about 3-8%, and position excursions reach thousands of base units. Members are not individually flat. Similar independent strategies, legitimate related desks and matching microstructure remain alternatives. Post-review external-only flow offset adds corroboration, but the exact pooled weekly zero becomes +738.4 base after deduplicating repeated external occurrences.

## 58-8240: periodic reversals

The pair trades from 24 September 00:00:04.792 to 25 September 23:20:03.166, with 474 distinct timestamps, 8,461.2 base and 78,900.29747 quote. Each buys 4,230.6 base from the other; direct turnover is about 48.3-48.5% of each account's gross base turnover.

468 of 474 trades fall within ten seconds of a five-minute boundary. Median intertrade gap is 300.865 seconds; circular phase concentration is 0.9967. The period was selected after exploration. FIFO matching is zero at 60 seconds, 56.63% at five minutes and 100% at one hour. A post-review check finds 237 consecutive disjoint exact-quantity reversal pairs, median delay 300.04 seconds.

The group reference ratio is 27.90x at five minutes, dropping to 6.04x at one minute. A distinct-pair reference instead gives 30.54x: these use different definitions. Direction shuffles have 97 movable cells covering 415 fills; five-minute matching reaches a maximum of 49.46%, below observed 56.63%, across 999 draws. This is not 99.9% confidence of fraud. Only one approximate matched peer is available.

Both accounts interact with other counterparties. Maximum absolute relative position excursions are 1,648.3 and 1,015.2 base. Scheduled rebalancing or shared execution settings remain plausible; fees and incentives are unavailable. All 474 direct fills have an outside witness matching timestamp, price and taker side with different maker and taker, but none matches quantity. This is not exact duplication. Source transformations and correlated processes must be investigated before attributing conduct. External-flow offset adds no exceptional evidence.

![Pair periodicity and all-counterparty relative position paths](outputs/investigation/figures/02-periodic-pair.svg)

## 1997 and negative controls

All 202 fills of 1997 occur at 25 September 22:20:10.524 with four counterparties. Buying and selling each total 1,432 base, but keeping one of 11 distinct original rows changes this to 56 bought and 71.6 sold. Without sequence and execution IDs, simultaneous net zero does not prove a causal round trip or zero intratimestamp risk.

G01 provides a volume contrast: 5,062 internal trades against 5,040.94 expected, about 1.00x, despite more than 16 million quote of internal activity. Five-minute triangles allocate only 0.085%. This does not certify legitimacy, but volume alone does not support escalation. G03/G06 and eight rapid-reciprocity leads remain documented without automatic suspicious labels; fragmented orders and short-term trading are plausible.

## Limitations and follow-up

Missing data includes beneficial ownership, funding, withdrawals, orders, cancellations, book states, event sequences, fees/rebates, initial inventory and other markets. One week and no ground truth cannot support calibrated precision, recall or real false-positive rates. References are not book simulators. Execution-only analysis cannot adequately investigate spoofing or layering.

Obtain ownership/order context for G02; feed logs for 58-8240 and 3044-10228; strategy and counterparty links for 5487; and duplicate/sequence semantics for 1997. Do not automatically block or label accounts from these screens.

## Reproduction, verification and attribution

See the [English execution instructions](docs/README.en.md). Initial verification reconciles 2,299 source rows, 747 bilateral allocations and 1,056 triangular allocations across separate scenarios, including directions, chronology, price and capacity. Extended verification covers 311,376 bundles and 2,733 matched bundle pairs. PASS validates these computations, not misconduct or model assumptions.

Method sources include [provenance checks](https://github.com/1712n/dn-institute/pull/1241), [feed validation](https://github.com/1712n/dn-institute/pull/1246), [following direction](https://github.com/1712n/dn-institute/pull/1244), [multi-view screening](https://github.com/1712n/dn-institute/pull/1251) and [pooled accounting](https://github.com/1712n/dn-institute/pull/1252). No source code from those submissions was copied or run. Prior analysis stages remain preserved in the research archive. These citations document methodological influence, not a competitive ranking or a claim of original discovery.
