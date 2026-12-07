# Agentic Headless Blender 5.x Video Rendering Pipeline

A general-purpose, Python-driven **Blender 5.x + FFmpeg** workflow powered by AI Agent Skills. Designed to script, render, composite, and stitch multi-scene 3D animations (vertical `9:16` or landscape `16:9`) headlessly without manually operating the Blender GUI.

## Included Agent Skills (Tracked in Repo)

This repository tracks local skill definitions (`.gemini/skills/` and `.agents/skills/`) so any compatible AI CLI agent immediately understands Blender 5.x API patterns and FFmpeg assembly upon cloning:

* **Blender 5.x Workflows (`EL4CTEO/blender-skills`):**
  * `blender-core`, `blender-scene-setup`, `blender-hardsurface-modeling`, `blender-pbr-materials`, `blender-lighting-lookdev`, `blender-rendering`, `blender-pipeline-automation`, `blender-asset-qa`, plus simulation, animation, geometry-nodes, video-editing, and workflow-recipe skills
* **Video Assembly (`kajisho5/ffmpeg-skill`):**
  * Local FFmpeg commands and workflows for frame-sequence encoding, overlay/HUD compositing, audio muxing, and `ffprobe` output verification

---

## Repository Structure

```text
.
├── .gemini/skills/               # Tracked Blender 5.x & FFmpeg agent skills
├── .agents/skills/               # Cross-agent skill definitions
├── examples/reflow_pipeline/     # Optional reference scripts (if kept in repo)
│   └── scripts/                  # Example modular Blender scenes & FFmpeg assembler
└── .gitignore                    # Excludes heavy renders/, output/, and media binaries
```

---

## Prerequisites

* **Blender 5.2+** (added to system `PATH`)
* **FFmpeg & ffprobe** (added to system `PATH`)
* **Python 3.11+** (`pip install matplotlib numpy pillow`)
* **AI CLI Agent** (Gemini CLI / `agy` / Claude Code / Cursor)

---

## How to Reuse This Pipeline for Any 3D Animation

1. **Clone the repository** and open your AI CLI agent at the repository root.
2. **Structure modular scripts:** Keep shared materials, lighting, and camera helpers in a common module and split each shot into its own scene script (`scene01_*.py`, `scene02_*.py`, etc.).
3. **Verify framing first:** Render 1–2 preview frames per scene before rendering full sequences to confirm lighting, materials, and camera angles.
4. **Render headlessly (`cmd`):**
   ```cmd
   blender -b -P path\to\scene01.py
   ```
5. **Encode and verify final video (`cmd`):**
   ```cmd
   python path\to\assemble_script.py
   ```
   Outputs standard H.264 MP4 (`yuv420p`, `+faststart`) verified with `ffprobe`.