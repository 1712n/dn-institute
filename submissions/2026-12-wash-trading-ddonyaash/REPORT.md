# Wash trading investigation, issue #1236

## Summary

The tape contains two groups of accounts whose trading looks like wash trading. Both are flagged for review, not as final verdicts.

R1 is a ring of 10 accounts (248, 1515, 1818, 2935, 4476, 6435, 6524, 7375, 9812, 10189). Every one of the 45 possible pairs inside the ring traded, and each member did 64 to 74 percent of its weekly volume with the other nine. That is about 15 times more than random matching gives. Over the week the ring traded 268,427 base units with itself in 1,623 trades. Taken one by one, the members end the week with open positions between -5,433 and +5,849. Added together they end at exactly 0.0. None of 20,000 random groups of similar accounts came within 0.05 of zero. Inside the ring each member also gives back almost exactly what it takes: its net position from trades with the other nine is at most 0.49 percent of its internal volume.

P1 is the pair 58 and 8240. From 24 September 00:00 to 25 September 23:20 they traded 474 times with each other on a five minute clock. Every size they used was traded the same number of times in each direction, so the pair's net is exactly zero.

Together the two cases are 2,097 trades and 276,889 base units, about 0.6 percent of the week's volume. Wash trading inflates the volume of R1 and P1 members themselves (48 to 74 percent of their volume), but it does not move the market much. The rest of the tape looks like ordinary trading, and nothing else passed the screens.

Separately from wash trading, section 3.6 flags two small groups of accounts that never trade with each other but send large market orders in the same direction within minutes, more than once: S1 (1096, 2128, 3931, 9048) and S2 (3326, 4140). It also flags a pair, M1 (3044 and 10228), whose position changes run against each other although they never trade together: 10228 answers 3044's market orders 2 to 3 seconds later with opposite orders of the same size. These patterns point to common control or a shared signal. They are listed as other suspicious activity, not as wash trading.

The main tool is new for this task. I treat the tape like a basket x product matrix, compress the account x account co-trading matrix with SVD and cluster the embedding. A second, independent clustering of behavioural profiles is used as a cross check, and two published detectors are re-implemented and run on the same tape (section 3.7).

## 1. Data

| item | value |
|---|---|
| trades (rows) | 634,866 |
| period | 2026-09-21 00:00:02 to 2026-09-27 23:59:10 (UTC as given) |
| accounts | 10,631 |
| base volume | 45,303,000 |
| quote volume (price x size) | 429,234,829 |
| price range | 8.52 to 10.95 |
| self-trades (taker = maker) | 0 |
| exact duplicate rows | 6,696, kept (identical fills from one order sweeping one maker) |
| invalid rows | 0 |
| longest gap without trades | 162 minutes, on 22 September |

Buyer and seller come from `taker_side`: on BUY the taker buys from the maker. There is no order book, no cancels and no account metadata, so everything below rests on who traded with whom, when, at what size and at what price. `findings/00_data_quality.csv` has the full list.

## 2. Approach

Wash trading needs accounts that trade with each other more than chance would allow, and whose trading does not change who owns what. I look for the first property in two independent ways. The second property is tested only after a group is found, so it does not shape the search.

**Expected volume.** For every 5-minute bin and taker side, a taker's volume is split across the other makers active in that cell in proportion to their maker volume. The taker itself is left out, because the venue has no self-trades. Summed over the week this gives the expected volume E(i, j) for every pair if counterparties were assigned at random among the accounts that were actually trading at that moment. Lift is observed over expected.

**View 1, who trades with whom (counterparty embedding).** This is the method from the product clustering seminar: there, a basket x product matrix was compressed with TruncatedSVD to get product embeddings, and the embeddings were clustered. Here the matrix is account x account, and each cell is the positive part of log((O + 1) / (E + 1)), the same idea as positive pointwise mutual information. Accounts that over-trade with the same partners get similar rows, so after SVD (32 components, rows normalised to unit length) they sit close together. HDBSCAN then finds dense groups without being told how many to look for, and it leaves isolated accounts as noise. The 1,949 accounts with at least 30 trades are embedded. They account for 95.9 percent of volume on both sides. Smaller accounts still count in the expected volume.

