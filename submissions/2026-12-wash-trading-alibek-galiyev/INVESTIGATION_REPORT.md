# Independent Market Surveillance Investigation: Wash Trading Analysis

**Assignment:** `1712n/dn-institute#1236` — Wash Trading Investigation Challenge  
**Dataset:** `xms-challenge-data.csv` (2026-09-21 00:00:02 UTC to 2026-09-27 23:59:10 UTC)  
**Scope:** 634,866 trades | 10,631 unique accounts | 45,302,999.90 base units (USD 429,234,828.54 notional)  
**Interactive Analysis:** [`wash_trading_investigation.ipynb`](wash_trading_investigation.ipynb)

---

## 1. Executive Summary & Verdict

**Does the dataset contain evidence of potential wash trading or other suspicious trading activity?**

**Yes — with very high confidence.** While the exchange records **zero direct self-trades** (`user_taker_id == user_maker_id`), indicating that basic single-account Self-Trade Prevention (STP) is enforced, our multi-layer statistical, network-forensic, and microstructural analysis uncovers **two distinct, statistically extreme indirect wash-trading schemes** (`CLUSTER-10` and `PAIR-2`), **one additional unsupervised common-control bot swarm with uncontrolled self-crossing** (`SWARM-11`), and several secondary watchlist leads — while systematically exonerating look-alike institutional market-making desks (`MM-8`, top MMs) and 30-second TWAP execution bots.

### Headline Findings Summary

| Group ID | Classification | Confidence Tier | Accounts | Internal Trades | Internal Base Vol | % of Market Vol | Internal Share φ(S) | Bipartite MT Lift | Collective Net Base |
| :--- | :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **`CLUSTER-10`** | Coordinated 10-Account Wash Ring | **Tier 1 — High Confidence** | 10 | 1,623 | 268,427.3 | 0.59% | **67.86%** | **93.74×** | **0.0000** |
| **`PAIR-2`** | Bilateral 5-Min Periodic Wash Pair (`58`, `8240`) | **Tier 1 — High Confidence** | 2 | 474 | 8,461.2 | 0.02% | **48.37%** | **2,508.84×** | **0.0000** |
| **`SWARM-11`** | Common-Control Bot Swarm (No Cross-Acct STP) | **Tier 1B — Excessive Self-Crossing** | 11 | 1,008 | 7,099.2 | 0.02% | 6.91% | **20.57×** *(in-window)* | -4,755.3 |
| **`LEAD-BLOCK`** | Block Round-Trip (`5968`, `7572`) | **Tier 2 — Watchlist** | 2 | 2 | 141,795.1 | 0.31% | 27.91% | 51.73× | -11,249.9 |
| **`LEAD-SWEEP`** | 30s Sweep Reversal (`679`, `7936`) | **Tier 2 — Watchlist** | 2 | 4 *(30s burst)* | 37,392.4 *(30s)* | 0.08% | — | — | — |
| **`LEAD-PROBE`** | Rapid 1-Unit Ping-Pong (`5487`) | **Tier 2 — Watchlist** | 1 | — | — | — | — | — | — |
| **`EXONERATED-MM8`** | 8-Account Institutional MM Desk | **Tier 0 — Exonerated** | 8 | 403 | 8,527.6 | 0.02% | **0.52%** | **0.625×** *(0.162× undir)* | -3,021.0 |

### Key Takeaways
1. **Tier 1 dedicated wash volume:** **2,097 internal trades** totaling **276,888.5 base units** (**~USD 2.62M** notional, **0.61%** of market volume). Including `CLUSTER-10`'s 6,317 external rebalancing/leakage trades brings the ring's full footprint to 7,940 trades (522,668.7 base).
2. **Tier 1B common-control self-crossing (`SWARM-11`):** **1,008 internal trades** (7,099.2 base; USD 70,160.49) from an 11-account bot cohort operating under indisputable common control (exact-millisecond synchronized entry/exit and 1,271 same-millisecond multi-account bursts) without cross-account STP.
3. **Price distortion vs. volume inflation:** All three clusters execute near prevailing mid-market prices (median deviation **0.68–0.95 bps** vs. tape median **0.67 bps**), consistent with **volume-inflation / fee-rebate / liquidity-incentive gaming** (or, for `SWARM-11`, uncoordinated multi-bot self-crossing) rather than aggressive ramping or spoofing.

---

## 2. Dataset Overview & Data Quality Audit

