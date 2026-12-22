"""
02_evaluate_official.py — Qualité de la prévision officielle EPİAŞ de l'éolien,
comparée à des références naïves SANS fuite d'information.

Règle "day-ahead" : la prévision du jour J est faite la veille (J-1) avant
DECISION_HOUR (11 h). Seules les données observées avant ce moment sont permises.

Références naïves :
  persistance  : la dernière heure connue (J-1, 10:00-11:00) recopiée sur tout J
  J-2          : production du même créneau horaire, deux jours avant (J-2)
  J-1 (FUITE)  : même créneau la veille. INTERDIT pour les heures >= 11 h, car
                 J-1 à 15 h n'est pas encore connu à 11 h la veille. Calculé
                 uniquement pour MESURER l'effet d'une fuite sur les scores.

Indicateurs (en MW, puis en % de la production moyenne) :
  MAE  = moyenne |prévision - réel|  (erreur absolue moyenne)
  RMSE = racine de la moyenne des erreurs au carré (pénalise les grosses erreurs)
  biais = moyenne (prévision - réel)  (> 0 : surestimation systématique)
  skill = 1 - MAE_modèle / MAE_référence  (gain par rapport à une référence ;
          0 = pas mieux, 1 = parfait, < 0 = pire)
Fiabilité des quantiles : part des heures où le réel tombe dans [Q5 ; Q95]
(promesse : 90 %) et dans [Q25 ; Q75] (promesse : 50 %).
ATTENTION : depuis mai 2026, EPİAŞ renvoie des quantiles à 0 (non publiés) ;
ils sont traités comme manquants, la fiabilité ne porte que sur la période
où ils existent (jusqu'à avril 2026).

Pas de temps : 10 min jusqu'en avril 2026, 15 min ensuite (et 23:15–23:45
absents chaque jour). On travaille en moyennes HORAIRES, l'échelle du marché J-1.

Sorties : data/processed/eval_official.csv, figures/phase1_official.png
"""
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from config import DATA_PROC, DECISION_HOUR, FIGS, TZ

df = pd.read_csv(DATA_PROC / "wind_hourly.csv", index_col=0)
df.index = pd.to_datetime(df.index, utc=True).tz_convert(TZ)
# Quantiles tous à 0 = non publiés -> manquants
qcols = ["q05", "q25", "q75", "q95"]
zero_q = (df[qcols] == 0).all(axis=1)
df.loc[zero_q, qcols] = np.nan
print(f"Rows with unpublished quantiles (all zero): {zero_q.sum()} "
      f"(first on {df.index[zero_q].min():%Y-%m-%d})" if zero_q.any() else "")
# Pas de 10 ou 15 min -> moyenne horaire (bloc h:00 – h+1:00)
df = df.resample("1h").mean()
print("Data aggregated to hourly means")
df = df.dropna(subset=["generation", "forecast"])
g = df["generation"]

# --- Références naïves ----------------------------------------------------------
day = df.index.normalize()
last_known = g[g.index.hour == DECISION_HOUR - 1]          # bloc 10:00-11:00 de chaque jour
last_known.index = last_known.index.normalize() + pd.Timedelta(days=1)   # -> sert le jour suivant
df["official"] = df["forecast"]
df["persistence"] = last_known.reindex(day).to_numpy()
df["same_hour_D2"] = g.shift(48, freq="h").reindex(df.index)
df["same_hour_D1_LEAK"] = g.shift(24, freq="h").reindex(df.index)

models = ["official", "persistence", "same_hour_D2", "same_hour_D1_LEAK"]
ev = df.dropna(subset=models)
mean_g = ev["generation"].mean()


def scores(x):
    e = ev[x] - ev["generation"]
    return pd.Series({"MAE": e.abs().mean(), "RMSE": np.sqrt((e ** 2).mean()),
                      "bias": e.mean()})