A cluster is flagged if it has 3 to 200 members, its median member trades at least 25 percent of its volume inside the cluster, and the cluster trades with itself at least 5 times what random matching gives. These cut-offs were fixed before looking at any cluster.

**Pair screen.** Clustering cannot return a two-member group, so pairs get their own test. Every pair of embedded accounts with at least 10 trades (9,320 pairs) is tested against its expected trade count with a one-sided Poisson test. The Bonferroni correction counts every pair of the 1,949 embedded accounts (1,898,326 pairs), not only the pairs that passed the trade-count filter. A pair is flagged if the lift is at least 5, the corrected p is below 0.01 and the pair is at least 5 percent of each account's volume.

**View 2, how each account trades (behavioural profiles).** For each account I compute 18 features that ignore the counterparty's identity: role (maker share), balance (net ratio), concentration, typical size and its spread, share of round sizes, gaps between trades, hour-of-day spread, active hours, clustering on one second of the minute, distance from the last price, and share of prints at the last price. The features are standardised, PCA keeps 90 percent of the variance (9 components), and HDBSCAN clusters the result. Accounts driven by the same script tend to share a profile. Unrelated accounts that run similar software do too, so this view only supports or weakens a case and never flags one.

**Checks after detection.** These were not used to find anything: a null where makers are shuffled inside each 5-minute cell, the whole pipeline re-run on shuffled tapes, a grid of clustering settings, a combined flatness test against random groups, the last decimal digit of trade sizes, price relative to the last print, and timing.

## 3. Findings

### 3.1 R1, a ten-account ring

View 1 returns exactly two clusters: the market as a whole (1,936 accounts, lift 1.01) and R1. In the t-SNE map of the embedding the ten members fall on almost the same point, far from everyone else (figure 1). The lift heatmap shows why: inside the ring every pair trades 8 to 22 times the volume chance would give, while the ring mostly meets the ten largest accounts in the market less often than chance would predict (figure 2).

![counterparty embedding](report/figures/01_counterparty_embedding.png)

![lift heatmap](report/figures/02_lift_heatmap.png)

| member | volume | volume inside R1 | share inside | net for the week | max internal position |
|---|---|---|---|---|---|
| 248 | 68,269 | 44,557 | 0.65 | +4,251 | 538 |
| 1515 | 67,670 | 43,692 | 0.65 | -2,240 | 714 |
| 1818 | 79,351 | 51,698 | 0.65 | +3,242 | 606 |
| 2935 | 71,550 | 46,008 | 0.64 | +3,132 | 824 |
| 4476 | 101,287 | 71,913 | 0.71 | -5,433 | 712 |
| 6435 | 73,869 | 47,871 | 0.65 | +5,849 | 642 |
| 6524 | 76,029 | 50,474 | 0.66 | -5,822 | 949 |
| 7375 | 76,699 | 50,877 | 0.66 | -2,311 | 893 |
| 9812 | 86,768 | 63,367 | 0.73 | +2,624 | 680 |
| 10189 | 89,605 | 66,399 | 0.74 | -3,291 | 793 |
| **R1** | | **268,427** | | **0.0** | |

Volume is counted on each member's side, so the internal column of the table adds up to twice the ring's internal volume. Source: `findings/09_R1_members.csv`.

What makes this a wash trading candidate rather than a busy trading desk:

1. It is a closed loop. All 45 member pairs traded, and 43 of them pass the pair screen on their own (lift 23 to 44 on trade counts). Each member trades with all nine others. Two thirds of each member's volume never leaves the group.

2. It does not happen by chance. In 200 tapes with makers shuffled inside their 5-minute cell (without creating self-trades), the ring's internal volume never went above 6,882 (mean 4,337). The real tape has 268,427, so p is below 0.005, the smallest value 200 shuffles can show. When the whole pipeline was re-run on 30 shuffled tapes it flagged nothing, and the most inward-looking cluster it found had a median in-group share of 0.02, against 0.66 for R1 (figure 3). This one value depends on floating point in the SVD of near-random matrices and can differ slightly between machines; it stays far below R1.

