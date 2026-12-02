"""Shared settings for the Polymarket insider study pipeline.

Everything is public data. No keys live in this folder. If an Etherscan key is
needed for a refresh, it is read from the ETHERSCAN_API_KEY environment variable
and never written to disk.
"""
import gzip
import json
import os
from pathlib import Path

import pandas as pd

# Every table is written with LF line endings on every system, so a rebuild on Linux,
# macOS or Windows gives the same bytes (pandas otherwise uses the system's ending).
_to_csv_frame, _to_csv_series = pd.DataFrame.to_csv, pd.Series.to_csv


def _lf(write):
    def to_csv(self, *args, **kwargs):
        kwargs.setdefault("lineterminator", "\n")
        return write(self, *args, **kwargs)
    return to_csv


pd.DataFrame.to_csv, pd.Series.to_csv = _lf(_to_csv_frame), _lf(_to_csv_series)

GAMMA = "https://gamma-api.polymarket.com"
DATA_API = "https://data-api.polymarket.com"

# Challenge window (inclusive start, exclusive end), UTC.
WINDOW_START = "2025-11-01T00:00:00Z"
WINDOW_END = "2026-05-01T00:00:00Z"

# Minimum event volume for the population sweep, in USDC.
MIN_EVENT_VOLUME = 100_000

ROOT = Path(__file__).resolve().parent.parent
# PM_DATA points a whole run at another folder (the final rebuild writes to
# data/v4/, its rehearsal to data/v4_rehearsal/), so a run never overwrites the
# provisional tables. Shared inputs (tape manifest, chain cache) stay in data/.
CANON = ROOT / "data"
DATA = Path(os.environ.get("PM_DATA", CANON))
# Where the book files (books.parquet, books_peak.parquet, ...) are read from by
# modules that take no path argument. The final rebuild reuses the 2026-10-29
# books in data/v3_provisional/: books do not depend on the event labels.
BOOKS = Path(os.environ.get("PM_BOOKS", DATA))
RAW_EVENTS = ROOT / "phase0" / "data" / "events_window.jsonl"
POPULATION_CSV = DATA / "population.csv"
# Raw data: the trade tapes (about 1 GB of Parquet as collected) and the wallet
# histories (about 1.7 GB). They default to data/tapes and data/wallets. To keep
# them elsewhere (for example outside a synced folder), set PM_TAPES and
# PM_WALLETS, or write their paths to pipeline/local_paths.json as
# {"tapes": "...", "wallets": "..."}; that file is machine-specific and never
# committed. The SHA-256 lists stay in data/ (tapes_manifest.csv,
# wallets_manifest.csv).
_LOCAL_PATHS = Path(__file__).with_name("local_paths.json")
_LOCAL = json.loads(_LOCAL_PATHS.read_text(encoding="utf-8")) if _LOCAL_PATHS.exists() else {}
TAPES = Path(os.environ.get("PM_TAPES") or _LOCAL.get("tapes") or ROOT / "data" / "tapes")
WALLETS = Path(os.environ.get("PM_WALLETS") or _LOCAL.get("wallets") or ROOT / "data" / "wallets")


def need_dir(path, what):
    """Stop with a clear message when a raw-data folder is missing, rather than
    read nothing and carry on with empty tables."""
    path = Path(path)
    if not path.is_dir():
        raise SystemExit(f"{what} folder not found: {path} "
                         "(set PM_TAPES / PM_WALLETS or pipeline/local_paths.json)")
    return path


def open_text(path):
    """Open a text input for reading, or its .gz copy where that is what the
    folder holds (the committed copy of the 96 MB event sweep is gzipped)."""
    path = Path(path)
    gz = path.with_name(path.name + ".gz")
    if not path.exists() and gz.exists():
        return gzip.open(gz, "rt", encoding="utf-8")
    return open(path, encoding="utf-8")


CHAIN = CANON / "chain"
MANIFEST = CANON / "tapes_manifest.csv"

# Politeness: seconds between requests to the Data API.
SLEEP = 0.25
PAGE = 1000
TIMEOUT = 60

