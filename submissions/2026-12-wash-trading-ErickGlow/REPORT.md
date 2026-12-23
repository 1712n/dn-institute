# Wash Trading Investigation - Challenge #1236

Author: Viacheslav Lazarev (GitHub: ErickGlow)
Dataset: one week of trade executions for a single pair, 2026-09-21 00:00 to 2026-09-27 23:59 UTC.
634,866 trades, 10,631 accounts, 45.3M base volume (~ 429M quote).

## 1. Summary

The data does not look like a market where a large share of the volume is fake. Volume follows volatility closely, and there are no trades where taker and maker are the same account. However, a few small, isolated patterns cannot be explained by normal trading and should be investigated further.

| ID | Accounts | What happens | Confidence |
|---|---|---|---|
| F1 | 58 - 8240 | 474 trades in 48 h on a ~5-minute clock. Same-size trades reverse each other, the pair inventory never exceeds 19.6 base, both accounts finish the week exactly flat, and both lose money. | High |
| F2 | 679 | In the last 29 minutes of the dataset the account bought 97,094.3 and sold exactly 97,094.3 as taker. That is 91% of market volume in that window, at a loss of 2,650 quote. | Medium |
| F3 | 273, 951, 1424, 1698, 5688, 6155, 6176, 8826 | Eight maker accounts with practically identical behaviour and synchronized orders, very likely one operator. 403 trades between them. | Medium (common control), Low (intentional wash) |
| F4 | 1126, 2335, 3192, 4823, 8635, 8665, 9260, 10407, 10503 | Nine small taker accounts that trade on the same side in the same millisecond. 696 trades between them. | Medium (coordination), Low (wash) |

By volume, the confirmed wash pattern (F1) is tiny: 0.02% of the pair's volume. The value of the finding is the pattern, not its size. Section 5 lists the accounts that look unusual but have a plausible legitimate explanation.

Structured findings: [`findings/findings_summary.csv`](findings/findings_summary.csv).

## 2. Data and assumptions

Columns: `time_exchange, price, base_amount, taker_side, user_taker_id, user_maker_id`.

- `taker_side = BUY` means the taker bought and the maker sold, and vice versa. From this I derive `buyer` and `seller` for every trade.
- Fills that share a taker id and timestamp are treated as one taker order that swept several price levels (up to 246 fills share one millisecond).
- Account id `0` appears in 8 trades as taker. It may be a system or liquidation account. I kept these rows but did not analyse the account.
- There is no order-book, cancel or fee data, and no KYC, IP or device data. Every conclusion below is about trading behaviour only. Common ownership cannot be proven from this data, only suggested.

## 3. Methodology

I looked for the economic signature of wash trading: volume that transfers no risk. The same beneficial owner ends up where it started, usually paying fees or spread. I used several independent detectors so that each finding is supported by more than one signal.

1. Self-trades: taker id equals maker id. -> 0 trades.
2. Account profile: gross volume, net position, taker share, mark-to-market PnL, number and concentration of counterparties.
3. Pair analysis: for every account pair with >= 20 trades (4,680 pairs):
   - *matched reversal share:* the share of consecutive trades where the next trade has the opposite direction and the same size (+/-1%);
   - *inventory ratio:* the maximum absolute cumulative position between the two accounts divided by gross volume. Wash pairs stay near zero;
   - *cadence:* the coefficient of variation of time gaps. Scripted activity is regular;
   - a combined `wash_score` = reversal share x (1 - inventory ratio) x 1/(1 + gap CV) x log10(trades).
4. Matched round trips: two opposite trades of the same pair and size within 60 s.
5. Flat taker sessions: account-days where the account's taker buys and sells net to zero (+/-0.05 base), together with the account's share of market volume during that session.
6. Common-control signals:
   - *profile clustering:* standardized features plus an hourly activity correlation above 0.9;
   - *synchronized orders:* the share of an account's taker orders that happen in the same millisecond and on the same side as another account's.
7. Market context: hourly volume compared with the hourly price range.

## 4. Findings

### F1 - Accounts 58 and 8240: scripted round trips (High)

![timeline](figures/pair_58_8240_timeline.png)

