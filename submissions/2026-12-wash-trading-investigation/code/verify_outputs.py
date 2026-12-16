"""Consistency checks for the submission: CSV invariants, figure files, and REPORT.md numbers against the CSVs."""

from __future__ import annotations

import re
import sys
from pathlib import Path

import numpy as np
import pandas as pd

from permutation_null import PERM_DRAWS, PERM_SEED

REQUIRED_CSVS = [
    "summary_metrics.csv",
    "flagged_clusters.csv",
    "flagged_accounts.csv",
    "flagged_pairs.csv",
    "k10_edge_matrix.csv",
    "pair_58_8240_trades.csv",
    "false_positive_controls.csv",
    "sensitivity_checks.csv",
    "gate_sensitivity.csv",
    "permutation_null.csv",
]

REQUIRED_FIGURES = [
    "fig1_market_overview_and_tier1_timeline.png",
    "fig2_null_model_volcano.png",
    "fig3_k10_clique_and_pooled_inventory.png",
    "fig4_pair_58_8240_clockwork.png",
    "fig5_tier2_anomalies_5487_and_g10.png",
    "fig6_false_positive_controls.png",
]
PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"

# Headline metrics that REPORT.md must quote, formatted from summary_metrics.csv.
HEADLINES = {
    "n_trades": "{:,.0f}",
    "n_unique_accounts": "{:,.0f}",
    "total_notional_usd": "${:,.0f}",
    "tier1_flagged_trades": "{:,.0f}",
    "tier1_flagged_notional_usd": "${:,.0f}",
    "tier1_flagged_notional_pct": "{:.2f}%",
    "k10_internal_trades": "{:,.0f}",
    "k10_internal_notional_usd": "${:,.0f}",
    "k10_agg_trade_lift": "{:.2f}x",
    "k10_min_edge_trade_lift": "{:.2f}x",
    "event_level_k10_agg_trade_lift": "{:.2f}",
    "bucket_5min_k10_min_edge_trade_lift": "{:.2f}",
    "bucket_1min_k10_min_edge_trade_lift": "{:.2f}",
    "pair58_trades": "{:,.0f}",
    "pair58_trade_lift": "{:.2f}x",
    "pair58_within_10s_grid": "{:.0f} of",
    "pair58_exact_mirror_pairs": "{:.0f}",
    "pair58_net_cash_usd": "${:.2f}",
    "tier1_worst_log10_p_bonferroni": "{:.1f}",
    "accounts_flat_pct": "{:.1f}%",
    "dup_rows_non_k10_accounts_touched": "{:.0f}",
    "dup_rows_touched_expected_flat": "{:.1f}",
    "g10_co_ms_same_side_pct": "{:.2f}%",
}

# Numbers in REPORT.md that are method parameters, not results: Tier 1 gates, co-fire cuts,
# Monte Carlo settings and the 95% bound level.
ALLOWED_TOKENS = {"25", "0.35", "20", "1e-10", "200", "100", "300", "500", "200,000", "0.1", "95%"}

# Stripped before numbers are read: code, links, dates, times, labels with digits.
STRIP_PATTERNS = [
    r"```.*?```",
    r"`[^`]*`",
    r"!\[[^\]]*\]\([^)]*\)",
    r"#\d+",
    r"^#+ [\d.]*",
    r"\d{4}-\d{2}-\d{2}",
    r"\d{2}:\d{2}(?::\d{2}(?:\.\d+)?)?",
    r":\d{2}\b",
    r"\bSep \d{1,2}\b",
    r"\bFigure \d+[A-Z]?\b",
    r"\b(?:K10|G10|Core-3|Clone-8|log10|Tier \d|E_trades|fig\d)\b",
]
NUMBER = re.compile(r"(?<![\w.])\$?(\d[\d,]*(?:\.\d+)?(?:e-?\d+)?)([kM%]?)")


def strip(text: str) -> str:
    for pat in STRIP_PATTERNS:
        text = re.sub(pat, " ", text, flags=re.S | re.M)
    return text


