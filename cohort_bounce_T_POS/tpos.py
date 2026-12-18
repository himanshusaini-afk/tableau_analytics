"""
Cohort Wise Bounce — T POS only.
Scope: cohorts 04-2025 .. 10-2026, matrix 'Cohortwise POS T', mode POS, flag T.

One module: authenticate, fetch, parse, and pull a vertical MOB series
(one MOB held fixed, read down successive cohorts).
"""
from __future__ import annotations

import datetime as _dt
import json
import os
import ssl
import urllib.error
import urllib.parse
import urllib.request

import openpyxl

# ----------------------------------------------------------------- fixed scope
SERVER = "https://reports.dmifinance.in"
SITE = "dmi"
API = "3.30"
VIEW_ID = "5189a1d3-b8ce-4b91-8abb-b114a711b2b7"   # Cohort Wise Bounce (dashboard)
SHEET = "Cohortwise POS T"                          # the T POS matrix
DS_LUID = "b7ed3aca-b9d9-474f-bc53-2e1e988be211"    # Bounce Report (freshness)

COHORT_FIRST = "04-2025"
COHORT_LAST = "10-2026"

HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(HERE, "data")
OUT = os.path.join(HERE, "output")
ENV = os.path.join(os.path.dirname(HERE), ".env")

# the 7 measures Tableau emits per displayed cell
MEASURES = ["Bounce Pos T00", "Fixed SA vs POS", "Orig.  Amount",
            "POS or SA", "Sanction Amount", "me_pos", "o_pos"]
NUMERATOR = "Bounce Pos T00"
DENOMINATOR = "POS or SA"
MOB_COL_OFFSET = 8          # MOB n lives at 1-based column 8+n

_ctx = ssl.create_default_context()


def ckey(c: str) -> tuple[int, int]:
    """Sortable (year, month) from a 'MM-YYYY' cohort label."""
    mm, yy = c.split("-")
    return int(yy), int(mm)


def in_scope(c: str) -> bool:
    return ckey(COHORT_FIRST) <= ckey(c) <= ckey(COHORT_LAST)


# ----------------------------------------------------------------------- auth
def _creds() -> tuple[str, str]:
    name = secret = None
    with open(ENV) as fh:
        for line in fh:
            if ":" not in line:
                continue
            k, _, v = line.partition(":")
            k = k.strip().lower()
            if k in ("token name", "pat_name"):
                name = v.strip()
            elif k in ("secret", "pat_value"):
                secret = v.strip()
    if not name or not secret:
        raise RuntimeError(f"PAT name/secret not found in {ENV}")
    return name, secret


def _http(method, url, token=None, body=None, accept="*/*"):
    hdrs = {"Accept": accept}
    if token:
        hdrs["X-Tableau-Auth"] = token
    data = None
    if body is not None:
        hdrs["Content-Type"] = "application/json"
        data = json.dumps(body).encode()
    req = urllib.request.Request(url, data=data, headers=hdrs, method=method)
    try:
        with urllib.request.urlopen(req, timeout=240, context=_ctx) as r:
            return r.status, r.read(), dict(r.headers)
    except urllib.error.HTTPError as e:
        return e.code, e.read(), dict(e.headers)
    except Exception as e:                                   # noqa: BLE001
        return 0, str(e).encode(), {}


