# Wash Trading Investigation: Report

## 1. Summary

Yes, the data contains strong signs of wash trading. I found two groups of accounts that trade with each other in a way that is very hard to explain by chance, and one more case that needs review.

| Case | Accounts | Trades | Value | Assessment |
|---|---|---|---|---|
| **1. Pair** | 58, 8240 | 474 | 78,900 | Strong evidence |
| **2. Ring of ten** | 248, 1515, 1818, 2935, 4476, 6435, 6524, 7375, 9812, 10189 | 1,623 | 2,539,978 | Strong evidence |
| **3. Fast return** | 797, 1002 | 9 | 543,710 | Needs review |

Cases 1 and 2 are about 0.6% of the weekly turnover. They are too small to be seen on a market chart, so I had to look at single accounts.

The trades show **how** the accounts behave. They do not show **who** owns them. So this is a well-supported suspicion, not proof.

## 2. Data

- 634,866 trades, 10,631 accounts, 21 to 27 September 2026.
- No missing values. 6,696 rows fully repeat another row. I kept them: there is no trade ID, and they may be parts of one order. Section 6 shows the result without them.
- No self-trades: no account is both buyer and seller. So any wash trading must use several accounts.
- There is a break in trading on 22 September, about 14:15 to 16:57.

## 3. Method

I asked two questions.

**When?** In wash trading, volume can grow while the price hardly moves. I looked at price and volume by hour and then measured how much volume each 1% price move needed.

**Who?** For every account with a turnover of at least 100,000, I took its five main partners and checked three things:

- what share of the account's turnover comes from this partner;
- what share of the partner's turnover comes from this account;
- how much of the volume came back.

A pair is suspicious when the partner is important to **both** accounts. If only one share is large, it is usually a small account that trades with a big market maker, and that is normal.

To find groups, I then checked all partners, not only the five main ones. I call a partner **strong** if the two accounts made at least 20 trades and each makes at least 5% of the other's turnover. An account belongs to a ring if it has at least five strong partners.

## 4. Findings

### 4.1. When: large traders, not wash trading

![Price and volume](figures/1_price_and_volume.png)

Volume and price range usually grow together (correlation 0.85). Out of 379 finished steps of 1%, 39 needed at least three times the usual volume.

![Volume per 1% price move](figures/2_volume_per_1pct.png)

I checked the four strongest steps. Only 8-13% of the volume came back to the same partner, so it really changed hands. The main players in these steps were two large traders:

- **5010** bought almost 1.2 million on 23 September and was selling two days later.
- **5389** bought and sold about 2.3 million in one evening. It had 206 partners and sold at a lower price than it bought. I cleared this suspicion.

### 4.2. Who: one table shows all three cases

690 of the 10,631 accounts make 93.6% of the turnover. The cutoff uses total turnover, not trade size, so accounts that make many small trades stay in.

![Cutoff](figures/3_cutoff.png)

In a usual pair, the smaller of the two shares is 0.2%, and it is above 1.3% in only 5% of pairs. I kept pairs where both shares are at least 5%. This left 39 rows, and all three cases are in them.

### 4.3. Case 1: accounts 58 and 8240

- They made 474 trades with each other, on 24 and 25 September only.
- The trades form 237 groups of two. In **all 237**, the second trade returns exactly the same amount.
- Most trades come 5 minutes after the previous one.
- On these two days, almost 80% of their turnover was with each other.
- The final position between them is zero.

![Timing of the pair](figures/4_pair_timing.png)

### 4.4. Case 2: a ring of ten accounts

- Each account has 7 to 9 strong partners in the ring. No other account has more than two.
- 68% of their turnover is inside the ring.
- Each account traded 44 to 72 thousand units inside the ring, but its position changed by no more than 250 units.
- No trade inside the ring is below 22 units, while in the whole market 54.5% of trades are.

In a single pair the volume does not always come back, because it goes on to a third account. This is why the ring has to be measured as a whole.

![Bought and sold inside the ring](figures/5_ring.png)

### 4.5. Case 3: accounts 797 and 1002

On 24 September, 1002 sold 17,453 units to 797 and 2.2 seconds later bought 20,080 units back. On 22 September there was a similar episode, but only part of the volume came back.

At the same moment 1002 also bought from other accounts, so it may have been closing a position after a large sale. There are only two episodes. I do not call this wash trading. One trade in this case is a repeated row, see section 6.

### 4.6. Other observations

These are not wash trading, but they are worth checking.

- **Account 679:** on 27 September it bought for 445 thousand and 30 seconds later sold almost the same amount at a slightly lower price. It traded with dozens of accounts through the open order book.
- **Price jump on 22 September:** the price rose by almost 11% in 20 minutes and lost most of it in about an hour. 714 accounts were actively buying, so it looks more like a reaction to news than the work of one group. The data cannot confirm this.

## 5. Possible false positives

Some pairs passed the first filter, but I do not flag them.

| Pairs | Why not |
|---|---|
| 4661 and 6159, 1295 and 6159, 3869 and 6159, 5007 and 5010, 5010 and 7936 | Most of the volume went one way, so it really changed hands |
| 544 and 7936, 5212 and 7244, 2284 and 6216 | The volume came back, but it is no more than 22% of their turnover. This looks like a trader or a bot and a market maker |

Equal buying and selling is not a sign of wash trading on its own: almost half of the active accounts trade this way.

## 6. How strong is the evidence?

| Statement | Confidence |
|---|---|
| The accounts in cases 1 and 2 are coordinated | **High** |
| This is wash trading | Likely, but we need to know the owners |
| They wanted to mislead the market | Cannot be determined from this data |

**Other explanations.** These may be accounts of one firm, or a bot test. This would explain the links between them. But if there is one owner, trades between these accounts can still be wash trading.

**Thresholds.** I chose them myself, so I tested other values:

- with a cutoff of 50,000 the result is the same, but with 200,000 the pair 58 and 8240 is lost;
- with three main partners instead of five, only a part of the ring is visible;
- with a minimum share of 3% the cases are the same, with 8% half of the ring is lost.

The result is stable, but not for every value. So the main evidence is the check of each case, not the threshold.

**Repeated rows.** I also removed all fully repeated rows and compared the cases.

| Case | All rows | Without repeated rows |
|---|---|---|
| 1. Pair | 474 trades, 78,900 | no change |
| 2. Ring of ten | 1,623 trades, 2,539,978 | no change, the same ten accounts |
| 3. Fast return | 9 trades, 543,710 | 8 trades, 472,891 |

In case 3 the repeated row looks like a real second trade. With it, account 797 bought 20,079.9 units in one order and sold exactly 20,079.9 units 2.2 seconds later. Without it, 797 bought only 12,529.9.

## 7. Limitations

- **No information about the owners.** A shared owner, IP address or source of money would confirm or clear the suspicion. Only the exchange has this data.
- **No orders or order book.** I cannot see if opposite orders were placed at the same time.
- **Only one week and one trading pair.** I cannot see if the pattern repeats.
- **Single wash trades can be missed.** The method finds accounts that trade with each other many times.

## 8. Next steps

1. Check if the 12 accounts in cases 1 and 2 share an owner, IP address or source of money.
2. Look at other weeks: does the pattern repeat?
3. Review the two episodes of 797 and 1002 with order data.

## Sources

- [Moscow Exchange: guide on wash trading (in Russian)](https://fs.moex.com/f/20122/pl-wash-trading.pdf)
- [Chainalysis: wash trading in crypto markets](https://www.chainalysis.com/blog/crypto-market-manipulation-wash-trading-pump-and-dump-2025/)
