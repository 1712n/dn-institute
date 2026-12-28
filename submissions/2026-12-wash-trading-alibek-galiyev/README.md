# Wash Trading Investigation Challenge (`1712n/dn-institute#1236`)

Independent market surveillance investigation of one week of trade execution data (`2026-09-21` to `2026-09-27 UTC`, 634,866 trades, 10,631 unique accounts, USD 429.23M notional).

## Headline Findings

1. **`CLUSTER-10` (Tier 1 — High Confidence):** 10-account complete directed wash clique $K_{10}$ (90/90 edges), 1,623 internal trades (`268,427.3` base, **67.86%** internal share, **93.74×** bipartite MT lift), **exact `0.0000` collective net inventory** (both total and external-only), and USD +81.50 gross PnL across USD 7.48M turnover.
2. **`PAIR-2` (Tier 1 — High Confidence):** Bilateral 5-minute clockwork wash pair (`58` & `8240`) with a sharp 48-hour regime switch (Sep 24–25), 474 trades (`8,461.2` base, **2,508.84×** weekly MT lift), exact **1.0000** reciprocity, **92.0%** matched-size reversals (≤600s), and Rayleigh clock lock $\bar{R}=0.997$.
3. **`SWARM-11` (Tier 1B — Excessive Self-Crossing):** 11-account common-control bot swarm discovered unsupervised via bipartite 5-core (110/110 edges, 1,008 internal trades, **20.57×** in-window MT lift, exact-ms synchronized entries/exits, and 1,271 same-ms bursts) trading ~93% externally with directional net `-4,755.3`.
4. **Tier 2 Watchlist & Tier 0 Exonerations:** Evaluates `5968/7572` block round-trip, `679/7936` 30s sweep reversal, `5487` 1-unit probing bot, and exonerates the 8-account institutional MM desk (`MM-8`, **0.162×** undirected / **0.625×** MT lift — active cross-account STP), top single-account MMs, and 30s TWAP bots.

## Repository Structure

```text
.
├── wash_trading_investigation.ipynb   # Main executed Jupyter notebook (full methodology, proofs, charts)
├── INVESTIGATION_REPORT.md            # Formal surveillance report with embedded figures
├── findings/
│   ├── suspicious_accounts.csv        # 44 accounts (Tier 1, Tier 1B, Tier 2, Tier 0 Exonerated)
│   ├── suspicious_clusters.csv        # 5 cohort-level summary records
│   └── suspicious_transactions.csv    # 9,424 labeled trades (wash, self-cross, context, watchlist)
├── figures/
│   ├── 01_market_overview.png
│   ├── 02_market_screening.png
│   ├── 03_cluster10_network.png
│   ├── 04_cluster10_inventory_timeline.png
│   ├── 05_pair_58_8240_forensics.png
│   ├── 06_watchlist_case_studies.png
│   └── 07_wash_vs_legitimate_comparison.png
├── data/                              # Local raw CSV (gitignored; download link below)
├── pyproject.toml
├── requirements.txt
└── .gitignore
```

## Reproducing the Analysis

### 1. Download the dataset
Place `xms-challenge-data.csv` (32.8 MB, Google Drive ID `1TvQLS_0W6YV-oW1-b-FYUP-H0pt9Pjlh`) at `data/xms-challenge-data.csv`:
- Google Drive link: <https://drive.google.com/file/d/1TvQLS_0W6YV-oW1-b-FYUP-H0pt9Pjlh/view?usp=drive_link>

### 2. Create environment & install dependencies

Using [`uv`](https://docs.astral.sh/uv/) (recommended):
```bash
uv venv .venv
uv pip install --python .venv/bin/python -r requirements.txt
```

Or with standard `venv` + `pip`:
```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

### 3. Execute the notebook end-to-end
```bash
.venv/bin/jupyter nbconvert --to notebook --execute --inplace --ExecutePreprocessor.timeout=300 wash_trading_investigation.ipynb
```
Or open interactively in JupyterLab:
```bash
.venv/bin/jupyter lab wash_trading_investigation.ipynb
```
Running the notebook regenerates all 7 figures in `figures/`, all 3 CSV files in `findings/`, and executes built-in data-integrity assertions.