class Session:
    def __init__(self):
        name, secret = _creds()
        st, body, _ = _http(
            "POST", f"{SERVER}/api/{API}/auth/signin", accept="application/json",
            body={"credentials": {"personalAccessTokenName": name,
                                  "personalAccessTokenSecret": secret,
                                  "site": {"contentUrl": SITE}}})
        if st != 200:
            raise RuntimeError(f"sign-in failed {st}: {body[:300]!r}")
        c = json.loads(body)["credentials"]
        self.token = c["token"]
        self.site_id = c["site"]["id"]
        self.user = c["user"]["id"]

    @property
    def base(self) -> str:
        return f"{SERVER}/api/{API}/sites/{self.site_id}"

    def close(self):
        _http("POST", f"{SERVER}/api/{API}/auth/signout", self.token)

    def __enter__(self):
        return self

    def __exit__(self, *a):
        self.close()

    # ------------------------------------------------------------ freshness
    def freshness(self) -> dict:
        """Machine-readable source freshness. NOTE: timestamps are UTC."""
        st, b, _ = _http("GET", f"{self.base}/datasources/{DS_LUID}",
                         self.token, accept="application/json")
        ds = json.loads(b).get("datasource", {}) if st == 200 else {}
        return {"datasource_updated_at_utc": ds.get("updatedAt"),
                "has_extracts": ds.get("hasExtracts"),
                "retrieved_at_utc": _dt.datetime.now(
                    _dt.timezone.utc).replace(microsecond=0).isoformat()}

    # -------------------------------------------------------------- fetching
    def fetch_crosstab(self, filters: dict | None = None,
                       tag: str = "default") -> str:
        """Download the T POS crosstab as xlsx. Returns the file path.

        WARNING: this endpoint accepts vf_ filter params and then IGNORES
        them. See test_filters.py. Treat the result as the SAVED view state.
        """
        os.makedirs(DATA, exist_ok=True)
        params = {"maxAge": "1", "sheetName": SHEET}
        for k, v in (filters or {}).items():
            params[k if k.startswith("vf_") else f"vf_{k}"] = v
        url = f"{self.base}/views/{VIEW_ID}/crosstab/excel?" + \
              urllib.parse.urlencode(params)
        st, b, h = _http("GET", url, self.token)
        if st != 200:
            raise RuntimeError(f"crosstab failed {st}: {b[:400]!r}")
        stamp = _dt.datetime.now().strftime("%Y%m%dT%H%M%S")
        path = os.path.join(DATA, f"tpos_{tag}_{stamp}.xlsx")
        with open(path, "wb") as fh:
            fh.write(b)
        return path

    def fetch_png(self, filters: dict | None = None, tag="default") -> str:
        os.makedirs(DATA, exist_ok=True)
        params = {"maxAge": "1", "resolution": "high"}
        for k, v in (filters or {}).items():
            params[k if k.startswith("vf_") else f"vf_{k}"] = v
        st, b, _ = _http("GET", f"{self.base}/views/{VIEW_ID}/image?" +
                         urllib.parse.urlencode(params), self.token)
        if st != 200:
            raise RuntimeError(f"image failed {st}")
        stamp = _dt.datetime.now().strftime("%Y%m%dT%H%M%S")
        path = os.path.join(DATA, f"tpos_{tag}_{stamp}.png")
        with open(path, "wb") as fh:
            fh.write(b)
        return path


# ---------------------------------------------------------------------- parse
def _num(v) -> float | None:
    if v in (None, ""):
        return None
    s = str(v).strip().replace(",", "")
    s = s.rstrip("%").rstrip("M").strip()
    try:
        return float(s)
    except ValueError:
        return None


def parse_crosstab(path: str) -> dict:
    """xlsx crosstab -> {(cohort, mob): {...}} restricted to the fixed scope.

    Layout: col1 Cohort (sticky) | col2 Partner | col3 WtTenor | col4 WtROI
            col5 Orig.Amount | col6 Bounce% | col7 Rem.POS% | col8 measure
            col 8+n = MOB n.  Each displayed cell spans 7 measure rows.
    """
    ws = openpyxl.load_workbook(path, data_only=True)["Sheet 1"]
    rows = list(ws.iter_rows(values_only=True))

    def c(r, i):
        return r[i] if i < len(r) else None

    cohort = partner = tenor = roi = orig = rem = None
    cells: dict = {}
    key = None
    for r in rows[2:]:
        if c(r, 0) and str(c(r, 0)).strip():
            cohort = str(c(r, 0)).strip()
            partner = c(r, 1)
            tenor, roi, orig = c(r, 2), c(r, 3), c(r, 4)
        pct = c(r, 5)
        if pct not in (None, ""):
            rem = c(r, 6)
        measure = c(r, 7)
        mob = val = None
        for n in range(1, 25):
            v = c(r, MOB_COL_OFFSET - 1 + n)
            if v not in (None, ""):
                mob, val = n, v
                break
        if pct not in (None, "") and mob:
            key = (cohort, mob)
            cells[key] = {
                "cohort": cohort, "mob": mob,
                "bounce_pct": _num(pct),
                "bounce_pct_display": str(pct).strip(),
                "partner": partner,
                "wt_avg_tenor": _num(tenor), "wt_avg_roi": _num(roi),
                "orig_amount_m": _num(orig), "rem_pos_pct": _num(rem),
                "measures": {},
            }
        if key and measure and val is not None:
            cells[key]["measures"][str(measure).strip()] = _num(val)

    # enrich + scope filter
    scoped = {}
    for k, rec in cells.items():
        if not in_scope(rec["cohort"]):
            continue
        m = rec["measures"]
        rec["bounced_m"] = (m.get(NUMERATOR) or 0) / 1e6 or None
        den = m.get(DENOMINATOR)
        rec["base_m"] = den / 1e6 if den else None
        rec["is_observed_zero"] = rec["bounce_pct"] == 0.0
        scoped[k] = rec
    return scoped


