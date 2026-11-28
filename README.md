# Honam → Seoul transmission bottleneck: a two-node Calliope model of Korea

**Question.** Korea's best solar and offshore-wind resources are in the south-west (Honam), while
most demand is in the Seoul capital region, where land for solar is scarce. How do limits on the
Honam–Capital transmission line change system cost, gas use and renewable curtailment?

This is a deliberately small, stylised learning project built with
[Calliope](https://github.com/calliope-project/calliope) 0.7 and
[Renewables.ninja](https://www.renewables.ninja). It is not a forecast of the Korean grid.

![results](figures/transmission.png)

## Results (2019 weather year, hourly)

| Line limit (GW) | 0 | 5 | 10 | 20 | cost-optimal |
|---|---|---|---|---|---|
| Line built (GW) | 0 | 5 | 10 | 20 | **40.2** |
| System cost (EUR/MWh) | 127 | 119 | 112 | 98 | **83** |
| Gas share of demand | 71% | 63% | 54% | 36% | **14%** |
| Renewables curtailed | 19% | 20% | 21% | 22% | **15%** |
| Honam PV / offshore wind (GW) | 62 / 7 | 93 / 10 | 127 / 13 | 191 / 18 | 200 / 47 |
| Honam battery (GWh) | 107 | 167 | 232 | 357 | 459 |
| Capital gas capacity (GW) | 50 | 45 | 41 | 35 | 29 |

Full output: [`results/transmission_2019.csv`](results/transmission_2019.csv).

**What the model says (within its assumptions)**
- The cost-optimal line (~40 GW) roughly equals the capital region's mean demand (40 GW).
- Capping the line at 10 GW instead raises system cost by ~35% and the gas share from 14% to 54%.
- A tighter line does not mainly show up as more curtailment (~20% throughout); the model instead
  builds fewer renewables in Honam and burns more gas in the capital region.
- Storage is built on the *sending* side: Honam batteries store midday solar so the line can run
  through the night. Transmission and storage act as complements here.

## Model
`korea_2node/model.yaml`, `korea_2node/costs.csv`

| Node | Technologies |
|---|---|
| Honam | PV (≤200 GW), offshore wind (≤100 GW), gas, 4 h battery, demand (10% of national) |
| Capital | PV (≤30 GW, land-limited), gas, 4 h battery, demand (40% of national) |
| Link | Honam–Capital line, 3% losses, EUR 800/kW |

Greenfield, single-year, perfect-foresight cost minimisation; 7% interest; gas at EUR 0.15/kWh
(fuel + carbon) acts as expensive backup; unmet demand allowed at EUR 10,000/MWh.

## Data
- **Weather**: ERA5 via the [Open-Meteo](https://open-meteo.com) archive API, pinned to `models=era5`.
- **Calibration**: ERA5 capacity factors are scaled so their 2019 mean matches Renewables.ninja
  (MERRA-2). Daily correlation with Renewables.ninja in 2019:

  | Site | ninja CF | scale | daily r |
  |---|---|---|---|
  | South-west offshore wind | 0.285 | 1.00 | 0.97 |
  | Jeolla PV | 0.173 | 1.13 | 0.81 |
  | Gyeongsang PV | 0.178 | 1.17 | 0.82 |
  | Gangwon onshore wind (not used) | 0.266 | 3.78 | 0.86 |

- **Demand**: synthetic, from Seoul temperature (heating/cooling degree model, daily and weekend
  profile), national mean 100 GW, split 40% capital / 10% Honam.

**Data pitfall found along the way.** Open-Meteo's default `best_match` combines ERA5 with ECMWF IFS
(9 km) — documented, but easy to miss. At the Korean sites used here it returns ERA5 up to
2016-12-31 and IFS from 2017-01-01 (identical hour by hour), creating a ~48% step change in Gangwon
100 m wind speed (4.06 vs 6.03 m/s over the same 2017–2024 years). Following Open-Meteo's own advice
for multi-decade work, the data here is pinned to `models=era5`. The step is a consistency problem,
not an IFS error: for 2019, IFS (CF 0.207) is closer to Renewables.ninja (0.266) than ERA5 (0.070),
because ERA5 strongly underestimates mountain wind — which is why onshore wind is left out of this
two-node model.

## Limitations
- Demand shape and regional shares are assumptions, not KPX/EPSIS data; the needed line size scales
  directly with them.
- One weather year (2019); results will differ in other years.
- Two nodes, one site per node; no nuclear, no other regions, no existing plants or lines (greenfield).
- Transmission is a simple transport model (no AC power flow, no N-1 security).
- Cost assumptions are rough 2050 values without a sensitivity analysis; the gas price drives much of
  the result.
- Calibration is a single-year mean scaling only.
- No emissions constraint; no validation against observed curtailment.

Natural next steps: more weather years, KPX regional demand, a third node (east-coast nuclear),
cost sensitivities, and Calliope's SPORES mode to explore near-optimal alternatives.

## Reproduce
```bash
conda env create -f environment.yml          # Calliope 0.7.0, Pyomo 6.10, CBC
python fetch_weather.py                      # ERA5 for 7 regions, 1980-2024 (~85 MB)
NINJA_TOKEN=<token> NINJA_YEARS=2019 python fetch_ninja.py   # Renewables.ninja, free account
python prepare.py                            # prints the calibration table above
python transmission.py                       # 5 Calliope runs (~15 min with CBC) + figure
```
Note: Calliope 0.7.0's HiGHS interface fails with Pyomo ≥ 6.10
(`'parameter_dict' object has no attribute 'mutable'`), so the CBC solver is used.

## Licence and data credits
Code: MIT. ERA5: Copernicus Climate Change Service (via Open-Meteo, CC BY 4.0).
Renewables.ninja data: CC BY-NC 4.0 (Pfenninger & Staffell, 2016; Staffell & Pfenninger, 2016);
not redistributed here.
