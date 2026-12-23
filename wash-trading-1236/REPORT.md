# When do the trades disappear?

**Wash trading surveillance | 21–27 September 2026 | Single anonymous market**

## 1. Executive summary

**Verify the feed first.** Accounts **58 and 8240** made 237 consecutive equal-size round trips. All 474 legs coincide with unrelated executions at the same timestamp, price and taker side. The pair appeared at 193 of 201 busy five-minute marks and at none of 22 marks without nearby outside activity. This is strong evidence of a systematic process. A constructed or transformed feed could produce the same signature as coordinated execution.

**Review a separate ten-account network for shared control.** Its members made 29 time-ordered three-account loops within five minutes. A comparison preserving local trading direction produced 16.94 on average. None of the 29 loops conserved the exact quantity. The network merits review even if the pair proves to be a data artifact.

| Review scope | Executions | Base | Quote | Share of base |
|---|---:|---:|---:|---:|
| 58 and 8240 together | 474 | 8,461.2 | 78,900.30 | 0.0187% |
| Within ten accounts | 1,623 | 268,427.3 | 2,539,978.39 | 0.5925% |
| Distinct union | 2,097 | 276,888.5 | 2,618,878.69 | 0.6112% |

These are volumes selected for review. The fraction attributable to wash trading remains unknown. No buyer ID equaled its seller ID. [Reconciled totals](findings/investigation_summary.csv)

## 2. Investigation objective

Test whether repeated matches can be explained by high activity alone, whether a purported trading schedule depends on outside prints, and whether concentrated trading actually closes directed loops unusually often. The decision is which records to request first. Common beneficial ownership and deceptive intent require independent evidence.

## 3. Dataset overview

The [source profile](findings/profile.csv) covers 634,866 executions from 00:00:02.652 on 21 September through 23:59:10.774 on 27 September. The tape contains 10,631 distinct IDs, 109,283 unordered pairs and 261,901 distinct timestamps. It totals **45,302,999.9 base** and **429,234,828.53669 quote**. Neither currency is identified.

| Source column | Parsed type | Meaning and validation |
|---|---|---|
| time_exchange | Naive datetime | Exchange time, nondecreasing. Time zone unspecified |
| price | Positive decimal | Quote per base, representable in 0.0001 units |
| base_amount | Positive decimal | Quantity, representable in tenths of base |
| taker_side | Category | BUY on 304,691 rows and SELL on 330,175 |
| user_taker_id | Integer ID | Aggressor, 9,889 distinct |
| user_maker_id | Integer ID | Passive party, 2,838 distinct |

BUY makes the taker the buyer. SELL makes the maker the buyer. Both roles are assumed to use one account namespace. Use one row per market execution and two legs for account aggregates. Prices span 8.52–10.95 with median 9.3034. Size spans 0.1–99,122.2 with median 18.0. There are 15,553 prices and 11,038 sizes.

## 4. Data quality assessment

No missing cells, invalid sides, off-grid prices or quantities, negative IDs or time reversals were found. ID zero was retained. All [6,696 excess identical rows](findings/investigation_summary.csv) together represent 339,157.2 base. Equal fills can share a timestamp. Without order and execution keys, dropping them risks deleting real trades. Keeping only the first copy leaves 44,963,842.7 base and the same baseline account set. No reviewed row is an excess copy.

The longest silence runs from 14:14:57.950 to 16:57:29.104 on 22 September. It could reflect missing data, a venue interruption or inactivity. Avoid inferring trading intensity during that interval. No missing prices were interpolated. Source line numbers identify records only in the original ordering.

## 5. Investigative methodology

Compute signed inventory in integer tenths and quote turnover in hundred-thousandths. For each pair, calculate **mutual dependence** as the smaller of the two shares of account turnover executed together. **Balance** is one minus absolute bilateral net divided by bilateral gross. A one-way pair scores zero.

Screen at 20 distinct timestamps, 5% mutual dependence and 0.50 balance. This requires at least ten potential two-leg blocks, meaningful exposure for both parties and at least one quarter of volume in each direction. It limits incidental matches with large intermediaries. These are exploratory review parameters. Section 9 varies them.

From these edges, retain pairs in a triangle or with every successive non-overlapping block of two rows reversing the same size at a later time. Start at the first bilateral trade without optimizing the phase. The triangle vertices form one connected set of ten. Expand to all trades among those ten for inventory analysis, including two links outside the initial screen. The [46-pair table](findings/suspicious_account_pairs.csv) distinguishes seeds from expanded links.

## 6. Key findings

### The five-minute schedule depends on market activity

From 24 September 00:00:04.792 through 25 September 23:20:03.166, the pair occupied 474 different marks out of 576. Median absolute distance from a mark was 2.065 seconds and maximum distance was 11.844 seconds. Of all pairs reaching 20 timestamps, this was the only one with complete equal-size reversal coverage. It used 37 sizes and 454 prices.

