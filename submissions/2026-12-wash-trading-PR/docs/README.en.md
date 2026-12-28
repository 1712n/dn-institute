# Reproducing the investigation

Requires Python 3.12 and the source CSV from challenge #1236 at `data/raw/xms-challenge-data.csv`. Run commands from the repository root.

The single-command entry point is `python scripts/reproduce.py` after installing `requirements-analysis.txt`. It executes all 20 research stages, checks the three verification results, compares regenerated findings with `findings/findings.csv` when that submitted file is present, and rebuilds the reading view. It was verified in a new virtual environment and a source-only directory without existing outputs or caches. The equivalent expanded commands are below.

```powershell
python -m pip install -r requirements-analysis.txt
python scripts/normalize.py
python scripts/context.py
python scripts/check_outputs.py
python scripts/run_investigation.py
python scripts/peer_review_checks.py
python scripts/verify_peer_review_checks.py
python scripts/run_extended.py
```

The initial pipeline produces account/pair profiles, candidate groups, FIFO matching, chronological triangles, references, sensitivity results and verification. The post-review checks examine outside witnesses and pooled accounting. The extension adds indirect screening, profiles, episodes, external offsets and rebuilt English figures, map and website.

The intermediate cache is keyed to the source SHA256. Original data is not included in the website download. No external detector code or protected account information is fetched by analysis scripts. Fixed seeds make the reference calculations reproducible. Results are in `outputs/investigation/`, `outputs/benchmark/` and `outputs/extended/`.

Open `website/index.html` directly in a browser. No server, CDN or network connection is needed for the interface. External references open only when selected. The full account map is a separate local file. `outputs/investigation-website.zip` packages the site and its downloads.

Optional browser verification:

```powershell
python -m pip install playwright
python -m playwright install chromium
python scripts/check_trader_map.py
python scripts/check_website.py
```

These checks cover source-linked navigation, filters, case examples, maps, English copy, local downloads and layouts down to 320 pixels. They do not certify misconduct or statistical assumptions.

English reading order: [core report](investigation.en.md), then [extended report](extended-analysis.en.md). Historical working documents and frozen analysis stages remain in the research archive. The English reports cite methodological influences. Code and writing were developed with AI assistance.
