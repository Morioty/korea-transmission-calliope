"""How robust is the headline "10 GW cap vs cost-optimal line" result?
(1) one-at-a-time sensitivity on key assumptions, (2) bracketing weather years,
(3) hourly profile of the cost-optimal case (battery + line).  ~24 Calliope runs."""
import pandas as pd
import matplotlib; matplotlib.use("Agg")
import matplotlib.pyplot as plt
from prepare import era5, pv_cf, wind_cf
from transmission import build_timeseries, run, SHARE, ROOT, YEAR

CAP = 10  # GW, the constrained case of the headline comparison
gas = lambda p: {"techs.gas.cost_flow_out": {"data": p, "index": "monetary", "dims": "costs"}}
SENSITIVITY = [  # (parameter, value label, overrides, demand share)
    ("Gas price (EUR/MWh)", "100", gas(0.10), SHARE), ("Gas price (EUR/MWh)", "200", gas(0.20), SHARE),
    ("Honam PV limit (GW)", "100", {"nodes.honam.techs.pv.flow_cap_max": 100}, SHARE),
    ("Honam PV limit (GW)", "400", {"nodes.honam.techs.pv.flow_cap_max": 400}, SHARE),
    ("Capital PV limit (GW)", "15", {"nodes.capital.techs.pv.flow_cap_max": 15}, SHARE),
    ("Capital PV limit (GW)", "60", {"nodes.capital.techs.pv.flow_cap_max": 60}, SHARE),
    ("Capital demand share", "30%", {}, {"capital": 0.30, "honam": 0.10}),
    ("Capital demand share", "50%", {}, {"capital": 0.50, "honam": 0.10}),
]
OUT, FIG = ROOT / "results", ROOT / "figures"

def bracketing_years():
    """Weakest/strongest offshore-wind year and dullest/sunniest PV year in ERA5 1980-2024."""
    w = wind_cf(era5("sw_offshore")); p = pv_cf(era5("jeolla"))
    w, p = w.groupby(w.index.year).mean().loc[1980:2024], p.groupby(p.index.year).mean().loc[1980:2024]
    picks = {"lowest wind": w.idxmin(), "highest wind": w.idxmax(), "lowest sun": p.idxmin(), "highest sun": p.idxmax()}
    return {k: v for k, v in picks.items() if v != YEAR}

def pair(group, label, year=YEAR, ov=None, share=SHARE, keep=False):
    build_timeseries(year, share)
    opt = run(None, ov, keep_model=keep)
    opt, m = opt if keep else (opt, None)
    cap = run(CAP, ov)
    row = {"group": group, "label": label, "year": year,
           "line_opt_GW": opt["line_built_GW"], "cost_opt": opt["cost_EUR_per_MWh"], "cost_cap": cap["cost_EUR_per_MWh"],
           "cost_increase_pct": 100 * (cap["cost_EUR_per_MWh"] / opt["cost_EUR_per_MWh"] - 1),
           "gas_opt_pct": opt["gas_share_pct"], "gas_cap_pct": cap["gas_share_pct"],
           "pv_honam_opt_GW": opt["pv_honam_GW"], "unmet_cap_GWh": cap["unmet_GWh"]}
    print({k: round(v, 1) if isinstance(v, float) else v for k, v in row.items()}, flush=True)
    return row, m

def hourly_profile(m):
    r = m.results
    get = lambda var, tech, node: getattr(r, var).sel(techs=tech, nodes=node).sum("carriers").to_series()
    kst = lambda s: s.groupby((s.index + pd.Timedelta(hours=9)).hour).mean()
    return pd.DataFrame({"Honam PV": kst(get("flow_out", "pv", "honam")),
                         "Line to capital": kst(get("flow_out", "honam_capital_line", "capital")),
                         "Honam battery charge": kst(get("flow_in", "battery", "honam")),
                         "Honam battery discharge": kst(get("flow_out", "battery", "honam"))})

if __name__ == "__main__":
    rows = []
    def save():
        pd.DataFrame(rows).to_csv(OUT / "robustness.csv", index=False)

    base, m = pair("base", f"base ({YEAR})", keep=True); rows.append(base); save()
    prof = hourly_profile(m); prof.round(2).to_csv(OUT / "hourly_profile_optimal_2019.csv")
    for param, val, ov, share in SENSITIVITY:
        rows.append(pair("sensitivity", f"{param}: {val}", ov=ov, share=share)[0]); save()
    for why, y in bracketing_years().items():
        rows.append(pair("weather year", f"{y} ({why})", year=y)[0]); save()
    df = pd.DataFrame(rows)
    assert len(df) == 1 + len(SENSITIVITY) + len(bracketing_years())
    plot(df, prof)

def plot(df, prof):
    base = df[df["group"] == "base"].iloc[0]
    # figure 1: hourly mechanism
    ax = prof.plot(figsize=(8, 3.8), lw=2, color=["#f2b134", "#4a6fa5", "#9bbb59", "#c0504d"])
    ax.set(xlabel="hour of day (KST)", ylabel="GW (2019 mean)", title="Cost-optimal case: Honam battery shifts solar into the night")
    ax.spines[["top", "right"]].set_visible(False); ax.legend(frameon=False, fontsize=8)
    plt.tight_layout(); plt.savefig(FIG / "hourly_profile.png", dpi=150); plt.close()

    # figure 2: robustness of the headline number
    d = df.iloc[::-1]
    color = d["group"].map({"base": "#333333", "sensitivity": "#4a6fa5", "weather year": "#9bbb59"})
    fig, ax = plt.subplots(figsize=(8, 5.5))
    ax.barh(d["label"], d["cost_increase_pct"], color=color)
    ax.axvline(base["cost_increase_pct"], color="#333333", ls="--", lw=1)
    ax.set(xlabel=f"System cost increase: {CAP} GW line cap vs cost-optimal line (%)",
           title="Robustness of the headline result\n(blue: assumptions, green: weather years)")
    ax.spines[["top", "right"]].set_visible(False)
    plt.tight_layout(); plt.savefig(FIG / "robustness.png", dpi=150)