# Tags that mark events outside the study population.
EXCLUDE_TAGS = {
    # sports and esports
    "sports", "games", "basketball", "nba", "soccer", "esports", "nfl",
    "league-of-legends", "premier-league", "epl", "ucl", "counter-strike-2",
    "cfb", "la-liga", "nhl", "hockey", "ncaa", "ncaa-basketball", "dota-2",
    "march-madness", "tennis", "ligue-1", "mlb", "baseball", "ufc", "mma",
    "boxing", "golf", "f1", "cricket", "rugby",
    # price levels and recurring crypto ladders
    "crypto-prices", "hit-price", "up-or-down", "weekly", "recurring",
    "monthly", "multi-strikes",
    # politics and geopolitics, which the open PRs cover
    "politics", "geopolitics", "trump", "iran", "middle-east", "israel",
    "global-elections", "elections", "world-elections", "trump-presidency",
    "trump-iran", "foreign-policy", "ukraine", "military-strikes",
    "economic-policy", "world", "us-politics", "congress", "senate", "house",
    "supreme-court", "russia", "china", "venezuela", "gaza", "nato", "tariffs",
    "fed", "fed-rates", "interest-rates",
}

# Events kept despite a sports tag (the plan of 2026-10-29, "the halftime-props
# events added, if the sports-tag exception is one line"): the Super Bowl
# halftime show is decided by its producers and performers, not on the field,
# and a press-reported wallet (Covers, 2026-02-09) bet on it. Added 2026-10-30.
TAG_EXCEPTION_TITLE = r"halftime show"

# Title patterns that mark markets outside the population even when tags are
# missing. Case-insensitive.
EXCLUDE_TITLE = (
    r"up or down|price will|hit \$|hit__|what price|\bvs\.? |o/u|spread|"
    r"moneyline|trump|iran|israel|ukraine|russia|maduro|election|senate|house|"
    r"congress|ceasefire|minister|president|tariff|government|shutdown|"
    r"supreme court|nato|\bxi\b|taiwan|gaza|hamas|putin|zelensky|epstein|"
    r"cabinet|governor|mayor|\bpoll|\bfed\b|fomc|rate cut|strike|\bwar\b|"
    r"military|cartel"
)

# Who decides the outcome. First match wins; used for the DCI-style taxonomy.
DECIDERS = (
    ("Google", r"google|gemini|searched"),
    ("OpenAI", r"openai|gpt|chatgpt|sora"),
    ("Anthropic", r"anthropic|claude"),
    ("xAI", r"\bgrok\b|xai"),
    ("Apple", r"\bapple\b|iphone"),
    ("Microsoft", r"microsoft"),
    ("NVIDIA", r"nvidia|nvda"),
    ("Tesla", r"tesla|fsd|cybertruck"),
    ("SpaceX", r"spacex|starship"),
    ("Meta", r"\bmeta\b|llama"),
    ("Amazon", r"amazon"),
    ("Netflix", r"netflix|stranger things"),
    ("TIME", r"\btime\b.*person of the year|person of the year"),
    ("Spotify", r"spotify"),
    ("MrBeast", r"mrbeast|beast games"),
    ("Studios (box office)", r"domestic gross"),
    ("US BLS (CPI release)", r"inflation|cpi"),
    ("College of Cardinals", r"new pope|conclave"),
    ("Public ranking (wealth index)", r"richest person"),
    ("Price level (exclude)", r"gold \(gc\)|settle at|flip monero|\(high\)|\(low\)"),
    ("Artists and labels", r"release .*album|new albums"),
    ("Synthetix (competition organizer)", r"synthetix"),
    ("Hyperliquid governance vote", r"usdh ticker"),
    ("Climate agencies (NOAA, NASA, Copernicus)", r"hottest year"),
    ("Rockstar Games / Take-Two", r"gta 6|gta vi"),
    ("Novelty (exclude)", r"jesus christ"),
    ("Academy", r"oscar|academy award"),
    ("Recording Academy", r"grammy"),
    ("Studios (box office)", r"box office|opening weekend|grossing"),
    ("ByteDance / US government", r"tiktok"),
    ("MetaDAO sale (Solomon)", r"solomon"),
    ("MetaDAO sale (Ranger)", r"ranger"),
    ("MetaDAO sale (other)", r"metadao"),
    # sales whose title does not name MetaDAO run elsewhere (MegaETH on Sonar,
    # Monad on Coinbase) or on a platform not yet checked; split 2026-10-28
    ("Token public sale (platform not verified)", r"public sale"),
    ("MegaETH", r"megaeth"),
    ("Monad", r"monad"),
    ("Lighter", r"lighter"),
    ("Gensyn", r"gensyn"),
    ("Makina", r"makina"),
    ("Stable", r"\bstable\b"),
    ("edgeX", r"edgex"),
    ("MicroStrategy", r"microstrategy|saylor"),
    ("ZachXBT", r"zachxbt"),
    ("Issuer (IPO pricing)", r"ipo|market cap.*at market close|solv"),
    ("Company (earnings call)", r"earnings"),
    # public-data rankings: decided by a continuously public number, no private
    # lead time. These are the placebo set, not insider targets.
    ("Public ranking (LMArena model leaderboard)", r"best ai model|top ai model|best model"),
    ("Public ranking (market capitalisation)", r"largest company|market cap"),
    ("The Game Awards", r"game of the year|game awards"),
    ("Miss Universe Organization", r"miss universe"),
    ("Poker tournament", r"poker"),
    ("Nobody (dormant coins)", r"satoshi"),
    ("Protocol team", r"airdrop|mainnet|token|launch|tge|listing|burn|upgrade|fusaka"),
)

