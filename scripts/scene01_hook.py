"""Scene 1 (The Hook, 0:00-0:03): Vertical Reel 1080x1920 @ 30fps (90 frames, BLENDER_EEVEE).

Shot A (Frames 1-45):
  Close-up macro of a hard-surface soldering iron tip approaching tiny 0402 SMD
  resistors on a green/dark PCB pad with slight hand-tremor jitter and a dull,
  uneven solder bridge between two pins.

Shot B (Frames 46-90):
  Hard cut to a gleaming, matte-black professionally reflowed PCB (imports
  assets/board.pcb3d if present, otherwise generates a detailed procedural black
  PCB with ENIG gold pads, a QFP-48 MCU, and clean 0402 arrays) with 3-point
  studio rim lighting and a smooth macro push-in across mirror-finish silver
  solder joints.

Usage (headless Blender 5.x):
  blender -b --factory-startup --python-exit-code 1 -P scripts/scene01_hook.py -- --preview
  blender -b --factory-startup --python-exit-code 1 -P scripts/scene01_hook.py -- --frames 1-90
  blender -b --factory-startup --python-exit-code 1 -P scripts/scene01_hook.py -- --build-only --save-blend scratch/scene01.blend
"""
import argparse
import math
import os
import sys
import zipfile

import bmesh
import bpy
import numpy as np
from mathutils import Euler, Matrix, Vector


# ---------------------------------------------------------------------------
# Helpers: Collections, UVs, Geometry, Textures
# ---------------------------------------------------------------------------

def clear_scene():
    """Reset the startup scene to a clean empty state."""
    bpy.ops.wm.read_factory_settings(use_empty=True)


def ensure_collection(name, parent=None):
    col = bpy.data.collections.get(name)
    if col is None:
        col = bpy.data.collections.new(name)
    parent = parent or bpy.context.scene.collection
    if col.name not in parent.children:
        parent.children.link(col)
    return col


def link_object(ob, col):
    for c in list(ob.users_collection):
        c.objects.unlink(ob)
    col.objects.link(ob)
    return ob


def box_project_uvs(bm, scale=40.0):
    """Assign deterministic, non-zero triplanar box UVs in [0, 1] to every bmesh face."""
    uv_layer = bm.loops.layers.uv.verify()
    for f in bm.faces:
        n = f.normal
        ax, ay, az = abs(n.x), abs(n.y), abs(n.z)
        for loop in f.loops:
            co = loop.vert.co
            if az >= ax and az >= ay:
                u, v = co.x * scale, co.y * scale
            elif ax >= ay and ax >= az:
                u, v = co.y * scale, co.z * scale
            else:
                u, v = co.x * scale, co.z * scale
            # Keep inside [0.02, 0.98] for clean QA bounds
            loop[uv_layer].uv = (
                (u % 0.96) + 0.02,
                (v % 0.96) + 0.02,
            )


def planar_top_uvs(bm, half_w, half_h):
    """Assign [0, 1] UVs mapped directly to board X/Y extents (triplanar on vertical sides)."""
    uv_layer = bm.loops.layers.uv.verify()
    for f in bm.faces:
        n = f.normal
        use_top = abs(n.z) >= 0.5
        for loop in f.loops:
            co = loop.vert.co
            if use_top:
                u = (co.x / (2.0 * half_w)) + 0.5
                v = (co.y / (2.0 * half_h)) + 0.5
            else:
                u = ((co.x + co.y) / (2.0 * half_w)) % 0.96 + 0.02
                v = (co.z / (0.0032)) % 0.96 + 0.02
            loop[uv_layer].uv = (max(0.001, min(0.999, u)), max(0.001, min(0.999, v)))


def finalize_bmesh(bm, name, col, mat=None, smooth=True, uv_scale=40.0, board_uv=None):
    """Clean, UV-unwrap, compute normals, and convert a bmesh into a scene Mesh object."""
    bmesh.ops.remove_doubles(bm, verts=bm.verts[:], dist=1e-6)
    bmesh.ops.dissolve_degenerate(bm, edges=bm.edges[:], dist=1e-7)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])
    if board_uv is not None:
        planar_top_uvs(bm, board_uv[0], board_uv[1])
    else:
        box_project_uvs(bm, scale=uv_scale)

    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    if smooth:
        me.polygons.foreach_set("use_smooth", [True] * len(me.polygons))
    me.validate()
    me.update()

    ob = bpy.data.objects.new(name, me)
    link_object(ob, col)
    if mat is not None:
        ob.data.materials.append(mat)
    return ob


def add_rounded_box(bm, center, size, bevel=0.0, bevel_segs=2, mat_index=0):
    """Create a manifold box with optional edge bevel inside an existing bmesh."""
    cx, cy, cz = center
    sx, sy, sz = size
    ret = bmesh.ops.create_cube(bm, size=1.0)
    verts = ret["verts"]
    for v in verts:
        v.co.x = v.co.x * sx + cx
        v.co.y = v.co.y * sy + cy
        v.co.z = v.co.z * sz + cz

    vset = set(verts)
    faces = [f for f in bm.faces if all(v in vset for v in f.verts)]
    for f in faces:
        f.material_index = mat_index

    if bevel > 0.0:
        edges = [e for e in bm.edges if all(v in vset for v in e.verts)]
        bmesh.ops.bevel(
            bm,
            geom=edges,
            offset=min(bevel, min(sx, sy, sz) * 0.35),
            segments=bevel_segs,
            affect="EDGES",
            profile=0.5,
            clamp_overlap=True,
        )
    return vset


def add_weighted_normal(ob, angle_deg=35.0):
    """Add Smooth by Angle + Weighted Normal for crisp hard-surface shading."""
    mod_wn = ob.modifiers.new("WeightedNormal", "WEIGHTED_NORMAL")
    mod_wn.mode = "FACE_AREA"
    mod_wn.keep_sharp = True
    mod_wn.weight = 50
    # Mark sharp edges above angle_deg in mesh data
    me = ob.data
    bm = bmesh.new()
    bm.from_mesh(me)
    thresh = math.radians(angle_deg)
    sharp_indices = [e.index for e in bm.edges if e.calc_face_angle(0.0) > thresh]
    bm.free()
    if sharp_indices:
        sh = me.attributes.get("sharp_edge") or me.attributes.new("sharp_edge", "BOOLEAN", "EDGE")
        for idx in sharp_indices:
            sh.data[idx].value = True


def key_hide_render(ob, visible_start, visible_end):
    """Keyframe hide_render with CONSTANT interpolation for hard shot cuts."""
    for f, hide in ((1, visible_start > 1), (visible_start, False), (visible_end + 1, True)):
        if 1 <= f <= 90:
            ob.hide_render = hide
            ob.keyframe_insert("hide_render", frame=f)
    if ob.animation_data and ob.animation_data.action:
        slot = ob.animation_data.action_slot
        if slot:
            from bpy_extras import anim_utils
            cb = anim_utils.action_ensure_channelbag_for_slot(ob.animation_data.action, slot)
            for fc in cb.fcurves:
                for kp in fc.keyframe_points:
                    kp.interpolation = "CONSTANT"


# ---------------------------------------------------------------------------
# Procedural PCB Texture Generator (numpy -> packed Blender Image)
# ---------------------------------------------------------------------------

def make_image_from_numpy(name, arr_rgba, colorspace="sRGB"):
    """Create a packed Blender Image from a float32 HxWx4 array (bottom-up)."""
    h, w, _ = arr_rgba.shape
    img = bpy.data.images.new(name, width=w, height=h, alpha=True, float_buffer=False)
    img.colorspace_settings.name = colorspace
    img.pixels.foreach_set(np.clip(arr_rgba, 0.0, 1.0).ravel())
    img.pack()
    return img


def draw_rect(img, x0, y0, x1, y1, color):
    h, w, _ = img.shape
    ix0, ix1 = max(0, int(round(x0 * w))), min(w, int(round(x1 * w)))
    iy0, iy1 = max(0, int(round(y0 * h))), min(h, int(round(y1 * h)))
    if ix1 > ix0 and iy1 > iy0:
        img[iy0:iy1, ix0:ix1] = color


def draw_line_norm(img, p0, p1, thickness_px, color):
    """Rasterize an anti-aliased line segment in normalized [0,1] coords."""
    h, w, _ = img.shape
    x0, y0 = p0[0] * w, p0[1] * h
    x1, y1 = p1[0] * w, p1[1] * h
    dx, dy = x1 - x0, y1 - y0
    length = math.hypot(dx, dy)
    if length < 1e-4:
        return
    r = max(1.0, thickness_px * 0.5)
    minx = max(0, int(min(x0, x1) - r - 2))
    maxx = min(w, int(max(x0, x1) + r + 3))
    miny = max(0, int(min(y0, y1) - r - 2))
    maxy = min(h, int(max(y0, y1) + r + 3))
    if maxx <= minx or maxy <= miny:
        return
    yy, xx = np.mgrid[miny:maxy, minx:maxx]
    t = np.clip(((xx - x0) * dx + (yy - y0) * dy) / (length * length), 0.0, 1.0)
    px = x0 + t * dx
    py = y0 + t * dy
    dist = np.hypot(xx - px, yy - py)
    alpha = np.clip(r + 0.75 - dist, 0.0, 1.0)
    col = np.array(color, dtype=np.float32)
    dst = img[miny:maxy, minx:maxx]
    img[miny:maxy, minx:maxx] = dst * (1.0 - alpha[..., None]) + col * alpha[..., None]


def draw_circle_norm(img, center, radius_px, color, ring_thickness_px=None):
    h, w, _ = img.shape
    cx, cy = center[0] * w, center[1] * h
    r = radius_px
    pad = r + 3
    minx, maxx = max(0, int(cx - pad)), min(w, int(cx + pad + 1))
    miny, maxy = max(0, int(cy - pad)), min(h, int(cy + pad + 1))
    if maxx <= minx or maxy <= miny:
        return
    yy, xx = np.mgrid[miny:maxy, minx:maxx]
    dist = np.hypot(xx - cx, yy - cy)
    if ring_thickness_px is None:
        alpha = np.clip(r + 0.75 - dist, 0.0, 1.0)
    else:
        inner = r - ring_thickness_px
        a_out = np.clip(r + 0.75 - dist, 0.0, 1.0)
        a_in = np.clip(dist - (inner - 0.75), 0.0, 1.0)
        alpha = a_out * a_in
    col = np.array(color, dtype=np.float32)
    dst = img[miny:maxy, minx:maxx]
    img[miny:maxy, minx:maxx] = dst * (1.0 - alpha[..., None]) + col * alpha[..., None]