def cohorts_in(cells: dict) -> list[str]:
    return sorted({r["cohort"] for r in cells.values()}, key=ckey)


def mobs_in(cells: dict) -> list[int]:
    return sorted({r["mob"] for r in cells.values()})


# ----------------------------------------------------- the vertical MOB series
def mob_series(cells: dict, mob: int, include_zero: bool = False) -> list[dict]:
    """Read DOWN one MOB column: same loan age, successive cohorts.

    include_zero=False drops observed 0.00% cells, which are cycle-just-opened
    artifacts rather than genuine improvements.
    """
    out = []
    for co in cohorts_in(cells):
        rec = cells.get((co, mob))
        if rec is None:
            continue
        if rec["is_observed_zero"] and not include_zero:
            continue
        out.append(rec)
    return out


def describe_series(cells: dict, mob: int) -> dict:
    """Summary stats for one vertical MOB column."""
    import statistics
    s = mob_series(cells, mob)
    vals = [r["bounce_pct"] for r in s]
    if not vals:
        return {"mob": mob, "n": 0}
    return {
        "mob": mob, "n": len(vals),
        "first_cohort": s[0]["cohort"], "last_cohort": s[-1]["cohort"],
        "min": min(vals), "max": max(vals),
        "mean": round(statistics.mean(vals), 4),
        "median": round(statistics.median(vals), 4),
        "stdev": round(statistics.pstdev(vals), 4) if len(vals) > 1 else 0.0,
        "latest": vals[-1], "latest_cohort": s[-1]["cohort"],
        "first_to_last_pp": round(vals[-1] - vals[0], 4),
        "zeros_excluded": sum(
            1 for co in cohorts_in(cells)
            if (co, mob) in cells and cells[(co, mob)]["is_observed_zero"]),
        "blanks": sum(1 for co in cohorts_in(cells) if (co, mob) not in cells),
    }


# =============================================================================
# PREFERRED PATH:  /allData
# -----------------------------------------------------------------------------
# /views/{id}/data returns 1 byte for a dashboard, but /views/{id}/allData
# returns multipart form-data with ONE CSV PART PER INNER WORKSHEET, already
# tidy: one row per (Cohort, MOB). No sticky columns, no 7-rows-per-cell, no
# column-position decoding. This is what the MCP tool get-view-data uses when
# the 'view-all-data' feature flag is enabled.
#
# It also returns 'Cohortwise POS T+' in the same call, so T and T+ arrive
# together with no filter juggling.
# =============================================================================
import csv as _csv
import io as _io
import re as _re


def fetch_alldata(session, filters: dict | None = None,
                  tag: str = "alldata") -> dict[str, str]:
    """GET /views/{id}/allData -> {sheet name: csv text}. Saves the raw body."""
    params = {"maxAge": "1"}
    for k, v in (filters or {}).items():
        params[k if k.startswith("vf_") else f"vf_{k}"] = v
    url = f"{session.base}/views/{VIEW_ID}/allData?" + \
        urllib.parse.urlencode(params)
    st, body, _ = _http("GET", url, session.token)
    if st != 200:
        raise RuntimeError(f"allData failed {st}: {body[:300]!r}")
    os.makedirs(DATA, exist_ok=True)
    stamp = _dt.datetime.now().strftime("%Y%m%dT%H%M%S")
    with open(os.path.join(DATA, f"{tag}_{stamp}.multipart"), "wb") as fh:
        fh.write(body)
    return _split_multipart(body)


