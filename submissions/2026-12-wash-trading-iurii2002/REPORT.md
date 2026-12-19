# Wash-trading investigation: one week, one trading pair

**Data:** 634,866 fills, 21–27 Sep 2026, 10,631 accounts, 45.3 M base units, USD 429.2 M. **Method:** `plan.md`, carried out by `run_all.py` (see `README.md`). Every number below is in `findings/` and `report/REPORT_auto.md`.

## 1. Conclusion

The screen flags **two independent patterns for review as likely wash trading**. Together they account for **2,097 trades, 276,889 base units, USD 2.62 M: 0.61% of the week's volume and 0.33% of its trades**. These are flags, not proof: trade data cannot show who owns or controls an account, and §5 sets out the alternative explanations for each case. The pipeline also flags three pairs, P001 to P003. These are pairs inside the G001 ring, so they are counted under G001 and are not separate cases.

| case | accounts | trades | volume (base / USD) | what it is | evidence |
|---|---|---|---|---|---|
| **G001: 10-account ring** | 4476, 10189, 9812, 1818, 7375, 6524, 6435, 2935, 248, 1515 | 1,623 | 268,427 / 2.54 M | a closed group that circulates inventory among its members all week; each member and the ring as a whole end flat | **strong** |
| **P004: scripted pair** | 58, 8240 | 474 | 8,461 / 78.9 k | a bot trades one lot every 5 minutes for 48 h, and every lot is reversed on the next trade | **very strong** |

No self-trades (taker = maker) were found. The other 9 candidate groups the screen surfaced are explained by legitimate activity: one-way block orders sweeping a liquidity provider, and small accounts that depend on high-frequency market makers (§5). Not one of the 60 control cases (largest market makers, random volume-matched groups) was flagged.

The flagged share is small and steady at 0.5–1.0% of daily volume (`report/figures/07_timeline.png`). Neither pattern has visible price impact. If these are wash trades, the likely motive is **volume inflation** (leaderboards, fee tiers, volume-based rebates or rewards, or making the pair look liquid), not price manipulation.

![timeline](report/figures/07_timeline.png)

## 2. Data and quality checks

| item | value |
|---|---|
| fields | `time_exchange, price, base_amount, taker_side, user_taker_id, user_maker_id` |
| invalid rows | 0 |
| self-trades | 0 |
| exact duplicate rows | 6,696 (kept: identical partial fills of one order at one price are normal) |
| orders (timestamp, taker, side) | 311,376; 26% of orders fill against more than one maker |
| **gaps in the tape** | **22 Sep 14:15–16:57 (163 min)**, 23 Sep 14:23–15:29 (66 min), 21 Sep 16:05–16:43 (39 min) |

The gaps are either exchange outages or missing data, and the data cannot tell which. They do not affect the findings: both flagged patterns are active on either side of the gaps. USD volume = price × base amount, assuming the quote currency is USD.

## 3. Method in brief

1. **Stage 1: screen by elimination** (plan §5). For every pair of accounts, compare the volume they traded with each other against the volume they would trade if each taker picked its counterparty at random among the makers active in the same 5-minute window. A partner is *over-represented* if the excess is significant (Poisson, Bonferroni over 18,416 pairs, p < 0.01), large (lift ≥ 3) and repeated (≥ 5 trades). Accounts keep going only if ≥ 10% of their volume is excess volume with such partners.
2. **Stage 2: core tests** on the suspects. A1: self-trades. A2: pairs that depend on each other. A3: groups. Each test checks against a permutation null (makers shuffled within the same 5-minute window and side, 200 times), checks that ownership does not change (net ≤ 10%; for a group, also the group as a whole against the rest of the market), and looks at standard sizes, mirrored legs, FIFO round trips and A→B→C→A cycles.
3. **Stage 3: false-positive checks**: market-maker profile, one-off transfer, hub dependence, directional flow, round-trip holding time and P&L, price against the prevailing price, timing. The same tests run on **control cases**.
4. **Stage 4: verdict** per case (flagged / monitor / cleared), with the reason. A flag means the case should be reviewed as likely wash trading. Then a trade-level review of every flagged case (`findings/case_reviews/`).

## 4. Stage 1 results

| step | accounts left |
|---|---|
| all accounts | 10,631 |
| 0. focus universe (99% of volume, 2,194 accounts) and ≥ 20 trades | 1,896 |
| 1. at least one over-represented partner | 180 |
| 2. excess share ≥ 10% | **59 suspects** |