# Clean 5x7 stroke font for crisp silkscreen & IC laser-etched markings (coords in [0..4] x [0..6])
GLYPHS = {
    "A": [((0, 0), (0, 4)), ((0, 4), (2, 6)), ((2, 6), (4, 4)), ((4, 4), (4, 0)), ((0, 2.5), (4, 2.5))],
    "C": [((4, 5), (3, 6)), ((3, 6), (1, 6)), ((1, 6), (0, 5)), ((0, 5), (0, 1)), ((0, 1), (1, 0)), ((1, 0), (3, 0)), ((3, 0), (4, 1))],
    "E": [((4, 6), (0, 6)), ((0, 6), (0, 0)), ((0, 0), (4, 0)), ((0, 3), (3, 3))],
    "F": [((4, 6), (0, 6)), ((0, 6), (0, 0)), ((0, 3), (3, 3))],
    "K": [((0, 0), (0, 6)), ((4, 6), (0, 3)), ((0, 3), (4, 0))],
    "P": [((0, 0), (0, 6)), ((0, 6), (3, 6)), ((3, 6), (4, 5)), ((4, 5), (4, 4)), ((4, 4), (3, 3)), ((3, 3), (0, 3))],
    "Q": [((1, 0), (3, 0)), ((3, 0), (4, 1)), ((4, 1), (4, 5)), ((4, 5), (3, 6)), ((3, 6), (1, 6)), ((1, 6), (0, 5)), ((0, 5), (0, 1)), ((0, 1), (1, 0)), ((2.5, 1.5), (4, 0))],
    "R": [((0, 0), (0, 6)), ((0, 6), (3, 6)), ((3, 6), (4, 5)), ((4, 5), (4, 4)), ((4, 4), (3, 3)), ((3, 3), (0, 3)), ((2, 3), (4, 0))],
    "S": [((4, 5), (3, 6)), ((3, 6), (1, 6)), ((1, 6), (0, 5)), ((0, 5), (0, 4)), ((0, 4), (1, 3)), ((1, 3), (3, 3)), ((3, 3), (4, 2)), ((4, 2), (4, 1)), ((4, 1), (3, 0)), ((3, 0), (1, 0)), ((1, 0), (0, 1))],
    "T": [((0, 6), (4, 6)), ((2, 6), (2, 0))],
    "U": [((0, 6), (0, 1)), ((0, 1), (1, 0)), ((1, 0), (3, 0)), ((3, 0), (4, 1)), ((4, 1), (4, 6))],
    "0": [((1, 0), (3, 0)), ((3, 0), (4, 1)), ((4, 1), (4, 5)), ((4, 5), (3, 6)), ((3, 6), (1, 6)), ((1, 6), (0, 5)), ((0, 5), (0, 1)), ((0, 1), (1, 0)), ((0.5, 1), (3.5, 5))],
    "1": [((1, 5), (2, 6)), ((2, 6), (2, 0)), ((1, 0), (3, 0))],
    "2": [((0, 5), (1, 6)), ((1, 6), (3, 6)), ((3, 6), (4, 5)), ((4, 5), (4, 4)), ((4, 4), (0, 0)), ((0, 0), (4, 0))],
    "3": [((0, 5), (1, 6)), ((1, 6), (3, 6)), ((3, 6), (4, 5)), ((4, 5), (4, 4)), ((4, 4), (2, 3)), ((2, 3), (4, 2)), ((4, 2), (4, 1)), ((4, 1), (3, 0)), ((3, 0), (1, 0)), ((1, 0), (0, 1))],
    "4": [((3, 0), (3, 6)), ((3, 6), (0, 2)), ((0, 2), (4, 2))],
    "8": [((1, 3), (3, 3)), ((1, 6), (3, 6)), ((3, 6), (4, 5)), ((4, 5), (4, 4)), ((4, 4), (3, 3)), ((3, 3), (4, 2)), ((4, 2), (4, 1)), ((4, 1), (3, 0)), ((3, 0), (1, 0)), ((1, 0), (0, 1)), ((0, 1), (0, 2)), ((0, 2), (1, 3)), ((1, 3), (0, 4)), ((0, 4), (0, 5)), ((0, 5), (1, 6))],
    "-": [((1, 3), (3, 3))],
    " ": [],
}


def draw_text_norm(img, text, origin_uv, char_w_uv, char_h_uv, thickness_px, color, centered=False):
    """Render crisp stroke text into a normalized [0,1] texture array."""
    n = len(text)
    if n == 0:
        return
    step_u = char_w_uv * 1.38
    total_w = (n - 1) * step_u + char_w_uv
    ox = origin_uv[0] - (total_w * 0.5 if centered else 0.0)
    oy = origin_uv[1] - (char_h_uv * 0.5 if centered else 0.0)
    for idx, ch in enumerate(text.upper()):
        segs = GLYPHS.get(ch, [])
        cu = ox + idx * step_u
        for p0, p1 in segs:
            u0 = cu + (p0[0] / 4.0) * char_w_uv
            v0 = oy + (p0[1] / 6.0) * char_h_uv
            u1 = cu + (p1[0] / 4.0) * char_w_uv
            v1 = oy + (p1[1] / 6.0) * char_h_uv
            draw_line_norm(img, (u0, v0), (u1, v1), thickness_px, color)


def generate_shot_a_textures(board_w, board_h):
    """Generate emerald green hobbyist PCB trace height & silkscreen albedo textures."""
    res = 1536
    yy, xx = np.mgrid[0:res, 0:res] / float(res)

    # Subtle FR4 fiberglass cross-hatch weave
    weave = 0.5 + 0.25 * np.sin(xx * 320.0 * math.pi) + 0.25 * np.sin(yy * 320.0 * math.pi)
    height = np.full((res, res, 4), 0.20, dtype=np.float32)
    height[..., :3] = (0.16 + 0.08 * weave)[..., None]
    height[..., 3] = 1.0

    # Emerald green solder mask albedo (vivid dark green over FR4, brighter emerald over copper traces)
    albedo = np.zeros((res, res, 4), dtype=np.float32)
    albedo[..., 0] = 0.022
    albedo[..., 1] = 0.175
    albedo[..., 2] = 0.055
    albedo[..., 3] = 1.0

    trace_mask = np.zeros((res, res, 4), dtype=np.float32)

    def to_uv(x_mm, y_mm):
        return ((x_mm * MM) / board_w + 0.5, (y_mm * MM) / board_h + 0.5)

    # Dense radiating copper traces from 0402 pads and IC pins
    res_ys = [1.6, 0.4, -0.8, -2.0]
    for idx, ry in enumerate(res_ys):
        # Left pad traces fanning out left & down-left
        y_fan = ry + (idx - 1.5) * 0.95
        draw_line_norm(trace_mask, to_uv(-2.4, ry), to_uv(-4.2, ry), 10.0, (1, 1, 1, 1))
        draw_line_norm(trace_mask, to_uv(-4.2, ry), to_uv(-6.2, y_fan), 10.0, (1, 1, 1, 1))
        draw_line_norm(trace_mask, to_uv(-6.2, y_fan), to_uv(-12.0, y_fan), 10.0, (1, 1, 1, 1))
        # Right pad traces connecting to IC pins / vias
        draw_line_norm(trace_mask, to_uv(-1.2, ry), to_uv(0.6, ry * 0.9), 9.0, (1, 1, 1, 1))

    pin_ys = [1.45, 0.25, -0.95, -2.15]
    for idx, py in enumerate(pin_ys):
        # Radiating traces upward, downward, and right from the IC pins
        draw_line_norm(trace_mask, to_uv(0.8, py), to_uv(-0.2, py - 0.55 if idx >= 2 else py + 0.55), 10.0, (1, 1, 1, 1))
        draw_line_norm(trace_mask, to_uv(-0.2, py - 0.55 if idx >= 2 else py + 0.55),
                       to_uv(-3.2 + idx * 1.4, -6.5 if idx >= 2 else 6.0), 10.0, (1, 1, 1, 1))
        # Traces emerging from opposite side of IC & corners
        draw_line_norm(trace_mask, to_uv(5.6, py), to_uv(7.8, py), 10.0, (1, 1, 1, 1))
        draw_line_norm(trace_mask, to_uv(7.8, py), to_uv(11.5, py + (idx - 1.5) * 1.1), 10.0, (1, 1, 1, 1))

    # Extra diagonal bus traces across foreground & background
    for k in range(-3, 4):
        draw_line_norm(trace_mask, to_uv(-8.0, -4.5 + k * 0.6), to_uv(-2.0, -7.5 + k * 0.6), 8.5, (1, 1, 1, 1))
        draw_line_norm(trace_mask, to_uv(-2.0, -7.5 + k * 0.6), to_uv(6.0, -7.5 + k * 0.6), 8.5, (1, 1, 1, 1))

    t_val = trace_mask[..., 0]
    height[..., :3] += t_val[..., None] * 0.52
    albedo[..., 0] += t_val * 0.028
    albedo[..., 1] += t_val * 0.145
    albedo[..., 2] += t_val * 0.048

    # Tiny white silkscreen markings on the green PCB
    silk = (0.86, 0.88, 0.84, 1.0)
    for idx, ry in enumerate(res_ys):
        p0 = to_uv(-2.65, ry - 0.42)
        p1 = to_uv(-0.95, ry + 0.42)
        draw_line_norm(albedo, (p0[0], p0[1]), (p1[0], p0[1]), 3.0, silk)
        draw_line_norm(albedo, (p0[0], p1[1]), (p1[0], p1[1]), 3.0, silk)
        draw_text_norm(albedo, f"R{idx + 1}", to_uv(-3.65, ry), 0.015, 0.014, 2.4, silk, centered=True)

    # IC outline ticks, Pin-1 dot, and U2 designator
    draw_circle_norm(albedo, to_uv(1.35, 2.15), 7.0, silk)
    draw_line_norm(albedo, to_uv(1.3, 2.4), to_uv(5.8, 2.4), 3.0, silk)
    draw_line_norm(albedo, to_uv(1.3, -3.1), to_uv(5.8, -3.1), 3.0, silk)
    draw_text_norm(albedo, "U2", to_uv(1.05, -3.75), 0.017, 0.016, 2.6, silk, centered=True)

    img_alb = make_image_from_numpy("T_ShotA_PCB_Albedo", albedo, "sRGB")
    img_hgt = make_image_from_numpy("T_ShotA_PCB_Height", height, "Non-Color")
    return img_alb, img_hgt