Remove every trade touching either ID. Count remaining distinct timestamps within 12 seconds on either side of each mark. The window rounds up the observed maximum deviation. The more informative comparison is **17/40** marks occupied with one outside timestamp versus **193/201** with at least ten. This gradient is consistent with sampling an active tape or trading only when liquidity is available. The exact outside matches make a feed audit especially important.

![Pair presence by independent timestamp count](figures/clock.png)

### The network nearly clears its own inventory

All 45 possible links traded, each 26–110 times. Internal volume accounts for 64.30–74.10% of each member’s gross. Yet the largest absolute internal net was only 249.9 base. Members also traded 254,241.4 base in 6,317 executions against outsiders. Only one internal execution shared time, price and taker side with a different taker. The pair’s coincidence signature does not generalize to this network.

![Full-week bilateral turnover shares for the ten accounts](figures/network.png)

### The largest volume spike had a wide price range

The busiest hour by base began at 12:00 on 22 September. It carried 2,093,694.5 base across 20,141 rows against a median occupied hour of 167,275.8. Its high-to-low range was 1,236.3 basis points. Only 6,022.4 base entered the review set. Among 1,942 occupied five-minute bars and 167 occupied hours, no bar combined top-percentile volume with a range at or below its horizon’s median. This narrow test leaves room for manipulation during volatile markets.

![Hourly last price and base volume with missing hour marked](figures/market.png)

## 7. Account-level investigation

[Account metrics](findings/account_metrics.csv) cover the full population. [Review accounts](findings/suspicious_accounts.csv) show the restricted flows alongside total trading.

| ID | Weekly gross | Weekly net | Internal net | Score |
|---|---:|---:|---:|---:|
| 8240 | 17,459.8 | 0 | 0 | 79.38 |
| 58 | 17,528.0 | 0 | 0 | 79.31 |
| 10189 | 89,604.8 | −3,291.4 | −21.7 | 49.63 |
| 9812 | 86,768.3 | +2,623.7 | −127.8 | 49.17 |
| 4476 | 101,286.7 | −5,432.7 | −3.5 | 48.40 |
| 6524 | 76,029.2 | −5,822.4 | +248.7 | 46.46 |
| 7375 | 76,699.0 | −2,310.8 | +249.9 | 46.44 |
| 248 | 68,269.3 | +4,250.9 | −1.5 | 46.11 |
| 1818 | 79,350.6 | +3,242.0 | −78.5 | 46.03 |
| 6435 | 73,868.6 | +5,849.2 | −62.4 | 45.90 |
| 1515 | 67,669.8 | −2,240.0 | +3.1 | 45.82 |
| 2935 | 71,549.7 | +3,131.5 | −206.3 | 45.63 |

Score = **40 × reviewed share of gross + 20 × internal balance + 40 × fraction of reviewed legs in exact reversing blocks**. Internal balance uses the account’s net across all selected links. Undefined components receive zero. Exposure and repeated quantity matching receive equal priority. Balance receives half that weight because 4,715 accounts finished flat. Frequency, repetition and network membership already affect selection. Adding them again would reward overlapping evidence.

High starts at 70, which requires exact reversal evidence since the other terms total at most 60. Medium starts at 35, reached by a fully balanced account with 37.5% exposure even without exact reversals. Lower scores are Low. This yields 2 High, 10 Medium and 10,619 Low. Moving both cutoffs by five points in either direction changes no classifications. These are triage choices. Unselected accounts receive zero by design and remain unassessed for other abuses.

For comparison, 6233 turned over 11,111,454.6 base across 62,884 trades with net +195,023.4. Its 2,791 counterparties and largest share of 2.89% suggest broad intermediation. The most frequent [identical pair, price and size](findings/repeated_terms.csv) involved 3172 and 5861 at 10.4260 for 4.7 base across 103 timestamps. A fixed-size algorithm can generate this. Size 1.2 alone appears 17,840 times market-wide.

## 8. Transaction-level investigation

In the [ledger](findings/suspicious_transactions.csv), file line 396323 shows 8240 buying 19.1 from 58 at 9.2404. On line 396743 it sells 19.1 back at 9.2900. Outside lines 396322 and 396744 independently match the respective time, price and taker side. Prices differ between legs in all 237 blocks. Both accounts take liquidity, 58 on 258 rows and 8240 on 216. They face price risk between executions. The 311 outside executions involving one of the two are excluded from bilateral volume.

For the network, [lines 24048, 24052 and 24282](findings/loop_detail.csv) show 4476 selling 104.7 to 248, then 248 selling 108.2 to 10189, then 10189 selling 113.6 back to 4476 within 87.881 seconds. The direction closes while the amounts differ. Across the 29 five-minute loops, the median smallest-to-largest size ratio is 92.41%, with a maximum of 98.22%. Overlapping loops are never summed as additional volume.