3. The positions add up to nothing. Every member carries a real position, but those positions cancel out exactly. Against the outside market the ring drifts within about -1,500 to +900 during the week and closes on the last trade at exactly 0.0 (figure 5). For 20,000 random groups of 10 accounts with similar volume and a non-zero week (pool of 205), the median combined net is 53,279 and none landed within 0.05 of zero (p < 0.00005). The simplest reading is that one owner runs ten accounts as one book and squares the book before the period ends.

4. The sizes look generated. In this market people favour round lots: 16.8 percent of trades end in .0 against the 10 percent that a uniform last digit would give, and 4.9 percent are multiples of 5. Inside R1, 9.9 percent end in .0 and 1.7 percent are multiples of 5. The last digit is indistinguishable from uniform (chi-square p = 0.73), which is what a script drawing random sizes produces (figure 6). The first digit drifts away from Benford's law as well: the Kolmogorov-Smirnov distance from Benford is 0.156 for R1's internal trades against 0.094 for the rest of the market. With more than 600,000 trades any p-value would be zero, so the distance is used only to compare sets (`findings/23_benford_ks.csv`). Internal trades are also larger than the market's (median 145.5 against 17.9).

5. The prints do not move the price. The median internal trade prints 0.78 bps from the previous trade, and 28.8 percent print exactly at it. The rest of the market moves 1.73 bps per trade and prints at the last price 16.2 percent of the time. That is what you expect when both sides of a trade belong to the same owner and neither needs to pay for liquidity.

6. Inventory turns over fast. Inside the ring, each member trades 53 to 101 times its largest internal position. Over the whole week the median member trades 22 times its largest position, against 6.4 for other accounts with 300 or more trades. On its own this would not mean much, because market makers also turn inventory over fast.

7. The result is stable. Across 54 combinations of SVD size (16, 32, 64), minimum cluster size (2, 3, 5), cluster selection rule (eom, leaf) and seed, 49 returned exactly these ten accounts and no other group was ever flagged. Four of the five exceptions use the finest setting (minimum size 2 with leaf selection), which breaks the ring into pieces; the fifth (SVD size 32, minimum size 3, leaf selection, one of three seeds) flags no group at all (`findings/03_stability_grid.csv`).

8. View 2 agrees. Without looking at counterparties, the behavioural clustering puts all ten members in one cluster (figure 4). They trade around the clock (71 to 82 percent of hours), both as maker and taker, in mid-size lots, at or near the last price.

The ring is active every day and is heaviest from 21 to 23 September (52k to 62k internal volume per day), then about halves. Its share of hourly market volume sometimes passes 3 percent (figure 8).

![null](report/figures/03_null.png)

![flatness](report/figures/05_R1_flatness.png)

![size digits](report/figures/06_size_last_digit.png)

### 3.2 P1, the pair 58 and 8240

The pair screen flags 44 pairs. 43 are inside R1, and the other one is 58 and 8240: lift 66 on trade counts, with each account doing 48 percent of its volume with the other.

- 474 trades from 24 September 00:00:04 to 25 September 23:20:03, 8,461 base units in total.
- The net between them is exactly 0.0. They use 37 distinct sizes between 16.0 and 19.6, and every one of them is traded the same number of times in each direction (from 1 to 12 times per direction). 51 percent of the time the very next trade is the same size in the opposite direction.
- It runs on a clock. The median gap is 300.9 seconds and 86 percent of gaps are between 270 and 330 seconds. The longer gaps are 600 and 900 seconds, so a slot was skipped. 85 percent of trades fall within 5 seconds of a whole minute (figure 7).
- Taker and maker roles alternate (58 is taker in 54 percent of trades), and prints sit 1.5 bps from the last price.
- Both accounts trade with other people too (311 trades), but only this pair runs to a timer.

There is no economic reason for two independent parties to swap the same lot back and forth every five minutes for 48 hours and end at exactly zero. It reads as a script printing volume between two accounts of one owner.

![pair timer](report/figures/07_pair_timer.png)

### 3.3 Why the standard volume tests would miss R1

