# Clean reproduction check

All 20 research stages completed in a source-only copy after the repository cleanup, using Python 3.12.10 in an isolated virtual environment. There were no normalized rows, caches or research outputs in that copy. The source SHA256 was verified before analysis. All three verification results were PASS, and regenerated findings matched findings/findings.csv byte-for-byte. The run took 210.6 seconds on the author's machine; runtime varies.

The eight accounting/input tests, frontend build, full-investigation browser checks and general upload checks also passed. The offline reading view and map checks passed at 320 and 375 pixels. These checks validate execution, not ownership, intent or detector accuracy.

The machine-readable research result is reproduction.json. Repeat the check with scripts/reproduce.py after installing the pinned analysis dependencies and obtaining the original challenge CSV.
