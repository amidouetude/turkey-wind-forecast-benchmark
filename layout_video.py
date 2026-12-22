"""
layout_video.py — Phase 4 : mise en page de la vidéo (3 scènes dans UNE figure).

Scène 1 : un curseur parcourt 2026 jour par jour.
    (a) production éolienne moyenne journalière : réelle, officielle, IA ;
    compteurs : erreur moyenne horaire (MAE) cumulée depuis le 1er janvier ;
    (b) MAE par mois (les barres du mois en cours grandissent en direct).
Scène 2 : tableau de scores annuel (barres horizontales qui grandissent),
    dont la variante avec FUITE (météo observée), hachurée.
Scène 3 : carton de fin.

Principe (comme les projets précédents) : on dessine tout une fois ;
update(...) ne modifie que ce qui bouge. Les courbes complètes sont tracées
dès le début mais "masquées" par un rectangle de découpe (clip) qui s'élargit
avec le curseur : rien du futur n'est visible.

Toutes les valeurs affichées sont calculées ici à partir des fichiers de la
phase 3, sur EXACTEMENT les mêmes heures que 09_compare_phase3.py.
"""
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import Rectangle
from matplotlib.transforms import Bbox, TransformedBbox
import numpy as np
import pandas as pd

from config import AUTHOR, DATA_PROC, DECISION_HOUR, EVAL_END, EVAL_START, TEXTS_VIDEO as TX, TZ

BG, INK, INK2, GRID = "#0f1117", "#e8e8ea", "#9a9ca5", "#3a3d4a"   # charte de la série
C_OFF = "#f2b33d"      # prévision officielle (orange)
C_AI = "#5fd0e0"       # IA + prévision de vent (cyan)
C_ACT = "#e8e8ea"      # production réelle
C_LEAK = "#e0645a"     # variante avec fuite
C_DIM = "#6b6f7c"      # modèles de référence faibles

plt.rcParams["font.family"] = ["Segoe UI", "DejaVu Sans"]
MONTHS = "JFMAMJJASOND"


def load():
    """Même échantillon que 09_compare_phase3.py (toutes prévisions présentes)."""
    w = pd.read_csv(DATA_PROC / "wind_hourly.csv", index_col=0)
    w.index = pd.to_datetime(w.index, utc=True).tz_convert(TZ)
    w = w[["generation", "forecast"]].resample("1h").mean().rename(columns={"forecast": "official"})
    g = w["generation"]
    last_known = g[g.index.hour == DECISION_HOUR - 1]
    last_known.index = last_known.index.normalize() + pd.Timedelta(days=1)
    w["persistence"] = last_known.reindex(w.index.normalize()).to_numpy()
    for name in ["chronos2", "chronos2_nwp", "chronos2_era5_LEAK"]:
        fc = pd.read_csv(DATA_PROC / f"fc_{name}.csv")
        fc.index = pd.to_datetime(fc.pop("ts"), utc=True).dt.tz_convert(TZ)
        w = w.join(fc["q50"].rename(name), how="inner")
    w = w.loc[pd.Timestamp(EVAL_START, tz=TZ):pd.Timestamp(EVAL_END, tz=TZ) + pd.Timedelta(hours=23)]
    d = w.dropna()
    y = d["generation"]
    err = {m: (d[m] - y).abs() for m in ["official", "chronos2_nwp", "chronos2",
                                          "persistence", "chronos2_era5_LEAK"]}
    mae = {m: e.mean() for m, e in err.items()}

    # Temps "continu" : t = nombre de jours depuis le 1er janvier (0 -> 346)
    t0 = pd.Timestamp(EVAL_START, tz=TZ)
    th = ((d.index - t0) / pd.Timedelta(days=1)).to_numpy() + 1 / 24   # fin de chaque heure
    day = d.resample("1D").mean().dropna()
    td = ((day.index - t0) / pd.Timedelta(days=1)).to_numpy() + 0.5     # milieu du jour
    jun = pd.Timestamp("2026-06-01", tz=TZ)
    p1, p2 = d.index < jun, d.index >= jun
    out = dict(
        n=len(d), t_end=float(th[-1]), t0=t0,
        th=th, cum_off=np.cumsum(err["official"].to_numpy()),
        cum_ai=np.cumsum(err["chronos2_nwp"].to_numpy()),
        month=d.index.month.to_numpy(),
        e_off=err["official"].to_numpy(), e_ai=err["chronos2_nwp"].to_numpy(),
        td=td, act=day["generation"].to_numpy() / 1000,
        off=day["official"].to_numpy() / 1000, ai=day["chronos2_nwp"].to_numpy() / 1000,
        mae=mae,
        end=dict(ai1=err["chronos2_nwp"][p1].mean(), off1=err["official"][p1].mean(),
                 ai2=err["chronos2_nwp"][p2].mean(), off2=err["official"][p2].mean(),
                 gain=100 * (1 - mae["chronos2_nwp"] / mae["official"])),
        leak=100 * (1 - mae["chronos2_era5_LEAK"] / mae["chronos2_nwp"]),
    )
    # Début de chaque mois en jours (pour les graduations et les barres)
    out["m_start"] = np.array([(pd.Timestamp(f"2026-{m:02d}-01", tz=TZ) - t0) / pd.Timedelta(days=1)
                               for m in range(1, 13)])
    return out