Evidence:
- Clock-like timing. Between 2026-09-24 00:00:04 and 2026-09-25 23:20:03 the pair traded 474 times. The median gap is 300.9 s with a coefficient of variation (CV) of 0.50. For pairs with >= 100 trades the median CV is 3.9, and this is the only such pair with a CV below 0.6 ([cadence histogram](figures/pair_58_8240_cadence.png)).
- Same size, opposite direction. 51.6% of consecutive trades reverse the previous one with the same size, for example 19.1 -> 19.1, 19.3 -> 19.3, 19.5 -> 19.5. Almost every second trade closes the previous one. Among the 710 pairs with >= 100 trades, the median of this metric is 0.0. Only 4 pairs exceed 0.2, and this pair is the only one that combines it with regular timing and near-zero inventory ([scatter](figures/pair_scatter.png)).
- No risk transfer. The pair moved 8,461.2 base (78,900 quote), but the cumulative position between them never exceeded 19.6 base (0.23% of gross). They finish at exactly 0.0.
- Both lose. Over the week both accounts are flat to floating-point precision (net position ~1e-13), and both lose money: 58 loses 1,383 quote (-84 bps) and 8240 loses 544 quote (-33 bps). There is no profit motive between them.
- Mirrored accounts. The two accounts look like twins: 630 vs 629 trades, 17,528 vs 17,460 gross, 95 vs 100 counterparties, and the pair accounts for 48% of each account's volume. Outside the 48-hour window both trade a small, normal-looking amount (~ 155 trades each), which may be cover activity.
- Prices at market. The pair's trades print at the prevailing price (median deviation 0 bps), so this looks like volume generation rather than price manipulation.

Alternative explanations considered:
- *Two independent market makers trading against each other:* unlikely. Two unrelated market makers would not produce exact size matches on a fixed 5-minute schedule, would not keep their mutual inventory below 20 base, and would not both lose money.
- *A test of an exchange or API integration:* possible. A test bot would produce the same footprint. This is still worth confirming with the exchange.

Recommended next steps: check KYC, IP, device and funding links between 58 and 8240; review order placement and cancels at the order level; check whether the accounts received volume-based rebates, tier upgrades or competition rewards on 24-25 September.

Trades: [`findings/pair_58_8240_trades.csv`](findings/pair_58_8240_trades.csv).

### F2 - Account 679: flat taker burst at the end of the week (Medium)

Account 679 is a pure taker (100% taker volume) that usually executes in 30-second steps. On 2026-09-27, between 23:27:54 and 23:56:24 UTC, it:

| Time (UTC) | Side | Base | VWAP |
|---|---|---|---|
| 23:27:54-23:28:19 | BUY | 51,246.8 | 9.68 |
| 23:41:25-23:41:51 | SELL | 51,246.8 | 9.64 |
| 23:55:42 | BUY | 45,847.5 | 9.713 |
| 23:56:12 (+30.0 s) | SELL | 45,847.5* | 9.694 |

\* 45,833.3 at 23:56:12 plus 14.2 at 23:56:24.

- Buys and sells net to exactly 0.0 base (97,094.3 each way).
- The account was 91% of market volume in that 28.5-minute window.
- Realised loss: 2,650 quote (it crossed the spread four times and was flat at the end).
- The account was flat for the day; on previous days it had normal directional activity.

Why this is only Medium: flat taker days are common in this market (170 of 1,282 account-days with >= 5,000 taker volume are exactly flat, and many are profitable day trades). The counterparties are 65 different makers, so this is not a closed loop between known accounts. What makes 679 stand out is the combination: it was flat, it lost money, it dominated the market's volume, and the timing was minutes before the daily and weekly close, when volume statistics are usually snapshotted.

Next steps: check whether any of the 65 makers are linked to 679, and whether daily volume at 00:00 UTC is used for rankings, listings or incentives.

All flat sessions: [`findings/flat_taker_sessions.csv`](findings/flat_taker_sessions.csv).

### F3 - Eight maker accounts with one fingerprint (Medium / Low)

![cluster](figures/cluster_hourly_profiles.png)

Accounts 273, 951, 1424, 1698, 5688, 6155, 6176 and 8826:
- each has 20.9k-21.5k trades, 410k-418k gross volume, ~7% taker share, median size ~ 15 base, ~3,200 counterparties, a near-zero net position and PnL within +/-0.8 bps;
- their hourly activity curves overlap almost perfectly (figure above);
- two independent methods find exactly the same 8 accounts: profile clustering and same-millisecond same-side taker co-trading (pairwise 37-46%);
- inside a single taker sweep their quotes are filled at adjacent price ticks, as if one quoting engine spread its ladder across several accounts.