# ---------------------------------------------------------------------------
# Final label set (written 2026-10-30, before any final-run result was seen;
# applied only when LABEL_SET is "final"). "provisional" keeps DECIDERS alone,
# the labels of every run up to and including the 2026-10-29 provisional
# rebuild. Sources: the plan of 2026-10-29 (the public-data families move, approved
# 2026-10-29), 25 draft rules for the titles DECIDERS leaves unclassified
# (reviewed 2026-10-28) and seven label fixes F1 to F7 (written 2026-10-29,
# confirmed before the final run).
# Order in population.decider: P2P override (if set), families, DECIDERS,
# LABEL_RULES, else "unclassified".
LABEL_SET = os.environ.get("PM_LABEL_SET", "provisional")
# Decision 1, P2P: False keeps the pre-registered move (its sale-commitment
# event is a control like every other); True treats it as decided by the team.
P2P_TEAM_DECIDED = os.environ.get("PM_P2P_TEAM_DECIDED", "0") == "1"
P2P_TEAM_PATTERN = r"p2p protocol public sale"

# Public-data families (the plan of 2026-10-29): the outcome was observable while
# the market ran. Checked against every population title on 2026-10-30.
PUBLIC_DATA_FAMILIES = (
    ("Public data: sale commitments",
     r"public sale total commitments|total commitments for the|committed to the .* (raise|sale)|bidders in the .*public sale"),
    ("Public data: FDV after launch", r"\bfdv\b"),
    ("Public data: app chart", r"app store"),
    ("Public data: music chart",
     r"billboard|album sales|#1 hits in|debuts at #1|straight weeks .* be #1|song on (us )?spotify|spotify artist"
     r"|spotify (song|album)|most streamed spotify|spotify's top song"),
    ("Public data: view and subscriber counts",
     r"# of views|views on a mrbeast|mrbeast video get|billion views|million subscribers|subscribers in 20\d\d"
     r"|views will .* get on x"),
    ("Public data: stock price", r"closes above|close at in|closing market cap|\([a-z]{2,5}\) hit (before|by)"),
    # F1 (default: control). The 13 monthly NASA GISS events, and the two
    # annual "hottest year" events by the same reasoning (flagged for review)
    ("Public data: temperature", r"temperature increase|hottest on record|hottest year"),
)

