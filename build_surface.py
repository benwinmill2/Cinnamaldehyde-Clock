#!/usr/bin/env python3
"""Build the interactive cinnamaldehyde clock-reaction surface from a spreadsheet.

Usage:
    python build_surface.py                          # reads clock_reaction_data.xlsx, writes index.html
    python build_surface.py my_data.xlsx -o out.html
    python build_surface.py data.csv --window 30 120 --no-open

The spreadsheet needs columns NaOH_mL, Acetone_mL and Time_s (one row per run).
Optional columns: Series, Cinnamaldehyde_mL, Exclude. See README.md.
"""
import argparse, datetime, json, math, sys, webbrowser
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.optimize import least_squares

HERE = Path(__file__).resolve().parent

# ---- settings you may edit ---------------------------------------------------
CINN_ML = 0.5              # cinnamaldehyde volume the model assumes (mL)
TOTAL_ML = 10.0            # total reaction volume (mL)
WINDOW = (30, 120)         # default target time window (s); also editable in the page
SUPPORT_RADIUS = (0.6, 0.12)  # a surface point counts as "near data" if a measured
                              # condition is within this many mL (NaOH, acetone)
MIN_CONDITIONS = 8         # fewest distinct (NaOH, acetone) conditions needed to fit
# -------------------------------------------------------------------------------

BOUNDS = ([0, 0, 1e-3, -3, 0.3], [10, 4, 2, 3, 6])
NAMES = ["A", "p", "k", "q", "m"]


def norm(c):
    return "".join(ch for ch in str(c).lower() if ch.isalnum())


def find(df, *keys):
    for c in df.columns:
        if any(norm(c).startswith(k) for k in keys):
            return c
    return None


def load(path):
    """Return (rows, warnings). Each row: dict(x, a, t, s, line)."""
    if not path.exists():
        sys.exit(f"File not found: {path}")
    if path.suffix.lower() in (".csv", ".txt"):
        df = pd.read_csv(path)
    else:
        xl = pd.ExcelFile(path)
        df = xl.parse("Data" if "Data" in xl.sheet_names else xl.sheet_names[0])
    cx, ca, ct = find(df, "naoh", "hydroxide"), find(df, "acetone"), find(df, "time")
    cs, cc, ce = find(df, "series", "curve", "label"), find(df, "cinn"), find(df, "exclude", "skip")
    if None in (cx, ca, ct):
        sys.exit("Could not find the required columns NaOH_mL, Acetone_mL and Time_s.\n"
                 f"Columns found: {list(df.columns)}")
    rows, warns = [], []
    for idx, r in df.iterrows():
        line = idx + 2  # spreadsheet row number (row 1 is the header)
        raw = [r[cx], r[ca], r[ct]]
        if all(pd.isna(v) for v in raw):
            continue
        if ce is not None and not pd.isna(r[ce]) and str(r[ce]).strip():
            continue
        try:
            x, a, t = (float(v) for v in raw)
        except (TypeError, ValueError):
            warns.append(f"row {line}: non-numeric value, skipped")
            continue
        if not all(math.isfinite(v) and v > 0 for v in (x, a, t)):
            warns.append(f"row {line}: NaOH, acetone and time must all be positive numbers, skipped")
            continue
        if cc is not None and not pd.isna(r[cc]):
            try:
                if abs(float(r[cc]) - CINN_ML) > 1e-9:
                    warns.append(f"row {line}: cinnamaldehyde is {r[cc]} mL, model assumes {CINN_ML} mL, skipped")
                    continue
            except (TypeError, ValueError):
                warns.append(f"row {line}: cinnamaldehyde value not numeric, skipped")
                continue
        if x + a + CINN_ML > TOTAL_ML:
            warns.append(f"row {line}: volumes exceed {TOTAL_ML} mL total, skipped")
            continue
        s = str(r[cs]).strip() if cs is not None and not pd.isna(r[cs]) and str(r[cs]).strip() else "Unlabelled"
        rows.append(dict(x=x, a=a, t=t, s=s, line=line))
    return rows, warns


def conditions(rows):
    """Average replicate runs that share the same NaOH and acetone volumes."""
    g = {}
    for r in rows:
        g.setdefault((round(r["x"], 6), round(r["a"], 6)), []).append(r)
    return [dict(x=k[0], a=k[1], t=float(np.mean([r["t"] for r in v])), n=len(v), s=v[0]["s"])
            for k, v in sorted(g.items())]


def model(P, x, a):
    A, p, k, q, m = P
    return A - p * np.log(x) + np.log1p((k * (x / 3.6) ** q / a) ** m)


def fit(x, a, lt):
    best = None
    for q0 in (0, 1, -1):
        for m0 in (1, 2):
            r = least_squares(lambda P: model(P, x, a) - lt, [np.log(100), 1, 0.1, q0, m0],
                              loss="soft_l1", f_scale=0.1, bounds=BOUNDS)
            if best is None or r.cost < best.cost:
                best = r
    return best.x


