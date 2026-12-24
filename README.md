# Prévision éolienne Turquie — open-source vs prévision officielle

Question : un modèle open-source (modèle de fondation pour séries temporelles,
TSFM) peut-il battre la prévision officielle J+1 de la production éolienne turque ?

## Phases

| Phase | Contenu | État |
|---|---|---|
| 1 | Historique réel + prévision officielle (quantiles), évaluation, test du millésime | ✅ (photo n° 2 à prendre) |
| 2 | Chronos-2 zero-shot sans météo — `04_backtest_chronos.py`, `05_compare.py` ; contrôle du millésime `06_vintage_check.py` (à lancer) | ✅ |
| 3 | Chronos-2 + vent prévu J-2 (ECMWF IFS, Open-Meteo Previous Runs) aux 10 sites éoliens ; variante FUITE ERA5 — `07`, `08 [nwp\|era5_LEAK]`, `09` | ✅ |
| 4 | Vidéo 3 formats (année balayée jour par jour, tableau de scores, carton de fin) — `layout_video.py`, `10_animate.py` | ✅ |
| 5 | Textes LinkedIn / Instagram + notes de vérification — `textes_publication.md` | ✅ |
| 6 | Page web GitHub Pages (`docs/`) — `site_template.html`, `11_build_site.py` | ✅ (en ligne après publication) |
| 7 | Prévision EN DIRECT quotidienne (GitHub Actions) — `12_live_daily.py`, `.github/workflows/daily-forecast.yml`, page `docs/live/` | en test |

## Phase 1 — mode d'emploi

```powershell
python 00_login.py              # TOI : saisie masquée, ticket valable ~2 h
python 01_fetch_wind.py         # historique mois par mois
python 02_evaluate_official.py  # scores + figure
python 03_snapshot_forecast.py  # photo datée ; à RELANCER plus tard pour comparer
```

## Résultats phase 1 (01/2025 → 12/12/2026, 16 711 heures)

| | MAE (MW) | MAE (% prod. moy.) | Biais (MW) | Skill vs persistance |
|---|---|---|---|---|
| Prévision officielle | 775 | 21,0 % | **+348** | **0,47** |
| Persistance (J-1 10–11 h) | 1 466 | 39,8 % | −397 | 0 |
| J-2 même heure | 1 800 | 48,8 % | −21 | −0,23 |
| J-1 même heure (FUITE) | 1 341 | 36,4 % | −11 | 0,08 |

- Production moyenne 3 686 MW. La prévision officielle surestime en moyenne de ~9 %,
  surtout lors des épisodes de vent fort (hypothèse à vérifier : écrêtements / bridages
  du réseau, la prévision estimant la production potentielle).
- Quantiles officiels (périodes où ils sont publiés, 01/2025 → 05/2026) : [Q5;Q95]
  contient le réel 95,8 % du temps (promesse 90 %), [Q25;Q75] 59,9 % (promesse 50 %)
  → intervalles **trop larges** (prévision sous-confiante). Quantiles à 0 (non publiés)
  par intermittence dès le 29/10/2025, systématiquement depuis mai 2026.
- Données : pas de 10 min jusqu'en 04/2026, 15 min ensuite (23:15–23:45 absents chaque jour).
- Fuite : la référence interdite « J-1 même heure » paraît 8 % meilleure que la persistance honnête.
- Millésime : 1re photo le 13/12/2026 23:36 (prévision du 14/12 déjà complète).
  À comparer avec une 2e photo le 14/12 avant 11 h.

## Résultats phase 2 (jours J du 01/01 au 12/12/2026, 8 107 heures, prévision faite à J-1 11 h)

| | MAE (MW) | % prod. moy. | Biais (MW) | Skill vs persistance |
|---|---|---|---|---|
| Officielle EPİAŞ | 763 | 17,2 % | +218 | **0,58** |
| Chronos-2 (médiane, sans météo) | 1 518 | 34,2 % | −229 | 0,17 |
| Persistance | 1 820 | 40,9 % | −593 | 0 |
| J-2 même heure | 2 142 | 48,2 % | −1 | −0,18 |

