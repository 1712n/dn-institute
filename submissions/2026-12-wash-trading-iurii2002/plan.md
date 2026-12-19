# Wash Trading Investigation: Analysis Plan

## 1. Goal
Determine whether one week of trade executions for a single pair contains evidence of wash trading, identify the accounts, pairs, groups and trades that merit escalation, and state how strong the evidence is, including alternative explanations and limitations.

## 2. Data and definitions
Fields: `time_exchange, price, base_amount, taker_side, user_taker_id, user_maker_id`. Both counterparties of every trade are known. There is no order book, cancel data, account metadata or data from other venues.

- **Wash trade**: a trade without a real change in beneficial ownership. This means the same owner on both sides, or colluding accounts whose combined position does not change.
- **Buyer/seller**: taker_side BUY means the taker buys from the maker; SELL means the taker sells to the maker.
- **Order**: fills that share (timestamp, taker, side). One order that sweeps several makers counts once.
- **Net ratio** of a set of trades: |Σ signed qty| / Σ qty (0 = perfectly balanced, 1 = one-way).
- **Expected volume** of two accounts: the volume they would trade with each other if every taker picked its counterparty at random. For each 5-minute interval and taker side, a taker's volume is split across the makers active in that interval in proportion to their maker volume. The result is summed over the week. **Expected trades** are computed the same way from trade counts (a taker's fills split by each maker's share of maker fills).
- **Lift** of a pair: observed volume ÷ expected volume (1 = chance).

## 3. Logic
Wash trading needs accounts that trade with **each other**. The analysis therefore starts from one question about every account: *does it trade an unusually large part of its volume with specific accounts, more than chance would give them?* Accounts for which the answer is clearly no are removed: those that trade evenly with whoever is in the book, and those whose skew is too small to matter. The rest become suspects. The core analyses then test how the suspects trade with each other. Additional indicators then separate real wash trading from legitimate explanations (false positives).

```
all trades ──► Stage 1: counterparty map + elimination ────► list of suspicious accounts
                                                                      │
             Stage 2: core analyses on the suspects ◄─────────────────┘
               A1 self-trade · A2 pair wash (incl. standard sizes) · A3 ring / group wash
                                                                      │
             Stage 3: false-positive checks and supporting indicators ◄┘
                                                                      │
             Stage 4: verdict per case (wash / not wash / monitor) ◄──┘
```

## 4. Scope: focus universe
- **Account volume** = volume as taker + volume as maker.
- The screen covers the smallest set of accounts that makes up **99% of account volume**. Regulators set no fixed percentage; the cut must be risk-based, documented and sensitivity-tested. At 99%, trades with both sides inside still cover almost all volume, and the accounts left out are too small to assess statistically.
- Counterparties outside the universe are kept, so a large account's small partners are not lost.
- A1 runs on the full data.
- **Sensitivity**: key results are repeated at 95% and 90%.

## 5. Stage 1: suspect screen by elimination

Stage 1 does not try to prove anything. It **removes the accounts that need no further look**, so that Stage 2 runs on a short list. Every rule below is fixed in advance and uses no knowledge of any particular account, so the same screen can run unchanged on any other trade tape.

### 5.1 Counterparty map
For every pair of accounts (A, B): trades, volume, **expected trades and expected volume** under random matching (§2), lift = observed / expected, and the **share of each side's volume** that is with the other.

### 5.2 Over-represented partner
B is an **over-represented partner** of A if all three hold:
- **Significant:** the number of trades between A and B is far above the expected number. One-sided Poisson test, p < 0.01 after Bonferroni correction over all pairs tested.
- **Large effect:** lift ≥ 3 (A and B trade at least three times as much as chance predicts). With thousands of trades even a small deviation becomes significant, so significance alone is not enough.
- **Repeated:** ≥ 5 trades together.

### 5.3 Excess share (per account)
Excess share = Σ over over-represented partners of (observed − expected volume) / account volume.

It answers one question: **how much of this account's turnover goes to "its own" partners beyond what chance would give them.** An account that trades with whoever is in the book scores 0. This holds even if one partner takes a large raw share: a big market maker naturally takes 20–40% of everyone's flow, and that share is expected. The metric does not care whether the excess goes to one partner or is spread over many, so it covers pairs and groups alike.

