# Repeated bilateral reversals in a week of trading

## 1. Executive Summary

Accounts 58 and 8240 warrant a review of their order histories. During September 24 and 25, 2026, they traded with each other 474 times. Reading their executions in order, two at a time, every second execution reversed the first for exactly the same base quantity. The median time between the two legs was 300.040 seconds. Neither account showed comparable alignment with five-minute boundaries when trading with other counterparties.

The strongest observation is how much of their bilateral activity follows this pattern. A market-wide matching rule covered 466 of their 474 events within 15 minutes. Their coverage of 98.31% ranked first among 5,287 active two-way pairs. The next pair reached 66.67% on just 12 events. Both accounts also routed nearly half their weekly base volume through each other.

All executions between these accounts together represented 0.01868% of recorded weekly base volume. That is the share associated with the pair. The amount, if any, attributable to artificial trading is unknown.

Repeated reversals could serve a volume target, but they could also reflect automated execution or risk management. The data cannot establish beneficial ownership, intent or even whether the traders could select their counterparty. I would prioritize this pair for follow-up and withhold a finding of wash trading.

## 2. Data and Methodology

For this review, wash trading means arranging trades to create the appearance of market activity without a genuine change in beneficial ownership or meaningful transfer of market risk. Execution records can reveal repeated reversals and balanced flows. These indicators alone cannot establish common control or intent.

### What the records establish