def generate_shot_b_textures(board_w, board_h, qfp_half=3.5):
    """Generate matte-black PCB trace relief & crisp white silkscreen textures."""
    res = 2048
    yy, xx = np.mgrid[0:res, 0:res] / float(res)

    # Fine FR4 fiberglass weave
    weave = 0.5 + 0.25 * np.sin(xx * 520.0 * math.pi) + 0.25 * np.sin(yy * 520.0 * math.pi)
    height = np.full((res, res, 4), 0.16, dtype=np.float32)
    height[..., :3] = (0.14 + 0.05 * weave)[..., None]
    height[..., 3] = 1.0

    # Deep matte-black solder mask
    albedo = np.zeros((res, res, 4), dtype=np.float32)
    albedo[..., 0] = 0.012
    albedo[..., 1] = 0.013
    albedo[..., 2] = 0.016
    albedo[..., 3] = 1.0

    def to_uv(x_mm, y_mm):
        return ((x_mm * MM) / board_w + 0.5, (y_mm * MM) / board_h + 0.5)

    trace_mask = np.zeros((res, res, 4), dtype=np.float32)
    # Fan out crisp 45-degree routed copper traces from all 4 sides of the LQFP-48
    pitch = 0.5
    for i in range(12):
        off = (i - 5.5) * pitch
        fan = (i - 5.5) * 1.05
        # Left & right buses
        draw_line_norm(trace_mask, to_uv(-4.3, off), to_uv(-6.1, off), 8.5, (1, 1, 1, 1))
        draw_line_norm(trace_mask, to_uv(-6.1, off), to_uv(-8.6, fan), 8.5, (1, 1, 1, 1))
        draw_line_norm(trace_mask, to_uv(-8.6, fan), to_uv(-15.5, fan), 8.5, (1, 1, 1, 1))

        draw_line_norm(trace_mask, to_uv(4.3, off), to_uv(6.1, off), 8.5, (1, 1, 1, 1))
        draw_line_norm(trace_mask, to_uv(6.1, off), to_uv(8.6, fan), 8.5, (1, 1, 1, 1))
        draw_line_norm(trace_mask, to_uv(8.6, fan), to_uv(15.5, fan), 8.5, (1, 1, 1, 1))

        # Top & bottom buses
        draw_line_norm(trace_mask, to_uv(off, -4.3), to_uv(off, -6.1), 8.5, (1, 1, 1, 1))
        draw_line_norm(trace_mask, to_uv(off, -6.1), to_uv(fan, -8.6), 8.5, (1, 1, 1, 1))
        draw_line_norm(trace_mask, to_uv(fan, -8.6), to_uv(fan, -19.0), 8.5, (1, 1, 1, 1))

        draw_line_norm(trace_mask, to_uv(off, 4.3), to_uv(off, 6.1), 8.5, (1, 1, 1, 1))
        draw_line_norm(trace_mask, to_uv(off, 6.1), to_uv(fan, 8.6), 8.5, (1, 1, 1, 1))
        draw_line_norm(trace_mask, to_uv(fan, 8.6), to_uv(fan, 19.0), 8.5, (1, 1, 1, 1))

    t_val = trace_mask[..., 0]
    height[..., :3] += t_val[..., None] * 0.78
    # Subtle tonal shift over copper traces under black solder mask
    albedo[..., 0] += t_val * 0.022
    albedo[..., 1] += t_val * 0.024
    albedo[..., 2] += t_val * 0.028

    # Crisp white silkscreen markings
    silk = (0.96, 0.97, 0.98, 1.0)
    # QFP courtyard frame & corner ticks
    c = qfp_half + 1.35
    tick = 1.15
    for sx in (-1, 1):
        for sy in (-1, 1):
            draw_line_norm(albedo, to_uv(sx * c, sy * c), to_uv(sx * (c - tick), sy * c), 6.0, silk)
            draw_line_norm(albedo, to_uv(sx * c, sy * c), to_uv(sx * c, sy * (c - tick)), 6.0, silk)
    # Pin-1 dot & crisp U1 designator cleanly separated near front-left QFP corner
    draw_circle_norm(albedo, to_uv(-c - 0.35, -c - 0.35), 11.0, silk)
    draw_text_norm(albedo, "U1", to_uv(-5.45, -6.15), 0.014, 0.016, 3.8, silk, centered=True)

    # Silkscreen courtyard ticks & R1..R6 / C1..C6 designators cleanly spaced next to 0402 arrays
    for idx in range(6):
        x = -3.75 + idx * 1.5
        for ry in (-7.2, 7.2):
            draw_line_norm(albedo, to_uv(x - 0.52, ry - 0.85), to_uv(x + 0.52, ry - 0.85), 4.0, silk)
            draw_line_norm(albedo, to_uv(x - 0.52, ry + 0.85), to_uv(x + 0.52, ry + 0.85), 4.0, silk)
        draw_text_norm(albedo, f"R{idx + 1}", to_uv(x, -8.65), 0.010, 0.012, 3.0, silk, centered=True)

    for idx in range(6):
        y = -3.75 + idx * 1.5
        for rx in (-7.2, 7.2):
            draw_line_norm(albedo, to_uv(rx - 0.85, y - 0.52), to_uv(rx - 0.85, y + 0.52), 4.0, silk)
            draw_line_norm(albedo, to_uv(rx + 0.85, y - 0.52), to_uv(rx + 0.85, y + 0.52), 4.0, silk)
        draw_text_norm(albedo, f"C{idx + 1}", to_uv(-8.95, y), 0.010, 0.012, 3.0, silk, centered=True)

    # Board edge technical border line
    bw_mm, bh_mm = (board_w / MM) * 0.5 - 1.2, (board_h / MM) * 0.5 - 1.2
    draw_line_norm(albedo, to_uv(-bw_mm, -bh_mm), to_uv(bw_mm, -bh_mm), 3.5, silk)
    draw_line_norm(albedo, to_uv(bw_mm, -bh_mm), to_uv(bw_mm, bh_mm), 3.5, silk)
    draw_line_norm(albedo, to_uv(bw_mm, bh_mm), to_uv(-bw_mm, bh_mm), 3.5, silk)
    draw_line_norm(albedo, to_uv(-bw_mm, bh_mm), to_uv(-bw_mm, -bh_mm), 3.5, silk)

    img_alb = make_image_from_numpy("T_ShotB_PCB_Albedo", albedo, "sRGB")
    img_hgt = make_image_from_numpy("T_ShotB_PCB_Height", height, "Non-Color")
    return img_alb, img_hgt


def generate_qfp_top_textures():
    """Generate matte IC epoxy + faint laser-etched 'QFP48-01' + Pin-1 dot textures."""
    res = 1024
    albedo = np.zeros((res, res, 4), dtype=np.float32)
    albedo[..., 0] = 0.020
    albedo[..., 1] = 0.021
    albedo[..., 2] = 0.024
    albedo[..., 3] = 1.0

    height = np.full((res, res, 4), 0.50, dtype=np.float32)
    height[..., 3] = 1.0

    # Faint laser-etched marking color (subtle lighter charcoal-silver)
    etch_alb = (0.095, 0.098, 0.104, 1.0)
    etch_hgt = (0.28, 0.28, 0.28, 1.0)

    # Pin-1 circular dimple at front-left corner (U=0.16, V=0.16)
    draw_circle_norm(albedo, (0.16, 0.16), 34.0, (0.065, 0.068, 0.074, 1.0))
    draw_circle_norm(height, (0.16, 0.16), 34.0, (0.15, 0.15, 0.15, 1.0))

    # Laser-etched "QFP48-01" package marking
    draw_text_norm(albedo, "QFP48-01", (0.50, 0.50), 0.048, 0.076, 4.5, etch_alb, centered=True)
    draw_text_norm(height, "QFP48-01", (0.50, 0.50), 0.048, 0.076, 4.5, etch_hgt, centered=True)

    img_alb = make_image_from_numpy("T_ShotB_QFP_Albedo", albedo, "sRGB")
    img_hgt = make_image_from_numpy("T_ShotB_QFP_Height", height, "Non-Color")
    return img_alb, img_hgt


# ---------------------------------------------------------------------------
# PBR Material Builders (Blender 5.x Principled BSDF)
# ---------------------------------------------------------------------------

def _principled(name):
    mat = bpy.data.materials.new(name)
    nt = mat.node_tree
    bsdf = next(n for n in nt.nodes if n.type == "BSDF_PRINCIPLED")
    return mat, nt, bsdf


def build_pcb_material(name, img_alb, img_hgt, rough_min=0.45, rough_max=0.65,
                       bump_dist=0.00003, coat_weight=0.0, coat_rough=0.35, spec_level=0.28):
    mat, nt, bsdf = _principled(name)
    uv = nt.nodes.new("ShaderNodeTexCoord")

    tex_alb = nt.nodes.new("ShaderNodeTexImage")
    tex_alb.image = img_alb
    nt.links.new(uv.outputs["UV"], tex_alb.inputs["Vector"])
    nt.links.new(tex_alb.outputs["Color"], bsdf.inputs["Base Color"])

    tex_hgt = nt.nodes.new("ShaderNodeTexImage")
    tex_hgt.image = img_hgt
    nt.links.new(uv.outputs["UV"], tex_hgt.inputs["Vector"])

    # Map trace height -> slight roughness contrast (traces slightly glossier than raw mask)
    mr = nt.nodes.new("ShaderNodeMapRange")
    mr.inputs["From Min"].default_value = 0.15
    mr.inputs["From Max"].default_value = 0.75
    mr.inputs["To Min"].default_value = rough_max
    mr.inputs["To Max"].default_value = rough_min
    nt.links.new(tex_hgt.outputs["Color"], mr.inputs["Value"])
    nt.links.new(mr.outputs["Result"], bsdf.inputs["Roughness"])

    bump = nt.nodes.new("ShaderNodeBump")
    bump.inputs["Strength"].default_value = 0.85
    bump.inputs["Distance"].default_value = bump_dist
    nt.links.new(tex_hgt.outputs["Color"], bump.inputs["Height"])
    nt.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])

    bsdf.inputs["Metallic"].default_value = 0.0
    bsdf.inputs["Specular IOR Level"].default_value = spec_level
    bsdf.inputs["Coat Weight"].default_value = coat_weight
    bsdf.inputs["Coat Roughness"].default_value = coat_rough
    return mat


def build_metal_material(name, base_rgb, rough_lo, rough_hi, noise_scale=800.0,
                         bump_strength=0.04, coat_weight=0.0):
    mat, nt, bsdf = _principled(name)
    bsdf.inputs["Base Color"].default_value = (*base_rgb, 1.0)
    bsdf.inputs["Metallic"].default_value = 1.0
    bsdf.inputs["Coat Weight"].default_value = coat_weight
    bsdf.inputs["Coat Roughness"].default_value = 0.03

    tc = nt.nodes.new("ShaderNodeTexCoord")
    noise = nt.nodes.new("ShaderNodeTexNoise")
    noise.inputs["Scale"].default_value = noise_scale
    noise.inputs["Detail"].default_value = 6.0
    noise.inputs["Roughness"].default_value = 0.6
    nt.links.new(tc.outputs["Object"], noise.inputs["Vector"])

    mr = nt.nodes.new("ShaderNodeMapRange")
    mr.inputs["From Min"].default_value = 0.25
    mr.inputs["From Max"].default_value = 0.75
    mr.inputs["To Min"].default_value = rough_lo
    mr.inputs["To Max"].default_value = rough_hi
    nt.links.new(noise.outputs["Fac"], mr.inputs["Value"])
    nt.links.new(mr.outputs["Result"], bsdf.inputs["Roughness"])

    if bump_strength > 0.0:
        bump = nt.nodes.new("ShaderNodeBump")
        bump.inputs["Strength"].default_value = bump_strength
        bump.inputs["Distance"].default_value = 0.000015
        nt.links.new(noise.outputs["Fac"], bump.inputs["Height"])
        nt.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])
    return mat


def build_iron_tip_material(name="M_SolderingIron_Tip"):
    """Multi-zone metal shader: bright tinned silver nose -> heat-tarnish straw/violet/blue -> brushed steel."""
    mat, nt, bsdf = _principled(name)
    bsdf.inputs["Metallic"].default_value = 1.0

    tc = nt.nodes.new("ShaderNodeTexCoord")
    sep = nt.nodes.new("ShaderNodeSeparateXYZ")
    nt.links.new(tc.outputs["Object"], sep.inputs["Vector"])

    # Tip local Z runs from 0.0 (apex) to 0.011 (visible barrel region)
    mr_z = nt.nodes.new("ShaderNodeMapRange")
    mr_z.inputs["From Min"].default_value = 0.0
    mr_z.inputs["From Max"].default_value = 0.011
    mr_z.inputs["To Min"].default_value = 0.0
    mr_z.inputs["To Max"].default_value = 1.0
    nt.links.new(sep.outputs["Z"], mr_z.inputs["Value"])

    ramp = nt.nodes.new("ShaderNodeValToRGB")
    cr = ramp.color_ramp
    # 0.0-0.18: bright tinned silver; 0.30: straw gold; 0.44: heat violet; 0.58: heat blue; 0.80+: brushed steel
    cr.elements[0].position = 0.0
    cr.elements[0].color = (0.97, 0.97, 0.95, 1.0)
    e1 = cr.elements.new(0.18)
    e1.color = (0.95, 0.94, 0.90, 1.0)
    e2 = cr.elements.new(0.30)
    e2.color = (0.85, 0.62, 0.25, 1.0)
    e3 = cr.elements.new(0.44)
    e3.color = (0.48, 0.30, 0.58, 1.0)
    e4 = cr.elements.new(0.58)
    e4.color = (0.28, 0.38, 0.58, 1.0)
    cr.elements[-1].position = 0.80
    cr.elements[-1].color = (0.58, 0.59, 0.60, 1.0)
    nt.links.new(mr_z.outputs["Result"], ramp.inputs["Fac"])
    nt.links.new(ramp.outputs["Color"], bsdf.inputs["Base Color"])

    # Brighter, smoother tinned tip (0.09) transitioning to brushed steel shaft (0.28)
    noise = nt.nodes.new("ShaderNodeTexNoise")
    noise.inputs["Scale"].default_value = 1600.0
    noise.inputs["Detail"].default_value = 8.0
    nt.links.new(tc.outputs["Object"], noise.inputs["Vector"])

    mr_r = nt.nodes.new("ShaderNodeMapRange")
    mr_r.inputs["From Min"].default_value = 0.20
    mr_r.inputs["From Max"].default_value = 0.80
    mr_r.inputs["To Min"].default_value = 0.09
    mr_r.inputs["To Max"].default_value = 0.28
    nt.links.new(noise.outputs["Fac"], mr_r.inputs["Value"])
    nt.links.new(mr_r.outputs["Result"], bsdf.inputs["Roughness"])

    bump = nt.nodes.new("ShaderNodeBump")
    bump.inputs["Strength"].default_value = 0.04
    bump.inputs["Distance"].default_value = 0.000015
    nt.links.new(noise.outputs["Fac"], bump.inputs["Height"])
    nt.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])
    return mat


