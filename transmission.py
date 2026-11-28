"""How does the Honam -> Capital transmission limit change Korea's power system?
Step 1 builds hourly inputs, step 2 runs Calliope once per line limit, step 3 draws the results."""
from pathlib import Path
import pandas as pd
import matplotlib; matplotlib.use("Agg")
import matplotlib.pyplot as plt
from prepare import era5, ninja, pv_cf, wind_cf, demand

ROOT = Path(__file__).parent
M = ROOT / "korea_2node"
YEAR = 2019                              # the year we have Renewables.ninja data for
LINE_LIMITS = [0, 5, 10, 20, None]       # GW; None = model chooses the size
SHARE = {"capital": 0.40, "honam": 0.10}  # shortcut: rough shares of national demand; use KPX regional data later

# ---- Step 1: inputs ----------------------------------------------------------------------
def build_timeseries(year=YEAR, share=SHARE):
    pv_h, pv_c = pv_cf(era5("jeolla")), pv_cf(era5("capital"))
    w = wind_cf(era5("sw_offshore"))
    hours = pv_h.index[pv_h.index.year == year]
    # make ERA5 match Renewables.ninja on average (the "scale"); keep ERA5's hour-to-hour shape
    nj = ninja("pv_jeolla")
    scale = nj.mean() / pv_h[nj.index].mean()
    # shortcut: scales come from 2019 only and are applied to every year; fetch more ninja years to refine
    if list((ROOT / "data" / "ninja").glob("wind_offshore_*.csv")):
        njw = ninja("wind_offshore")
        w_scale = njw.mean() / w[njw.index].mean()
    else:
        w_scale = 1.0  # shortcut: no ninja offshore data yet -> uncorrected ERA5
    nat = demand(hours)                           # national demand, mean 100 GW
    ts = pd.DataFrame({
        ("honam", "pv", "source_use_max"): (pv_h[hours] * scale).clip(0, 1),
        ("capital", "pv", "source_use_max"): (pv_c[hours] * scale).clip(0, 1),
        ("honam", "wind_offshore", "source_use_max"): (w[hours] * w_scale).clip(0, 1),
        ("honam", "demand_power", "sink_use_equals"): nat * share["honam"],
        ("capital", "demand_power", "sink_use_equals"): nat * share["capital"],
    })
    ts.index.name = "timesteps"
    ts.columns.names = ["nodes", "techs", "inputs"]
    ts.to_csv(M / "timeseries.csv")
    print(f"PV scale to ninja = {scale:.2f}, offshore wind scale = {w_scale:.2f}; mean CF honam PV {ts.iloc[:, 0].mean():.3f}, "
          f"capital PV {ts.iloc[:, 1].mean():.3f}, offshore wind {ts.iloc[:, 2].mean():.3f}")

# ---- Step 2: one Calliope run per line limit ---------------------------------------------
def run(limit, overrides=None, keep_model=False):
    import calliope
    calliope.set_log_verbosity("WARNING", include_solver_output=False)
    ov = dict(overrides or {})
    if limit is not None:
        ov["techs.honam_capital_line.flow_cap_max"] = limit
    m = calliope.read_yaml(M / "model.yaml", override_dict=ov)
    m.build(); m.solve()
    r, i = m.results, m.inputs

    cap = r.flow_cap.sum("carriers").to_series()            # GW, indexed by (node, tech)
    out = r.flow_out.sum(["carriers", "timesteps"]).to_series()  # GWh per year
    avail = (i.source_use_max * r.flow_cap.sum("carriers")).sum("timesteps").to_series()
    re = [(n, t) for n, t in avail.dropna().index if t in ("pv", "wind_offshore")]
    curtailed = sum(avail[k] - out.get(k, 0) for k in re)  # renewable energy thrown away
    total_demand = float(i.sink_use_equals.sum())
    row = {
        "line_limit_GW": "optimal" if limit is None else limit,
        "line_built_GW": cap.xs("honam_capital_line", level="techs").max(),
        "cost_EUR_per_MWh": float(r.cost.sum()) * 1e6 / (total_demand * 1e3),
        "pv_honam_GW": cap.get(("honam", "pv"), 0), "pv_capital_GW": cap.get(("capital", "pv"), 0),
        "wind_honam_GW": cap.get(("honam", "wind_offshore"), 0),
        "gas_capital_GW": cap.get(("capital", "gas"), 0), "gas_honam_GW": cap.get(("honam", "gas"), 0),
        "battery_capital_GWh": float(r.storage_cap.sel(nodes="capital", techs="battery")),
        "battery_honam_GWh": float(r.storage_cap.sel(nodes="honam", techs="battery")),
        "gas_share_pct": 100 * (out.get(("capital", "gas"), 0) + out.get(("honam", "gas"), 0)) / total_demand,
        "curtailed_pct": 100 * curtailed / sum(avail[k] for k in re),
        "unmet_GWh": float(r.unmet_demand.sum()) if "unmet_demand" in r else 0.0,
    }
    return (row, m) if keep_model else row

# ---- Step 3: figure ----------------------------------------------------------------------
def plot(df):
    x = df["line_limit_GW"].astype(str)
    fig, ax = plt.subplots(1, 3, figsize=(12, 3.6))
    ax[0].bar(x, df["cost_EUR_per_MWh"], color="#4a6fa5"); ax[0].set(title="System cost", ylabel="EUR/MWh")
    ax[1].bar(x, df["gas_share_pct"], color="#c0504d"); ax[1].set(title="Gas share of demand", ylabel="%")
    ax[2].bar(x, df["curtailed_pct"], color="#9bbb59"); ax[2].set(title="Renewables curtailed", ylabel="%")
    for a in ax:
        a.set_xlabel("Honam-Capital line limit (GW)")
        a.spines[["top", "right"]].set_visible(False)
    fig.tight_layout(); fig.savefig(ROOT / "figures" / "transmission.png", dpi=150)

if __name__ == "__main__":
    build_timeseries()
    rows = []
    for lim in LINE_LIMITS:
        rows.append(run(lim)); print({k: round(v, 2) if isinstance(v, float) else v for k, v in rows[-1].items()}, flush=True)
    df = pd.DataFrame(rows)
    assert (df["line_built_GW"] <= pd.to_numeric(df["line_limit_GW"], errors="coerce").fillna(1e9) + 1e-6).all()
    (ROOT / "results").mkdir(exist_ok=True); (ROOT / "figures").mkdir(exist_ok=True)
    df.to_csv(ROOT / "results" / "transmission_2019.csv", index=False)
    plot(df)
