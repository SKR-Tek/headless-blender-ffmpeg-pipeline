"""Assemble the complete 60-second vertical reel (1080x1920 @ 30fps, 1,800 frames).

Encodes each scene's PNG sequence to MP4 (compositing Scene 4's thermal curve HUD
onto the lower third of Scene 4), stitches Scenes 1-5 in order, muxes
assets/voiceover.mp3 if present (otherwise generates a silent audio track), and
outputs output/final_reflow_reel.mp4.

Usage:
  python scripts/assemble_reel.py                 # Encode & stitch existing renders/
  python scripts/assemble_reel.py --render-all    # Run full Blender + matplotlib batch first, then assemble
"""
import argparse
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RENDERS_DIR = os.path.join(ROOT, "renders")
OUTPUT_DIR = os.path.join(ROOT, "output")
SCRIPTS_DIR = os.path.join(ROOT, "scripts")


def run_cmd(cmd, desc):
    print(f"[assemble] {desc}: {' '.join(cmd)}")
    subprocess.run(cmd, check=True)


def check_sequence(folder, expected_count):
    if not os.path.isdir(folder):
        raise FileNotFoundError(f"Missing render directory: {folder}")
    pngs = sorted(f for f in os.listdir(folder) if f.startswith("frame_") and f.endswith(".png"))
    if len(pngs) < expected_count:
        raise RuntimeError(f"{folder} has {len(pngs)} PNGs, expected {expected_count}")
    return len(pngs)


def encode_scene_mp4(png_pattern, out_mp4):
    os.makedirs(os.path.dirname(out_mp4), exist_ok=True)
    run_cmd([
        "ffmpeg", "-y",
        "-framerate", "30",
        "-i", png_pattern,
        "-c:v", "libx264",
        "-crf", "20",
        "-pix_fmt", "yuv420p",
        "-movflags", "+faststart",
        out_mp4,
    ], f"Encode {os.path.basename(out_mp4)}")


def encode_scene04_with_hud(oven_pattern, hud_pattern, out_mp4):
    os.makedirs(os.path.dirname(out_mp4), exist_ok=True)
    run_cmd([
        "ffmpeg", "-y",
        "-framerate", "30", "-i", oven_pattern,
        "-framerate", "30", "-i", hud_pattern,
        "-filter_complex", "[0:v][1:v]overlay=0:H-h-30:format=auto[v]",
        "-map", "[v]",
        "-c:v", "libx264",
        "-crf", "20",
        "-pix_fmt", "yuv420p",
        "-movflags", "+faststart",
        out_mp4,
    ], "Composite Scene 4 + Thermal HUD -> MP4")


def run_full_renders():
    runner = os.path.join(ROOT, ".gemini", "skills", "blender-core", "scripts", "run_in_blender.py")
    jobs = [
        ([sys.executable, runner, os.path.join(SCRIPTS_DIR, "scene02_stencil.py"), "--", "--frames", "1-360"], "Render Scene 2 (360 frames)"),
        ([sys.executable, runner, os.path.join(SCRIPTS_DIR, "scene03_tweezers.py"), "--", "--frames", "1-450"], "Render Scene 3 (450 frames)"),
        ([sys.executable, runner, os.path.join(SCRIPTS_DIR, "scene04_oven.py"), "--", "--frames", "1-450"], "Render Scene 4 Oven (450 frames)"),
        ([sys.executable, os.path.join(SCRIPTS_DIR, "thermal_curve.py"), "--frames", "1-450"], "Render Thermal Curve HUD (450 frames)"),
        ([sys.executable, runner, os.path.join(SCRIPTS_DIR, "scene05_outro.py"), "--", "--frames", "1-450"], "Render Scene 5 Outro (450 frames)"),
    ]
    for cmd, desc in jobs:
        run_cmd(cmd, desc)


def main():
    p = argparse.ArgumentParser(description="Assemble full 60s reflow reel MP4")
    p.add_argument("--render-all", action="store_true", help="Run Scenes 2-5 + thermal curve renders before assembling")
    args = p.parse_args()

    if args.render_all:
        run_full_renders()

    # Verify all PNG sequences exist
    check_sequence(os.path.join(RENDERS_DIR, "scene01_hook"), 90)
    check_sequence(os.path.join(RENDERS_DIR, "scene02"), 360)
    check_sequence(os.path.join(RENDERS_DIR, "scene03"), 450)
    check_sequence(os.path.join(RENDERS_DIR, "scene04"), 450)
    check_sequence(os.path.join(RENDERS_DIR, "thermal_curve"), 450)
    check_sequence(os.path.join(RENDERS_DIR, "scene05"), 450)

    os.makedirs(OUTPUT_DIR, exist_ok=True)
    clips = [
        os.path.join(OUTPUT_DIR, "scene01_hook.mp4"),
        os.path.join(OUTPUT_DIR, "scene02_stencil.mp4"),
        os.path.join(OUTPUT_DIR, "scene03_tweezers.mp4"),
        os.path.join(OUTPUT_DIR, "scene04_oven.mp4"),
        os.path.join(OUTPUT_DIR, "scene05_outro.mp4"),
    ]

    encode_scene_mp4(os.path.join(RENDERS_DIR, "scene01_hook", "frame_%04d.png"), clips[0])
    encode_scene_mp4(os.path.join(RENDERS_DIR, "scene02", "frame_%04d.png"), clips[1])
    encode_scene_mp4(os.path.join(RENDERS_DIR, "scene03", "frame_%04d.png"), clips[2])
    encode_scene04_with_hud(
        os.path.join(RENDERS_DIR, "scene04", "frame_%04d.png"),
        os.path.join(RENDERS_DIR, "thermal_curve", "frame_%04d.png"),
        clips[3],
    )
    encode_scene_mp4(os.path.join(RENDERS_DIR, "scene05", "frame_%04d.png"), clips[4])

    concat_txt = os.path.join(OUTPUT_DIR, "concat_list.txt")
    with open(concat_txt, "w", encoding="utf-8") as fh:
        for c in clips:
            fh.write(f"file '{c.replace(os.sep, '/')}'\n")

    final_mp4 = os.path.join(OUTPUT_DIR, "final_reflow_reel.mp4")
    voiceover = os.path.join(ROOT, "assets", "voiceover.mp3")

    if os.path.exists(voiceover):
        run_cmd([
            "ffmpeg", "-y",
            "-f", "concat", "-safe", "0", "-i", concat_txt,
            "-i", voiceover,
            "-c:v", "libx264", "-crf", "20", "-pix_fmt", "yuv420p",
            "-c:a", "aac", "-b:a", "192k", "-shortest",
            "-movflags", "+faststart",
            final_mp4,
        ], "Stitch Scenes 1-5 + voiceover.mp3 -> final_reflow_reel.mp4")
    else:
        run_cmd([
            "ffmpeg", "-y",
            "-f", "concat", "-safe", "0", "-i", concat_txt,
            "-f", "lavfi", "-t", "60", "-i", "anullsrc=channel_layout=stereo:sample_rate=48000",
            "-c:v", "libx264", "-crf", "20", "-pix_fmt", "yuv420p",
            "-c:a", "aac", "-b:a", "128k", "-shortest",
            "-movflags", "+faststart",
            final_mp4,
        ], "Stitch Scenes 1-5 + silent audio -> final_reflow_reel.mp4")

    print(f"Done! Final reel written to {final_mp4}")


if __name__ == "__main__":
    main()
