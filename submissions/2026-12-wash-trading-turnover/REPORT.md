# Short-horizon turnover and wash-trading triage

Escalate 58 / 8240 and the ten-account group for account-linkage review. On the September 21-27 tape, both previously reported cases show patterns a one-minute screen would largely miss. For the fast-turnover review, prioritize 367. Its one-minute offset share is 73.1% even after removing its largest counterparty. For 679 / 7936, most of the headline concentration comes from trades outside the size-comparable sample. Retrieve order and depth records for the four large executions in the final burst.

| Review priority | Account or pair | Evidence |
|---|---|---|
| High for possible coordinated crossing | 58 / 8240 | The 474 fills form 237 consecutive equal-size reversals between the same two IDs. No volume matches inside 60 seconds. |
| High for group linkage review | Ten-account group | All 45 member pairs trade internally. External purchases and sales cancel at group level despite material net transfers per member. |
| Medium for repeated turnover | 367 | 84.1% of 1.62 million quote units offsets inside 60 seconds. Removing its largest counterparty still leaves a 73.1% offset share. |
| Targeted follow-up | 679 / 7936, September 27 23:55:42-23:56:24 | Four fills represent 40.8% of a rapidly reversed burst. Comparable fills vanish for those four records after controlling for size. |
| Lower priority | 2199, September 22 12:30:58-12:31:21 | A single profitable reversal across 53 counterparties during a price decline visible in the surrounding tape. |

## Scope and method

