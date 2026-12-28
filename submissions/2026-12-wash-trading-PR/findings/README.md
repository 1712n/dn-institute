# Findings and supporting evidence

Start with findings.csv: all 13 consolidated records, including contextual findings and checks against false positives. These are not 13 confirmed wash-trading cases.

- core/: initial case tables, matching allocations, source-row evidence, alternative settings and verification.
- source/: checks on records that share times and prices, exact trade reversals and pooled accounting.
- extended/: relationships in time, alternating episodes, trades with outsiders and broader comparison checks.

The same trade may appear in several cases or analysis windows; do not add overlapping quantities. Account IDs identify records, not verified people or common owners. References such as G02 are assigned research labels.

Full population profiles, complete pair tables and normalized source data are regenerated in outputs/ by scripts/reproduce.py. They are not duplicated in Git. Original row numbers remain available for checking the evidence against the challenge CSV.