Probabiliste (3 131 h avec quantiles officiels, 01→05/2026) :
couverture 90 % → officielle 95,8 %, Chronos-2 87,9 % ; couverture 50 % → 62,6 % vs 47,4 % ;
pinball moyenne (Q5,Q25,Q50,Q75,Q95) → officielle 263 MW, Chronos-2 374 MW.
Lecture : sans météo, Chronos-2 est mieux calibré mais deux fois moins précis ;
la prévision officielle utilise des prévisions météo → phase 3 indispensable.
Toutes les sorties console, colonnes et figures sont en anglais depuis la phase 2.

## Résultats phase 3 (01/01 → 12/12/2026, 8 175 h, prévision faite à J-1 11 h)

| | MAE (MW) | Biais (MW) | Skill vs officielle |
|---|---|---|---|
| Chronos-2 + météo observée ERA5 (**FUITE**) | 602 | +28 | +0,21 |
| **Chronos-2 + vent prévu J-2** | **694** | **+4** | **+0,09** |
| Officielle EPİAŞ | 764 | +216 | 0 |
| Chronos-2 sans météo | 1 522 | −228 | −0,99 |
| Persistance | 1 828 | −590 | −1,39 |

**Nuance indispensable (par période)** :
- janv.–avr. 2026 : officielle 837 MW (biais **+738**), Chronos-2 + météo 543 → Chronos gagne nettement ;
- mai–déc. 2026 : officielle **724**, Chronos-2 + météo 776 → **l'officielle est meilleure**.
  Mai 2026 = changement des données EPİAŞ (pas de 15 min, quantiles plus publiés) :
  hypothèse d'un nouveau système de prévision officiel (non vérifiée).
  **Précision (mois par mois)** : en mai seul, Chronos gagne encore (728 vs 1 018) ;
  le retournement commence en **juin**. Découpage retenu pour la vidéo :
  janv.–mai IA 574 vs officielle 873 ; juin–déc. officielle 679 vs IA 787.
  Depuis juin : officielle meilleure en juin, août, oct., nov., déc. ; IA en sept. ; juillet ≈ égalité.
- Officielle corrigée de son biais (biais moyen des 30 jours finissant à J-2, sans fuite) :
  716 MW sur l'année (Chronos 695) ; mai–déc. 723 vs 776.
- Probabiliste (3 131 h, janv.→mai) : pinball officielle 263 MW, Chronos-2 + météo 174 ;
  mais intervalles Chronos un peu trop étroits (couverture 85,8 % pour 90 %, 44,9 % pour 50 %).
- Fuite météo : ERA5 au lieu de la prévision J-2 rend Chronos-2 13 % meilleur (MAE) → résultat gonflé.
- Corrélation horaire vent moyen 10 sites / production : prévision J-2 0,768 ; ERA5 0,774.

Message honnête : un modèle open-source zero-shot + une prévision météo publique fait
**jeu égal** avec la prévision officielle sur 2026 (meilleur quand l'officielle était
biaisée, moins bon depuis mai 2026). Pas « bat l'officielle ».
Millésime (06_vintage_check.py, lancé le 22/12/2026) : la prévision du 14/12 photographiée
le 13/12 à 23 h 36 est identique à l'archive (0 pas modifié sur 93) → pas de révision a posteriori
observée. Reste inconnu : l'heure de publication (avant ou après 11 h J-1 ?) ; une photo
prise vers 10 h 30 un jour J-1 trancherait. Si publiée après 11 h, l'officielle dispose
de plus d'information que Chronos : la comparaison est alors sévère pour Chronos, pas l'inverse.
Limites restantes : une seule photo de millésime ;
une seule année ; 10 sites choisis à la main ; Chronos-2 sur CPU (~20 min par variante).

## Phase 4 — vidéo