tab = pd.DataFrame({m: scores(m) for m in models}).T
tab["MAE_pct_of_mean"] = 100 * tab["MAE"] / mean_g
best_ref = tab.loc[["persistence", "same_hour_D2"], "MAE"].idxmin()
tab["skill_vs_" + best_ref] = 1 - tab["MAE"] / tab.loc[best_ref, "MAE"]
tab.round(3).to_csv(DATA_PROC / "eval_official.csv")

print(f"Evaluated period: {ev.index.min():%Y-%m-%d} -> {ev.index.max():%Y-%m-%d} "
      f"({len(ev)} hours) | mean generation {mean_g:.0f} MW")
print(tab.round(2).to_string())

eq = ev.dropna(subset=qcols)
cov90 = ((eq["generation"] >= eq["q05"]) & (eq["generation"] <= eq["q95"])).mean()
cov50 = ((eq["generation"] >= eq["q25"]) & (eq["generation"] <= eq["q75"])).mean()
print(f"\nOfficial quantile reliability ({eq.index.min():%Y-%m} -> {eq.index.max():%Y-%m}, "
      f"{len(eq)} h): actual inside [Q5;Q95] {100 * cov90:.1f} % of hours (target 90 %); "
      f"inside [Q25;Q75] {100 * cov50:.1f} % (target 50 %)")
fuite = 1 - tab.loc["same_hour_D1_LEAK", "MAE"] / tab.loc[best_ref, "MAE"]
print(f"Leakage effect: the forbidden 'same hour D-1' baseline looks {100 * fuite:.0f} % better "
      f"than the best honest baseline ({best_ref}).")

monthly = ev.groupby(ev.index.strftime("%Y-%m")).apply(
    lambda s: pd.Series({m: (s[m] - s["generation"]).abs().mean() for m in models}))

# --- Figure ---------------------------------------------------------------------
fig = plt.figure(figsize=(16, 9))
a = fig.add_subplot(2, 1, 1)
last = eq.loc[eq.index.max() - pd.Timedelta(days=14):]       # dernière période AVEC quantiles
a.fill_between(last.index, last["q05"], last["q95"], color="#8fd8de", alpha=0.45,
               label="Official forecast 5–95%")
a.fill_between(last.index, last["q25"], last["q75"], color="#3aa8bf", alpha=0.45,
               label="25–75%")
a.plot(last.index, last["forecast"], "--", color="#1d4a6b", label="Official forecast")
a.plot(last.index, last["generation"], color="black", linewidth=1.4, label="Actual")
a.set_ylabel("Wind generation (MW)")
a.set_title(f"(a) 14 days ending {last.index.max():%d %b %Y} (latest period with official quantiles): "
            "actual vs official forecast")
a.legend(ncol=4, fontsize=9); a.grid(alpha=0.3)

b = fig.add_subplot(2, 2, 3)
for m, st in [("official", "-o"), ("persistence", ":s"), ("same_hour_D2", ":^"), ("same_hour_D1_LEAK", "--x")]:
    b.plot(monthly.index, monthly[m], st, label=m, markersize=4)
b.set_ylabel("MAE (MW)"); b.set_title("(b) Mean absolute error by month")
b.tick_params(axis="x", rotation=60); b.legend(fontsize=9); b.grid(alpha=0.3)

c = fig.add_subplot(2, 2, 4)
c.bar(["[Q5;Q95]", "[Q25;Q75]"], [100 * cov90, 100 * cov50], color="#3aa8bf",
      label="Observed")
c.scatter(["[Q5;Q95]", "[Q25;Q75]"], [90, 50], color="crimson", zorder=3, s=80,
          marker="_", linewidths=3, label="Target")
c.set_ylim(0, 100); c.set_ylabel("% of hours with actual inside the interval")
c.set_title(f"(c) Official interval reliability ({eq.index.min():%m/%Y}–{eq.index.max():%m/%Y})"); c.legend(); c.grid(alpha=0.3, axis="y")
fig.tight_layout()
fig.savefig(FIGS / "phase1_official.png", dpi=110)
print("Figure:", FIGS / "phase1_official.png")