Standard market-health metrics catch wash trading through the trades themselves: one clip size repeated thousands of times and split evenly between buys and sells, or trades piling up on one second of the minute. R1 does neither. Its sizes are drawn at random, so no single size stands out. It trades around the clock without a fixed second, and its internal trades are only 0.26 percent of the tape, too few to move any market-wide distribution. A bot that hides its sizes can still be caught by a fixed clock. R1 hides both and gives itself away only through whom it trades with. This is the reason for a counterparty method.

The standard checks were still run on the whole tape (section 3.5).

### 3.4 Accounts that look like R1 but are not flagged

Three accounts, 3044, 8444 and 10228, land in the same behavioural cluster as R1. If you only looked at how accounts trade, they would be suspects. In view 1 they are ordinary: they trade with 155 to 209 counterparties, their top partner takes 9 to 11 percent of their volume, none of their pairs passes the screen, and they have no trades at all with R1 (2.9 to 4.2 were expected). I do not flag them. They show why a behavioural fingerprint is supporting evidence only: R1 is suspicious because it is unusual in both views, and these three are unusual in one (`findings/06_lookalikes.csv`). Two of them, 3044 and 10228, turn out to be linked in a different way, through mirrored orders rather than mutual trades (section 3.6, M1).

![behaviour profiles](report/figures/04_behaviour_profiles.png)

### 3.5 What the screens did not find

- There are no self-trades.
- No other cluster passes, at the chosen setting or at any setting in the grid.
- No pair outside R1 other than 58 and 8240 passes the pair screen.
- A position that ends at zero is common in this tape: 44 percent of all accounts and 7.2 percent of accounts with 300 or more trades end the week flat. The largest of them (2128, 5961, 5851, 5089, 6721 and others) are not wash traders. They take liquidity, build positions of 40k to 76k, hold them for hours or days and sell into a rising price, trading with 50 to 180 counterparties. Ownership does change, so this is directional trading. Two of them, 2128 and 9048, reappear in section 3.6 (`findings/14_other_large_flat_accounts.csv`).
- Recurring clip sizes. The most frequent exact sizes are small: 1.2, 1.1 and 1.3 are 2.8, 2.0 and 1.8 percent of all trades, and one account, 6994, carries 50 to 73 percent of each of them. 6994 is a taker that almost only sells (buy share 0.9 to 1.9 percent on these sizes), so this is a large seller cutting its order into small pieces, not self-trading. Among the 546 accounts with 200 or more trades, 18 put at least half of their trades on one size. Nine of them are one-sided: they only buy or only sell, as takers, often on a 30, 60 or 90 second timer (for example 9350 buys 3.3 every 30 seconds, 5732 buys 1.3 every 90 seconds). These are execution bots that build or unwind a position. The other nine trade their size in both directions, which is the usual wash signature for repeated clips. All of them trade against the market's largest makers (6994 and 10416). The largest share any of them does with a single account is 0.32, none of their pairs reaches lift 5 and none passes the pair screen. They look like small fixed-size scalping or grid bots that pay the spread to outside makers, and they are not flagged (`findings/20_recurring_sizes.csv`, `21_clip_accounts.csv`).
- Time of trade. Over the week the share of trades on each second of the minute ranges from 1.45 to 2.21 percent against 1.67 percent for a uniform clock. The two highest, :11 and :41, come from one account, 1357. From 25 September 17:20 to 27 September 13:51 it buys every 30 seconds, 5,418 trades, 99.5 percent of them on :11 or :41 and about half in a clip of 1.9. On those two seconds the taker buy share rises to 0.63 and 0.60, against 0.47 on the other seconds. It only buys, so it is another execution bot. Nothing else stands out (figure 10, `findings/22_second_of_minute.csv`).

![second of minute](report/figures/10_second_of_minute.png)
- Size distribution tail. The Hill tail exponent of trade sizes, computed from the 500 largest trades of each day, falls from 2.40 on 21 September to 1.41 on 25 September and goes back to 2.50 on the 26th. A lower exponent means more very large trades, and the low days are the days of the large sweeps in section 3.6. It describes the market, not a case (`findings/24_size_tail_by_day.csv`).
- The sharp spike on 22 September around 12:30 to 13:00 brought in many accounts that bought into the move and sold within minutes. They rarely traded with each other, used no common order size and ended with mixed results, some at a loss. This reads as a crowd reacting to the same move, and it is not flagged.