def build_dielectric_material(name, base_rgb, rough_lo, rough_hi, scale=1200.0,
                              bump_str=0.08, spec_level=0.32):
    mat, nt, bsdf = _principled(name)
    bsdf.inputs["Base Color"].default_value = (*base_rgb, 1.0)
    bsdf.inputs["Metallic"].default_value = 0.0
    bsdf.inputs["Specular IOR Level"].default_value = spec_level

    tc = nt.nodes.new("ShaderNodeTexCoord")
    noise = nt.nodes.new("ShaderNodeTexNoise")
    noise.inputs["Scale"].default_value = scale
    noise.inputs["Detail"].default_value = 6.0
    nt.links.new(tc.outputs["Object"], noise.inputs["Vector"])

    mr = nt.nodes.new("ShaderNodeMapRange")
    mr.inputs["From Min"].default_value = 0.2
    mr.inputs["From Max"].default_value = 0.8
    mr.inputs["To Min"].default_value = rough_lo
    mr.inputs["To Max"].default_value = rough_hi
    nt.links.new(noise.outputs["Fac"], mr.inputs["Value"])
    nt.links.new(mr.outputs["Result"], bsdf.inputs["Roughness"])

    if bump_str > 0.0:
        bump = nt.nodes.new("ShaderNodeBump")
        bump.inputs["Strength"].default_value = bump_str
        bump.inputs["Distance"].default_value = 0.000015
        nt.links.new(noise.outputs["Fac"], bump.inputs["Height"])
        nt.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])
    return mat


def build_flux_material(name="M_BurntFlux"):
    """Glossy, translucent dark-amber wet burnt rosin flux with soft feathered alpha edges."""
    mat, nt, bsdf = _principled(name)
    mat.surface_render_method = "BLENDED"
    mat.use_raytrace_refraction = True
    bsdf.inputs["Base Color"].default_value = (0.26, 0.075, 0.005, 1.0)
    bsdf.inputs["Metallic"].default_value = 0.0
    bsdf.inputs["Roughness"].default_value = 0.09
    bsdf.inputs["IOR"].default_value = 1.54
    bsdf.inputs["Transmission Weight"].default_value = 0.35
    bsdf.inputs["Coat Weight"].default_value = 0.75
    bsdf.inputs["Coat Roughness"].default_value = 0.03

    # Soft feathered outer edge via radial Object distance + organic noise
    tc = nt.nodes.new("ShaderNodeTexCoord")
    sep = nt.nodes.new("ShaderNodeSeparateXYZ")
    nt.links.new(tc.outputs["Object"], sep.inputs["Vector"])

    # Flux center is at (0.35mm, -0.35mm); compute radial distance in meters
    sub_x = nt.nodes.new("ShaderNodeMath")
    sub_x.operation = "SUBTRACT"
    sub_x.inputs[1].default_value = 0.00035
    nt.links.new(sep.outputs["X"], sub_x.inputs[0])

    sub_y = nt.nodes.new("ShaderNodeMath")
    sub_y.operation = "SUBTRACT"
    sub_y.inputs[1].default_value = -0.00035
    nt.links.new(sep.outputs["Y"], sub_y.inputs[0])

    sq_x = nt.nodes.new("ShaderNodeMath")
    sq_x.operation = "MULTIPLY"
    nt.links.new(sub_x.outputs["Value"], sq_x.inputs[0])
    nt.links.new(sub_x.outputs["Value"], sq_x.inputs[1])

    sq_y = nt.nodes.new("ShaderNodeMath")
    sq_y.operation = "MULTIPLY"
    nt.links.new(sub_y.outputs["Value"], sq_y.inputs[0])
    nt.links.new(sub_y.outputs["Value"], sq_y.inputs[1])

    add_sq = nt.nodes.new("ShaderNodeMath")
    add_sq.operation = "ADD"
    nt.links.new(sq_x.outputs["Value"], add_sq.inputs[0])
    nt.links.new(sq_y.outputs["Value"], add_sq.inputs[1])

    rad = nt.nodes.new("ShaderNodeMath")
    rad.operation = "SQRT"
    nt.links.new(add_sq.outputs["Value"], rad.inputs[0])

    noise = nt.nodes.new("ShaderNodeTexNoise")
    noise.inputs["Scale"].default_value = 1400.0
    noise.inputs["Detail"].default_value = 5.0
    nt.links.new(tc.outputs["Object"], noise.inputs["Vector"])

    n_off = nt.nodes.new("ShaderNodeMapRange")
    n_off.inputs["From Min"].default_value = 0.0
    n_off.inputs["From Max"].default_value = 1.0
    n_off.inputs["To Min"].default_value = -0.00035
    n_off.inputs["To Max"].default_value = 0.00035
    nt.links.new(noise.outputs["Fac"], n_off.inputs["Value"])

    rad_noisy = nt.nodes.new("ShaderNodeMath")
    rad_noisy.operation = "ADD"
    nt.links.new(rad.outputs["Value"], rad_noisy.inputs[0])
    nt.links.new(n_off.outputs["Result"], rad_noisy.inputs[1])

    # Smooth feather from 0.85 alpha in core (r <= 1.05mm) down to 0.0 at edge (r >= 1.75mm)
    mr_a = nt.nodes.new("ShaderNodeMapRange")
    mr_a.inputs["From Min"].default_value = 0.00105
    mr_a.inputs["From Max"].default_value = 0.00180
    mr_a.inputs["To Min"].default_value = 0.82
    mr_a.inputs["To Max"].default_value = 0.0
    nt.links.new(rad_noisy.outputs["Value"], mr_a.inputs["Value"])
    nt.links.new(mr_a.outputs["Result"], bsdf.inputs["Alpha"])
    return mat


def build_qfp_top_material(name, img_alb, img_hgt):
    """Matte dark IC epoxy with faint laser-etched text & Pin-1 recess."""
    mat, nt, bsdf = _principled(name)
    uv = nt.nodes.new("ShaderNodeTexCoord")

    tex_alb = nt.nodes.new("ShaderNodeTexImage")
    tex_alb.image = img_alb
    nt.links.new(uv.outputs["UV"], tex_alb.inputs["Vector"])
    nt.links.new(tex_alb.outputs["Color"], bsdf.inputs["Base Color"])

    tex_hgt = nt.nodes.new("ShaderNodeTexImage")
    tex_hgt.image = img_hgt
    nt.links.new(uv.outputs["UV"], tex_hgt.inputs["Vector"])

    mr = nt.nodes.new("ShaderNodeMapRange")
    mr.inputs["From Min"].default_value = 0.25
    mr.inputs["From Max"].default_value = 0.50
    mr.inputs["To Min"].default_value = 0.34
    mr.inputs["To Max"].default_value = 0.58
    nt.links.new(tex_hgt.outputs["Color"], mr.inputs["Value"])
    nt.links.new(mr.outputs["Result"], bsdf.inputs["Roughness"])

    bump = nt.nodes.new("ShaderNodeBump")
    bump.inputs["Strength"].default_value = 0.65
    bump.inputs["Distance"].default_value = 0.00002
    nt.links.new(tex_hgt.outputs["Color"], bump.inputs["Height"])
    nt.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])

    bsdf.inputs["Metallic"].default_value = 0.0
    bsdf.inputs["Specular IOR Level"].default_value = 0.24
    return mat


# ---------------------------------------------------------------------------
# Reusable Electronic Component Builders (1 unit = 1 meter, mm = 0.001)
# ---------------------------------------------------------------------------

MM = 0.001


def append_0402_component(bm_body, bm_caps, bm_solder, cx, cy, z_pad_top, yaw=0.0,
                          tilt_x=0.0, is_cap=False, messy=False):
    """Build a single 0402 SMD resistor/capacitor + concave solder fillets at (cx, cy)."""
    # Standard 0402: 1.0mm x 0.5mm x 0.35mm; offset layers >= 0.025mm to avoid z-fighting
    body_l = 0.60 * MM
    cap_l = 0.22 * MM
    w = 0.48 * MM
    h = 0.34 * MM
    z_base = z_pad_top + 0.03 * MM  # 0.08mm above PCB, 0.03mm above pad

    rot = Matrix.Rotation(yaw, 4, "Z") @ Matrix.Rotation(tilt_x, 4, "X")
    xf = Matrix.Translation((cx, cy, z_base)) @ rot

    # Ceramic body
    ret_b = bmesh.ops.create_cube(bm_body, size=1.0)
    for v in ret_b["verts"]:
        v.co = xf @ Vector((v.co.x * body_l, v.co.y * w, (v.co.z + 0.5) * h))

    # Two metallic end-caps proud of body by 0.025mm on all sides, overlapping ends cleanly
    for sign in (-1.0, 1.0):
        ret_c = bmesh.ops.create_cube(bm_caps, size=1.0)
        x_off = sign * (body_l * 0.5 + cap_l * 0.38)
        for v in ret_c["verts"]:
            p = Vector((v.co.x * cap_l + x_off, v.co.y * (w + 0.05 * MM),
                        (v.co.z + 0.5) * (h + 0.05 * MM) - 0.025 * MM))
            v.co = xf @ p

    # Solder fillets on pads (inset from pad width by >= 0.04mm so ENIG gold rim shows and zero coplanar side-wall z-fighting)
    for sign in (-1.0, 1.0):
        segs = 6
        fx_inner = sign * (body_l * 0.5 + cap_l * 0.72)
        fx_outer = sign * (0.72 * MM)
        fw = 0.46 * MM
        fh = 0.26 * MM if not messy else 0.30 * MM

        prof_pts = []
        for s in range(segs + 1):
            t = s / float(segs)
            px = fx_inner + (fx_outer - fx_inner) * t
            pz = z_pad_top + 0.025 * MM + fh * ((1.0 - t) ** 1.8)
            if messy:
                pz += 0.028 * MM * math.sin(t * 7.0 + sign)
            prof_pts.append((px, pz))

        top_l, top_r, bot_l, bot_r = [], [], [], []
        bz = -0.03 * MM
        for px, pz in prof_pts:
            w_mod = fw * (0.5 + 0.05 * math.sin(px * 3000.0)) if messy else fw * 0.5
            top_l.append(bm_solder.verts.new(Matrix.Translation((cx, cy, 0.0)) @ Matrix.Rotation(yaw, 4, "Z") @ Vector((px, -w_mod, pz))))
            top_r.append(bm_solder.verts.new(Matrix.Translation((cx, cy, 0.0)) @ Matrix.Rotation(yaw, 4, "Z") @ Vector((px, w_mod, pz))))
            bot_l.append(bm_solder.verts.new(Matrix.Translation((cx, cy, 0.0)) @ Matrix.Rotation(yaw, 4, "Z") @ Vector((px, -fw * 0.5, bz))))
            bot_r.append(bm_solder.verts.new(Matrix.Translation((cx, cy, 0.0)) @ Matrix.Rotation(yaw, 4, "Z") @ Vector((px, fw * 0.5, bz))))

        for s in range(segs):
            bm_solder.faces.new((top_l[s], top_r[s], top_r[s + 1], top_l[s + 1]))
            bm_solder.faces.new((bot_l[s + 1], bot_r[s + 1], bot_r[s], bot_l[s]))
            bm_solder.faces.new((bot_l[s], top_l[s], top_l[s + 1], bot_l[s + 1]))
            bm_solder.faces.new((top_r[s], bot_r[s], bot_r[s + 1], top_r[s + 1]))
        bm_solder.faces.new((bot_l[0], bot_r[0], top_r[0], top_l[0]))
        bm_solder.faces.new((top_l[-1], top_r[-1], bot_r[-1], bot_l[-1]))


