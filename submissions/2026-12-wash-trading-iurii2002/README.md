# Wash-trading investigation: reproducible pipeline

This code carries out `plan.md` on the trade tape in `data/`. It also runs unchanged on any other single-pair tape that has the same six fields. The task is described in [issue #1236](https://github.com/1712n/dn-institute/issues/1236). The written findings for this dataset are in **`REPORT.md`**.

| deliverable | where |
|---|---|
| Investigation report | `REPORT.md` (analyst narrative), `report/REPORT_auto.md` (every number, regenerated on each run) |
| Findings (CSV) | `findings/` (see the table below) |
| Charts | `report/figures/` |
| Code | `run_all.py`, `review_case.py`, `src/washscan/`, `tests/synthetic_check.py` |
| Dependencies | `requirements.txt` |

---

## 1. Reproduce the results (about 1 minute)

**Get the data first.** The trade tape is not committed to this repository. Download it from the [Google Drive link in issue #1236](https://drive.google.com/file/d/1TvQLS_0W6YV-oW1-b-FYUP-H0pt9Pjlh/view?usp=drive_link) and save it, uncompressed, as `data/xms-challenge-data.csv` inside this folder (`data/` is git-ignored). The file used for the committed results has 634,866 rows plus a header (`time_exchange,price,base_amount,taker_side,user_taker_id,user_maker_id`) and SHA-256 `4de240c561fbc8c87d929693bb0c2d849a7a4dc10607b1103d2ba1c05d2f4414`. Check it with `sha256sum data/xms-challenge-data.csv`.

```bash
# Python >= 3.12, but not 3.14.1 (networkx 3.7 excludes it)
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt

python run_all.py --data data/xms-challenge-data.csv --out .     # writes findings/ and report/
python tests/synthetic_check.py                                  # optional self-check, prints PASS/FAIL
python review_case.py --case G001                                # trade-level review of one case
```

The run is deterministic: `seed = 7` controls the permutation null and the choice of control groups. Seeds 11 and 23 give the same verdicts. Expected console summary:

```
suspects: 59
A2 candidate pairs: 157 (mutual 4); A3 groups: 10
verdicts: {"cleared": 9, "flagged": 5} | controls flagged: 0/60
```

## 2. Run on a new data sample

1. **Input format.** One CSV, one row per fill:

   | field (default name) | meaning |
   |---|---|
   | `time_exchange` | execution time, ISO 8601 |
   | `price` | price in quote currency |
   | `base_amount` | quantity in base units (> 0) |
   | `taker_side` | `BUY` or `SELL` (case-insensitive) |
   | `user_taker_id`, `user_maker_id` | account ids (integers or strings) |

   If your columns have other names, map them in a JSON config (step 3). Rows with an invalid side, a non-positive price or quantity, or a missing or unparsable timestamp are dropped and counted in `findings/00_data_quality.csv`.

2. **Run:**
   ```bash
   python run_all.py --data path/to/new.csv --out results/new_sample
   ```
   Output goes to `results/new_sample/findings/` and `results/new_sample/report/`. Use a separate `--out` for each sample so results are never overwritten.

3. **Optional threshold overrides.** Every number in the plan is a field in `src/washscan/config.py`. Override any of them with JSON:
   ```json
   { "col_taker": "taker", "col_maker": "maker", "quote_label": "USDT",
     "universe_cut": 0.95, "n_permutations": 1000 }
   ```
   ```bash
   python run_all.py --data new.csv --out results/new --config my.json
   ```
   The values actually used are always written to `findings/config_used.json`.

   *Tape length and activity.* The thresholds are scale-free (shares, lifts, p-values), so they carry over to tapes of other lengths. On a very thin tape, lower `min_account_trades`. On a very long tape, keep `n_permutations >= 200`: the p-value floor is 1/(n+1), and the test needs it below 0.01.

4. **Read the results in this order:**
   1. `report/REPORT_auto.md`: funnel, suspects, cases, controls, verdicts and figures.
   2. `findings/12_case_verdicts.csv`: one row per case, with the verdict and its reason.
   3. `findings/case_reviews/<case>_trades.csv`: every trade in a flagged case, with running positions, gaps, the prevailing price and reversed same-size legs. **Read these before signing off a case** (plan §8, manual review).
   4. Check `findings/11_controls.csv`. A control flagged as wash means the thresholds are too loose for this tape.
   5. Check `findings/06_sensitivity.csv` to see whether the flagged accounts survive other cut-offs.
   6. Write the narrative, as `REPORT.md` does for this dataset. Verdicts are evidence for a human decision, not a decision in themselves.

5. **Look at any accounts by hand,** including ones the screen did not flag:
   ```bash
   python review_case.py --accounts 58 8240 --data new.csv --out-root results/new
   ```

## 3. What the pipeline does (follows `plan.md`)

```
load + validate ─► Stage 1 screen ─► Stage 2 core tests ─► Stage 3 FP checks + controls ─► Stage 4 verdict ─► CSV, figures, report
```

| plan | module | implementation |
|---|---|---|
| §2 definitions | `data.py` | buyer/seller from `taker_side`; order = (timestamp, taker, side); net ratio = \|Σ signed\| / Σ qty |
| §2 expected volume and trades | `stage1.expected_directed` | in each (5-min bin, taker side), a taker's volume (fills) is split across the makers active in that cell, in proportion to their maker volume (fills) |
| §4 focus universe | `stage1.focus_universe` | smallest set of accounts with 99% of account volume (taker + maker); partners outside it are kept |
| §5.1 counterparty map | `stage1.counterparty_map` | per pair: trades, orders, volume, expected, lift (volume and trades), shares, net |
| §5.2 over-represented partner | `stage1.over_represented` | one-sided Poisson on trade counts, Bonferroni over all tested pairs (≥ 5 trades, touching the universe), p < 0.01, volume lift ≥ 3 |
| §5.3–5.4 excess share, funnel | `stage1.excess_share`, `stage1.funnel` | scope (≥ 20 trades) → has an over-represented partner → excess share ≥ 10% |
| §5.4 sensitivity | `pipeline.run` | universe 99/95/90% × lift 2/3/5 × excess 5/10/20%, including whether the final wash accounts survive |
| §6 A1 self-trades | `stage2.self_trades` | taker == maker, on the full data |
| §6 A2 pairs | `stage2.a2_candidates`, `describe_case` | over-represented pairs touching a suspect; tested when both shares are ≥ 10%; lift ≥ 10, permutation p < 0.01, net ≤ 10%; modal size against each account's own habit, mirrored sizes, FIFO round trips |
| §6 A3 groups | `stage2.a3_groups` | graph of strong edges (lift ≥ 10, ≥ 5 trades); dense components (density ≥ 0.5) are kept whole, others split with Louvain; groups of ≥ 3 tested on inside share, permutation p, every member flat, group net vs market, size-matched A→B→C→A cycles |
| §6 permutation null | `stage2.PermutationNull` | makers shuffled within (5-min bin, taker side) cells, 200 times; p = (1 + #null ≥ obs) / (1 + n) |
| §7 false-positive checks | `stage3.legit_checks`, `indicators.py` | market-maker profile (≥ 100 counterparties, ≥ 50% maker, active ≥ 50% of hours), one-off transfer, hub dependence, directional flow; round-trip holding time and P&L, price vs prevailing, timing (interval CV, second-of-minute), hour-of-day profile |
| §7 controls | `stage3.control_groups` | 5 largest market makers paired with their top partners, plus 50 random groups matched on volume decile, all put through the same tests |
| §8 verdict | `stage3.verdict` | see below |
| §8 manual review | `review.py`, `review_case.py` | trade-level table for each flagged case |

**Verdict rule (Stage 4).** A verdict is a flag for review, not a finding of wash trading: trade data alone cannot show who owns an account.
- **flagged**: all core tests pass (significant, against chance, mutual dependence, every member flat, and for groups the group as a whole flat against the rest of the market), *and* no legitimate explanation fits (one-off transfer, hub dependence, all members market makers), *and* at least one supporting indicator is present.
- **monitor**: core tests pass but a legitimate explanation fits or no supporting indicator is present; or the case is significant and against chance with net ≤ 30%.
- **cleared**: otherwise. The reason column lists the tests that failed and the explanations that fit.

### Implementation choices where the plan left room (all configurable)

1. **Lift for the A2/A3 "against chance" test** (`strong_lift_measure = "max"`). The plan's volume lift is biased *low* when colluding accounts trade larger lots than the market: their own wash fills inflate the maker-volume share they are measured against. The synthetic self-check showed this. A planted 5-account ring had a volume lift of about 4 and a trade-count lift of about 15, so the ring was missed. The test therefore accepts either lift ≥ 10. Stage 1 still uses volume lift exactly as the plan defines it. On this dataset, `"volume"` gives identical verdicts (checked).
2. **Dense components are not split.** Louvain cut the 10-account clique in this data into 7 + 3. Components with density ≥ 0.5 are therefore kept as one group (`dense_component`).
3. **Circulation cycles** allow ±10% size tolerance (`cycle_size_tol`). Exact-size cycles found none in the ring, where legs differ slightly.
4. **Round-trip P&L** is the median |realised P&L| per member over that member's case volume (bps). The plan asks for "~zero P&L". The price change of a single lot over minutes mostly reflects market volatility, so it is not used for this test.
5. **Group flat against the market** is a core test for groups, as the plan requires (net of the whole group against outsiders ≤ 10%). A group with no outside trades passes it.
6. **Account ids** are read as text, used exactly as written (no trimming) and factorised internally, so string ids work too, `001` stays distinct from `1`, `desk` from ` desk`, and ids such as `NA` or `NULL` are accounts, not missing values. Rows with an empty account id, an invalid side, a missing or unparsable time, or a missing, non-positive or infinite price or size are dropped and counted in `00_data_quality.csv`. Outputs always show the original ids.

## 4. Output files

| file | content |
|---|---|
| `00_data_quality.csv` | rows, drops, duplicates, period, volume, self-trades, universe coverage |
| `01_accounts.csv` | universe accounts: base and USD volume, trades, maker share, counterparties, net, active hours, market-maker profile, excess share, suspect flag |
| `02_counterparty_map.csv.gz` | every pair with ≥ 2 trades: observed and expected volume and trades, lift, shares, net |
| `03_partner_tests.csv` | pairs tested in §5.2: Poisson p, Bonferroni p, over-represented flag |
| `04_funnel.csv`, `05_suspects.csv`, `06_sensitivity.csv` | Stage 1 output |
| `07_a1_self_trades_*.csv` | A1 |
| `08_a2_candidate_pairs.csv` | over-represented pairs touching a suspect (mutual / strong flags) |
| `09_a2_pair_cases.csv`, `10_a3_group_cases.csv` | every tested case with all Stage 2 and 3 metrics |
| `11_controls.csv` | control cases, same metrics |
| `12_case_verdicts.csv` | all real cases, sorted by verdict |
| `13_flagged_trades.csv` | trade ids (`trade_id` = 0-based data row of the source CSV) of every flagged or monitor case, de-duplicated, with base and USD volume |
| `14_flagged_accounts.csv` | accounts in flagged or monitor cases: flagged volume and its share of the account's volume |
| `case_reviews/` | trade-level review per flagged case, plus `summary.csv` |
| `config_used.json` | thresholds used |

USD volume = price × base quantity (the quote currency is assumed to be USD; set `quote_label` otherwise).
