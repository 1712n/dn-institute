# Wash trading investigation (issue #1236): reproducible analysis

The findings and reasoning are in `REPORT.md`. This file explains how to regenerate every number, table and figure in it.

## Run

The trade tape is not committed (34 MB). Download it from the Google Drive link in issue #1236 and save it as `data/xms-challenge-data.csv`.

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
python run_all.py --data data/xms-challenge-data.csv --out .
```

A run takes about 6 minutes on a laptop. It writes `findings/` and `report/figures/` and is deterministic (`seed = 7` in `run_all.py`). It prints:

```
view 1 flagged: {'R1': [248, 1515, 1818, 2935, 4476, 6435, 6524, 7375, 9812, 10189]}
null: 0.004975124378109453 0 0.024
pairs: {'P1': [58, 8240]}
fingerprint ring labels [4] lookalikes [3044, 8444, 10228]
flow pairs: [{'a': 3044, 'b': 10228, 'corr': -0.4896, 'shared_minutes': 75}] next -0.2094 null min -0.5102 p 0.019801980198019802
sync groups: {'S1': [1096, 2128, 3931, 9048], 'S2': [3326, 4140]} null mean 0.96 p 0.004975124378109453
dni: clip accounts 18 two-sided [4105, 4664, 5487, 4014, 5181, 5014, 4379, 562, 885]
literature: SCC candidates 4 VM matched {'58 8240': 474, '6233 10416': 45, '965 5212 6233 10416': 10} R1 netting p 0.0004997501249375312
```

All thresholds are in the `CFG` dictionary at the top of `run_all.py`, and a run copies them to `findings/config_used.json`. The script reproduces this investigation on this tape. It reads any tape with the same six columns, but the case sections (R1, P1, the synchronised groups, M1) assume those cases are found, so on another tape some steps would need guards. On a much thinner tape, lower `min_trades` and `pair_min_trades`.

## Code

| file | what it does |
|---|---|
| `run_all.py` | runs everything in order and writes all outputs |
| `src/wtscan/data.py` | load and validate, buyer and seller from `taker_side`, previous-print price, data quality |
| `src/wtscan/matrices.py` | observed and expected pair volume and trade counts under random matching inside (5-minute bin, taker side) cells |
| `src/wtscan/embedding.py` | view 1: log-lift matrix, TruncatedSVD embedding, HDBSCAN, cluster tests, stability grid, shuffled-tape null |
| `src/wtscan/pairs.py` | pair screen (Poisson, Bonferroni) and pair mechanics (timer, mirrored sizes) |
| `src/wtscan/fingerprints.py` | view 2: 18 behavioural features per account, PCA, HDBSCAN, nearest profiles |
| `src/wtscan/evidence.py` | checks run after detection: member table, combined flatness test, size digits, price and timing |
| `src/wtscan/sync.py` | other suspicious activity: taker order blocks, synchronised-block pair screen, shifted-time null, sensitivity grid, group cards, mirrored orders of a flagged pair |
| `src/wtscan/clips.py` | standard market-health checks: recurring clip sizes and their buy/sell balance, accounts with a dominant size, second of minute, Benford KS distance, Hill tail exponent by day |
| `src/wtscan/literature.py` | published detectors as cross checks: iterative SCC counting with volume matching (Victor and Weintraud 2021), iterative network score (Sirolly, Ma, Kanoria and Sethi 2025), R1 internal netting and its random-direction null |
| `src/wtscan/flows.py` | pairs of accounts with opposite position flows: minute flows, robust scaling and detrending, pair correlations, shifted-tape null, per-second lag profile |
| `src/wtscan/figures.py` | figures in `report/figures/` |

## Outputs

| file | content |
|---|---|
| `findings/00_data_quality.csv` | rows, accounts, period, volume, duplicates, self-trades |
| `findings/01_counterparty_clusters.csv` | every view 1 cluster with size, in-group share and lift |
| `findings/03_stability_grid.csv` | view 1 re-run over 54 settings, with Jaccard overlap with R1 |
| `findings/04_null_full_pipeline.csv`, `04b_null_R1_internal_volume.csv` | shuffled-tape nulls |
| `findings/05_account_profiles.csv` | behavioural features and both cluster labels for 1,949 accounts |
| `findings/06_lookalikes.csv`, `06b_nearest_profiles_to_R1.csv` | accounts that behave like R1 |
| `findings/07_pair_screen.csv` | tested pairs with lift of 3 or more, with p-values and flags |
| `findings/08_pair_mechanics.csv` | P1 timer, mirrored sizes, price |
| `findings/09_R1_members.csv` | per-member volume, in-group share, positions, turnover |
| `findings/10_size_digits.csv`, `11_trade_behaviour.csv` | size digits, Benford distance, price and timing by trade set |
| `findings/12_flagged_trades.csv` | every flagged trade (`trade_id` = 0-based data row of the source CSV) |
| `findings/13_flagged_accounts.csv` | every flagged account with flagged volume and which views flag it |
| `findings/14_other_large_flat_accounts.csv` | large accounts that end the week flat (context, not flagged) |
| `findings/15_sync_pair_screen.csv` | account pairs with simultaneous large same-side blocks on 2 or more occasions |
| `findings/16_sync_null.csv` | flagged pairs in 200 tapes with shifted block times |
| `findings/17_sync_sensitivity.csv` | synchronised-block screen over block size and hub cut-off |
| `findings/30_flow_pairs.csv`, `30b_flow_pairs_coactive.csv`, `31_flow_null.csv` | most negative minute-flow correlations between accounts with no direct trades, and the shifted-tape null |
| `findings/32_flow_lag_profile.csv`, `33_mirror_legs.csv` | M1 per-second lag profile and its mirrored orders with prices and makers |
| `findings/18_sync_group_members.csv`, `19_sync_group_episodes.csv` | S1 and S2 members, their large blocks, joint episodes with prices |
| `findings/20_recurring_sizes.csv` | most frequent exact sizes, the account that carries each and its buy share |
| `findings/21_clip_accounts.csv` | accounts with at least half their trades on one size, one-sided or two-sided, with counterparty concentration |
| `findings/22_second_of_minute.csv` | share of trades and taker buy share per second of the minute, with the account that adds most |
| `findings/23_benford_ks.csv`, `24_size_tail_by_day.csv` | first-digit KS distance by trade set, tail exponent of sizes by day |
| `findings/25_scc_counts.csv`, `26_volume_matching.csv` | SCC persistence counts and trades labelled by volume matching |
| `findings/27_r1_internal_netting.csv` | each R1 member's net inside the ring relative to its internal volume |
| `findings/28_network_scores.csv`, `29_network_score_flags.csv` | network scores per account and trades flagged at each threshold |
| `findings/numbers.json` | every number quoted in `REPORT.md` |

## Reproducibility across machines

The committed outputs come from Linux, Python 3.13 and the versions pinned in `requirements.txt` (numpy 2.5.3, pandas 3.0.5, scipy 1.18.1, scikit-learn 1.9.1, matplotlib 3.11.2). Newer versions (numpy 2.5.5, pandas 3.1.2, scikit-learn 1.10.0) were also tested and gave the same numbers. Every random step uses `seed = 7`.

One value can be platform dependent: `null_full_max_median_internal_share` in `findings/numbers.json` (the most inward-looking cluster in the 30 full-pipeline shuffles) comes from the SVD of near-random matrices, which differs in the last bits between BLAS libraries, so it can come out slightly different on macOS. Nothing is flagged in the shuffles either way. A few columns of `findings/05_account_profiles.csv` can differ in the fourth decimal for the same reason.