def append_gullwing_lead_and_fillet(bm_leads, bm_solder, px, py, side_dir, z_pad_top, add_fillet=True):
    """Add one LQFP-48 gull-wing lead (emerging along side_dir) + concave mirror solder fillet."""
    fwd = side_dir.normalized()
    right = Vector((-fwd.y, fwd.x, 0.0))

    lead_w = 0.17 * MM
    lead_t = 0.11 * MM
    pts = [
        (-0.08 * MM, 0.62 * MM),  # anchor inside IC epoxy side
        (0.28 * MM, 0.62 * MM),   # upper shoulder
        (0.42 * MM, 0.48 * MM),   # upper knee
        (0.58 * MM, 0.18 * MM),   # lower knee
        (0.75 * MM, 0.11 * MM),   # flat foot start (bottom 0.055mm, top 0.165mm)
        (1.08 * MM, 0.11 * MM),   # flat foot toe
    ]

    ring_verts = []
    for i, (r_dist, z_val) in enumerate(pts):
        if i == 0 or i == len(pts) - 1:
            tan = Vector((1.0, 0.0, 0.0))
        else:
            tan = Vector((pts[i + 1][0] - pts[i - 1][0], 0.0, pts[i + 1][1] - pts[i - 1][1])).normalized()
        nrm = Vector((-tan.z, 0.0, tan.x))

        center = Vector((px, py, 0.0)) + fwd * r_dist + Vector((0.0, 0.0, z_val))
        hw = lead_w * 0.5
        ht = lead_t * 0.5
        n_world = fwd * nrm.x + Vector((0.0, 0.0, nrm.z))

        c0 = bm_leads.verts.new(center - right * hw - n_world * ht)
        c1 = bm_leads.verts.new(center + right * hw - n_world * ht)
        c2 = bm_leads.verts.new(center + right * hw + n_world * ht)
        c3 = bm_leads.verts.new(center - right * hw + n_world * ht)
        ring_verts.append((c0, c1, c2, c3))

    for i in range(len(ring_verts) - 1):
        a0, a1, a2, a3 = ring_verts[i]
        b0, b1, b2, b3 = ring_verts[i + 1]
        bm_leads.faces.new((a0, a1, b1, b0))
        bm_leads.faces.new((a1, a2, b2, b1))
        bm_leads.faces.new((a2, a3, b3, b2))
        bm_leads.faces.new((a3, a0, b0, b3))
    bm_leads.faces.new((ring_verts[0][3], ring_verts[0][2], ring_verts[0][1], ring_verts[0][0]))
    bm_leads.faces.new((ring_verts[-1][0], ring_verts[-1][1], ring_verts[-1][2], ring_verts[-1][3]))

    if not add_fillet:
        return

    # Mirror-finish concave solder fillet wetting cleanly over the foot & onto ENIG pad
    # Lead is 0.17mm wide, fillet is 0.23mm wide, ENIG pad is 0.30mm wide -> >= 0.03mm lateral clearance everywhere
    fw = 0.23 * MM * 0.5
    segs = 6
    top_l, top_r, bot_l, bot_r = [], [], [], []
    z_bot = -0.03 * MM
    for s in range(segs + 1):
        t = s / float(segs)
        r_d = 0.52 * MM + t * 0.76 * MM
        if t < 0.35:
            z_top = z_pad_top + 0.165 * MM + 0.14 * MM * ((1.0 - t / 0.35) ** 1.6)
        elif t < 0.72:
            z_top = z_pad_top + 0.165 * MM
        else:
            u = (t - 0.72) / 0.28
            z_top = z_pad_top + 0.035 * MM + 0.13 * MM * ((1.0 - u) ** 1.5)
        c_pos = Vector((px, py, 0.0)) + fwd * r_d
        top_l.append(bm_solder.verts.new(c_pos - right * fw + Vector((0.0, 0.0, z_top))))
        top_r.append(bm_solder.verts.new(c_pos + right * fw + Vector((0.0, 0.0, z_top))))
        bot_l.append(bm_solder.verts.new(c_pos - right * fw + Vector((0.0, 0.0, z_bot))))
        bot_r.append(bm_solder.verts.new(c_pos + right * fw + Vector((0.0, 0.0, z_bot))))

    for s in range(segs):
        bm_solder.faces.new((top_l[s], top_r[s], top_r[s + 1], top_l[s + 1]))
        bm_solder.faces.new((bot_l[s + 1], bot_r[s + 1], bot_r[s], bot_l[s]))
        bm_solder.faces.new((bot_l[s], top_l[s], top_l[s + 1], bot_l[s + 1]))
        bm_solder.faces.new((top_r[s], bot_r[s], bot_r[s + 1], top_r[s + 1]))
    bm_solder.faces.new((bot_l[0], bot_r[0], top_r[0], top_l[0]))
    bm_solder.faces.new((top_l[-1], top_r[-1], bot_r[-1], bot_l[-1]))


# ---------------------------------------------------------------------------
# Shot A Builder: Green PCB + 0402s + Dull Solder Bridge + Soldering Iron Tip
# ---------------------------------------------------------------------------