### 5.4 Elimination funnel
| Step | Removed | Why it is safe to remove |
|---|---|---|
| 0. Scope | accounts outside the focus universe (§4), or with < 20 trades | too small to matter or to judge |
| 1. Even trading | no over-represented partner | the account meets counterparties as chance predicts |
| 2. Immaterial skew | excess share < 10% | the skew is too small to carry a wash scheme; typical of market makers and active traders, whose huge trade counts make small deviations significant |
| **Suspects** | what remains | go to Stage 2 (A1–A3) and Stage 3 (false-positive checks) |

Market makers get no rule of their own. A market maker that trades with everyone is removed by step 1 or 2. One that survives has a real skew towards specific accounts, and a market-maker account could itself be part of a scheme. Survivors are checked against the market-maker profile in Stage 3.

**Sensitivity.** The suspect count is reported at excess share ≥ 5%, 10% and 20%, and for lift ≥ 2 / 3 / 5, so that a reader can see how much the list depends on each choice.

**Output:** the funnel table (accounts left after each step), and the suspect list with excess share, excess volume, the number of over-represented partners and their ids.

## 6. Stage 2: core analyses on the suspects

### A1. Self-trading
Trades where taker == maker, on the full data: count, volume, share, timing.

### A2. Pair wash trading (two accounts)
For pairs of suspects that depend on each other (both shares ≥ 10%):
- **Against chance**: lift ≥ 10 with ≥ 5 trades, and a permutation null (makers shuffled within the same 5-minute interval and side) with p < 0.01.
- **Ownership does not change**: net ≤ 10% between the two accounts.
- **Standard order sizes**: share of trades at the pair's most common size, compared with each account's own size habits with other counterparties. Also, identical sizes on opposite legs: A sells X to B, then B sells X back to A.
- **Round trips**: FIFO matching of buys and sells between the two, with holding time, price difference and P&L of each round trip.

### A3. Ring / group wash trading (3+ accounts)
Suspects linked by high-lift edges (lift ≥ 10, ≥ 5 trades) form a graph. Groups are found with community detection, and each group of ≥ 3 accounts is tested:
- **Inside share**: the median member trades ≥ 25% of its volume inside the group.
- **Against chance**: permutation null on the group's internal volume, p < 0.01.
- **Ownership does not change**: every member is flat within the group (net ≤ 10%). Also, the group as a whole is flat against the rest of the market.
- **Circulation**: temporal cycles (A → B → C → A, same size, within minutes), as supporting evidence.

## 7. Stage 3: false-positive checks and supporting indicators
Each case from Stage 2 is checked against legitimate explanations:

| check | wash trading looks like | legitimate activity looks like |
|---|---|---|
| market-maker profile | few counterparties, volume concentrated on the group | many counterparties (≥ 100), mostly maker, quotes all day |
| one-off transfer | many trades, balanced | 1–4 trades in one direction (block sale between accounts) |
| inventory holding time and P&L | positions closed quickly at ~zero P&L or a small loss (fees paid to print volume) | positions held, or a spread earned from many counterparties |
| price | at the prevailing price, no impact | trades move the price, or off-market prints from sweeping resting orders |
| timing | scripted (fixed intervals, fixed seconds), synchronised accounts | follows market events and the market's daily rhythm |
| hub dependence | - | small accounts that depend on one large market maker (one-sided) |
| churning | volume returned to related accounts | quick flips against many unrelated counterparties |

The same checks are run on control groups: the largest market makers, and random groups of accounts of similar size. The test must not flag them.

## 8. Stage 4: verdict and deliverables
- **Verdict per case**: *wash trading* (Stage 2 tests pass and no legitimate explanation fits), *not wash* (explained), or *monitor* (suspicious but weak). Every case lists its evidence. In the output files these are labelled *flagged*, *cleared* and *monitor*: a verdict is a flag for review, since trade data cannot establish who owns an account.
- **Deliverables**:
  - `findings/` CSVs: the counterparty map, partner table, suspects, A1–A3 results, wash accounts and wash trades (trade ids), all with token and USD volume;
  - `REPORT.md`: method, findings, evidence, charts, alternative explanations, limitations;
  - reproducible code (`src/`, `run_all.py`), `requirements.txt`, `README.md`.
- **Validation**: permutation nulls, control groups, sensitivity of cut-offs, and a manual trade-level review of every wash case.
- **Limitations**:
  - account ids may not equal beneficial owners;
  - no order book or cancel data, so spoofing and layering are out of scope, and wash trading routed through the public book is not visible;
  - one pair, one venue, one week;
  - accounts below the volume cut-off are not screened.
