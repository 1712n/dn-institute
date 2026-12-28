# Presenting Trade Review

## Open the presentation

Start the local server with `python -m surveillance.server --port 8766` and open `http://127.0.0.1:8766`. Select **Open full investigation** before the presentation so the results are ready. This loads and verifies completed research; it does not recompute it.

For a reading-only or offline presentation, open `website/index.html`. It contains the same explanations, all 13 findings, the account map, downloadable research files and About me.

## Suggested walkthrough

1. **The answer.** Start on Findings. Two cases deserve investigation; ownership and intent are not established. The three assignment questions are answered directly.
2. **The evidence.** Open the 10-account group or accounts 58 and 8240. Explain what happened, why it matters and the plausible alternatives. Show a supporting trade table.
3. **The connections.** Open the map. Circles are account IDs, solid lines are actual trades and dashed lines mean related timing. Connections do not establish shared ownership.
4. **The method.** Show How it works. Emphasize repeatable checks and the tests that weaken a suspicion. Detailed calculations are optional, not a prerequisite to reading the findings.
5. **The handover.** Open Downloads for the complete evidence package, report and code. About me provides background and verified contact links.

Use **Repeat the full investigation** only when you intend to run all 20 steps again. New CSV uploads use the separate general checks; do not present them as having passed the full challenge-specific research.

## Delivery files

- `outputs/investigation-website.zip`: portable offline reading view, technical archive, account map and downloads.
- `outputs/trade-review-workbench.zip`: dashboard build and source, Python service, analysis scripts, templates, reports and setup instructions. Original CSV and private uploads are excluded.
- `outputs/extended/consolidated_findings.csv`: structured record of all 13 findings.

The reading view and dashboard support the report and structured findings. The repository submission contains the research and reproduction instructions; the original source CSV is obtained from the challenge link.

## Hosted dashboard

The public dashboard at https://inca-investigation.vercel.app opens the verified completed findings immediately, with the same React interface as the local tool. It does not upload files or recompute the analysis. All evidence downloads, charts and account maps remain available. The plain reading view is at `/case-study/index.html`.

After reproducing the research and installing frontend dependencies, build it with `python scripts/build_presentation.py`. Deploy only `data/vercel-presentation/dist` to a static host such as Vercel. The build excludes the complete normalized source tape and full pair tape from the public downloads. To analyze new data or rerun research, use the local Python service.
