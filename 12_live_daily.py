"""
12_live_daily.py — Phase 7 : prévision EN DIRECT, une fois par jour.

Lancé chaque jour vers 11 h 20 (heure d'Istanbul) par GitHub Actions
(.github/workflows/daily-forecast.yml), ou à la main sur ton PC.

Ce que fait chaque exécution (aujourd'hui = J-1, demain = J) :
  1. Prévision IA pour les 24 heures de J, avec EXACTEMENT les informations
     connues à J-1 11 h :
       - production éolienne jusqu'à J-1 10:00–11:00 (contexte 2 048 h) ;
       - vent à 100 m aux 10 sites : passé = prévision faite ~2 jours avant
         (comme le backtest) ; futur (J-1 11 h -> J 23 h) = dernière prévision
         ECMWF disponible au moment du calcul (forcément connue : elle existe).
     -> docs/live/forecasts/<J>.csv
     Le commit Git de ce fichier, daté AVANT le jour J, prouve publiquement
     que la prévision a été faite sans connaître le futur.
  2. Photo de la prévision officielle EPİAŞ pour J telle qu'elle existe à cet
     instant -> docs/live/official_log.csv (publiée ou pas encore ? combien
     d'heures ?) : répond à la question « à quelle heure EPİAŞ publie-t-elle ? ».
  3. Notation de tous les jours passés complets ayant une prévision IA :
     MAE de l'IA et de la prévision officielle (version archivée) -> scores.
  4. docs/live/live.json : tout ce qu'affiche la page docs/live/index.html.

Usage : python 12_live_daily.py                  (refuse avant 11 h 05, heure turque)
        python 12_live_daily.py --force          (test : lance quand même)
        python 12_live_daily.py --snapshot-only  (contrôle de 10 h 30 : note seulement si la
                                                  prévision officielle de demain existe déjà)
Connexion EPİAŞ : variables EPIAS_USERNAME / EPIAS_PASSWORD (GitHub Secrets),
sinon ticket de 00_login.py.
"""
import json
import sys
import time

import numpy as np
import pandas as pd
import requests

from config import (CONTEXT_LEN, DECISION_HOUR, MODEL_ID, NWP_MODEL, QUANTILES, ROOT,
                    SITES, TZ)
from epias import fetch, tgt_from_env_or_file

LIVE = ROOT / "docs" / "live"
FC_DIR = LIVE / "forecasts"
FC_DIR.mkdir(parents=True, exist_ok=True)
PATH = "/v1/renewables/data/res-generation-and-forecast"
QCOLS = [f"q{int(round(100 * x)):02d}" for x in QUANTILES]
NAMES = [s[0] for s in SITES]

now = pd.Timestamp.now(tz=TZ)
today = now.normalize()                                   # J-1
target = today + pd.Timedelta(days=1)                     # J
cutoff = today + pd.Timedelta(hours=DECISION_HOUR)        # J-1 11:00
SNAPSHOT_ONLY = "--snapshot-only" in sys.argv
if now < cutoff + pd.Timedelta(minutes=5) and "--force" not in sys.argv and not SNAPSHOT_ONLY:
    sys.exit(f"Too early ({now:%H:%M}): run after {DECISION_HOUR}:05 Istanbul time, or use --force")
H = (24 - DECISION_HOUR) + 24                             # 37 h : J-1 11 h -> J 23 h
print(f"Run at {now:%Y-%m-%d %H:%M} (Istanbul) | decision {cutoff:%Y-%m-%d %H:%M} | "
      f"target day {target:%Y-%m-%d}")


# --- 1a. Production éolienne + prévision officielle (EPİAŞ) ----------------------
def epias_hourly(start, end, tgt):
    """Téléchargement par tranches de 31 jours ; pas natif -> moyennes horaires."""
    frames = []
    for s in pd.date_range(start, end, freq="31D"):
        e = min(s + pd.Timedelta(days=30), end)
        frames.append(fetch(PATH, f"{s:%Y-%m-%d}", f"{e:%Y-%m-%d}", tgt))
    df = pd.concat(frames, ignore_index=True)
    if df.empty:
        return pd.DataFrame(columns=["generation", "forecast"])
    ts_col = "date" if df["date"].nunique() > df.get("time", df["date"]).nunique() else "time"
    df["ts"] = pd.to_datetime(df[ts_col], utc=True).dt.tz_convert(TZ)
    df = df.drop_duplicates("ts").set_index("ts").sort_index()
    return df[["generation", "forecast"]].astype(float)


def clean_records(df):
    """Tableau -> liste de dictionnaires JSON (NaN -> null)."""
    return df.astype(object).where(df.notna(), None).to_dict(orient="records")


