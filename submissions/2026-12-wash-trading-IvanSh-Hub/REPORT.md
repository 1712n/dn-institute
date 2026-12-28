# XMS wash trading investigation

## Summary

As a result of the investigation a group of 10 accounts was found. All the accounts have certain features consistent with wash trading.
- The accounts made 1,623 trades with each other. Taking into account the activity at the same time we would expect around 29 (in the same hour) or 91 trades (same minute).
- All 90 possible taker-maker directions can be observed and 51% of the volume stays inside the group.
- Individual position drift can be observed but the combined one converges to zero.
- We validated the results: the same 10 accounts are found using 21-23 September only, and they keep the same pattern on 24-27 September.

The volume traded inside the group is around 268K XMS or 0.6% of the market volume. We can not make any conclusion about the ownership from the derived data that is why KYC, IP/API key are needed for confirmation. Also I found no self-trades and no market-wide back-and-forth trading.


## 1-3. Data and data quality

- One trading pair (XMS), 21-27 September 2026: 634,866 trades, 45.3M XMS, 10,631 accounts.
- The dataset has no trade or order IDs, order placements, cancellations or account ownership information.
- No self-trades.
- 6,696 rows are exact duplicates of another row. Without trade IDs they cannot be verified, so they are kept; the main finding is re-checked without them (Section 7)

![Price and hourly volume](figures/01_market_overview.png)

## 4. Ping-pong testing

Idea: a simple form of wash trading is two accounts passing volume back and forth: A sells to B, soon B sells to A. Volume grows while positions barely change.

Metric: for each pair of accounts and each hour, take the smaller of the two opposite volumes, multiply by 2, sum over all pairs and hours, and divide by total volume.

Null hypothesis: the offset share is no higher than it would be if the direction of each taker order were random. We check this by randomising directions 500 times. Pairs, hours and sizes stay unchanged.

Result: 13.7% of volume is offset, against 32.0% on average with random directions (95% range 31.2-32.8%), p = 1.0.

Conclusion: found no excess of back-and-forth trading across the market. This does not rule out wash trading: small groups, loops of three or more accounts and reversals slower than one hour can be missed. Therefore I am looking for closed groups next.

## 5. Unusual pairs

Idea: in a wash trading scheme the same accounts keep meeting each other. So we look for pairs that trade far more often than their activity alone would explain.

Expected number of trades: If taker and maker were matched independently, the pair (A, B) would get:
expected = (trades of A as taker) x (trades of B as maker) / (all trades).

Lift = observed / expected.

Filter: At least 5 trades and lift of at least 10. These thresholds are a judgement call.

Notes: we use the law of rare events - Poisson distribution to check the statistics

Result: 1,303 pairs pass the filter; for 604 of them the Poisson p-value stays significant after a Bonferroni correction.

Conclusion: many pairs trade more often than expected, but a single such pair proves little: the two accounts may just be active at the same hours or quote at the same price. The Poisson p-values are too small (too optimistic), because the model treats every fill as independent, while one order can produce many fills. We use these pairs only as a filter and next check whether they form closed groups.

## 6. Closed groups

Idea: A group used for wash trading should look different from random unusual pairs: most members are connected to most other members.

Method:
1. Build a graph: accounts are nodes, unusual pairs are edges (direction is ignored).
2. Keep the 4-core: repeatedly remove accounts with fewer than 4 links, so only the interconnected part remains.
3. Split it into communities with the Louvain algorithm, which groups nodes that are linked more to each other than to the rest.

Metrics for each community:
- Density: existing links / possible links (1.0 means everyone is linked to everyone).
- Internal share: volume traded between members / all volume that involves any member.

Result: one community stands out: 11 accounts with density 0.89. The other communities have density of about 0.3. Its internal share is 9.9%, the highest of all.

Idea. We can expect accounts in one coordinated group to have roughly similar profiles. We compare the 11 members on size, behaviour and number of counterparties.

![Profiles of the 11 accounts](figures/02_group_profiles.png)

Result: Account 6994 clearly stands out from the other ten: its turnover is far greater, its maker share is 88% (vs 32-41%), it has about 2,600 counterparties (vs about 100), and almost none of its volume stays inside the 11-account group (vs 65-77% for the others).