- **Rows:** 634,866 trade executions (0 null values, 0 invalid non-positive prices or amounts, strictly monotonic timestamps).
- **Exact duplicate tuples:** 6,696 (1.05%) — retained because identical fills at the same millisecond can represent legitimate split fills against iceberg or resting orders.
- **Time span:** `2026-09-21T00:00:02.652Z` → `2026-09-27T23:59:10.774Z` (7 UTC days).
- **Price & volume:** Range `8.5200`–`10.9500` (VWAP `9.4748`); base amount range `0.1`–`99,122.2`; total base volume `45,302,999.90` (USD `429,234,828.54`).
- **Sides & participation:** `330,175` taker SELL / `304,691` taker BUY; `10,631` unique accounts (`9,889` takers, `2,838` makers, `2,096` both). The top 10 accounts represent **32.1%** of two-sided participation; top 25 represent **46.4%**.
- **Feed gaps / outages:** **70 inter-trade gaps > 60 seconds** (504.7 total missing minutes), including major outages on `2026-09-22` (162.5 min, 14:15 → 16:57 UTC), `2026-09-23` (65.8 min, 14:23 → 15:29 UTC), `2026-09-21` (38.9 min), and `2026-09-24` (27.4 min, 09:32 → 10:00 UTC).

![Market Overview: Hourly VWAP, Base Volume, Active Accounts, and Feed Gaps](figures/01_market_overview.png)

---

## 3. Surveillance Methodology & Statistical Framework

Naive single-account wash rules fail in two directions: they **miss** multi-account rings (where individual members hold nonzero drift) and **falsely flag** institutional market makers, arbitrageurs, and TWAP bots. Our pipeline applies six orthogonal pillars:

1. **Direct Self-Trade Check:** Verify `user_taker_id == user_maker_id` (0 occurrences).
2. **Individual & Collective Inventory Neutrality:** Compute $\text{IR}(u) = \frac{|B_u - S_u|}{B_u + S_u}$ and group $\text{IR}(S) = \frac{|\sum_{u \in S}(B_u - S_u)|}{\sum_{u \in S}(B_u + S_u)}$, plus **external-only** net inventory $\text{IR}_{\text{ext}}(S)$.
3. **Undirected & Bipartite Maker–Taker Configuration-Model Lift:**
   - Undirected null: $E_{\text{undir}}[V_{uv}] = \frac{V_u V_v}{2 V_{\text{mkt}}}$.
   - **Bipartite maker–taker null (correcting for role asymmetry):** $E_{\text{MT}}[V_{uv}] = \frac{V_u^T V_v^M + V_u^M V_v^T}{V_{\text{mkt}}}$, with exact Poisson survival p-values on trade counts adjusted via **Benjamini–Hochberg FDR** across all 109,283 observed undirected pairs (**1,559 pairs** significant at $q < 10^{-6}$).
4. **Reciprocity, Concentration & Internal Share:** Directional reciprocity $R_{uv} = \frac{\min(V_{u \to v}, V_{v \to u})}{\max(V_{u \to v}, V_{v \to u})}$, counterparty HHI, and cluster internal share $\phi(S) = \frac{2 \sum_{u<v \in S} V_{uv}}{\sum_{u \in S} V_u}$.
5. **Temporal Periodicity & Price Deviation:** Rayleigh circular test ($z = n\bar{R}^2$, $p \approx e^{-z}$) and KS uniformity test on `timestamp mod 300s`; local price deviation in bps from the surrounding 21-trade rolling median; gross cash flow and mark-to-market PnL.
6. **Unsupervised Graph Community Detection:** Build the strong reciprocal bipartite-lift graph (`lift_mt >= 20`, `reciprocity >= 0.30`, `n >= 10`, `q_fdr_mt < 1e-6` → **58 nodes, 112 edges**) and run **$k$-core ($k \ge 5$)** and **Louvain modularity** decomposition — discovering both `CLUSTER-10` and the 9-account core of `SWARM-11` without hardcoding any account IDs.

![Market-Wide Screening: Account Volume vs. Counterparties and Pairwise Bipartite Lift vs. Reciprocity](figures/02_market_screening.png)

---

## 4. Primary Finding #1: 10-Account Coordinated Wash Ring (`CLUSTER-10`)

- **Confidence:** **Tier 1 — Very High Confidence**
- **Accounts (10):** `248, 1515, 1818, 2935, 4476, 6435, 6524, 7375, 9812, 10189`
- **Active window:** Continuous across all 7 days (`2026-09-21 00:11` to `2026-09-27 23:56` UTC; daily internal share φ = **61%–76%**).

