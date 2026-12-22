"""
04_backtest_chronos.py — Phase 2 : prévisions J+1 de l'éolien turc avec
Chronos-2 (Amazon), en "zero-shot" : le modèle n'a jamais été entraîné sur
nos données, on lui montre seulement l'historique récent de la série.

Protocole sans fuite (backtest "à origine glissante") :
  pour chaque jour cible J de EVAL_START à EVAL_END :
    - instant de décision = J-1 à DECISION_HOUR (11 h) ;
    - contexte = les CONTEXT_LEN dernières heures STRICTEMENT avant cet instant
      (la dernière heure vue est le bloc J-1 10:00–11:00) ;
    - horizon = de J-1 11:00 à J 23:00, soit 13 + 24 = 37 heures ;
      on ne garde que les 24 heures du jour J.
  Une vérification (assert) arrête le script si une donnée postérieure à
  l'instant de décision entrait dans le contexte.

Le modèle renvoie des quantiles (QUANTILES) : la médiane (Q50) sert de
prévision ponctuelle, Q5–Q95 et Q25–Q75 d'intervalles.

Sortie : data/processed/fc_chronos2.csv  (ts, q05, q25, q50, q75, q95 en MW)
"""
import time

import numpy as np
import pandas as pd
import torch
from chronos import BaseChronosPipeline

from config import (BATCH, CONTEXT_LEN, DATA_PROC, DECISION_HOUR, EVAL_END,
                    EVAL_START, MODEL_ID, QUANTILES, TZ)

# --- Série horaire (moyennes horaires des pas de 10/15 min) ---------------------
df = pd.read_csv(DATA_PROC / "wind_hourly.csv", index_col=0)
df.index = pd.to_datetime(df.index, utc=True).tz_convert(TZ)
g = df["generation"].resample("1h").mean()
g = g.reindex(pd.date_range(g.index.min(), g.index.max(), freq="1h", tz=TZ))
print(f"Hourly series: {g.index.min():%Y-%m-%d} -> {g.index.max():%Y-%m-%d}, "
      f"{g.isna().sum()} missing hours (passed to the model as NaN)")

days = pd.date_range(EVAL_START, EVAL_END, freq="D", tz=TZ)
H = (24 - DECISION_HOUR) + 24                     # 37 heures d'horizon
contexts, targets = [], []
for d in days:
    cutoff = d - pd.Timedelta(days=1) + pd.Timedelta(hours=DECISION_HOUR)
    ctx = g[g.index < cutoff].iloc[-CONTEXT_LEN:]
    # Garde-fou anti-fuite : la dernière heure vue doit commencer avant l'instant de décision
    assert ctx.index.max() < cutoff and ctx.index.max() + pd.Timedelta(hours=1) <= cutoff
    contexts.append(torch.tensor(ctx.to_numpy(), dtype=torch.float32))
    targets.append(pd.date_range(d, periods=24, freq="1h"))
print(f"{len(days)} target days, horizon {H} h (24 kept), context {CONTEXT_LEN} h")

pipe = BaseChronosPipeline.from_pretrained(MODEL_ID, device_map="cpu")
rows = []
t0 = time.time()
for i in range(0, len(contexts), BATCH):
    q, _ = pipe.predict_quantiles(contexts[i:i + BATCH], prediction_length=H,
                                  quantile_levels=QUANTILES)
    for j, qq in enumerate(q):
        arr = qq.squeeze(0).numpy()[-24:]         # (24, n_quantiles) : le jour J
        arr = np.clip(arr, 0, None)               # une production ne peut être négative
        block = pd.DataFrame(arr, columns=[f"q{int(round(100 * x)):02d}" for x in QUANTILES])
        block.insert(0, "ts", targets[i + j])
        rows.append(block)
    print(f"  {min(i + BATCH, len(contexts))}/{len(contexts)} days ({time.time() - t0:.0f} s)")

fc = pd.concat(rows, ignore_index=True)
# Quantiles croisés (rare) : on les remet dans l'ordre pour garder Q5 <= ... <= Q95
qc = [c for c in fc.columns if c.startswith("q")]
fc[qc] = np.sort(fc[qc].to_numpy(), axis=1)
fc.to_csv(DATA_PROC / "fc_chronos2.csv", index=False)
print(f"Saved: {DATA_PROC / 'fc_chronos2.csv'} ({len(fc)} hours)")