def build_shot_a(scene):
    col_pcb = ensure_collection("ShotA_PCB")
    col_iron = ensure_collection("ShotA_Iron")
    col_lights = ensure_collection("ShotA_Lights")

    bw, bh, bt = 28.0 * MM, 40.0 * MM, 1.6 * MM
    img_alb, img_hgt = generate_shot_a_textures(bw, bh)
    m_pcb = build_pcb_material("M_ShotA_GreenPCB", img_alb, img_hgt,
                               rough_min=0.28, rough_max=0.58, bump_dist=0.000045,
                               coat_weight=0.04, coat_rough=0.25, spec_level=0.30)
    m_pad_hasl = build_metal_material("M_ShotA_HASL_Pad", (0.84, 0.85, 0.86),
                                      0.12, 0.22, noise_scale=1800.0, bump_strength=0.04, coat_weight=0.08)
    m_solder_dull = build_metal_material("M_ShotA_DullSolder", (0.44, 0.45, 0.44),
                                         0.56, 0.82, noise_scale=2800.0, bump_strength=0.35)
    m_res_body = build_dielectric_material("M_ShotA_ResBody", (0.04, 0.045, 0.05),
                                           0.40, 0.58, scale=2400.0, bump_str=0.06)
    m_res_cap = build_metal_material("M_ShotA_ResCap", (0.76, 0.76, 0.75),
                                     0.22, 0.36, noise_scale=1800.0)
    m_ic_body = build_dielectric_material("M_ShotA_IC_Body", (0.04, 0.04, 0.045),
                                          0.48, 0.62, scale=4500.0, bump_str=0.03)
    m_flux = build_flux_material("M_ShotA_BurntFlux")
    m_iron = build_iron_tip_material("M_ShotA_IronTip")
    m_collar = build_dielectric_material("M_ShotA_IronSleeve", (0.045, 0.045, 0.05),
                                         0.32, 0.48, scale=900.0, bump_str=0.05)

    # 1. Green PCB Substrate
    bm_board = bmesh.new()
    add_rounded_box(bm_board, (0.0, 0.0, -bt * 0.5), (bw, bh, bt), bevel=0.18 * MM, bevel_segs=2)
    ob_board = finalize_bmesh(bm_board, "ShotA_PCB_Board", col_pcb, mat=m_pcb,
                              smooth=True, board_uv=(bw * 0.5, bh * 0.5))
    add_weighted_normal(ob_board)

    # 2. Pads (buried -0.07mm into board, rising to +0.05mm above board)
    z_pad_top = 0.050 * MM
    pad_h = 0.120 * MM
    pad_zc = z_pad_top - pad_h * 0.5
    bm_pads = bmesh.new()

    # Pads for 4x 0402 resistors on left/center
    res_coords = [(-1.8 * MM, 1.6 * MM, 0.03),
                  (-1.8 * MM, 0.4 * MM, -0.04),
                  (-1.8 * MM, -0.8 * MM, 0.07),   # slightly crooked amateur placement
                  (-1.8 * MM, -2.0 * MM, -0.02)]
    for rx, ry, yaw in res_coords:
        for sign in (-1.0, 1.0):
            add_rounded_box(bm_pads, (rx + sign * 0.52 * MM, ry, pad_zc),
                            (0.55 * MM, 0.58 * MM, pad_h), bevel=0.015 * MM, bevel_segs=1)

    # Pads for an adjacent SOIC-style 4-pin row (2 of which get bridged!)
    pin_ys = [1.45 * MM, 0.25 * MM, -0.95 * MM, -2.15 * MM]
    for py in pin_ys:
        add_rounded_box(bm_pads, (0.85 * MM, py, pad_zc),
                        (1.35 * MM, 0.62 * MM, pad_h), bevel=0.015 * MM, bevel_segs=1)

    # Stitching vias on the green PCB with metallic sheen
    shot_a_vias = [(-4.2, -3.2), (-3.8, 2.8), (-0.4, -3.5), (0.2, 3.0), (-5.5, -0.4), (-2.8, -4.6)]
    for vx, vy in shot_a_vias:
        ret_v = bmesh.ops.create_cone(bm_pads, cap_ends=True, cap_tris=True, segments=18,
                                      radius1=0.24 * MM, radius2=0.24 * MM, depth=pad_h)
        for v in ret_v["verts"]:
            v.co += Vector((vx * MM, vy * MM, pad_zc))

    ob_pads = finalize_bmesh(bm_pads, "ShotA_PCB_Pads", col_pcb, mat=m_pad_hasl, smooth=True, uv_scale=800.0)
    add_weighted_normal(ob_pads)

    # 3. 0402 Resistors + Messy Solder Fillets
    bm_rb = bmesh.new()
    bm_rc = bmesh.new()
    bm_rs = bmesh.new()
    for rx, ry, yaw in res_coords:
        append_0402_component(bm_rb, bm_rc, bm_rs, rx, ry, z_pad_top, yaw=yaw, messy=True)

    # Adjacent IC chip edge + 4 pins (two middle pins at y=0.25mm & y=-0.95mm get bridged!)
    bm_ic = bmesh.new()
    add_rounded_box(bm_ic, (3.6 * MM, -0.35 * MM, 0.62 * MM), (4.2 * MM, 5.4 * MM, 1.15 * MM),
                    bevel=0.10 * MM, bevel_segs=2)
    ob_ic = finalize_bmesh(bm_ic, "ShotA_PCB_IC", col_pcb, mat=m_ic_body, smooth=True, uv_scale=400.0)
    add_weighted_normal(ob_ic)

    bm_ic_pins = bmesh.new()
    for idx, py in enumerate(pin_ys):
        # Gull-wing pins coming left (-X) from IC; middle 2 pins are engulfed by solder bridge (skip clean fillets)
        is_bridged = idx in (1, 2)
        append_gullwing_lead_and_fillet(bm_ic_pins, bm_rs, 1.60 * MM, py, Vector((-1.0, 0.0, 0.0)),
                                        z_pad_top, add_fillet=not is_bridged)

    # 4. Dull, Uneven Solder Bridge across pin 2 (y=0.25mm) and pin 3 (y=-0.95mm)!
    bm_bridge = bmesh.new()
    ret_br = bmesh.ops.create_icosphere(bm_bridge, subdivisions=3, radius=1.0)
    for v in ret_br["verts"]:
        p = v.co
        # Stretch into an asymmetric cold-solder bridge spanning y from -1.25mm to +0.55mm at x ~ 0.78mm
        lump = 1.0 + 0.18 * math.sin(p.y * 5.2 + p.x * 3.1) + 0.12 * math.cos(p.z * 6.4 - p.y * 4.0)
        bx = 0.78 * MM + p.x * 0.62 * MM * lump
        by = -0.35 * MM + p.y * 1.02 * MM
        waist = 0.82 + 0.25 * (p.y * p.y)
        # Keep bottom curved inside PCB (-0.055mm) without any flat coplanar face
        bz = z_pad_top + 0.14 * MM + p.z * 0.23 * MM * waist * lump
        v.co = Vector((bx, by, bz))

    ob_bridge = finalize_bmesh(bm_bridge, "ShotA_PCB_SolderBridge", col_pcb, mat=m_solder_dull,
                               smooth=True, uv_scale=800.0)
    ob_rb = finalize_bmesh(bm_rb, "ShotA_PCB_0402Bodies", col_pcb, mat=m_res_body, smooth=False, uv_scale=1200.0)
    ob_rc = finalize_bmesh(bm_rc, "ShotA_PCB_0402Caps", col_pcb, mat=m_res_cap, smooth=False, uv_scale=1200.0)
    ob_rs = finalize_bmesh(bm_rs, "ShotA_PCB_SolderFillets", col_pcb, mat=m_solder_dull, smooth=True, uv_scale=1200.0)
    ob_ic_pins = finalize_bmesh(bm_ic_pins, "ShotA_PCB_ICPins", col_pcb, mat=m_res_cap, smooth=True, uv_scale=1200.0)

    # 5. Glossy Translucent Amber Burnt Flux Residue Pool with soft feathered alpha boundary
    bm_flux = bmesh.new()
    n_flux = 32
    center_flux = Vector((0.35 * MM, -0.35 * MM, 0.0))
    top_ring, bot_ring = [], []
    for i in range(n_flux):
        ang = 2.0 * math.pi * i / n_flux
        rad = (1.95 + 0.32 * math.sin(ang * 3.0) + 0.20 * math.cos(ang * 5.0)) * MM
        dx, dy = math.cos(ang) * rad * 0.85, math.sin(ang) * rad * 1.15
        bot_ring.append(bm_flux.verts.new(center_flux + Vector((dx, dy, -0.045 * MM))))
        top_ring.append(bm_flux.verts.new(center_flux + Vector((dx * 0.94, dy * 0.94, 0.022 * MM))))
    top_c = bm_flux.verts.new(center_flux + Vector((0.0, 0.0, 0.030 * MM)))
    bot_c = bm_flux.verts.new(center_flux + Vector((0.0, 0.0, -0.048 * MM)))
    for i in range(n_flux):
        j = (i + 1) % n_flux
        bm_flux.faces.new((top_c, top_ring[i], top_ring[j]))
        bm_flux.faces.new((bot_c, bot_ring[j], bot_ring[i]))
        bm_flux.faces.new((bot_ring[i], bot_ring[j], top_ring[j], top_ring[i]))
    ob_flux = finalize_bmesh(bm_flux, "ShotA_PCB_BurntFlux", col_pcb, mat=m_flux, smooth=True, uv_scale=400.0)

    # 6. Hard-Surface Soldering Iron Tip (local origin at tip apex, extending +Z)
    bm_iron = bmesh.new()
    # Profile (radius, z) in mm -> revolve 36 segments
    profile = [
        (0.18 * MM, 0.00 * MM),
        (0.28 * MM, 0.15 * MM),
        (0.45 * MM, 0.80 * MM),
        (0.95 * MM, 4.20 * MM),
        (1.22 * MM, 7.50 * MM),
        (1.22 * MM, 11.5 * MM),
        (1.12 * MM, 11.9 * MM),  # machined groove 1
        (1.12 * MM, 12.6 * MM),
        (1.38 * MM, 13.0 * MM),
        (1.38 * MM, 19.5 * MM),
        (1.65 * MM, 20.1 * MM),  # step to heater sleeve
        (1.65 * MM, 25.0 * MM),
        (1.52 * MM, 25.3 * MM),  # machined groove 2
        (1.52 * MM, 26.0 * MM),
        (1.75 * MM, 26.4 * MM),
        (1.75 * MM, 38.0 * MM),
    ]
    n_seg = 36
    rings = []
    for r, z in profile:
        ring = []
        for s in range(n_seg):
            a = 2.0 * math.pi * s / n_seg
            # Add bevel/chisel flatten on the bottom tip face (first 3 rings, -Y side)
            vx, vy, vz = r * math.cos(a), r * math.sin(a), z
            if z < 1.2 * MM and vy < 0.0:
                vy *= 0.55
            ring.append(bm_iron.verts.new((vx, vy, vz)))
        rings.append(ring)

    for i in range(len(rings) - 1):
        for s in range(n_seg):
            ns = (s + 1) % n_seg
            bm_iron.faces.new((rings[i][s], rings[i][ns], rings[i + 1][ns], rings[i + 1][s]))
    # Cap tip apex & shaft top
    apex = bm_iron.verts.new((0.0, -0.02 * MM, -0.08 * MM))
    for s in range(n_seg):
        ns = (s + 1) % n_seg
        bm_iron.faces.new((apex, rings[0][ns], rings[0][s]))
    top_cap = bm_iron.verts.new((0.0, 0.0, 38.0 * MM))
    for s in range(n_seg):
        ns = (s + 1) % n_seg
        bm_iron.faces.new((top_cap, rings[-1][s], rings[-1][ns]))

    ob_iron = finalize_bmesh(bm_iron, "ShotA_Iron_Tip", col_iron, mat=m_iron, smooth=True, uv_scale=120.0)
    add_weighted_normal(ob_iron, angle_deg=32.0)

    # Dark anodized retaining nut/collar revolved cleanly with chamfered edges
    bm_col = bmesh.new()
    c_prof = [
        (1.95 * MM, 27.25 * MM),
        (2.15 * MM, 27.45 * MM),
        (2.15 * MM, 34.55 * MM),
        (1.95 * MM, 34.75 * MM),
    ]
    c_rings = []
    for r, z in c_prof:
        c_rings.append([bm_col.verts.new((r * math.cos(2.0 * math.pi * s / n_seg),
                                         r * math.sin(2.0 * math.pi * s / n_seg), z))
                        for s in range(n_seg)])
    for i in range(len(c_rings) - 1):
        for s in range(n_seg):
            ns = (s + 1) % n_seg
            bm_col.faces.new((c_rings[i][s], c_rings[i][ns], c_rings[i + 1][ns], c_rings[i + 1][s]))
    bot_cap = bm_col.verts.new((0.0, 0.0, 27.25 * MM))
    top_cap_c = bm_col.verts.new((0.0, 0.0, 34.75 * MM))
    for s in range(n_seg):
        ns = (s + 1) % n_seg
        bm_col.faces.new((bot_cap, c_rings[0][ns], c_rings[0][s]))
        bm_col.faces.new((top_cap_c, c_rings[-1][s], c_rings[-1][ns]))
    ob_collar = finalize_bmesh(bm_col, "ShotA_Iron_Collar", col_iron, mat=m_collar, smooth=True, uv_scale=100.0)
    add_weighted_normal(ob_collar)
    ob_collar.parent = ob_iron

    # Animate Soldering Iron approaching closely over the 0402s & bridged pins with slight jitter (Frames 1-45)
    target_pt = Vector((0.55 * MM, -0.25 * MM, 0.50 * MM))
    start_pt = Vector((2.35 * MM, 1.35 * MM, 2.75 * MM))
    base_rot = Euler((math.radians(52.0), math.radians(-10.0), math.radians(54.0)), "XYZ")

    for f in range(1, 46):
        t = (f - 1) / 44.0
        # Smooth deceleration approach
        ease = 1.0 - (1.0 - t) ** 2.2
        pos = start_pt.lerp(target_pt, ease)
        # Hand-tremor micro-jitter (multi-frequency, noticeably tense near close-up)
        amp = (0.065 + 0.045 * ease) * MM
        jx = amp * (0.65 * math.sin(f * 1.45) + 0.35 * math.cos(f * 2.85))
        jy = amp * (0.60 * math.cos(f * 1.75) + 0.40 * math.sin(f * 3.15))
        jz = amp * 0.55 * math.sin(f * 2.15 + 0.7)
        ob_iron.location = pos + Vector((jx, jy, jz))
        ob_iron.rotation_euler = Euler((
            base_rot.x + math.radians(0.55 * math.sin(f * 1.65)),
            base_rot.y + math.radians(0.45 * math.cos(f * 2.10)),
            base_rot.z + math.radians(0.50 * math.sin(f * 1.30 + 1.0)),
        ), "XYZ")
        ob_iron.keyframe_insert("location", frame=f)
        ob_iron.keyframe_insert("rotation_euler", frame=f)

    # Shot A Workbench Lighting (brighter, cooler overhead desk lamp + crisp iron-separating rim)
    l_key_data = bpy.data.lights.new("ShotA_WorkbenchKey", "AREA")
    l_key_data.shape = "RECTANGLE"
    l_key_data.size = 0.14
    l_key_data.size_y = 0.10
    l_key_data.energy = 0.52
    l_key_data.color = (0.90, 0.95, 1.0)
    l_key = bpy.data.objects.new("ShotA_WorkbenchKey", l_key_data)
    link_object(l_key, col_lights)
    l_key.location = Vector((-0.02, -0.04, 0.22))
    l_key.rotation_euler = (Vector((0.0, 0.0, 0.0)) - l_key.location).to_track_quat("-Z", "Y").to_euler()

    l_fill_data = bpy.data.lights.new("ShotA_DeskFill", "AREA")
    l_fill_data.shape = "RECTANGLE"
    l_fill_data.size = 0.25
    l_fill_data.size_y = 0.25
    l_fill_data.energy = 0.14
    l_fill_data.color = (0.80, 0.90, 1.0)
    l_fill = bpy.data.objects.new("ShotA_DeskFill", l_fill_data)
    link_object(l_fill, col_lights)
    l_fill.location = Vector((0.16, 0.12, 0.16))
    l_fill.rotation_euler = (Vector((0.0, 0.0, 0.0)) - l_fill.location).to_track_quat("-Z", "Y").to_euler()

    l_rim_data = bpy.data.lights.new("ShotA_IronRim", "AREA")
    l_rim_data.shape = "RECTANGLE"
    l_rim_data.size = 0.14
    l_rim_data.size_y = 0.03
    l_rim_data.energy = 0.26
    l_rim_data.color = (0.94, 0.97, 1.0)
    l_rim = bpy.data.objects.new("ShotA_IronRim", l_rim_data)
    link_object(l_rim, col_lights)
    l_rim.location = Vector((0.12, 0.16, 0.08))
    l_rim.rotation_euler = (Vector((0.0, 0.0, 1.0 * MM)) - l_rim.location).to_track_quat("-Z", "Y").to_euler()

    # Dedicated back-left rim light tracing the soldering iron barrel silhouette against dark background
    l_irim_data = bpy.data.lights.new("ShotA_IronEdgeRim", "AREA")
    l_irim_data.shape = "RECTANGLE"
    l_irim_data.size = 0.16
    l_irim_data.size_y = 0.03
    l_irim_data.energy = 0.42
    l_irim_data.color = (0.88, 0.95, 1.0)
    l_irim = bpy.data.objects.new("ShotA_IronEdgeRim", l_irim_data)
    link_object(l_irim, col_lights)
    l_irim.location = Vector((-0.09, 0.15, 0.06))
    l_irim.rotation_euler = (Vector((0.002, 0.001, 0.003)) - l_irim.location).to_track_quat("-Z", "Y").to_euler()

    # Keyframe visibility for Shot A (frames 1-45 only)
    shot_a_obs = [ob_board, ob_pads, ob_rb, ob_rc, ob_rs, ob_ic, ob_ic_pins,
                  ob_bridge, ob_flux, ob_iron, ob_collar, l_key, l_fill, l_rim, l_irim]
    for ob in shot_a_obs:
        key_hide_render(ob, 1, 45)

    return shot_a_obs


