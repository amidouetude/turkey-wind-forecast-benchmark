"""
10_animate.py — Phase 4 : rendu de la vidéo (texte affiché en anglais).

Usage :
    python 10_animate.py             -> tous les formats (config.FORMATS)
    python 10_animate.py 9x16        -> un seul format
    python 10_animate.py --stills    -> quelques images fixes de contrôle (figures/)

Séquence (durées dans config.ANIM) :
  pause au 1er janvier -> balayage de l'année -> pause -> fondu vers le
  tableau de scores (barres qui grandissent) -> pause -> fondu -> carton de fin.

Sortie : output/ia_vs_officiel_eolien_<format>.mp4 (H.264, yuv420p, 30 i/s)
         output/render_log.txt
"""
import shutil
import sys
import time

import matplotlib.pyplot as plt
from matplotlib.animation import FFMpegWriter
import numpy as np

from config import ANIM, FIGS, FORMATS, ROOT
from layout_video import BG, LAYOUTS, VideoFrame, load

OUT = ROOT / "output"
OUT.mkdir(exist_ok=True)
FPS = ANIM["fps"]


def timeline(t_end):
    """Liste d'états (t, board_alpha, grow, end_alpha) — un par image."""
    n = lambda sec: int(round(sec * FPS))
    seq = [(0.0, 0, 0, 0)] * n(ANIM["hold_start"])
    k = n(ANIM["sweep"])
    # vitesse douce au départ et à l'arrivée
    u = np.linspace(0, 1, k)
    seq += [(float(t_end * (3 * a ** 2 - 2 * a ** 3)), 0, 0, 0) for a in u]
    seq += [(t_end, 0, 0, 0)] * n(ANIM["hold_sweep"])
    nf = n(ANIM["fade"])
    seq += [(t_end, (i + 1) / nf, 0, 0) for i in range(nf)]
    ng = n(ANIM["bars_grow"])
    seq += [(t_end, 1, 1.25 * (i + 1) / ng, 0) for i in range(ng)]
    seq += [(t_end, 1, 1.25, 0)] * n(ANIM["hold_board"])
    seq += [(t_end, 1, 1.25, (i + 1) / nf) for i in range(nf)]
    seq += [(t_end, 1, 1.25, 1)] * n(ANIM["hold_end"])
    return seq


def draw(frame, state):
    t, ba, grow, ea = state
    frame.update(t)
    frame.set_board(ba, grow, out=ea)
    frame.set_end(ea)


def render(fmt, data, log):
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        raise SystemExit("ffmpeg not found in PATH")
    plt.rcParams["animation.ffmpeg_path"] = ffmpeg
    frame = VideoFrame(data, fmt)
    seq = timeline(data["t_end"])
    out = OUT / f"ia_vs_officiel_eolien_{fmt}.mp4"
    tmp = OUT / f"_tmp_{fmt}.mp4"           # renommé seulement si le rendu va au bout
    writer = FFMpegWriter(fps=FPS, codec="libx264", bitrate=-1,
                          extra_args=["-pix_fmt", "yuv420p", "-crf", "18", "-preset", "slow"])
    log(f"[{fmt}] {len(seq)} frames -> {len(seq) / FPS:.1f} s")
    t0 = time.time()
    with writer.saving(frame.fig, str(tmp), dpi=100):
        for i, st in enumerate(seq):
            draw(frame, st)
            writer.grab_frame(facecolor=BG)
            if i % 150 == 0:
                log(f"[{fmt}]   frame {i:4d}/{len(seq)}")
    plt.close(frame.fig)
    tmp.replace(out)
    log(f"[{fmt}] done in {time.time() - t0:.0f} s -> {out.name}")


def stills(data, fmts):
    te = data["t_end"]
    shots = {"jan": (40.0, 0, 0, 0), "aug": (230.0, 0, 0, 0), "dec": (te, 0, 0, 0),
             "board": (te, 1, 1.25, 0), "end": (te, 1, 1.25, 1)}
    for fmt in fmts:
        frame = VideoFrame(data, fmt)
        for name, st in shots.items():
            draw(frame, st)
            p = FIGS / f"phase4_{fmt}_{name}.png"
            frame.fig.savefig(p, dpi=100, facecolor=BG)
            print("Saved", p.name)
        plt.close(frame.fig)


if __name__ == "__main__":
    args = sys.argv[1:]
    data = load()
    print(f"{data['n']} hours | MAE official {data['mae']['official']:.1f}, "
          f"AI+wind forecast {data['mae']['chronos2_nwp']:.1f}, leak inflation {data['leak']:.1f}% | "
          + ", ".join(f"{k} {v:.0f}" for k, v in data["end"].items()))
    if "--stills" in args:
        stills(data, [a for a in args if a in LAYOUTS] or FORMATS)
        raise SystemExit
    fmts = args or FORMATS
    bad = [f for f in fmts if f not in LAYOUTS]
    if bad:
        raise SystemExit(f"Unknown format(s): {bad}")
    log_path = OUT / "render_log.txt"
    log_path.write_text("", encoding="utf-8")

    def log(msg):
        print(msg, flush=True)
        with open(log_path, "a", encoding="utf-8") as f:
            f.write(msg + "\n")

    for fmt in fmts:
        render(fmt, data, log)
    log("ALL DONE")
