# Data dictionary

Terms used throughout, as the pipeline code defines them (modules are in `pipeline/`):

- **Book**: one wallet's position across the markets of one event, one row per (wallet, event) (`books.py`). Three passes are built (`build_books.py`): end (positions held at resolution), peak (fills up to the moment the wallet's net cost in the event peaked, `books.peak_tape`) and clip (end state from fills at or after 2025-11-01 00:00 UTC only).
- **Paying tokens**: the tokens that pay under the actual outcome: YES on the winning market and NO on every losing market of a negative-risk event; the winning token of a binary market (`anticipation.py`).
- **Market clock**: `t_jump` in market_clock.csv, when the market began re-pricing the eventual winner. **Public clock**: a time recorded in public_clock.csv.
- **Qualifying book**: a stage-1 book with no exclusion: cost below $5,000, riskless (`worst_leverage` >= 0.90), price index inconsistent, market-maker tag, or placebo event (`signals.score`).
- **Units**: amounts computed from fills are USDC, shares x price (`books.py`: "cost is the net USDC paid"); `_ts` columns are epoch seconds; `_utc` columns are UTC text. The final rebuild sets `PM_LABEL_SET=final`, so event-level `decider` labels follow the final label set in `config.py` (`final_rebuild.py`).

## anticipation.csv

One row per (wallet, clock unit) whose paying cost bought before the unit's clock reaches $1,000 under the standard or the leave-one-out clock, a clock unit being a whole negative-risk event or one binary market with a surprise clock; written by `anticipation.py`, `main()` (statistics from `split()` and `finish()`).

| Column | Meaning |
|---|---|
| `proxy_wallet` | Wallet address. |
| `event_id` | Gamma event id of the unit. |
| `unit` | The unit: the event id when it spans several markets (negative-risk event), else the condition id of its single market. |
| `event_title` | The event title when the unit spans several markets; the market question when it is one market. |
| `decider` | Event-level decider label from the event title (`population.decider`). |
| `clock_utc` | The unit's market clock, UTC (`YYYY-MM-DD HH:MM:SS`). Negative-risk event: the earliest `t_jump` among its markets that resolved Yes with `jump_size` >= 0.5. Binary market: its own `t_jump`. |
| `paying_cost_pre` | USDC spent buying paying tokens before the clock, rounded to whole dollars. Gross: sales are ignored. Read from the fee-corrected tape (`books.correct_fee_rows`). |
| `paying_cost_post` | USDC spent buying paying tokens at or after the clock, rounded to whole dollars. |
| `pre_share` | `paying_cost_pre / (paying_cost_pre + paying_cost_post)` on unrounded values, 3 decimals (share 0 to 1). |
| `pre_vwap` | Average price paid per share in the pre-clock paying buys (USDC per share), 3 decimals. |
| `lead_hours` | Hours from the cost-weighted mean time of the pre-clock paying buys to the clock, 1 decimal. |
| `first_pre_utc` | Time of the first pre-clock paying buy, UTC (`YYYY-MM-DD HH:MM`). |
| `pre_shares_net` | Paying shares still held at the clock: per token, pre-clock buys minus pre-clock sells, floored at zero, then summed; 2 decimals. |
| `paying_cost_pre_net` | `pre_shares_net` valued at each token's pre-clock average buy price, rounded to whole dollars. |
| `sold_pre_usd` | USDC received from pre-clock sales of paying tokens, rounded to whole dollars. |
| `paying_cost_pre_loo`, `paying_cost_post_loo`, `pre_share_loo`, `pre_vwap_loo`, `lead_hours_loo`, `first_pre_utc_loo`, `pre_shares_net_loo`, `paying_cost_pre_net_loo`, `sold_pre_usd_loo` | Leave-one-out family: the same nine statistics as the unsuffixed columns, computed against `clock_loo_utc` instead of `clock_utc`. They differ only on `selfclock_party` rows; for every other wallet they equal the unsuffixed columns. |
| `clock_loo_utc` | Leave-one-out clock, UTC. For a clock party: the clock recomputed from the market's taker fills without that wallet's transactions (`market_clock.clock_for_market`), or the market's `t_cross` when no clock exists without them. For every other wallet: `clock_utc`. |
| `selfclock_party` | True when the wallet has a fill (as taker or maker) in the clock market at the clock's timestamp and has paying-token fills in the unit, so its `_loo` columns were recomputed. |
| `loo_fallback` | True for a clock party for whom no clock exists without its own transactions; its `clock_loo_utc` is then the market's `t_cross`. |
| `std_row` | True when unrounded `paying_cost_pre` >= $1,000: the rows the standard rule alone keeps. |
| `net_row` | True when `std_row` holds and unrounded `paying_cost_pre_net` >= $1,000. |
| `loo_row` | True when unrounded `paying_cost_pre_loo` >= $1,000. |
| `loo_net_row` | True when `loo_row` holds and unrounded `paying_cost_pre_net_loo` >= $1,000. |
| `placebo_at_build` | The `placebo` flag of the clock's market_clock.csv row, i.e. the placebo list when the clock was built. Placebo events are kept in this file; `tiers.py` filters on the current list. |

## calibration.csv

One row per qualifying end-pass book of either calibration wallet (`rank.CALIBRATION`); written by `run_phase1.py`, `main()`.

| Column | Meaning |
|---|---|
| `wallet` | Calibration label, not an address: `google_charged` (0xee50a31c3f5a7c77824b12a941a54388a2827ed6) or `maduro_charged` (0x31a56e9e690c621ed21de08cb559e9524cdb8ed9). |
| `event_id` | Event of the book. |
| `event_rank` | The book's `event_rank` in ranked.csv. |
| `event_books` | The book's `event_books` in ranked.csv. |
| `pooled_rank` | The book's pooled `rank` in ranked.csv. |
| `score` | The book's `score` (`signals.score`), unrounded. |

## calibration_clip.csv

One row per qualifying window-clipped book of either calibration wallet; written by `run_phase1.py`, `main()` with suffix `_clip`.

| Column | Meaning |
|---|---|
| `wallet`, `event_id`, `event_rank`, `event_books`, `pooled_rank`, `score` | As in calibration.csv, read from ranked_clip.csv. |

## calibration_peak.csv

One row per qualifying peak-pass book of either calibration wallet; written by `run_phase1.py`, `main()` with suffix `_peak`.

| Column | Meaning |
|---|---|
| `wallet`, `event_id`, `event_rank`, `event_books`, `pooled_rank`, `score` | As in calibration.csv, read from ranked_peak.csv. |

## decider_repeat.csv

One row per (wallet, decider) with winning directional books (directional as defined under track_record.csv) in at least two events of that decider, sorted by `wins` then `pnl_usd`, descending; written by `track_record.py`, `main()`.

| Column | Meaning |
|---|---|
| `proxy_wallet` | Wallet address. |
| `decider` | Event-level decider label from the event title (`population.event_decider`). |
| `wins` | Distinct events among the wallet's winning directional books with this decider. A win is `won_payoff` (realized payoff covered cost; `won_best` for books built without it). |
| `cost_usd` | Sum of `cost_usd` over those winning books (USDC). |
| `pnl_usd` | Sum of `realized_pnl_usd` over those winning books (USDC). |
| `mean_p` | Mean priced chance `p` of those winning books: `p_breakeven` (`implied_p_best` for books built without it), clipped to 0.005 to 0.995. |
| `events` | Titles of those winning books, each cut to 45 characters, joined by "; ". |
| `books` | Distinct events among all the wallet's directional books with this decider, won or not. |

## evaluation.csv