`python 10_animate.py --stills` : images de contrôle (figures/phase4_*.png) ;
`python 10_animate.py` : les 3 vidéos dans output/ (`ia_vs_officiel_eolien_<format>.mp4`, ~33 s).
Tous les chiffres affichés sont recalculés à partir des fichiers de la phase 3, sur les
mêmes 8 175 heures que `09_compare_phase3.py`. Textes à l'écran : `config.TEXTS_VIDEO`.

## Phase 6 — page web (GitHub Pages)

`python 11_build_site.py` reconstruit `docs/index.html` (une seule page, données incluses,
s'ouvre aussi par double-clic) + `docs/media/` (vidéo 4x5, image d'attente).
Réglages dans `config.SITE` : `hourly` (inclure ou non les valeurs horaires 2026),
liens GitHub / LinkedIn. Le dépôt n'inclut JAMAIS `data/` (`.gitignore`) : le jeton
EPİAŞ (`data/raw/.epias_tgt`) et les données brutes restent sur le PC.

Mise à jour du site après une modification :
`python 11_build_site.py` puis `git add -A`, `git commit -m "..."`, `git push`.

## Phase 7 — prévision en direct (GitHub Actions)

Chaque jour à ~11 h 20 (Istanbul), GitHub lance `12_live_daily.py` :
1. prévision IA des 24 h du lendemain avec les seules données connues à 11 h
   -> `docs/live/forecasts/<jour>.csv`, enregistré (commit) AVANT le jour prévu :
   l'horodatage Git est la preuve publique d'absence de fuite ;
2. photo de la prévision officielle pour le lendemain à cet instant
   -> `docs/live/official_log.csv` ; un second lancement vers 10 h 30
   (`12_live_daily.py --snapshot-only`, colonne run = check) ne fait que cette photo :
   il répond à « EPİAŞ publie-t-elle avant 11 h ? » ;
3. notation des jours passés -> `docs/live/scores.csv`, `docs/live/live.json` ;
4. page : `docs/live/index.html` (lit live.json).

Différence avec le backtest : pour le futur, la météo est la DERNIÈRE prévision ECMWF
disponible au moment du calcul (le backtest prenait celle d'environ 2 jours avant) :
légitime (elle existe à ce moment-là), un peu plus fraîche.
Identifiants : Secrets GitHub `EPIAS_USERNAME` / `EPIAS_PASSWORD` (Settings > Secrets
and variables > Actions). Sur le PC : `python 00_login.py` puis `python 12_live_daily.py`.
La première prévision d'un jour fait foi : elle n'est jamais écrasée (sauf `--overwrite`).

## Règles anti-fuite (à savoir défendre)

- Prévision du jour J faite la veille à 11 h (`config.DECISION_HOUR`) : aucune donnée
  observée après ce moment.
- « J-1 même heure » est interdit pour les heures ≥ 11 h ; calculé seulement pour
  mesurer l'embellissement qu'une fuite produit.
- Météo en entrée (phase 3) : prévisions ARCHIVÉES (connues la veille), jamais la
  réanalyse ERA5 (= météo observée).
- Millésime : on vérifie si EPİAŞ révise sa prévision après coup (03). Si oui,
  l'historique téléchargé avantage la prévision officielle.

## Glossaire

- **Quantile Q5** : valeur sous laquelle le réel a 5 % de chances de tomber.
  [Q5 ; Q95] doit contenir le réel 90 % du temps : c'est la **fiabilité** (ou calibration).
- **MAE** (erreur absolue moyenne), **RMSE** (racine de l'erreur quadratique moyenne),
  **biais** (erreur moyenne signée).
- **Skill score** = 1 − MAE_modèle / MAE_référence.
- **TSFM** (*Time Series Foundation Model*) : modèle pré-entraîné sur des millions de
  séries (Chronos, TimesFM…), utilisable *zero-shot* (sans réentraînement).
- **Millésime** (*vintage*) : version d'une prévision telle qu'elle existait à un instant donné.

## Source

EPİAŞ Şeffaflık Platformu — service `/v1/renewables/data/res-generation-and-forecast`.
