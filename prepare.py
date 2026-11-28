"""Build hourly inputs (UTC).
- Renewables.ninja (MERRA-2) capacity factors 2019-2024  -> data/inputs_ninja.csv
- ERA5 (1980-2024) converted to capacity factors and bias-corrected to Renewables.ninja over the
  overlap years, extending the record to 45 years       -> data/inputs_era5.csv
- Temperature-driven demand for both."""
from pathlib import Path
import numpy as np, pandas as pd

D = Path(__file__).parent / "data"
TECHS = ["pv", "wind_onshore", "wind_offshore"]

def ninja(name):
    fs = sorted((D / "ninja").glob(f"{name}_*.csv"))
    s = pd.concat(pd.read_csv(f, index_col=0, parse_dates=True)["electricity"] for f in fs)
    s.index = s.index.tz_localize(None)
    return s[~s.index.duplicated()]

def era5(name):
    df = pd.read_csv(D / f"{name}.csv", index_col=0, parse_dates=True)
    df.index = df.index - pd.Timedelta(hours=9)  # KST -> UTC to match ninja
    df.columns = ["ghi", "ws100", "t2m"]
    return df

def pv_cf(w):  # horizontal-plane PV with temperature derating; mean is corrected to ninja later
    tcell = w["t2m"] + 0.03 * w["ghi"]
    return (w["ghi"] / 1000 * (1 - 0.004 * (tcell - 25)) * 0.9).clip(0, 1)

def wind_cf(w):  # generic power curve: cut-in 3, rated 12, cut-out 25 m/s
    v = w["ws100"]
    cf = ((v**3 - 27) / (12**3 - 27)).clip(0, 1)
    return cf.where((v >= 3) & (v <= 25), 0.0)

def demand(idx):
    # shortcut: synthetic demand (heating/cooling degree model, 2050 mean 100 GW incl. electrification);
    # replace with KPX/EPSIS hourly demand when available.
    t = era5("capital")["t2m"].reindex(idx).interpolate().bfill()
    kst = idx + pd.Timedelta(hours=9)
    daily = 1 + 0.15 * np.sin((kst.hour - 8) / 24 * 2 * np.pi)
    weekend = np.where(kst.dayofweek >= 5, 0.9, 1.0)
    d = (1 + 0.012 * np.maximum(0, 15 - t) + 0.025 * np.maximum(0, t - 22)) * daily * weekend
    return d / d.mean() * 100

if __name__ == "__main__":
    SITES = {  # tech: [(ninja site, ERA5 region, CF function)]
        "pv": [("pv_jeolla", "jeolla", pv_cf), ("pv_gyeongsang", "gyeongsang", pv_cf)],
        "wind_onshore": [("wind_gangwon", "gangwon", wind_cf)],
        "wind_offshore": [("wind_offshore", "sw_offshore", wind_cf)],
    }
    er, nj, report = pd.DataFrame(), pd.DataFrame(), []
    for tech, sites in SITES.items():
        parts = []
        for site, region, fn in sites:
            e = fn(era5(region))
            if list((D / "ninja").glob(f"{site}_*.csv")):
                n = ninja(site)
                ov = n.index.intersection(e.index)
                scale = n[ov].mean() / e[ov].mean()
                r_d = n[ov].resample("D").mean().corr(e[ov].resample("D").mean())
                report.append(f"{site}: ninja CF={n.mean():.3f} ({ov.year.min()}-{ov.year.max()}), "
                              f"ERA5 scale={scale:.2f}, daily r={r_d:.2f}")
                nj[site] = n
            else:
                scale = 1.0  # shortcut: no ninja data yet for this site -> uncorrected ERA5; rerun after fetch
                report.append(f"{site}: NO ninja data, ERA5 uncorrected")
            parts.append((e * scale).clip(0, 1))
        er[tech] = sum(parts) / len(parts)
    er = er.dropna()
    full = er.groupby(er.index.year).size().loc[lambda s: s >= 8760].index  # drop partial years from the UTC shift
    er = er[er.index.year.isin(full)]
    er["demand_gw"] = demand(er.index)
    er.to_csv(D / "inputs_era5.csv")
    print(f"ERA5 hours={len(er)} ({er.index.year.min()}-{er.index.year.max()}), mean CF: "
          + ", ".join(f"{c}={er[c].mean():.3f}" for c in TECHS))
    print("\n".join(report))
