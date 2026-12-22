"""
11_build_site.py — Phase 6 : construit la page web du projet (GitHub Pages).

Lit les résultats des phases 1–3, calcule tout ce que la page affiche, et
l'injecte dans site_template.html -> docs/index.html (une seule page, données
incluses : elle s'ouvre aussi par double-clic, sans serveur).
GitHub Pages publie le dossier docs/ tel quel.

Usage : python 11_build_site.py
Sorties : docs/index.html, docs/media/ (vidéo 4x5 + image d'attente, figure), docs/.nojekyll

Option SITE_HOURLY (config.py) : True = la page contient les valeurs horaires
2026 (production réelle, prévision officielle, IA) pour le graphique zoomable ;
False = seulement des moyennes journalières et des erreurs (moins de données
EPİAŞ republiées).
"""
import json
import shutil
import subprocess
from datetime import date

import numpy as np
import pandas as pd

from config import DATA_PROC, EVAL_END, FIGS, ROOT, SITE, TZ
from layout_video import load

DOCS = ROOT / "docs"
MEDIA = DOCS / "media"
MEDIA.mkdir(parents=True, exist_ok=True)

d = load()                      # même échantillon (8 175 h) que 09 et la vidéo

# --- Séries horaires de l'IA avec ses quantiles (bande 5–95 %) -----------------
w = pd.read_csv(DATA_PROC / "wind_hourly.csv", index_col=0)
w.index = pd.to_datetime(w.index, utc=True).tz_convert(TZ)
w = w[["generation", "forecast"]].resample("1h").mean()
ai = pd.read_csv(DATA_PROC / "fc_chronos2_nwp.csv")
ai.index = pd.to_datetime(ai.pop("ts"), utc=True).dt.tz_convert(TZ)
h = w.join(ai[["q05", "q50", "q95"]], how="inner")
t0 = d["t0"]
hours = t0 + pd.to_timedelta(d["th"] - 1 / 24, unit="D")    # heures de l'échantillon
h = h.reindex(hours.round("h")).dropna()
assert len(h) == d["n"], (len(h), d["n"])

r0 = lambda a: [None if not np.isfinite(x) else int(round(x)) for x in a]

data = {
    "updated": date.today().isoformat(),
    "eval_end": EVAL_END,
    "n_hours": d["n"],
    "mean_gen": round(float(h["generation"].mean())),
    "mae": {k: round(float(v), 1) for k, v in d["mae"].items()},
    "split": {k: round(float(v)) for k, v in d["end"].items()},
    "leak_pct": round(float(d["leak"]), 1),
    "site": SITE,
}

# erreurs mensuelles (MW)
e = pd.DataFrame({"official": (h["forecast"] - h["generation"]).abs(),
                  "ai": (h["q50"] - h["generation"]).abs()}, index=h.index)
m = e.groupby(e.index.month).mean()
data["monthly"] = {"month": [pd.Timestamp(2026, i, 1).strftime("%b") for i in m.index],
                   "official": r0(m["official"]), "ai": r0(m["ai"])}

# moyennes journalières (GW, 2 décimales)
day = h.resample("1D").mean().dropna()
data["daily"] = {"date": [f"{x:%Y-%m-%d}" for x in day.index],
                 "actual": [round(v / 1000, 2) for v in day["generation"]],
                 "official": [round(v / 1000, 2) for v in day["forecast"]],
                 "ai": [round(v / 1000, 2) for v in day["q50"]]}

if SITE["hourly"]:
    data["hourly"] = {"t": [f"{x:%Y-%m-%d %H:00}" for x in h.index],
                      "actual": r0(h["generation"]), "official": r0(h["forecast"]),
                      "ai": r0(h["q50"]), "lo": r0(h["q05"]), "hi": r0(h["q95"])}

# probabiliste : on reprend le tableau de la phase 3 (mêmes heures)
ev = pd.read_csv(DATA_PROC / "eval_phase3.csv", index_col=0)
data["prob"] = {k: {"cov90": round(float(ev.loc[k, "coverage_90_pct"]), 1),
                    "cov50": round(float(ev.loc[k, "coverage_50_pct"]), 1),
                    "pinball": round(float(ev.loc[k, "pinball_MW"]))}
                for k in ["official", "chronos2_nwp"]}

# --- Page ---------------------------------------------------------------------
tpl = (ROOT / "site_template.html").read_text(encoding="utf-8")
blob = json.dumps(data, separators=(",", ":"), ensure_ascii=False).replace("</", "<\\/")
html = tpl.replace("/*__DATA__*/null", blob)
assert html != tpl, "placeholder /*__DATA__*/null not found in the template"
(DOCS / "index.html").write_text(html, encoding="utf-8")
(DOCS / ".nojekyll").write_text("", encoding="utf-8")   # GitHub Pages : servir tel quel

# médias : vidéo 4x5 et tableau de scores
for src in [ROOT / "output" / "ia_vs_officiel_eolien_4x5.mp4", FIGS / "phase3_scoreboard.png"]:
    if src.exists():
        shutil.copy2(src, MEDIA / src.name)
    else:
        print("Missing (skipped):", src.name)

# image d'attente de la vidéo (une image à 12 s), via ffmpeg
vid = MEDIA / "ia_vs_officiel_eolien_4x5.mp4"
if vid.exists() and shutil.which("ffmpeg"):
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", "12", "-i", str(vid), "-frames:v", "1",
                    "-q:v", "4", str(MEDIA / "video_poster.jpg")], check=True)

kb = (DOCS / "index.html").stat().st_size / 1024
print(f"Site built: docs/index.html ({kb:.0f} KB), {d['n']} hours, "
      f"hourly data {'included' if SITE['hourly'] else 'NOT included'}")
