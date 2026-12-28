# Wash trading investigation: challenge 1236

By [Pierandrea Rollo](https://pierandrea.io).

Start with [REPORT.md](REPORT.md), or read [the PDF report](REPORT.pdf). It answers the three assignment questions and distinguishes reasons for investigation from proof of manipulation. The complete structured result is [findings/findings.csv](findings/findings.csv): 13 records, including contextual findings and checks against false positives, not 13 wash-trading cases. The public reading view is at https://inca-investigation.vercel.app.

The two main review priorities are a group of ten accounts and the pair 58 and 8240. Timing between accounts 3044 and 10228, repeated behavior by 5487 and repeated records for 1997 are separate leads. Ownership, intent, actual balances and confirmed artificial volume cannot be established from this file.

## Reading options

- [Main report](REPORT.md): methodology, evidence, alternatives, figures and conclusions.
- [Additional analysis](docs/extended-analysis.en.md): timing, automation and external trades.
- [Reading view](website/index.html): open locally for plain-language cases, downloads, map and About me. GitHub displays the HTML source; download the directory to open the page in a browser.
- [Evidence tables](outputs): source-row references and the supporting checks. Four large population tables are regenerated rather than duplicated in the submission.

## Reproduce from the source file

Requires Python 3.12. Download the original CSV using the link in [issue #1236](https://github.com/1712n/dn-institute/issues/1236), then save it at `data/raw/xms-challenge-data.csv`. The source is not redistributed here. Its SHA256 must be `4de240c561fbc8c87d929693bb0c2d849a7a4dc10607b1103d2ba1c05d2f4414`.

Run from this submission's directory, not the upstream repository root:

```powershell
python -m venv .venv
.venv/Scripts/python -m pip install -r requirements-analysis.txt
.venv/Scripts/python scripts/reproduce.py
```

On macOS/Linux, use `.venv/bin/python` instead. The command executes all 20 research stages, checks all three verification manifests, compares the regenerated findings byte-for-byte with the submitted CSV, rebuilds the reading view and writes `outputs/reproduction.json`. No pre-existing normalized files, caches or research outputs are needed. PASS validates computation, not misconduct or statistical assumptions.

The four regenerated tables omitted from Git are `pair_features.csv`, `pair_conditional_reference.csv`, `eligible_taker_bundles.csv` and `account_periodicity.csv`. Normalized data and full account/pair aggregates are also regenerated from the original source.

## Optional interactive dashboard

To regenerate the optional PDF after the research, install `requirements-presentation.txt` and run `python scripts/build_pdf_report.py`. The committed PDF combines the main and additional reports; the Markdown sources remain the primary reproducible text.

After reproduction, install a Node.js version supported by Vite (tested with 22.14), then:

```powershell
npm ci
npm run build
.venv/Scripts/python -m surveillance.server --port 8766
```

Open `http://127.0.0.1:8766` and choose **Open full investigation**. It verifies and loads completed results. **Repeat the full investigation** runs the research again in a separate folder. Uploaded CSVs and the invented practice file use the separate general checks; they are not described as full challenge investigations. Files remain on the local computer.

## Checks and attribution

`python -m unittest discover -s tests -v` checks the reusable analysis engine. Optional browser checks require Playwright and Chromium. Research verification is part of `scripts/reproduce.py`.

The initial work and subsequent checks are explicitly distinguished in the findings and reports. Methodological influences from other public investigations are cited; their code was not copied or executed. No claim of novelty is made for previously reported account leads. Research, implementation and writing were developed with AI assistance. The dashboard uses the Corbel component by Code and Chill, with attribution retained in `docs/CORBEL_INTEGRATION.md` and its source.

## Host the completed dashboard

`python scripts/build_presentation.py` creates a static presentation of the actual React dashboard at `data/vercel-presentation/dist`, using the verified completed research. It can be deployed to Vercel without a Python backend. The hosted version opens directly on the findings and makes no claim to analyze uploads or rerun controls. Those operations remain in the local service. The full normalized source and complete pair tape are not copied into the public build.
