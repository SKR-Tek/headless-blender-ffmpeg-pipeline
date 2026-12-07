"""Animated Thermal Curve HUD Overlay (450 transparent RGBA PNGs, 1080x620).

Plots a realistic 300-second (5-minute) IPC/JEDEC J-STD-020 SAC305 lead-free
reflow profile across 450 frames (30 fps, 15s playback = 20x timelapse):
  - 0s   (Frame   1): 25C
  - 75s  (Frame 112): 150C  -- end of 1. PREHEAT (~1.7 C/s)
  - 165s (Frame 247): 190C  -- end of 2. SOAK (90s flux activation)
  - 180s (Frame 270): 217C  -- crosses liquidus upward
  - 215s (Frame 322): 245C  -- peak reflow (holds >=240C for ~18s)
  - 245s (Frame 367): 217C  -- crosses liquidus downward (TAL = 65s)
  - 300s (Frame 450): 65C   -- end of 4. COOL (~-2.8 C/s)

Usage:
  python scripts/thermal_curve.py --preview
  python scripts/thermal_curve.py --frames 225,322 --out renders/preview_all
  python scripts/thermal_curve.py --frames 1-450
"""
import argparse
import os

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.collections import LineCollection
from matplotlib.patches import FancyBboxPatch
import numpy as np

TOTAL_FRAMES = 450
CYCLE_SECONDS = 300.0
LIQUIDUS_C = 217.0


def _pchip_eval(x_ctrl, y_ctrl, x_eval):
    """Monotone piecewise cubic Hermite interpolation (pure numpy, C1-smooth, zero overshoot)."""
    n = len(x_ctrl)
    h = np.diff(x_ctrl)
    delta = np.diff(y_ctrl) / h
    d = np.zeros(n, dtype=np.float64)
    for k in range(1, n - 1):
        if delta[k - 1] * delta[k] > 0.0:
            w1 = 2.0 * h[k] + h[k - 1]
            w2 = h[k] + 2.0 * h[k - 1]
            d[k] = (w1 + w2) / (w1 / delta[k - 1] + w2 / delta[k])
        else:
            d[k] = 0.0
    d[0] = ((2.0 * h[0] + h[1]) * delta[0] - h[0] * delta[1]) / (h[0] + h[1])
    if d[0] * delta[0] <= 0.0:
        d[0] = 0.0
    elif abs(d[0]) > 3.0 * abs(delta[0]):
        d[0] = 3.0 * delta[0]
    d[-1] = ((2.0 * h[-1] + h[-2]) * delta[-1] - h[-1] * delta[-2]) / (h[-1] + h[-2])
    if d[-1] * delta[-1] <= 0.0:
        d[-1] = 0.0
    elif abs(d[-1]) > 3.0 * abs(delta[-1]):
        d[-1] = 3.0 * delta[-1]

    y_out = np.empty_like(x_eval, dtype=np.float64)
    for idx, xv in enumerate(x_eval):
        if xv <= x_ctrl[0]:
            y_out[idx] = y_ctrl[0]
            continue
        if xv >= x_ctrl[-1]:
            y_out[idx] = y_ctrl[-1]
            continue
        i = int(np.searchsorted(x_ctrl, xv, side="right")) - 1
        s = (xv - x_ctrl[i]) / h[i]
        h00 = (2 * s**3 - 3 * s**2 + 1)
        h10 = (s**3 - 2 * s**2 + s)
        h01 = (-2 * s**3 + 3 * s**2)
        h11 = (s**3 - s**2)
        y_out[idx] = h00 * y_ctrl[i] + h10 * h[i] * d[i] + h01 * y_ctrl[i + 1] + h11 * h[i] * d[i + 1]
    return y_out


def frame_to_cycle_times():
    """Map frames 1..450 linearly to 0..300s cycle time."""
    return np.linspace(0.0, CYCLE_SECONDS, TOTAL_FRAMES, dtype=np.float64)


def reflow_profile_temps():
    """IPC/JEDEC J-STD-020 SAC305 reflow curve over 0..300s."""
    t_eval = frame_to_cycle_times()
    # Exact control knots ensuring:
    #   0s: 25C | 75s: 150C | 165s: 190C | 180s: 217C | 206..224s: >=240C (peak 245C @ 215s) | 245s: 217C | 300s: 65C
    t_ctrl = np.array([0.0, 75.0, 120.0, 165.0, 180.0, 204.0, 215.0, 224.0, 245.0, 272.0, 300.0], dtype=np.float64)
    y_ctrl = np.array([25.0, 150.0, 174.0, 190.0, 217.0, 241.0, 245.0, 241.0, 217.0, 130.0, 65.0], dtype=np.float64)
    return _pchip_eval(t_ctrl, y_ctrl, t_eval)


def stage_info(t_sec, temp_c):
    if t_sec <= 75.0:
        return "1. PREHEAT", "#38BDF8", "RAMP (~1.7°C/s)"
    if t_sec <= 165.0:
        return "2. SOAK", "#FACC15", "FLUX ACTIVATION"
    if t_sec <= 245.0:
        status = "LIQUIDUS · MELT" if temp_c >= LIQUIDUS_C else "RAMP TO LIQUIDUS"
        return "3. REFLOW", "#FB923C", status
    return "4. COOLING", "#60A5FA", "COOL (~-2.8°C/s)"