The [challenge tape](https://drive.google.com/file/d/1TvQLS_0W6YV-oW1-b-FYUP-H0pt9Pjlh/view) contains 634,866 executions, 10,631 account IDs and 429.23 million quote units of turnover. I found zero same-ID executions. There are 6,696 rows identical to a previous row on all supplied fields, worth 3.21 million quote units. They remain in the main analysis because distinct fills can look identical at the reported precision. The case checks also run with exact repeats removed. [Data coverage](findings/overview.csv) · [Daily totals](findings/daily.csv)

1. Infer buyer and seller from the taker side. For each account, keep the signed change in base quantity for every fill. For each pair, use the signed change of the lower ID.
2. Match each fill's quantity against the oldest still-eligible opposite quantity. Partial fills are allowed and matched quantity is consumed once. I use 60 seconds for the main account comparison, 10 and 300 seconds for sensitivity, and 330 seconds to show the effect of allowing a small tolerance around five minutes. The amount weighted at the prices of both legs gives the corresponding quote turnover. The window measures the time between two observable fills.
3. Repeat the 60-second base-quantity allocation with a separate queue for each counterparty. With equal timestamps eligible, taking the earliest opposite quantity maximizes the base quantity that can be matched within the window. The difference between unrestricted and bilateral capacity is a lower bound on the cross-ID share needed to reach the unrestricted quantity. The strictly-later sensitivity keeps the FIFO rule and reports the feasible allocation it finds. Quote turnover can change slightly when a wider window changes the mix of prices in the matching.
4. For each account case, take up to 20 comparable accounts with at least 95% taker turnover, at least ten counterparties, and turnover and distinct execution timestamps within a factor of five. Rank them by the sum of absolute log differences in turnover, timestamp count and active hours. The comparisons are descriptive. The peer pools can contain unusual strategies. [Peer selection](findings/matched_peers.csv) · [Base capacity](findings/account_capacity.csv)
5. For a case taker, estimate the quote turnover it would have with each maker if the maker supplied the same fraction of turnover as it did to other takers in each time and taker-side stratum. Vary the time bucket from 10 seconds to five minutes and add a sensitivity using five fixed base-size bands, cut at 10, 100, 1,000 and 10,000. Exclude strata without other trades and report the coverage. For 679 at one minute, compute both baselines again on the same set of fills with size peers. This comparison reflects executed liquidity and has no order-book information. [Maker comparison](findings/maker_baseline.csv)

The screen covers 2,504 accounts and 4,680 unordered pairs with at least 20 executions. In the eligible pairs, 5.89 million of 227.54 million quote units (2.59%) had opposite quantity matched inside 60 seconds. That is 1.37% of full tape turnover. The amount measures potential short-horizon offsets. Case selection was exploratory and used both turnover and the shape of the execution sequence. [Account screen](findings/accounts.csv) · [Pair screen](findings/pairs.csv)

![Sixty-second offsets against comparable accounts, with bilateral and cross-counterparty capacity](figures/rapid_offsets.png)

## Repeated rapid reversals by 367

Account 367 traded as the taker in 1,056 executions across 107 counterparties. It offset 84.1% of quote turnover inside one minute, versus a 5.1% median among 20 peers. One peer reached 100%. The case rises to 91.9% at five minutes. Its week ends at a net sale of 407.3 base units on gross base turnover of 159,963.1 units.

Only 24.4% of its total base turnover could be offset inside one minute within the same counterparty ID, compared with 83.4% when counterparties can differ. At least 70.8% of the maximum matched base quantity therefore needs cross-ID matching. In its largest relationship, with 6233, 206,766 quote units match within one minute and net base transfer over the week is 3,951 units. Maker 6233 supplies 24.9% of 367's total turnover, versus a 14.2% baseline. The ratio falls from 1.75 to 1.47 when matching on size, with 96.6% turnover coverage. The prominence of 6233 is real in the tape, and activity with many other IDs accounts for most of the rapid offsets. [Base capacity](findings/account_capacity.csv) · [Case offsets](findings/case_offsets.csv) · [Maker comparison](findings/maker_baseline.csv)

There are 26 sessions separated by gaps over two minutes. In 14, at least 80% of turnover offsets inside one minute. The matched legs lost 1,059 quote units in total before fees (7.76 basis points of both-leg turnover). Excluding all trades with 6233 leaves 890,036 quote units offset within a minute, or 73.1% of the remaining turnover. Removing exact repeats changes the 60-second quote share from 84.1% to 83.5%. Disallowing same-timestamp matches leaves the reported share unchanged to this precision. Reversing source order within tied timestamps changes how some offsets are attributed to counterparties. [Session breakdown](findings/case_sessions.csv) · [Sensitivity](findings/case_sensitivity.csv)

![Account 367's turnover, share matched within 60 seconds, and cash flow in its ten largest sessions](figures/sessions_367.png)

I would review 367's repeated losses and order initiations alongside incentives, fee tier and any hedge activity. A market-neutral or cross-venue strategy could lose on this venue and still make economic sense. A volume incentive could also explain repeated turnover. The execution tape cannot resolve those explanations.

## Timing and market prices for 2199

Account 2199 sold 29,838.5 base units at a VWAP of 9.07707 and bought the same quantity back 22.681 seconds later at 9.03886. The cash flow on 540,552 quote units of two-leg turnover was positive by 1,140 before fees. The 25 surrounding outsider fills within one second of each batch have median prices of 9.0906 and 9.0109 respectively. Those prints are consistent with the price moving in 2199's favor. Account 2199 accounts for 37.0% of the tape turnover between the two batches, so it may have helped move the prices observed in the surrounding prints. The account could offset up to 57.6% of base turnover within the same counterparty. Removing repeated rows lowers its 60-second offset share to 99.8% and leaves a 141.6-unit net sale. [Sweep details](findings/2199_sweeps.csv) · [Outside prices](findings/2199_reference.csv)

![Account 2199 sell and buy prices against executions excluding that account](figures/market_context_2199.png)

## The 679 / 7936 concentration changes after size matching

Only 26.2% of account 679's weekly turnover offsets inside one minute. In its final burst, 889,742 quote units offset within 60 seconds across 58 counterparties, with a loss of 889 before fees. Four fills with maker 7936 account for 362,784 quote units, or 40.8% of that burst. Account 679 bought 18,695.7 base units from 7936 at 23:55:42.699 and sold 18,696.7 back 30.019 seconds later. The final burst was described in [PR #1242](https://github.com/1712n/dn-institute/pull/1242), and [PR #1237](https://github.com/1712n/dn-institute/pull/1237) lists 679 among the large takers trading with 7936. This investigation isolates the four fills and tests their market comparison. [Source rows](findings/679_7936_final_burst.csv) · [Session breakdown](findings/case_sessions.csv)

Time and side matching yields a 27.0 times observed-to-baseline ratio for 7936 over the week, covering 99.1% of 679's turnover. On the 49.8% of turnover with size peers, the same time-and-side comparison gives 1.34 times. Adding size bands on those same fills brings the ratio to 1.05 times. Most of the drop comes from narrowing the set of comparable fills. In the final burst, adding size leaves only 17.9% of 679's turnover in comparable strata, with all four fills with 7936 outside those strata. The four large executions warrant checking how much size 7936 had posted and whether any other makers offered comparable depth. Other venues, order intent and beneficial ownership remain unknown. [Maker comparison](findings/maker_baseline.csv)

![Volume comparison for 679 and 7936 before and after matching fill size](figures/maker_match_679.png)

## Bilateral reference case with 58 / 8240

This case was previously flagged in [open submissions](https://github.com/1712n/dn-institute/pull/1237). I use it as a comparison for the fast-turnover screen. All 237 adjacent two-fill blocks reverse an equal quantity between the same IDs. The median gap within the blocks is 300.040 seconds. The first block records 19.1 base units at 00:00:04.792 and the same quantity in reverse at 00:05:02.316 on September 24. [Clip check with source lines](findings/58_8240_clip_check.csv)

The 300-second threshold captures 56.6% of the pair's quote turnover, increasing to 87.4% at 330 seconds. Among the 2,107 pairs with at least 40 fills, 58 / 8240 has a 100% exact-reversal rate across consecutive two-fill blocks. The next-highest pair reaches 35.5%. Repetition, size symmetry and bilateral identity together support escalating this pair. An automated schedule, shared strategy or a peculiarity in how trades are recorded is possible. Order submission records, ownership and the original feed would help distinguish these explanations. [Pair screen](findings/pairs.csv) · [Case sensitivities](findings/case_sensitivity.csv)

![Timing of exact reversals for 58 and 8240 and the rate across other eligible pairs](figures/bilateral_clock.png)

## How the ten-account reference group moves inventory

The ten-account group identified in [PR #1237](https://github.com/1712n/dn-institute/pull/1237) and [PR #1238](https://github.com/1712n/dn-institute/pull/1238) trades across all 45 member pairs. Its 1,623 internal executions total 2.54 million quote units. Only 31,392 quote units of that internal turnover offset inside a minute within the same pair (1.24%). At member level, allowing offsets across other members increases the matched share to 21.9% within 60 seconds and 63.6% within 330 seconds. Each member's buys and sells are allocated independently, so these latter shares use both member legs as the denominator. [Group totals](findings/reference_group_overview.csv)

Group members also trade 2.40 million quote units with outside IDs. Their external flows sum to zero base units across the week, while the sum of absolute member-level net flows is 39,147.6 base units. The internal ledger always sums to zero by construction. The external cancellation instead comes from the trades the members individually select with other IDs. This is compatible with a shared desk or coordinated inventory routing. A group-level follow-up should verify common control, account mandates and the timeline of those external offsets. [Group member ledger](findings/reference_group_accounts.csv)

![Net internal and external flows by group member and the share of internal turnover that offsets quickly](figures/reference_group.png)

## Limits and next checks

The file has no order IDs, queue state, fees, rebates, inventory balances, links between accounts or reference venue. Offset allocations show which recorded flows could cancel inside a window. Actual exposure can differ with starting inventory and hedges. Equal timestamps neither identify a parent order nor establish execution sequence. The week boundaries can hide other legs. The bilateral test can miss longer or multi-account arrangements.

For 58/8240, request original execution and order IDs, order entry timestamps and account ownership links. For the ten-account group, compare external-flow timing across member IDs and verify account ownership and mandates. For 367 and the final burst of 679, request the order book, fee and incentive history, a longer execution window and evidence of cross-venue hedges. Account 2199 offers a comparison for assessing whether an account's cash flows fit the visible market move.
