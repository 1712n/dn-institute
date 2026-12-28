# Review of public submissions

Review date: 27 December 2026. The inventory contains 17 relevant PRs, 16 open and one withdrawn. Ten reports were selected to cover different methods and conservative interpretations. Report sections and file inventories were consulted; peer programs were not run, their numbers were not independently certified and no official ranking was inferred.

## Position of this investigation

The main ten-account group and 58–8240 are already described in several submissions. Agreement is not a novel discovery or necessarily independent replication. Our useful contributions are source-row traceability, exact quantity accounting, capacity checks, sensitivity analysis and an offline evidence interface.

The original investigation was narrower than the broader submissions on feed provenance, group economics and coordination without direct trades. Subsequent, explicitly attributed checks add outside witnesses, pooled accounting, indirect screening across 910 accounts in two flow views, 39 full-screening temporal reference runs, automation profiles and external-flow offset.

This does not provide a new rank. Remaining gaps include cycles beyond triangles, calibration jointly covering every detector, verified parent orders, real fee conditions and ownership. More algorithms or smaller reference exceedance counts do not automatically improve conclusions.

## Reviewed reports

| PR | Documented focus | Relevance and limit |
| --- | --- | --- |
| [#1237](https://github.com/1712n/dn-institute/pull/1237) | Role-aware event analysis and permutation maxima | Useful discovery-calibration reference; ratios use different definitions. |
| [#1238](https://github.com/1712n/dn-institute/pull/1238) | Staged screening, case review and synthetic controls | Similar core cases; structured discovery/review separation. |
| [#1241](https://github.com/1712n/dn-institute/pull/1241) | Outside executions, indirectly related accounts and external group flows | Informed later provenance and coordination checks. |
| [#1244](https://github.com/1712n/dn-institute/pull/1244) | Same-side copying versus opposite-side following | Informed the distinction between coordination and wash-compatible offset. |
| [#1246](https://github.com/1712n/dn-institute/pull/1246) | Feed validation, timers and chronological cycles | Supports validating source provenance before conduct attribution. |
| [#1247](https://github.com/1712n/dn-institute/pull/1247) | Conservative short-horizon bilateral analysis, maker 10416 | Useful alternative interpretation; a filter's silence does not establish dataset-wide absence. |
| [#1250](https://github.com/1712n/dn-institute/pull/1250) | Capacity-constrained cycles of two to six accounts | Broader paths than our triangles; volume percentages are not directly comparable. |
| [#1251](https://github.com/1712n/dn-institute/pull/1251) | Embeddings, behavior profiles and indirect coordination | Broader initial coverage; our extension uses two flow views, not embeddings. |
| [#1252](https://github.com/1712n/dn-institute/pull/1252) | Pooled accounting, deduplication and economic scenarios | Informed accounting checks; actual venue fees remain unknown. |
| [#1253](https://github.com/1712n/dn-institute/pull/1253) | Reciprocal dependence and clear case synthesis | Useful communication reference; our work details capacity and source checks. |

PR #1245 was withdrawn and was not assessed. The other six non-sampled PRs were inventoried from metadata, not reviewed as reports. Pinned head SHAs and report URLs are in `docs/benchmark/submissions.json` and the site's inventory download. The sample is intentional, not representative of all possible approaches.

## Preserved stages and local checks

The pre-review report, findings and hashes are frozen in `docs/benchmark/`. Later code was implemented locally; no peer detector was copied or executed. Important follow-up results are:

- Four accounts, 58/3044/8240/10228, have complete outside-witness coverage at timestamp/side-group level in both roles, even after excluding all four as witnesses. Individual-fill coverage is not universally complete.
- All 474 direct 58–8240 fills have outside witnesses, none matching quantity. This does not identify the source mechanism or copying direction.
- The 474 fills form 237 disjoint consecutive exact reversal pairs, median delay 300.04 seconds.
- G02 pooled observed net is zero with pre-fee cash flow +81.50105 quote; deduplicating repeated external rows changes net to +738.4 base. The 58–8240 pool has observed cash flow −1,927.3332 quote. These are not full-strategy returns.
- Eight observed execution gaps exceed ten minutes; the largest is about 162.52 minutes on 22 September. Inactivity and missing data cannot be distinguished.

The extended indirect-flow screen produces 34 locally selected relationships, seven also exceeding the corresponding global temporal maximum. These are exploratory coordination findings, not seven wash cases. The interface helps review the evidence; it does not validate peer claims or replace model scrutiny.
