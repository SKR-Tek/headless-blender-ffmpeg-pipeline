# Agentic Headless Blender 5.x Video Rendering Pipeline

A general-purpose, Python-driven **Blender 5.x + FFmpeg** pipeline designed to build, light, shade, render, composite, and encode multi-scene 3D animations headlessly via AI coding agents and command-line automation—without manually clicking through the Blender GUI for every iteration.

Whether your project targets **vertical short-form video (`9:16`, `1080x1920`, `30 fps`)** for Reels/Shorts or **widescreen (`16:9`, `1920x1080` / `3840x2160`)** product/explainer sequences, this repository gives an AI CLI agent (`agy`, Gemini CLI, Claude Code, Codex, Cursor) structured domain skills and a modular scripting layout so it can produce repeatable, verified renders.

---

## Table of Contents

1. [Core Philosophy & Architecture](#core-philosophy--architecture)
2. [Included Agent Skills (Tracked in Git)](#included-agent-skills-tracked-in-git)
3. [Repository Structure](#repository-structure)
4. [Prerequisites & Environment Setup](#prerequisites--environment-setup)
5. [Standardized Project & File Conventions](#standardized-project--file-conventions)
6. [End-to-End Workflow (From Concept to Final MP4)](#end-to-end-workflow-from-concept-to-final-mp4)
7. [Adapting the Pipeline to Any New 3D Project](#adapting-the-pipeline-to-any-new-3d-project)
8. [Rendering, Lookdev & Quality Assurance Best Practices](#rendering-lookdev--quality-assurance-best-practices)
9. [Troubleshooting Common Issues](#troubleshooting-common-issues)

---

## Core Philosophy & Architecture

Traditional GUI-driven 3D rendering breaks down under iteration: manual viewport tweaks are hard to reproduce, scene changes get lost across `.blend` copies, and stitching frames + overlays + audio by hand slows down turnaround.

This pipeline separates concerns into deterministic layers:

* **Agent Skills (`.gemini/skills/` & `.agents/skills/`):** Encapsulate Blender 5.x Python API idioms, scene hygiene, hard-surface modeling, PBR shader construction, HDRI/studio lighting, Cycles/EEVEE rendering rules, asset QA checks, and FFmpeg encoding/compositing patterns.
* **Shared Project Module (`common.py` / project helper):** Holds reusable procedural geometry builders, PBR materials, camera rigs, world/HDRI setup, and render configuration so every scene shares consistent lookdev.
* **Modular Scene Scripts (`scene01_*.py`, `scene02_*.py`, ...):** Each shot or sequence is an independent, reproducible headless Blender script that writes numbered PNG frames to `renders/sceneXX/`.
* **2D HUD / Overlay Generators (Optional):** Python scripts (`matplotlib`, `Pillow`, `cairo`, etc.) that generate transparent (`RGBA`) data overlays, callouts, timers, or graphs aligned to the target frame rate and resolution.
* **Assembly & Mastering Script (`assemble_*.py`):** Uses FFmpeg (`ffmpeg` + `ffprobe`) to convert PNG frame sequences into mezzanine/final video, composite transparent overlays, mix audio/SFX, normalize loudness, apply `yuv420p` + `+faststart` web compatibility, and verify stream metadata.

---

## Included Agent Skills (Tracked in Git)

All skill folders are committed directly in the repository so any teammate or AI agent cloning the repo immediately has full domain context without guessing APIs or flags.

### 1. Blender 5.x Workflows (`EL4CTEO/blender-skills`)

Located under `.gemini/skills/` (and mirrored/referenced in `.agents/skills/`):

| Skill Folder | Focus Area & Capabilities |
|---|---|
| `blender-core` | Headless execution (`blender -b -P script.py`), scene reset/cleanliness, Blender 5.x `bpy` conventions, math/transforms, and safe script structure. |
| `blender-scene-setup` | Metric scale/units, collection hierarchies, object naming standards, camera framing, focal lengths, and clean scene organization. |
| `blender-hardsurface-modeling` | Procedural/scripted hard-surface geometry, bevels, edge creasing, booleans, arrays, and clean topology for mechanical/industrial/product subjects. |
| `blender-geometry-nodes` | Procedural node-tree creation and parameter driving via Python for instancing, arrays, modifiers, and dynamic geometry. |
| `blender-pbr-materials` | Physically based shader node graphs (`Principled BSDF`), metallic vs. dielectric workflows, roughness/normal maps, emission, and glass/coat setups. |
| `blender-lighting-lookdev` | Studio lighting rigs, HDRI environment maps, key/fill/rim light ratios, light linking/isolation, and lookdev calibration. |
| `blender-animation` | Keyframing, interpolation/easing curves, procedural motion drivers, camera paths, and multi-part mechanical/object animation. |
| `blender-simulation` | Physics and simulation setups where applicable, deterministic caching/seeding, and stable frame stepping. |
| `blender-rendering` | Cycles vs. EEVEE configuration, sample counts, denoising, color management (`AgX` / Filmic), resolution/aspect ratios, and PNG output settings. |
| `blender-pipeline-automation` | Batch scene execution, CLI arguments/environment variables, manifest/config-driven renders, and repeatable multi-scene pipelines. |
| `blender-asset-qa` | Automated inspection checks before full renders: bounding-box overlap/clipping, floating parts, origin placement, scale/normals, and missing resources. |
| `blender-video-editing` | Blender Video Sequence Editor (VSE) strip/sequencer operations when needed alongside external FFmpeg assembly. |
| `blender-workflow-recipes` | End-to-end recipes combining modeling, shading, lighting, animation, and rendering into cohesive production sequences. |

### 2. FFmpeg Video Assembly (`kajisho5/ffmpeg-skill`)

Provides structured FFmpeg workflows and commands for:

* Assembling image sequences (`frame_%04d.png`) into MP4 at exact frame rates (`30 fps`, `60 fps`, etc.).
* Overlaying transparent PNG/video HUDs, titles, or picture-in-picture layers with `filter_complex`.
* Muxing voice, background music (with sidechain/volume ducking), and sound effects cleanly.
* Encoding delivery-safe H.264 (`libx264`, `-crf 18`, `-pix_fmt yuv420p`, `-movflags +faststart`) and validating streams with `ffprobe`.

---

## Repository Structure

```text
.
├── .gemini/skills/               # Tracked Blender 5.x & FFmpeg skills (Gemini / agy)
├── .agents/skills/               # Tracked cross-agent skill definitions
├── examples/
│   └── reflow_pipeline/
│       └── scripts/              # Reference multi-scene 3D + HUD + FFmpeg example
│           ├── pcb_common.py     # Shared procedural geometry, materials & lighting
│           ├── scene01_hook.py   # Scene 1 render script
│           ├── scene02_stencil.py
│           ├── scene03_tweezers.py
│           ├── scene04_oven.py
│           ├── scene05_outro.py
│           ├── thermal_curve.py# Animated transparent HUD/chart generator
│           └── assemble_reel.py# FFmpeg frame stitching, HUD overlay & muxing
├── .gitignore                    # Ignores heavy renders/, output/, caches & raw media
└── README.md                     # This documentation
```

> **Note on Ignored Folders:** Large generated outputs (`renders/`, `output/`, `assets/`, `*.mp4`, `*.png`, `*.blend1`, `__pycache__/`) are excluded via `.gitignore` so the repository stays fast to clone and review.

---

## Prerequisites & Environment Setup

### Required Software

1. **Blender 5.2+ (tested on Blender 5.3)**
   * Install Blender and add its installation folder (e.g., `C:\Program Files\Blender Foundation\Blender 5.3\`) to your Windows **System PATH**.
2. **FFmpeg & ffprobe**
   * Install a full FFmpeg build (including `ffmpeg.exe` and `ffprobe.exe`) and add its `bin\` directory to **System PATH**.
3. **Python 3.11+**
   * Used for overlay/HUD generation, FFmpeg orchestration scripts, and local tooling.
   * Install common Python dependencies:
     ```cmd
     pip install matplotlib numpy pillow
     ```
4. **AI CLI Agent (Optional but Recommended)**
   * Such as `agy`, Gemini CLI, Claude Code, Codex, or Cursor—launched at the **repository root** so `.gemini/skills/` and `.agents/skills/` are automatically discovered.

### Verification Commands (`cmd`)

Run these checks in Command Prompt (`cmd`) to confirm your environment is ready:

```cmd
blender --version
ffmpeg -version
ffprobe -version
python --version
python -c "import matplotlib, numpy, PIL; print('Python deps OK')"
```

### Reinstalling or Updating Skills (If Needed)

If you ever want to refresh the tracked skills from upstream on a new machine:

```cmd
npx @el4cteo/blender-skills --agent gemini --project . --skills blender-core,blender-scene-setup,blender-hardsurface-modeling,blender-pbr-materials,blender-lighting-lookdev,blender-rendering,blender-pipeline-automation,blender-asset-qa
npx skills add kajisho5/ffmpeg-skill -a gemini-cli
```

---

## Standardized Project & File Conventions

Following consistent naming and folder rules keeps multi-scene renders predictable for both humans and AI agents:

* **Resolution & Frame Rate:** Declare target resolution (e.g., `1080x1920` for `9:16` vertical or `1920x1080` for `16:9` horizontal) and `fps` (e.g., `30`) in a single shared config/module rather than hardcoding different values in every script.
* **Frame Numbering:** Export frames with zero-padded indices (`frame_0001.png`, `frame_0002.png`, ...) into dedicated per-scene folders such as `renders/scene01/frame_####.png`.
* **1-Based vs. 0-Based Alignment:** Keep start/end frame ranges and `ffmpeg -start_number` explicit so there are no off-by-one frame drops or duplicate frames at scene boundaries.
* **Clean Scene Reset:** Start headless scene scripts from a clean empty scene (or deterministic procedural builder) so re-running a script never duplicates lights, cameras, or meshes.
* **Non-Destructive Iteration:** Keep raw renders in `renders/`, intermediate compositions in `work/` (if used), and final deliverables in `output/`.

---

## End-to-End Workflow (From Concept to Final MP4)

### Step 1: Open Your AI Agent at the Repo Root

Launch your terminal and AI agent from the root of this repository so it loads the Blender 5.x and FFmpeg skills automatically.

### Step 2: Build Shared Scene Helpers & Modular Scene Scripts

* Put shared materials, HDRI/area lighting, camera helpers, and common geometry in a shared module (see `examples/reflow_pipeline/scripts/pcb_common.py` as a pattern).
* Write one script per shot/segment (`scene01_*.py`, `scene02_*.py`, ...) with clear frame ranges, camera motion, and animation curves.

### Step 3: Run a Fast Single-Frame / Keyframe Check First

Before rendering a 150- or 300-frame sequence, render a single representative frame (e.g., mid-action or hero angle) to verify framing, lighting balance, materials, and absence of clipping:

```cmd
blender -b -P examples\reflow_pipeline\scripts\scene01_hook.py
```

*(Tip: During lookdev/framing checks, temporarily use lower samples or a single check frame in your scene script, then restore full sequence settings for the final render.)*

### Step 4: Generate 2D Overlays / HUDs (If Your Sequence Uses Them)

Run any overlay or telemetry script to produce transparent `RGBA` frames/assets:

```cmd
python examples\reflow_pipeline\scripts\thermal_curve.py
```

### Step 5: Assemble, Composite & Encode the Final Video

Run your assembly script to stitch scene renders, layer overlays/audio, encode H.264, and verify output streams with `ffprobe`:

```cmd
python examples\reflow_pipeline\scripts\assemble_reel.py
```

---

## Adapting the Pipeline to Any New 3D Project

You do **not** need electronics or PCB scenes to use this repository. To create a brand-new animation (e.g., mechanical assembly, architectural walkthrough, 3D icon/logo motion, product showcase, or scientific visualization):

1. **Create a new project folder** (for example, `projects\robot_arm\` or `my_animation\`), keeping `.gemini/skills/`, `.agents/skills/`, and `.gitignore` intact at the repo root.
2. **Create a shared module (`scene_common.py`):**
   * Set your target resolution (`1080x1920` or `1920x1080`), frame rate (`30`), and color management (`AgX`).
   * Define reusable PBR materials (brushed metal, matte polymer, glass, emissive accents) and your lighting rig.
3. **Create modular scene scripts (`scene01_intro.py`, `scene02_detail.py`, ...):**
   * Import `scene_common.py`, construct or import geometry (`.glb`, `.fbx`, `.obj`, `.stl`, or procedural meshes), animate objects/cameras, and render PNG frames to `renders/<project>/sceneXX/`.
4. **Create a project assembler (`assemble.py`):**
   * Stitch each scene's PNG sequence into clip segments, apply transitions/overlays/audio via FFmpeg, concatenate into `output/<project>_final.mp4`, and print `ffprobe` verification stats (width, height, fps, duration, codecs, bitrate).

---

## Rendering, Lookdev & Quality Assurance Best Practices

* **Use `blender-asset-qa` principles before batch renders:** Verify objects sit cleanly on surfaces (no unintended floating gaps or interpenetration), normals point outward, scales are applied cleanly where needed, and cameras have unobstructed sightlines.
* **Match aspect ratio to delivery format:** Ensure camera sensor/resolution (`1080x1920` vs. `1920x1080`) and focal length prevent awkward cropping of hero subjects or UI/HUD elements.
* **Balance render speed vs. visual quality:** Use denoising (`OpenImageDenoise` when available) and sensible sample counts during iteration; only push high sample counts on final hero shots.
* **Always encode for broad playback compatibility:** Use `-c:v libx264`, `-crf 18` (adjust `16–22` as needed), `-pix_fmt yuv420p`, and `-movflags +faststart` for MP4 deliverables so browsers, mobile devices, and social platforms play them smoothly.
* **Verify every output with `ffprobe`:** Never assume an encode succeeded without checking frame count, duration, dimensions, and audio/video streams.

---

## Troubleshooting Common Issues

* **`'blender'` or `'ffmpeg'` is not recognized as an internal or external command:**
  * Add Blender and FFmpeg (`bin\`) folders to your Windows **System PATH** and open a **new** Command Prompt (`cmd`) window so environment variables reload.
* **Headless Blender script fails on GUI-only operators or context assumptions:**
  * Ensure scripts run with `blender -b -P <script.py>` and avoid operators that require an active 3D Viewport or UI area context when data-block / `bpy.data` / `Scene.render` APIs work directly.
* **Missing frames or wrong frame order during FFmpeg encoding:**
  * Check that Blender's output naming pattern matches FFmpeg's input pattern (for example, `frame_%04d.png` vs. `0001.png`) and verify `-start_number` matches the first rendered frame index.
* **Video plays with green/corrupted frames or won't preview in some players:**
  * Confirm `-pix_fmt yuv420p` is set on H.264 exports.
* **Git push rejected (`fetch first` / non-fast-forward):**
  * If the remote repository was initialized with a file (like a README) and you are establishing your initial commit history, run `git push -u origin main --force` (only when overwriting an unshared initial commit).