### Key Forensic Evidence
1. **Complete Directed Clique $K_{10}$:** All **45/45 undirected** and **90/90 directed** internal edges exist. Every pair executes far above random expectation (pairwise bipartite lifts range from **72× to 202×**; aggregate bipartite lift = **93.74×**; 1,623 observed trades vs. **23.94** expected under the bipartite null, $\log_{10} p \to -\infty$).
2. **Razor-Sharp Cluster Boundary:** Internal volume share is **67.86%** overall (**64.3%–74.1%** for each of the 10 ring members). Among *all* external accounts with ≥500 base volume, the maximum share traded with `CLUSTER-10` is just **2.86%** (user `6450`), with top MM hubs at 0.7%–2.1%.
3. **Smoking-Gun Collective Zero Inventory:** Individually, every ring member carries a **3.01%–7.92%** net imbalance (`-5,822.4` to `+5,849.2` base) — deliberately or structurally evading naive single-account wash rules. Yet summed across the 10 accounts:
   - **Combined net base position = `0.000000`** (`-3.6e-12` floating-point residual).
   - **External buys (`127,120.70`) = External sells (`127,120.70`) to exact decimal precision.**
4. **Economic Irrationality:** Combined gross cash PnL is **USD +81.50** across **USD 7,476,875** total turnover (**+0.11 bps** gross). Even at modest fee tiers (1 / 2 / 5 bps), net PnL is **USD -666 / -1,414 / -3,657** — proving zero directional alpha.
5. **Execution Mechanics & Price Impact:** Ring accounts act aggressively as takers on **88.7%** of external trades (`5,601` of `6,317`), sweeping through top-of-book MM quotes (`6233`, `5914`, `10416`, `8168`, `6994`) while crossing confederate resting orders at market price (median deviation **0.68 bps** vs. tape median **0.67 bps**).

![CLUSTER-10: Directed Volume Matrix, Pairwise Bipartite Lift Heatmap, and Complete K10 Clique](figures/03_cluster10_network.png)

![CLUSTER-10: Individual Inventory Drift vs. Exact Zero Collective Net Position and Daily Persistence](figures/04_cluster10_inventory_timeline.png)

---

## 5. Primary Finding #2: Bilateral 5-Minute Periodic Wash Pair (`PAIR-2`)

- **Confidence:** **Tier 1 — Very High Confidence**
- **Accounts (2):** `58` and `8240`
- **Campaign window:** Sharp **48-hour regime switch** (`2026-09-24 00:00:04` → `2026-09-25 23:20:03` UTC). Zero bilateral trades occurred on Mon–Wed (`Sep 21–23`) or Sat–Sun (`Sep 26–27`).

### Key Forensic Evidence
1. **Abrupt Volume Takeover:** **474 bilateral trades** (`8,461.2` base; USD `78,900.30`) during Sep 24–25, accounting for **83.4% / 90.8%** of their daily volume on Sep 24 and **74.7% / 69.8%** on Sep 25. Weekly lift is **2,505.1×** undirected / **2,508.8×** bipartite MT; strictly inside the 48-hour window, bipartite MT lift remains **1,727.7×** (volume) and **564.6×** (count).
2. **Exact Symmetry & Matched Reversals:**
   - Directed flow: `58` buys **4,230.60** base from `8240`; `8240` buys **4,230.60** base from `58` (**Reciprocity = `1.000000`**).
   - **100.0%** of consecutive `(2k, 2k+1)` trade pairs share the exact same base quantity (`19.1/19.1`, `19.3/19.3`, `19.5/19.5`, ...), and **92.0%** (218 pairs) reverse direction within 600s (median Δt = **300.0s**).
   - Mirror-image weekly role counts (`58`: `339` taker / `291` maker; `8240`: `291` taker / `338` maker).
3. **5-Minute Clock Lock:** Rayleigh circular test yields **R̄ = 0.9967**, **z = 470.9** ($\log_{10} p \approx -204.5$); KS uniformity test confirms $D = 0.5199$ ($p = 1.04 \times 10^{-119}$). Median offset from the nearest 5-minute mark is **+0.06s** (IQR `[-1.91s, +2.33s]`; 98% within `±9.6s`).
4. **Zero Net Inventory & Net Loss:** Both accounts close the week at **exact `0.0000` net base**. Internal cash transfer between `58` and `8240` is virtually zero (`+$2.67` / `-$2.67`), while external trading produces **USD -1,383.32** (`58`) and **USD -544.01** (`8240`) gross losses (combined **USD -1,927.33**). Median price deviation is **0.88 bps**.

![PAIR-2 (Accounts 58 & 8240): 48-Hour Regime Switch, 5-Minute Clock Lock, and Paired Quantity Reversals](figures/05_pair_58_8240_forensics.png)

---

## 6. Tier 1B Finding: Common-Control Bot Swarm Without Cross-Account STP (`SWARM-11`)

