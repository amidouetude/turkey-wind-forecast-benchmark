"""
01_fetch_wind.py — Historique de la production éolienne turque et de sa
prévision officielle, mois par mois.

Service EPİAŞ : /v1/renewables/data/res-generation-and-forecast
  "production totale et estimation des centrales éoliennes (RES) suivies
   dans toute la Turquie". Champs :
     generation   production réelle (MW)
     forecast     prévision officielle (MW)
     quarter1..4  quantiles de la prévision : Q5, Q25, Q75, Q95 (MW)
                  Q5 = 5 % de chances que le réel soit en dessous, etc.
On télécharge mois par mois (requêtes plus petites, reprise facile) et on
vérifie qu'il ne manque aucune heure.

Prérequis : python 00_login.py
Sorties : data/raw/wind_<AAAA-MM>.csv (brut), data/processed/wind_hourly.csv
"""
import pandas as pd

from config import DATA_PROC, DATA_RAW, HIST_END, HIST_START, TZ
from epias import fetch, get_tgt

PATH = "/v1/renewables/data/res-generation-and-forecast"
tgt = get_tgt()

months = pd.period_range(HIST_START, HIST_END, freq="M")
for m in months:
    raw = DATA_RAW / f"wind_{m}.csv"
    if raw.exists() and m != months[-1]:     # le dernier mois est toujours retéléchargé
        continue
    start = max(m.start_time, pd.Timestamp(HIST_START)).strftime("%Y-%m-%d")
    end = min(m.end_time, pd.Timestamp(HIST_END)).strftime("%Y-%m-%d")
    df = fetch(PATH, start, end, tgt)
    df.to_csv(raw, index=False)
    print(f"{m} : {len(df)} lignes")

df = pd.concat(pd.read_csv(p) for p in sorted(DATA_RAW.glob("wind_20*.csv")))
print("\nColonnes reçues :", list(df.columns))
print("Exemple de lignes :\n", df.head(3).to_string())

# Horodatage : on garde le champ qui varie d'une ligne à l'autre ('date' ou 'time')
ts_col = "date" if df["date"].nunique() > df.get("time", df["date"]).nunique() else "time"
df["ts"] = pd.to_datetime(df[ts_col], utc=True).dt.tz_convert(TZ)
df = (df.rename(columns={"quarter1": "q05", "quarter2": "q25",
                         "quarter3": "q75", "quarter4": "q95"})
        .drop_duplicates("ts").set_index("ts").sort_index())
cols = ["generation", "forecast", "q05", "q25", "q75", "q95"]
df = df[[c for c in cols if c in df.columns]]

# Pas de temps : horaire ? quart d'heure ? -> on regarde l'écart le plus fréquent
step = df.index.to_series().diff().mode().iloc[0]
print(f"\nHorodatage utilisé : '{ts_col}' | pas de temps le plus fréquent : {step}")
full = pd.date_range(df.index.min(), df.index.max(), freq=step, tz=TZ)
print(f"Période : {df.index.min()} -> {df.index.max()} | {len(df)} pas sur {len(full)} "
      f"attendus ({len(full) - len(df)} manquants)")
print("Valeurs manquantes par colonne :\n", df.isna().sum().to_string())
df.to_csv(DATA_PROC / "wind_hourly.csv")
print("Écrit :", DATA_PROC / "wind_hourly.csv")