### 3.6 Other suspicious activity: synchronised and mirrored orders

This is not wash trading. The accounts below do not trade with each other at all. What they share is timing: large market orders in the same direction, placed within minutes of each other, on more than one occasion.

**Screen.** Each account's taker fills on one side with pauses of at most 60 seconds are merged into one order block. Of these, 327 blocks are 20,000 base or larger. Two accounts coincide when their same-side blocks start within 10 minutes of each other, and coincidences less than an hour apart count as one occasion. A pair is flagged when it coincides on 2 or more occasions. Accounts that coincide with 10 or more different accounts (7 of them, including the main liquidity provider 6233) are active in every busy minute, so they are not used to form groups. Flagged pairs are joined into groups.

**Null.** Each account's block times are shifted around the week by its own random offset, which keeps every account's own rhythm and sizes but breaks any alignment between accounts. In 200 shifted tapes the screen flagged 0.96 pairs on average and never more than 4. The real tape gives 7 (p = 0.005).

**S1: 1096, 2128, 3931, 9048.**

- 2128, 9048 and 3931 make their first trades of the week on 23 September at 14:02:20, 14:03:10 and 14:05:17.
- Between 14:07:46 and 14:08:17 all three sell almost the same amount: 20,861.1, 20,880.6 and 20,899.6 base, or 197,671, 197,736 and 197,342 in quote. Three orders of the same quote value inside 31 seconds look like one order template. 2128 had bought exactly 20,861.1 five minutes earlier. 1096 sells a round 52,500 four minutes later, at 14:11:54.
- From 23 to 24 September 2128 and 9048 build positions, partly in another joint buy at 17:17 on 23 September.
- On 25 September between 14:03:45 and 14:11:12 all four sell together, 254,007 base (about 2.41 million quote). For 2128, 3931 and 9048 this is the last trade of the week, and the three last trades fall within about 2 minutes. 3931 and 9048 both end the week at exactly -34.4.
- They have no trades with each other. Over the week 2128, 3931 and 9048 made 19,071, 11,405 and 39,242 in quote.

**S2: 3326 and 4140.**

- On 23 September from 15:36 both sell, 120,971 base between them within two and a half minutes.
- On 25 September 3326 buys 185,956.1 base at 11:28 and 4140 buys 186,469.0 base at 11:33, both as one sweep of the book. With smaller follow-ups the two buy 475,323 base (about 4.62 million quote) between 11:28:00 and 11:40:32. The price goes from 9.587 to 9.871 and is still 9.870 an hour later.
- Neither account trades again after that. They end the week long 138,820 and 206,930, and they have no trades with each other.

![synchronised blocks](report/figures/09_sync_blocks.png)

**How robust it is.** S2 comes back in all 12 combinations of minimum block size (15,000, 20,000, 30,000) and hub cut-off (5, 8, 10, 15 partners). S1 depends on the settings: all four members come back in 3 of the 12 and at least two in 4, because its 23 September orders are just above 20,000 and two of its members are themselves busy enough to count as hubs at stricter cut-offs. For S1 the stronger evidence is outside the screen: the same start, the same order value and the same exit (`findings/17_sync_sensitivity.csv`).

**Is it pump and dump?** The order of events looks like one: S2 pushes the price up 3 percent on 25 September at 11:28 to 11:40, and S1 sells everything about two and a half hours later. But the numbers do not fit well. S1 sold at about 9.45 to 9.56, below the price S2 paid, after the price had already slipped back from 9.87, and its selling did not push the price down (9.53 before, 9.66 an hour later). S2 is left holding its position. I do not flag a pump and dump. What both groups show is coordination between accounts.

**Other explanations.** One client splitting a large position across sub-accounts. Several users of the same copy-trading or signal service with a fixed order value, which would explain identical quote amounts without common ownership. For S2, one fund with two accounts. Only the exchange's KYC and API key data can separate these. In each case the activity breaks the one account, one owner picture, and on a venue that pays per-account incentives or caps positions per account it would matter.

