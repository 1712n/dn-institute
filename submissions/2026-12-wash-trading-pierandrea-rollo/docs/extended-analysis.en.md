# Extended analysis: coordination, automation and offsetting flows

By Pierandrea Rollo. This report extends the [main investigation](investigation.en.md) using the same 634,866 executions and source checksum. It examines related timing, repeated trading behavior and offsetting trades. It does not establish real-world identities, bots, common control or intent. Methodological influences and the distinction from the initial work are documented in the attribution section.

## Conclusions

3044-10228 is the strongest additional opposite-side coordination lead. Account 5487 shows regular alternating execution compatible with automation. Same-side following, including 367/1434/3533, provides a plausible copy-trading contrast. External-only flow timing adds evidence for reviewing G02, while the same check does not strengthen the 58-8240 case.

Net flow means base bought minus base sold in this week. It is not an account balance. Initial inventory, transfers and trading elsewhere are unavailable.

## Global screening without direct trades

An execution bundle groups fills with identical timestamp, taker account and taker side. All fills belong to exactly one of 311,376 bundles. These are not verified parent orders. Evidence CSVs retain original source-row references.

910 accounts with at least 20 taker bundles are eligible, giving 413,595 potential pairs. For each account, the screen constructs signed minute series of base quantity and bundle count. It excludes every pair with any direct trade during the week. Of 5,158 remaining pairs with at least 20 coactive nonzero minutes, 220 reach absolute cosine similarity of at least 0.7 in one of the two views.

Each candidate is checked for isolated one-to-one following: the follower executes strictly after the leader within five seconds, with exactly one temporal candidate in each direction. Same-side matches impose no size constraint. Opposite-side matches require quantity difference no greater than 0.5% of the larger quantity. The orientation with more matches is selected; this is temporal precedence, not proof of copying direction.

A local filter requires at least ten matches, follower coverage of at least 50% for same-side or 15% for opposite-side behavior, and observed matches greater than three times the maximum from 99 follower rotations within clock hours. **34 relationships pass: 33 same-side and one opposite-side.** This reference is conditional on selected candidates and orientation.

39 population reference runs independently rotate each account's minute series within hours, then repeat both views, candidate selection and temporal matching. The maximum absolute reference cosine is 0.9873, showing that high cosine alone is not specific. The maximum temporal count is 118 for same-side and zero for opposite-side matches. **Seven locally selected relationships also exceed the corresponding global temporal maximum: six same-side and one opposite-side. They are not seven confirmed wash-trading cases.**

The 39 runs are a coarse exploratory control, not calibration of all methods or windows. They preserve hourly structure but not common minute-level shocks, book feasibility or every form of legitimate coordination. Parameters were not preregistered. No probability of fraud is reported.

### 3044 -> 10228

Relationship C149 contains 60 opposite-side near-size matches, 36.36% follower coverage, median delay 2.5225 seconds and median quantity gap 0.2972%. There are 47 matches in the first three days and 13 in the last four; this split is descriptive, not an untouched holdout. Local rotations and the population reference runs produce no comparable opposite-side matches under this rule. Sensitivity outputs cover 1/3/5/10-second windows and 0/0.25/0.5/1% size tolerances.

Weekly account nets are -223.4 and +238.4 base, giving **+15 combined, not zero**. Hedging, common software, shared signals and feed construction are alternatives. Both accounts have systematic outside feed witnesses. Execution IDs, source transformation logs, orders and ownership data are necessary before attributing the pattern to two real operators.

### Same-side following

367 precedes 1434 in 95 matches, median delay 1.834 seconds, and 3533 in 90, median delay 1.091 seconds. Both pass local controls but do not exceed the global count of 118. All three weekly account nets are negative; combined net is -458.8 base. Copy trading or shared signals are plausible.

Six same-side edges that exceed the global temporal reference connect 116, 260, 341, 5339 and 8444, group COPY01. Even strong same-side coordination is not itself evidence of artificial volume. Dashed map links describe timing relationships, not direct trades or ownership.

## Automation-compatible activity

Profiles cover quantity concentration, periodicity over eight periods from one second to one hour, side alternation, gaps and own-taker FIFO matching at 60 seconds. Alternation excludes timestamps containing both sides. Periodicity support requires at least 30 timestamps, 20 occupied periods, a span of 20 periods and two active days.

