# Did the tokens come back? A wash trading check of one week of trades

Issue 1236. Author: Jangir Kadyrbek.

## Short answer

Yes, there is evidence that deserves a review, in two places. Together they are 0.61% of the week's volume, so I would not say the whole market is inflated.

1. Ten accounts (248, 1515, 1818, 2935, 4476, 6435, 6524, 7375, 9812, 10189) made 1,623 trades with each other for 2.54 million in quote currency. 41% of the tokens they traded went round in a circle and came back to the account that sold them within 30 minutes. After shuffling, only 6% does.
2. Accounts 58 and 8240 made 474 trades with each other over two days. They form 237 couples. In every couple the second trade returns exactly the same number of tokens to the first seller, usually five minutes later.

These are flags for review. The file shows what the accounts did. It does not show who owns them or why they did it.

## The question I used

In a wash trade nothing really changes hands. So for every suspicious group I asked one question: how much of what these accounts sold to each other came back to the seller, and how fast? An ordinary buyer keeps what they bought, or sells it to someone else.

Several open submissions already flag the same two groups, and PR 1248 also looked for circles inside the ten accounts. It allowed five minutes and found 73 of them. My screen led me to the same accounts. What I add is the measurement: the share of volume that comes back, how it grows with the time allowed, and the same number for groups of ordinary large accounts.

## Data

634,866 trades from 21 to 27 September 2026, 10,631 accounts, 429.2 million in quote currency. No account trades with itself. There are 6,696 repeated rows. I kept them, because one order can fill several identical orders in the same millisecond. None of the trades between the ten accounts is a repeated row, so this choice does not change their result.

## Step 1. Who trades with whom too much

For each pair I compared the volume they traded with the volume I would expect from their total turnover if everyone met at random. I kept pairs with at least 10 trades, at least 10,000 in quote currency, more than 20 times the expected volume, and at least 3% of the turnover of both accounts. That left 51 pairs, which join into six groups.

| Accounts | Trades between them | What I see |
|---|---|---|
| ten accounts, listed above | 1,623 | every one of the 45 pairs traded, in both directions |
| 58, 8240 | 474 | both directions, equal sizes |
| 7458, 7572, 7738 | 78 | almost all in one direction, tokens do not come back |
| 5089, 7811 | 25 | one direction |
| 123, 4043 | 41 | one direction |
| 8186, 10340 | 937 | many small trades, 8186 almost always takes the orders of 10340 |

Being close to each other is not enough for a flag. In the last four groups one side ends up with the tokens, or a small taker keeps meeting the same market maker. I do not flag them.

## Step 2. The ten accounts

I looked for closed loops: A sells to B, B sells to C, C sells back to A. A loop can have two to six accounts. The trades must follow each other in time, so that every account receives the tokens before it passes them on. All of them must fit in 30 minutes, and the largest trade can be at most 12% bigger than the smallest. A trade can be used in one loop only, and the quickest loops are taken first.

There are 214 such loops. They cover 111,078 of the 268,427 tokens the ten accounts sold to each other, which is 41%. In quote currency it is 42%. An example from 21 September:

| Time | Seller | Buyer | Tokens |
|---|---|---|---|
| 15:31:53 | 6524 | 1515 | 188.5 |
| 15:33:26 | 1515 | 6435 | 193.1 |
| 15:33:26 | 6435 | 7375 | 189.2 |
| 15:33:26 | 7375 | 6524 | 191.7 |

After 93 seconds four accounts have traded about 760 tokens, and nobody has gained or lost more than five.

To see how many loops appear by accident, I kept all times and sizes and moved the pairs of accounts between trades of the same two hours. Every pair keeps its number of trades, only the order changes. In 200 shuffles the average share was 6% and the highest was 9%. I also tried a harder shuffle that breaks up the pairs and gives each seller a random buyer. It gives 10% on average and 13% at most. I ran the same tests, with 20 shuffles each, on the large accounts ranked 11 to 50 by turnover, in blocks of ten. Accounts that appear in step 1 or in the case of 797 and 1002 are left out of these blocks.

![Share of internal volume that came back, ring and controls](figures/returned_share.png)