Conclusion: This profile is consistent with a liquidity provider rather than a group member. We exclude 6994 and re-check the remaining ten accounts.

## 7. The group without 6994

Idea. If the remaining ten accounts really form a closed group, a large part of their volume should stay inside it. We also repeat the calculation without identical rows, to make sure duplicates do not drive the result.

Result: without 6994 the ten accounts have 1,623 trades among themselves, use all 90 of 90 possible taker-maker directions, and keep 51% of their volume inside the group. Removing identical rows does not change the result.

Conclusion: half of the group's volume stays inside it. Next we check whether this can happen simply because these accounts are active at the same time.

## 8. Timing consideration

Idea: the first filter assumed that any taker can meet any maker at any moment. Accounts active at the same time meet more often anyway.

Method: we shuffle makers only among trades of the same hour (and, as a stricter version, the same minute). This keeps who was active and when, but breaks who matched with whom. We repeat this 500 times and count trades inside the group.

Null hypothesis: the observed number of internal trades is no higher than in the shuffled data.

![Shuffle test](figures/03_timing_null.png)

Result: when makers are shuffled within the same hour, we expect 29 trades inside the group (maximum 48 in 500 runs); within the same minute, 91 (maximum 116). We observe 1,623, which is 55 and 18 times more (p = 0.002, the smallest possible value with 500 runs).

Conclusion: Activity at the same time does not explain why these accounts trade with each other. This is consistent with coordinated wash trading, although the data cannot establish common ownership.

The group was selected by a search, so the p-value of the fixed group alone overstates the evidence. We therefore ran the whole search on 100 datasets with makers shuffled within the hour. None of them produced even a 4-core, so no dense group appears by chance.

## 9. Positions inside the group

Idea: if the group mostly moves volume between its own accounts, individual positions may drift in different directions, while the combined position stays close to zero.

Method: for each account we accumulate bought minus sold volume over the week, then add up all ten.

![Cumulative positions](figures/04_group_positions.png)

Result: individual positions drift by up to about 6,200 XMS in either direction, while the combined position never moves more than 1,471 XMS from its starting level. The net change of the whole group over the week is exactly zero: it bought 127,120.7 XMS from outsiders and sold the same amount.

Conclusion: volume shifts between members rather than accumulating in or leaving the group, which supports the wash trading hypothesis. The exact zero is unusual; its cause cannot be determined from one week of data, so we do not rely on it.

## 10. Does the group hold up on separate days?

Idea: a random pattern is unlikely to repeat. We search for dense groups using only 21-23 September, then look at how these accounts behave on 24-27 September.

Note: the thresholds were chosen after looking at the full week, so this is not a fully independent test.

Result: Using 21-23 September only, the method finds the same ten accounts (density 1.0). On 24-27 September they make 577 trades among themselves, 51% of their volume. A second, smaller dense group of 7 accounts also appears. I did not investigate it.

Conclusion: The behaviour is persistent over the week and not a single burst.

## Alternative explanations

- One market-making or grid strategy split across sub-accounts.
- A volume incentive or trading competition.
- Accounts quoting at the same price levels when others are absent (the tests control for time, not price).

## Limitations

- One week, one pair, one venue.
- No trade or order IDs, order book, cancellations or ownership data.
- Thresholds were chosen during exploration; the separate-days check is not fully independent.
- Small or rotating groups and schemes involving large liquidity providers can be missed.
- Large one-off transfers between pairs of accounts were not investigated in detail.

## Files and reproduction

- `findings/suspicious_accounts.csv`: the ten accounts and their profiles.
- `findings/group_internal_trades.csv`: trades among them.

Requires Python 3.12 or newer.

Download the dataset linked in issue #1236 (https://drive.google.com/file/d/1TvQLS_0W6YV-oW1-b-FYUP-H0pt9Pjlh/view), save it as `xms-challenge-data.csv` next to the notebook, then:

```
pip install -r requirements.txt jupyter
jupyter nbconvert --to notebook --execute Wash_trading.ipynb
```
