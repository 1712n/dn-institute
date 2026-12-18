"""All thresholds of the plan (plan.md), in one place.

Every number here is fixed *before* looking at any particular account, so the same
screen can be run unchanged on any other trade tape. Override any value with a JSON
file passed to ``run_all.py --config my.json`` (keys = field names below).
"""
from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field


@dataclass
class Config:
    # ---- input columns (rename here if a new tape uses other names) -------------
    col_time: str = "time_exchange"
    col_price: str = "price"
    col_qty: str = "base_amount"
    col_side: str = "taker_side"
    col_taker: str = "user_taker_id"
    col_maker: str = "user_maker_id"

    # ---- §2 definitions ----------------------------------------------------------
    bin_minutes: int = 5                 # interval used for the random-matching null

    # ---- §4 focus universe -------------------------------------------------------
    universe_cut: float = 0.99           # smallest set of accounts with 99% of account volume
    universe_sensitivity: tuple = (0.95, 0.90)
    min_account_trades: int = 20         # funnel step 0

    # ---- §5.2 over-represented partner ------------------------------------------
    alpha: float = 0.01                  # one-sided Poisson, Bonferroni over pairs tested
    min_lift: float = 3.0
    min_pair_trades: int = 5

    # ---- §5.4 funnel -------------------------------------------------------------
    min_excess_share: float = 0.10
    excess_share_sensitivity: tuple = (0.05, 0.10, 0.20)
    lift_sensitivity: tuple = (2.0, 3.0, 5.0)

    # ---- §6 Stage 2 --------------------------------------------------------------
    pair_min_share: float = 0.10         # A2: both sides depend on each other
    strong_lift: float = 10.0            # A2/A3 edge
    # which lift the A2/A3 "against chance" test uses: "volume" (plan §2 definition), "trades"
    # (observed / expected trade count) or "max" of the two. Default "max": volume lift is biased
    # low when colluding accounts trade larger lots than the market (see README, validation).
    strong_lift_measure: str = "max"
    max_net: float = 0.10                # "ownership does not change"
    group_min_size: int = 3
    group_min_inside_share: float = 0.25
    n_permutations: int = 200            # p-value floor = 1/(n+1) < 0.01
    perm_alpha: float = 0.01
    cycle_window_s: float = 600.0        # A3 temporal cycles: A->B->C->A within 10 min
    cycle_size_tol: float = 0.10         # ... legs of "the same size" within ±10%
    min_cycles: int = 5                  # supporting indicator fires at >= this many cycles
    louvain_resolution: float = 1.0
    dense_component: float = 0.5         # components at least this dense are one group (no Louvain split)

    # ---- §7 Stage 3 --------------------------------------------------------------
    mm_min_counterparties: int = 100
    mm_min_maker_share: float = 0.50
    mm_min_active_hours_share: float = 0.50
    one_off_max_trades: int = 4
    one_off_min_net: float = 0.90
    std_size_min_share: float = 0.30     # modal size share in the case ...
    std_size_min_ratio: float = 2.0      # ... at least 2x the accounts' habit with others
    rt_min_matched: float = 0.50         # round trips: share of volume matched FIFO
    rt_max_hold_s: float = 3600.0        # median holding time
    rt_max_abs_bps: float = 10.0         # median |member realised P&L| / member case volume (bps)
    timing_modal_second_ratio: float = 3.0   # modal second-of-minute >= 3x uniform (1/60)
    timing_max_cv: float = 0.5           # inter-order interval coefficient of variation
    price_max_ratio: float = 1.0         # median |dev| from prevailing <= market baseline x this
    n_control_groups: int = 50
    n_control_mm: int = 5

    # ---- misc --------------------------------------------------------------------
    seed: int = 7
    quote_label: str = "USD"             # quote volume = price * qty

    @classmethod
    def load(cls, path: str | None) -> "Config":
        cfg = cls()
        if path:
            with open(path) as fh:
                for k, v in json.load(fh).items():
                    if not hasattr(cfg, k):
                        raise KeyError(f"unknown config key: {k}")
                    setattr(cfg, k, tuple(v) if isinstance(v, list) else v)
        return cfg

    def check(self) -> None:
        """Reject settings that make the tests meaningless, whatever their source (defaults, JSON or CLI)."""
        n = self.n_permutations
        if isinstance(n, bool) or not isinstance(n, int) or n < 100:
            raise ValueError(f"n_permutations must be an integer of at least 100, got {n!r}")
        # the smallest permutation p-value is 1/(n+1); a case can only pass if it falls below perm_alpha
        if 1 / (n + 1) >= self.perm_alpha:
            raise ValueError(f"n_permutations={n} cannot reach p < perm_alpha={self.perm_alpha}; "
                             f"use at least {int(1 / self.perm_alpha)}")

    def dump(self, path: str) -> None:
        with open(path, "w") as fh:
            json.dump(asdict(self), fh, indent=2)
