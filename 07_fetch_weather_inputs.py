"""
07_fetch_weather_inputs.py — Phase 3 : vent à 100 m dans les 10 provinces
éoliennes, de deux sources :

  nwp       : PRÉVISION faite ~2 jours avant (Open-Meteo Previous Runs,
              ECMWF IFS 0,25°, variable *_previous_day2). Connue avant la
              décision de 11 h la veille -> utilisation LÉGITIME.
  era5_LEAK : RÉANALYSE ERA5 = météo réellement observée. Inconnue au moment
              de la décision -> FUITE. Utilisée seulement pour mesurer combien
              une fuite météo embellirait les résultats.

Contrôle : corrélation horaire entre le vent moyen des 10 sites et la
production éolienne mesurée (attendu : ERA5 > prévision J-2, puisque ERA5
"connaît" la vraie météo).

Sorties (une colonne par site, en m/s) :
  data/raw/wind100m_nwp.csv, data/raw/wind100m_era5_LEAK.csv
"""
import time

import pandas as pd
import requests

from config import (COV_START, DATA_PROC, DATA_RAW, EVAL_END, NWP_MODEL, NWP_VAR,
                    SITES, TZ)

SOURCES = {
    "nwp": ("https://previous-runs-api.open-meteo.com/v1/forecast",
            {"models": NWP_MODEL, "hourly": NWP_VAR}, NWP_VAR),
    "era5_LEAK": ("https://archive-api.open-meteo.com/v1/archive",
                  {"models": "era5", "hourly": "wind_speed_100m"}, "wind_speed_100m"),
}
names = [s[0] for s in SITES]
# Découpage en trimestres : requêtes plus légères
chunks = pd.period_range(COV_START, EVAL_END, freq="Q")

for src, (url, extra, var) in SOURCES.items():
    frames = []
    for q in chunks:
        start = max(q.start_time, pd.Timestamp(COV_START)).strftime("%Y-%m-%d")
        end = min(q.end_time, pd.Timestamp(EVAL_END)).strftime("%Y-%m-%d")
        params = {"latitude": ",".join(str(s[1]) for s in SITES),
                  "longitude": ",".join(str(s[2]) for s in SITES),
                  "start_date": start, "end_date": end, "timezone": TZ,
                  "wind_speed_unit": "ms", **extra}
        r = requests.get(url, params=params, timeout=180)
        r.raise_for_status()
        js = r.json()
        js = [js] if isinstance(js, dict) else js
        cols = {n: loc["hourly"][var] for n, loc in zip(names, js)}
        df = pd.DataFrame(cols, index=pd.to_datetime(js[0]["hourly"]["time"]))
        frames.append(df)
        print(f"[{src}] {start} -> {end}: {len(df)} hours")
        time.sleep(1)
    w = pd.concat(frames)
    w.index = w.index.tz_localize(TZ)
    w.index.name = "ts"
    w.to_csv(DATA_RAW / f"wind100m_{src}.csv")
    print(f"[{src}] saved {len(w)} hours, missing values per site: "
          f"{w.isna().sum().to_dict()}")

# --- Contrôle : météo vs production mesurée --------------------------------------
gen = pd.read_csv(DATA_PROC / "wind_hourly.csv", index_col=0)
gen.index = pd.to_datetime(gen.index, utc=True).tz_convert(TZ)
gen = gen["generation"].resample("1h").mean()
print("\nHourly correlation between 10-site mean wind speed and measured wind generation:")
for src in SOURCES:
    w = pd.read_csv(DATA_RAW / f"wind100m_{src}.csv", index_col=0)
    w.index = pd.to_datetime(w.index, utc=True).tz_convert(TZ)
    m = pd.concat([w.mean(axis=1).rename("wind"), gen.rename("gen")], axis=1).dropna()
    print(f"  {src:10s}: r = {m['wind'].corr(m['gen']):.3f}  ({len(m)} hours, "
          f"mean wind {m['wind'].mean():.1f} m/s)")
