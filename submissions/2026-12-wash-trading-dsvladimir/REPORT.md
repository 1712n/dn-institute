# Statistical Analysis of Exchange Trades

[Inca Digital challenge #1236](https://github.com/1712n/dn-institute/issues/1236) · 21–27 September 2026 · dsvladimir

[Analysis notebook](Inca-XMS-4.1.ipynb) · [Account review list](findings/review_en.csv) · [Execution evidence](findings/executions.csv)

## Decision

Request order histories and ownership records for **12 accounts**. Two accounts repeatedly reversed trades with each other on a five-minute schedule. Ten others traded in short, size-matched cycles. Both patterns are consistent with potential wash trading. The execution tape cannot establish common ownership, intent or the fraction of turnover that was artificial.

| Scope | Executions examined | Executions in selected events | Events | Selected base volume |
|---|---:|---:|---:|---:|
| 58 and 8240 | 474 | 474 | 237 round trips | 8,461.2 |
| Ten-account network | 1,623 | 1,495 | 414 cycles | 244,437.6 |
| **Combined** | **2,097** | **1,969** | **651** | **252,898.8** |

Selected events represent **0.558%** of the week's 45,302,999.9 base units. Each fill counts once. The evidence CSV retains 128 additional network fills for audit. Filter to `event > 0` to reproduce the numerator and group by both `pattern` and `event` to reconstruct events. The estimate excludes all other leads.

## How accounts entered the investigation

The dataset contains 634,866 executions for one pair. I inferred buyer and seller from the taker side. No execution has identical maker and taker IDs. Matching across distinct accounts remains possible. I retained 6,696 repeated six-field records because separate partial fills may look identical. Removing repeats preserved the leading pair and the network membership.

For each pair trading at 20 or more distinct timestamps, I divided bilateral base volume by each account's total base turnover and ranked pairs by the smaller fraction. This limits the influence of a small trader who frequently encounters a large market maker. As a counterexample, the busiest pair, 6994 and 10416, traded 13,406 times but accumulated a bilateral imbalance of 41,959 base units on turnover of 53,901.4.

## 1. Accounts 58 and 8240 reversed every bilateral trade

The pair accounted for 48.27% and 48.46% of the two accounts' respective turnover. In chronological order, each consecutive two-fill episode reversed the first transfer exactly. The taker changed in 106 of 237 episodes. Prices changed in every episode, so the participants faced execution risk.

On 24 September, 8240 bought 19.1 from 58 at 9.2404 and sold 19.1 back at 9.2900 about five minutes later. See source lines 396323 and 396743, counting the header as line 1.

A Fourier scan of one-second execution counts across periods from 30 to 1,800 seconds found a dominant 300-second period. All 474 bilateral fills were within 12 seconds of a five-minute boundary. A uniform phase gives 24/300 = 8%. The remaining market outside both cases measured 8.31% and the ten-account network measured 8.01%. The frequency came from the same sample, so this is a descriptive comparison.

![The pair peaks at 300 seconds and clusters around five-minute boundaries. The network follows the market reference.](figures/clock.png)

Scheduled execution can explain timing. The repeated choice of the same counterparty and exact reversal of size warrant checking order arrival times, exposure to other resting orders and account control. Similar timestamps and prices also occur in unrelated fills, so feed batching deserves separate review.

## 2. A ten-account network repeatedly closed short cycles

**Accounts** — 248, 1515, 1818, 2935, 4476, 6435, 6524, 7375, 9812 and 10189.

I retained relationships with at least 3% mutual turnover share and 20 distinct timestamps, then repeatedly removed accounts with fewer than five remaining neighbors. The same ten accounts survived at 1.5% with 15 timestamps and 4% with 25. All 45 possible pairs traded. Each participant's internal buy and sell counts matched, and each individual net imbalance was below 0.5% of internal turnover. Aggregate internal balance would be zero by construction.

I traced seller-to-buyer cycles of three to five distinct accounts spanning at most 30 minutes. The largest leg could be at most 1.25 times the smallest. A greedy selection favored short spans and prevented reuse of executions. The arrows below describe transfers, independent of execution order.

**Example from network event 1** — 4476 → 9812 → 6435 → 7375 → 248 → 4476. The five legs ranged from 99.7 to 106.5 units. Source lines 772, 1076, 1223, 1227 and 1992 identify the fills. The cycle closes in account space while leaving small quantity differences.

![Internal fill counts for each pair and coverage under daily and half-hour quantity permutations.](figures/loops.png)

**Could a dense network produce this result mechanically?** I kept times and counterparties fixed, shuffled quantities within half-hour blocks and repeated cycle selection. The largest coverage in 500 draws was 488 fills, compared with 1,495 observed. Shuffling breaks account-specific sizing conventions too. Shared lot rules could therefore explain some of the gap.

Two additional checks probe inventory management. Reordering intact fills within half-hours left final balances unchanged but raised typical intermediate exposure. Observed exposure was about 11.5% below the shuffled median. After removing all internal trades, opposing external flows offset 38.79% of gross account-level net flows in five-minute bins, compared with a 28.91% median after shifting each account within hours. Coordinated inventory management or shared hedging could generate both effects. Request strategy mandates and external hedge records alongside ownership data.

## 3. Other leads and evidence against overclassification

| Priority | Accounts | Evidence and competing explanation |
|---|---|---|
| Medium | 3044 and 10228 | 60 opposite-side episodes with 3044 first and sizes within 1%. No direct trades. Cross-account hedging is plausible. |
| Medium | 679 | 91% of base volume during its active interval and a session loss of 2,650.17 quote units before fees. Removing repeats changes the flat closing position. Check rebates and feed quality. |
| Low | 51 distinct IDs in the [review list](findings/review_en.csv) | Shared lots, synchronized signals, copying or short reversals can reflect automated execution. Check counterparties before escalation. |

For the first lead I aggregated simultaneous fills by taker and side, then searched for opposing events of at least 100 units within five seconds and 5% size tolerance. All 60 matches survived tightening the size tolerance to 1%. Shifting the second series by 10–300 whole seconds in either direction produced no matches. Selection of the top pair and dependence between shifts limit inference. Synthetic tests at 2% size noise recovered 98.7% of injected pairs at two seconds and only 1% at six seconds. The time cutoff can miss genuine links.

For rapid reversals, ten of 168 eligible accounts passed a 5% Benjamini–Yekutieli correction after within-day permutations of signed sizes. This correction covers only that test family. Account 1424 also belongs to a synchronized group and counts once. The register contains 66 unique IDs. Priorities represent judgments about follow-up, without calibrated probabilities of wrongdoing.

## Did prices move systematically?

I compared taker-signed price changes at 1, 5, 30 and 60 seconds with same-hour, same-side controls within 10% of size. I required a fresh subsequent print no more than two seconds stale at the horizon. The chart shows median paired differences in basis points. “Leader” denotes 3044.

![Small or inconsistent price differences for the pair and network. Account 3044 shows a larger but unstable 30-second decline.](figures/markouts.png)

The network stayed within half a basis point of controls. The pair changed sign between five and 30 seconds. For 3044 the 30-second median was −8.92 basis points across only 35 usable comparisons, with daily medians from −30.10 to +68.86. Reused controls, stale-price exclusions and overlapping windows limit interpretation. Evidence for systematic price manipulation is weak.

## What would change the assessment?

Independent owners, documented scheduling and competitive fills against an open order book would reduce concern. Common control, repeated order placement that targets a related resting order, or volume incentives covering execution losses would strengthen it. The sample covers one week and lacks order IDs, queue positions, cancellations, fees, ownership and off-venue positions. Confirm the patterns on a fresh period with the thresholds fixed before extending the volume estimate.

## Reproduction

Open [Inca-XMS-4.1.ipynb](Inca-XMS-4.1.ipynb) in Jupyter or upload it to Google Colab. The [Russian version](Inca-XMS-4.1-RU.ipynb) provides the same analysis. For local execution, start in the submission directory with Python 3.11 in a clean environment.

```bash
python -m pip install -r requirements.txt
python -m jupyter lab Inca-XMS-4.1.ipynb
```

Run all cells in order. The notebook downloads the [challenge CSV](https://drive.google.com/file/d/1TvQLS_0W6YV-oW1-b-FYUP-H0pt9Pjlh/view) and verifies its SHA-256 digest. If Drive limits automated access, save the original file as `xms-challenge-data.csv` in the working directory. The notebook regenerates CSVs and plots in `findings/`. The three images in `figures/` are copies of the corresponding generated PNGs. The account register references notebook sections. The notebook also identifies the public submissions that informed supplementary checks in sections 12 and 19–23.