def _split_multipart(body: bytes) -> dict[str, str]:
    text = body.decode("utf-8-sig", errors="replace")
    m = _re.match(r"\s*(--+=?[^\r\n]+)", text)
    if not m:
        return {}
    out = {}
    for part in text.split(m.group(1).strip()):
        if "X-Tableau-Sheet-Name" not in part:
            continue
        name = _re.search(r"X-Tableau-Sheet-Name:\s*([^\r\n]+)", part)
        halves = _re.split(r"\r?\n\r?\n", part, maxsplit=1)
        if name and len(halves) == 2:
            out[name.group(1).strip()] = halves[1].strip()
    return out


def parse_alldata(sheets: dict[str, str],
                  sheet: str = "Cohortwise POS T") -> dict:
    """Tidy CSV -> {(cohort, mob): {...}}, same shape as parse_crosstab."""
    txt = sheets.get(sheet)
    if not txt:
        raise RuntimeError(f"sheet {sheet!r} absent or empty. "
                           f"available: {sorted(sheets)}")
    rows = list(_csv.DictReader(_io.StringIO(txt)))
    # column captions carry stray spaces; normalise lookup
    def pick(r, *names):
        for n in names:
            for k in r:
                if k.strip() == n:
                    return r[k]
        return None

    cells = {}
    for r in rows:
        co = (pick(r, "Cohort") or "").strip()
        mob_raw = pick(r, "MOB")
        if not co or not mob_raw or not in_scope(co):
            continue
        try:
            mob = int(str(mob_raw).strip())
        except ValueError:
            continue
        disp = (pick(r, "Bounce % T (POS) for Cohort",
                     "Bounce  % T+ (POS) for Cohort") or "").strip()
        num = _num(pick(r, NUMERATOR))
        den = _num(pick(r, DENOMINATOR))
        cells[(co, mob)] = {
            "cohort": co, "mob": mob,
            "bounce_pct": _num(disp), "bounce_pct_display": disp,
            "partner": pick(r, "Partner Name"),
            "wt_avg_tenor": _num(pick(r, "Wt Avg Tenor")),
            "wt_avg_roi": _num(pick(r, "Wt Avg ROI")),
            "orig_amount_m": _num(pick(r, "Orig.  Amount")),
            "rem_pos_pct": _num(pick(r, "Rem. POS %")),
            "bounced_m": num,
            "base_m": den,
            "is_observed_zero": _num(disp) == 0.0,
            "measures": {NUMERATOR: num, DENOMINATOR: den},
        }
    return cells


def latest_local_alldata() -> tuple[dict[str, str], str]:
    """Offline fallback: parse the newest saved /allData body from data/.

    Lets the notebook still run when Tableau is unreachable (VPN off, PAT
    expired). Returns ({sheet: csv}, filename).
    """
    import glob
    paths = sorted(glob.glob(os.path.join(DATA, "*.multipart")))
    if not paths:
        raise RuntimeError(
            f"no cached /allData body in {DATA}. Run once while connected.")
    newest = paths[-1]
    with open(newest, "rb") as fh:
        return _split_multipart(fh.read()), os.path.basename(newest)


def get_matrices(prefer_live: bool = True) -> dict:
    """Fetch T and T+ matrices, falling back to the newest local copy.

    Returns {"t":…, "t_plus":…, "source":…, "as_of":…, "origin": "live"|"cache"}
    """
    if prefer_live:
        try:
            with Session() as s:
                fresh = s.freshness()
                sheets = fetch_alldata(s, tag="nb")
            return {"t": parse_alldata(sheets, "Cohortwise POS T"),
                    "t_plus": parse_alldata(sheets, "Cohortwise POS T+"),
                    "sheets": sheets,
                    "as_of": fresh["datasource_updated_at_utc"],
                    "retrieved": fresh["retrieved_at_utc"],
                    "origin": "live"}
        except Exception as e:                                # noqa: BLE001
            print(f"  live fetch failed ({str(e)[:120]}); using cache")
    sheets, fname = latest_local_alldata()
    return {"t": parse_alldata(sheets, "Cohortwise POS T"),
            "t_plus": parse_alldata(sheets, "Cohortwise POS T+"),
            "sheets": sheets, "as_of": f"(from cache {fname})",
            "retrieved": None, "origin": "cache"}