def pct(rmse):
    return 100 * (math.exp(rmse) - 1)


def cross_validate(C, x, a, lt):
    series = sorted({c["s"] for c in C})
    sv = np.array([c["s"] for c in C])
    out = []
    if len(series) >= 3:
        label = "Held-out error when each series is predicted from the others:"
        for s in series:
            tr, te = sv != s, sv == s
            if tr.sum() < MIN_CONDITIONS:
                continue
            P = fit(x[tr], a[tr], lt[tr])
            e = model(P, x[te], a[te]) - lt[te]
            out.append(dict(name=s, pct=pct(float(np.sqrt(np.mean(e ** 2)))), n=int(te.sum())))
    elif len(C) >= 15:
        label = "Five-fold cross-validation error:"
        folds = np.random.default_rng(0).permutation(len(C)) % 5
        errs = []
        for f in range(5):
            tr, te = folds != f, folds == f
            P = fit(x[tr], a[tr], lt[tr])
            errs += list(model(P, x[te], a[te]) - lt[te])
        out.append(dict(name="All conditions", pct=pct(float(np.sqrt(np.mean(np.square(errs))))), n=len(C)))
    else:
        label = "Too few conditions for cross-validation yet."
    return label, out


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("data", nargs="?", default=str(HERE / "clock_reaction_data.xlsx"))
    ap.add_argument("-o", "--output", default=str(HERE / "index.html"))
    ap.add_argument("--window", nargs=2, type=float, default=WINDOW, metavar=("LO", "HI"))
    ap.add_argument("--no-open", action="store_true", help="do not open the result in a browser")
    args = ap.parse_args()
    lo, hi = args.window
    if not 0 <= lo < hi:
        sys.exit("--window needs LO < HI, both in seconds")
    path = Path(args.data)

    rows, warns = load(path)
    C = conditions(rows)
    for w in warns:
        print("WARNING:", w)
    if len(C) < MIN_CONDITIONS:
        sys.exit(f"Need at least {MIN_CONDITIONS} distinct (NaOH, acetone) conditions; found {len(C)}.")
    x, a, t = (np.array([c[k] for c in C]) for k in "xat")
    if len(set(x)) < 3 or len(set(a)) < 3:
        sys.exit("Need at least 3 different NaOH volumes and 3 different acetone volumes to fit the surface.")
    lt = np.log(t)

    P = fit(x, a, lt)
    for n, v, l, u in zip(NAMES, P, *BOUNDS):
        if v - l < 0.01 * (u - l) or u - v < 0.01 * (u - l):
            print(f"WARNING: fitted parameter {n} = {v:.4g} sits at its allowed limit; "
                  "the model form may not suit this data.")
    rmse = float(np.sqrt(np.mean((model(P, x, a) - lt) ** 2)))
    cv_label, cv = cross_validate(C, x, a, lt)

    cfg = dict(
        P=dict(zip(NAMES, map(float, P))),
        pts=[dict(x=c["x"], a=c["a"], t=round(c["t"], 2), n=c["n"], s=c["s"]) for c in C],
        win=[int(lo) if lo == int(lo) else lo, int(hi) if hi == int(hi) else hi],
        xr=[max(0.25, math.floor((x.min() - 0.75) * 4) / 4), min(9.0, math.ceil((x.max() + 0.75) * 4) / 4)],
        yr=[max(0.01, math.floor(a.min() * 0.5 / 0.005) * 0.005), min(9.0, math.ceil((a.max() + 0.15) / 0.05) * 0.05)],
        zclip=max(150, math.ceil(1.35 * t.max() / 50) * 50),
        cmin=math.floor(0.8 * t.min() / 10) * 10,
        cmax=math.ceil(t.max() / 10) * 10,
        rad=list(SUPPORT_RADIUS),
        **{"def": [round(float(np.median(x)), 1), max(0.05, round(float(np.median(a)) / 0.05) * 0.05)]},
        source=path.name,
        made=datetime.date.today().isoformat(),
        stats=dict(runs=len(rows), conds=len(C), nseries=len({c["s"] for c in C}),
                   rmse_pct=pct(rmse), cv_label=cv_label, cv=cv),
    )
    cfg["yr"] = [round(v, 4) for v in cfg["yr"]]
    html = (HERE / "template.html").read_text(encoding="utf-8")
    html = html.replace("__CONFIG__", json.dumps(cfg).replace("</", "<\\/"))
    out = Path(args.output)
    out.write_text(html, encoding="utf-8")

    print(f"\nRead {len(rows)} runs -> {len(C)} distinct conditions from {path.name}")
    print("Fit: " + ", ".join(f"{n}={v:.4g}" for n, v in zip(NAMES, P)) + f"   (typical error +/-{pct(rmse):.0f}%)")
    print(cv_label)
    for r in cv:
        print(f"   {r['name']}: +/-{r['pct']:.0f}% ({r['n']} conditions)")
    print(f"Wrote {out}")
    if not args.no_open:
        webbrowser.open(out.resolve().as_uri())


if __name__ == "__main__":
    main()