# Positions en fractions de la figure. 9x16 : contenu dans les zones sûres
# d'Instagram (~250 px masqués en haut, ~380 px en bas).
LAYOUTS = {
    "4x5": dict(size=(10.8, 13.5), k=1.0, title=0.965, sub=0.925, date=0.885,
                a=[0.08, 0.60, 0.80, 0.215], c_head=0.535, c_lab=0.505, c_num=0.475,
                b=[0.08, 0.075, 0.80, 0.30], credits=0.012,
                board=[0.40, 0.33, 0.46, 0.40], b_head=0.84, b_sub=0.805, b_note=0.24,
                end=dict(head=0.80, l1=0.725, l2=0.68, n3=0.56, t3=0.47, foot=0.385,
                         name=0.25, role=0.215)),
    "9x16": dict(size=(10.8, 19.2), k=1.08, title=0.86, sub=0.835, date=0.805,
                 a=[0.08, 0.60, 0.80, 0.16], c_head=0.555, c_lab=0.535, c_num=0.513,
                 b=[0.08, 0.255, 0.80, 0.185], credits=0.205,
                 board=[0.42, 0.43, 0.44, 0.27], b_head=0.78, b_sub=0.755, b_note=0.37,
                 end=dict(head=0.76, l1=0.71, l2=0.68, n3=0.60, t3=0.54, foot=0.48,
                          name=0.39, role=0.367)),
    "1x1": dict(size=(10.8, 10.8), k=0.86, title=0.968, sub=0.922, date=0.874,
                a=[0.08, 0.565, 0.80, 0.235], c_head=0.495, c_lab=0.462, c_num=0.425,
                b=[0.08, 0.06, 0.80, 0.25], credits=0.008,
                board=[0.40, 0.26, 0.46, 0.46], b_head=0.86, b_sub=0.815, b_note=0.15,
                end=dict(head=0.83, l1=0.745, l2=0.69, n3=0.56, t3=0.45, foot=0.345,
                         name=0.20, role=0.155)),
}


def _style(ax, k):
    ax.set_facecolor(BG)
    ax.tick_params(colors=INK2, labelsize=11 * k, length=0)
    ax.grid(axis="y", color=GRID, linewidth=0.8)
    ax.set_axisbelow(True)
    for s in ax.spines.values():
        s.set_visible(False)


def smooth(a):
    a = float(np.clip(a, 0, 1))
    return a * a * (3 - 2 * a)


