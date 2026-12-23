# Fast turnover, copied orders and wash trading

The account on this tape that looks most like a volume generator is probably not a wash trader. Account 367 turned over 1.62 million quote units, reversed 84.1% of it inside a minute and lost money doing it. It also has company. Two smaller accounts, 1434 and 3533, repeat its orders one to two seconds later, always on the same side. That is what copy trading looks like. Wash trading needs somebody on the other side.

I used that difference as a test on the whole market: when one account follows another, does it take the same side or the opposite one? 54 same-side links beat a time-shifted control. Only one pair of accounts repeatedly takes the opposite side at the same size within three seconds.

My answers to the three questions in the brief:

1. Two patterns deserve escalation as possible wash trading, 58 / 8240 and a group of ten accounts. Together they are 0.61% of turnover. 679 and the pair 3044 / 10228 come next.
2. The review queue is below. [cases.csv](findings/cases.csv) has the evidence and the ordinary explanation for each case, [flagged_accounts.csv](findings/flagged_accounts.csv) the accounts, and [flagged_trades.csv](findings/flagged_trades.csv) every source row.
3. Trades alone cannot show who owns an account. Each priority below is a flag for review.

| Case | Accounts | Priority | Why |
|---|---|---|---|
| A | 58, 8240 | High | 237 of 237 two-fill blocks return the same quantity between the same two IDs, usually after five minutes. |
| B | Ten accounts | High | All 45 pairs trade with each other, 13 times more often than expected, and large individual positions nearly cancel as a group. |
| C | 679, last 29 minutes of the week | Medium | Two flat round trips made up 91% of tape turnover in that window and lost 2,650. |
| D | 3044, 10228 | Medium | 47 opposite orders of equal size within three seconds, with no direct trade between them. |
| E | 367, 1434, 3533 | Low for wash trading, review the link | Two accounts copy 367 on the same side. |
| F | 5487 | Low, review order logs | 611 one-unit orders that keep changing side around a large sale. |
| G | Ten synchronized takers | Low, review the link | They trade at the same moment on the same side, so they rarely offset each other. |
| H | Eight market makers | Low, check self-trade prevention | They look like one operator, but trade with each other less than chance. |
| I | 5968, 7572 | Low, check order records | Two very large fills against a maker that other takers were hitting too. |
| J | 2199 | Closed | One profitable round trip in a falling market. |