Accounts inside the universe trade with each other in 98.0% of all volume. Most of the 1,896 accounts in scope meet their counterparties as chance predicts. The 59 suspects fall into three groups: the ten ring accounts (excess share 61–72%, at the top of the list), the pair 58 / 8240 (48%), and accounts linked to a single large partner.

![pairs](report/figures/02_pairs_observed_vs_expected.png)

Above, every circled point is a pair inside a flagged case. They sit 10–65× above the chance line, while the main cloud of pairs follows lift ≈ 1.

**Sensitivity** (`findings/06_sensitivity.csv`). The suspect count moves with the cut-offs: from 11 (90% universe, lift 5, excess 20%) to 130 (99%, lift 2, excess 5%). The **12 flagged accounts remain suspects under every lift and excess-share setting at the 99% and 95% universe cuts**. At 90%, the pair 58 / 8240 drops out because the accounts fall below the volume cut-off, not because the evidence changes.

## 5. Findings

### 5.1 G001: a ten-account ring flagged as likely wash trading (strong evidence)

![network](report/figures/04_network.png)

**Structure.** All 45 pairs among the ten accounts trade with each other; it is a complete clique (above). No other component of the graph looks like it. Each member does **65–74% of its whole volume inside the ring**, and its remaining ~100 counterparties share the rest.

| test | result | threshold |
|---|---|---|
| ring volume against the permutation null | **62×**, p = 0.005 (observed 268 k; the largest of 200 shuffles gives 7.1 k) | ≥ 10×, p < 0.01 |
| lift against expected volume / trades | 15× / 31× | ≥ 10 |
| median member share inside the ring | 66% (range 64–74%) | ≥ 25% |
| net position of each member inside the ring | **≤ 0.5%** of its ring volume | ≤ 10% |
| net of the ring as a whole against the rest of the market | **0.000** (buys = sells to the unit) | ≤ 10% |
| size-matched (±10%) A→B→C→A cycles within 10 min | 88 | supporting |
| FIFO round trips | 99.8% of volume matched, median holding 12 min, median member P&L 4.6 bps of volume | ≤ 1 h, ≤ 10 bps |
| price vs prevailing (last trade by anyone else) | 0.8 bps median deviation (market baseline 1.7 bps) | at or inside baseline |

**What the trades look like** (`findings/case_reviews/G001_trades.csv`):

```
time (UTC)          price   qty    seller -> buyer
00:16:08.691       8.8237   99.7    6435 -> 7375
00:16:24.251       8.8566  106.5    7375 ->  248
00:16:24.687       8.8466  102.6    9812 -> 6435
00:43:29.163       8.8940   97.9     248 -> 7375
00:43:30.257       8.8943   48.3    9812 -> 1515
00:43:33.995       8.8882  351.9    7375 -> 9812
01:25:03.292       8.8508  424.8    2935 -> 10189
01:25:03.604       8.8508  387.2     248 -> 1818
01:25:03.905       8.8508  420.8    9812 -> 248
```

The lots pass from member to member in bursts. They are similar in size, close in time and at one price. Ring fills are large (median 145 base) while the same accounts trade with outsiders in small fills (median 25). Every order that touches the ring holds exactly one ring fill, which makes up most of the order (median 79% of its size). In two-thirds of these orders the remainder fills against the big market makers. In other words, the taker fills against a fellow member's resting order first and then takes a little from the book. Fills within a timestamp are not ordered by price in this tape, so nothing is inferred from their sequence.

**Behaviour.** The ring is active in 147 of the 167 hours that have any trades. It follows the market's daily rhythm (hour-of-day correlation 0.67) and its timing is not scripted: interval CV 2.95, and no strong preferred second (2× uniform, against 10× for P004). It trades less as the week goes on (316–379 ring trades a day on 21–23 Sep, 88–180 a day afterwards). Its outside volume, 254 k base over 6,317 trades, goes mostly (90%) to its five largest outside counterparties, all of them large market makers (6233, 5914, 10416, 8168, 6994). Over the week the ring's combined net against all outsiders is **exactly zero**.

**Per account** (`findings/14_flagged_accounts.csv`):

