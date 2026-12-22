"""
03_snapshot_forecast.py — "Photo" datée de la prévision officielle pour
aujourd'hui et demain, pour savoir si EPİAŞ la MODIFIE après coup.

Pourquoi : pour comparer honnêtement un modèle "day-ahead" (fait la veille à
11 h) à la prévision officielle, il faut savoir quelle version de celle-ci
était disponible à ce moment-là. Si EPİAŞ met sa prévision à jour en cours de
journée, l'historique téléchargé contient la DERNIÈRE version (plus précise) :
la comparaison serait injuste envers notre modèle.

Méthode : à chaque exécution, on enregistre la prévision avec l'heure de
téléchargement ; on compare ensuite les photos successives sur les mêmes
heures cibles. Des différences = prévision révisée.

Usage : python 03_snapshot_forecast.py   (à relancer à différents moments)
Sortie : data/raw/vintages/forecast_<AAAAMMJJ_HHMM>.csv
"""
import pandas as pd

from config import TZ, VINTAGES
from epias import fetch, get_tgt

now = pd.Timestamp.now(tz=TZ)
start = now.strftime("%Y-%m-%d")
end = (now + pd.Timedelta(days=2)).strftime("%Y-%m-%d")
df = fetch("/v1/renewables/data/res-generation-and-forecast", start, end, get_tgt())
df["downloaded_at"] = now.isoformat()
out = VINTAGES / f"forecast_{now:%Y%m%d_%H%M}.csv"
df.to_csv(out, index=False)

ts = pd.to_datetime(df["date"], utc=True).dt.tz_convert(TZ)
tomorrow = (now + pd.Timedelta(days=1)).normalize()
fc_tom = df.loc[ts.dt.normalize() == tomorrow, "forecast"].notna().sum()
gen_now = df.loc[ts <= now, "generation"].notna().sum()
print(f"Photo enregistrée : {out.name} ({len(df)} lignes)")
print(f"  heures de demain déjà prévues : {fc_tom} | heures d'aujourd'hui déjà mesurées : {gen_now}")
print(f"  dernière heure prévue : {ts[df['forecast'].notna()].max()}")

# Comparaison avec les photos précédentes, sur les heures cibles communes
snaps = sorted(VINTAGES.glob("forecast_*.csv"))
if len(snaps) > 1:
    prev = pd.read_csv(snaps[-2])
    m = prev.merge(df, on="date", suffixes=("_avant", "_apres"))
    m = m.dropna(subset=["forecast_avant", "forecast_apres"])
    diff = (m["forecast_apres"] - m["forecast_avant"]).abs()
    print(f"\nComparaison avec {snaps[-2].name} : {len(m)} heures communes, "
          f"écart max {diff.max():.0f} MW, heures modifiées : {(diff > 1).sum()}")
    print("  -> 0 heure modifiée : prévision figée ; sinon EPİAŞ la révise.")
