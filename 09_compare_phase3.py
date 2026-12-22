"""
09_compare_phase3.py — Phase 3 : tableau de scores final, sur les mêmes heures.

Modèles comparés :
  official             prévision officielle EPİAŞ ('forecast' ; quantiles si publiés)
  chronos2             Chronos-2 sans météo (phase 2)
  chronos2_nwp         Chronos-2 + prévision de vent J-2 (LÉGITIME)
  chronos2_era5_LEAK   Chronos-2 + météo observée ERA5 (FUITE, démonstration)
  persistence          dernière heure connue (J-1 10–11 h) recopiée sur J
Indicateurs : voir 05_compare.py (MAE, RMSE, biais, skill, couverture, pinball).
"Leak inflation" = de combien la version avec fuite paraît meilleure que la
version honnête, en % de MAE.

Affichages et figure en anglais.
Sorties : data/processed/eval_phase3.csv, figures/phase3_scoreboard.png
"""
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from config import DATA_PROC, DECISION_HOUR, EVAL_END, EVAL_START, FIGS, TZ

w = pd.read_csv(DATA_PROC / "wind_hourly.csv", index_col=0)
w.index = pd.to_datetime(w.index, utc=True).tz_convert(TZ)
qcols = ["q05", "q25", "q75", "q95"]
w.loc[(w[qcols] == 0).all(axis=1), qcols] = np.nan
w = w.resample("1h").mean().rename(columns={"forecast": "official"})

g = w["generation"]
last_known = g[g.index.hour == DECISION_HOUR - 1]
last_known.index = last_known.index.normalize() + pd.Timedelta(days=1)
w["persistence"] = last_known.reindex(w.index.normalize()).to_numpy()

FC = {"chronos2": "fc_chronos2.csv", "chronos2_nwp": "fc_chronos2_nwp.csv",
      "chronos2_era5_LEAK": "fc_chronos2_era5_LEAK.csv"}
d = w.copy()
for name, f in FC.items():
    fc = pd.read_csv(DATA_PROC / f)
    fc.index = pd.to_datetime(fc.pop("ts"), utc=True).dt.tz_convert(TZ)
    fc = fc.add_prefix(f"{name}__")
    d = d.join(fc, how="inner")
    d[name] = d[f"{name}__q50"]
d = d.loc[pd.Timestamp(EVAL_START, tz=TZ):pd.Timestamp(EVAL_END, tz=TZ) + pd.Timedelta(hours=23)]
models = ["official", "chronos2_nwp", "chronos2", "persistence", "chronos2_era5_LEAK"]
d = d.dropna(subset=["generation"] + models)
y = d["generation"]
print(f"Evaluation: {d.index.min():%Y-%m-%d} -> {d.index.max():%Y-%m-%d}, {len(d)} hours, "
      f"forecasts issued at {DECISION_HOUR:02d}:00 the day before, mean generation {y.mean():.0f} MW")

rows = {}
for m in models:
    e = d[m] - y
    rows[m] = {"MAE_MW": e.abs().mean(), "RMSE_MW": np.sqrt((e ** 2).mean()),
               "bias_MW": e.mean(), "MAE_pct_of_mean": 100 * e.abs().mean() / y.mean()}
tab = pd.DataFrame(rows).T
tab["skill_vs_persistence"] = 1 - tab["MAE_MW"] / tab.loc["persistence", "MAE_MW"]
tab["skill_vs_official"] = 1 - tab["MAE_MW"] / tab.loc["official", "MAE_MW"]
print("\nPoint forecast (median for Chronos-2 variants):")
print(tab.round(3).to_string())
infl = 1 - tab.loc["chronos2_era5_LEAK", "MAE_MW"] / tab.loc["chronos2_nwp", "MAE_MW"]
print(f"\nLeak inflation: using observed weather (ERA5) instead of the day-ahead forecast "
      f"makes Chronos-2 look {100 * infl:.0f}% better (MAE).")

# --- Robustesse 1 : résultats par période ----------------------------------------
# En mai 2026, les données EPİAŞ changent (pas de 15 min, quantiles plus publiés) :
# on sépare les deux périodes.
periods = {"Jan-Apr 2026": d.loc[:pd.Timestamp("2026-04-30 23:00", tz=TZ)],
           "May-Dec 2026": d.loc[pd.Timestamp("2026-05-01", tz=TZ):]}
print("\nMAE by period (MW):")
for lab, s in periods.items():
    ys = s["generation"]
    print(f"  {lab} ({len(s)} h): " + ", ".join(
        f"{m} {(s[m] - ys).abs().mean():.0f} (bias {(s[m] - ys).mean():+.0f})"
        for m in ["official", "chronos2_nwp", "chronos2_era5_LEAK"]))

# --- Robustesse 2 : prévision officielle corrigée de son biais (sans fuite) ------
# Correction = biais moyen (prévision - réel) des 30 jours se terminant à J-2 :
# ces jours sont entièrement connus lors de la décision (J-1, 11 h).
e = d["official"] - d["generation"]
daily_bias = e.groupby(e.index.normalize()).mean()
corr = daily_bias.shift(2).rolling(30, min_periods=10).mean()
d["official_debiased"] = d["official"] - corr.reindex(d.index.normalize()).to_numpy()
s2 = d.dropna(subset=["official_debiased"])
print(f"\nBias-corrected official forecast (trailing 30-day bias, {len(s2)} h):")
for lab, s in {"full": s2, "Jan-Apr": s2.loc[:pd.Timestamp("2026-04-30 23:00", tz=TZ)],
               "May-Dec": s2.loc[pd.Timestamp("2026-05-01", tz=TZ):]}.items():
    ys = s["generation"]
    print(f"  {lab:8s}: official {(s['official'] - ys).abs().mean():.0f} | "
          f"official_debiased {(s['official_debiased'] - ys).abs().mean():.0f} | "
          f"chronos2_nwp {(s['chronos2_nwp'] - ys).abs().mean():.0f}")