## 9. Statistical validation

**Size matching.** Preserve times, account direction and the observed quantity mix in each hour. Shuffle absolute sizes within each hour. Across 999 [draws](findings/randomization.csv), the mean was 26.09 exact reversing blocks and the maximum was 42 against 237 observed. The one-sided add-one tail estimate is 0.001. This rejects exchangeable sizing under this comparison. A programmed inventory reset would also reject it.

**Missed marks.** Independently rotate the twelve binary occupancy indicators within each hour by a random offset. This preserves hourly counts and cyclic runs. Observed occupancy of empty ±12-second marks was zero against 13.91 on average, minimum six in 999 rotations. Lower-tail estimate 0.001. The zero partly follows from how the window was chosen and the shared timestamps. At ±10 and ±15 seconds, occupancy was 0/33 and 0/19. At ±5 seconds it was 35/88. The claim depends on timing tolerance. [Slot data](findings/clock_slots.csv)

**Ordered cycles.** Scan overlapping triples consecutive in the internal tape with strictly increasing times and seller-to-buyer sequence A→B→C→A. External trades may intervene. Keep timestamps fixed. Reassign entire directed trades within [hours](findings/cycles.csv), then within [15-minute intervals and taker side](findings/cycles_local.csv). Each test uses 499 draws. Both preserve participant counts and pair frequencies inside their strata.

| Maximum span | Observed | Hourly mean | Local mean | Local upper-tail estimate |
|---|---:|---:|---:|---:|
| 60 seconds | 9 | 2.67 | 4.79 | 0.020 |
| 300 seconds | 29 | 6.86 | 16.94 | 0.002 |
| 900 seconds | 56 | 11.61 | 32.26 | 0.002 |

Local conditioning explains much of the excess. At five minutes the local maximum was 27. Neither comparison preserves queue priority, reaction to earlier fills or inventory feedback. Tail estimates count equally or more extreme draws plus one, divided by draws plus one. All tests are exploratory, selected after inspection, without family-wide correction or independent validation. They cannot estimate the probability of wrongdoing.

**Selection sensitivity.** [Varying the screen](findings/sensitivity.csv) to 4% or 6% dependence, 10 or 30 timestamps, or 0.75 balance retained the ten IDs and lead pair. At 10% only 4476, 9812 and 10189 remained in triangles. That smaller core is the most robust starting point. Removing excess duplicate rows gave the same membership at each setting.

## 10. Alternative explanations and false positives

- **Pair.** Scheduled arbitrage, inventory resets and synchronized execution can explain timing and sizing. Exchange batching can explain tied prints. Repeatedly selecting the same opposing ID across changing prices is harder to explain without routing information. Replayed, injected or anonymized executions could create the whole pattern.
- **Network.** Shared market-making software, liquidity incentives, related desks and algorithmic hedging can produce rapid loops. A genuine market maker may offset an incoming trade almost immediately. External inventory changes and unequal quantities argue against treating all internal volume as fictitious.
- **Market.** High-frequency order splitting, tick sizes and repricing during volatility can explain repeated amounts and busy intervals. Missing data could affect both rankings and observed net positions.

## 11. Data limitations

One week, one market, no order lifecycle, fee schedule, balances, external venues, ownership links or source documentation. A zero net measures only the change from these executions. Neither a starting position nor realized profit follows from it. The loop test misses longer chains and nonconsecutive routing. The pair screen misses one-sided schemes and dispersed accounts.

## 12. Conclusions

Evidence for systematic bilateral reversals is strong. Evidence for unusually ordered network flows persists under stricter controls. Attribution to common control remains unresolved in both cases. The data support targeted inquiries and do not establish intentional wash trading.

## 13. Recommendations for further investigation

1. Obtain native match IDs, sequence numbers, timestamp precision, extraction logic and any simulation or masking rules. Reconcile all 474 outside matches and the 22 September gap before escalating.
2. Request order placement, amendment, cancellation and queue records around the first bilateral block and fastest loops. Check whether participants could select one another and whether self-match prevention applied.
3. Start ownership and funding checks with 58, 8240 and the three robust network members. Compare authorized account links, liquidity agreements, fees, rebates and hedges across venues. Expand only where independent evidence supports linkage.
4. Freeze the criteria and repeat on unseen weeks with similar liquidity. Compare against known market makers before using the score operationally.

## 14. Reproduction instructions

Follow the [README](README.md) for input placement, versions, output definitions and related analyses. Run `python -m src.main` and then `python -m unittest discover -s tests -v`. Draw zero in each simulation file is the observation. The tests independently reconcile source quantities and quote value using decimal arithmetic.