Several cases were also reported in other submissions to this challenge: A, B, F, G, H and I in [PR #1237](https://github.com/1712n/dn-institute/pull/1237), B in [PR #1238](https://github.com/1712n/dn-institute/pull/1238), D and the shared print check in [PR #1241](https://github.com/1712n/dn-institute/pull/1241), and A, C, G and H in [PR #1242](https://github.com/1712n/dn-institute/pull/1242). I recomputed all of them from the raw file and put them through the same tests. The copy groups, the market-wide side test, the liquidity check on 7936 and the effect of repeated rows on case B are my additions.
## Data and method

The [file](https://drive.google.com/file/d/1TvQLS_0W6YV-oW1-b-FYUP-H0pt9Pjlh/view) has 634,866 executions between 10,631 accounts from September 21 to 27, worth 429.23 million quote units. No account trades with itself. 6,696 rows repeat an earlier row in every field. Without trade IDs I cannot tell a repeat from a second fill, so I keep them and show where removing them matters. [Overview](findings/overview.csv)

Turnover. For each account I match every fill against the oldest opposite fill within 60 seconds and use each quantity once. This gives the share of turnover that was quickly undone. [Accounts](findings/accounts.csv), [pairs](findings/pairs.csv)

Orders. A large order can leave dozens of rows. I treat fills with the same taker, timestamp and side as one order. For 367 this turns 1,056 rows into 115 orders, which is the honest sample size.

Followers. For all 910 accounts with at least 20 orders I count how often one account's order comes within three seconds after another's, separately for the same side, the opposite side, and the opposite side with size within 0.5%. Busy accounts match by accident, so I repeat the count 20 times with the clocks shifted by 37 to 370 seconds either way. A link must have three times the matches of the best shifted run. It must also cover half of the follower's orders for the same side, or only 15% for the opposite side, so the test leans towards finding reversals. [All tested pairs](findings/follower_scan.csv)

The control matters. Account 8252 traded against the direction of 6994 in 289 of its 320 orders, and 117 of those matched on size. It looks like a strong lead until the clocks are shifted: the control reaches 294 and 133. I dropped it.

## Account 367 leads two copies

![Orders of 367 and its two followers, and the size of each copy](figures/linked_orders.png)

1434 follows 367 in 95 of its 116 orders and 3533 in 89 of its 102. The shifted runs never exceed nine. Neither account takes the other side even once within 20 seconds of a 367 order, and the three never trade with each other.

The sizes explain the relationship. All 95 copies by 1434 are within 10% of 4.8% of 367's order. 3533 ignores the size and trades about 1.2 units each time. Proportional and fixed-size copying are both standard settings in copy trading products. [Links](findings/follower_links.csv), [orders with lags](findings/367_orders.csv)

The rest of 367's behaviour fits an automated strategy that did badly:

- 75 of its 89 gaps under two minutes last 24 to 29 seconds, so most reversals are a timer running out.
- 67% of its orders come right after the most volatile 5% of minutes, against 23% for all takers.
- It opened against the recent move. The price had gone 42 basis points the other way over the previous 30 seconds (95% interval 29 to 58, resampling sessions). [Estimate](findings/367_price_move.csv)

![Returns of large takers with fast reversals, and how often orders follow volatile minutes](figures/fast_takers.png)

Ten large takers reversed at least 80% of their turnover inside a minute. Eight made money. The two that lost, 367 and 2802, both lead copy groups. Fast reversal by itself therefore says little about wash trading. For 367 the result holds without its largest counterparty, 6233: the share is still 73.1%. Its reversals are spread over 107 counterparties, and at least 70.8% of the matched quantity had to come back from a different one. [Fast takers](findings/fast_takers.csv), [sensitivity](findings/case_sensitivity.csv)

A volume incentive for 367 is still possible, because the loss of 7.76 basis points of two-leg turnover could be the price of a rebate. It would not explain 3533, which turned over 1,399 quote units all week. I would ask whether these accounts belong to a copy trading product before spending time on anything else.

## The rest of the market

The 54 same-side links join 58 accounts into 18 groups. The clearest besides 367 is 8444 with 116, 260, 341 and 5339, where four accounts repeat 91% to 95% of their orders after 8444. Members of the 18 groups traded with each other 71 times in total, and at most 1.5% of a group's flow cancels across accounts inside a minute. These groups can make a market look busier than it is, since one decision shows up as several accounts. They do not cancel each other's positions. [Groups](findings/follower_groups.csv)

Sizing is regular in 21 of the 54 links. The others may only share a signal, and a chain of links can join accounts that have little to do with each other.

In the other direction, 103 pairs pass on timing alone, which is what I would expect when some traders fade a price jump that others chase. When size has to match, only 3044 / 10228 remains. 10228 takes the opposite side 1.3 to 3.0 seconds later. With a two-second window the pair drops out because its median lag is 2.4 seconds. With repeated rows removed one more pair passes, 7458 / 10270. The 367 links survive every variant. [Sensitivity](findings/follower_sensitivity.csv)

## One comparison for every group

A shared operator, a copy group and a wash trading ring can all look coordinated. Two questions separate them. Do the accounts trade with each other more than their activity explains? And when they act together, do they take the same side? The expected count assumes takers meet makers at random within each minute and side.

| Group | Trades inside the group | Against the expected count | Same side within 3 s | Reading |
|---|---|---|---|---|
| 58 / 8240 | 474 | 13.6x | no such orders | They trade directly with each other |
| Ten accounts | 1,623 | 13.2x | 86% | They trade directly with each other |
| 3044 / 10228 | 0 | none | 4% | They mirror each other through third parties |
| 367 and copies | 0 | none | 100% | Copying |
| 8444 and copies | 0 | none | 99% | Copying |
| Ten synchronized takers | 864 | 2.2x | 99% | One signal, some crossing |
| Eight market makers | 403 | 0.31x | 96% | One operator that mostly avoids itself |

Only the first three groups take the other side of each other's trades far beyond chance. With ten-second buckets the ratios fall to 3.8 for 58 / 8240, 4.9 for the ten accounts and 1.4 for the synchronized takers, because the groups' own trades fill the bucket. Both high priority cases stay well ahead of the rest. [All ratios](findings/group_tests.csv)

## Account 679 and the last half hour
![Position of 679 on September 27, and how much of each large order 7936 filled](figures/final_window_679.png)

At 23:27 on September 27 account 679 bought 51,246.8 units in four orders and sold exactly that amount 13 minutes later. At 23:55 it bought another 45,847.5 and sold them within 42 seconds. It was 91% of the tape between the first and last order. The position ended at zero and the cash at minus 2,650 before fees. A one-minute window sees only the second trip. [Orders](findings/679_final_orders.csv)

The timing before the weekly close and the exact zero make this worth a question about volume rankings or rebates. A hedge or a mistake on another venue would leave the same trace.

The counterparty is less suspicious than it looks. Maker 7936 filled 40.8% of each large order in the second trip, and over the week it supplied 27 times the share of 679's volume that its trades with others in the same minute would suggest. That ratio is misleading, because in most of those minutes nobody else had fills of that size. Three facts point to a large resting order that anyone could hit:

- 7936 filled 202 of the 596 fills of 3,000 units or more taken by accounts other than 679, for 62 different takers. No other maker comes close.
- It filled 30.8% of other takers' orders of 20,000 units or more from September 24 on. In 18 of those 73 orders its share was as high as in 679's.
- 679's two largest orders went through 42 and 47 makers, and about 30% of each was filled at prices worse than 7936's main level.

Matching on fill size does not settle the question. It brings the ratio to 1.05, but only 3 of the 19 fills between the two accounts have comparable trades, about 5% of their turnover. [Large orders](findings/large_orders.csv), [maker comparison](findings/maker_baseline.csv)

## Accounts 58 and 8240

![Time between reversals for 58 / 8240, and exact reversal rates for other pairs](figures/bilateral_clock.png)

This is the strongest wash trading lead in the file. The pair made 474 trades on September 24 and 25, worth 78,900 quote units. Taken two at a time, all 237 blocks return exactly the same quantity, with a median gap of 300.040 seconds. Among the 2,107 pairs with at least 40 fills the next best rate is 35.5%. The longer gaps in the chart sit close to 10, 15 and 30 minutes, as if some turns were skipped. A one-minute screen shows nothing here. [Blocks](findings/58_8240_clip_check.csv)

Scheduled rebalancing between related accounts or a test script would look the same. Both would still need a common owner or an agreement.

## Accounts 3044 and 10228

This pair would pass a check on direct trades, because it has none. 3044 sends an order and 10228 sends the opposite one 1.3 to 3.0 seconds later at almost the same size. That happened 47 times across the week, and not once in the shifted runs. If one person owned both accounts, each pair would leave no position. It would cost about 84 quote units in total before fees on 380,717 of turnover, which is a cheap way to make volume. A hedge placed after each fill would look the same. [Orders](findings/3044_10228_orders.csv)

Cases A and D share something odd. Every order they sent or filled has a trade between other accounts at the same millisecond, price and side. I checked the 418 accounts with at least 100 orders sent or filled, and the next highest share is 15.5%. Their trades may be timed to hide inside other flow, or the rows may have been added to the feed later. The raw exchange log would settle that, and I would ask for it first. [By account](findings/outside_prints_accounts.csv), [by group](findings/outside_prints.csv)

## The ten accounts
![Net outside flow of each member, and the pooled position with and without repeated rows](figures/ten_account_group.png)

Accounts 248, 1515, 1818, 2935, 4476, 6435, 6524, 7375, 9812 and 10189 made 1,623 trades with each other, worth 2.54 million quote units, across all 45 possible pairs. Each one built a net position of 2,200 to 6,100 units with outsiders. Pooled, the group stayed between -1,471 and +883 units and ended at 0.0.

That zero should not carry the case. 125 of the group's outside trades are repeated rows, and without them the week ends at +738.4. The dense internal trading and the narrow pooled range stay. Only 1.24% of the internal turnover comes back within a minute in the same pair, so inventory routing inside one desk is a serious alternative to volume generation. The two differ in purpose, which the tape does not show. [Totals](findings/reference_group_overview.csv), [members](findings/reference_group_accounts.csv)

## Lower priority cases

5487 sent 611 orders of exactly one unit in 50 minutes on September 22. It changed side within five seconds 558 times, with a median gap of 0.74 seconds, and ended one unit short. Around those orders it sold 5,364.5 units. The small orders are worth only 6,188 quote units and hit 71 makers, so they add little volume and no single partner stands out. They could be a probe, a broken script or an attempt to paint the tape during the sale. Order logs would show which. [Check](findings/5487_unit_orders.csv)

Accounts 1126, 1312, 2335, 3192, 4823, 8635, 8665, 9260, 10407 and 10503 behave like one bot on ten accounts. When two of them trade within three seconds they are on the same side 99% of the time, and all of them ended the week as sellers. Their 864 internal trades are 6.6% of their turnover. That looks like a side effect of acting at the same moment.

Accounts 273, 951, 1424, 1698, 5688, 6155, 6176 and 8826 quote like one market maker. They traded with each other 403 times where chance would give about 1,311. A ring that wanted volume would do the opposite. The exchange should still check why self-trade prevention let any through.

5968 bought 42,672.9 units from 7572 and sold 99,122.2 back 12 minutes later, 1.36 million quote units in two fills. In the second before the first fill 28 other takers had hit the same maker, and two before the second. That fits a public resting order, although 7572 was active for only 14 minutes. [Fills](findings/5968_7572_blocks.csv)

## Account 2199
2199 sold 29,838.5 units and bought the same amount back 22.7 seconds later for a gain of 1,140. The market was falling, and other accounts' prices moved the same way. It traded on no other occasion. I keep it as an example of a perfect offset with an ordinary reason. [Trades](findings/2199_sweeps.csv), [other prices](findings/2199_reference.csv)

## Limits

- The groups in the comparison table were picked because they already looked unusual, so the ratios rank them and are not significance tests.
- I found the 367 group while looking at the data, after seeing its timer. The market-wide scan came later and uses one rule for every account, but the thresholds are my choice.
- The scan sees followers within three seconds and accounts with at least 20 orders. It would miss slower copies, split orders and positions closed on another venue.
- There are no order IDs, quotes, fees or account links in the file. An order here is a guess based on equal timestamps.
- A week cuts off earlier and later legs, so a net position is only the change inside the week.

## What to request next

1. For 58 / 8240 and the ten accounts: owners, API keys, funding sources and the times the orders were entered. Unrelated owners with independently placed orders would weaken both cases.
2. For 679: fee tier, any ranking or rebate that uses volume up to 00:00 on September 28, and hedges on other venues.
3. For 3044 / 10228: the raw exchange log around their trades and the instruction behind the second order. A documented hedge would close it.
4. For the synchronized takers and the eight market makers: whether one operator runs them, and their self-trade prevention settings.
5. For 5487: the order log for September 22, including cancelled orders.
6. For 367 and the other copy groups: whether the accounts are linked through a copy trading product. Opposite positions elsewhere would reopen the case.
