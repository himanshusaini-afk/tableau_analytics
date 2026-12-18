# Cohort Wise Bounce — T POS

Narrow scope, deliberately. Everything here concerns **one matrix**:

| | |
|---|---|
| Server | `https://reports.dmifinance.in` (Tableau **Cloud**, 2026.3.4) |
| Site | `dmi` |
| Dashboard | `Cohort Wise Bounce` · `5189a1d3-b8ce-4b91-8abb-b114a711b2b7` |
| Workbook | `01.A. Bounce Summary` (project `Collections`) |
| Inner worksheet | **`Cohortwise POS T`** |
| Mode | POS · Flag T · Partner Samsung Mobility |
| Cohorts | **04-2025 .. 10-2026** (19 rows) |
| MOB | 1 .. 20 (only 15 visible on screen) |
| Measure | `Bounce % T (POS)` = `Bounce Pos T00` / `POS or SA` |

## "Vertical" trend line

The Tableau matrix has **cohorts as rows** and **MOB as columns**. A vertical
line is one MOB column read downwards: *the same loan age across successive
origination cohorts*. That is the vintage comparison.

```
            MOB1   MOB2   MOB3        reading DOWN MOB1:
04-2025      a1     b1     c1           a1, a2, a3, a4, ...
05-2025      a2     b2     c2           ^ one vertical trend line
06-2025      a3     b3     c3
   ...       |
             +-- this column is the series

(symbolic on purpose: the real rates are portfolio data and stay out of git.
 They are in NOTES-portfolio-figures.md, which is gitignored.)
```

In `output/mob_trend_focus1.png` the vertical column is plotted left-to-right,
because a time axis reads more naturally horizontally.

## Files

```
tpos.py              auth, fetch, parse, series extraction  (import this)
run_trend.py         pull fresh data -> all four CSVs + console report
plot_trend.py        chart from output/mob_series.csv
test_filters.py      proves the crosstab ignores vf_ filters
test_pdf_filters.py  proves the PDF ignores dimension filters too
data/                raw pulls, timestamped (xlsx / pdf / png)
output/              derived CSVs and the chart
logs/                captured runs
```

## Notebook (start here)

`cohort_bounce_analysis.ipynb` — the whole analysis end to end with commentary:
fetch, matrix, vertical trends, anomaly scan, coverage, T vs T+1 spread, export.

```bash
cd cohort_bounce_T_POS
../.venv/bin/python -m ipykernel install --user --name tableau-helper
../.venv/bin/jupyter lab cohort_bounce_analysis.ipynb
```

Pick the **Python (tableau-helper)** kernel, then Run All. Verified to execute
clean: 16 code cells, 0 errors, 4 charts, 8 tables. Falls back to the newest
cached pull in `data/` if Tableau is unreachable, and says so.

Thresholds are editable in section 6; `MOB_FOCUS` in section 5 selects which
column to walk.

## Usage (scripts)

```bash
cd cohort_bounce_T_POS
../.venv/bin/python run_trend.py 1     # MOB 1 as the focus column
../.venv/bin/python plot_trend.py 1
../.venv/bin/python run_anomaly.py     # scan + CSVs
../.venv/bin/python plot_anomaly.py    # heatmap + spread
```

```python
import tpos
with tpos.Session() as s:
    fresh = s.freshness()                 # UTC source timestamp
    path  = s.fetch_crosstab(tag="tpos")
cells  = tpos.parse_crosstab(path)        # {(cohort, mob): {...}}
series = tpos.mob_series(cells, mob=1)    # the vertical line
stats  = tpos.describe_series(cells, 1)
```

## Outputs

| File | Shape |
|---|---|
| `matrix_display.csv` | 19 × 20 grid, strings exactly as displayed |
| `cells_tidy.csv` | one row per (cohort, MOB) + numerator, denominator, as-of |
| `mob_series.csv` | long format `mob, seq, cohort, bounce_pct, bounced_m, base_m` |
| `mob_summary.csv` | per-MOB n / min / max / mean / median / sd / blanks / zeros |

## Recommended path: `/allData` (works through MCP)

`/views/{id}/data` returns 1 byte for a dashboard. **`/views/{id}/allData`
returns multipart form-data with one tidy CSV per inner worksheet** — one row
per `(Cohort, MOB)`, MOB as a real column. Both `Cohortwise POS T` and
`Cohortwise POS T+` arrive in a single call.

```
Cohort,MOB ,Bounce % T (POS) for Cohort,...,Bounce Pos T00,...,POS or SA,...
04-2025,1,99.99%,...,123.45M,...,"1,000.00M",...        <- values are synthetic
```

The MCP tool **`get-view-data` already uses this endpoint** when both hold:

1. REST API ≥ 3.30 — this server is **3.30** ✓
2. feature flag `view-all-data` = true — **ships as `false`** ✗

Verified live against the MCP server:

| `view-all-data` | `get-view-data` returns |
|---|---|
| `false` (default) | `"\n"` — 4 characters |
| `true` | 73,364 chars: 7 sheet objects, `Cohortwise POS T` with 15 columns × 210 rows |

The flag lives in `<bundle>/build/features.json`. Editing the npx cache copy
works but is wiped on reinstall — install the package locally, or use
`FEATURE_GATE_PROVIDER=custom` with `FEATURE_GATE_PROVIDER_CONFIG`.

Cross-checked: `/allData` and the xlsx crosstab agree on **all 209 cells**.
`run_trend_alldata.py` runs both and diffs them.

## Constraints established by testing

**Filters reach plain worksheets but not this dashboard's matrix.** `vf_`
filters are real — `vf_Partner Name=Samsung Mobility` cuts
`Lead Source Wise POS` from 185 lines to 15. But on the `Cohortwise POS T`
part, every filter variant returns an identical md5:

| Parameter | Effect on `Cohortwise POS T` |
|---|---|
| `vf_Cohort` | none |
| `vf_Partner Name` | none |
| `vf_NACH Status` | none |
| `vf_Bounce Flag` | none (T and T+ both arrive regardless) |
| `vf_Select View` (mode) | none |

Field *names* are validated — `vf_MOB Band=1` returns HTTP 400 — but accepted
values are silently dropped. These are dashboard-level filter containers and
`vf_` does not propagate into the inner worksheets. So every number here
reflects the **saved view state**: Samsung Mobility, POS, all else = All.
Slicing by State, Sourcing Program or tenor is not reachable this way;
`query-datasource` (VizQL, currently 403) is the route that would allow it.

**0.00% is not an improvement.** It means the billing cycle just opened. One
such cell appears per cohort at its newest MOB and is excluded from series by
default (`mob_series(..., include_zero=False)`).

**Blank and zero are different, and cells move between them.** `10-2026` MOB 2
was blank on 1 Dec and read `0.00%` on 2 Dec. Never coerce blank to zero.

**Timestamps are UTC.** The displayed "Last Update" tracked
`datasource.updatedAt` within 8 seconds on two consecutive days
(`00:54:41`/`00:54:49`, then `00:56:30`/`00:56:38`). Treat the label as UTC,
not IST — a 5½ hour error otherwise. Confirm with the dashboard owner.

**n shrinks as MOB grows.** MOB 1 has 19 cohorts; MOB 19 has one. The newest
cohorts are structurally absent from high-MOB columns, so a vertical line at
high MOB is a statement about old vintages only.

## Credentials

Read from `../.env`. That PAT belongs to `shashank.roy@dmifinance.in`
(site role **Viewer**), not to the current machine user — resolve before any
scheduled use. Cloud PATs expire after 15 consecutive unused days.