One row per labeled case per book pass (`end`, `peak`), plus one TIME group row per pass and one Maduro row copied from replay.csv; written by `evaluation.py`, `main()` via `case_row()`, `time_group()` and `maduro_row()`.

| Column | Meaning |
|---|---|
| `mode` | Book pass: `end` or `peak`; `end (calibration replay)` on the Maduro row. |
| `label` | Case label (`evaluation.CASES`): positives `google_charged`, `p2p_team`, `axiom_known_case`, `beast_games_panews`, `halftime_covers`; negatives `google_0304_sweeper`, `spotify_first_buyer`; `time_post_leak` for the group row: TIME Person of the Year books (event 28833) first filled at or after the market clock, 2025-12-10 21:39:04 UTC; `maduro_charged` for the replay row. |
| `class` | `positive` (outside evidence that the wallet traded on non-public information) or `negative` (outside evidence that the early trade used public information). |
| `basis` | Text naming that outside evidence. |
| `wallet` | Wallet address of the case; empty on the group row. |
| `event_id` | Event of the case. |
| `event_title` | Title of the book's event; fixed text on the group and Maduro rows. |
| `cost_usd` | The book's `cost_usd`, 2 decimals. Group row: sum over the group's books. Maduro row: `target_cost_usd` from replay.csv. |
| `score` | The book's `score` (`signals.score`), 4 decimals. Maduro row: `target_score`. |
| `won_best` | The book's `won_best` (see ranked.csv). |
| `won_payoff` | The book's `won_payoff` (see ranked.csv). |
| `p_breakeven` | The book's `p_breakeven`, 4 decimals. |
| `realized_pnl_usd` | The book's `realized_pnl_usd`, 2 decimals. |
| `first_fill_utc` | The book's first fill (`first_ts`), UTC (`YYYY-MM-DD HH:MM:SS`). |
| `after_public_clock` | True when the event has a public clock with a time in public_clock.csv (any source tier, `controls.load_public_clock`) and the book's first fill is at or after it. |
| `status` | `qualifying`; `excluded: <reasons>`; `no book in this mode`; on the group row, counts of books, qualifying books and exclusions; on the Maduro row, the replay cutoff used. |
| `event_rank` | Rank of the book by `score` within its event among qualifying books. Maduro row: `target_rank`. |
| `event_books` | Qualifying books in the event. Maduro row: `books_qualifying`. |
| `event_tied` | Qualifying books in the event with exactly this `score`, itself included. Above 1, `event_rank` is a position inside a tie, not a measurement. |
| `pooled_rank` | Rank among all qualifying books of the pass. Group row: best rank among the group's qualifying books. |
| `pooled_of` | Number of qualifying books in the pass. |
| `pooled_tied` | Qualifying books in the pass with exactly this `score`, itself included. Above 1, `pooled_rank` is a position inside a tie, not a measurement. |
| `group_in_top100` | Group row only: the group's qualifying books with `pooled_rank` <= 100. |
| `group_in_top500` | Group row only: the same with `pooled_rank` <= 500. |

## evaluation_placebo.csv

One row per (book pass, K), scoring with every exclusion except the placebo one; written by `evaluation.py`, `placebo_rates()`.

| Column | Meaning |
|---|---|
| `mode` | Book pass: `end` or `peak`. |
| `top_k` | K: 20, 100, 500 or 1000. |
| `placebo_books_observed` | Books of placebo events in the pooled top K. |
| `expected_at_base_rate` | K x `placebo_share_of_qualifying`, 1 decimal. |
| `ratio` | `placebo_books_observed / expected_at_base_rate`, 2 decimals; empty when the share is 0. |
| `placebo_share_of_qualifying` | Share of the qualifying books (placebo exclusion off) that are in placebo events, 4 decimals. |
| `qualifying_without_placebo_exclusion` | Number of qualifying books with the placebo exclusion off. |

## evaluation_reaction.csv

One row per (book pass, K); written by `evaluation.py`, `reaction_share()`.

| Column | Meaning |
|---|---|
| `mode` | Book pass: `end` or `peak`. |
| `top_k` | K: 20, 100, 500 or 1000. |
| `books_in_clocked_events` | Books in the pooled top K whose event has at least one clock unit, as anticipation.py builds them (`evaluation.clocked_events`). |
| `books_with_1000_pre_clock` | Of the top K, books with at least one `std_row` row in anticipation.csv: $1,000 or more of paying tokens bought before the clock. A book in a clocked event below that floor (a late or losing book) is in the first count only. |
| `mostly_after_clock` | Of those, books whose `paying_cost_post` exceeds half of `paying_cost_pre + paying_cost_post`, summed over the event's rows. |
| `mostly_before_clock` | The rest of `books_with_1000_pre_clock`. |

## heuristics.csv

One row per heuristic, H01 to H22 (list `heuristics.H`); written by `heuristics.py`, `main()`.

| Column | Meaning |
|---|---|
| `id` | Heuristic id, `H01` to `H22`. |
| `name` | Short name. |
| `stage` | `scope`, `1` (stage-1 screen), `2` (stage-2 tiers) or `profile` (applied to shortlisted wallets by hand). |
| `role` | What it does: `scope`, `exclusion`, `score factor`, `gate input`, `gate`, `gate (decision 4)` or `reported`. |
| `definition` | Plain-language definition. |
| `threshold` | Threshold as text. The firing rates use the rule coded in `heuristics.H`, which takes the High value where a gate has two (H11, H12, H17). |
| `rationale` | Why the heuristic is used. |
| `reference` | Where it comes from: the study's own, an Inca Digital or ACDC heuristic, or a competing PR. |
| `status` | Pre-registration status, as text. |
| `computed_by` | Module and column or function that computes it. |
| `positives_firing` | `<k> of <n>`: of the labeled positive (wallet, event) books present in the measured frame, how many it fires on, with their names. `n/a (applied per wallet)` for rows without a firing rule. |
| `negatives_firing` | The same for the labeled negatives, then `TIME late readers <k> of <n>`: TIME books (event 28833) of wallets whose end-pass first fill there is at or after 2025-12-10 21:39:04 UTC. |
| `control_rate` | Share of control books it fires on, 4 decimals. Stage 1: books in placebo events; stage 2: `decider_class` public-data. Empty for rows without a firing rule. |
| `treatment_rate` | Share of treatment books it fires on, 4 decimals. Stage 1: every book not in a placebo event; stage 2: `decider_class` issuer-decided. |
| `control_to_treatment` | `control_rate / treatment_rate`, 2 decimals; empty when either group is empty or it never fires on treatment books. |
| `books_measured` | Books in the measured frame. Stage 1: end-pass books at or above $5,000 in in-scope events; stage 2: every row of tier_books.csv. Empty for rows without a firing rule. |

## inca_filter.csv

One row per profiled wallet in leads_profile.csv; written by `inca_filter.py`, `main()`. It applies the filter Inca published for its 2025 study (10 or fewer lifetime markets, realized profit over $30,000) to the study's shortlist, not to the whole wallet population.

