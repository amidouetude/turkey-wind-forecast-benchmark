"""
05_compare.py — Phase 2 : Chronos-2 (zero-shot) vs prévision officielle EPİAŞ
vs références naïves, sur les mêmes heures (jours J de EVAL_START à EVAL_END).

Prévision ponctuelle : officielle = champ 'forecast' ; Chronos-2 = médiane Q50.
  MAE, RMSE, biais (prévision - réel), skill = 1 - MAE / MAE_persistance.
Prévision probabiliste (heures où les quantiles officiels existent) :
  - couverture : part des heures où le réel est dans [Q5;Q95] (cible 90 %)
    et dans [Q25;Q75] (cible 50 %) ;
  - "pinball loss" (perte quantile) moyenne sur Q5, Q25, Q50, Q75, Q95.
    Pour un quantile τ et une valeur prévue q, si le réel est y :
        perte = τ·(y - q)        si y >= q  (on a sous-estimé)
              = (1 - τ)·(q - y)  si y <  q  (on a surestimé)
    Elle récompense à la fois la justesse et des intervalles ni trop larges
    ni trop étroits. Plus elle est basse, mieux c'est (unité : MW).
    Pour l'officiel, 'forecast' tient lieu de Q50.

Affichages, fichiers et figures en anglais.
Sorties : data/processed/eval_phase2.csv, figures/phase2_chronos_vs_official.png
"""
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from config import DATA_PROC, DECISION_HOUR, EVAL_END, EVAL_START, FIGS, TZ

# --- Données --------------------------------------------------------------------
w = pd.read_csv(DATA_PROC / "wind_hourly.csv", index_col=0)
w.index = pd.to_datetime(w.index, utc=True).tz_convert(TZ)
qcols = ["q05", "q25", "q75", "q95"]
w.loc[(w[qcols] == 0).all(axis=1), qcols] = np.nan        # quantiles non publiés
w = w.resample("1h").mean()

fc = pd.read_csv(DATA_PROC / "fc_chronos2.csv")
fc.index = pd.to_datetime(fc.pop("ts"), utc=True).dt.tz_convert(TZ)
fc = fc.add_prefix("c_")                                  # c_q05 ... c_q95

g = w["generation"]
day = w.index.normalize()
last_known = g[g.index.hour == DECISION_HOUR - 1]
last_known.index = last_known.index.normalize() + pd.Timedelta(days=1)
w["persistence"] = last_known.reindex(day).to_numpy()
w["same_hour_D2"] = g.shift(48, freq="h").reindex(w.index)

d = w.join(fc, how="inner")
d = d.loc[pd.Timestamp(EVAL_START, tz=TZ):pd.Timestamp(EVAL_END, tz=TZ) + pd.Timedelta(hours=23)]
d = d.dropna(subset=["generation", "forecast", "c_q50", "persistence", "same_hour_D2"])
d = d.rename(columns={"forecast": "official", "c_q50": "chronos2"})
y = d["generation"]
print(f"Evaluation: {d.index.min():%Y-%m-%d} -> {d.index.max():%Y-%m-%d}, "
      f"{len(d)} hours, mean generation {y.mean():.0f} MW")

# --- Prévision ponctuelle --------------------------------------------------------
models = ["official", "chronos2", "persistence", "same_hour_D2"]
rows = {}
for m in models:
    e = d[m] - y
    rows[m] = {"MAE_MW": e.abs().mean(), "RMSE_MW": np.sqrt((e ** 2).mean()),
               "bias_MW": e.mean(), "MAE_pct_of_mean": 100 * e.abs().mean() / y.mean()}
tab = pd.DataFrame(rows).T
tab["skill_vs_persistence"] = 1 - tab["MAE_MW"] / tab.loc["persistence", "MAE_MW"]
print("\nPoint forecast (median for Chronos-2):")
print(tab.round(3).to_string())


# --- Prévision probabiliste ------------------------------------------------------
def pinball(y, q, tau):
    diff = y - q
    return np.mean(np.maximum(tau * diff, (tau - 1) * diff))


