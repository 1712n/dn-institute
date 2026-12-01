

# Insider trading on Polymarket, November 2025 to May 2026: organization-decided markets

## Summary

- I looked for insider trading in the Polymarket markets where someone can know the outcome first: those where one organization decides, such as Google's Year in Search lists. The study covers {{events.in_window}} events that closed between Nov 1, 2025, and May 1, 2026: {{events.searched}} decided by an organization, {{events.control}} settled by public data and used as controls, and {{events.out_of_scope}} out of scope.
- Polymarket's default trade list shows one side of each trade. I decided to pull both: {{tapes.fills}} rows, and {{tapes.maker_share}} are rows the default list leaves out. The charged wallet in the Google case is the only charged wallet I know of in these events, and the default list leaves out 95% of its rows and more than half of its dollars.
- I wrote the tier rules down on Oct 29, before the first run, and finished the event labels on Oct 30, before the final run. They sort {{tiers.wallets}} wallets into four tiers by how much each had on bets that paid off before the market moved, and how early. Seven are High and {{tiers.medium}} are Medium. The charged Google wallet is first, but I built the method with that wallet in view, so the fairer test is four known wallets I held out. The Axiom wallet is 6th in High. The other three are misses.
- After the first run, I decided to adjust three rules. Most of the wallets my rules put in High, 52 of 83, had paid an average of 90 cents or more a share for their early buying: near-certain bets that pay only a few cents a share. The numbers above use the adjusted rules. Under my original rules, {{sens.rules_as_pre_registered_all_three_amendments_rev.high}} wallets reach High instead of {{tiers.high}}, and the charged wallet is first either way.
- Two findings go beyond the known cases. The charged wallet also traded Gemini release-date markets: $917,412 of buys that neither complaint mentions. The press reported it ([Gizmodo, Dec 6, 2025](https://gizmodo.com/polymarket-user-accused-of-1-million-insider-trade-on-google-search-markets-2000696258)), and this is the first full measure I have found. A second wallet, which has traded only Google markets, lands in the Medium tier. The money is small, and skill or copying would explain it just as well as inside information.
- [Inca's report](https://inca.digital/intelligence/polymarket-insider-report/) starts from wallets that, as of Nov 1, 2025, had traded 10 markets or fewer and realized at least $30,000 in profit. The Axiom and Maduro wallets pass that cut. The charged Google wallet traded 92 markets and would be left out before any scoring, which is why I set no limit on how many markets a wallet can trade.
- The first stage, a score for bets shaped like an informed bet, does not find insiders by itself. The other five High wallets each have a plausible innocent reading, so I do not count any of them as a new lead.
- None of this proves insider trading. A flag is a reason to look closer, and for each wallet I discuss I give the innocent explanation that could account for it.

![Diagram of the study: Data API, tapes and books feed a bet-shape score and five tier checks, which give the tiers that are then read by hand](figures/fig7_method.png)

How the study goes from data to flags.

## What was measured and from where

Polymarket's default trade list shows only one side of each trade: the taker, the wallet whose order matched one already waiting on the book. It leaves out the maker, the wallet whose order was waiting. A wallet that trades mostly through waiting orders almost disappears from that list, and the charged wallet in the Google case is one. 95% of its rows are maker fills. The default list shows 233 of its 5,133 rows, 70 of its 92 markets and $2.32M of its $5.00M (`phase2/default_list_check.py`). So I pulled both sides of every fill.

![Bar chart: the charged wallet's rows and dollars in the seven Year in Search events, on the default list and with both sides](figures/fig2_default_feed.png)

The same wallet in the seven Year in Search events it traded.

The events come from a full sweep of Polymarket's closed events, narrowed in these steps.

| Step | Count |
|---|---|
| Closed events with reported volume of at least 100,000 and an end date or closing time in the window | 37,897 |
| Kept by the tag and title filters | 935 |
| With five halftime-show events added, kept despite their sports tag | {{events.swept}} |
| Closed between Nov 1, 2025, and May 1, 2026 ({{events.window_excluded.before}} closed before, {{events.window_excluded.after}} after) | {{events.in_window}} |
| Of those: decided by an organization, public-data controls, out of scope | {{events.searched}}, {{events.control}}, {{events.out_of_scope}} |
| Markets in the {{events.in_window}} events | {{markets.in_window}} |
| Markets that traded at least once | 7,057 |
| Rows in their tapes | {{tapes.fills}} |

An event is in the study if it closed inside the window, and every fill on its markets counts, whenever it was made. So a wallet's early buying can start before Nov 1: five of the seven High wallets began theirs before then, the earliest on Jun 26, 2025 (`data/v4/anticipation.csv`).

A row is one wallet's side of one filled order, so a taker order matched against three makers is one taker row and three maker rows. Two limits in Polymarket's API had to be worked around. Its older trade feed will not page past 10,000 rows, which cuts off a busy market's history, so I used the v2 cursor feed, which has no such limit. Its event list, Gamma, will not page past 2,100 events and returns an HTTP 422 error. My first sweep read that error as the end of the list and stopped there; the keyset endpoint fixed it.

I tested the tapes three ways, and each test has a limit.

- Against the blockchain. Every Polymarket trade settles on the Polygon chain, so the tapes can be checked against it. All 3,360 of the charged wallet's transactions in the tapes, as built on Oct 29, match its on-chain ledger of USDC.e, a dollar stablecoin, to the cent: $3,677,150 of buys and $100,053 of sales. That covers about a third of the wallet's 92 markets. I also drew 200 tape rows at random from 20 study markets. All 200 are on chain, across three exchange contracts, and all 637 orders filled on those markets in the same 186 transactions are in the tapes. Both checks test rows the tapes already hold. Neither can show that a whole transaction is missing.
- Against Polymarket's own volume. Polymarket publishes a volume figure for each market. It behaves like shares traded, counted once; that is my reading of the arithmetic, and Polymarket does not document it. The tapes match it within 1% for 6,645 of 6,907 markets (96.2%). In 240 markets Polymarket reports more than the feed returns, about 0.05% of volume in all. I cannot tell from this data whether the feed is missing fills or Polymarket's figure overcounts.
- A defect I found in the Data API. In markets that charged a fee, from Mar 11 to Apr 28, 2026, the API takes the fee off a taker's buy twice, so it records too few shares. The pipeline corrects those rows before anything is scored. In the 200-row sample, 199 rows agree with the chain as recorded. The other is a fee-period taker buy, and it agrees exactly after the correction. That is one case, so it supports the fix without proving it across the board.

## The calibration case: the charged Google wallet

I built the method with one wallet in view, so its result here shows how the method was designed and does not test it. It is the only wallet in the {{events.in_window}} study events that I know to have been charged: the US Attorney for the Southern District of New York ([complaint](https://www.justice.gov/usao-sdny/media/1442621/dl)) and the CFTC ([complaint](https://www.cftc.gov/media/14046/ENF_SpagnuoloComplaint052726/download)) both brought cases over its trading in Google's Year in Search markets. What its result shows is that the method can see this kind of trading. Whether the method works on wallets it was not built around is tested by the held-out cases under Findings.

The [SDNY complaint](https://www.justice.gov/usao-sdny/media/1442621/dl) says the wallet "risked approximately $2,754,092" on about 25 outcomes between Oct 15 and Dec 4, 2025. With both sides of each trade, my data gives $2,754,091.63 for the same events, counting buys plus sales. That is within a dollar of the complaint. Buys alone come to $2,731,917.59, so the complaint's figure appears to count sales as well as buys. The default list shows $1,602,743.97 for the same events, so it could not have reproduced the complaint's figure.

![Two panels: the charged wallet's net position in the #1 searched event by fill side, and the price of the eventual winner with the wallet's buys, enlarged in an inset](figures/fig1_calibration_case.png)

The charged wallet in the "#1 searched" event: dollars committed by fill side (top), and the price of d4vd YES, the eventual winner, with the wallet's buys and the public clock (bottom).

Whether a trade came before the news depends on when the news is said to have arrived. The complaint says the page went live five to six hours earlier than planned and that Google caught it at approximately 03:45 UTC on Dec 4, 2025, but it gives no clock time for when the page went live. The tape shows the first sweep of the winner: at 03:04:11 UTC the wallet below began buying d4vd YES in rapid 40-share clips, 41 minutes before the complaint's time. It was not the first buyer: 154 wallets had bought d4vd YES before the price jumped (`phase2/crowd_pick_2026-10-28.csv`). The winner's price crossed the market-clock threshold at 03:06:29, and the long shots that won the other Year in Search lists re-priced between 03:07 and 03:17. I use 03:04:11 as this event's public clock, because those minutes decide which buys the rules treat as following the news. It is a reading of the tape, not a dated source.

![Price of d4vd YES on Dec 4, 2025, with the tape's public clock at 03:04:11 UTC and the complaint's time of about 03:45 UTC](figures/fig3_two_clocks.png)

The winner's price that morning, with both clocks. The red dots are the buys of wallet 0x6b592c31...

That wallet shows why the choice of clock matters, and why this clock is weak for it. It bought d4vd YES, the winning outcome, in 415 fills worth $2,322 in all, between 03:04:11 and 03:05:29, and its buying took the price from about 11 to 18 cents. Its own first buy sets the clock, so the tier rules rank it Explained #246 by construction. With the clock at the threshold crossing, 03:06:29, it is Low #897 on its small stake instead, and no other wallet changes tier (`phase2/judgment_calls_check.py`). Its timing fits a fast reaction to the leaked page or a trader who saw the page first, and the tape cannot tell them apart. Either way it is not flagged. An earlier run rounded first-buy times down to the minute and so ranked it Low; fixing the rounding moved it to Explained and moved no other wallet.

The first-stage score measures how much a book looks like one informed bet. A book is everything one wallet bought and sold in one event. The score does not single out the charged wallet's Year in Search book, though its best book, in a Gemini release market, ranks {{case.google.end.best_rank}}th of {{end.ranked_books}}. The Year in Search book ranks {{case.google.end.rank}}th of {{end.ranked_books}} overall and {{case.google.end.event_rank}}th of {{case.google.end.event_books}} in its event, because the book covers its cost under 26 of the 28 outcomes that traded. Counting only its fills from Nov 1, when the study window opens, it ranks 1st of {{clip.ranked_books}}. I also replayed the ranking at fixed dates before the reveal, each time using only the trades that existed by then. The wallet ranks between 2nd and 25th in its event at every date, from six weeks out to the last minute.

![The charged wallet's rank by bet shape among the qualifying books of its event, at twelve cutoffs before the public clock](figures/fig5_replay.png)

The replay: the wallet's rank at each cutoff, against the qualifying books in its event.

The tier rules look at timing against the market clock and ignore shape. They rank the wallet High #1 of {{tiers.wallets}}, and it stays High #1 in the base run and in all 13 sensitivity variants.

## Method

### Stage 1: the bet-shape score

The first stage scores how much a book is shaped like an informed bet. The score multiplies four factors: size (the log of the book's cost), coherence (the share of its cost that pays under its best outcome), odds (one minus the priced chance that the book breaks even) and asymmetry (how much more than its cost it pays if its story is right). Each factor alone rewards the wrong books: coherence and asymmetry favor tiny lottery bets, and size favors market makers. Multiplying them means a book has to score on all four. Some books are set aside before scoring: those below the $5,000 cost floor, in control events, held by tagged market makers, able to lose at most a tenth of their cost, or priced inconsistently with their payoff. That leaves {{end.ranked_books}} books from {{end.ranked_wallets}} wallets. {{end.score_zero.books}} of them score exactly zero, and I quote no ranks inside that tie.

By itself the score does not find insiders, on two tests. First, with the control events let back in, their books take {{placebo.end.top100.observed}} of the top 100 places, against {{placebo.end.top100.expected}} expected from their share. So the score does not favor the events where an insider could exist. Second, in the main ranking, {{end.top100.covered}} of the top 100 books covered their cost, against {{end.top100.expected}} expected at market prices. So high scores did not win more often than their prices implied. The score is shown beside each wallet in the tables. The tier rules below do not use it.

### Stage 2: trader tiers

The second stage ranks wallets, which is what the brief asks for. I wrote its rules down on Oct 29, before the run, with a reason for each threshold. The rules depend on two clocks. The market clock is the moment an event's eventual winner jumped in price, read from the trade data. The public clock is the moment the public could know the outcome, taken from a dated source where one gives the time. For two events it is read from the tape instead: the #1 searched event, as described above, and TIME's Person of the Year, where the leak was reported at 22:01 UTC, after the market had re-priced at 21:39, so the clock is the re-pricing (`data/v4/public_clock.csv`). Money that went in before the market clock is called early money here.

Each book goes through five checks in order. The first check it meets sets its tier, and a wallet takes the tier of its best book.

1. Explained: the event was settled by public data, the event's public clock came at or before the first paying buy, or less than half the money was early.
2. Low: a liquidity provider (tagged as a market maker, or paid a maker rebate), or less than $5,000 early with fewer than three repeat books. A repeat book is a winning book in an organization-decided event with at least 90% of its money early.
3. High: at least 90% of the money early, at least $25,000 of it, at least 24 hours ahead, in an event an organization decides, and the bet paid.
4. Medium: at least half the money early, an organization-decided event, a win, and either $5,000 early or three repeat books.
5. Low: everything else.

![Bar chart of the 10,400 wallets by the check that set their tier](figures/fig4_tier_counts.png)

Where the {{tiers.wallets}} wallets land: {{tiers.high}} High, {{tiers.medium}} Medium, {{tiers.low}} Low and {{tiers.explained}} Explained.

The tiers are the ranking the brief asks for: High is the likeliest to involve inside information, then Medium, then Low, and Explained last. They are an order, not probabilities. Within a tier, wallets are ordered by their early dollars in positions that paid. In an event with several outcomes, a bet against a name that lost also pays, and that is where almost all of the charged wallet's $2,103,768 sat. The 22 individual tests behind the checks are listed in `data/v4/heuristics.csv`, with how often each one fires on known cases, negative cases and controls, where that applies.

The first run showed a gap. Of the 83 wallets my rules put in High, 52 had paid an average of 90 cents or more a share for their early buying, and 71 had paid 70 cents or more (`data/traders_ranked_v3prov_endonly.csv`, the first run's ranking). So after that run I changed three rules in one decision and made the changed rules the main result. My pre-registration, the plan I wrote before the run, said any later change would be shown as an extra row with the original kept as the main result. This departs from that plan, so the table shows the original rules beside the new ones.

- Upside gate: early buying counts toward High, or toward Medium on stake, only if it could have won at least that tier's stake threshold, measured as shares minus cost. At 95 cents a NO needs about $475,000 at risk to reach High and about $95,000 to reach Medium on stake, so the crowds buying near-certain bets drop out of High. No High wallet's early buying averaged 95 cents or more. One Medium wallet clears the bar on stake, with $377,252 at 96 cents, and eight more averaged 95 cents or more but qualify on repeat books, which the gate does not cover.
- Net early buying: early buys are counted minus early sales, the way every other cost in the study is counted.
- Rebates inside the window: a maker rebate marks a wallet as a liquidity provider only if it was paid inside the study window. 84% of rebate rows fall after the window, and the earliest is on Jan 7, 2026.

Under the original rules, {{sens.rules_as_pre_registered_all_three_amendments_rev.high}} wallets reach High instead of {{tiers.high}}. That is fewer than the first run's 83 because the final run had more complete data. It checked every wallet for maker rebates, which made 43 of the 83 liquidity providers under the original rule. It also knew whether bets sold before the outcome had won, which added 12 (`phase2/preregistered_high_2026-11-30.csv`), and 2 wallets dropped out because their events closed outside the study window. The charged wallet is High #1 under both sets of rules and in every row of the table. The upside gate accounts for most of the difference between {{sens.rules_as_pre_registered_all_three_amendments_rev.high}} and {{tiers.high}}: with only that rule removed, High holds {{sens.no_upside_gate_as_pre_registered.high}}.

| Variant | High | Medium | Charged Google wallet | Axiom wallet |
|---|---|---|---|---|
| Final rules | {{sens.base.high}} | {{sens.base.medium}} | {{sens.base.case.google}} | {{sens.base.case.axiom}} |
| Rules as pre-registered (all three amendments reverted) | {{sens.rules_as_pre_registered_all_three_amendments_rev.high}} | {{sens.rules_as_pre_registered_all_three_amendments_rev.medium}} | {{sens.rules_as_pre_registered_all_three_amendments_rev.case.google}} | {{sens.rules_as_pre_registered_all_three_amendments_rev.case.axiom}} |
| No upside gate (as pre-registered) | {{sens.no_upside_gate_as_pre_registered.high}} | {{sens.no_upside_gate_as_pre_registered.medium}} | {{sens.no_upside_gate_as_pre_registered.case.google}} | {{sens.no_upside_gate_as_pre_registered.case.axiom}} |
| Early buying counted gross (as first built) | {{sens.early_buying_counted_gross_as_first_built.high}} | {{sens.early_buying_counted_gross_as_first_built.medium}} | {{sens.early_buying_counted_gross_as_first_built.case.google}} | {{sens.early_buying_counted_gross_as_first_built.case.axiom}} |
| Rebate test on any date (as written) | {{sens.rebate_test_every_candidate_checked_any_date_as_.high}} | {{sens.rebate_test_every_candidate_checked_any_date_as_.medium}} | {{sens.rebate_test_every_candidate_checked_any_date_as_.case.google}} | {{sens.rebate_test_every_candidate_checked_any_date_as_.case.axiom}} |
| Rebate test on profiled wallets only (as first run) | {{sens.rebate_test_on_profiled_wallets_only_as_first_ru.high}} | {{sens.rebate_test_on_profiled_wallets_only_as_first_ru.medium}} | {{sens.rebate_test_on_profiled_wallets_only_as_first_ru.case.google}} | {{sens.rebate_test_on_profiled_wallets_only_as_first_ru.case.axiom}} |
| High stake threshold $10k, not $25k | {{sens.high_stake_10k.high}} | {{sens.high_stake_10k.medium}} | {{sens.high_stake_10k.case.google}} | {{sens.high_stake_10k.case.axiom}} |
| High stake threshold $50k, not $25k | {{sens.high_stake_50k.high}} | {{sens.high_stake_50k.medium}} | {{sens.high_stake_50k.case.google}} | {{sens.high_stake_50k.case.axiom}} |
| High early-share threshold 0.8, not 0.9 | {{sens.high_pre_share_0_8.high}} | {{sens.high_pre_share_0_8.medium}} | {{sens.high_pre_share_0_8.case.google}} | {{sens.high_pre_share_0_8.case.axiom}} |
| High lead threshold 6 hours, not 24 | {{sens.high_lead_6_h.high}} | {{sens.high_lead_6_h.medium}} | {{sens.high_lead_6_h.case.google}} | {{sens.high_lead_6_h.case.axiom}} |
| Liquidity providers by market-maker tag only | {{sens.lp_by_market_maker_tag_only_added_after_first_ru.high}} | {{sens.lp_by_market_maker_tag_only_added_after_first_ru.medium}} | {{sens.lp_by_market_maker_tag_only_added_after_first_ru.case.google}} | {{sens.lp_by_market_maker_tag_only_added_after_first_ru.case.axiom}} |
| Own trades left out of the market clock | {{sens.own_trades_left_out_of_the_clock_added_after_fir.high}} | {{sens.own_trades_left_out_of_the_clock_added_after_fir.medium}} | {{sens.own_trades_left_out_of_the_clock_added_after_fir.case.google}} | {{sens.own_trades_left_out_of_the_clock_added_after_fir.case.axiom}} |
| Peak win measured at the outcome (as first built) | {{sens.peak_win_peak_position_at_the_outcome_as_first_b.high}} | {{sens.peak_win_peak_position_at_the_outcome_as_first_b.medium}} | {{sens.peak_win_peak_position_at_the_outcome_as_first_b.case.google}} | {{sens.peak_win_peak_position_at_the_outcome_as_first_b.case.axiom}} |
| P2P sale event treated as team-decided | {{sens.p2p_sale_event_as_team_decided.high}} | {{sens.p2p_sale_event_as_team_decided.medium}} | {{sens.p2p_sale_event_as_team_decided.case.google}} | {{sens.p2p_sale_event_as_team_decided.case.axiom}} |

### Controls

The {{events.control}} control events, settled by public data, go through the same pipeline. That gives the first-stage ranking and most of the individual tests a base rate to compare against. Market makers are tagged by how they trade: at least 80% of a wallet's fill dollars are resting orders, and at least half of its cost sits in markets where it holds both YES and NO. I also checked whether any wallet wins more often than its prices imply. `data/v4/track_record.csv` compares each of 492 repeat wallets' wins with the wins its prices implied. One wallet is significant at p < 0.01, where chance alone would give about five, so the tiers do not use a track record.

## Findings

### The seven High wallets

This is the ranking the brief asks for, top tier first. Early dollars are money in positions that paid, bought before the market clock. Lead is how far ahead of that clock the buying was, on a cost-weighted average.

| High | Wallet | Event | Early dollars | Lead (days) | Reading |
|---|---|---|---|---|---|
| #1 | 0xee50a31c... | #1 Searched Person on Google | $2,103,768 | 12.3 | Charged; the design case |
| #2 | 0x8795bcb2... | #1 Searched Person on Google | $289,648 | 32.6 | Broad professional |
| #3 | 0xc851cd9b... | #1 Searched Person on Google | $182,415 | 45.7 | Broad professional |
| #4 | 0x06ecb7e7... | TIME 2025 Person of the Year | $81,686 | 37.2 | Broad professional |
| #5 | 0xbd7081ea... | Domino's quarterly earnings | $80,942 | 2.8 | Bought about 180,000 shares of each side within four hours, mostly against one wallet doing the same: no net bet on the outcome (`phase2/matched_pair_check.py`) |
| #6 | 0x1d9af60c... | Which company ZachXBT would expose | $65,800 | 1.1 | Named in the press; held out |
| #7 | 0x97f3f9f1... | Highest grossing movie in 2025 | $27,189 | 116.3 | A view on public box-office numbers |

Two of these seven rest on labels a reader could set differently. TIME picks its Person of the Year, so that event is decided by an organization, but the cover was found through an [unpublished page](https://bnonews.com/index.php/2025/12/unpublished-time-cover-suggests-ai-leaders-may-be-named-person-of-the-year/) on TIME's site before the announcement. Treated as public data, High #4 falls to Low, one of 14 High or Medium wallets that change tier; 453 wallets change in all, 439 of them from Low to Explained. The highest-grossing-movie event turns on box-office totals that are public while the market runs. Treated as public data, High #7 falls to Low, one of two High or Medium wallets that change tier; 3,066 wallets change in all, 3,064 of them from Low to Explained. ZachXBT, who decided the Axiom event, is one person rather than an organization; I label it the same way because one party decides the answer and could trade on it. `phase2/judgment_calls_check.py` reruns the tiers for each call.

### Known cases, held out

I held four wallets out. Each was named in the press or admitted by its own team, and none were used to write the rules. I could see their ranks, though, when I decided the three rule changes after the first run. Four is too few to quote precision or recall, so I report where each one lands. The table also shows the design case and the 03:04 wallet, whose sweep sets the clock.

| Wallet | What is known | Final rules | Rules as pre-registered | Bet-shape rank, of {{end.ranked_books}} books |
|---|---|---|---|---|
| 0xee50a31c... (Google) | Charged (SDNY, CFTC); the design case | {{tiers.case.google}} | {{sens.rules_as_pre_registered_all_three_amendments_rev.case.google}} | {{case.google.end.rank}} |
| 0x1d9af60c... (Axiom) | [Named in the press](https://www.kucoin.com/news/flash/12-suspected-insider-wallets-earn-over-1m-on-polymarket-predicting-zachxbt-s-leak); held out | {{tiers.case.axiom}} | {{sens.rules_as_pre_registered_all_three_amendments_rev.case.axiom}} | {{case.axiom.end.rank}} |
| 0xda2931cf... (P2P team) | [Admitted by the team](https://cointelegraph.com/news/p2p-me-apologizes-prediction-bets); held out | {{tiers.case.p2p}} | {{sens.rules_as_pre_registered_all_three_amendments_rev.case.p2p}} | {{case.p2p.end.rank}} |
| 0xa1f3cf8b... (Beast Games) | [Named in the press](https://www.gate.com/news/detail/19084205) (PANews); held out | {{tiers.case.beast}} | {{sens.rules_as_pre_registered_all_three_amendments_rev.case.beast}} | {{case.beast.end.rank}} |
| 0x40d9ac81... (halftime show) | [Named in the press](https://www.covers.com/industry/polymarket-user-wins-nearly-all-super-bowl-halftime-wagers-and-profits-about-17k-feb-9-2026); held out | {{tiers.case.halftime}} | {{sens.rules_as_pre_registered_all_three_amendments_rev.case.halftime}} | score zero; {{case.halftime.end.tied_books}} books tied there |
| 0x6b592c31... (03:04 sweeper) | Negative case: its sweep sets the clock; not flagged under either clock | {{tiers.case.sweeper}} | {{sens.rules_as_pre_registered_all_three_amendments_rev.case.sweeper}} | |

The Axiom wallet is High #6, and its book ranks 1st of {{case.axiom.end.event_books}} by bet shape in its event. That event asked which crypto company ZachXBT would expose for insider trading. The Beast Games wallet is Explained #371, because only 29% of its money went in before the market moved. The halftime-show wallet is a miss. Only $2,516 of the $68,990 it bought counts as early buying in the winning outcome, and that came 0.7 hours ahead of the market clock, so it lands Low #835 with a bet-shape score of zero. Low here means its early stake was under the $5,000 floor. It does not clear the wallet.

The P2P team wallet, whose team admitted the trading, is Explained #37. The reason is a labeling choice: the study treats a token sale's commitment totals as public data. If the event is treated as decided by the team, the wallet is Medium #55. So my labeling counts an admitted insider as a miss. I could have changed the label and moved this wallet up to Medium. I didn't, because I set the label before the run, and changing it once I knew the answer would defeat the point of writing the rules down first.

The Maduro wallet, charged by the [CFTC](https://www.cftc.gov/PressRoom/PressReleases/9217-26) and indicted in New York ([DOJ](https://www.justice.gov/opa/pr/us-soldier-charged-using-classified-information-profit-prediction-market-bets)), traded a market outside this study. I ran it as an extra check, and its book ranks 4th of 343 in its event. It was still below the cost floor 48 hours before the public clock, and it first qualifies at the 24-hour cutoff.

### Other flags

The charged wallet also traded markets on when Google would release its Gemini model: 9 positions across 8 markets, with $917,412 of buys and $76,729 of sales. The press covered this trading in December 2025 ([Gizmodo](https://gizmodo.com/polymarket-user-accused-of-1-million-insider-trade-on-google-search-markets-2000696258)), but neither complaint mentions it, and this is the first full measure of it I have found (`phase2/gemini_check.py`). The timing is only weak evidence that the wallet knew ahead. 7% of the buying came before a recorded market move, 77% came after one, and 16% was in positions with no recorded move.

A second wallet, 0x59d59ae4..., created on Nov 5, 2025, has traded 13 markets, all about Google: 7 decided by Google and 6 on third-party benchmark scores of its model. It bought the winners of four Year in Search lists before the reveal, at 7 to 35 cents, and has realized $36.7k of profit. It lands Medium #98, on $2,712 bought about 10 hours before a Gemini release market moved. That is small money, and a skilled reading of public search trends, or partial copying of the charged wallet on one pick, would explain it as well as inside information.

### Inca's starting cut, applied to this window

[Inca's report](https://inca.digital/intelligence/polymarket-insider-report/) builds its dataset from wallets that, as of Nov 1, 2025, had traded 10 markets or fewer and realized at least $30,000 in profit (applied here as more than $30,000), and then scores those. Applied to the 507 wallets this study profiled, that cut passes 19. The Axiom and Maduro wallets pass it. The charged Google wallet, at 92 markets, does not, so it would be left out before any scoring; it also fails a looser cut of 25. This is one wallet, and I applied the cut myself. Inca's count is as of Nov 1, 2025, the day this window opens, so it could not cover this window. My tiers don't filter on how many markets a wallet traded or on its total profit. A wallet can trade in 92 markets and still run one campaign worth a closer look, and the charged Google wallet did exactly that.

### Leads checked and dropped

The MicroStrategy lead was a reaction: most of its money went in about 30 minutes after the market began to move. The SOLV IPO lead bought only after the first-day closing price was public, three hours later, so its bet was on how a disputed rule about share counts would be read. The five High wallets that are not known cases are read in the table at the top of Findings. The rules put all five in High on timing and stake, and reading each one by hand is what explains them. None is a new lead.

### Following the money

The charged wallet received about 3.84M USDC.e in 16 transfers between Oct 13 and Nov 29, 2025, from an intermediary wallet, 0x3d83..., which 0xaf6c... funded in four bridged tranches. I found the same wallets, the same four tranche amounts and the same total before reading the complaint. The count of 16 transfers is the complaint's, which the trace then reproduced. On Dec 10, 2025, after the markets settled, the charged wallet sent $5,045,519 back to 0xaf6c..., which bridged it to Ethereum in two halves on Dec 10 and 11.

![Diagram of the money: 3.84M USDC from 0xaf6c on Ethereum through Polygon and an intermediary into the charged wallet, and 5.05M back the same way](figures/fig6_money_loop.png)

The loop, from the public record: the same address funds the campaign and receives the proceeds.

All six of the Axiom wallet's deposits and withdrawals went through Relay, the bridge Polymarket's deposit flow uses. Both deposits from EVM chains trace back, one directly and one through a pass-through service, to an address Etherscan tags "Binance: Hot Wallet 34" ([0xee7ae85f...](https://etherscan.io/address/0xee7ae85f2fe2239e27d9c1e23fffe168d63b4055)), and $477.4k left on Feb 28 as $469.5k of ETH to [an address](https://etherscan.io/address/0x906F2970757570FD058030E9ABaDd2517B66ca3a) whose only outgoing transaction sent the ETH on to an address Etherscan tags "Binance 14". The public trace stops there.

On Nov 4 I traced the money of all seven High wallets and found no new insider link. For the five that are not known cases, the trace could follow only 29.9% of the dollars. High #4 shares two cash-out addresses with a liquidity provider, so the two are most likely one market-making operator. I had set a pass mark in advance, written for the top 20 wallets and run on these seven: tracing would become a scored stage of the method only if labeled addresses covered 90% of the dollars. They covered 5.5%, so tracing stays a manual tool.

## What this does not show

Every flag here has an innocent reading: skill, a good read of public signals, copying, or market making. The tiers rank how hard that reading is to accept. They do not rule it out, and no wallet is tied to a person beyond what the charging documents allege. The Axiom trail, for example, stops at Binance, whose records can only be obtained by a regulator or a court.

Three of the four held-out cases are misses. The bet-shape score does not predict outcomes by itself. I changed three tier rules after the first run, and the original rules are shown beside the new ones.

Some data is not in the study. Events with reported volume under 100,000 were never swept. Positions built by splitting collateral into a full set of outcomes, merging sets back, or converting between outcomes in a multi-outcome event are not in the data, so a position built partly that way is understated. Transfers on Solana are not traced, which leaves $20.1k of the Axiom wallet's deposits and $3.5k of its withdrawals unfollowed, and token-sale commitment totals were not rebuilt against every buy time. The on-chain checks are samples: 200 rows from 20 markets, and the charged wallet's trading in the tapes, about a third of its 92 markets.

## Prior work and credit

Inca's report supplied the core idea: look where someone can know the outcome first. The tiers take that idea but not the report's cut on market count and profit, which Findings applies to this window beside them.

The other entries to this challenge shaped the controls. #1224 checked ordinary days and treated correlated bets as one prediction. #1230 introduced the sibling-ladder control and sorted public from non-public events. #1232 published its own miss on the Google wallet, which it ranked 1,413th. #1233, now a closed pull request, raised phantom fills, where a parser of raw chain logs books a counterparty's fill to the wrong wallet, and I checked that the tapes do not have them. Outside the repository, [Mitts and Ofir](https://corpgov.law.harvard.edu/2026/03/25/from-iran-to-taylor-swift-informed-trading-in-prediction-markets/) score wallet-market pairs on the buy side, [ACDC](https://acdatacollective.org/wp-content/uploads/2026/04/Insider_Risks_in_Polymarket_Political_Markets_ACDC.pdf) (April 2026) filters long shots and sorts markets by who makes the outcome, [Bubblemaps](https://cointelegraph.com/news/bubblemaps-polymarket-cluster-win-military-bets) tracks newly funded accounts and exchange funding, and [Bitquery](https://docs.bitquery.io/docs/examples/polymarket-api/polymarket-insider-detection-api/) clusters wallets by shared funder. None of the outside studies I read uses both maker and taker sides.

## Reproduction

The main run rebuilds from the committed data with no API key. With the book tables built (about 13.6 hours on a laptop with the three passes one after another, or about 7 hours run side by side), `python final_rebuild.py ../data/decisions_final.json --rehearsal` rebuilds every output in 45 to 70 minutes, and `python check.py --compare ../data/v4_rehearsal ../data/v4` compares them file by file with the committed run. `check.py` also verifies every tape against its manifest and every placeholder number in this report against `data/v4/report_numbers.json`. On Oct 31, book tables rebuilt from the raw tapes matched the ones the study used on every value, and a run on them gave all 37 output files byte-identical. The committed run, of Nov 30 (UTC), uses those same book tables, unchanged, and the code that builds them has changed since only in comments and in writing every table with the same line endings on every system. 34 of its 37 output files are committed; the other three are intermediate market-maker tables the rebuild writes again. Every side table the report quotes is committed with its script and the cached inputs it reads, and rebuilds byte for byte with no network connection. The README has the full commands, including those for the figures. `ETHERSCAN_API_KEY` is needed only if `phase2/chain_sample20.py` has to fetch a receipt that is not in its cache.