Together they account for 3.6% of all volume. Between themselves they traded 403 times (8,528 base, 0.02% of volume), spread evenly across all pairs of members.

Interpretation: this is most likely one market-making operator using sub-accounts. If so, the 403 internal fills are self-trades by beneficial owner, probably caused by missing cross-account self-trade prevention rather than intentional wash trading. The internal volume is small, and the group's main activity is ordinary liquidity provision against 3,000+ counterparties.

Trades: [`findings/cluster_1_intra_trades.csv`](findings/cluster_1_intra_trades.csv), members: [`findings/profile_clusters.csv`](findings/profile_clusters.csv).

### F4 - Nine synchronized small takers (Medium for coordination / Low for wash)

Accounts 1126, 2335, 3192, 4823, 8635, 8665, 9260, 10407 and 10503:
- 37-53% of each pair's orders fall in the same millisecond, and 99.9% of those are on the same side;
- similar activity (1.3k-1.9k trades, 14k-21k gross) and sizes (10-12 base);
- they consistently lose money (median -70 bps) and trade against the same large makers (mostly 10416);
- 696 trades between members.

They trade *in the same direction at the same time*, so this is not wash trading in the classic sense. It looks like one strategy run across several accounts, or a copy-trading or signal service. It matters because volume from many "independent" accounts may be counted as organic participation, for example in user-count metrics or airdrop or incentive farming.

Members: [`findings/synchronized_taker_groups.csv`](findings/synchronized_taker_groups.csv).

## 5. Reviewed and not flagged (likely legitimate)

| Account(s) | Why it looked suspicious | Why I did not flag it |
|---|---|---|
| 6233 | 12.3% of all volume, flat over the week | Classic market maker: ~2,800 counterparties, 47% taker / 53% maker, earns +13 bps. Profiting from many counterparties is the opposite of wash trading. |
| 7244, 544, 9543, 7317 | Large taker volume, flat over the day | 100-1,000 counterparties each and mixed PnL; consistent with arbitrage or hedging against other venues. |
| 797 - 1002 | Mutual top counterparties, 20k-base trades in both directions 2 s apart (24 Sep 01:52:46-48) | The window is a market-wide burst: dozens of takers sweep the book in the same seconds and the price jumps ~50 bps. Both accounts are active MM/arbitrage participants reacting to an external move. |
| 5968 - 7572 | 7572 was active only 14 minutes, 71% of its volume against 5968, a 99k block 41 bps below market | One-sided large blocks (5968 sold 99,122 after buying 42,673) look like a liquidation or OTC-style fill rather than offsetting volume. It needs order-book data. |
| Matched round trips in general | 1,245 same-size reversals within 60 s | They total 0.48% of volume, are spread across many unrelated pairs, and mostly come from sweeps that hit the same maker on the way in and out. |

Market-wide check. Hourly volume correlates with the hourly price range at 0.86 ([figure](figures/volume_vs_range.png)). Large fake volume usually breaks this relationship: high volume without price movement. The 22-23 September spike in volume coincides with the largest price moves of the week.

## 6. Limitations

- Account ids only: common ownership is inferred from behaviour, not proven.
- No order book: I cannot see spoofing, layering or whether prices were away from the best bid and offer, only the trade price compared with nearby trades.
- No fees or rebates: the "both lose money" argument uses gross PnL. With maker rebates, a wash pair may even be profitable, which would strengthen the motive.
- One week, one pair: cadence and size patterns could be part of a longer schedule. Activity on other pairs, for example the opposite leg of an arbitrage, is not visible.
- The thresholds (+/-1% size, 60 s, 0.9 hourly correlation, 40% co-trading) are judgment calls. The CSVs contain the raw metrics for all pairs and accounts, so the results can be re-ranked with other thresholds.

## 7. Reproducibility

```bash
pip install -r requirements.txt
python analysis.py --data /path/to/xms-challenge-data.csv --out .
```

The run takes under a minute on a laptop and regenerates everything in `findings/` and `figures/`. `findings/findings_summary.csv` is the analyst's summary of the detector outputs.

## 8. AI usage

I worked with an AI assistant (Claude) as an analysis partner: it helped write the pandas code, suggested candidate detectors and drafted parts of the English text. I reviewed every flagged account and trade window myself, decided which patterns were suspicious and which had a legitimate explanation, and checked the numbers in this report against the script output.