**M1: 3044 and 10228, opposite position flows.**

*Screen.* This extends the combined-flatness idea used for R1 to accounts that never trade with each other. For each of the 880 accounts with at least 100 trades, its position change (bought minus sold, as taker or maker) is summed per minute. Each account's flow is put in units of its own median active-minute flow and clipped at 3, so that one huge minute cannot drive a correlation, and a centred one-hour rolling mean is removed, so that a bot that buys for hours and another that sells for hours do not pair up just because they are active at the same time. I then correlate every pair that is active together in at least 50 minutes and has no direct trades (3,594 pairs). As a null, each account's series is rolled around the week by its own random offset, and the most negative pair correlation is recorded, 100 times (`findings/30_flow_pairs.csv`, `31_flow_null.csv`).

*Result.* One pair stands out: 3044 and 10228, with a correlation of -0.49 over 75 common minutes. The next pair is at -0.21. In the shifted tapes the most negative pair has a median of -0.14, and only 1 of 100 shifted tapes produced any pair as negative as -0.49 (family-wise p = 0.02). The next real pair, at -0.21, is matched or beaten by about a quarter of the shifted tapes and is not flagged. I also tried the correlation over co-active minutes only. 3044 and 10228 stay first (-0.91 over their 75 common minutes, next pair -0.72), but on that definition the shifted tapes produce equally extreme pairs (median of their most negative pair -0.77), because 50 to 100 common minutes are too few to estimate a correlation on their own. The whole-week version is kept, because only its null separates real pairs from chance (`findings/30b_flow_pairs_coactive.csv`).

At one-second resolution the link has a fixed delay. 10228's flow is anti-correlated with 3044's flow 2 and 3 seconds later (-0.32 and -0.29) and not at any other lag from -10 to +10 seconds, so 3044 moves first and 10228 answers (figure 12, `findings/32_flow_lag_profile.csv`).

![M1 flows](report/figures/12_M1_flows.png)

*Mechanics.* With the delay known, the individual orders can be paired: a market order of 3044 of at least 100 base, followed within 5 seconds by an opposite market order of 10228 within 1 percent of its size.

- There are 60 such pairs, with lags from 1.35 to 3.61 seconds (median 2.52). 30 start with a buy by 3044 and 30 with a sell. Sizes are 315.5 to 564.9 base.
- 60 of 3044's 78 orders of 100 base or more are mirrored this way.
- The two accounts never trade with each other.
- Their weeks start and end together: first trades at 00:34:05 and 00:35:01 on 21 September, last trades at 23:53:37 and 23:53:39 on 27 September. Over the week 3044 ends at -223.4 and 10228 at +238.4.
- The mirrored legs carry 52,248.6 base. The second leg gets a price 3.62 basis points worse in the median case, and the pair loses 306.5 quote on these legs. In 42 percent of the pairs the same maker fills both legs, so that maker ends where it started.
- Most pairs fall on 21 to 23 September (47 of 60) (`findings/33_mirror_legs.csv`).

*Reading.* The large trades of the two accounts cancel each other within seconds, so as a pair they create turnover with third parties while their combined position stays near zero, and they pay the spread to do it. This is the shape of wash trading routed through the order book instead of through a direct trade. It is also what a hedging or copy-inverse setup produces: one system trading on 3044 and a second, slower one taking the opposite side on 10228, possibly by different owners. A fixed delay of 2 to 3 seconds fits an automated follower better than a human. Order IDs, API keys and ownership records would tell these apart. I flag M1 as a lead for that check.

### 3.7 Two published detectors on the same tape

I re-implemented two detectors from the literature and ran them with their published settings where the tape allows, to see what they find here and where they disagree with the clustering. Full references are in section 7.