def number_pool(findings_dir: Path) -> np.ndarray:
    # The two row-level files are left out: their thousands of values would make almost any number traceable.
    values: list[float] = []
    for name in REQUIRED_CSVS:
        if name in ("pair_58_8240_trades.csv", "flagged_pairs.csv"):
            continue
        df = pd.read_csv(findings_dir / name, dtype=str, keep_default_na=False)
        for cell in df.to_numpy().ravel():
            for m in NUMBER.finditer(strip(cell).replace(",", "")):
                values.append(abs(float(m.group(1))) * {"k": 1e3, "M": 1e6}.get(m.group(2), 1.0))
    return np.array(values)


def traceable(token: str, suffix: str, pool: np.ndarray) -> bool:
    plain = token.replace(",", "")
    mant, _, exp = plain.partition("e")
    decimals = len(mant.partition(".")[2])
    scale = {"k": 1e3, "M": 1e6}.get(suffix, 1.0) * (10.0 ** int(exp) if exp else 1.0)
    tol = 0.5 * 10.0 ** -decimals * scale * (1 + 1e-9)
    return bool(np.any(np.abs(pool - float(plain) * {"k": 1e3, "M": 1e6}.get(suffix, 1.0)) <= tol))


def check_submission(root: Path) -> list[str]:
    errors: list[str] = []
    findings_dir = root / "findings"
    figures_dir = root / "figures"

    for name in REQUIRED_CSVS:
        p = findings_dir / name
        if not p.exists() or p.stat().st_size == 0:
            errors.append(f"Missing or empty CSV: {p}")
    for name in REQUIRED_FIGURES:
        p = figures_dir / name
        if not p.exists() or p.read_bytes()[:8] != PNG_SIGNATURE:
            errors.append(f"Missing figure or not a PNG file: {p}")
    if any("CSV" in e for e in errors):
        return errors

    sm = pd.read_csv(findings_dir / "summary_metrics.csv", dtype=str)
    summary = dict(zip(sm["metric"], sm["value"]))

    # Cross-file invariants
    n_trades = int(float(summary["n_trades"]))
    k10_int_trades = int(float(summary["k10_internal_trades"]))
    p58_trades = int(float(summary["pair58_trades"]))
    t1_trades = int(float(summary["tier1_flagged_trades"]))
    if k10_int_trades + p58_trades != t1_trades:
        errors.append(f"Tier 1 trade sum mismatch: {k10_int_trades} + {p58_trades} != {t1_trades}")

    k10_edges = pd.read_csv(findings_dir / "k10_edge_matrix.csv")
    if len(k10_edges) != 45:
        errors.append(f"k10_edge_matrix.csv has {len(k10_edges)} rows, expected 45")
    if int(k10_edges["obs_trades"].sum()) != k10_int_trades:
        errors.append("k10_edge_matrix.csv obs_trades sum != summary k10_internal_trades")
    if abs(float(k10_edges["obs_vol"].sum()) - float(summary["k10_internal_notional_usd"])) > 0.5:
        errors.append("k10_edge_matrix.csv obs_vol sum != summary k10_internal_notional_usd")
    if int(k10_edges["is_core3_edge"].sum()) != 3:
        errors.append("k10_edge_matrix.csv expected 3 Core-3 edges")
    if not ((k10_edges["trade_lift"] >= 25) & (k10_edges["reciprocity"] >= 0.35)
            & (k10_edges["obs_trades"] >= 20) & (k10_edges["q_value"] < 1e-10)).all():
        errors.append("k10_edge_matrix.csv has an edge that fails the Tier 1 gates")

    p58_df = pd.read_csv(findings_dir / "pair_58_8240_trades.csv")
    if len(p58_df) != p58_trades:
        errors.append(f"pair_58_8240_trades.csv has {len(p58_df)} rows, expected {p58_trades}")
    if int(p58_df["is_exact_mirror_close"].sum()) != int(float(summary["pair58_exact_mirror_pairs"])):
        errors.append("pair_58_8240_trades.csv mirror count mismatch")
    if int((p58_df["offset_from_5m_grid_s"].abs() <= 10).sum()) != int(float(summary["pair58_within_10s_grid"])):
        errors.append("pair_58_8240_trades.csv grid count != summary pair58_within_10s_grid")

    accts_df = pd.read_csv(findings_dir / "flagged_accounts.csv")
    k10_accts = accts_df[accts_df["cluster_id"] == "TIER1_RING_K10"]
    if len(k10_accts) != 10:
        errors.append(f"flagged_accounts.csv has {len(k10_accts)} K10 accounts, expected 10")
    if abs(float(k10_accts["net_base"].sum())) > 0.05:
        errors.append(f"K10 individual net_base values do not sum to 0.0: got {k10_accts['net_base'].sum()}")
    if float(k10_accts["net_base"].abs().min()) < 2000.0:
        errors.append("Expected every individual K10 account to have |net_base| >= 2,000")

    sens_df = pd.read_csv(findings_dir / "sensitivity_checks.csv").set_index("check_name")
    if int(sens_df.loc["RAW_DATASET_ALL_ROWS", "total_trades"]) != n_trades:
        errors.append("sensitivity_checks.csv raw total_trades mismatch")
    if int(sens_df.loc["DEDUP_EXACT_ROWS_REMOVED", "k10_internal_trades"]) != k10_int_trades:
        errors.append("sensitivity_checks.csv dedup k10_internal_trades changed unexpectedly")

    gate_base = pd.read_csv(findings_dir / "gate_sensitivity.csv", dtype=str).iloc[0]
    if (gate_base["gate_varied"] != "base" or gate_base["edges_passing"] != summary["tier1_edges"]
            or gate_base["tier1_edges_kept"] != summary["tier1_edges"]
            or gate_base["component_sizes"] != summary["tier1_component_sizes"]):
        errors.append("gate_sensitivity.csv base row differs from tier1_edges / tier1_component_sizes")
    pn = pd.read_csv(findings_dir / "permutation_null.csv", dtype=str)
    perm = dict(zip(pn["metric"], pn["value"]))
    if int(perm["perm_draws"]) != PERM_DRAWS or int(perm["perm_seed"]) != PERM_SEED:
        errors.append("permutation_null.csv perm_draws / perm_seed differ from the constants in permutation_null.py")

    # Image links in both markdown files must exist; REPORT.md must link exactly the six figures.
    for md_name in ["REPORT.md", "README.md"]:
        text = (root / md_name).read_text(encoding="utf-8")
        for rel in re.findall(r"!\[[^\]]*\]\(([^)]+)\)", text):
            if not (root / rel).exists():
                errors.append(f"{md_name} references missing image: {rel}")
    rep = (root / "REPORT.md").read_text(encoding="utf-8")
    linked = sorted(Path(r).name for r in re.findall(r"!\[[^\]]*\]\(([^)]+)\)", rep))
    if linked != sorted(REQUIRED_FIGURES):
        errors.append(f"REPORT.md figure links differ from the six figure files: {linked}")

    # (a) Headline metrics appear in REPORT.md as formatted from the CSV.
    for key, fmt in HEADLINES.items():
        expected = fmt.format(float(summary[key]))
        if expected not in rep:
            errors.append(f"REPORT.md does not quote {key} as {expected!r}")

    # (b) Every number in REPORT.md is traceable to a CSV value at the printed precision.
    pool = number_pool(findings_dir)
    for m in NUMBER.finditer(strip(rep)):
        token, suffix = m.group(1).rstrip(","), m.group(2)
        if token + (suffix if suffix == "%" else "") in ALLOWED_TOKENS or token in ALLOWED_TOKENS:
            continue
        if not traceable(token, suffix if suffix in "kM" else "", pool):
            errors.append(f"REPORT.md number not found in findings CSVs: {m.group(0)!r}")

    return errors


def main() -> int:
    root = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).resolve().parent.parent
    errors = check_submission(root)
    if errors:
        print("VERIFICATION FAILED:")
        for e in errors:
            print(f"  - {e}")
        return 1
    print("All checks passed: CSV invariants, figure files, headline metrics and report numbers.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