def temp_to_rgb(temp_c):
    if temp_c < 150.0:
        u = np.clip((temp_c - 25.0) / 125.0, 0.0, 1.0)
        return (0.22 * (1 - u) + 0.98 * u, 0.74 * (1 - u) + 0.80 * u, 0.97 * (1 - u) + 0.08 * u)
    if temp_c < LIQUIDUS_C:
        u = np.clip((temp_c - 150.0) / (LIQUIDUS_C - 150.0), 0.0, 1.0)
        return (0.98, 0.80 * (1 - u) + 0.45 * u, 0.08 + 0.06 * u)
    u = np.clip((temp_c - LIQUIDUS_C) / 30.0, 0.0, 1.0)
    return (1.0, 0.45 * (1 - u) + 0.16 * u, 0.14 * (1 - u) + 0.04 * u)


def render_hud_frames(frames, out_dir, single_path=None):
    os.makedirs(out_dir, exist_ok=True)
    all_t = frame_to_cycle_times()
    temps = reflow_profile_temps()

    fig = plt.figure(figsize=(10.8, 6.2), dpi=100)
    fig.patch.set_alpha(0.0)

    bg_ax = fig.add_axes([0.0, 0.0, 1.0, 1.0])
    bg_ax.set_xlim(0, 1)
    bg_ax.set_ylim(0, 1)
    bg_ax.axis("off")

    card = FancyBboxPatch(
        (0.035, 0.05), 0.93, 0.90,
        boxstyle="round,pad=0.0,rounding_size=0.045",
        facecolor=(0.043, 0.055, 0.086, 0.86),
        edgecolor=(0.55, 0.65, 0.78, 0.34),
        linewidth=1.6,
        zorder=1,
    )
    bg_ax.add_patch(card)

    highlight = FancyBboxPatch(
        (0.05, 0.92), 0.90, 0.015,
        boxstyle="round,pad=0.0,rounding_size=0.006",
        facecolor=(0.75, 0.88, 1.0, 0.10),
        edgecolor="none",
        zorder=2,
    )
    bg_ax.add_patch(highlight)

    ax = fig.add_axes([0.115, 0.17, 0.81, 0.56])
    ax.set_facecolor((0.02, 0.03, 0.05, 0.45))
    ax.set_xlim(0.0, 300.0)
    ax.set_ylim(15.0, 282.0)

    for sp in ("top", "right"):
        ax.spines[sp].set_visible(False)
    for sp in ("bottom", "left"):
        ax.spines[sp].set_color((0.55, 0.62, 0.72, 0.35))
        ax.spines[sp].set_linewidth(1.0)
    ax.tick_params(colors="#94A3B8", labelsize=10.5)
    ax.set_xticks([0, 75, 165, 245, 300])
    ax.set_xticklabels(["0s", "75s", "165s", "245s", "300s"], fontweight="bold")
    ax.set_yticks([50, 100, 150, 200, 250])
    ax.set_yticklabels(["50°", "100°", "150°", "200°", "250°"])
    ax.grid(True, linestyle=":", linewidth=0.8, color=(0.55, 0.65, 0.80, 0.18))

    stage_bounds = [
        (0.0, 75.0, "1. PREHEAT"),
        (75.0, 165.0, "2. SOAK"),
        (165.0, 245.0, "3. REFLOW"),
        (245.0, 300.0, "4. COOL"),
    ]
    for x0, x1, label in stage_bounds:
        if x0 > 0:
            ax.axvline(x0, color=(0.60, 0.70, 0.85, 0.25), linestyle="--", linewidth=1.0)
        ax.text((x0 + x1) * 0.5, 270.0, label, color="#CBD5E1", fontsize=9.2,
                fontweight="bold", ha="center", va="top", alpha=0.90)

    # 217C Liquidus dashed line
    ax.axhline(LIQUIDUS_C, color="#F97316", linestyle="--", linewidth=1.35, alpha=0.80)
    ax.text(4.0, LIQUIDUS_C + 5.5, "217°C LIQUIDUS", color="#FB923C", fontsize=8.8,
            fontweight="bold", ha="left", va="bottom")

    # Faint full-profile guide curve
    ax.plot(all_t, temps, color=(0.58, 0.68, 0.82, 0.22), linewidth=2.2, zorder=2)

    # Header titles
    bg_ax.text(0.068, 0.858, "REFLOW THERMAL PROFILE", color="#E2E8F0",
               fontsize=14.5, fontweight="bold", ha="left", va="center", family="sans-serif")
    bg_ax.text(0.068, 0.800, "SAC305 LEAD-FREE · 20× TIMELAPSE (300s CYCLE)", color="#94A3B8",
               fontsize=9.3, fontweight="bold", ha="left", va="center", family="sans-serif")

    # Dynamic artists
    lc = LineCollection([], linewidths=3.6, zorder=4)
    ax.add_collection(lc)
    glow_outer = ax.scatter([], [], s=340, alpha=0.22, zorder=6)
    glow_mid = ax.scatter([], [], s=130, alpha=0.48, zorder=7)
    dot_core = ax.scatter([], [], s=36, color="#FFFFFF", zorder=8)
    fill_poly = None
    tal_poly = None

    # TAL badge inside reflow zone above 217C line (shown once cursor passes 180s)
    tal_badge = ax.text(
        212.5, 224.5, "TAL: 65s",
        color="#FED7AA", fontsize=9.0, fontweight="bold",
        ha="center", va="bottom", zorder=9,
        bbox=dict(boxstyle="round,pad=0.25", facecolor=(0.76, 0.25, 0.05, 0.55),
                  edgecolor=(0.98, 0.57, 0.24, 0.70), linewidth=1.0),
    )
    tal_badge.set_visible(False)

    # Top-right digital temperature + stage + live elapsed cycle timer
    txt_temp = bg_ax.text(0.932, 0.865, "", color="#FFFFFF", fontsize=25.0,
                          fontweight="bold", ha="right", va="center", family="monospace")
    txt_stage = bg_ax.text(0.932, 0.805, "", color="#38BDF8", fontsize=9.8,
                           fontweight="bold", ha="right", va="center", family="sans-serif")
    txt_timer = bg_ax.text(0.932, 0.760, "", color="#94A3B8", fontsize=9.5,
                           fontweight="bold", ha="right", va="center", family="monospace")

    out_files = []
    for f in frames:
        tx = all_t[:f]
        ty = temps[:f]
        cur_t = ty[-1]
        cur_x = tx[-1]

        if f >= 2:
            pts = np.column_stack([tx, ty]).reshape(-1, 1, 2)
            segs = np.concatenate([pts[:-1], pts[1:]], axis=1)
            cols = [temp_to_rgb(0.5 * (ty[k] + ty[k + 1])) for k in range(len(ty) - 1)]
            lc.set_segments(segs)
            lc.set_colors(cols)
        else:
            lc.set_segments([])

        if fill_poly is not None:
            fill_poly.remove()
        if tal_poly is not None:
            tal_poly.remove()
            tal_poly = None

        cur_rgb = temp_to_rgb(cur_t)
        fill_poly = ax.fill_between(tx, 15.0, ty, color=(*cur_rgb, 0.14), zorder=3)

        # Shade TAL zone above 217C once cursor passes 180s
        if cur_x >= 180.0:
            mask_tal = (tx >= 180.0) & (tx <= 245.0) & (ty >= LIQUIDUS_C - 0.3)
            if np.any(mask_tal):
                tal_poly = ax.fill_between(tx[mask_tal], LIQUIDUS_C, ty[mask_tal],
                                           color=(0.98, 0.45, 0.10, 0.28), zorder=4)
            tal_badge.set_visible(True)
        else:
            tal_badge.set_visible(False)

        glow_outer.set_offsets([[cur_x, cur_t]])
        glow_outer.set_color([cur_rgb])
        glow_mid.set_offsets([[cur_x, cur_t]])
        glow_mid.set_color([cur_rgb])
        dot_core.set_offsets([[cur_x, cur_t]])

        st_name, st_col, st_sub = stage_info(cur_x, cur_t)
        txt_temp.set_text(f"{cur_t:3.0f}°C")
        txt_temp.set_color(cur_rgb)
        txt_stage.set_text(f"{st_name} · {st_sub}")
        txt_stage.set_color(st_col)
        txt_timer.set_text(f"t = {int(round(cur_x)):3d}s / 300s")

        out_path = single_path if single_path else os.path.join(out_dir, f"frame_{f:04d}.png")
        if os.path.exists(out_path):
            try:
                os.remove(out_path)
            except OSError:
                pass
        fig.savefig(out_path, dpi=100, transparent=True)
        out_files.append(out_path)

    plt.close(fig)
    return out_files


def expand_frames(spec):
    out = []
    for part in spec.split(","):
        part = part.strip()
        if "-" in part:
            a, b = part.split("-", 1)
            out.extend(range(int(a), int(b) + 1))
        elif part:
            out.append(int(part))
    return out


def main():
    p = argparse.ArgumentParser(description="Render Thermal Curve HUD RGBA PNG sequence")
    p.add_argument("--preview", action="store_true", help="Render frame 225 to renders/preview_all/thermal_hud_mid.png")
    p.add_argument("--frames", default="1-450")
    p.add_argument("--out", default="")
    args = p.parse_args()

    if args.preview:
        out_dir = os.path.abspath(args.out or os.path.join("renders", "preview_all"))
        render_hud_frames([225], out_dir, single_path=os.path.join(out_dir, "thermal_hud_mid.png"))
    else:
        out_dir = os.path.abspath(args.out or os.path.join("renders", "thermal_curve"))
        render_hud_frames(expand_frames(args.frames), out_dir)


if __name__ == "__main__":
    main()
