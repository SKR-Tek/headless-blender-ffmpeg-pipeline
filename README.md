# Agentic Headless Blender 5.x Video Rendering Pipeline

A general-purpose, Python-driven **Blender 5.x + FFmpeg** pipeline powered by AI Agent Skills. Designed to script, render, composite, and stitch multi-scene 3D animations (vertical `9:16` or landscape `16:9`) headlessly without manually operating the Blender GUI.

## Included Agent Skills (Tracked in Repo)

This repository tracks the local skill definitions (`.gemini/skills/` and/or `.agents/skills/`) so any compatible AI CLI agent (`agy`, Gemini CLI, Claude Code, Codex, Cursor) immediately understands Blender 5.x API rules and FFmpeg assembly upon cloning:

* **Blender 5.x Workflows (`EL4CTEO/blender-skills`):**
  * `blender-core` — Headless execution patterns and Blender 5.x API rules
  * `blender-scene-setup` — Units, naming, collections, and asset organization
  * `blender-hardsurface-modeling` — Procedural bevels, booleans, and clean geometry
  * `blender-pbr-materials` — Metallic/dielectric PBR node setups
  * `blender-lighting-lookdev` — Studio lighting, HDRI environments, and rim lights
  * `blender-rendering` — Cycles/EEVEE configuration and batch frame rendering
  * `blender-pipeline-automation` — Multi-scene batch jobs and automated workflows
  * `blender-asset-qa` — Pre-render checks for clipping, normals, and floating parts
* **Video Assembly (`kajisho5/ffmpeg-skill`):**
  * Typed local FFmpeg tools for frame-sequence encoding, HUD/overlay compositing, loudness normalization, and `ffprobe` output verification.

---

## Repository Structure

```text
.
├── .gemini/skills/       # Tracked Blender 5.x & FFmpeg agent skills
├── .agents/skills/       # (If present) Cross-agent skill definitions
├── scripts/              # Working reference implementation (multi-scene 3D animation)
│   ├── pcb_common.py     # Example shared geometry, materials, and lighting module
│   ├── scene01_*.py      # Modular headless Blender scene scripts
│   ├── thermal_curve.py  # Example Matplotlib transparent HUD/graph generator
│   └── assemble_reel.py  # FFmpeg frame-to-MP4 encoder, HUD compositor & stitcher
└── .gitignore            # Excludes heavy renders/, output/, and media binaries
```

---

## Prerequisites

* **Blender 5.2+** (verified on 5.3, added to system `PATH`)
* **FFmpeg & ffprobe** (added to system `PATH`)
* **Python 3.11+** (`pip install matplotlib numpy pillow`)
* **AI CLI Agent** (Gemini CLI / `agy` / Claude Code / Cursor)

*(Optional: If you want to reinstall or update the tracked skills manually on another machine, run:)*
```cmd
npx @el4cteo/blender-skills --agent gemini --project . --skills blender-core,blender-scene-setup,blender-hardsurface-modeling,blender-pbr-materials,blender-lighting-lookdev,blender-rendering,blender-pipeline-automation,blender-asset-qa
npx skills add kajisho5/ffmpeg-skill -a gemini-cli
```

---

## How to Reuse This Pipeline for Any 3D Animation

1. **Clone the repo** and open your AI CLI agent at the repository root.
2. **Design modular scenes:** Keep shared materials, lighting, and camera rigs in one common helper module (like `scripts/pcb_common.py`) and split each shot into its own `scripts/sceneXX_*.py` file.
3. **Preview before full renders:** Always render 1–2 key check frames per scene first to verify framing, lighting, and alignment before committing to full frame sequences.
4. **Render headlessly (CMD):**
   ```cmd
   blender -b -P scripts\scene01_hook.py
   ```
   *(Each script outputs numbered PNG frames into `renders/sceneXX/`.)*
5. **Generate optional 2D HUDs / overlays:**
   ```cmd
   python scripts\thermal_curve.py
   ```
6. **Encode and stitch the final video:**
   ```cmd
   python scripts\assemble_reel.py
   ```
   Final video is written to `output/` (`libx264`, `yuv420p`, `+faststart`, verified via `ffprobe`).