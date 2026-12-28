# Trade Review: local investigation workbench

A white, English dashboard based on [Corbel by Code and Chill](https://21st.dev/@codeandchill/components/corbel-sales-dashboard), adapted to explicit execution-data screens. It demonstrates the investigation method; it does not classify accounts as guilty or estimate a fraud probability. The React/TypeScript frontend uses Tailwind and shadcn-compatible components; analysis remains local in Python.

From the project root:

```powershell
npm ci
npm run build
python -m pip install -r requirements-analysis.txt
python -m surveillance.server --port 8765
```

Open `http://127.0.0.1:8765`. The service binds only to loopback. Files stay on this computer in `data/workbench/`, ignored by Git. Up to three runs may queue; one runs at a time. Keep the terminal running while using the dashboard. Uploads and run files remain on disk after shutdown, while the current UI session registry does not survive restart. Keep the original CSV and download the run bundle.

See `docs/CORBEL_INTEGRATION.md` for the component/style paths, shadcn setup and frontend development instructions. The complete source component is in `components/ui/corbel-sales-dashboard.tsx`; shared styles are in `src/index.css`. No retail demo data is used as investigation evidence.

## Presentation

The **About me** tab and the reading view identify Pierandrea Rollo, with background and contact links sourced from pierandrea.io. The same source data is used in both views. Open `website/index.html` for an offline presentation; its optional technical archive is at `website/technical.html`. See `docs/PRESENTATION.md` for a short walkthrough.

## Workflow

**Recommended entry point: Open full investigation.** This loads the complete local challenge investigation, not the reusable quick screens. The source checksum and all three verification manifests must match. The review page answers the assignment's three questions, exposes all 13 consolidated findings and provides the complete supporting tables, figures and analysis code.

The banner distinguishes **loaded verified results** from **recomputed controls**. After loading, **Repeat the full investigation** executes all 20 original research stages in a separate workspace, including full-population indirect discovery, global/local temporal references, 27 graph settings, duplicate scenarios, external-flow controls and verification. It never overwrites the original research archive. A successful isolated run becomes the next verified local snapshot.

The full profile is restricted to the original challenge CSV, verified by SHA256. New uploads and the synthetic demo use the explicitly labeled reusable screening profile. They are not claimed to have passed the dataset-specific full research. This distinction is methodological, not cosmetic.

1. **Data:** upload a UTF-8 CSV, confirm the six column mappings and select one trading pair if necessary. Inspect validation results, exclusions, duplicate counts and timezone handling.
2. **Methods:** set thresholds and read each method's interpretation limit. No account IDs or asset units are hardcoded. All settings are recorded.
3. **Review:** inspect observations, alternatives and next steps. Follow source-row references and capacity allocations. See coverage limits. An empty queue is not a clean bill of health.
4. **Export:** download normalized data, quarantined rows, findings, all evidence, allocations, matching sensitivity, report and manifest. Rerun with different parameters; compare counts without treating more findings as greater accuracy.

## Examples and input-format downloads

- **Open full investigation:** one click loads and verifies the complete research on `data/raw/xms-challenge-data.csv`. The source is read locally without browser re-upload. The original dataset is not redistributed in the application package.
- **Try the practice file:** one click runs the small, synthetic screening example with default settings. One invalid row intentionally demonstrates quarantine.
- **Download sample CSV:** `workbench/samples/trades-template.csv` contains six valid executions in the accepted schema. The dashboard previews the first five rows and explains each column.
- **Blank template, column guide and normalization instructions:** available next to the format preview. Use your own headers through mapping, or fill the canonical template. A populated schema example is not a suspicious-activity benchmark.

## Input contract

Required concepts: ISO execution timestamp, positive price, positive base quantity, aggressor side BUY/SELL, taker ID and maker ID. Column names can be mapped; common aliases are suggested. IDs remain strings, including leading zeros. CSV delimiters may be comma, semicolon or tab.

Explicit timezone offsets are converted to UTC. Naive timestamps stay unspecified. Mixing aware and naive timestamps stops the run. Nanosecond fractions are preserved. Invalid rows are quarantined with original row numbers; repeated rows are retained. A symbol/pair column is detected when conventionally named; map it explicitly if differently named. Multiple pairs require a selected value and are never intentionally pooled.

Limits: 100 MB, one million rows, 100,000 IDs, and 366 observed days per run. Price/quantity support up to 30 significant digits and 18 decimal places with exact dynamic integer scales. Float summaries are used for statistical comparisons. Text fields with spreadsheet formula prefixes are escaped in CSV exports; internal IDs remain unchanged.

## Methods and scope

- Capacity-constrained bilateral FIFO, with shorter/selected/longer matching-window exports.
- Reciprocal graph components and strictly chronological greedy triangles for groups of 3–25 accounts. Larger components are explicitly skipped for triangle testing. Conditional maker/taker reference counts preserve activity in time/side/size strata, but do not model book priority or calibrate group discovery.
- Alternating execution episodes in a quantity band relative to each account's modal taker bundle, rather than a fixed one-unit asset assumption.
- Indirect signed-minute quantity and count views. Candidate matching excludes direct trading pairs and uses isolated following, with near-size constraints on opposite-side patterns. Local within-hour shifted references do not calibrate population discovery. Coverage is capped by configured account count, six million matrix cells and 500 strongest candidates. Omitted accounts are reported, not cleared.
- Same-ID matches and fill-level outside feed witnesses. This differs from the case study's more extensive timestamp/side-group witness screen.

The general checks for new uploads reuse matching and graph functions from the investigation. They do not run the entire challenge-specific pipeline. The **Full investigation** on the original file includes the deeper sensitivity work, periodicity analysis, broader population references and accounting checks. Exhaustive long cycles, beneficial ownership, funding links, order-book reconstruction, fee economics and calibrated performance against ground truth are outside this version's scope.

## Reproduction without the UI

```powershell
python -m surveillance.cli workbench/example.csv --out outputs/my-investigation
```

Use `--mapping mapping.json` for a canonical-to-source column mapping; `--config settings.json` for parameter overrides; and `--pair-column symbol --pair-value BTC-USDT` for a multi-pair file. `manifest.json` records the exact configuration, source checksum, precision, exclusions, seed and scope. Reuse it with the original source file to reproduce a run; normalized CSV text exports may contain spreadsheet escapes.

The included example is synthetic, with reciprocal cycles, regular alternation, opposite-side following, same-side signals, a same-ID trade and one invalid row. Some inserted patterns may fail a control: this is intentional and useful for understanding specificity. It is not labeled training data or a benchmark for detector accuracy.

## Verification

```powershell
python -m unittest discover -s tests -v
python -m pip install playwright
python -m playwright install chromium
python scripts/check_workbench.py
python scripts/check_full_workbench.py
```

Tests cover exact accounting, nanosecond ordering, textual IDs, per-cycle capacity, input contracts, uploads, mapping, reruns, downloads, small screens, escaping and loopback request protection. Test success establishes implementation behavior, not the validity of a wash-trading conclusion. No cloud upload, external runtime scripts or services are required.

## Prepare the complete research on a fresh checkout

The application package does not redistribute the original CSV or include completed output folders. Save the original file at `data/raw/xms-challenge-data.csv`, then run these commands from the project root before using **Open full investigation**:

```powershell
python scripts/normalize.py
python scripts/context.py
python scripts/check_outputs.py
python scripts/run_investigation.py
python scripts/peer_review_checks.py
python scripts/verify_peer_review_checks.py
python scripts/run_extended.py
```

The dashboard will verify the source and all three validation manifests before opening results. The offline reading view included in the package can be opened without these steps.