An important validation of our **unsupervised bipartite 5-core detector** is that it automatically discovered a 9-account complete clique (`1126, 1312, 2335, 3192, 4823, 8665, 9260, 10407, 10503`) missed by high-exclusivity filters. Exact-millisecond entry/exit analysis immediately expanded this core to **11 accounts** (adding `8459` and `8635`):

- **Accounts (11):** `1126, 1312, 2335, 3192, 4823, 8459, 8635, 8665, 9260, 10407, 10503` (note: `7515` also exited at the exact millisecond `2026-09-24 09:25:12.928` as `10407`, flagged as a peripheral lead with opposite net `+2,822.6`).
- **Indisputable Common Control:**
  - `3192, 8635, 9260, 10503` all entered at the **exact same millisecond** (`2026-09-22 12:03:59.470Z`).
  - `1126 & 10407` entered at `2026-09-21 21:24:19.349Z`; `2335 & 8665` at `2026-09-21 21:25:53.546Z`.
  - `1126, 4823, 8665` all exited at `2026-09-24 09:32:17.879Z` (immediately preceding the 27.4m feed gap).
  - **1,271 exact-millisecond timestamps** feature ≥2 `SWARM-11` accounts firing taker orders simultaneously (554 with ≥4; up to **11/11 accounts firing on the exact same millisecond**).
- **Network & Volume:** Complete directed clique $K_{11}$ (**55/55 undirected, 110/110 directed edges**), **1,008 internal trades**, **7,099.2 base** (USD `70,160.49`), **33.81×** weekly MT lift (**20.57×** strictly inside its Sep 21–24 active window).
- **Why Tier 1B (Not Tier 1 Pure Wash):** Unlike `CLUSTER-10` (67.9% internal, exact `0.0000` net), `SWARM-11` trades **93.1% externally**, carries a **`-4,755.3` directional net position** (all 11 accounts are net sellers), and suffers an estimated **USD -7,648 to -10,530** MTM loss. It represents a **single-operator multi-account bot swarm failing to enforce cross-account STP** — generating real, avoidable self-crossing volume that merits compliance review.

---

## 7. Secondary Watchlist Leads (Tier 2 — Moderate / Inconclusive)

| Lead | Accounts | Key Observation | Why Inconclusive from Trade Tape Alone |
| :--- | :--- | :--- | :--- |
| **`LEAD-BLOCK`** | `5968`, `7572` | `7572` is active for only **14.2 minutes all week** (`Sep 22 12:50–13:04 UTC`), executing 200,086.4 base (`\|net\|/V = 0.00043`). **70.9%** occurs in the two largest single prints in the dataset against `5968`: BUY `42,672.9` @ `9.60` and SELL `99,122.2` @ `9.59` (**USD 1.36M**). | Order-book reconstruction reveals exact **50,000** (`9.60`) and **100,000** (`9.59`) resting limit orders where external takers (`55` takers for `7,327.1` base at `9.60`; `4` takers for `877.8` base at `9.59`) filled first before `5968` swept the remainder. Consistent with both a pre-arranged OTC-style block cross *and* genuine large institutional liquidity taken opportunistically. |
| **`LEAD-SWEEP`** | `679`, `7936` | On `Sep 27 23:55:42Z`, `679` aggressively buys `45,847.5` base across 42 makers, then reverses **30.019s later** selling `45,833.3` base across 47 makers. | Hits **58 distinct makers** in total; `7936` accounts for **40.8%** (`37,392.4` of `91,680.8` base) as the largest resting maker, alongside `6233` (13.4%), `6994` (8.1%), and `1002` (7.0%). Could reflect a fat-finger reversal or short-term momentum stop-run rather than pre-arranged wash. |
| **`LEAD-PROBE`** | `5487` | **611** of 744 trades (82.1%) are exact `1.0`-unit taker orders alternating side **99.5%** of the time (median Δt = **0.74s**). | Strongly directional overall (`\|net\|/V = 0.8470`, net seller of larger blocks) — consistent with latency/book-depth probing rather than wash trading. |
| **`LEAD-NICHE`** | `8186`, `1131`, `10340`, `5478` | Elevated lifts (`62.8×`–`113.1×` undirected) on small fills (~2–5 base) between takers `8186`/`1131` and makers `10340`/`5478`. | Low volume share (2%–8%) and zero overlap between twin makers `5478` and `10340` (`0.000×`) point to structural small-size top-of-book overlap rather than deliberate wash. |

![Secondary Watchlist Case Studies: User 7572 14-Minute Timeline and User 679 30-Second Sweep](figures/06_watchlist_case_studies.png)

---