# ---------------------------------------------------------------------------
# Shot B Builder: Matte-Black Reflowed PCB + ENIG + QFP-48 + 0402 Arrays
# ---------------------------------------------------------------------------

def try_import_pcb3d(filepath, col):
    """Import assets/board.pcb3d if present (KiCad pcb2blender archive or GLB/OBJ)."""
    import tempfile
    ext = os.path.splitext(filepath)[1].lower()
    before = set(bpy.data.objects)
    if ext == ".pcb3d" and zipfile.is_zipfile(filepath):
        with tempfile.TemporaryDirectory() as tmpdir:
            with zipfile.ZipFile(filepath, "r") as zf:
                zf.extractall(tmpdir)
            for root, _, files in os.walk(tmpdir):
                for fn in files:
                    p = os.path.join(root, fn)
                    low = fn.lower()
                    if low.endswith((".glb", ".gltf")):
                        bpy.ops.import_scene.gltf(filepath=p)
                    elif low.endswith(".obj"):
                        bpy.ops.wm.obj_import(filepath=p)
                    elif low.endswith(".x3d"):
                        if hasattr(bpy.ops.import_scene, "x3d"):
                            bpy.ops.import_scene.x3d(filepath=p)
    elif ext in (".glb", ".gltf"):
        bpy.ops.import_scene.gltf(filepath=filepath)
    elif ext == ".obj":
        bpy.ops.wm.obj_import(filepath=filepath)

    imported = [o for o in bpy.data.objects if o not in before]
    for o in imported:
        link_object(o, col)
    return imported


def build_shot_b(scene):
    col_pcb = ensure_collection("ShotB_PCB")
    col_lights = ensure_collection("ShotB_Lights")

    pcb3d_path = os.path.join(os.getcwd(), "assets", "board.pcb3d")
    imported_obs = []
    if os.path.exists(pcb3d_path):
        imported_obs = try_import_pcb3d(pcb3d_path, col_pcb)

    if imported_obs:
        shot_b_obs = list(imported_obs)
    else:
        bw, bh, bt = 36.0 * MM, 48.0 * MM, 1.6 * MM
        img_alb, img_hgt = generate_shot_b_textures(bw, bh, qfp_half=3.5)

        m_black_pcb = build_pcb_material("M_ShotB_BlackPCB", img_alb, img_hgt,
                                         rough_min=0.10, rough_max=0.68, bump_dist=0.000075,
                                         coat_weight=0.0, coat_rough=0.45, spec_level=0.34)
        m_enig_gold = build_metal_material("M_ShotB_ENIG_Gold", (1.000, 0.766, 0.336),
                                           0.12, 0.20, noise_scale=1500.0, bump_strength=0.02, coat_weight=0.05)
        m_mirror_solder = build_metal_material("M_ShotB_MirrorSilverSolder", (0.972, 0.960, 0.915),
                                               0.04, 0.09, noise_scale=2000.0, bump_strength=0.01, coat_weight=0.15)
        qfp_alb, qfp_hgt = generate_qfp_top_textures()
        m_qfp_epoxy = build_qfp_top_material("M_ShotB_QFP_Epoxy", qfp_alb, qfp_hgt)
        m_qfp_lead = build_metal_material("M_ShotB_QFP_Lead", (0.90, 0.90, 0.91),
                                          0.10, 0.16, noise_scale=1800.0)
        m_res_body = build_dielectric_material("M_ShotB_0402_ResBody", (0.020, 0.022, 0.025),
                                               0.46, 0.58, scale=2200.0, bump_str=0.04, spec_level=0.25)
        m_cap_body = build_dielectric_material("M_ShotB_0402_CapBody", (0.46, 0.29, 0.14),
                                               0.32, 0.46, scale=2000.0, bump_str=0.04, spec_level=0.35)
        m_end_cap = build_metal_material("M_ShotB_0402_EndCap", (0.95, 0.95, 0.94),
                                         0.08, 0.14, noise_scale=1800.0)

        # 1. Matte-black PCB Substrate
        bm_board = bmesh.new()
        add_rounded_box(bm_board, (0.0, 0.0, -bt * 0.5), (bw, bh, bt), bevel=0.22 * MM, bevel_segs=2)
        ob_board = finalize_bmesh(bm_board, "ShotB_PCB_Board", col_pcb, mat=m_black_pcb,
                                  smooth=True, board_uv=(bw * 0.5, bh * 0.5))
        add_weighted_normal(ob_board)

        # 2. ENIG Gold Pads (QFP-48 pads + 0402 array pads + via rings + edge test pads)
        z_pad_top = 0.050 * MM
        pad_h = 0.120 * MM
        pad_zc = z_pad_top - pad_h * 0.5
        bm_gold = bmesh.new()

        pitch = 0.5 * MM
        # QFP-48 pads (12 per side, 0.30mm wide so 0.23mm fillet has 0.035mm gold margin)
        for i in range(12):
            off = (i - 5.5) * pitch
            # Left & Right pads
            add_rounded_box(bm_gold, (-4.38 * MM, off, pad_zc), (1.42 * MM, 0.30 * MM, pad_h), bevel=0.015 * MM, bevel_segs=1)
            add_rounded_box(bm_gold, (4.38 * MM, off, pad_zc), (1.42 * MM, 0.30 * MM, pad_h), bevel=0.015 * MM, bevel_segs=1)
            # Top & Bottom pads
            add_rounded_box(bm_gold, (off, -4.38 * MM, pad_zc), (0.30 * MM, 1.42 * MM, pad_h), bevel=0.015 * MM, bevel_segs=1)
            add_rounded_box(bm_gold, (off, 4.38 * MM, pad_zc), (0.30 * MM, 1.42 * MM, pad_h), bevel=0.015 * MM, bevel_segs=1)

        # 0402 resistor arrays (top & bottom rows of 6)
        res_positions = []
        for idx in range(6):
            rx = (-3.75 + idx * 1.5) * MM
            for ry in (-7.2 * MM, 7.2 * MM):
                res_positions.append((rx, ry, math.pi * 0.5))
                for sign in (-1.0, 1.0):
                    add_rounded_box(bm_gold, (rx, ry + sign * 0.52 * MM, pad_zc),
                                    (0.56 * MM, 0.54 * MM, pad_h), bevel=0.015 * MM, bevel_segs=1)

        # 0402 MLCC capacitor arrays (left & right columns of 6)
        cap_positions = []
        for idx in range(6):
            cy = (-3.75 + idx * 1.5) * MM
            for cx in (-7.2 * MM, 7.2 * MM):
                cap_positions.append((cx, cy, 0.0))
                for sign in (-1.0, 1.0):
                    add_rounded_box(bm_gold, (cx + sign * 0.52 * MM, cy, pad_zc),
                                    (0.54 * MM, 0.56 * MM, pad_h), bevel=0.015 * MM, bevel_segs=1)

        # ENIG Gold Stitching Vias (ring pads)
        via_coords = [
            (-5.8, -5.8), (5.8, -5.8), (-5.8, 5.8), (5.8, 5.8),
            (-9.2, -2.5), (-9.2, 2.5), (9.2, -2.5), (9.2, 2.5),
            (-2.5, -9.2), (2.5, -9.2), (-2.5, 9.2), (2.5, 9.2),
        ]
        for vx, vy in via_coords:
            ret_v = bmesh.ops.create_cone(bm_gold, cap_ends=True, cap_tris=True, segments=20,
                                          radius1=0.28 * MM, radius2=0.28 * MM, depth=pad_h)
            for v in ret_v["verts"]:
                v.co += Vector((vx * MM, vy * MM, pad_zc))

        ob_gold = finalize_bmesh(bm_gold, "ShotB_PCB_ENIGPads", col_pcb, mat=m_enig_gold,
                                 smooth=True, uv_scale=600.0)
        add_weighted_normal(ob_gold)

        # 3. QFP-48 MCU Body (7mm x 7mm x 1.32mm with planar top UV for 'SKR TEK' + Pin-1 dot)
        bm_qfp = bmesh.new()
        add_rounded_box(bm_qfp, (0.0, 0.0, 0.76 * MM), (7.0 * MM, 7.0 * MM, 1.32 * MM),
                        bevel=0.14 * MM, bevel_segs=2)
        ob_qfp = finalize_bmesh(bm_qfp, "ShotB_PCB_QFP_MCU", col_pcb, mat=m_qfp_epoxy,
                                smooth=True, board_uv=(3.5 * MM, 3.5 * MM))
        add_weighted_normal(ob_qfp)

        # 4. QFP-48 Gull-Wing Leads + Mirror-Finish Silver Solder Fillets + 0402 Arrays
        bm_leads = bmesh.new()
        bm_solder = bmesh.new()
        for i in range(12):
            off = (i - 5.5) * pitch
            append_gullwing_lead_and_fillet(bm_leads, bm_solder, -3.5 * MM, off, Vector((-1.0, 0.0, 0.0)), z_pad_top)
            append_gullwing_lead_and_fillet(bm_leads, bm_solder, 3.5 * MM, off, Vector((1.0, 0.0, 0.0)), z_pad_top)
            append_gullwing_lead_and_fillet(bm_leads, bm_solder, off, -3.5 * MM, Vector((0.0, -1.0, 0.0)), z_pad_top)
            append_gullwing_lead_and_fillet(bm_leads, bm_solder, off, 3.5 * MM, Vector((0.0, 1.0, 0.0)), z_pad_top)

        bm_rb = bmesh.new()
        bm_cb = bmesh.new()
        bm_ec = bmesh.new()
        for rx, ry, yaw in res_positions:
            append_0402_component(bm_rb, bm_ec, bm_solder, rx, ry, z_pad_top, yaw=yaw, messy=False)
        for cx, cy, yaw in cap_positions:
            append_0402_component(bm_cb, bm_ec, bm_solder, cx, cy, z_pad_top, yaw=yaw, is_cap=True, messy=False)

        ob_leads = finalize_bmesh(bm_leads, "ShotB_PCB_QFPLeads", col_pcb, mat=m_qfp_lead, smooth=True, uv_scale=1000.0)
        ob_solder = finalize_bmesh(bm_solder, "ShotB_PCB_MirrorSolder", col_pcb, mat=m_mirror_solder, smooth=True, uv_scale=1000.0)
        ob_rb = finalize_bmesh(bm_rb, "ShotB_PCB_0402Res", col_pcb, mat=m_res_body, smooth=False, uv_scale=1200.0)
        ob_cb = finalize_bmesh(bm_cb, "ShotB_PCB_0402Caps", col_pcb, mat=m_cap_body, smooth=False, uv_scale=1200.0)
        ob_ec = finalize_bmesh(bm_ec, "ShotB_PCB_0402EndCaps", col_pcb, mat=m_end_cap, smooth=False, uv_scale=1200.0)

        shot_b_obs = [ob_board, ob_gold, ob_qfp, ob_leads, ob_solder, ob_rb, ob_cb, ob_ec]

    # 5. 3-Point Studio Rim Lighting (positioned to avoid washing out flat black PCB while igniting silver/gold rims)
    l_key_d = bpy.data.lights.new("ShotB_StudioKey", "AREA")
    l_key_d.shape = "RECTANGLE"
    l_key_d.size = 0.16
    l_key_d.size_y = 0.10
    l_key_d.energy = 0.65
    l_key_d.color = (0.98, 0.99, 1.0)
    l_key = bpy.data.objects.new("ShotB_StudioKey", l_key_d)
    link_object(l_key, col_lights)
    l_key.location = Vector((-0.07, -0.13, 0.24))
    l_key.rotation_euler = (Vector((0.0, 0.0, 0.4 * MM)) - l_key.location).to_track_quat("-Z", "Y").to_euler()

    l_fill_d = bpy.data.lights.new("ShotB_StudioFill", "AREA")
    l_fill_d.shape = "RECTANGLE"
    l_fill_d.size = 0.26
    l_fill_d.size_y = 0.20
    l_fill_d.energy = 0.20
    l_fill_d.color = (0.72, 0.84, 1.0)
    l_fill = bpy.data.objects.new("ShotB_StudioFill", l_fill_d)
    link_object(l_fill, col_lights)
    l_fill.location = Vector((0.20, -0.12, 0.16))
    l_fill.rotation_euler = (Vector((0.0, 0.0, 0.2 * MM)) - l_fill.location).to_track_quat("-Z", "Y").to_euler()

    l_rim1_d = bpy.data.lights.new("ShotB_StudioRim_Back", "AREA")
    l_rim1_d.shape = "RECTANGLE"
    l_rim1_d.size = 0.22
    l_rim1_d.size_y = 0.025
    l_rim1_d.energy = 0.55
    l_rim1_d.color = (0.94, 0.97, 1.0)
    l_rim1 = bpy.data.objects.new("ShotB_StudioRim_Back", l_rim1_d)
    link_object(l_rim1, col_lights)
    l_rim1.location = Vector((0.14, 0.20, 0.08))
    l_rim1.rotation_euler = (Vector((0.0, 0.0, 0.4 * MM)) - l_rim1.location).to_track_quat("-Z", "Y").to_euler()

    l_rim2_d = bpy.data.lights.new("ShotB_StudioRim_Side", "AREA")
    l_rim2_d.shape = "RECTANGLE"
    l_rim2_d.size = 0.18
    l_rim2_d.size_y = 0.025
    l_rim2_d.energy = 0.40
    l_rim2_d.color = (1.0, 0.94, 0.86)
    l_rim2 = bpy.data.objects.new("ShotB_StudioRim_Side", l_rim2_d)
    link_object(l_rim2, col_lights)
    l_rim2.location = Vector((-0.22, 0.12, 0.06))
    l_rim2.rotation_euler = (Vector((-2.0 * MM, 0.0, 0.3 * MM)) - l_rim2.location).to_track_quat("-Z", "Y").to_euler()

    all_b = shot_b_obs + [l_key, l_fill, l_rim1, l_rim2]
    for ob in all_b:
        key_hide_render(ob, 46, 90)

    return shot_b_obs