class VideoFrame:
    def __init__(self, data, fmt="4x5"):
        self.d = d = data
        L = self.L = LAYOUTS[fmt]
        k = self.k = L["k"]
        fig = self.fig = plt.figure(figsize=L["size"], dpi=100, facecolor=BG)
        fig.text(0.5, L["title"], TX["title"], color=INK, fontsize=31 * k,
                 fontweight="bold", ha="center", va="top")
        fig.text(0.5, L["sub"], TX["subtitle"], color=INK2, fontsize=14.5 * k,
                 ha="center", va="top")
        self.t_date = fig.text(0.5, L["date"], "", color=INK, fontsize=24 * k,
                               fontweight="bold", ha="center", va="top")
        xmax = d["m_start"][-1] + 31

        # --- (a) production journalière -------------------------------------
        ax = self.ax_a = fig.add_axes(L["a"])
        _style(ax, k)
        # boîte de découpe en coordonnées de données : [x0, y0] -> [curseur, y1]
        self.clip_bb = Bbox([[-5, -5], [0, 50]])
        clip = TransformedBbox(self.clip_bb, ax.transData)
        f = ax.fill_between(d["td"], 0, d["act"], color=C_ACT, alpha=0.10, linewidth=0)
        # la production réelle est tracée PAR-DESSUS les deux prévisions
        lo, = ax.plot(d["td"], d["off"], color=C_OFF, linewidth=1.5, alpha=0.9)
        li, = ax.plot(d["td"], d["ai"], color=C_AI, linewidth=1.5, alpha=0.9)
        la, = ax.plot(d["td"], d["act"], color=C_ACT, linewidth=1.1, zorder=3)
        for art in (f, la, lo, li):
            art.set_clip_box(clip)
        self.cursor_a = ax.axvline(0, color=INK2, linewidth=0.8, alpha=0.6)
        ymax = np.ceil(max(d["act"].max(), d["off"].max(), d["ai"].max()) / 2) * 2
        ax.set_xlim(0, xmax)
        ax.set_ylim(0, ymax)
        ax.set_xticks(d["m_start"] + 15)
        ax.set_xticklabels(list(MONTHS))
        ax.set_yticks(np.arange(0, ymax + 0.1, 4))
        ax.set_title(TX["panel_a"], color=INK2, fontsize=12.5 * k, loc="left", pad=6)
        # étiquettes directes à droite, qui suivent la fin de chaque courbe
        self.tags = [ax.text(0, 0, TX[lab], color=c, fontsize=11 * k, va="center",
                             fontweight="bold", clip_on=False)
                     for lab, c in (("lab_actual", C_ACT), ("lab_off", C_OFF), ("lab_ai", C_AI))]
        self.series = [d["act"], d["off"], d["ai"]]

        # --- compteurs --------------------------------------------------------
        fig.text(0.5, L["c_head"], TX["counter_head"], color=INK2, fontsize=13 * k,
                 ha="center", va="center")
        fig.text(0.27, L["c_lab"], TX["counter_off"], color=C_OFF, fontsize=14 * k,
                 ha="center", va="center", fontweight="bold")
        fig.text(0.73, L["c_lab"], TX["counter_ai"], color=C_AI, fontsize=14 * k,
                 ha="center", va="center", fontweight="bold")
        self.n_off = fig.text(0.27, L["c_num"], "", color=INK, fontsize=34 * k,
                              ha="center", va="center", fontweight="bold")
        self.n_ai = fig.text(0.73, L["c_num"], "", color=INK, fontsize=34 * k,
                             ha="center", va="center", fontweight="bold")

        # --- (b) MAE mensuelle --------------------------------------------------
        ax = self.ax_b = fig.add_axes(L["b"])
        _style(ax, k)
        x = np.arange(12)
        self.bars_off = ax.bar(x - 0.2, np.zeros(12), width=0.38, color=C_OFF)
        self.bars_ai = ax.bar(x + 0.2, np.zeros(12), width=0.38, color=C_AI)
        ax.set_xlim(-0.6, 11.6)
        ax.set_ylim(0, 1320)
        ax.set_yticks([0, 400, 800])
        ax.set_xticks(x)
        ax.set_xticklabels(list(MONTHS))
        ax.set_title(TX["panel_b"], color=INK2, fontsize=12.5 * k, loc="left", pad=6)
        self.t_twist = ax.text(8.0, 1310, TX["twist"], color=C_OFF, fontsize=12.5 * k,
                               ha="center", va="top", alpha=0, linespacing=1.3)
        # sommes et comptes par mois pour les barres "en direct"
        self.m_idx = d["month"] - 1

        fig.text(0.5, L["credits"], TX["credits"], color=INK2, fontsize=8.6 * min(k, 1),
                 ha="center", va="bottom")

        # --- Scène 2 : tableau de scores -----------------------------------------
        self.veil = fig.add_artist(Rectangle((0, 0), 1, 1, transform=fig.transFigure,
                                             color=BG, alpha=0, zorder=10))
        txt = dict(ha="center", va="center", zorder=11, alpha=0)
        self.board_txt = [
            fig.text(0.5, L["b_head"], TX["board_head"], color=INK, fontsize=30 * k,
                     fontweight="bold", **txt),
            fig.text(0.5, L["b_sub"], TX["board_sub"].format(n=d["n"]), color=INK2,
                     fontsize=14 * k, **txt),
        ]
        self.t_note = fig.text(0.5, L["b_note"], TX["board_note"].format(leak=d["leak"]),
                               color=C_LEAK, fontsize=16 * k, linespacing=1.4, **txt)
        ax = self.ax_c = fig.add_axes(L["board"], zorder=11)
        ax.set_facecolor("none")
        ax.set_axis_off()
        rows = TX["board_rows"]
        self.board_val = np.array([d["mae"][m] for m, _ in rows])
        cols = {"persistence": C_DIM, "chronos2": C_DIM, "official": C_OFF,
                "chronos2_nwp": C_AI, "chronos2_era5_LEAK": BG}
        ypos = np.arange(len(rows))[::-1]
        self.board_bars = ax.barh(ypos, np.zeros(len(rows)), height=0.62,
                                  color=[cols[m] for m, _ in rows])
        leak_bar = self.board_bars[-1]
        leak_bar.set_edgecolor(C_LEAK)
        leak_bar.set_hatch("///")
        leak_bar.set_linewidth(1.5)
        plt.rcParams["hatch.color"] = C_LEAK
        self.board_lab, self.board_num = [], []
        vmax = self.board_val.max()
        for (m, lab), yy in zip(rows, ypos):
            c = C_LEAK if "LEAK" in m else (INK if m in ("official", "chronos2_nwp") else INK2)
            self.board_lab.append(ax.text(-0.03 * vmax, yy, lab, color=c, fontsize=13 * k,
                                          ha="right", va="center", alpha=0, linespacing=1.15,
                                          fontweight="bold" if c != INK2 else "normal"))
            self.board_num.append(ax.text(0, yy, "", color=INK, fontsize=14 * k,
                                          ha="left", va="center", alpha=0, fontweight="bold"))
        ax.set_xlim(0, vmax * 1.22)
        ax.set_ylim(-0.6, len(rows) - 0.4)
        self.ax_c.set_visible(False)

        # --- Scène 3 : carton de fin ------------------------------------------------
        E, nb = L["end"], d["end"]
        self.veil2 = fig.add_artist(Rectangle((0, 0), 1, 1, transform=fig.transFigure,
                                              color=BG, alpha=0, zorder=20))
        txt = dict(ha="center", va="center", zorder=21, alpha=0)
        self.end_items = [
            fig.text(0.5, E["head"], TX["end_head"], color=INK, fontsize=34 * k,
                     fontweight="bold", **txt),
            fig.text(0.5, E["l1"], TX["end_l1"].format(**nb), color=C_AI, fontsize=19 * k, **txt),
            fig.text(0.5, E["l2"], TX["end_l2"].format(**nb), color=C_OFF, fontsize=19 * k, **txt),
            fig.text(0.5, E["n3"], TX["end_n3"].format(**nb), color=INK, fontsize=64 * k,
                     fontweight="bold", **txt),
            fig.text(0.5, E["t3"], TX["end_t3"].format(**nb), color=INK, fontsize=17 * k,
                     linespacing=1.35, **txt),
            fig.text(0.5, E["foot"], TX["end_foot"], color=INK2, fontsize=11 * k,
                     linespacing=1.5, **txt),
            fig.text(0.5, E["name"], AUTHOR["name"], color=INK, fontsize=22 * k,
                     fontweight="bold", **txt),
            fig.text(0.5, E["role"], AUTHOR["role"], color=INK2, fontsize=14 * k, **txt),
        ]

    # ------------------------------------------------------------------------
    def update(self, t):
        """Scène 1 : t = jours écoulés depuis le 1er janvier (0 -> t_end)."""
        d = self.d
        self.clip_bb.set_points(np.array([[-5.0, -5.0], [t, 50.0]]))
        self.cursor_a.set_xdata([t, t])
        date = d["t0"] + pd.Timedelta(days=min(t, d["t_end"] - 1e-3))
        self.t_date.set_text(f"{date:%a %d %b %Y}")
        ymax = self.ax_a.get_ylim()[1]
        j = int(np.searchsorted(d["td"], t, side="right")) - 1
        ys = [s[j] if j >= 0 else np.nan for s in self.series]
        # éviter que les trois étiquettes se chevauchent : écart minimal
        order = np.argsort(ys)
        pos = np.array(ys, dtype=float)
        gap = 0.075 * ymax
        for a, b in zip(order[:-1], order[1:]):
            if pos[b] - pos[a] < gap:
                pos[b] = pos[a] + gap
        for tag, yy in zip(self.tags, pos):
            tag.set_visible(j >= 0)
            tag.set_position((min(t, d["td"][-1]) + 4, yy))

        n = int(np.searchsorted(d["th"], t, side="right"))
        if n > 0:
            self.n_off.set_text(f"{d['cum_off'][n - 1] / n:,.0f}")
            self.n_ai.set_text(f"{d['cum_ai'][n - 1] / n:,.0f}")
        else:
            self.n_off.set_text("–")
            self.n_ai.set_text("–")

        mi = self.m_idx[:n]
        so = np.bincount(mi, weights=d["e_off"][:n], minlength=12)
        sa = np.bincount(mi, weights=d["e_ai"][:n], minlength=12)
        cnt = np.bincount(mi, minlength=12)
        for i in range(12):
            ho = so[i] / cnt[i] if cnt[i] else 0
            ha = sa[i] / cnt[i] if cnt[i] else 0
            self.bars_off[i].set_height(ho)
            self.bars_ai[i].set_height(ha)
        # le message "retournement" apparaît début août
        self.t_twist.set_alpha(smooth((t - d["m_start"][7]) / 6))

    def set_board(self, alpha, grow, out=0.0):
        """alpha : apparition du tableau ; out : disparition (carton de fin)."""
        self.veil.set_alpha(0.97 * alpha)
        alpha = alpha * (1 - out)
        self.ax_c.set_visible(alpha > 0)
        for it in self.board_txt:
            it.set_alpha(alpha)
        g = smooth(grow)
        for i, (bar, v) in enumerate(zip(self.board_bars, self.board_val)):
            # les barres grandissent l'une après l'autre (décalage 0,12)
            gi = smooth((grow - 0.12 * i) / 0.52)
            bar.set_width(v * gi)
            bar.set_alpha(alpha)
            self.board_lab[i].set_alpha(alpha)
            self.board_num[i].set_alpha(alpha if gi > 0.98 else 0)
            self.board_num[i].set_text(f"{v:,.0f} MW")
            self.board_num[i].set_x(v * gi + 0.02 * self.board_val.max())
        self.t_note.set_alpha(alpha * smooth((grow - 1.0) / 0.25))

    def set_end(self, alpha):
        self.veil2.set_alpha(0.9 * alpha)
        for it in self.end_items:
            it.set_alpha(alpha)
