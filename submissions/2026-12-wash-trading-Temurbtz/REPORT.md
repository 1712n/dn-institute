# Ten accounts trade at prices seen together seconds earlier

## Review decision

Prioritize accounts 248, 1515, 1818, 2935, 4476, 6435, 6524, 7375, 9812 and 10189 for a check of the underlying execution records. They repeatedly traded large quantities among themselves while taking a smaller, tightly bounded amount from outsiders. Every time one of the ten took liquidity, a different taker had just traded at all the same prices.

The group shows strong evidence of a common trading or data-generation rule. Wash trading is a plausible explanation for the internal volume. A replay or simulation could produce the same regularity, so the first question for the venue is whether these fills exist in its matching engine.

The [challenge data](https://github.com/1712n/dn-institute/issues/1236) cover September 21-27, 2026. There are 634,866 executions, 10,631 account IDs and no rows with identical maker and taker IDs. The ten accounts traded 268,427.3 base units among themselves in 1,623 fills, or 0.593% of the week's 45,302,999.9 base units. That is the volume to review. The data cannot tell us how much was artificial.

## Start with the split between makers

I grouped rows by exact exchange timestamp, taker ID and taker side. A batch can contain several orders because the file has no order IDs. When a batch had at least two makers, I added the quantities filled by each maker and divided by total batch quantity. This avoids counting several partial fills as separate opportunities to meet a counterparty.

On September 21-23, 339 pairs met in at least three such batches in each direction, meaning each account took from the other at least three times. I kept pairs where the partner supplied at least half the quantity every time they met in these batches. This tests how reliably the partner dominates even when other liquidity trades alongside it.

The [pair screen](findings/pairs.csv) returned 42 pairs linking ten accounts. The lowest partner share among those pairs was 66.67%. The closest excluded pair, 2667 and 4455, fell to 43.55%. Requiring five batches each way left 34 pairs and the same ten accounts.

I then kept those IDs fixed and looked at all their taker batches. Each of the 1,623 batches with an internal trade contained exactly one internal fill. In 537 it stood alone. In the other 1,086, outside quantity was always between 5% and 50% of internal quantity. For example, an internal fill of 100 base units would come with 5 to 50 outside units. The initial screen would have allowed as many as 100.

| Exchange dates | Batches with both kinds of fill | Outside / internal range | Internal base in these batches |
| --- | ---: | ---: | ---: |
| Sep 21-23 | 691 | 5.08% to 50.00% | 116,065.9 |
| Sep 24-27 | 395 | 5.05% to 49.84% | 64,717.0 |

![Outside quantity against internal quantity in all 1,086 mixed batches, with lines at 5% and 50%.](sizing.svg)

The [account balances](findings/accounts.csv) explain why this matters. Every member's absolute net change from internal trades was under 0.5% of its own gross internal quantity. Account 4476, for example, traded 71,912.5 units internally and sold a net 3.5. Against outsiders it sold a net 5,429.2. The group had meaningful external exposure at the account level even as the internal trades nearly canceled for each member individually. Simply pooling the internal trades would always give zero.

## Where did the prices come from?

For each batch I searched strictly less than 2,500 milliseconds backward for a single batch by a different taker on the same side containing every distinct execution price. The earlier batch could include extra prices. I removed all rows touching the ten accounts from the pool of possible references. Equal timestamps did not count. Quantities and the order of tied rows played no part.

All 2,927 member taker batches had an earlier match, including 1,304 in which every maker was an outsider. Repeated trades at a single price are common. The harder test is to find several prices together. Across the week all 1,241 multi-price batches matched backward and only six matched forward under the same rule.

![Earlier and later matches for multi-price batches on September 24-27.](coverage.svg)

On [September 24-27](findings/coverage.csv), the backward comparison was 487 of 487 for members and 140 of 22,455 for other takers. Looking forward gave 1 of 487 and 110 of 22,455 respectively. A shorter two-second lookback still covered 406 member batches. The direction matters because a stable book can generate repeated prices on either side of a trade. A strategy reacting to recent sweeps could also produce a backward bias. Without quotes we cannot see whether all those levels remained available.

## A sequence to reconcile with the venue

At 23:56:47.036 on September 27, account 8671 bought at 9.6909 and 9.6916 on CSV lines 634847-634849. Over the next 2.339 seconds three accounts traded at those same levels. The internal legs all printed at 9.6909.

| CSV line | Base moves from | To | Internal base | Outside base bought in that batch at 9.6916 |
| ---: | ---: | ---: | ---: | ---: |
| 634850 | 9812 | 4476 | 150.2 | 0 |
| 634851 | 4476 | 10189 | 137.1 | 8.9 |
| 634854 | 10189 | 9812 | 146.2 | 43.5 |

The path closes in 1.417 seconds but the amounts differ. There is no way to track individual units. The [batch file](findings/batches.csv) links each leg to the same earlier three rows. That makes the cycle and the price matches potentially dependent evidence.

I also searched the entire tape for [three-account cycles](findings/triangles.csv) at one price within five seconds. Of eight row combinations, four had tied timestamps throughout, some sharing rows. Three involved only members and spanned distinct timestamps. The remaining cycle included 6233 and had sizes of 171.7, 176.8 and 26.6. One small closing leg can make an ordinary sequence look circular. I would not extend the group to 6233 on that basis.

## What could change the decision?

The choice of windows and quantity bounds followed exploration of this week. The date split checks persistence within the sample. It cannot establish an out-of-sample error rate. The other takers have different activity and order sizes, and several batches can match one earlier event. The comparisons are descriptive. Removing 6,696 exact repeat rows left the same 42 pairs and all 1,086 quantity splits within bounds.

First reconcile the example with trade IDs, order IDs and exchange sequence numbers. Ask whether timestamps or prices were copied, rounded or generated when preparing the extract. If the fills are genuine, obtain account ownership, subaccount mappings, self-trade prevention settings, fees and rebates. Compare order entry times with the earlier outside executions. A shared liquidity provider managing inventory across accounts could cross unintentionally. Repeated orders sized to trade with related accounts despite available prevention controls would strengthen the case for deliberate volume generation.

This screen misses isolated bilateral trades and accounts that never share a batch with other makers. It cannot clear the remaining market. [Reproduction instructions and field definitions](README.md) accompany the analysis.