## 8. False-Positive Analysis: Legitimate Look-Alikes Exonerated

Distinguishing **wash schemes** from **benign institutional infrastructure** is essential for actionable surveillance:

1. **8-Account Institutional Market-Making Desk (`EXONERATED-MM8`):** `[273, 951, 1424, 1698, 5688, 6155, 6176, 8826]`. Each sub-account looks like a textbook clone (~21k trades, ~410k–418k base, 94.7% maker, ~3,210 counterparties, `|net|/V ≤ 0.0022`, synchronized quote sizes). Naive Sybil or mirror-size rules flag all 8. **Yet their internal volume lift is `0.162×` undirected (`0.625×` MT volume, `0.203×` MT count — lower-tail Poisson $p \to 0$)** — proving **active cross-account Self-Trade Prevention**.
2. **Other Twin Sub-Account Pairs:** `(10045, 9595)` (`0.091×` undir / `0.119×` MT), `(7710, 4455)` (`0.000×`), and `(5478, 10340)` (`0.000×`) similarly exhibit strong cross-account avoidance.
3. **Major Single-Account MMs / Arbitrageurs (`6233`, `10416`, `5914`, `7244`):** High volume and near-zero net inventory, but diversified across 994–5,920 counterparties with low HHI and normal cross-account lifts.
4. **30-Second TWAP Execution Algos (`1357`, `7125`, `4991`, `7585`, `8406`):** Mechanical 30.0s execution intervals (`CV ≈ 0.00` for pure TWAPs), but spread across diverse counterparties with normal directional or inventory-rebalancing profiles.

![Multi-Account Surveillance Spectrum: Dedicated Wash to No-STP Swarm to Compliant Market Makers](figures/07_wash_vs_legitimate_comparison.png)

---

## 9. Limitations & Compliance Recommendations

### Data Limitations
- **No L2/L3 order-book feed:** Cancellations, resting queue priority, spoofing, layering, and IOC/FOK flags are unobserved.
- **No off-tape identity graph:** Trade-tape analytics prove *statistical coordination*, not legal beneficial ownership (no KYC, UBO, IP, device fingerprint, API key, or on-chain wallet data).
- **No fee or rebate schedule:** True net economic incentive depends on VIP maker rebates, market-making stipends, or volume-tier rewards.
- **Feed outages:** 70 gaps > 60s (504.7 min total; max 162.5 min on Sep 22) create unobserved blind spots.
- **Single-week, single-venue scope:** Pre-/post-window inventory and cross-exchange hedging are unobserved.

### Prioritized Next Steps
1. **Immediate Escalation (`CLUSTER-10` & `PAIR-2`):** Pull KYC/UBO records, API key provenance, IP/subnet logs, and on-chain funding/withdrawal graphs (checking shared deposit wallets and internal transfers) to confirm common beneficial ownership.
2. **Governance & STP Review (`SWARM-11`):** Confirm single-entity ownership of the 11 accounts, check for coordinated momentum impact during the 1,271 same-ms bursts, and require group-level STP configuration.
3. **Historical Lookback (±90 Days):** Test whether `CLUSTER-10` operates persistently and whether `PAIR-2` executes recurring 48-hour periodic campaigns.
4. **Order-Book & Rebate Audit:** Inspect raw matching-engine logs for `LEAD-BLOCK` (`5968`/`7572` `50k` & `100k` orders) and `CLUSTER-10` aggressive sweeps; audit any volume-based fee rebates or liquidity-mining payouts earned during Sep 21–27.

---

## 10. Structured Deliverables

- [`findings/suspicious_accounts.csv`](findings/suspicious_accounts.csv) — **44 accounts** across Tier 1 (`12`), Tier 1B (`11`), Tier 2 (`9`), and Tier 0 Exonerated Look-Alikes (`12`).
- [`findings/suspicious_clusters.csv`](findings/suspicious_clusters.csv) — **5 cohort summaries** (`CLUSTER-10`, `PAIR-2`, `SWARM-11`, `LEAD-BLOCK`, `EXONERATED-MM8`).
- [`findings/suspicious_transactions.csv`](findings/suspicious_transactions.csv) — **9,424 flagged/contextual transactions** (`1,623` `CLUSTER-10` internal wash, `474` `PAIR-2` internal bilateral wash, `1,008` `SWARM-11` self-crosses, `6,317` `CLUSTER-10` external rebalance/leak context, and `2` `LEAD-BLOCK` prints).
- [`wash_trading_investigation.ipynb`](wash_trading_investigation.ipynb) — Fully executed, self-contained, reproducible analysis notebook with mathematical derivations, statistical tests, and inline visualizations.
