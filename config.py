"""
config.py — Projet "Prévision éolienne Turquie" : un modèle open-source peut-il
battre la prévision officielle de la production éolienne turque ?

Tout ce qu'on peut vouloir changer est ici ; les scripts ne se modifient pas.
"""
from pathlib import Path

ROOT = Path(__file__).resolve().parent
DATA_RAW = ROOT / "data" / "raw"
DATA_PROC = ROOT / "data" / "processed"
VINTAGES = DATA_RAW / "vintages"          # "photos" datées de la prévision officielle
FIGS = ROOT / "figures"
for d in (DATA_RAW, DATA_PROC, VINTAGES, FIGS):
    d.mkdir(parents=True, exist_ok=True)

TZ = "Europe/Istanbul"                    # UTC+3, sans changement d'heure

# Historique téléchargé (téléchargement mois par mois)
HIST_START = "2025-01-01"
HIST_END = "2026-12-12"                   # dernier jour COMPLET disponible

# Heure de décision "day-ahead" : la prévision pour le jour J est supposée
# faite la veille (J-1) avant cette heure (clôture du marché J-1 vers midi).
# Toute donnée observée APRÈS ce moment est interdite au modèle (fuite).
DECISION_HOUR = 11                        # dernière heure observée : J-1 10:00–11:00

# --- Phase 2 : modèle de fondation Chronos-2, zero-shot (sans météo) ----------
MODEL_ID = "amazon/chronos-2"
# Période évaluée (jours J prévus) : 2026, jusqu'au dernier jour complet
EVAL_START = "2026-01-01"
EVAL_END = "2026-12-12"
# Longueur de l'historique montré au modèle à chaque prévision (heures)
CONTEXT_LEN = 2048                        # ≈ 85 jours
# Quantiles demandés : les mêmes que la prévision officielle (+ médiane)
QUANTILES = [0.05, 0.25, 0.5, 0.75, 0.95]
BATCH = 32                                # nombre de prévisions calculées ensemble

# --- Phase 3 : prévisions météo en entrée (variables externes de Chronos-2) ---
# 10 provinces où se concentre le parc éolien (Égée + Marmara) ; un point par
# province (point intérieur, voir projet carte_turquie_energie).
SITES = [("Aydin", 37.7323, 28.0576), ("Balikesir", 39.8038, 27.9825),
         ("Edirne", 41.2961, 26.6956), ("Kirklareli", 41.6597, 27.5052),
         ("Manisa", 38.7462, 28.0938), ("Mugla", 36.9465, 28.6454),
         ("Tekirdag", 41.0734, 27.3899), ("Canakkale", 39.9635, 26.8428),
         ("Istanbul", 41.2732, 28.4836), ("Izmir", 38.6001, 27.0209)]
# Prévision météo SANS fuite : Open-Meteo "Previous Runs", modèle ECMWF IFS 0,25°,
# valeur prévue ~2 jours avant chaque heure (suffixe _previous_day2) : pour toute
# heure du jour J, le calcul correspondant est publié au plus tard vers J-1 5 h,
# donc avant la décision de 11 h. (previous_day1 serait une fuite pour les heures
# de fin de journée.)
NWP_MODEL = "ecmwf_ifs025"
NWP_VAR = "wind_speed_100m_previous_day2"
# Période couverte : assez tôt pour remplir le contexte de 2 048 h avant janvier 2026
COV_START = "2025-08-01"

# --- Phase 4 : vidéo (textes affichés en anglais) ----------------------------
FORMATS = ["4x5", "9x16", "1x1"]
# Durées en secondes ; fps = images par seconde
ANIM = {"fps": 30, "hold_start": 1.5, "sweep": 15.0, "hold_sweep": 1.5,
        "fade": 0.6, "bars_grow": 2.5, "hold_board": 4.5, "hold_end": 6.0}
AUTHOR = {"name": "Amidou Maiga",
          "role": "M.Sc. Energy Systems Engineering · Erciyes University"}
TEXTS_VIDEO = {
    "title": "Open-Source AI vs the Official Forecast",
    "subtitle": "Turkey's wind power, forecast one day ahead  ·  2026",
    "panel_a": "Daily average wind generation (GW)",
    "lab_actual": "actual", "lab_off": "official", "lab_ai": "AI",
    "counter_head": "Average error so far (hourly, MW)",
    "counter_off": "Official forecast (EPİAŞ)",
    "counter_ai": "Open-source AI + wind forecast",
    "panel_b": "Average error by month (MW) · lower is better",
    "twist": "From June, the official forecast\nwins most months",
    "board_head": "Whole-year average error",
    "board_sub": "{n:,} hours · lower is better",
    "board_rows": [("persistence", "Repeat yesterday's\nlast hour"),
                   ("chronos2", "AI, no weather"),
                   ("official", "Official forecast\n(EPİAŞ)"),
                   ("chronos2_nwp", "AI + wind forecast"),
                   ("chronos2_era5_LEAK", "AI + OBSERVED weather\n(leak: not known yet)")],
    "board_note": "Feeding the AI weather it could not have known\nmakes it look {leak:.0f}% better than it really is.",
    "end_head": "A draw, not a knockout.",
    "end_l1": "Jan–May · AI wins: {ai1:.0f} vs {off1:.0f} MW",
    "end_l2": "Jun–Dec · official wins: {off2:.0f} vs {ai2:.0f} MW",
    "end_n3": "−{gain:.0f}%",
    "end_t3": "whole-year error of the AI vs the official forecast,\nwith zero training on Turkish data",
    "end_foot": ("Chronos-2 (Amazon, open source), zero-shot · ECMWF wind forecast at 10 wind-farm provinces\n"
                 "Forecasts issued the day before at 11:00 (Istanbul) · error = mean absolute error"),
    "credits": ("Data: EPİAŞ Transparency Platform · Weather: Open-Meteo.com (ECMWF IFS, previous runs; ERA5) · "
                "Model: Chronos-2"),
}

# --- Phase 6 : page web (GitHub Pages) -----------------------------------------
# hourly : True = valeurs horaires 2026 incluses dans la page (graphique zoomable)
# repo / linkedin : liens affichés en haut de la page (None = pas de lien)
SITE = {"hourly": True,
        "author": "Amidou Maiga",
        "role": "M.Sc. Energy Systems Engineering, Erciyes University",
        "repo": "https://github.com/amidouetude/turkey-wind-forecast-benchmark",
        "linkedin": "https://www.linkedin.com/in/amidou-maiga-etude"}