127 accounts meet at least one automation-compatible indicator. This is not a count of identified bots or wash traders. Market making, algorithmic execution and inventory control also generate regularity. No labeled data calibrates the screen's precision.

### Account 5487

611 of its 673 taker bundles have quantity exactly one base unit. A screen across all taker accounts looks for 0.5-1.5-base bundles, strictly positive gaps no greater than 5/15/30 seconds, at least 50 bundles, duration at least five seconds and at least 80% side alternation.

| Episode on 22 September | Bundles | Duration | Alternation | Net base | Observed cash flow, quote |
| --- | ---: | ---: | ---: | ---: | ---: |
| 22:39:39.581-22:43:03.938 | 178 | 204.357 s | 100% | 0 | -0.2653 |
| 22:44:32.175-22:52:36.824 | 430 | 484.649 s | 100% | +0.3 | -3.6215 |

Both appear with 15- and 30-second maximum gaps; neither appears at five seconds. Four scenario rows therefore represent two episodes and must not be summed. The quantity band is exploratory and asset-specific. Episode boundaries affect the net. Cash flow excludes fees and inventory and is not strategy P&L.

The full-week account net is **-5,200.7 base**. These episodes support a regular execution-process hypothesis, not an account-wide flat-position claim. Wash-trading attribution needs controlled-counterparty or economic evidence.

## Zero endpoints and external-flow offset

4,715 accounts have exactly zero weekly net flow, so zero alone is common. Trades within any group mechanically cancel. Temporal offset checks therefore use only trades with counterparties outside the group.

For signed external base flow F of member i in time bin t, offset is `1 - sum_t(abs(sum_i(F_it))) / sum_t,i(abs(F_it))`. Independent within-hour rotations provide 999 references for primary/opposite-side groups and 199 for same-side components. Outputs cover 1/5/15-minute bins separately.

| Group | Combined net base | Sum of absolute individual nets | External offset, 5 min | Reference 99th percentile |
| --- | ---: | ---: | ---: | ---: |
| G02 | 0 | 38,194.6 | 38.79% | 31.78% |
| 58-8240 | 0 | 0 | 1.41% | 7.77% |
| 3044-10228 | +15 | 461.8 | 65.87% | 17.95% |

![Observed external-flow offset and the reference 99th percentile](../outputs/extended/figures/05-external-offset.svg)

For G02, no member is individually at zero. No reference draw reaches the observed five-minute offset; results also exceed the reference at one and fifteen minutes. This supports review but does not estimate misconduct probability. Dropping repeated external row occurrences changes the exact endpoint to +738.4 base.

For 58-8240, the combined zero adds no independent evidence because both accounts are individually at zero. External timing is unexceptional: 494 of 999 reference draws reach the observed value. This contrary result is retained.

3044-10228 has strong external temporal offset consistent with opposite-side matching, but this does not resolve feed provenance or ownership.

A proposed endpoint comparison for G02 required ten distinct peers while preserving net sign and preset calipers for turnover, fills, maker share and nonzero net magnitude. No feasible distinct assignment exists. **Zero reference groups can be drawn**, so the status is `insufficient_distinct_matched_peers` and the count of reference zero endpoints is unavailable, not a probability of zero. Calipers were not relaxed afterward to manufacture a result.

## Verification, attribution and remaining limits

`verify_extended.py` reconciles all source fills with bundles; checks sparse calculations against independent dense calculations; verifies 2,733 matched bundle pairs, source rows, side, size and chronology; prevents reuse within each relationship; checks absence of direct trades in behavioral relationships; and reconciles external-only group accounting and four episode scenarios. The same executions may occur across relationships or scenarios: volumes are not additive.

Methodological influences are [indirect relationships and provenance](https://github.com/1712n/dn-institute/pull/1241), [following direction](https://github.com/1712n/dn-institute/pull/1244), [multi-view screening](https://github.com/1712n/dn-institute/pull/1251) and [pooled accounting](https://github.com/1712n/dn-institute/pull/1252). Their code was neither copied nor run. Publicly described accounts are not claimed as original discoveries.

Not implemented: ownership/funding Sybil analysis, verified order reconstruction, exhaustive cycles up to six accounts, embeddings, or joint calibration of every method. A single week and pair cannot describe an entire strategy. PASS validates computation, not bots, identities, actual balances, synthetic data or intent.