- Taken from Victor and Weintraud: the seller to buyer trade graph, one trade removed from every edge per pass, candidate sets that appear as an SCC at least 100 times, and volume matching in 1 hour, 1 day and 1 week windows with a margin of 1 percent of the mean trade size. Adapted: the paper runs per token on a decentralized exchange; here it runs on one pair of a centralized venue.
- Taken from Sirolly et al.: the update x = rho x0 + (1 - rho) Bx with rho = 0.5, a position counted as closed at 0.5 percent of its running maximum, and the 0.9 flag threshold. Adapted: days take the place of markets in x0, and the paper's cluster scoring step is not run, because with one market almost every account trades with many others and the components carry no information.

**Strongly connected components and volume matching** (Victor and Weintraud, 2021). The tape becomes a directed graph, seller to buyer, with the number of trades on each edge. Strongly connected components (SCCs) are counted, every edge loses one trade, and this repeats until no edges are left (12,845 passes). Sets that come back as an SCC at least 100 times are candidates, the paper's rule; here that gives 4 sets. Inside each candidate, trades are checked in 1 hour, 1 day and 1 week windows: trades are dropped from the end of a window until every account's net position is within 1 percent of the mean trade size.

- P1 is the third most persistent SCC (232 passes) and volume matching labels all 474 of its trades as wash, 296 in 1 hour windows and 178 in 1 day windows. The method confirms P1 on its own.
- The other three candidates are market maker cores built around 6233 and 10416. Volume matching labels 55 of their trades (45 between 6233 and 10416, 10 more with 965 and 5212). The two makers trade 4,452 times and 6233 is the taker in every one of them, so these are an aggressive maker crossing a passive one, and 55 trades that happen to offset within an hour are what such traffic produces by chance. I do not flag them.
- R1 is never an SCC by itself. Its members also trade both ways with the big makers, so whenever all ten are in one component it is a component of at least 120 accounts, and the ring's internal edges run out before the makers' do. Given R1 as a set, strict volume matching labels only 6 of its 1,623 internal trades, because a margin of 1 percent of the mean trade size (1.65 base) is tighter than anything a ring with random sizes produces.

The last point led to a test of my own. Measured against its own internal volume rather than against one trade, every member of R1 nets out almost completely inside the ring: the largest net is 249.9 base on about 50,000 traded, 0.49 percent, and the median member is at 0.14 percent. If the same 1,623 trades went in random directions, the largest member would be at 11.9 percent in the median case and never below 3.8 percent in 2,000 draws (p = 0.0005). This is a second, separate sign that the ring passes inventory around and returns it, next to the combined flatness of section 3.1 (figure 11, `findings/27_r1_internal_netting.csv`).

![R1 internal netting](report/figures/11_R1_internal_netting.png)

**Iterative network score** (Sirolly, Ma, Kanoria and Sethi, 2025). Each account starts with the share of its volume on days on which it closes a position, meaning its position falls back to within 0.5 percent of its running maximum. The paper uses markets for this; the tape has one market, so days take their place. The score is then averaged with the volume-weighted scores of its counterparties, x = 0.5 x0 + 0.5 Bx, until it converges (12 iterations). The idea is that wash traders close positions and trade with each other, so they keep a high score, while market makers close positions too but trade with everyone.

- Here the score does not separate anything. R1 members score 0.33 to 0.61 and P1 0.65 to 0.69, while the median account scores 0.43 and the 90th percentile is already 0.91. At the paper's threshold of 0.9 the method flags 8 trades of 262.5 base between 15 small accounts, at 0.85 it flags 808 accounts.
- The reason is the one-market setting. Many small accounts open and close a position on the same day against the big makers, so they start high and their neighbours (the makers, 0.75 and 0.82) are high too. R1 members carry open positions from day to day and only net out as a group, so they start low.
- So the method is not a good fit for a single pair, and I report it as a negative result (`findings/28_network_scores.csv`, `29_network_score_flags.csv`).

The comparison is the main reason for the counterparty clustering. A pair that swaps the same lot back and forth is easy for every method. A ring that spreads its trades across ten accounts, draws random sizes and nets out only as a group is missed by the SCC count and by the network score, and is found by asking which accounts trade with each other more than chance allows.

## 4. How strong is the evidence