The [challenge dataset](https://github.com/1712n/dn-institute/issues/1236) covers a single trading pair from September 21 through 27. I counted 634,866 executions involving 10,631 account IDs. No row had the same ID on both sides. Different IDs can still be controlled by the same party. The file does not identify the assets, venue or time zone, so all times follow the file and all amounts use base or quote units.

A row records an execution. A single order may fill against several resting orders. I kept all rows in the primary analysis because the six available fields contain no unique execution identifier. There were 6,696 additional copies of otherwise identical rows. Removing them is a sensitivity check. I also marked 17 gaps longer than five minutes between successive records across the market. A gap could reflect missing observations or a quiet market. I did not join reversals across those boundaries.

### Two ways to screen a pair

I identified the buyer from the taker side and grouped trading partners without regard to which ID was the taker. For each pair, let V1 and V2 denote base volume moving in opposite directions. Volume reciprocity equals 2 x min(V1, V2) / (V1 + V2). A one-way flow scores zero and equal flows score one. Each account's partner share is the pair's total volume divided by that account's gross volume across all partners. Both purchases and sales enter that denominator.

My initial exploratory screen required at least 20 executions, reciprocity of at least 0.90 and a partner share of at least 0.30 for each account. These thresholds express an interest in repeated, balanced trading that matters to both parties. I chose them while exploring this sample. They are neither calibrated decision limits nor a definition of manipulation.

I then asked how often a comparable reversal occurred in other pairs, including those that missed the initial screen. I combined rows with identical timestamps, taker IDs, maker IDs and taker sides into a pair event. This gave 521,788 events. The grouping can combine distinct orders and cannot recover order identities.

For this comparison I required trading in both directions, at least 10 events and at least eight usable transitions. A transition joins consecutive distinct timestamps for the pair within one observation segment. If a timestamp contains both directions, I exclude transitions touching it and omit those events from matching, while retaining them in the denominator. This avoids inferring an order for simultaneous opposing fills.

### Matching rule

When both directions occur at the same timestamp, I discard all pending candidates for that pair and resume matching at the next distinct timestamp. No match can span this boundary.

Within each pair and segment, I closed a match at the first event with an earlier opposite event at most 15 minutes away. The difference in size could be at most 1% of the larger quantity. After a match, the next interval had to start strictly after the closing timestamp. This prevents reuse and overlapping intervals. Coverage is twice the number of matches divided by the number of events. It measures the fraction the rule can pair off, without claiming that the traders intended those events to form a transaction cycle.

## 3. Market-Wide Findings

Of 109,283 distinct counterparty pairs, 25,922 traded in both directions. Only 58 and 8240 passed the original three-part screen. The separate coverage comparison admitted 5,287 pairs. Of these, 4,239 had no match. Median coverage was zero and the 99.9th percentile was 53.87%. The [screening table](findings/pair_screening.csv) gives the underlying counts and denominators.

![The volume screen and the highest match shares with event counts](figures/screen.png)

The shaded area shows the joint volume conditions after applying the execution minimum. The right panel ranks a different population. For example, the second-ranked pair had fewer than 20 executions and could never have passed the first screen.

| Accounts | Executions | Events | Matches | Coverage | Reciprocity | Smaller partner share |
|---|---:|---:|---:|---:|---:|---:|
| 58 / 8240 | 474 | 474 | 233 | 98.31% | 100.00% | 48.27% |
| 2224 / 3892 | 12 | 12 | 4 | 66.67% | 90.47% | 0.41% |
| 5478 / 6233 | 973 | 972 | 131 | 26.95% | 76.39% | 0.04% |
| 6233 / 10416 | 4,452 | 3,375 | 196 | 11.61% | 83.11% | 1.33% |
| 965 / 10416 | 3,048 | 2,682 | 86 | 6.41% | 99.79% | 2.63% |

These comparisons illustrate three ways a screen can mislead. Four matches put 2224 / 3892 near the top because their denominator is small. A large absolute count, such as 196 for 6233 / 10416, is possible when a pair has thousands of opportunities to interact. Finally, 965 / 10416 finished with almost perfectly balanced volume even though the rule matched only a small fraction of events. A liquidity provider trading throughout the week could display this combination. The file contains no verified labels for these cases.

Collapsing exact copies left 628,170 executions. The same pair passed the volume screen and retained first place and the same coverage. Coverage changed for 33 of the ranked pairs. The sensitivity check supports the focal observation without resolving which repeated records were separate fills.

## 4. Case Study: Accounts 58 and 8240

### Accounting for every execution

These accounts exchanged 4,230.6 base units in each direction. Their combined bilateral volume of 8,461.2 accounted for 48.27% of account 58's gross volume and 48.46% of account 8240's. Each bilateral execution had a distinct timestamp, so event aggregation did not change this sequence.

I paired the first execution with the second, the third with the fourth and so on, without optimizing the starting point or imposing a time limit. All 237 consecutive doublets reversed direction at equal size. The [doublet ledger](findings/round_trips.csv) references both physical lines in the supplied CSV. Two doublets crossed gaps in the market record. Two others took 901.310 and 910.418 seconds. The remaining 233 satisfy the main rule and have a median lag of 300.031 seconds.

![Signed base quantities in the first 24 executions and delays across all doublets](figures/timing.png)

The left panel shows the beginning of the sequence, including changes in which account bought first. The right panel includes all 237 delays. Of these, 203 fell between 280 and 320 seconds. Equal size within each doublet is especially useful for tracing the pattern because the sizes varied from 16.0 to 19.6 base units across doublets.

### Does the schedule extend to other partners?

A regular interval can start anywhere on the clock. I also measured proximity to the nearest five-minute boundary in the recorded timestamps. Within the pair, 86.71% of distinct timestamps fell within six seconds of such a boundary. The corresponding figures for external trades were 4.49% for 58 and 5.81% for 8240.

![Offsets from five-minute boundaries within the pair and with other counterparties](figures/phase.png)

Account 58 traded with 94 other IDs and account 8240 with 99. No individual external relationship produced a match under the same 15-minute rule. None had enough observations and usable transitions to qualify for the ranked comparison. The pooled timing contrast is informative, but the absence of matches in sparse individual relationships is weaker evidence. External activity also spans days when the pair did not trade together.

Restricting the comparison to September 24 and 25, the same six-second window captured 411 of 474 unique mutual timestamps, 0 of 32 external timestamps for 58 and 2 of 42 for 8240. The contrast persists on the same calendar days, although the external samples are small.

### Exposure and costs

| Account | Trading scope | Executions | Net base change | Net quote flow before fees |
|---|---|---:|---:|---:|
| 58 | Mutual | 474 | 0 | +2.67417 |
| 58 | External | 156 | 0 | -1,385.99467 |
| 58 | All | 630 | 0 | -1,383.32050 |
| 8240 | Mutual | 474 | 0 | -2.67417 |
| 8240 | External | 155 | 0 | -541.33853 |
| 8240 | All | 629 | 0 | -544.01270 |

Each purchase consumes quote units and increases base holdings. Each sale does the reverse. Zero net base change means the recorded purchases and sales balance over the week. It says nothing about opening inventory or exposure between fills. External trading accounts for most of the negative cash flow. On the 233 matched doublets alone, 58 received 6.28500 quote units net. The four excluded doublets together cost that account 3.61083, which explains the lower result across all 237.

Mutual turnover was 78,900.29747 quote units per account. The transfer to 58 was just 0.339 basis points of that amount. Applying a uniform fee of one basis point to turnover would leave 58 at -5.215859747 and 8240 at -10.564199747. In another illustration, a one basis point maker rebate and a five basis point taker fee would leave them at -15.18893 and -16.37119 respectively. Actual fees, incentives and positions elsewhere are unknown.

### Scale in the market

| Period | Mutual base volume | Recorded market base volume | Base share | Quote turnover share |
|---|---:|---:|---:|---:|
| Full week | 8,461.2 | 45,302,999.9 | 0.01868% | 0.01838% |
| September 24 | 4,285.4 | 5,274,939.6 | 0.08124% | 0.08130% |
| September 25 | 4,175.8 | 6,497,927.4 | 0.06426% | 0.06360% |

The [case summary](findings/case_summary.csv) counts each mutual execution once in market totals. Adding both account ledgers would double the numerator. Even attributing the entire bilateral volume to the pattern would leave it below one tenth of one percent of recorded base volume on either active day. This calculation cannot measure price impact.

## 5. Alternative Explanations and Limitations

An execution algorithm could explain the clock alignment. Two independent strategies could also respond to the same timer or use common lot sizes. The harder question is why almost the entire bilateral sequence reverses at the same size while these accounts' external executions follow a different timetable. Order submissions and queue priority would help determine whether one side repeatedly supplied exactly the liquidity the other consumed.

Market making and inventory control can generate balanced flows. A participant may also accept a loss on one venue to hedge elsewhere or earn a trading incentive. A small final transfer can also conceal gains and losses on individual reversals. The cost scenarios show why actual maker rebates and volume tiers matter. The tape cannot distinguish an economic hedge from a strategy intended to generate volume.

Several measures describe the same underlying facts. Equal opposite legs imply balanced volume and zero net base change. Coverage is a rescaling of the match count. The two sides' opposite cash flows follow from trade accounting. Timing and phase come from the same clock. Counting each observation as independent evidence would overstate the case. Serial dependence in sizes also makes an independent binomial calculation inappropriate.

I knew about this pair before completing the market-wide comparison. The thresholds, timing window and focus on five minutes reflect exploration of the same week. Earlier exploratory statistical checks were sensitive to how local activity was preserved. They did not establish significance after accounting jointly for multiple comparisons, and simulation resolution limited the conclusions. This compact analysis makes a descriptive comparison only. Its ranks cannot correct for selection on the same data or establish the probability of wash trading.

## 6. Conclusion

I would request the order and account records for the two active days, starting with the linked executions in the doublet ledger. The most useful checks would establish whether both sides followed a common instruction, whether the same behavior recurred in a fresh period, and whether hedges or incentives explain the economics. The repeated bilateral reversals justify that review. The available record does not establish common ownership, artificial volume or manipulative intent.