One block, ranks 21 to 30, is above chance: 13% against 3%. I checked why. Accounts 2421 and 9543 only take. They send large orders that fill dozens of resting orders at the same moment. 1764 keeps quoting nearly the same size, and 8172 is almost always on the other side. When the large account turns around, it meets the same market makers and similar sizes again. This is what a false positive looks like here, and it is far below the 41% of the ring.

The settings matter, so I changed them.

![Share of ring volume in loops for different settings](figures/sensitivity.png)

With sizes within 2% the loops almost disappear (3% of the tokens). With sizes within 20% and one hour, 58% of the tokens are in loops, against 12% after shuffling. So the sizes inside a loop differ by a few percent, 7% in the median loop. A check for equal sizes finds the pair 58 and 8240 and misses these ten.

The time order also matters. If the trades of a loop may come in any order, 67% of the tokens are in loops, against 9% after shuffling. That is a weaker statement: it says the trades cancel out within 30 minutes, not that the same tokens came back.

Two more facts fit the same picture:

- Over the whole week the ten accounts traded 268,427 tokens with each other, and after netting only 502 stayed in new hands.
- Each of the ten ends the week with its own long or short position from all its trades, up to 5,849 tokens. Added together the positions are zero.

The ten also trade with everyone else. About a third of their turnover is with outside accounts, mostly large market makers, and those trades look ordinary to me one by one.

## Step 3. The pair 58 and 8240

All 474 trades happened between 24 September 00:00 and 25 September 23:20. Sizes run from 16.0 to 19.6 tokens. I took the trades two by two in time order. In all 237 couples the size is identical to the decimal and the direction is reversed. 98.7% of the trades happened within ten seconds of a five minute mark on the clock.

![Tokens account 58 holds from trades with 8240](figures/pair_inventory.png)

Account 58 made 2.67 in quote currency from the 474 trades before fees. That is no reason to trade for two days. The volume is tiny, 78,900 in quote currency, so if the goal was to inflate the market it did not work.

## How sure I am

| Case | Evidence | Why not higher |
|---|---|---|
| ten accounts | strong for coordination, good for wash trading | I do not know if one person controls them |
| 58 and 8240 | strong for one script running both sides | too small to matter for volume, could be a test |
| 797 and 1002 | weak | two episodes only |

797 and 1002 traded 543,710 in nine trades. On 24 September 797 bought 17,453 tokens from 1002 and sold 20,080 back to it 2.2 seconds later. It is a lot of money for nine trades, but two episodes can happen by accident between a fast trader and a large resting order. I would only watch them.

## Other explanations

One firm could own the ten accounts and use them for separate strategies. Then some trades between them are accidents. That explains why they meet, but not why the tokens return to the seller within minutes in matching sizes. Moving stock between accounts does not explain it either, because after a real transfer the tokens stay where they were sent.

They could be market makers who meet often. The control blocks contain accounts like that, and their tokens mostly do not come back.

The accounts may earn rebates or reach a fee level by volume. That would still be wash trading, but it would give a motive, and the fee table would show it.

The pattern may come from the way this dataset was prepared. The file has no order IDs, so I cannot exclude it.

## Limits

- I picked the thresholds after looking at the data. The sensitivity table shows what happens when they change, but a second week would be a better test.
- The loop count depends on which loops are taken first, so 41% is an estimate for these settings, not an exact amount of fake volume.
- The file has no fees, order IDs, account owners or deposits.
- I looked only at accounts that trade directly with each other. Accounts that offset each other through third parties are not covered.

## What I would ask for next

Account owners and login data for the twelve accounts, order IDs with placement times, their fee levels and rebates, whether self trade prevention was on, and one more week of trades. If the ten accounts belong to unrelated people, I would be wrong about the ring.

## Files

- findings/cases.csv: the three cases with strength, ordinary explanation and what would settle it
- findings/ring_loops.csv: every loop, trade by trade
- findings/ring_accounts.csv: turnover and net position of each of the ten
- findings/pair_round_trips.csv: the 237 couples
- findings/pair_screen.csv: the 51 pairs from step 1
- findings/return_by_group.csv and findings/sensitivity.csv: the numbers behind the first two charts

I used Claude Code to write the code and to draft this report.