def append_official_log(raw, run):
    """Prévision officielle pour J déjà publiée à cet instant ? -> docs/live/official_log.csv"""
    off = raw["forecast"][(raw.index >= target) & (raw.index < target + pd.Timedelta(days=1))]
    off = off[off > 0].resample("1h").mean().dropna()
    path = LIVE / "official_log.csv"
    row = pd.DataFrame([{"checked_at": f"{now:%Y-%m-%d %H:%M}", "target_day": f"{target:%Y-%m-%d}",
                         "official_hours_available": len(off),
                         "official_daily_mean_MW": round(off.mean(), 1) if len(off) else None,
                         "run": run}])
    log = pd.concat([pd.read_csv(path), row]) if path.exists() else row
    log.to_csv(path, index=False)
    print(f"Official forecast for {target:%Y-%m-%d} at {now:%H:%M}: {len(off)} of 24 hours already published")
    return off, log


tgt = tgt_from_env_or_file()

# --- Mode contrôle de 10 h 30 : uniquement la photo de la prévision officielle ---------
if SNAPSHOT_ONLY:
    raw_t = epias_hourly(target.tz_localize(None), target.tz_localize(None), tgt)
    _, log = append_official_log(raw_t, "check")
    js_path = LIVE / "live.json"
    if js_path.exists():                      # la page affiche le journal mis à jour
        js = json.loads(js_path.read_text(encoding="utf-8"))
        js["official_log"] = clean_records(log.tail(30))
        js_path.write_text(json.dumps(js, separators=(",", ":"), ensure_ascii=False, allow_nan=False),
                           encoding="utf-8")
    sys.exit(0)

hist_start = (cutoff - pd.Timedelta(hours=CONTEXT_LEN + 24 * 3)).normalize()
raw = epias_hourly(hist_start.tz_localize(None), target.tz_localize(None), tgt)
# Production : uniquement ce qui est observé AVANT la décision (garde-fou anti-fuite)
gen_raw = raw["generation"][raw.index < cutoff]
# Les pas pas encore mesurés peuvent arriver à 0 : zéros en FIN de série -> manquants
pos = gen_raw[gen_raw > 0]
if len(pos):
    gen_raw = gen_raw.where(gen_raw.index <= pos.index.max())
g = gen_raw.resample("1h").mean()
last_obs = g.dropna().index.max()
print(f"EPİAŞ: generation observed up to {last_obs:%Y-%m-%d %H:%M} (block start); "
      f"{len(raw)} raw rows")

# --- 1b. Vent à 100 m aux 10 sites (Open-Meteo, ECMWF IFS 0,25°) ---------------------
params = {"latitude": ",".join(str(s[1]) for s in SITES),
          "longitude": ",".join(str(s[2]) for s in SITES),
          "start_date": f"{hist_start:%Y-%m-%d}", "end_date": f"{target:%Y-%m-%d}",
          "timezone": TZ, "wind_speed_unit": "ms", "models": NWP_MODEL,
          "hourly": "wind_speed_100m_previous_day2,wind_speed_100m"}
r = requests.get("https://previous-runs-api.open-meteo.com/v1/forecast", params=params, timeout=180)
r.raise_for_status()
js = r.json()
js = [js] if isinstance(js, dict) else js
t_idx = pd.to_datetime(js[0]["hourly"]["time"]).tz_localize(TZ)
past_w = pd.DataFrame({n: loc["hourly"]["wind_speed_100m_previous_day2"] for n, loc in zip(NAMES, js)}, index=t_idx)
latest_w = pd.DataFrame({n: loc["hourly"]["wind_speed_100m"] for n, loc in zip(NAMES, js)}, index=t_idx)
# passé (< décision) : prévision ~2 jours avant, comme le backtest ; futur : dernière prévision
w = pd.concat([past_w[past_w.index < cutoff], latest_w[latest_w.index >= cutoff]])
w["mean_10_sites"] = w[NAMES].mean(axis=1)

# --- 1c. Prévision Chronos-2 -----------------------------------------------------------
ctx_idx = pd.date_range(cutoff - pd.Timedelta(hours=CONTEXT_LEN), periods=CONTEXT_LEN, freq="1h")
fut_idx = pd.date_range(cutoff, periods=H, freq="1h")
assert ctx_idx[-1] + pd.Timedelta(hours=1) == cutoff and fut_idx[-1] == target + pd.Timedelta(hours=23)
y = g.reindex(ctx_idx)
wc = w.reindex(ctx_idx.append(fut_idx)).interpolate(limit=6, limit_direction="both")
if wc.loc[fut_idx].isna().any().any():
    sys.exit("Weather forecast incomplete for the target day: no forecast issued")
print(f"Context: {CONTEXT_LEN} h, {int(y.isna().sum())} missing generation hours "
      f"(model handles gaps); horizon {H} h")

from chronos import BaseChronosPipeline   # import tardif : lourd