| Column | Meaning |
|---|---|
| `label` | The wallet's label in leads_profile.csv. |
| `wallet` | Wallet address, lowercase. |
| `eval_label` | The wallet's case label in evaluation.csv, if it is a labeled case. |
| `eval_class` | `positive` or `negative`, for labeled cases. |
| `lifetime_markets` | Distinct markets the wallet traded in its lifetime (leads_profile.csv). |
| `realized_pnl_usd` | Realized profit from de-duplicated positions (leads_profile.csv). |
| `profit_gt30k` | `realized_pnl_usd` above $30,000. |
| `breadth_le10`, `breadth_le25` | `lifetime_markets` at or under 10 (Inca's cut) or 25 (a wider sensitivity cut). |
| `inca_pass_10`, `inca_pass_25` | Passes both tests at that cut. |
| `inca_reason_10`, `inca_reason_25` | `pass`, or the reasons the wallet fails at that cut. |
| `books_end` | The wallet's qualifying books in ranked.csv. |
| `best_rank_end`, `best_rank_peak` | Its best pooled rank in ranked.csv and ranked_peak.csv. |
| `top100_end`, `top500_end`, `top100_peak`, `top500_peak` | Whether that best rank is in the top 100 or top 500. |

## market_clock.csv

One row per resolved market (winner `Yes` or `No`, `market_volume` >= 25,000) whose eventual winner traded below 0.5 and traded again after its last fill below 0.5, read from taker fills of the fee-corrected tape; written by `market_clock.py`, `main()` with `clock_for_market()`.

| Column | Meaning |
|---|---|
| `p_pre` | The winner's size-weighted price over the last 50 taker fills that end 48 hours before `t_cross` (the last 50 before `t_cross` when none is that old), 4 decimals. The winner's price is the YES price when the market resolved Yes, else 1 minus the YES price. |
| `surprise` | True when `p_pre` < 0.5. |
| `t_cross` | Epoch seconds of the first taker fill after the last fill at which the winner traded below 0.5: the start of the final re-pricing. |
| `t_jump` | Epoch seconds when the move began. In the 72 hours up to `t_cross`, the first 15-minute bin carrying at least $200 of taker flow whose winner VWAP exceeds max(2 x `p_pre`, `p_pre` + 0.10); `t_jump` is that bin's first fill priced above the same bound (the bin's first fill if none is). Equals `t_cross` when no bin qualifies. |
| `jump_size` | 1 - `p_pre`, 4 decimals. `anticipation.py` and `tiers.py` use only markets with `jump_size` >= 0.5. |
| `first_mover` | Wallet of the taker fill that sets `t_jump`; when no bin qualifies, of the first taker fill after the winner's last fill below 0.5. |
| `lead_cross_minus_jump_min` | (`t_cross` - `t_jump`) / 60: minutes, 1 decimal. |
| `event_id` | Gamma event id. |
| `event_title` | Event title from population.csv. |
| `decider` | The market's `decider` from population.csv: the per-market label (see population.csv), not the event-level label the other tables use. |
| `placebo` | True when the event was in placebo_events.csv when the clock was built; consumers recompute it from the current list. |
| `condition_id` | Market condition id. |
| `question` | Market question. |
| `winner` | Resolved outcome: `Yes` or `No`. |
| `t_jump_utc` | `t_jump` as UTC text (`YYYY-MM-DD HH:MM:SS`). |
| `t_cross_utc` | `t_cross` as UTC text (`YYYY-MM-DD HH:MM:SS`). |

## out_of_scope_events.csv

One row per event whose decider label has the class out-of-scope under the final label set (not ranked, not tiered, not a control); written by `controls.py`, `build_placebo()`.

| Column | Meaning |
|---|---|
| `event_id` | Gamma event id. |
| `event_title` | Event title (first population row of the event). |
| `decider` | Event-level decider label from the title (`population.decider`); its class is out-of-scope (`population.decider_class`). |
| `markets` | Number of population rows (markets) of the event. |

## placebo_events.csv

One row per control event (under the final label set, every event whose decider label has the class public-data); written by `controls.py`, `build_placebo()`.

| Column | Meaning |
|---|---|
| `event_id` | Gamma event id. |
| `event_title` | Event title (first population row of the event). |
| `decider` | Event-level decider label from the title (`population.decider`). |
| `markets` | Number of population rows (markets) of the event. |
| `reason` | Why the event is a control: the text `controls.PLACEBO_REASONS` gives for the label, else a default text saying the outcome was observable while the market ran. |

## population.csv

One row per market of an event whose Gamma closedTime falls inside the window (2025-11-01 00:00 UTC to 2026-05-01 00:00 UTC, end exclusive); written by `final_rebuild.py`, `window_population()`, which filters the population file named in the decisions file (built by `population.py`, `main()`).

| Column | Meaning |
|---|---|
| `event_id` | Gamma event id. |
| `event_slug` | Gamma event slug. |
| `event_title` | Gamma event title. |
| `event_volume` | Gamma event volume from the sweep. The sweep keeps closed events with volume >= 100,000 (`config.MIN_EVENT_VOLUME`, stated there in USDC). |
| `event_end` | Gamma event `endDate` (the scheduled end), from the sweep; not used for the window. |
| `neg_risk` | Gamma event `negRisk` flag. True: exactly one market resolves YES, and books price the markets as mutually exclusive outcomes (`books.py`). |
| `tags` | The event's tags as stored in the sweep, comma-joined (`sweep_closed.slim` stores tag slugs); read by the tag filter `population.in_population`. |
| `decider` | Per-market decider label: `population.decider` on the event title plus the market question, under the label set active when `population.py` ran (`config.LABEL_SET`, default provisional). Copied unchanged by the final rebuild; stage-1 and stage-2 tables re-derive an event-level label from the title (`population.event_decider`). |
| `market_id` | Gamma market id. |
| `question` | Market question (Gamma `question`, sweep `q` as fallback). |
| `condition_id` | Market condition id (Gamma `conditionId`); the key of the trade tapes. |
| `token_yes` | First CLOB token id (`clobTokenIds[0]`), used as the YES token. |
| `token_no` | Second CLOB token id, used as the NO token. |
| `outcome_0` | First outcome label (Gamma `outcomes`). |
| `outcome_1` | Second outcome label. |
| `winner_index` | Index of the outcome whose `outcomePrices` entry is exactly "1"; empty when none is. Index 0 is read as YES winning (`books.event_books`). |
| `winner` | Outcome label at `winner_index`; the pipeline reads the values `Yes` and `No`. |
| `market_volume` | Gamma `volumeNum` (sweep `vol` as fallback). `market_clock.py` needs at least 25,000. |
| `start_date` | Gamma market `startDate`, copied; not read by the pipeline. |
| `end_date` | Gamma market `endDate` (sweep `end` as fallback); `books._deadline` takes a missing year from it. |
| `closed_time` | Gamma market `closedTime` (sweep market `closedTime` as fallback). Market-level; the window uses the event-level closedTime of the sweep (see window_excluded_events.csv). |
| `uma_end_date` | Gamma market field `umaEndDate`, copied for reference (population.py); no module reads it. |
| `uma_status` | Gamma market `umaResolutionStatus` (sweep `umaStatus` as fallback), copied; not read by the pipeline. |
| `gamma_version` | Gamma market field `version`, copied for reference (population.py); no module reads it. |
| `resolution_source` | Gamma market `resolutionSource`, copied; not read by the pipeline. |

## public_clock.csv

One row per event with a public-clock entry; no pipeline module writes it (it is the committed input that the `controls.py` docstring describes under control 5), and `final_rebuild.py`, `main()` copies it into the run folder unchanged.

