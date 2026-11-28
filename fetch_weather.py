"""Download hourly ERA5 weather (Open-Meteo archive, no key) for 7 Korean regions, 1980-2024."""
import time
from pathlib import Path
import requests

REGIONS = {  # representative point per region (lat, lon)
    "capital":     (37.40, 127.00),
    "gangwon":     (37.70, 128.60),
    "chungcheong": (36.50, 127.20),
    "jeolla":      (35.00, 126.70),
    "gyeongsang":  (35.80, 128.90),
    "jeju":        (33.40, 126.50),
    "sw_offshore": (35.00, 125.80),
}
OUT = Path(__file__).parent / "data"
OUT.mkdir(exist_ok=True)
URL = "https://archive-api.open-meteo.com/v1/archive"

for name, (lat, lon) in REGIONS.items():
    f = OUT / f"{name}.csv"
    if f.exists():
        continue
    for attempt in range(5):
        r = requests.get(URL, timeout=300, params={
            "latitude": lat, "longitude": lon,
            "start_date": "1980-01-01", "end_date": "2024-12-31",
            "hourly": "shortwave_radiation,wind_speed_100m,temperature_2m",
            "wind_speed_unit": "ms", "timezone": "Asia/Seoul", "format": "csv",
            # pin ERA5: the default "best_match" combines ERA5 with ECMWF IFS (IFS from 2017 here),
            # giving a ~48% step in mountain wind speed; Open-Meteo advises ERA5-only for long records
            "models": "era5",
        })
        if r.status_code == 200:
            break
        print(name, r.status_code, r.text[:200]); time.sleep(60)
    r.raise_for_status()
    # Open-Meteo CSV has a 3-line metadata header before the data table
    f.write_text(r.text.split("\n\n", 1)[-1], encoding="utf-8")
    print("saved", name, len(r.text) // 1024, "KB")
    time.sleep(5)