# The 25 draft rules of 2026-10-28 (phase2/label_proposals.py), for titles
# DECIDERS leaves unclassified, with the seven fixes at their defaults:
# F2 "added to S&P 500" before the price-level rule; F3 novelty before the
# Pope rule; F5 Artemis and NYC casinos relabeled government, AWS outage and
# Sotheby's to control; F7 Kick unbanning to company decision, OP_CTV/OP_CAT to
# control; F1, F4, F6 need no rule change (F1 is the temperature family above).
# Classes: treatment (organization-decided), placebo (control), out_of_scope.
LABEL_RULES = (
    ("Index committee (S&P 500 additions)", "treatment", r"added to s&p 500"),                       # F2
    ("Novelty (exclude)", "out_of_scope", r"manlet"),                                                 # F3
    ("Government agency", "treatment", r"artemis|nyc casinos"),                                       # F5
    ("Nobody (unplanned outage)", "placebo", r"aws service"),                                         # F5
    ("Public price (auction)", "placebo", r"sotheby"),                                                # F5
    ("Company decision (platform ban)", "treatment", r"unbanned from kick"),                          # F7
    ("Nobody (public soft-fork process)", "placebo", r"op_ctv|op_cat"),                               # F7
    # added 2026-10-30 with the halftime events (the plan of 2026-10-29): the
    # producers and performers know the guests and the set list in advance
    ("Halftime show producers and performers", "treatment", r"halftime show"),
    ("Public ranking (LMArena model leaderboard)", "placebo", r"#\d ai model|ai model end of|chatbot arena|#1 ai model this year"),
    ("Price level (exclude)", "placebo", r"s&p 500|\bspx\b|silver \(si\)|all time high|net worth|outperform|first to 5k|silver hit 100|magnificent 7|mag 7|eth flipped|stablecoins depeg|usdt depeg"),
    ("Public ranking (wealth index)", "placebo", r"world's richest"),
    ("Nobody (natural events)", "placebo", r"earthquake|megaquake|snow|precipitation|tornado|hurricane|named storms|space weather|eaglet|landfall"),
    ("Public counter (views, mindshare, fees, traffic)", "placebo", r"# of views|mindshare|daily fees|tsa passengers|travel on thanksgiving|crypto hack|bank failure|circuit breaker|rotten tomatoes"),
    ("Public data (health counts)", "placebo", r"measles|flu hospitali|pandemic|bird flu"),
    ("Public leaderboard (trading competition)", "placebo", r"trading competition|arena winner|genesis cup|crypto iq tournament"),
    ("Third-party AI benchmark", "placebo", r"frontiermath|arc-agi|imo gold"),
    ("Statistics agency release", "treatment", r"jobs added|unemployment rate|gdp|price of (a )?dozen eggs|popular (boy|girl) name"),
    ("Award body", "treatment", r"golden globes|bafta|actor awards|pga awards"),
    ("TV production", "treatment", r"survivor|big brother|dancing with the stars|culinary class wars|love is blind|bridgerton|rockin' eve|rockin’ eve"),
    ("Song contest organizer", "treatment", r"sanremo|eurovision|eesti laul|uuden musiikin|sing for greece"),
    ("Billboard / Luminate charts", "treatment", r"billboard|album sales|debuts at #1|#1 hits|straight weeks"),
    ("Exchange listing", "treatment", r"next coin on|listed on (coinbase|binance)"),
    ("SEC (ETF approval)", "treatment", r"etf"),
    ("Company decision", "treatment", r"next ceo|ceos will be gone|editor-in-chief|acquire|trifold|grokipedia|beat its quarterly eps|fee switch|buybacks|cz return|nikita bier|james bond|self-certify|perplexity"),
    ("Artist release", "treatment", r"release (iceman|bully)|release a new song|drop another billboard|feature at coachella"),
    ("Podcast / show (what is said or released)", "treatment", r"what will .*say|what will be said|podcast|nothing ever happens"),
    ("Protocol team", "treatment", r"zama auction|alon called coin"),
    ("Government (legislature, executive)", "treatment", r"bitcoin reserve act"),
    ("College of Cardinals", "treatment", r"pope"),
    ("Studios (box office)", "treatment", r"domestically by"),
    ("Courts and law enforcement", "out_of_scope", r"guilty|prison time|convicted|charged by|arrested|released from custody|unbanned|fugitive|louvre"),
    ("Personal lives", "out_of_scope", r"divorce|engaged|married|relationship|boyfriend|have sex"),
    ("Novelty (exclude)", "out_of_scope", r"earth flat|mcafee alive|aliens|manlet|balloon deflate|portnoy|sues a human"),
)
# Final classes for labels that are not in LABEL_RULES. Public-data controls
# from DECIDERS (controls.PLACEBO_REASONS minus Novelty, which the label sheet
# puts out of scope) and the families; everything else named is treatment.
FINAL_PLACEBO_DECIDERS = (
    "Public ranking (LMArena model leaderboard)", "Public ranking (market capitalisation)",
    "Public ranking (wealth index)", "Price level (exclude)", "Nobody (dormant coins)",
)
FINAL_OUT_OF_SCOPE_DECIDERS = ("Novelty (exclude)",)
