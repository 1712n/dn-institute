# Wash trading investigation: one trading pair, 21–27 Sep 2026

## Summary
The data contains **no clear, strong evidence of wash trading**. It contains a few **weak-to-moderate signals** that justify a closer look at a small group of accounts, mostly around account **10416**. Most of the volume looks like market-maker flow, and I do not want to label it as manipulation on this data alone.

| Item | Value |
|---|---|
| Trades | 634,866 (21 Sep 00:00 – 27 Sep 23:59 UTC) |
| Notional volume | about $429M, 10,631 accounts, price range 8.52–10.95 |
| Self-trades (taker = maker) | 0 |
| Top-1 / top-5 / top-10 account share of volume | 12.2% / 23.5% / 32.1% (both sides counted) |
| Matched round trips (see below) | 1,498 round trips (two trades each), about $2.3M counting both legs, 0.54% of volume |
| Trades with a fixed ~$400 notional | 38,221 trades, 3.6% of volume |

![Hourly volume](out/hourly_volume.png)

## Method
Run `python analysis.py trades.csv out`. Steps:
1. **Normalise** each trade to buyer and seller. Notional = price × base amount.
2. **Round trips.** A trade where X buys from Y, followed within 60 s by a trade where Y buys from X, with size within 2% and price within 0.2%. This is the classic back-and-forth pattern. Each trade is used at most once, and a new trade closes the oldest compatible open one. Round-trip volume includes both legs.
3. **Pair balance.** For each pair of accounts, 1 − |net base position change| / total base traded. A value near 1 means the pair ends flat.
4. **Fixed notional.** Share of the pair's trades with notional between $399 and $401 (a bot-like clip size).
5. **Concentration.** What share of an account's volume goes to one counterparty.
6. A transparent score for pairs with at least $100k and 20 trades: 0.35 balance + 0.30 round trips + 0.15 fixed notional + 0.20 concentration. The weights are my judgement, not a fitted model. The score is only for ranking, not proof.
7. I also checked block trades above 15,000 base units against the rolling median price of 501 trades (250 on each side), looked for blocks reversed by the same pair within an hour, and checked per-account net-to-gross position.

## Findings

### 1. Account 10416 (strongest lead, still moderate)
- 90,705 trades, $20.4M, and **99.98% of its volume as maker**. In a week it was a taker only once (about $4.6k).
- It is in the three top-scoring pairs (with 965, score 0.72; 1017, 0.71; 7244, 0.66) and in the 10th (with 416).
- A large part of its flow is **fixed ~$400 clips**: 6233 alone has 2,402 such trades with 10416, and 1017, 416 and 9261 are mostly or entirely of this size against it.
- Pair 965–10416: 3,048 trades, balance 0.998, 79 matched round trips.
- Pair 1017–10416: 694 trades, balance 0.95, 50 round trips, 84% of trades at the fixed $400 clip.
- Why it is suspicious: one passive account that never takes liquidity and trades repeatedly the same clip size with a few accounts in both directions.
- Why it may be legitimate: this is also exactly how a market maker quoting a fixed-size ladder looks, and the counterparties may be takers or arbitrage bots hitting the quotes.

### 2. Pairs with round trips (small in volume)
Pairs with the largest round-trip volume: (2224, 2284), 32 round trips, about $97k; (2224, 6233), 7, about $89k; (6233, 10416), 86, about $68k; (2, 2284), 17, about $51k. Together they are far below 1% of total volume, so even if all of them are wash trades they would not explain the market's volume. Account **2284** is in several pairs with round trips (with 2, 2224, 6216, 7224) and is 97.6% maker, which makes it a second account to review.

### 3. Account 6233
The largest account: $105M (12.2% of the volume counted on both sides), balanced between taker and maker, net position about 1.8% of gross. Very high activity and no net exposure is typical for a market maker or an arbitrage bot, and it also fits wash trading. I treat this as **not conclusive**; 6233 is the main counterparty of the flagged accounts, so what 6233 is matters for the whole picture.

### 4. Block trades
Of 43 trades above 15,000 base units, none was far from the local price (the largest deviation was 0.6%, 42 of 43 under 0.5%), so I do not see price painting in them. One sequence deserves a look: account 5968 bought 42.7k units from 7572 at 12:52 on 22 Sep and sold 99.1k units to the same account at 13:04, 12 minutes later, with a price move of only 0.1%. It is only two trades, so it is a lead, not a conclusion. A second case: on 27 Sep 679 bought about 15.5k units from 7936 and sold the same size back 30 seconds later, 0.22% lower, just outside the round-trip price filter. The full list is in `out/block_trades.csv`.

![Pair balance](out/pairs_balance.png)

## Alternative explanations and false positives
- **Pair balance is weak evidence here.** Among the 490 pairs with at least $100k and 20 trades, the median balance is 0.80 and 135 pairs (28%) have a balance above 0.9. Two accounts that trade often in both directions look balanced by chance. I kept it in the score with a high weight only because round trips and concentration support it, so treat the score as a ranking only.
- **Fixed-size trades** can come from a market maker or an execution algorithm. That is the main alternative for 10416.
- **Market makers** naturally have high volume and almost no net position.
- Trades that share a millisecond and taker (about 404k rows) may be fills of one order. The data has no order IDs, so I cannot check this; if so, the trade count overstates the number of orders.

## Limitations
- One pair, one week, no order book, no order IDs, no fees, no cancel data. Real spoofing and layering cannot be seen.
- Account IDs are anonymous: I cannot link several IDs to one entity, so wash trading through a group of accounts is not visible in a pair view.
- I do not know the fee model, the maker rebates, or any trading competition. Rebates or competitions would explain wash-like behaviour.
- The thresholds (60 s, 2%, 0.2%, $100k, weights) are choices, not calibrated on labelled data.

## What I would do next
1. Pull order-level data for 10416, 2284, 6233, 965, 1017: cancel rate, order sizes, time to cancel.
2. Check on-chain and KYC links between these IDs, including funding and withdrawal addresses.
3. Test whether the fixed $400 clip follows a fee tier or a rewards threshold.
4. Compare with other pairs on the same venue to see whether the 10416 pattern is unusual.

## Files
- `analysis.py`: the code (pandas, numpy, matplotlib).
- `out/suspicious_pairs.csv`: 50 top-scoring pairs with all metrics.
- `out/top_accounts.csv`: 50 largest accounts with maker share, net-to-gross and the best pair score.
- `out/block_trades.csv`: the 43 block trades with their distance from the rolling median.
- `out/pairs_balance.png`, `out/hourly_volume.png`: charts.