| account | volume USD | flagged USD | flagged share | counterparties | maker share | net (all trades) |
|---|---|---|---|---|---|---|
| 4476 | 957 k | 681 k | 71% | 92 | 38% | 5.4% |
| 10189 | 846 k | 628 k | 74% | 107 | 36% | 3.7% |
| 9812 | 822 k | 601 k | 73% | 102 | 41% | 3.0% |
| 1818 | 753 k | 492 k | 65% | 100 | 37% | 4.1% |
| 7375 | 727 k | 484 k | 66% | 101 | 37% | 3.0% |
| 6524 | 715 k | 476 k | 66% | 102 | 36% | 7.7% |
| 6435 | 696 k | 451 k | 65% | 99 | 33% | 7.9% |
| 2935 | 676 k | 435 k | 64% | 93 | 35% | 4.4% |
| 248 | 649 k | 423 k | 65% | 99 | 32% | 6.2% |
| 1515 | 635 k | 410 k | 65% | 96 | 33% | 3.3% |

The ten accounts look almost identical: similar size, ~100 counterparties, 32–41% maker, nearly flat. This uniformity also suggests one operator.

**Alternative explanations considered.**
- *Independent traders who happen to meet.* Ruled out statistically. The permutation null keeps every account's activity in each 5-minute window and only reassigns who meets whom. The largest of 200 shuffles produces 7.1 k base of ring volume, against 268 k observed.
- *A market-making firm running ten sub-accounts that cross by accident* (no self-match prevention). Possible, but the beneficial owner would still be the same, so these trades would still count as wash trades. The design also argues against accident: ring lots are ~6× the members' normal fill size, and the ring is exactly flat against the market.
- *Ten clients running the same third-party bot or copy-trading strategy.* This is the main alternative for a ring whose timing is not scripted. Shared strategies would put the accounts at similar prices at similar times, but they would not explain why the accounts are each other's counterparties 62 times more often than chance, why each is flat *within the ring*, or why the ring's net against everyone else is exactly zero. Linking the accounts (KYC, IP addresses, device, funding) would settle it.

### 5.2 P004: a scripted pair flagged as likely wash trading (very strong evidence)

![P004](report/figures/06_case_P004.png)

From **24 Sep 00:00 to 25 Sep 23:20**, accounts 58 and 8240 trade one lot of 15–20 base with each other every **5 minutes** (median gap 300.9 s, CV 0.50, timestamps bunched around the same second: 10× uniform). **Every lot is traded once and sent straight back** on the next trade:

```
time (UTC)            price   qty  taker_side  taker  maker   position of 58
2026-09-24 00:00:04  9.2404  19.1  BUY         8240   58      -19.1
2026-09-24 00:05:02  9.2900  19.1  SELL        8240   58        0.0
2026-09-24 00:10:02  9.2302  19.3  SELL        8240   58      +19.3
2026-09-24 00:14:55  9.2398  19.3  SELL          58   8240      0.0
2026-09-24 00:19:57  9.2931  19.5  BUY         8240   58      -19.5
2026-09-24 00:25:01  9.2710  19.5  BUY           58   8240      0.0
```

- 474 trades, 100% of them mirrored. Neither account's position ever exceeds 19.6 base, and both end at exactly 0.
- Net P&L between the two: USD 2.67 on USD 78.9 k traded (0.3 bps). Nothing is earned; only volume is printed.
- Lift 65× against both the expected-volume model and the permutation null (p = 0.005; the largest of 200 shuffles gives 526 base, against 8,461 observed).
- Taker and maker roles alternate (58 takes 258 times, 8240 takes 216), so maker/taker volume is printed for both accounts.
- Both accounts also trade with ~95 outsiders across the whole week, and **both are exactly flat over the week** (net 0.0).

We found no legitimate trading reason for a fixed 5-minute cadence of reversed, identical lots that leaves no position, no P&L and no exposure. The pattern matches a textbook wash pair.

**Alternative explanations considered.**
- *One operator running a bot across two of its own accounts* (for example, a market-making or test script without self-match prevention). This would explain the cadence, but the owner would be the same on both sides, so the trades would still count as wash trades.
- *Two parties running a pre-arranged volume swap.* This fits the data equally well, and it is also wash trading under most venue rules.
- *A venue-side test or system fault* that generated fills between two accounts. The 48-hour window with a clean start and stop is consistent with this. The venue's own logs would settle it.
- Only account linkage (KYC, IP, device, funding) and the order history can tell these apart.

### 5.3 Cases examined and cleared

