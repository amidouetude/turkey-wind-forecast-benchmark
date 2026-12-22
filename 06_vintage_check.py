"""
06_vintage_check.py — EPİAŞ révise-t-elle sa prévision éolienne APRÈS l'avoir publiée ?

Principe : chaque "photo" (03_snapshot_forecast.py) contient la prévision telle
qu'elle était à l'heure du téléchargement. On retélécharge AUJOURD'HUI la même
période (version archivée) et on compare, heure cible par heure cible.
  - aucune différence  -> la prévision est figée une fois publiée : l'historique
                          est bien ce qui était disponible la veille ;
  - des différences    -> EPİAŞ la révise ; l'historique avantagerait
                          injustement la prévision officielle.
Seules les heures cibles déjà passées sont comparées. Peut se lancer à n'importe
quelle heure (pas besoin d'être debout avant 11 h).

Prérequis : python 00_login.py
Sortie : affichage console (en anglais) + data/processed/vintage_check.csv
"""
import pandas as pd

from config import DATA_PROC, TZ, VINTAGES
from epias import fetch, get_tgt

PATH = "/v1/renewables/data/res-generation-and-forecast"
tgt = get_tgt()
now = pd.Timestamp.now(tz=TZ)
rows = []
for snap in sorted(VINTAGES.glob("forecast_*.csv")):
    s = pd.read_csv(snap)
    s["ts"] = pd.to_datetime(s["date"], utc=True).dt.tz_convert(TZ)
    s = s.dropna(subset=["forecast"])
    s = s[s["ts"] < now.normalize()]                  # heures cibles déjà passées
    if s.empty:
        continue
    taken = pd.Timestamp(s["downloaded_at"].iloc[0])
    first, last = s["ts"].min().normalize(), s["ts"].max().normalize()
    arch = fetch(PATH, f"{first:%Y-%m-%d}", f"{last + pd.Timedelta(days=1):%Y-%m-%d}", tgt)
    arch["ts"] = pd.to_datetime(arch["date"], utc=True).dt.tz_convert(TZ)
    m = s[["ts", "forecast"]].merge(arch[["ts", "forecast"]], on="ts",
                                    suffixes=("_snapshot", "_archive"))
    diff = (m["forecast_archive"] - m["forecast_snapshot"]).abs()
    for day, grp in m.assign(diff=diff).groupby(m["ts"].dt.normalize()):
        lead_h = (day - taken).total_seconds() / 3600
        rows.append({"snapshot": snap.name, "taken_at": taken.strftime("%Y-%m-%d %H:%M"),
                     "target_day": day.strftime("%Y-%m-%d"),
                     "hours_before_target_day": round(lead_h, 1),
                     "n_steps": len(grp), "n_changed_gt_1MW": int((grp["diff"] > 1).sum()),
                     "mean_abs_diff_MW": round(grp["diff"].mean(), 1),
                     "max_abs_diff_MW": round(grp["diff"].max(), 1)})

res = pd.DataFrame(rows)
if res.empty:
    print("No snapshot covers a past target day yet: take one (03) and run this later.")
else:
    res.to_csv(DATA_PROC / "vintage_check.csv", index=False)
    print(res.to_string(index=False))
    print("\nReading: target days with 0 changed steps were frozen after the snapshot time; "
          "non-zero means EPİAŞ revised the forecast afterwards.")
