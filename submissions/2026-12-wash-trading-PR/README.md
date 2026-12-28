# Trade Review

An evidence-based wash trading investigation for [challenge #1236](https://github.com/1712n/dn-institute/issues/1236), by [Pierandrea Rollo](https://pierandrea.io) ([IlPi21](https://github.com/IlPi21)).

Live dashboard: [inca.pierandrea.io](https://inca.pierandrea.io)

The analysis covers 634,866 trades and 10,631 account IDs over one week. A group of ten accounts and the pair 58 and 8240 warrant further investigation. The records do not establish common ownership, manipulative intent or confirmed artificial volume.

## Start here

- [Interactive investigation](https://inca.pierandrea.io): the completed dashboard, cases, charts, account map, downloads and About me.
- [PDF report](reports/Trade_Review_Pierandrea_Rollo.pdf): the main investigation and additional analysis in one document.
- [Main report](docs/investigation.en.md) and [additional analysis](docs/extended-analysis.en.md): editable Markdown, with committed figures.
- [Findings CSV](findings/findings.csv): all 13 records, including contextual findings and checks against false positives, not 13 wash-trading cases.
- [Supporting tables](findings/README.md): original row references, matching allocations, source checks and alternative settings.

## Repository layout

| Path | Purpose |
| --- | --- |
| reports/ | Final PDF and report notes |
| findings/ | Compact review tables and verification results |
| docs/ | Reports, figures, methodology, setup and validation |
| examples/ | Input templates and invented practice trades |
| surveillance/ | Python analysis engine and local service |
| scripts/ | Reproduction, exports, charts and presentation builds |
| src/, components/, lib/, public/ | React and TypeScript dashboard |
| tests/ | Accounting, matching and input-validation checks |

Local inputs, caches, uploads, generated outputs and build files are ignored by Git. Historical notes and private delivery material are archived locally, outside the public source tree. No CV or email attachment is published in this repository.

## Reproduce the investigation

Requires Python 3.12. Obtain the original CSV from the challenge link and save it at data/raw/xms-challenge-data.csv. Its SHA256 must be:

```text
4de240c561fbc8c87d929693bb0c2d849a7a4dc10607b1103d2ba1c05d2f4414
```

Run from the project directory:

```powershell
python -m venv .venv
.venv/Scripts/python -m pip install -r requirements-analysis.txt
.venv/Scripts/python scripts/reproduce.py
```

On macOS/Linux, use .venv/bin/python instead. The command executes all 20 research stages, checks three verification results, compares regenerated findings with the submitted CSV, exports the review tables and builds the offline reading view. Full population tables and normalized data are regenerated in outputs/; the source CSV is not modified or redistributed.

A source-only run in a clean virtual environment passed all three verification sets and reproduced the findings byte-for-byte. See [validation notes](docs/validation/README.md) and the [machine-readable result](docs/validation/reproduction.json). PASS validates computation, not misconduct or detector accuracy.

## Run the local dashboard

After installing analysis dependencies and reproducing the research:

```powershell
npm ci
npm run build
.venv/Scripts/python -m surveillance.server --port 8766
```

Open http://127.0.0.1:8766. The original investigation can be opened or recomputed. Uploaded files and the invented practice file use the separate general checks, with their limits recorded. Processing remains on the local computer. See [workbench instructions](docs/WORKBENCH.md).

For the hosted read-only dashboard, run scripts/build_presentation.py after reproduction and deploy data/vercel-presentation/dist to Vercel. The hosted version opens completed findings; it does not claim to analyze new uploads or recompute research. The local service retains those functions.

## Checks and builds

```powershell
python -m unittest discover -s tests -v
python scripts/check_full_workbench.py
python scripts/check_workbench.py
python scripts/check_website.py
python scripts/check_trader_map.py
python scripts/check_presentation.py
```

Browser checks require Playwright and Chromium. Build the static presentation before running check_presentation.py, or provide its --url option. The checks cover navigation, real uploads, source evidence, downloads and mobile layouts; they do not certify trading conduct.

To rebuild the PDF, install requirements-presentation.txt and run scripts/build_pdf_report.py. To package the application and prepare the challenge directory, use scripts/package_workbench.py and scripts/prepare_submission.py. See [presentation instructions](docs/PRESENTATION.md).

## Attribution and limits

Research, implementation and writing were developed with AI assistance. Initial analysis and later checks are distinguished; methodological influences are cited in the reports. Previously reported account leads are not claimed as original discoveries.

The dashboard adapts [Corbel by Code and Chill](https://21st.dev/@codeandchill/components/corbel-sales-dashboard); its attribution is retained. Author background comes from [pierandrea.io](https://pierandrea.io). Account IDs and research labels do not establish real-world identity or common ownership.
