# When trades cancel out, which accounts deserve review?

## Review decision

I would request execution records for two cases in the [September 21-27 challenge data](https://github.com/1712n/dn-institute/issues/1236). Both show strong signs of coordination consistent with wash trading. The file also contains signs that trades may have been generated from other executions. Confirming that these orders reached a live book comes first.

| Accounts | Base traded within the set | Why investigate |
| --- | ---: | --- |
| 248, 1515, 1818, 2935, 4476, 6435, 6524, 7375, 9812, 10189 | 268,427.3 | Their internal quantities nearly cancel over short sequences. Each set of prices they took appeared together in a single earlier outside batch. |
| 58 and 8240 | 8,461.2 | All 237 reversals follow two rules governing which account takes liquidity and on which side. |

Together these cases cover 2,097 executions and 0.611% of weekly base volume. This is a review queue. The share attributable to manipulation is unknown. Across 634,866 executions, 10,631 IDs and 45,302,999.9 base units, no single ID appeared on both sides of a fill.

## Finding the ten accounts

I grouped fills with the same timestamp, taker and taker side into a batch. The file has no order IDs, so a batch can contain several orders. Within batches with at least two makers, I summed each maker's fills before measuring its share of the batch.

On September 21-23, [339 pairs](findings/pairs.csv) met in at least three such batches in each taker direction. In 42 pairs the partner supplied at least half the quantity every time they met in those batches. These pairs linked ten accounts. The lowest qualifying share was 66.67%. The closest excluded pair, 2667 and 4455, fell to 43.55%. Requiring five batches each way left 34 pairs and the same ten accounts.

I kept the IDs fixed and examined [all their taker batches](findings/batches.csv). Each of the 1,623 batches involving a member as maker had exactly one internal fill. In 537 it stood alone. In the other 1,086, outside quantity was always between 5% and 50% of internal quantity. For an internal fill of 100 units the screen allowed up to 100 outside units. Even in the last four days, when no selection rule applied, the 395 mixed batches stayed between 5.05% and 49.84%.

![Outside quantity against internal quantity in 1,086 batches, with lines at 5% and 50%.](sizing.svg)

## Did the quantities offset just because the trade counts balanced?

For each account I counted internal buys as +1 and sells as -1 regardless of size. Each time all ten counts returned to zero, I ended an episode. The 1,623 fills formed [215 non-overlapping episodes](findings/episodes.csv). Nothing in this rule requires similar sizes. On September 21, lines 15766, 15855 and 15858 balanced the counts but left 92.3 of 237.4 units unmatched.

I measured the unmatched quantity by adding positive net base changes across members at the end of each episode. Adding signed changes instead would always give zero. Over September 24-27, the 102 episodes left 2,214.1 of 97,653.6 units unmatched, or 2.27%.

I kept the 577 trades' times, participants, sides and episode boundaries fixed. If trade sizes were interchangeable within an episode on the same taker side, how often would they offset this closely? In [1,999 shuffles](findings/permutations.csv), the median unmatched share was 11.03% and none reached 2.27% or less.

![Observed unmatched share versus four ways of reassigning quantities, with simulated medians and central 95% ranges.](permutations.svg)

The result weakens as the comparison gets more specific. Keeping the same taker within the episode reduced the median to 4.84%. Keeping both counterparties, side and clock hour fixed left just 25 fills whose sizes could change. The median fell to 2.75%, with 10 of 1,999 shuffles at or below the observation. The evidence supports deliberate sizing or common risk management. A desk targeting inventory limits could also size trades this way.

The [account totals](findings/accounts.csv) show why the distinction matters. Account 4476 traded 71,912.5 units internally and sold a net 3.5. Against outsiders it sold a net 5,429.2. The external trades changed its recorded position substantially.

## A check on the origin of the prices

For each batch I looked backward less than 2.5 seconds for one batch by a different taker on the same side containing every distinct price. Extra prices were allowed. I removed all rows touching the ten accounts from the reference pool and excluded equal timestamps.

All 2,927 member taker batches matched, including 1,304 with only outside makers. Single prices can repeat on a stable book. The harder test was the [1,241 batches with multiple prices](findings/coverage.csv). All matched backward. Only six matched forward.

![Earlier and later matches for multi-price batches on September 24-27.](coverage.svg)

To check whether busy periods explained the result, I paired 342 of the last four days' 487 multi-price batches with [comparable outside batches](findings/controls.csv). I matched side and price count exactly, then required similar time, base quantity and recent trading activity. Median sizes were 135.25 and 132.0 units. Both sets had a median of 31 outside taker batches in the preceding comparison minute.

Earlier price sets matched in 342 of 342 member batches and 5 of 342 controls. The remaining 145 cases lacked a suitable control. A strategy reacting to recent trades could explain some backward bias. The consistency across multiple price levels warrants checking how prices and timestamps entered the file.

### One sequence to replay

On September 27 at 23:56:47.036, account 8671 bought at 9.6909 and 9.6916 on lines 634847-634849. Three accounts then used those prices. Each internal leg printed at 9.6909.

| Line | Base moves from | To | Internal base | Outside base bought in the batch at 9.6916 |
| ---: | ---: | ---: | ---: | ---: |
| 634850 | 9812 | 4476 | 150.2 | 0 |
| 634851 | 4476 | 10189 | 137.1 | 8.9 |
| 634854 | 10189 | 9812 | 146.2 | 43.5 |

The path closes in 1.417 seconds. The unequal quantities leave 13.1 units unmatched. All three batches point to the same earlier event, so the price evidence overlaps. Across the tape, four of eight [same-price three-account cycles within five seconds](findings/triangles.csv) had all trades tied in time. File order alone cannot establish a sequence in those four.

## A separate search for bilateral reversals

I excluded the ten accounts and examined 108,337 pairs. I combined transfers in the same direction at one timestamp and set aside 50 pairs with opposing directions at a tied time. Each time the two accounts' buy and sell counts balanced, I checked if their quantities balanced exactly too. [159 pairs](findings/bilateral.csv) did this at least twice.

| Pair | Exact returns | Share of bilateral base in exact returns | Decision |
| --- | ---: | ---: | --- |
| 58 and 8240 | 237 | 100% | Request both order histories. |
| 5487 and 10416 | 13 | 9.36% | Review the small taker trades separately. Most bilateral volume falls outside the pattern. |
| 544 and 3892 | 8 | 91.32% | Deprioritize. Account 3892 always made liquidity and filled 55.6 units against 541 different accounts. |

The [maker comparison](findings/roles.csv) illustrates how standard order sizes can produce exact offsets. With 58 and 8240 the stronger evidence is the order of the roles in [all 237 two-fill reversals](findings/reversals.csv).

- When the same account took both times, it always bought first and sold second. This happened 70 times on September 24 and 61 times on September 25.
- When the taker changed, 8240 always took first and 58 second. This happened 50 times on September 24 and 56 times on September 25.

Reversing the base transfer requires a change of side or taker. It does not dictate which comes first. A scripted test or prearranged trading could produce that extra regularity. Order origin and ownership records would distinguish these explanations.

## Would a common owner have made money?

I pooled each set separately as a scenario. Internal payments cancel and both sides can incur fees. Both sets ended flat in base on the original rows. These [cash changes](findings/cashflows.csv) include trades with outsiders and use quote units. The fee columns are hypothetical.

| Accounts | Before fees | 1 bp on takers only | 1 bp on each side |
| --- | ---: | ---: | ---: |
| Ten accounts | +81.50 | -395.82 | -666.19 |
| 58 and 8240 | -1,927.33 | -1,943.11 | -1,960.23 |

The ten would break even at a uniform charge of 0.109 basis points. The pair's pre-fee loss came from outside trades. The loss cannot be attributed to the reversals. Actual fees, rebates, rewards, starting positions and hedges elsewhere are unknown.

Identical rows could be distinct partial fills. Removing 6,696 repeats preserved the 42 qualifying pairs and all 1,086 quantity splits, but left the ten long 738.4 units. At that point the cash change alone cannot measure the result without valuing that inventory.

## What would change the decision?

Reconcile the cited lines with execution IDs, order entries and book updates. If these are simulated or replayed records, investigate the data process first. For live fills, check ownership links, shared order routing, prevention of self-matches and any volume incentives. Independent orders from unrelated owners would weaken the case. Repeated targeting of related accounts despite available prevention controls would strengthen it.

The windows and tests followed exploration of this week. The date split measures persistence within the sample. The shuffles test specific sizing assumptions, and the controls cannot reproduce the order book. Neither provides a probability of misconduct. [Reproduction and methods](README.md) detail the assumptions and the overlap with earlier submissions.
