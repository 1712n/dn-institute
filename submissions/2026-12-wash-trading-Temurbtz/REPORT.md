# Wash trading review, September 21-27, 2026

Account 4476 traded 71,912.5 units with nine other accounts over the week. Its net sale to those nine was just 3.5 units. Against everyone else it sold a net 5,429.2. For [all ten accounts](findings/accounts.csv), the net change in base from trading with each other came to less than 0.5% of each account's internal turnover.

That much turnover with so little change in each account warrants a closer look. A separate pair, [58 and 8240](#accounts-58-and-8240), reversed every trade they made with each other.

## The last three trades inside the group

Start with lines 634847-634856 of the [challenge CSV](https://github.com/1712n/dn-institute/issues/1236). At 23:56:47.036 on September 27, account 8671 bought at 9.6909 and 9.6916. Less than a second later, 9812 sold 150.2 units to 4476 at 9.6909. Within another 1.417 seconds, base had moved from 4476 to 10189 and back to 9812.

| CSV line | Seller | Buyer | Units at 9.6909 | Additional units the buyer took from outsiders at 9.6916 |
| ---: | ---: | ---: | ---: | ---: |
| 634850 | 9812 | 4476 | 150.2 | 0 |
| 634851 | 4476 | 10189 | 137.1 | 8.9 |
| 634854 | 10189 | 9812 | 146.2 | 43.5 |

The three internal trades left 4476 up 13.1 units, 10189 down 9.1 and 9812 down 4.0. The [same-price cycle search](findings/triangles.csv) found only eight three-account combinations within five seconds all week. Four took place at a single timestamp, so their order is unknowable.

The more frequent pattern was the reuse of prices. All three buyers above traded at prices that 8671 had just taken. Across the week, every time one of the ten took liquidity, a single outside taker had traded on the same side at every one of those prices less than 2.5 seconds earlier.

## How the ten accounts were selected

The file has no order IDs. A batch here means all fills with the same taker, side and exchange timestamp. It can include several orders.

The selection used September 21-23. In batches with multiple makers, [339 pairs](findings/pairs.csv) met at least three times with each account taking from the other. In 42 pairs, the partner supplied at least half the batch quantity every time they met. These pairs linked 248, 1515, 1818, 2935, 4476, 6435, 6524, 7375, 9812 and 10189. Raising the minimum to five meetings each way left 34 pairs connecting the same ten accounts.

Of the [1,623 batches with an internal fill](findings/batches.csv), 537 contained only that fill. In the other 1,086, the outside quantity fell between 5% and 50% of the internal quantity. The selection rule would have allowed up to 100%. The 395 mixed batches on September 24-27 stayed in a range of 5.05% to 49.84% with the account list already fixed.

![Outside versus internal quantity in the 1,086 batches that included both.](sizing.svg)

## How unusual were the price matches?

A single price can persist on a quiet book. Of the group's 2,927 taker batches, [1,241 traded at multiple prices](findings/coverage.csv). All 1,241 had a match in the preceding 2.5 seconds. Looking ahead by the same amount gave six matches. Both searches excluded simultaneous trades and any reference fill involving the ten accounts. An outside batch could include extra prices.

![Earlier and later matches for batches with multiple prices on September 24-27.](coverage.svg)

Busy periods could give a taker more chances to repeat a set of prices. For September 24-27, the [comparison with other takers](findings/controls.csv) therefore used batches close in time, quantity and recent market activity, with the same side and number of prices. Of 487 group batches, 342 had a suitable comparison. All 342 had an earlier price match, as did just five of the 342 comparison batches. The other 145 group batches had no suitable control.

A trader reacting to recent sweeps might hit the same levels again if liquidity replenished. The exchange can check whether those prices were still available when the orders arrived. In the opening example, three matches trace back to a single purchase by 8671. All three could also arise if the dataset used earlier executions as a source of prices for simulated trades.

## How closely the quantities offset

Count each internal buy as +1 and each sale as -1 for the account involved. End an episode as soon as all ten counts return to zero. This divides the week into [215 episodes](findings/episodes.csv) without using trade size to set their boundaries.

Equal counts can leave substantial inventory. On September 21, account 1818 bought 140.5 units and sold 48.7 in a three-trade episode (lines 15766, 15855 and 15858). That left it holding 91.8 more units than it started with. Account 248 gained another 0.5 units. Adding those two increases gives 92.3 units unmatched out of 237.4 traded.

Across the 102 episodes on September 24-27, only 2,214.1 of 97,653.6 units remained unmatched, or 2.27%. Reassigning quantities among fills with the same taker side in the same episode gave a median of 11.03%. None of [1,999 shuffles](findings/permutations.csv) left as little unmatched as the actual trades.

![Observed unmatched volume and the results of four ways of shuffling quantities.](permutations.svg)

Keeping both counterparties, the taker side and the clock hour fixed cut the median to 2.75%. In that test, 10 of 1,999 shuffles matched or beat the observed 2.27%. Only 25 of 577 fills could change size under those restrictions. The quantities appear coordinated, but a desk managing inventory across several accounts could also produce close offsets.

## Accounts 58 and 8240

The maker screen skips trades where a taker deals with just one maker. That would miss every trade between 58 and 8240. Of 108,337 pairs outside the ten, 50 had opposing transfers at a tied timestamp and were set aside. After combining same-direction fills at each timestamp, [159 pairs](findings/bilateral.csv) had at least two stretches where both the number of buys and sells and the quantities balanced exactly.

Accounts 58 and 8240 did it 237 times in 474 fills. The next pair, 5487 and 10416, did it 13 times, covering only 9.36% of their mutual volume. The first four trades between 58 and 8240 on September 24 show how predictable their roles were.

- On lines 396323 and 396743, 8240 bought 19.1 units from 58 and then sold them back. In all 131 reversals with the same taker, the buy came first.
- On lines 396908 and 397002, 8240 sold 19.3 units to 58, then 58 sold the same amount back. In all 106 reversals where the taker changed, 8240 took first.

Both rules held on [September 24 and 25](findings/reversals.csv). A fixed order size alone would be a poor reason to escalate. For example, 91.32% of volume between 544 and 3892 also fell in sequences that offset exactly. But 3892 was always a maker and traded its usual 55.6 units with [541 different accounts](findings/roles.csv). For 58 and 8240 the order of the roles makes prearrangement or a scripted test more plausible.

## Fees and exposure

Pooling the ten accounts separately from the pair gives an estimate of the cost to a common owner in each case. Within each set, internal payments cancel and both sides may incur fees. Both sets had zero net change in base over the week. The [cash flows](findings/cashflows.csv) below include outside trades. Fees are illustrative and amounts are in quote units.

| Accounts | Before fees | 1 basis point on takers | 1 basis point on both sides |
| --- | ---: | ---: | ---: |
| Ten accounts | +81.50 | -395.82 | -666.19 |
| 58 and 8240 | -1,927.33 | -1,943.11 | -1,960.23 |

The pair's pre-fee loss comes entirely from trades with outsiders. Actual fees, rebates and off-venue hedges are unknown.

The ten would break even at a uniform fee of 0.109 basis points. This calculation keeps repeated rows because they may represent distinct partial fills. Removing 6,696 exact repeats leaves the ten long 738.4 units, though the same 42 pairs qualify and all 1,086 quantity splits stay within bounds.

The ten accounts traded 268,427.3 units internally and the pair traded 8,461.2. Together these represent 2,097 of 634,866 executions and 0.611% of the week's 45,302,999.9 base units. How much of that volume was artificial remains open. None of the 10,631 account IDs appeared on both sides of a single execution.

For the ten, check the execution sequence and book updates against the earlier price matches. For 58 and 8240, compare the order entry times and routing behind the two types of reversal. If the exchange confirms live orders, the next evidence to request is beneficial ownership, self-trade prevention settings and volume incentives. The [methods and reproduction notes](README.md) cover the limits of testing on a single week.
