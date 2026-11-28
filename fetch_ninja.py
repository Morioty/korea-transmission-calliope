"""Download hourly capacity factors from Renewables.ninja (MERRA-2), one year per request, resumable."""
import io, os, time
from pathlib import Path
import pandas as pd, requests

# anonymous access only serves the year 2019; set NINJA_TOKEN (free account) to fetch other years
TOKEN = os.environ.get("NINJA_TOKEN")
YEARS = [int(y) for y in os.environ["NINJA_YEARS"].split(",")] if "NINJA_YEARS" in os.environ \
    else (range(2004, 2025) if TOKEN else [2019])
HEADERS = {"Authorization": f"Token {TOKEN}"} if TOKEN else {}
SITES = {  # name: (tech, lat, lon, extra params)
    "pv_jeolla":     ("pv",   35.00, 126.70, {"system_loss": 0.1, "tracking": 0, "tilt": 30, "azim": 180}),
    "pv_gyeongsang": ("pv",   35.80, 128.90, {"system_loss": 0.1, "tracking": 0, "tilt": 30, "azim": 180}),
    "wind_gangwon":  ("wind", 37.70, 128.60, {"height": 100, "turbine": "Vestas V90 2000"}),
    "wind_offshore": ("wind", 35.00, 125.80, {"height": 120, "turbine": "Vestas V164 8000"}),
}
OUT = Path(__file__).parent / "data" / "ninja"
OUT.mkdir(parents=True, exist_ok=True)

for name, (tech, lat, lon, extra) in SITES.items():
    for y in YEARS:
        f = OUT / f"{name}_{y}.csv"
        if f.exists():
            continue
        params = {"lat": lat, "lon": lon, "date_from": f"{y}-01-01", "date_to": f"{y}-12-31",
                  "dataset": "merra2", "capacity": 1, "format": "csv", **extra}
        wait = 60
        while True:
            r = requests.get(f"https://www.renewables.ninja/api/data/{tech}", params=params, headers=HEADERS, timeout=120)
            if r.status_code == 400:
                raise SystemExit(f"{name} {y}: {r.text[:200]}")  # bad request: retrying won't help
            if r.status_code == 200:
                break
            print(name, y, r.status_code, r.text[:150], f"-> waiting {wait}s", flush=True)
            time.sleep(wait); wait = min(wait * 2, 1800)
        df = pd.read_csv(io.StringIO(r.text), comment="#")
        assert len(df) >= 8760 and df["electricity"].between(0, 1.0001).all(), (name, y)
        df[["time", "electricity"]].to_csv(f, index=False)
        print("saved", name, y, f"mean CF={df['electricity'].mean():.3f}", flush=True)
        time.sleep(8)