| case | members | why it was surfaced | why it was cleared |
|---|---|---|---|
| G002 | 7458 + 2557, 4023, 8792 (similar one-sided pairs: 7738, 4968) | 7458 was hit far more than chance by these accounts | **one-way block orders**: 26 fills from 6 orders, each sweeping 7458's resting liquidity in one direction (net 100%); no flow comes back |
| G003, G004, G010 | hubs 1878, 4022, 7710 (market-maker profile) | small accounts depend on one maker | **hub dependence**: one-way for the small accounts, a small part of the hub's book |
| G005 | 1295 + 5 accounts | 1295 (92% maker) swept by a few large orders | 5 orders, all one direction |
| G006, G007 | HFT market makers 10340, 5478 (~1,600 counterparties, 99% maker) | their small takers return to them | hub dependence; group lift vs permutation 1.2–1.8×, which is chance |
| G008 | 7 accounts around 8665 | many weak links | lift vs permutation 3×, members not flat |
| G009 | 4 accounts | 21 trades | 4 orders, one direction |

The flagged accounts' links to the big market makers (6994 and 8168, lift 3–4) are another pattern that appears in the candidate list. They were not tested as pairs because they are one-sided: 8–12% of each ring member's volume, but under 0.5% of the market maker's.

## 6. Validation

- **Controls:** 5 largest market makers, each paired and grouped with its top partners, plus 50 random volume-matched groups. **0 of 60 flagged** (`report/figures/05_cases_vs_controls.png`).
- **Seeds:** seeds 7, 11 and 23 give identical verdicts.
- **Lift definition:** the A2/A3 test accepts either volume or trade-count lift (README, implementation choice 1). Using the plan's volume lift alone gives identical verdicts on this data.
- **Synthetic self-check** (`tests/synthetic_check.py`): a tape with a planted wash pair, a planted 5-account ring and a legitimate one-way block buyer. The pipeline flags exactly the 7 planted accounts and not the block buyer.
- **Manual review:** every trade of both flagged cases is in `findings/case_reviews/`. The sub-pairs P001–P003 are three pairs of the G001 ring that also pass the pair test alone; they are not separate cases.

![controls](report/figures/05_cases_vs_controls.png)

## 7. Strength of evidence and limitations

**Strength.** P004 is as strong as trade data alone can be. G001 is strong: the statistics are unambiguous, and we found no legitimate reading of the flatness and circulation pattern. Both remain flags for review: ownership is the open question, and only account data can answer it. Neither case is a borderline call under any cut-off tested.

**Limitations.**
- **Account ≠ owner.** Without KYC, IP, device or funding data, the analysis cannot prove common ownership or collusion. It shows trading that is consistent with no change in beneficial ownership.
- **No order book or cancel data.** Spoofing and layering are out of scope. Wash trades that go through the public book in ways that do not leave a counterparty pattern (for example, across many anonymous accounts) are invisible.
- **The random-matching null is simplified.** It ignores price-time priority, order sizes and price levels. Within a 5-minute window, two accounts quoting at the same level can meet more often than the null predicts. The thresholds (lift ≥ 10, mutual dependence, flatness) are set high to absorb this, and the controls confirm that ordinary market makers stay well below them.
- **p-value floor.** With 200 permutations the smallest possible p is 0.005. Both cases sit at that floor; more permutations (`--permutations 2000`) would only tighten it.
- **Coverage.** One pair, one venue, one week, with gaps on 21–23 Sep. Accounts below the 99% volume cut (8,437 small accounts, ~1% of volume) and accounts with < 20 trades are not screened, so small wash patterns among them would be missed. Cross-venue wash trading cannot be seen.
- **Small cases.** Pairs with fewer than 5 trades and groups that trade mostly with outsiders fall below the tests by design. These are the "one-off transfer" cases, which are not wash trading in the sense used here.

## 8. Recommended next steps

1. Escalate G001 and P004 for review. Request account linkage data for the 12 accounts (KYC, IP, device, deposit and withdrawal addresses) and their order and cancel history.
2. Check whether the 12 accounts benefit from volume-based programmes (fee tiers, rebates, competitions) during the week. That would confirm the motive.
3. Run the same pipeline on adjacent weeks and other pairs (`README.md`, §2). P004 lasted only 48 hours, so the operator may be running it elsewhere or at other times.

## Reproduce

```bash
pip install -r requirements.txt
python run_all.py --data data/xms-challenge-data.csv --out .
python review_case.py --case G001
```