pipe = BaseChronosPipeline.from_pretrained(MODEL_ID, device_map="cpu")
inp = [{"target": y.to_numpy(dtype=np.float32),
        "past_covariates": {c: wc.loc[ctx_idx, c].to_numpy(dtype=np.float32) for c in wc},
        "future_covariates": {c: wc.loc[fut_idx, c].to_numpy(dtype=np.float32) for c in wc}}]
q, _ = pipe.predict_quantiles(inp, prediction_length=H, quantile_levels=QUANTILES)
arr = np.sort(np.clip(q[0].squeeze(0).numpy()[-24:], 0, None), axis=1)
fc = pd.DataFrame(np.round(arr, 1), columns=QCOLS)
fc.insert(0, "ts", [f"{t:%Y-%m-%d %H:%M}" for t in pd.date_range(target, periods=24, freq="1h")])
fc["issued_at"] = f"{now:%Y-%m-%d %H:%M}"
fc["last_observed"] = f"{last_obs:%Y-%m-%d %H:%M}"
fc_path = FC_DIR / f"{target:%Y-%m-%d}.csv"
if fc_path.exists() and "--overwrite" not in sys.argv:
    print(f"{fc_path.name} already exists: kept (first forecast counts). Use --overwrite to replace.")
else:
    fc.to_csv(fc_path, index=False)
    print(f"Forecast saved: docs/live/forecasts/{fc_path.name} "
          f"(daily mean {fc['q50'].mean():.0f} MW, range {fc['q50'].min():.0f}-{fc['q50'].max():.0f} MW)")

# --- 2. La prévision officielle pour J existe-t-elle déjà ? --------------------------------
off_now, log = append_official_log(raw, "forecast")

# --- 3. Notation des jours passés complets ------------------------------------------------
act = raw[raw.index < today].resample("1h").mean()          # jours entièrement passés
rows, hourly = [], []
for p in sorted(FC_DIR.glob("*.csv")):
    f = pd.read_csv(p)
    f.index = pd.to_datetime(f["ts"]).dt.tz_localize(TZ)
    day = f.index[0].normalize()
    if day >= today:
        continue                                              # pas encore observé
    m = f.join(act, how="inner").dropna(subset=["generation", "forecast", "q50"])
    if len(m) < 20:
        continue
    rows.append({"day": f"{day:%Y-%m-%d}", "issued_at": f["issued_at"].iloc[0], "hours": len(m),
                 "mae_ai": round((m["q50"] - m["generation"]).abs().mean(), 1),
                 "mae_official": round((m["forecast"] - m["generation"]).abs().mean(), 1)})
    hourly.append(m)
scores = pd.DataFrame(rows)
if len(scores):
    scores.to_csv(LIVE / "scores.csv", index=False)
    print(f"Scored days: {len(scores)} | MAE AI {scores['mae_ai'].mean():.0f} MW, "
          f"official {scores['mae_official'].mean():.0f} MW (mean of daily MAE)")
else:
    print("No complete day to score yet")

# --- 4. live.json pour la page ---------------------------------------------------------------
r0 = lambda a: [None if pd.isna(x) else int(round(x)) for x in a]
out = {"updated": f"{now:%Y-%m-%d %H:%M}", "target_day": f"{target:%Y-%m-%d}",
       "decision": f"{cutoff:%Y-%m-%d %H:%M}", "last_observed": f"{last_obs:%Y-%m-%d %H:%M}",
       "forecast": {"t": [f"{t:%H:%M}" for t in pd.date_range(target, periods=24, freq="1h")],
                    **{c: r0(pd.read_csv(fc_path)[c]) for c in QCOLS}},
       "official_now": ({"t": [f"{t:%H:%M}" for t in off_now.index], "v": r0(off_now)}
                        if len(off_now) else None),
       "official_log": clean_records(log.tail(30)),
       "scores": rows}
if hourly:
    hh = pd.concat(hourly).tail(24 * 30)
    out["hourly"] = {"t": [f"{t:%Y-%m-%d %H:00}" for t in hh.index], "actual": r0(hh["generation"]),
                     "official": r0(hh["forecast"]), "ai": r0(hh["q50"]),
                     "lo": r0(hh["q05"]), "hi": r0(hh["q95"])}
    e_ai = (pd.concat(hourly)["q50"] - pd.concat(hourly)["generation"]).abs()
    e_of = (pd.concat(hourly)["forecast"] - pd.concat(hourly)["generation"]).abs()
    out["totals"] = {"days": len(rows), "hours": int(len(e_ai)), "mae_ai": round(e_ai.mean(), 1),
                     "mae_official": round(e_of.mean(), 1),
                     "days_ai_better": int(sum(r["mae_ai"] < r["mae_official"] for r in rows))}
(LIVE / "live.json").write_text(json.dumps(out, separators=(",", ":"), ensure_ascii=False, allow_nan=False),
                                encoding="utf-8")
print("Wrote docs/live/live.json")
