"""
08_backtest_chronos_weather.py — Phase 3 : Chronos-2 avec le vent à 100 m des
10 provinces éoliennes comme variables externes ("covariables").

Usage :
    python 08_backtest_chronos_weather.py nwp         # prévision J-2 : LÉGITIME
    python 08_backtest_chronos_weather.py era5_LEAK   # météo observée : FUITE (démonstration)

Pour chaque jour cible J (même protocole qu'en phase 2) :
  instant de décision = J-1 à 11 h ;
  contexte : production + vent des 10 sites sur les CONTEXT_LEN heures
             précédant la décision -> le modèle y "voit" le lien vent -> production ;
  futur    : vent des 10 sites sur les 37 heures suivantes (J-1 11 h -> J 23 h)
             -> c'est l'information qui manquait en phase 2.
Variables externes : vitesse à chaque site + moyenne des 10 sites (11 séries).
Les rares heures météo manquantes sont interpolées (au plus 6 h d'affilée).

Sortie : data/processed/fc_chronos2_<source>.csv  (ts, q05 ... q95, en MW)
"""
import sys
import time

import numpy as np
import pandas as pd
from chronos import BaseChronosPipeline

from config import (BATCH, CONTEXT_LEN, DATA_PROC, DATA_RAW, DECISION_HOUR, EVAL_END,
                    EVAL_START, MODEL_ID, QUANTILES, TZ)

src = sys.argv[1] if len(sys.argv) > 1 else "nwp"
if src not in ("nwp", "era5_LEAK"):
    raise SystemExit("Source must be 'nwp' or 'era5_LEAK'")

df = pd.read_csv(DATA_PROC / "wind_hourly.csv", index_col=0)
df.index = pd.to_datetime(df.index, utc=True).tz_convert(TZ)
g = df["generation"].resample("1h").mean()

w = pd.read_csv(DATA_RAW / f"wind100m_{src}.csv", index_col=0)
w.index = pd.to_datetime(w.index, utc=True).tz_convert(TZ)
w["mean_10_sites"] = w.mean(axis=1)
idx = pd.date_range(max(g.index.min(), w.index.min()), w.index.max(), freq="1h", tz=TZ)
g = g.reindex(idx)
w = w.reindex(idx).interpolate(limit=6, limit_direction="both")
print(f"[{src}] common hourly index {idx.min():%Y-%m-%d} -> {idx.max():%Y-%m-%d}; "
      f"{g.isna().sum()} missing generation hours, {int(w.isna().sum().sum())} missing weather values")

days = pd.date_range(EVAL_START, EVAL_END, freq="D", tz=TZ)
H = (24 - DECISION_HOUR) + 24
inputs, targets = [], []
for d in days:
    cutoff = d - pd.Timedelta(days=1) + pd.Timedelta(hours=DECISION_HOUR)
    ctx_idx = idx[idx < cutoff][-CONTEXT_LEN:]
    fut_idx = pd.date_range(cutoff, periods=H, freq="1h")
    assert ctx_idx.max() + pd.Timedelta(hours=1) <= cutoff          # garde-fou anti-fuite
    assert fut_idx[-1] == d + pd.Timedelta(hours=23)
    inputs.append({
        "target": g.loc[ctx_idx].to_numpy(dtype=np.float32),
        "past_covariates": {c: w.loc[ctx_idx, c].to_numpy(dtype=np.float32) for c in w},
        "future_covariates": {c: w.loc[fut_idx, c].to_numpy(dtype=np.float32) for c in w},
    })
    targets.append(pd.date_range(d, periods=24, freq="1h"))
print(f"[{src}] {len(days)} target days, {w.shape[1]} weather covariates, "
      f"context {CONTEXT_LEN} h, horizon {H} h")

pipe = BaseChronosPipeline.from_pretrained(MODEL_ID, device_map="cpu")
rows, t0 = [], time.time()
for i in range(0, len(inputs), BATCH):
    q, _ = pipe.predict_quantiles(inputs[i:i + BATCH], prediction_length=H,
                                  quantile_levels=QUANTILES)
    for j, qq in enumerate(q):
        arr = np.clip(qq.squeeze(0).numpy()[-24:], 0, None)
        block = pd.DataFrame(np.sort(arr, axis=1),
                             columns=[f"q{int(round(100 * x)):02d}" for x in QUANTILES])
        block.insert(0, "ts", targets[i + j])
        rows.append(block)
    print(f"  {min(i + BATCH, len(inputs))}/{len(inputs)} days ({time.time() - t0:.0f} s)")

out = DATA_PROC / f"fc_chronos2_{src}.csv"
pd.concat(rows, ignore_index=True).to_csv(out, index=False)
print(f"Saved: {out}")