def pinball(y, q, tau):
    diff = y - q
    return np.mean(np.maximum(tau * diff, (tau - 1) * diff))


taus = [0.05, 0.25, 0.5, 0.75, 0.95]
p = d.dropna(subset=qcols)
if p.empty:                      # aucune heure avec quantiles officiels
    p = d.iloc[:0]
yp = p["generation"]
prob = {"official": [p["q05"], p["q25"], p["official"], p["q75"], p["q95"]]}
for name in FC:
    prob[name] = [p[f"{name}__q{int(100 * t):02d}"] for t in taus]
ptab = pd.DataFrame() if p.empty else pd.DataFrame({
    m: {"coverage_90_pct": 100 * ((yp >= q[0]) & (yp <= q[4])).mean(),
        "coverage_50_pct": 100 * ((yp >= q[1]) & (yp <= q[3])).mean(),
        "pinball_MW": np.mean([pinball(yp, qq, t) for qq, t in zip(q, taus)])}
    for m, q in prob.items()}).T
if not p.empty:
    print(f"\nProbabilistic, hours with official quantiles ({len(p)} h, "
          f"{p.index.min():%Y-%m-%d} -> {p.index.max():%Y-%m-%d}):")
    print(ptab.round(2).to_string())
pd.concat([tab, ptab], axis=1).round(3).to_csv(DATA_PROC / "eval_phase3.csv")

# --- Figure ---------------------------------------------------------------------
COL = {"official": "#1d4a6b", "chronos2_nwp": "#e07b1a", "chronos2": "#f2c38a",
       "persistence": "#9a9ca5", "chronos2_era5_LEAK": "#c0392b"}
LAB = {"official": "Official (EPİAŞ)", "chronos2_nwp": "Chronos-2 + wind forecast",
       "chronos2": "Chronos-2, no weather", "persistence": "Persistence",
       "chronos2_era5_LEAK": "Chronos-2 + observed weather (LEAK)"}
fig = plt.figure(figsize=(16, 10.5))

a = fig.add_subplot(2, 1, 1)
last = d.loc[d.index.max() - pd.Timedelta(days=13, hours=23):]
k = "chronos2_nwp"
a.fill_between(last.index, last[f"{k}__q05"], last[f"{k}__q95"], color=COL[k], alpha=0.15,
               label="Chronos-2 + wind forecast, 5–95%")
a.fill_between(last.index, last[f"{k}__q25"], last[f"{k}__q75"], color=COL[k], alpha=0.30,
               label="25–75%")
a.plot(last.index, last[k], color=COL[k], linewidth=1.7, label=LAB[k] + " (median)")
a.plot(last.index, last["official"], "--", color=COL["official"], linewidth=1.6,
       label=LAB["official"])
a.plot(last.index, last["generation"], color="black", linewidth=1.4, label="Actual")
a.set_ylabel("Wind generation (MW)")
a.set_title(f"(a) Turkey wind power, day-ahead forecasts issued at {DECISION_HOUR:02d}:00 the "
            f"day before — {last.index.min():%d %b} – {last.index.max():%d %b %Y}")
a.legend(ncol=5, fontsize=9, loc="upper left"); a.grid(alpha=0.3)

b = fig.add_subplot(2, 2, 3)
order = tab.sort_values("MAE_MW", ascending=False).index
b.barh([LAB[m] for m in order], tab.loc[order, "MAE_MW"], color=[COL[m] for m in order])
for i, m in enumerate(order):
    b.text(tab.loc[m, "MAE_MW"] + 15, i, f"{tab.loc[m, 'MAE_MW']:.0f} MW", va="center", fontsize=9)
b.set_xlabel("Mean absolute error (MW) — lower is better")
b.set_title(f"(b) Scoreboard, {len(d)} hours ({d.index.min():%b %Y} – {d.index.max():%b %Y})")
b.set_xlim(0, tab["MAE_MW"].max() * 1.18); b.grid(alpha=0.3, axis="x")

c = fig.add_subplot(2, 2, 4)
mon = d.groupby(d.index.strftime("%Y-%m")).apply(
    lambda s: pd.Series({m: (s[m] - s["generation"]).abs().mean() for m in models}))
for m in ["official", "chronos2_nwp", "chronos2", "chronos2_era5_LEAK"]:
    c.plot(mon.index, mon[m], marker="o", markersize=3.5, color=COL[m], label=LAB[m],
           linestyle="--" if "LEAK" in m else "-")
c.set_ylabel("MAE (MW)"); c.set_title("(c) Mean absolute error by month")
c.tick_params(axis="x", rotation=45); c.legend(fontsize=8.5); c.grid(alpha=0.3)
fig.tight_layout()
fig.savefig(FIGS / "phase3_scoreboard.png", dpi=110)
print("Figure:", FIGS / "phase3_scoreboard.png")
