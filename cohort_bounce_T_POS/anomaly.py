"""
Vertical (same-MOB vintage) anomaly detection on the T POS matrix.

Two detectors, because they answer different questions:

  LEVEL   target vs ALL earlier cohorts at the same MOB.
          "Is this cohort unusual for this loan age, historically?"
          Weakness: if the whole book has shifted up, recent cohorts all look
          anomalous even though the shift is the real story.

  LOCAL   target vs the trailing WINDOW of earlier cohorts at the same MOB.
          "Did this cohort jump relative to its immediate neighbours?"
          Weakness: a slow drift never trips it.

Both use median + MAD (median absolute deviation) rather than mean + sd. With
n as low as 4 a single outlier drags the mean and inflates sd, which hides the
next outlier. MAD is resistant to that.

Rules applied to every candidate:
  - history uses ONLY earlier cohorts (no lookahead)
  - observed 0.00% cells are excluded (cycle just opened, not an improvement)
  - blanks are excluded and reported separately
  - requires MIN_HISTORY distinct earlier cohorts
  - requires the deviation to clear MATERIALITY_PP as well as the z threshold

THRESHOLDS ARE NOT RISK-APPROVED. They are defaults chosen to be defensible,
not signed off by anyone. Tune with your credit-risk team.
"""
from __future__ import annotations

import statistics

# ------------------------------------------------------------------ settings
MIN_HISTORY = 5          # distinct earlier cohorts required
MATERIALITY_PP = 2.0     # ignore statistically odd but trivially small moves
Z_THRESHOLD = 3.5        # modified z-score (Iglewicz & Hoaglin convention)
LOCAL_WINDOW = 6         # trailing cohorts for the LOCAL detector
RULE_VERSION = "vertical-mad-0.1"


def _ckey(c: str) -> tuple[int, int]:
    mm, yy = c.split("-")
    return int(yy), int(mm)


def modified_z(x: float, hist: list[float]) -> tuple[float, float, float]:
    """-> (modified z, median, MAD). MAD scaled to be sd-comparable."""
    med = statistics.median(hist)
    mad = statistics.median([abs(h - med) for h in hist])
    if mad == 0:
        # degenerate: identical history. fall back to stdev, else no signal.
        sd = statistics.pstdev(hist) if len(hist) > 1 else 0.0
        if sd == 0:
            return 0.0, med, 0.0
        return (x - med) / sd, med, 0.0
    return 0.6745 * (x - med) / mad, med, mad


def _series(cells: dict, mob: int) -> list[tuple[str, float]]:
    """Clean vertical column: (cohort, pct), zeros and blanks removed."""
    out = []
    for (co, m), rec in cells.items():
        if m != mob:
            continue
        if rec.get("is_observed_zero"):
            continue
        if rec.get("bounce_pct") is None:
            continue
        out.append((co, rec["bounce_pct"]))
    return sorted(out, key=lambda t: _ckey(t[0]))


def scan(cells: dict, mobs: list[int] | None = None) -> dict:
    """Run both detectors over every MOB column. Returns findings + coverage."""
    all_mobs = sorted({m for _, m in cells}) if mobs is None else mobs
    findings, coverage = [], []

    for mob in all_mobs:
        col = _series(cells, mob)
        planned = sum(1 for (co, m) in cells if m == mob)
        zeros = sum(1 for (co, m), r in cells.items()
                    if m == mob and r.get("is_observed_zero"))
        assessed = 0

        for i, (target, value) in enumerate(col):
            hist = [v for _, v in col[:i]]
            if len(hist) < MIN_HISTORY:
                continue
            assessed += 1

            z, med, mad = modified_z(value, hist)
            dev = value - med
            level_hit = abs(z) >= Z_THRESHOLD and abs(dev) >= MATERIALITY_PP

            win = hist[-LOCAL_WINDOW:]
            lz, lmed, lmad = modified_z(value, win)
            ldev = value - lmed
            local_hit = (len(win) >= MIN_HISTORY
                         and abs(lz) >= Z_THRESHOLD
                         and abs(ldev) >= MATERIALITY_PP)

            if level_hit or local_hit:
                kinds = []
                if level_hit:
                    kinds.append("LEVEL")
                if local_hit:
                    kinds.append("LOCAL")
                findings.append({
                    "mob": mob, "cohort": target, "value": value,
                    "detector": "+".join(kinds),
                    "median": round(med, 3), "mad": round(mad, 3),
                    "deviation_pp": round(dev, 3), "z": round(z, 2),
                    "local_median": round(lmed, 3),
                    "local_deviation_pp": round(ldev, 3), "local_z": round(lz, 2),
                    "history_n": len(hist),
                    "direction": "above" if dev > 0 else "below",
                    "rule_version": RULE_VERSION,
                })

        coverage.append({
            "mob": mob, "planned": planned, "assessed": assessed,
            "skipped_short_history": len(col) - assessed,
            "observed_zeros": zeros,
            "series_n": len(col),
        })

    findings.sort(key=lambda f: (-abs(f["z"]), f["mob"]))
    return {"findings": findings, "coverage": coverage,
            "rule_version": RULE_VERSION,
            "settings": {"MIN_HISTORY": MIN_HISTORY,
                         "MATERIALITY_PP": MATERIALITY_PP,
                         "Z_THRESHOLD": Z_THRESHOLD,
                         "LOCAL_WINDOW": LOCAL_WINDOW}}


def spread_scan(t_cells: dict, tplus_cells: dict, mob: int = 1) -> list[dict]:
    """T minus T+1 at a fixed MOB: how much bounce cures by next presentation.

    A widening spread with a flat T+1 suggests a presentation/mandate timing
    effect rather than credit deterioration. Not proof of either.
    """
    rows = []
    for (co, m), rec in sorted(t_cells.items(), key=lambda kv: _ckey(kv[0][0])):
        if m != mob or rec.get("is_observed_zero"):
            continue
        other = tplus_cells.get((co, m))
        if not other or other.get("bounce_pct") is None:
            continue
        t, tp = rec["bounce_pct"], other["bounce_pct"]
        rows.append({"cohort": co, "t": t, "t_plus": tp,
                     "spread_pp": round(t - tp, 3),
                     "cured_share_pct": round((t - tp) / t * 100, 1) if t else None})
    if len(rows) >= MIN_HISTORY + 1:
        hist = [r["spread_pp"] for r in rows]
        for i, r in enumerate(rows):
            if i < MIN_HISTORY:
                r["spread_z"] = None
                continue
            z, med, _ = modified_z(r["spread_pp"], hist[:i])
            r["spread_z"] = round(z, 2)
            r["spread_median"] = round(med, 3)
    return rows