p = d.dropna(subset=qcols)
taus = [0.05, 0.25, 0.5, 0.75, 0.95]
off_q = [p["q05"], p["q25"], p["official"], p["q75"], p["q95"]]
chr_q = [p["c_q05"], p["c_q25"], p["chronos2"], p["c_q75"], p["c_q95"]]
yp = p["generation"]
prob = pd.DataFrame({
    "official": {"coverage_90_pct": 100 * ((yp >= p["q05"]) & (yp <= p["q95"])).mean(),
                 "coverage_50_pct": 100 * ((yp >= p["q25"]) & (yp <= p["q75"])).mean(),
                 "pinball_MW": np.mean([pinball(yp, q, t) for q, t in zip(off_q, taus)])},
    "chronos2": {"coverage_90_pct": 100 * ((yp >= p["c_q05"]) & (yp <= p["c_q95"])).mean(),
                 "coverage_50_pct": 100 * ((yp >= p["c_q25"]) & (yp <= p["c_q75"])).mean(),
                 "pinball_MW": np.mean([pinball(yp, q, t) for q, t in zip(chr_q, taus)])},
}).T
print(f"\nProbabilistic forecast, hours where official quantiles exist "
      f"({len(p)} h, {p.index.min():%Y-%m-%d} -> {p.index.max():%Y-%m-%d}):")
print(prob.round(2).to_string())
cov_all = 100 * ((y >= d["c_q05"]) & (y <= d["c_q95"])).mean()
cov_all50 = 100 * ((y >= d["c_q25"]) & (y <= d["c_q75"])).mean()
print(f"Chronos-2 coverage over the whole period: 90% interval {cov_all:.1f} %, "
      f"50% interval {cov_all50:.1f} %")

out = pd.concat([tab, prob], axis=1)
out.round(3).to_csv(DATA_PROC / "eval_phase2.csv")

# --- Figure ---------------------------------------------------------------------
C_OFF, C_CHR, C_PER = "#1d4a6b", "#e07b1a", "#9a9ca5"
fig = plt.figure(figsize=(16, 10))

a = fig.add_subplot(2, 1, 1)
last = d.loc[d.index.max() - pd.Timedelta(days=13, hours=23):]
a.fill_between(last.index, last["c_q05"], last["c_q95"], color=C_CHR, alpha=0.15,
               label="Chronos-2 5–95%")
a.fill_between(last.index, last["c_q25"], last["c_q75"], color=C_CHR, alpha=0.30,
               label="Chronos-2 25–75%")
a.plot(last.index, last["chronos2"], color=C_CHR, linewidth=1.6, label="Chronos-2 (median)")
a.plot(last.index, last["official"], "--", color=C_OFF, linewidth=1.6, label="Official (EPİAŞ)")
a.plot(last.index, last["generation"], color="black", linewidth=1.4, label="Actual")
a.set_ylabel("Wind generation (MW)")
a.set_title(f"(a) Day-ahead forecasts issued at {DECISION_HOUR:02d}:00 the day before — "
            f"last 14 days ({last.index.min():%d %b} – {last.index.max():%d %b %Y})")
a.legend(ncol=5, fontsize=9, loc="upper left"); a.grid(alpha=0.3)

b = fig.add_subplot(2, 2, 3)
mon = d.groupby(d.index.strftime("%Y-%m")).apply(
    lambda s: pd.Series({m: (s[m] - s["generation"]).abs().mean() for m in models[:3]}))
for m, col, st in [("official", C_OFF, "-o"), ("chronos2", C_CHR, "-s"),
                   ("persistence", C_PER, ":^")]:
    b.plot(mon.index, mon[m], st, color=col, label=m, markersize=4)
b.set_ylabel("MAE (MW)"); b.set_title("(b) Mean absolute error by month")
b.tick_params(axis="x", rotation=45); b.legend(fontsize=9); b.grid(alpha=0.3)

c = fig.add_subplot(2, 2, 4)
x = np.arange(2)
c.bar(x - 0.18, prob.loc["official", ["coverage_90_pct", "coverage_50_pct"]], 0.36,
      color=C_OFF, label="Official")
c.bar(x + 0.18, prob.loc["chronos2", ["coverage_90_pct", "coverage_50_pct"]], 0.36,
      color=C_CHR, label="Chronos-2")
c.scatter(x, [90, 50], marker="_", s=900, linewidths=3, color="crimson", zorder=3,
          label="Target")
c.set_xticks(x, ["5–95% interval", "25–75% interval"])
c.set_ylim(0, 100); c.set_ylabel("% of hours with actual inside the interval")
c.set_title(f"(c) Interval reliability ({len(p)} h with official quantiles)")
c.legend(fontsize=9); c.grid(alpha=0.3, axis="y")
fig.tight_layout()
fig.savefig(FIGS / "phase2_chronos_vs_official.png", dpi=110)
print("Figure:", FIGS / "phase2_chronos_vs_official.png")
