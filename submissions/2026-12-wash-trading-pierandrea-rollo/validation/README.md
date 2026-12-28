# Clean reproduction check

All 20 research stages completed in a new Python 3.12.10 virtual environment, starting with source files and the original CSV only. There were no normalized rows, caches, research outputs or inherited Python packages in that copy. The source SHA256 was checked before analysis. All three research verification results were PASS, and the regenerated findings matched the submitted CSV byte-for-byte. The run took 196.47 seconds on the author's machine; runtime varies by system.

A separate `npm ci` and `npm run build` succeeded without an existing node_modules directory. The browser checks also passed for the full investigation, reusable file-upload checks, evidence downloads, author links, offline reading view, map and 320/375-pixel layouts. These checks validate execution and interfaces, not misconduct or statistical assumptions.

The machine-readable research result is `reproduction.json`. Repeat the check yourself using `python scripts/reproduce.py` from this submission's directory after installing the pinned analysis dependencies and obtaining the original challenge CSV.

The read-only hosted dashboard was also tested without an analysis API: all 13 findings, five pages at mobile sizes, source checksum and evidence/PDF downloads passed.