| Column | Meaning |
|---|---|
| `event_id` | Gamma event id the clock applies to. |
| `event_title` | Event title, entered by hand so the row can be read; no module reads it. |
| `first_public_utc` | Time of the first public signal for the event, UTC (a time without a zone is read as UTC). Rows with this blank stay in the file but do not apply (`controls.load_public_clock`). |
| `precision` | How exact `first_public_utc` is, in words (second, minute, hour; `unknown` where no time is known). Hand-entered; no module reads it. |
| `source_url` | URL of the source of the public signal (named in the `controls.py` docstring); not read by the pipeline. |
| `source_tier` | Source grade, read from the rows (no code defines it): 1 is a primary document (a court filing, the issuer's own release), 2 is a named press report. `tiers.public_clock` keeps rows with `source_tier` <= 2; `controls.load_public_clock` does not filter on it. Event 59297 is tier 1 because the SDNY complaint establishes that the page went public early, but its time is read from the trade tape, as its note says. Event 28833 (TIME) is tier 2 on a press report of the leak, and its time is also read from the tape, the market's re-pricing, as its note says. |
| `note` | How the clock was established and any correction to it. Hand-entered; no module reads it. |

## ranked.csv

One row per qualifying end-pass book, in pooled rank order; written by `run_phase1.py`, `main()`, with book columns from `books.event_books()` and `books.run()` and score columns from `signals.score()`.

| Column | Meaning |
|---|---|
| `proxy_wallet` | Wallet address. |
| `event_id` | Gamma event id. |
| `neg_risk` | True when the event is negative-risk (exactly one market resolves YES). |
| `cost_usd` | Net USDC paid (buys minus sells) on the legs the wallet still holds (net shares > 0). Books with cost <= 0 are not built. |
| `gross_usd` | Fill notional (shares x price, buys and sells) across all of the wallet's legs in the event. |
| `n_positions` | Legs (market, token) held with net shares > 0. |
| `n_fills` | Fills across all of the wallet's legs in the event. |
| `best_hypothesis` | The outcome hypothesis under which the held legs pay most: a condition id (negative-risk: that market wins), `bucketK` (ladder: the K-th bucket between rungs) or `condition_id\|YES` / `condition_id\|NO` (independent markets). |
| `n_tied_hypotheses` | Hypotheses paying within 2% of the best (`books.TIE_TOL`); the book's story is "one of these". |
| `n_unpriced_hypotheses` | Negative-risk books: tied hypotheses whose market never traded, priced 0. Always 0 for other books. |
| `best_payoff_usd` | Payoff of the held legs under the best hypothesis; each paying share pays 1. |
| `edge_if_right_usd` | `best_payoff_usd - cost_usd`. |
| `leverage` | `best_payoff_usd / cost_usd`. |
| `worst_payoff_usd` | Payoff under the hypothesis that pays least among those evaluated (traded outcomes, ladder buckets, or each held market's YES and NO). |
| `worst_leverage` | `worst_payoff_usd / cost_usd`. |
| `implied_p_best` | Market-implied probability of the tied best hypotheses at the wallet's entries, capped at 1. Per tied outcome: the wallet's own YES buy VWAP there, else 1 minus its NO buy VWAP, else the market's daily trade-weighted price near the wallet's first fill in the event (`books.PriceIndex`: same day, widening to +-1, +-7 and +-30 days, then the market's overall VWAP). Ladders: bucket probabilities from rung prices at the first fill. Independent markets: the wallet's buy VWAP on the best leg, else empty. |
| `p_breakeven` | Market-priced chance that the book pays at least its cost: the sum of the prices (same rules) of every hypothesis whose payoff covers cost, capped at 1. Independent markets: the best hypothesis's price when it alone covers cost, else 0. The primary odds input (`signals.ODDS_DEF`). |
| `n_breakeven_hypotheses` | Hypotheses whose payoff covers cost. |
| `n_unpriced_breakeven` | Unpriced inputs to `p_breakeven`: ladder rungs that never traded (priced 0); negative-risk covering hypotheses with no price; for independent markets, 1 when the covering best hypothesis has no price. |
| `breakeven_method` | Rule used for `p_breakeven`: `ladder`, `neg_risk` or `independent`. |
| `breakeven_inconsistent` | True when `p_breakeven` >= 0.99 while `best_payoff_usd` > 1.1 x `cost_usd` (a stale or missing price); such books are excluded. |
| `coherence` | Share of cost in held legs that pay under the best hypothesis, clipped to 0 to 1. |
| `maker_share` | Share of the wallet's fill notional in the event on the maker side (fills not flagged `is_taker`). |
| `two_sided_share` | Share of cost in markets where the wallet holds both YES and NO. |
| `span_days` | Days from the wallet's first to its last fill in the event. |
| `first_ts` | Epoch seconds of the wallet's first fill in the event, within the pass's fills. |
| `last_ts` | Epoch seconds of its last fill, within the pass's fills. |
| `realized_payoff_usd` | Payoff of the held legs under the actual outcomes of the resolved markets (each paying share pays 1); empty when no market of the event resolved. |
| `realized_pnl_usd` | `realized_payoff_usd - cost_usd`. |
| `won_best` | True when the actual outcome is among the tied best hypotheses (independent markets: the best market resolved the way the best hypothesis says); empty when unknown. Outcome-conditional; not used by the score. |
| `won_payoff` | True when `realized_payoff_usd` >= `cost_usd` (the pre-registered win definition); empty when unknown. |
| `ladder` | `ge` (threshold ladder: YES when the value reaches the rung), `by` (deadline ladder: YES when the event happens by the rung date) or empty (not a ladder; negative-risk events never are). |
| `trading_pnl_usd` | Actual profit over all of the wallet's fills in the event: sells minus buys plus the resolution value of paying shares still held (`books.trading_pnl`); empty when no market of the event has a winner. |
| `event_title` | Gamma event title. |
| `decider` | Event-level decider label from the event title (`population.event_decider`). |
| `mode` | Book pass: `end` in this table (`books.run`). |
| `size` | log10(`cost_usd` / 1,000), floored at 0: 0 at $1,000, 3 at $1,000,000. |
| `odds` | The market's disbelief in the book, 0 to 1: 1 - `p_breakeven`, a missing `p_breakeven` read as 0.5 (`signals.odds_from`). |
| `odds_missing` | True when the price input was missing and 0.5 was used. |
| `odds_def` | Odds definition applied: `breakeven`, or `peak (fallback: no p_breakeven column)` for books without `p_breakeven`. |
| `asymmetry` | (`leverage` - 1) / 0.25, clipped to 0 to 1: full at a payoff of 1.25 x cost or more. |
| `score` | `size` x `coherence` x `odds` x `asymmetry`. |
| `excluded` | Exclusion reasons, semicolon-separated: `below_cost_floor` (cost < $5,000), `riskless`, `price_index_inconsistent`, `market_maker` (`controls.tag_market_makers` on this pass's books: cost-weighted maker share >= 0.8 and two-sided share >= 0.5), `placebo_event`. Always empty in this table, which holds only books with no exclusion. |
| `rank` | Pooled rank by `score`, 1 = highest, among the pass's qualifying books. Equal scores go by `proxy_wallet`, then `event_id`, so the rank does not depend on row order, and a position inside a tie means nothing. The largest tie is the books scoring exactly 0 (`score_zero` in the report numbers). |
| `event_rank` | Rank by `score` within the event among qualifying books; equal scores in `rank` order, so a position inside a tie means nothing. |
| `event_books` | Qualifying books in the event. |
| `event_percentile` | 1 - (`event_rank` - 1) / `event_books`; 1.0 = best book in its event. Inside a tie it carries the tie's arbitrary order. |
| `after_public_clock` | True when the event has a public clock with a time in public_clock.csv (any source tier, `controls.load_public_clock`) and `first_ts` is at or after it. |
| `has_public_clock` | True when the event has such a public clock. |

## ranked_clip.csv

One row per qualifying window-clipped book (end state from fills at or after 2025-11-01 00:00 UTC), in pooled rank order; written by `run_phase1.py`, `main()` with suffix `_clip` on `books_clip.parquet`.

| Column | Meaning |
|---|---|
| `proxy_wallet`, `event_id`, `neg_risk`, `cost_usd`, `gross_usd`, `n_positions`, `n_fills`, `best_hypothesis`, `n_tied_hypotheses`, `n_unpriced_hypotheses`, `best_payoff_usd`, `edge_if_right_usd`, `leverage`, `worst_payoff_usd`, `worst_leverage`, `implied_p_best`, `p_breakeven`, `n_breakeven_hypotheses`, `n_unpriced_breakeven`, `breakeven_method`, `breakeven_inconsistent`, `coherence`, `maker_share`, `two_sided_share`, `span_days`, `first_ts`, `last_ts`, `realized_payoff_usd`, `realized_pnl_usd`, `won_best`, `won_payoff`, `ladder` | As in ranked.csv, computed from the wallet's fills at or after 2025-11-01 00:00 UTC only; fills before that are dropped before positions and prices are built. |
| `trading_pnl_usd` | As in ranked.csv, over the clipped fills only. |
| `event_title`, `decider` | As in ranked.csv. |
| `mode` | `end_clipped`. |
| `size`, `odds`, `odds_missing`, `odds_def`, `asymmetry`, `score`, `excluded`, `rank`, `event_rank`, `event_books`, `event_percentile`, `after_public_clock`, `has_public_clock` | As in ranked.csv, scored and ranked within this pass; market-maker tags are computed on the clipped books. |

## ranked_peak.csv

One row per qualifying peak-pass book (the position at the moment the wallet's net cost in the event peaked, `books.peak_tape`), in pooled rank order; written by `run_phase1.py`, `main()` with suffix `_peak` on `books_peak.parquet`.

| Column | Meaning |
|---|---|
| `proxy_wallet`, `event_id`, `neg_risk`, `cost_usd`, `gross_usd`, `n_positions`, `n_fills`, `best_hypothesis`, `n_tied_hypotheses`, `n_unpriced_hypotheses`, `best_payoff_usd`, `edge_if_right_usd`, `leverage`, `worst_payoff_usd`, `worst_leverage`, `implied_p_best`, `p_breakeven`, `n_breakeven_hypotheses`, `n_unpriced_breakeven`, `breakeven_method`, `breakeven_inconsistent`, `coherence`, `maker_share`, `two_sided_share`, `span_days`, `first_ts`, `last_ts`, `realized_payoff_usd`, `realized_pnl_usd`, `won_best`, `won_payoff`, `ladder` | As in ranked.csv, computed from the wallet's fills up to its peak net cost; the outcome columns value the position held at the peak. Prices for the fallback index come from the whole tape. |
| `trading_pnl_usd` | As in ranked.csv: actual profit over all of the wallet's fills in the event, not only those up to the peak. |
| `event_title`, `decider` | As in ranked.csv. |
| `mode` | `peak`. |
| `size`, `odds`, `odds_missing`, `odds_def`, `asymmetry`, `score`, `excluded`, `rank`, `event_rank`, `event_books`, `event_percentile`, `after_public_clock`, `has_public_clock` | As in ranked.csv, scored and ranked within this pass; market-maker tags are computed on the peak books. |

## replay.csv

One row per (case, cutoff): the case event's tape is cut at a time before the case's clock, every book is rebuilt from the earlier fills and scored with the stage-1 rules, and the target wallet's place is recorded; written into the run folder by `replay.py`, `main()` via `replay_case()`, a step of `final_rebuild.py`.

| Column | Meaning |
|---|---|
| `case` | Case label (`replay.CASES`, which also holds each case's target wallet and clock): `google_year_in_search`, `maduro_out_by` or `microstrategy_650k`. |
| `event_id` | Gamma event id. |
| `cutoff_utc` | The cutoff, the case's clock minus the offset, UTC (`YYYY-MM-DD HH:MM`); only fills before it are used. |
| `hours_before_clock` | The offset in hours, 1 decimal. |
| `books_total` | Books built from the fills before the cutoff. |
| `books_qualifying` | Books left after the exclusions (cost floor, riskless, price index inconsistent, market-maker tag computed on the truncated books; no placebo exclusion). |
| `target_rank` | The target wallet's rank among the qualifying books; empty when its book does not qualify. |
| `target_cost_usd` | The target's book cost, rounded to whole dollars; 0 when it has no book yet. |
| `target_score` | The target's `score`, 3 decimals; empty when its book does not qualify. |
| `target_excluded` | Exclusion reasons of the target's book when it has a book that does not qualify; else empty. |
| `target_implied_p` | The target book's `implied_p_best`, 3 decimals; empty when it has no book. |
| `top1_wallet` | First 12 characters of the top-ranked wallet's address. |
| `top1_score` | The top-ranked book's `score`, 3 decimals. |

## report_numbers_keys.csv

One row per named number that `report_numbers.py`, `main()` adds to report_numbers.json for the report text, sorted by key.

| Column | Meaning |
|---|---|
| `key` | Dotted name, used as `{{key}}` in REPORT.src.md. Families: `events.*`, `markets.in_window`, `tapes.*`, `end.*` / `peak.*` / `clip.*` (stage-1 counts per pass), `case.*` (ranks of the labeled cases), `tiers.*`, `sens.*` (tier sensitivity rows), `heuristics.count`, `placebo.*`. |
| `value` | The value as text formatted for prose: integers with thousands separators, shares as percentages, probabilities to two places, tier results as `<tier> #<rank>`, or `not considered` / `not ranked`. |

## sensitivity.csv

One row per ranking variant of the end pass; computed by `rank.py`, `sensitivity()` and written by `run_phase1.py`, `main()`.

| Column | Meaning |
|---|---|
| `variant` | Variant name: `base`; one score factor's exponent moved to 1.5 or 0.5 (for example `size x1.5`); the asymmetry saturation point; the riskless floor; the cost floor ($10k, $2.5k); or another odds definition (peak-payoff story, or 1 - cost/payoff). |
| `qualifying` | Books ranked under the variant. |
| `top20_overlap_with_base` | Books (wallet, event) in the variant's top 20 that are also in the base top 20. |
| `rank_google_charged` | Best pooled rank of any book of wallet 0xee50a31c3f5a7c77824b12a941a54388a2827ed6 under the variant; empty when none qualifies. |
| `rank_maduro_charged` | The same for wallet 0x31a56e9e690c621ed21de08cb559e9524cdb8ed9. |

## sensitivity_clip.csv

One row per ranking variant of the window-clipped pass; computed by `rank.py`, `sensitivity()` and written by `run_phase1.py`, `main()` with suffix `_clip`.

| Column | Meaning |
|---|---|
| `variant`, `qualifying`, `top20_overlap_with_base`, `rank_google_charged`, `rank_maduro_charged` | As in sensitivity.csv, on the clipped books. |

## sensitivity_peak.csv

One row per ranking variant of the peak pass; computed by `rank.py`, `sensitivity()` and written by `run_phase1.py`, `main()` with suffix `_peak`.

| Column | Meaning |
|---|---|
| `variant`, `qualifying`, `top20_overlap_with_base`, `rank_google_charged`, `rank_maduro_charged` | As in sensitivity.csv, on the peak books. |

## tier_books.csv

One row per book that stage 2 considers under the primary rules (every in-scope (wallet, event) with $1,000 or more of pre-clock paying cost under any pre-cost definition, or with an end-pass book costing $5,000 or more), with the tier and gate it reached; written by `tiers.py`, `main()` for the `base` variant, from `book_table()` and `classify()`.

| Column | Meaning |
|---|---|
| `proxy_wallet` | Wallet address. |
| `event_id` | Gamma event id. |
| `event_title` | Event title: the end book's, else the peak book's, else population.csv's. |
| `decider` | Event-level decider label from the title (`population.event_decider`). The P2P sale event (270550) follows the `p2p_team` rule: `Protocol team (own sale)` when team-decided, else `Public data: sale commitments` under the final label set. |
| `decider_class` | `issuer-decided`, `public-data`, `out-of-scope` or `unclassified` (`population.decider_class`); events in placebo_events.csv are set to `public-data`. |
| `tier` | `High`, `Medium`, `Low` or `Explained`, from the first gate the book meets. |
| `gate` | The gate reached: `1 explained: public-data event`, `1 explained: bought after the news was public`, `1 explained: most money followed the market`, `2 low: liquidity provider`, `2 low: small stake`, `3 high`, `4 medium` or `5 low: none of the above`. |
| `pre_cost` | Paying cost bought before the market clock (USDC) under the primary pre-cost definition (`gross`, `net`, `loo` or `loo_net`; see the `tiers.py` docstring), summed over the event's anticipation.csv rows; 0 when there is none. |
| `post_cost` | Paying cost bought at or after the clock, summed the same way. |
| `pre_share` | `pre_cost / (pre_cost + post_cost)`; empty when the book has no anticipation row. |
| `lead_hours` | The rows' `lead_hours`, averaged with their pre-clock cost as weights. |
| `pre_vwap` | `pre_cost` divided by the pre-clock shares (under the net definitions, the shares still held at the clock). |
| `pre_upside` | Pre-clock shares minus `pre_cost`: what the early buys stood to gain. |
| `event_pre_wallets` | Wallets with an anticipation row in the same event under the same definition (the docstring's "crowd" that bought $1,000 or more of the eventual winner before the clock). |
| `won` | Whether the book covered its cost: the end book's `won_payoff` (`won_best` for books built without it). For a book with no end-pass outcome, the peak book's `won_payoff`, or, when the primary rule `peak_won` is `actual`, actual trading profit >= 0. |
| `won_source` | `end`, `peak`, or empty when the outcome is unknown. |
| `after_public_clock` | True when the event has a public clock with `source_tier` <= 2 (`tiers.public_clock`) and the book's first pre-clock paying buy (else its first fill) is at or after it. |
| `liquidity_provider` | `mm_tag`, or at least one MAKER_REBATE row while the rebate test is on (rule `rebate_lp`). |
| `mm_tag` | True when the wallet is tagged market maker on the end books (`controls.tag_market_makers`: cost-weighted maker share >= 0.8 and two-sided share >= 0.5). |
| `rebate_rows` | The wallet's MAKER_REBATE rows in maker_rebates.parquet under the primary coverage rule (`rebate_cover`: `profiled`, `full` or `full_window`; `tiers.maker_rebates`). |
| `n_issuer_books` | The wallet's books that are issuer-decided, have `pre_share` >= 0.9 and won. |
| `cost_usd` | The end-pass book's `cost_usd`; empty when the wallet has no end-pass book in the event. |

## tiers_sensitivity.csv

One row per rule variant; written by `tiers.py`, `main()`.

| Column | Meaning |
|---|---|
| `variant` | `base` (the primary rules: the decisions file in the final rebuild), then one row per alternative in `tiers.SENSITIVITY` and `tiers.OPTION_ROWS`, each changing one rule, except `rules as pre-registered (all three amendments reverted)`, which reverts the upside gate, net early buying and the in-window rebate test together; a row that would repeat the primary is skipped. |
| `High` | Wallets in tier High under the variant. |
| `Medium` | Wallets in tier Medium under the variant. |
| `Low` | Wallets in tier Low under the variant. |
| `Explained` | Wallets in tier Explained under the variant. |
| `google (design case)` | Tier and within-tier rank of wallet 0xee50a31c3f5a7c77824b12a941a54388a2827ed6 as `<tier> #<n>`, or `not considered` when it has no stage-2 book. |
| `axiom (held out)` | The same for wallet 0x1d9af60c679cd0b577c3c4ccb4b1a4be4174426d. |
| `p2p team (held out)` | The same for wallet 0xda2931cff103294e80e29e531f91ef2911d328e9. |
| `beast games (held out)` | The same for wallet 0xa1f3cf8ba7410956a2955d5300a9be7ff1dbc07e. |
| `halftime (held out)` | The same for wallet 0x40d9ac81a425f14d2c490c41ac8969c0cbcfd472. |
| `google 03:04 sweeper (negative)` | The same for wallet 0x6b592c31f9a267ffeea69b889ab4b212320ad12a. |

## top_by_event.csv

Up to five rows per event, its best qualifying end-pass books by `event_rank`; written by `run_phase1.py`, `main()`.

| Column | Meaning |
|---|---|
| `event_id`, `event_title`, `decider`, `event_rank`, `event_books`, `proxy_wallet`, `cost_usd`, `n_positions`, `n_fills`, `span_days`, `maker_share`, `coherence`, `implied_p_best`, `leverage`, `score`, `after_public_clock`, `won_best`, `realized_pnl_usd` | As in ranked.csv, for the same book. |

## top_by_event_clip.csv

Up to five rows per event, its best qualifying window-clipped books; written by `run_phase1.py`, `main()` with suffix `_clip`.

| Column | Meaning |
|---|---|
| `event_id`, `event_title`, `decider`, `event_rank`, `event_books`, `proxy_wallet`, `cost_usd`, `n_positions`, `n_fills`, `span_days`, `maker_share`, `coherence`, `implied_p_best`, `leverage`, `score`, `after_public_clock`, `won_best`, `realized_pnl_usd` | As in ranked_clip.csv, for the same book. |

## top_by_event_peak.csv

Up to five rows per event, its best qualifying peak-pass books; written by `run_phase1.py`, `main()` with suffix `_peak`.

| Column | Meaning |
|---|---|
| `event_id`, `event_title`, `decider`, `event_rank`, `event_books`, `proxy_wallet`, `cost_usd`, `n_positions`, `n_fills`, `span_days`, `maker_share`, `coherence`, `implied_p_best`, `leverage`, `score`, `after_public_clock`, `won_best`, `realized_pnl_usd` | As in ranked_peak.csv, for the same book. |

## track_record.csv

One row per wallet with two or more directional books (end-pass books in in-scope, non-placebo events with `cost_usd` >= $1,000, `coherence` >= 0.8, `leverage` >= 1.2, `worst_leverage` < 0.90, a price, and a consistent price index), sorted by `p_value`; written by `track_record.py`, `main()`.

| Column | Meaning |
|---|---|
| `proxy_wallet` | Wallet address. |
| `books` | The wallet's directional books. |
| `wins` | Of those, books that won (`won_payoff`; `won_best` for books built without it). |
| `expected_wins` | Sum of the books' priced chances `p`, 3 decimals: `p_breakeven` (`implied_p_best` for books built without it), clipped to 0.005 to 0.995. |
| `p_value` | Poisson-binomial P(wins >= observed) under the null that each book wins with its `p`, independently. |
| `cost_usd` | Sum of `cost_usd`, rounded to whole dollars. |
| `realized_pnl_usd` | Sum of `realized_pnl_usd`, rounded to whole dollars. |
| `mean_p_breakeven` | Mean of `p`, 3 decimals: the average priced chance that the wallet's directional books cover their cost. |
| `deciders` | Distinct event-level decider labels of the books, sorted, joined by "; ". |
| `won_events` | Titles of the winning books, each cut to 50 characters, joined by "; ". |

## traders_ranked.csv

One row per wallet with at least one book in tier_books.csv, in `rank` order; written by `tiers.py`, `main()` via `classify()` and `wallets()`, with the columns from `stage1_best_event_percentile` on added by `enrich_traders.py`, `main()`. A wallet's best book is its book in the highest tier (High, Medium, Low, Explained), the largest `pre_cost` first.

| Column | Meaning |
|---|---|
| `rank` | Overall rank: tier order, then the best book's `pre_cost`, then its `cost_usd`, both descending. |
| `tier` | The best book's tier. |
| `tier_rank` | Rank within the tier. |
| `proxy_wallet` | Wallet address. |
| `reason` | Generated sentence explaining the tier from the best book (`tiers.reason`). |
| `gate` | The best book's gate (see tier_books.csv). |
| `best_event_id` | Event id of the best book. |
| `best_event_title` | Event title of the best book. |
| `decider`, `decider_class`, `pre_cost`, `post_cost`, `pre_share`, `lead_hours`, `pre_vwap`, `pre_upside`, `event_pre_wallets`, `won`, `won_source`, `after_public_clock`, `liquidity_provider`, `mm_tag`, `rebate_rows`, `n_issuer_books` | The best book's values, as defined in tier_books.csv. |
| `n_books` | The wallet's books in tier_books.csv. |
| `wallet_pre_cost` | Sum of `pre_cost` over those books. |
| `best_book_cost_usd` | The best book's `cost_usd`. |
| `stage1_best_rank` | The wallet's best (lowest) pooled `rank` in ranked.csv; empty when none of its books qualifies in stage 1. |
| `stage1_best_event_percentile` | `event_percentile` of that best-ranked ranked.csv book, 3 decimals. |
| `profiled` | True when the wallet has a row in leads_profile.csv. |
| `profile_lifetime_markets`, `profile_first_activity`, `profile_deposits`, `profile_deposit_usd`, `profile_withdrawals`, `profile_withdrawal_usd`, `profile_realized_pnl_usd`, `profile_read` | Copies of the leads_profile.csv columns of the same name without the `profile_` prefix; empty for wallets that are not profiled. |
| `rebate_checked` | True when the wallet has an `ok` row in rebate_check.csv or an activity file listed in activity_wallets.csv. |
| `rebate_rows_any` | The wallet's MAKER_REBATE rows in maker_rebates.parquet, every source, any date (`tiers.maker_rebates` with coverage `full`). |
| `rebate_rows_in_window` | The same, counting only rebates paid inside the window (coverage `full_window`). |
| `lead_label` | The `label` of the wallet's row in leads.csv, if any. |
| `lead_status` | The `status` of the wallet's row in leads.csv: calibration, validation, lead, context, or demoted, with the date and reason. |
| `money_trace` | `yes: ` followed by the counterparties' names (or the trace table's name), cut to 200 characters, when the wallet appears as party, sender or recipient in phase2/money_trace_links_2026-10-28.csv or phase2/axiom_links_2026-10-29.csv; else empty. |

## window_excluded_events.csv

One row per event of the population file whose closedTime in the sweep is outside the window or missing; written by `final_rebuild.py`, `window_population()`.

| Column | Meaning |
|---|---|
| `event_id` | Gamma event id. |
| `event_title` | Event title (population file). |
| `event_end` | Gamma event `endDate` (population file). |
| `closed_time` | The event's `closedTime` in the keyset sweep (phase0/data/events_window_v2.jsonl). |
| `in_by` | Which date put the event in the sweep's window (`sweep_closed.py`): `end` (endDate), `closed` (closedTime) or `both`. |
| `in_window` | Whether `closed_time` falls inside 2025-11-01 00:00 UTC to 2026-05-01 00:00 UTC (end exclusive); always False in this file. |
| `reason` | `closed before the window opened`, `closed after the window ended` or `no closedTime`. |

## input public_clock.csv

The shared input that `final_rebuild.py`, `main()` copies unchanged into the run folder as public_clock.csv, one row per event with a public-clock entry; no pipeline module writes it.

| Column | Meaning |
|---|---|
| `event_id` | As in public_clock.csv above. |
| `event_title` | Event title, entered by hand so the row can be read; no module reads it. |
| `first_public_utc` | As in public_clock.csv above. |
| `precision` | How exact `first_public_utc` is, in words (second, minute, hour; `unknown` where no time is known). Hand-entered; no module reads it. |
| `source_url` | As in public_clock.csv above. |
| `source_tier` | Source grade, read from the rows (no code defines it): 1 is a primary document (a court filing, the issuer's own release), 2 is a named press report. `tiers.public_clock` keeps rows with `source_tier` <= 2; `controls.load_public_clock` does not filter on it. Event 59297 is tier 1 because the SDNY complaint establishes that the page went public early, but its time is read from the trade tape, as its note says. Event 28833 (TIME) is tier 2 on a press report of the leak, and its time is also read from the tape, the market's re-pricing, as its note says. |
| `note` | How the clock was established and any correction to it. Hand-entered; no module reads it. |

## input calibration_population.csv

The six markets of the Maduro event (16180), which closed outside the window, so they are not in population_940.csv; `replay.py` reads this file for the `maduro_out_by` case. `decider` is `calibration`. Same columns as population.csv above.

## input rebate_check.csv

One row per MAKER_REBATE check of a wallet with an anticipation row and no full activity file (rows are appended per attempt, so a wallet whose check failed and was retried has more than one row); written by `collect_rebates.py`, `main()`.

| Column | Meaning |
|---|---|
| `proxy_wallet` | Wallet address, lowercase. |
| `priority` | Check order (`collect_rebates.targets`): 1 = High or Medium in the provisional tiers, or $5,000 or more of pre-clock paying cost in one event; 2 = anticipation rows in three or more events; 3 = every other wallet with an anticipation row. |
| `rebate_rows` | MAKER_REBATE activity rows returned by the Data API (`/v2/activity`, type MAKER_REBATE), at most 4 pages of 500. |
| `rebate_usd` | Sum of the rows' `usdcSize` (USDC), 2 decimals. |
| `capped` | True when all 4 pages came back full and a further page was still offered. |
| `status` | `ok`, or `error: <message>` when the pull failed. |
| `checked_utc` | Time of the check, UTC (`YYYY-MM-DDTHH:MM:SSZ`). |

## input leads.csv

One row per lead; no pipeline module writes it, and `enrich_traders.py`, `main()` reads `wallet`, `label` and `status`.

| Column | Meaning |
|---|---|
| `wallet` | Wallet address of the lead; a cell can list several, separated by semicolons. `enrich_traders.py` splits and lowercases the cell and matches each against `proxy_wallet`. |
| `label` | Name of the lead: copied to `traders_ranked.lead_label` (`enrich_traders.py`) and used by phase2 scripts to name the wallet. |
| `status` | Where the lead stands, in words: calibration, validation, lead, context, or demoted with the date and reason. Copied to `traders_ranked.lead_status`. |
| `events` | The events the lead concerns, by id and title. Hand-entered; no module reads it. |
| `evidence` | What was found, with the file it came from. Hand-entered; no module reads it. |
| `next_check` | What remains to check, or `none`. Hand-entered; no module reads it. |

## input leads_profile.csv

One row per profiled wallet, i.e. per `<label>_trades.parquet` file in the wallet folder, from its Data API history as collected (`collect_wallet.py`, which stops after about 400 pages; 4 of the 507 trade histories reached that cap: 2 stop inside the study window, 1 stops after it and holds nothing from it, and 1 covers it); written by `profile_leads.py`, `main()` via `profile()`.

| Column | Meaning |
|---|---|
| `label` | Label the wallet's files were saved under: `top_` plus the first 10 hex digits of the address for batch pulls (`collect_wallets_batch.py`, `overnight.py`), else the label given to `collect_wallet.py`. |
| `wallet` | Wallet address, from the first trade row (else the first activity row). |
| `first_activity` | Earliest timestamp across the wallet's trades and activity, converted from epoch seconds (UTC). |
| `lifetime_markets` | Distinct markets (condition ids) in the wallet's lifetime trades. |
| `lifetime_fills` | Lifetime trade rows (both sides). |
| `taker_share_fills` | Share of lifetime fills flagged `is_taker` (0 to 1); empty with no trades. |
| `gross_usd` | Sum of shares x price over lifetime fills (USDC). |
| `deposits` | DEPOSIT activity rows. |
| `deposit_usd` | Sum of the DEPOSIT rows' `usdc_size` (USDC). |
| `withdrawals` | WITHDRAWAL activity rows. |
| `withdrawal_usd` | Sum of the WITHDRAWAL rows' `usdc_size` (USDC). |
| `redeems` | REDEEM activity rows. |
| `rebate_rows` | MAKER_REBATE plus TAKER_REBATE activity rows (unlike `rebate_rows` in the other tables, which counts MAKER_REBATE only). |
| `yield_rows` | YIELD activity rows. |
| `positions` | Positions after de-duplication across the OPEN, REDEEMABLE and CLOSED lists, keeping the CLOSED row (`profile_leads.dedup_positions`). |
| `realized_pnl_usd` | Sum of `realized_pnl` over those positions; empty when the wallet has no positions file or column. |
| `read` | `professional (breadth and rebates)` when the wallet traded 200 or more markets and has at least one rebate row; else empty. |

## input activity_wallets.csv

One row per non-empty wallet activity file in the wallet folder; written by `rebate_rows.py`, `main()`. 11 of the 521 activity histories reached `collect_wallet.py`'s page cap, 8 of them inside the study window, so their maker-rebate rows from before the cut are missing. A separate pull of those 11 wallets' rebate rows, not committed, changed one Low wallet's reason (from "none of the above" to liquidity provider) and no wallet's tier.

| Column | Meaning |
|---|---|
| `proxy_wallet` | Wallet address of the file (its first row, lowercase); `enrich_traders.py` counts these wallets as rebate-checked. |
| `activity_file` | File name of the wallet's `<label>_activity.parquet`. |

## input tapes_manifest.csv

One row per collected market tape, appended by `collect_trades.py`, `main()` (also by `collect_event.py`, `main()` for calibration events outside the population, and through `collect_trades.main` by `extend_population.py`).

| Column | Meaning |
|---|---|
| `condition_id` | Market condition id. |
| `rows` | Rows in the both-sided tape (`/v2/trades`, `taker_only=false`). |
| `taker_rows` | Rows flagged `is_taker`, matched to the `taker_only=true` feed on transaction hash, wallet, token, side, size and price. |
| `wallets` | Distinct wallets in the tape. |
| `first_ts` | Epoch seconds of the first fill. |
| `last_ts` | Epoch seconds of the last fill. |
| `pages_all` | Pages pulled from the both-sided feed. |
| `pages_taker` | Pages pulled from the taker-only feed. |
| `sha256` | SHA-256 of the market's Parquet tape file as collected. `check.py` verifies it against tapes as collected; against the committed packed parts it checks `rows` instead. |
| `pulled_at` | Time of the pull, UTC (ISO 8601 to the second). |

## input population_940.csv

Every market of the 940 events in the study, before the window filter; written by `extend_population.py` (the 935 events of the earlier population plus the five halftime-show events). `final_rebuild.py`, `window_population()` writes the in-window part to the run folder as population.csv. Same columns as population.csv above.

## input maker_rebates.parquet

One row per MAKER_REBATE row found; written by `rebate_rows.py`, `main()`, and read by `tiers.maker_rebates`.

| Column | Meaning |
|---|---|
| `proxy_wallet` | Wallet paid the rebate, as the Data API gave it (the reader lowercases it). |
| `type` | `MAKER_REBATE`. |
| `timestamp` | Epoch seconds of the payment. |
| `usdc_size` | Rebate in USDC. |
| `source` | `activity` (from a profiled wallet's activity file) or `pulled` (from `collect_rebates.py`). A row can appear under both; the reader drops duplicates. |

## input tapes_parts.csv

One row per packed tape part; written by `package.py`, read by `check.py`.

| Column | Meaning |
|---|---|
| `file` | Part file name in data/tapes/. |
| `bytes` | Size of the part. |
| `sha256` | SHA-256 of the part. |
| `markets` | Markets assigned to the part, empty ones included. |

## input tapes_markets.csv

One row per market in the committed tapes; written by `package.py`, read by `check.py`.

| Column | Meaning |
|---|---|
| `condition_id` | Market condition id. |
| `part` | The part holding the market. A market with no trades is listed but has no rows there. |
| `rows` | Rows packed; equals `rows` in tapes_manifest.csv. |
| `content_sha256` | SHA-256 of the market's rows serialised as CSV in collected order, without name and pseudonym (`check.content_sha256`). Blank for a market with no trades. |

## Packed tape columns

Each row of data/tapes/tapes_part_NN.parquet is one side of one fill, in the order the Data API returned it. `load_tapes` in `books.py` reads one market at a time.

| Column | Meaning |
|---|---|
| `proxy_wallet` | Wallet on this side of the fill. |
| `side` | `BUY` or `SELL`, from this wallet's point of view. |
| `token_id` | Outcome token traded. |
| `condition_id` | Market condition id. |
| `size` | Shares. |
| `price` | Price per share, USDC. |
| `timestamp` | Epoch seconds. |
| `outcome` | Outcome name of the token. |
| `outcome_index` | Outcome index of the token. |
| `transaction_hash` | Polygon transaction of the fill. |
| `is_taker` | True for the side that took the resting order. |
| `tape_row` | Position of the row in the market's tape as collected. |

## Side-analysis inputs

These are read only by the scripts in `phase2/`, never by the final run. Each script's docstring names the files it reads and the columns it uses.

| Path | What it holds |
|---|---|
| `data/chain/` | Cached public records: Etherscan API v2 token-transfer lists (trimmed to the fields read), Relay bridge request records, Solana launchpad caches, and `labels.csv`, the address labels used by the traces (address, chain, label, source, date checked). |
| `data/side_wallets/` | 24 Data API wallet histories (22 activity, 2 trades), with the name, pseudonym, bio and profile-image columns dropped. |
| `phase2/high_wallet_trace_activity/` | Three more activity histories, pulled for the seven-wallet trace, with the same columns dropped. |
| `data/provisional_2026-10-28/` | The population, market clocks and rankings as they stood on Oct 28, the inputs of the money traces, the phantom-fill check and the solv timing table. Not the final results. |
| `data/traders_ranked_v3prov_endonly.csv` | The first run's wallet ranking (Oct 29), with the columns of `traders_ranked.csv` as they were then; read by `phase2/trace_first_run_high.py` and quoted for the first run's 83 High wallets. |

## Gaps

No column is undefined. One definition is inferred rather than taken from code: the `source_tier` scale in public_clock.csv, read from its rows.

Three columns carry less than their name suggests: `excluded` in ranked*.csv is always empty, because those files hold only qualifying books; `in_window` in window_excluded_events.csv is always False, because the file lists only excluded events; and `wallet` in calibration*.csv holds the case label, not an address.