# ---------------------------------------------------------------------------
# Camera, World, Compositor & Render Configuration
# ---------------------------------------------------------------------------

def setup_camera(scene):
    col_cam = ensure_collection("Camera_Rig")
    cam_data = bpy.data.cameras.new("HeroCam")
    cam_data.lens = 42.0
    cam_data.sensor_width = 36.0
    cam_data.sensor_fit = "HORIZONTAL"
    cam_data.clip_start = 0.5 * MM
    cam_data.clip_end = 500.0 * MM
    cam_data.dof.use_dof = True
    cam_data.dof.aperture_fstop = 36.0

    cam = bpy.data.objects.new("HeroCam", cam_data)
    link_object(cam, col_cam)
    scene.camera = cam

    # Focus target Empty for crisp macro DOF control
    focus_tgt = bpy.data.objects.new("HeroCam_Focus", None)
    focus_tgt.empty_display_type = "PLAIN_AXES"
    focus_tgt.empty_display_size = 1.0 * MM
    link_object(focus_tgt, col_cam)
    cam_data.dof.focus_object = focus_tgt

    # --- Shot A Camera (Frames 1-45): Macro look across 0402s + solder bridge + iron tip ---
    a_loc_start = Vector((-5.0 * MM, -11.2 * MM, 7.2 * MM))
    a_loc_end = Vector((-4.1 * MM, -9.4 * MM, 5.8 * MM))
    a_tgt_start = Vector((-0.35 * MM, -0.35 * MM, 0.45 * MM))
    a_tgt_end = Vector((-0.15 * MM, -0.30 * MM, 0.40 * MM))

    for f, loc, tgt in ((1, a_loc_start, a_tgt_start), (45, a_loc_end, a_tgt_end)):
        cam.location = loc
        cam.rotation_euler = (tgt - loc).to_track_quat("-Z", "Y").to_euler()
        cam.keyframe_insert("location", frame=f)
        cam.keyframe_insert("rotation_euler", frame=f)
        focus_tgt.location = tgt
        focus_tgt.keyframe_insert("location", frame=f)
        cam_data.dof.aperture_fstop = 36.0
        cam_data.dof.keyframe_insert("aperture_fstop", frame=f)

    # --- Shot B Camera (Frames 46-90): Hard cut & smooth macro push-in with deep crisp macro DOF ---
    b_loc_start = Vector((-10.8 * MM, -17.5 * MM, 9.2 * MM))
    b_loc_end = Vector((-6.8 * MM, -11.4 * MM, 5.4 * MM))
    b_tgt_start = Vector((-2.4 * MM, -3.0 * MM, 0.35 * MM))
    b_tgt_end = Vector((-2.2 * MM, -2.5 * MM, 0.32 * MM))

    for f, loc, tgt in ((46, b_loc_start, b_tgt_start), (90, b_loc_end, b_tgt_end)):
        cam.location = loc
        cam.rotation_euler = (tgt - loc).to_track_quat("-Z", "Y").to_euler()
        cam.keyframe_insert("location", frame=f)
        cam.keyframe_insert("rotation_euler", frame=f)
        focus_tgt.location = tgt
        focus_tgt.keyframe_insert("location", frame=f)
        cam_data.dof.aperture_fstop = 48.0
        cam_data.dof.keyframe_insert("aperture_fstop", frame=f)

    # Set CONSTANT interpolation on frame 45 -> 46 jump so the cut is razor sharp
    from bpy_extras import anim_utils
    for id_obj in (cam, focus_tgt, cam_data):
        ad = id_obj.animation_data
        if ad and ad.action and ad.action_slot:
            cb = anim_utils.action_ensure_channelbag_for_slot(ad.action, ad.action_slot)
            for fc in cb.fcurves:
                for kp in fc.keyframe_points:
                    if int(round(kp.co.x)) == 45:
                        kp.interpolation = "CONSTANT"
                    else:
                        kp.interpolation = "BEZIER"

    return cam


def setup_world_and_compositor(scene):
    # Subtle dark studio world so shaped area lights provide high-contrast rim reflections
    world = bpy.data.worlds.new("StudioDark")
    scene.world = world
    nt = world.node_tree
    bg = next(n for n in nt.nodes if n.type == "BACKGROUND")
    bg.inputs["Color"].default_value = (0.018, 0.020, 0.024, 1.0)
    bg.inputs["Strength"].default_value = 0.25

    # Subtle Blender 5.x compositor Fog Glow for specular solder & ENIG gold glints
    cng = bpy.data.node_groups.new("Scene01_Comp", "CompositorNodeTree")
    scene.compositing_node_group = cng
    cng.interface.new_socket("Image", in_out="OUTPUT", socket_type="NodeSocketColor")
    rl = cng.nodes.new("CompositorNodeRLayers")
    glare = cng.nodes.new("CompositorNodeGlare")
    out = cng.nodes.new("NodeGroupOutput")

    glare.inputs["Type"].default_value = "Fog Glow"
    try:
        glare.inputs["Quality"].default_value = "Medium"
    except TypeError:
        glare.inputs["Quality"].default_value = "MEDIUM"
    glare.inputs["Threshold"].default_value = 2.2
    glare.inputs["Strength"].default_value = 0.06
    glare.inputs["Size"].default_value = 6

    cng.links.new(rl.outputs["Image"], glare.inputs["Image"])
    cng.links.new(glare.outputs["Image"], out.inputs[0])


def configure_render(scene, samples=48):
    scene.unit_settings.system = "METRIC"
    scene.unit_settings.scale_length = 1.0
    scene.unit_settings.length_unit = "METERS"

    r = scene.render
    r.engine = "BLENDER_EEVEE"
    r.resolution_x = 1080
    r.resolution_y = 1920
    r.resolution_percentage = 100
    r.fps = 30
    scene.frame_start = 1
    scene.frame_end = 90

    scene.eevee.taa_render_samples = samples
    scene.eevee.use_raytracing = True
    scene.eevee.use_shadows = True

    try:
        scene.view_settings.view_transform = "AgX"
        scene.view_settings.look = "AgX - Medium High Contrast"
    except TypeError:
        pass
    scene.view_settings.exposure = 0.0

    if hasattr(r.image_settings, "media_type"):
        r.image_settings.media_type = "IMAGE"
    r.image_settings.file_format = "PNG"
    r.image_settings.color_mode = "RGB"


def build_scene(samples=48):
    clear_scene()
    scene = bpy.context.scene
    configure_render(scene, samples=samples)
    setup_world_and_compositor(scene)
    shot_a_obs = build_shot_a(scene)
    shot_b_obs = build_shot_b(scene)
    cam = setup_camera(scene)
    return scene, cam, shot_a_obs, shot_b_obs


def render_frames(scene, frames, out_dir):
    os.makedirs(out_dir, exist_ok=True)
    rendered = []
    for f in frames:
        scene.frame_set(f)
        out_path = os.path.join(out_dir, f"frame_{f:04d}.png")
        if os.path.exists(out_path):
            try:
                os.remove(out_path)
            except OSError:
                pass
        scene.render.filepath = out_path
        bpy.ops.render.render(write_still=True)
        rendered.append(out_path)
    return rendered


def parse_args():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    p = argparse.ArgumentParser(description="Build & render Scene 1 (The Hook)")
    p.add_argument("--preview", action="store_true", help="Render frames 20, 50, 85 to renders/preview/")
    p.add_argument("--frames", default="1-90", help="Frame range or comma list (e.g. 1-90 or 20,50,85)")
    p.add_argument("--out", default="", help="Output directory override")
    p.add_argument("--samples", type=int, default=48, help="EEVEE TAA render samples")
    p.add_argument("--build-only", action="store_true", help="Build scene without rendering")
    p.add_argument("--save-blend", default="", help="Save built .blend to this path")
    return p.parse_args(argv)


def _expand_frames(spec):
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
    args = parse_args()
    scene, _, _, _ = build_scene(samples=args.samples)

    if args.save_blend:
        save_path = os.path.abspath(args.save_blend)
        os.makedirs(os.path.dirname(save_path), exist_ok=True)
        bpy.ops.wm.save_as_mainfile(filepath=save_path)
        print(f"Saved blend: {save_path}")

    if args.build_only:
        return

    if args.preview:
        frames = [20, 50, 85]
        out_dir = os.path.abspath(args.out or os.path.join("renders", "preview"))
    else:
        frames = _expand_frames(args.frames)
        out_dir = os.path.abspath(args.out or os.path.join("renders", "scene01_hook"))

    files = render_frames(scene, frames, out_dir)
    print(f"Rendered {len(files)} frame(s) to {out_dir}")


if __name__ == "__main__":
    main()