R1 is strong. The search and the evidence are separate: the ring was found only from who trades with whom, and its exact combined flatness, generated sizes and missing price impact were checked afterwards and all point the same way. The size of the result does not depend on any threshold I chose, because the ring's internal volume is about 34 times the largest shuffled value.

P1 is strong as well. A five-minute timer, sizes that mirror back and a net of exactly zero leave little room for other readings.

S1 and S2 are weaker and of a different kind. S2 is robust to the screen settings and beats the shifted-time null. S1 rests mainly on the coincidences in section 3.6, which are hard to explain by chance but are not tested by a formal null of their own.

Other explanations I considered for R1 and P1:

- A market-making team splitting one book across accounts. In that case the accounts would be one owner, which is exactly the problem. A desk making markets for other people would trade with the market at chance levels, like the ten largest accounts in figure 2, and not 65 to 74 percent with itself.
- Internal transfers or rebalancing between accounts of one firm. Transfers would be few and one-directional. R1 sends 1,623 trades both ways and P1 sends 474.
- Coincidence of two quoting bots that happen to sit at the same price. Shuffling makers within the same 5-minute cell keeps who was active and when, and it does not come close to the observed concentration.
- Similar software, as with the three lookalikes. Behavioural similarity alone is not flagged.

## 5. Limitations

- An account id is not a beneficial owner. Common control is inferred from behaviour, and the exchange's KYC data would confirm or rule it out.
- There is no order book and no cancel data. Spoofing and layering cannot be seen. Wash trading routed through the public book so that it lands on outside makers would also escape a counterparty-based method.
- Accounts with fewer than 30 trades are not embedded. A scheme spread across many small accounts with a few trades each could pass. Their volume is less than 5 percent of the market.
- The random matching null ignores price-time priority inside a 5-minute cell. It is a reasonable baseline, not a model of the matching engine, and that is why the ring is judged on ratios of 13 and 34 rather than on small differences.
- HDBSCAN needs at least three members per cluster. Pairs rely on the separate pair screen.
- One pair, one venue, one week. The quote currency is not given, so quote amounts are price x size.

## 6. Files

- `findings/12_flagged_trades.csv` lists every flagged trade: `trade_id` is the 0-based data row in the source CSV, with the case label (R1 or P1).
- `findings/13_flagged_accounts.csv` gives each flagged account, its flagged volume, the share of its volume that is flagged and which views flag it.
- `findings/01_counterparty_clusters.csv`, `03_stability_grid.csv`, `04_null_full_pipeline.csv` and `04b_null_R1_internal_volume.csv` cover view 1 and its checks.
- `findings/05_account_profiles.csv` and `06_lookalikes.csv` cover view 2.
- `findings/07_pair_screen.csv` and `08_pair_mechanics.csv` cover the pair screen.
- `findings/09` to `11` contain the R1 member table, size digits and trade behaviour, and `14` the large flat accounts.
- `findings/15` to `19` cover section 3.6: the pair screen of synchronised blocks, its null, the sensitivity grid, the group members with their large blocks, and the joint episodes with prices before and after.
- `findings/20` to `24` cover the standard market-health checks in section 3.5: recurring sizes, clip accounts with their counterparties, second of minute, Benford distance and the size tail by day.
- `findings/25` to `29` cover section 3.7: SCC counts, volume-matched trades, R1 internal netting, network scores and network-score flags.
- `findings/30` to `33` cover M1: the most negative flow correlations, their shifted-tape null, the lag profile of the flagged pair and its 60 mirrored legs with prices and makers.
- `findings/numbers.json` holds every number quoted in this report, regenerated on each run.

## 7. References

- Victor, F. and Weintraud, A. M. (2021). Detecting and Quantifying Wash Trading on Decentralized Cryptocurrency Exchanges. Proceedings of the Web Conference 2021 (WWW '21), pp. 23-32. https://doi.org/10.1145/3442381.3449824, preprint https://arxiv.org/abs/2102.07001
- Sirolly, A., Ma, H., Kanoria, Y. and Sethi, R. (2025). Network-Based Detection of Wash Trading. Working paper, 6 November 2025. Summary by one of the authors: https://rajivsethi.substack.com/p/the-detection-of-wash-trading
