"""Shared PCB geometry, PBR materials, procedural textures, and studio lookdev helpers.

Extracted from scripts/scene01_hook.py so Scenes 2-5 share identical real-world
dimensions, ENIG gold pads, matte-black solder mask, mirror-silver solder fillets,
3-point studio rim lighting, and Blender 5.3 EEVEE configuration.
"""
import math
import os

import bmesh
import bpy
import numpy as np
from mathutils import Matrix, Vector

MM = 0.001

# Hero matte-black board dimensions (meters)
BOARD_W = 36.0 * MM
BOARD_H = 48.0 * MM
BOARD_T = 1.6 * MM
QFP_HALF = 3.5 * MM
Z_PAD_TOP = 0.050 * MM
PAD_H = 0.120 * MM
PAD_ZC = Z_PAD_TOP - PAD_H * 0.5

# Clean 5x7 stroke font for silkscreen & IC laser-etched markings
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
    "5": [((4, 6), (0, 6)), ((0, 6), (0, 3.5)), ((0, 3.5), (3, 3.5)), ((3, 3.5), (4, 2.5)), ((4, 2.5), (4, 1)), ((4, 1), (3, 0)), ((3, 0), (1, 0)), ((1, 0), (0, 1))],
    "6": [((3, 6), (1, 6)), ((1, 6), (0, 5)), ((0, 5), (0, 1)), ((0, 1), (1, 0)), ((1, 0), (3, 0)), ((3, 0), (4, 1)), ((4, 1), (4, 2)), ((4, 2), (3, 3)), ((3, 3), (0, 3))],
    "8": [((1, 3), (3, 3)), ((1, 6), (3, 6)), ((3, 6), (4, 5)), ((4, 5), (4, 4)), ((4, 4), (3, 3)), ((3, 3), (4, 2)), ((4, 2), (4, 1)), ((4, 1), (3, 0)), ((3, 0), (1, 0)), ((1, 0), (0, 1)), ((0, 1), (0, 2)), ((0, 2), (1, 3)), ((1, 3), (0, 4)), ((0, 4), (0, 5)), ((0, 5), (1, 6))],
    "-": [((1, 3), (3, 3))],
    " ": [],
}


def clear_scene():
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
            loop[uv_layer].uv = ((u % 0.96) + 0.02, (v % 0.96) + 0.02)


def planar_top_uvs(bm, half_w, half_h):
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
                v = (co.z / 0.0032) % 0.96 + 0.02
            loop[uv_layer].uv = (max(0.001, min(0.999, u)), max(0.001, min(0.999, v)))


def finalize_bmesh(bm, name, col, mat=None, smooth=True, uv_scale=40.0, board_uv=None):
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
    cx, cy, cz = center
    sx, sy, sz = size
    ret = bmesh.ops.create_cube(bm, size=1.0)
    verts = ret["verts"]
    for v in verts:
        v.co.x = v.co.x * sx + cx
        v.co.y = v.co.y * sy + cy
        v.co.z = v.co.z * sz + cz

    vset = set(verts)
    for f in bm.faces:
        if all(v in vset for v in f.verts):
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
    mod_wn = ob.modifiers.new("WeightedNormal", "WEIGHTED_NORMAL")
    mod_wn.mode = "FACE_AREA"
    mod_wn.keep_sharp = True
    mod_wn.weight = 50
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


def set_interpolation(id_obj, interp="BEZIER", constant_frames=()):
    from bpy_extras import anim_utils
    ad = id_obj.animation_data
    if not (ad and ad.action and ad.action_slot):
        return
    cb = anim_utils.action_ensure_channelbag_for_slot(ad.action, ad.action_slot)
    cset = set(constant_frames)
    for fc in cb.fcurves:
        for kp in fc.keyframe_points:
            kp.interpolation = "CONSTANT" if int(round(kp.co.x)) in cset else interp


# ---------------------------------------------------------------------------
# Texture & Image Synthesis
# ---------------------------------------------------------------------------

def make_image_from_numpy(name, arr_rgba, colorspace="sRGB"):
    h, w, _ = arr_rgba.shape
    img = bpy.data.images.new(name, width=w, height=h, alpha=True, float_buffer=False)
    img.colorspace_settings.name = colorspace
    img.pixels.foreach_set(np.clip(arr_rgba, 0.0, 1.0).ravel())
    img.pack()
    return img


def draw_line_norm(img, p0, p1, thickness_px, color):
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
    dist = np.hypot(xx - (x0 + t * dx), yy - (y0 + t * dy))
    alpha = np.clip(r + 0.75 - dist, 0.0, 1.0)
    col = np.array(color, dtype=np.float32)
    dst = img[miny:maxy, minx:maxx]
    img[miny:maxy, minx:maxx] = dst * (1.0 - alpha[..., None]) + col * alpha[..., None]


def draw_circle_norm(img, center, radius_px, color):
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
    alpha = np.clip(r + 0.75 - dist, 0.0, 1.0)
    col = np.array(color, dtype=np.float32)
    dst = img[miny:maxy, minx:maxx]
    img[miny:maxy, minx:maxx] = dst * (1.0 - alpha[..., None]) + col * alpha[..., None]


def draw_text_norm(img, text, origin_uv, char_w_uv, char_h_uv, thickness_px, color, centered=False):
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


def generate_black_pcb_textures(board_w=BOARD_W, board_h=BOARD_H, qfp_half_mm=3.5):
    res = 2048
    yy, xx = np.mgrid[0:res, 0:res] / float(res)
    weave = 0.5 + 0.25 * np.sin(xx * 520.0 * math.pi) + 0.25 * np.sin(yy * 520.0 * math.pi)
    height = np.full((res, res, 4), 0.16, dtype=np.float32)
    height[..., :3] = (0.14 + 0.05 * weave)[..., None]
    height[..., 3] = 1.0

    albedo = np.zeros((res, res, 4), dtype=np.float32)
    albedo[..., 0] = 0.012
    albedo[..., 1] = 0.013
    albedo[..., 2] = 0.016
    albedo[..., 3] = 1.0

    def to_uv(x_mm, y_mm):
        return ((x_mm * MM) / board_w + 0.5, (y_mm * MM) / board_h + 0.5)

    trace_mask = np.zeros((res, res, 4), dtype=np.float32)
    pitch = 0.5
    for i in range(12):
        off = (i - 5.5) * pitch
        fan = (i - 5.5) * 1.05
        draw_line_norm(trace_mask, to_uv(-4.3, off), to_uv(-6.1, off), 8.5, (1, 1, 1, 1))
        draw_line_norm(trace_mask, to_uv(-6.1, off), to_uv(-8.6, fan), 8.5, (1, 1, 1, 1))
        draw_line_norm(trace_mask, to_uv(-8.6, fan), to_uv(-15.5, fan), 8.5, (1, 1, 1, 1))

        draw_line_norm(trace_mask, to_uv(4.3, off), to_uv(6.1, off), 8.5, (1, 1, 1, 1))
        draw_line_norm(trace_mask, to_uv(6.1, off), to_uv(8.6, fan), 8.5, (1, 1, 1, 1))
        draw_line_norm(trace_mask, to_uv(8.6, fan), to_uv(15.5, fan), 8.5, (1, 1, 1, 1))

        draw_line_norm(trace_mask, to_uv(off, -4.3), to_uv(off, -6.1), 8.5, (1, 1, 1, 1))
        draw_line_norm(trace_mask, to_uv(off, -6.1), to_uv(fan, -8.6), 8.5, (1, 1, 1, 1))
        draw_line_norm(trace_mask, to_uv(fan, -8.6), to_uv(fan, -19.0), 8.5, (1, 1, 1, 1))

        draw_line_norm(trace_mask, to_uv(off, 4.3), to_uv(off, 6.1), 8.5, (1, 1, 1, 1))
        draw_line_norm(trace_mask, to_uv(off, 6.1), to_uv(fan, 8.6), 8.5, (1, 1, 1, 1))
        draw_line_norm(trace_mask, to_uv(fan, 8.6), to_uv(fan, 19.0), 8.5, (1, 1, 1, 1))

    t_val = trace_mask[..., 0]
    height[..., :3] += t_val[..., None] * 0.78
    albedo[..., 0] += t_val * 0.022
    albedo[..., 1] += t_val * 0.024
    albedo[..., 2] += t_val * 0.028

    silk = (0.96, 0.97, 0.98, 1.0)
    c = qfp_half_mm + 1.35
    tick = 1.15
    for sx in (-1, 1):
        for sy in (-1, 1):
            draw_line_norm(albedo, to_uv(sx * c, sy * c), to_uv(sx * (c - tick), sy * c), 6.0, silk)
            draw_line_norm(albedo, to_uv(sx * c, sy * c), to_uv(sx * c, sy * (c - tick)), 6.0, silk)
    draw_circle_norm(albedo, to_uv(-c - 0.35, -c - 0.35), 11.0, silk)
    draw_text_norm(albedo, "U1", to_uv(-5.45, -6.15), 0.014, 0.016, 3.8, silk, centered=True)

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

    bw_mm, bh_mm = (board_w / MM) * 0.5 - 1.2, (board_h / MM) * 0.5 - 1.2
    draw_line_norm(albedo, to_uv(-bw_mm, -bh_mm), to_uv(bw_mm, -bh_mm), 3.5, silk)
    draw_line_norm(albedo, to_uv(bw_mm, -bh_mm), to_uv(bw_mm, bh_mm), 3.5, silk)
    draw_line_norm(albedo, to_uv(bw_mm, bh_mm), to_uv(-bw_mm, bh_mm), 3.5, silk)
    draw_line_norm(albedo, to_uv(-bw_mm, bh_mm), to_uv(-bw_mm, -bh_mm), 3.5, silk)

    img_alb = make_image_from_numpy("T_BlackPCB_Albedo", albedo, "sRGB")
    img_hgt = make_image_from_numpy("T_BlackPCB_Height", height, "Non-Color")
    return img_alb, img_hgt


def generate_qfp_top_textures():
    """Matte IC epoxy + Pin-1 dot + 'QFP48-01' marking (matches Scene 1 final look)."""
    res = 1024
    albedo = np.zeros((res, res, 4), dtype=np.float32)
    albedo[..., 0] = 0.020
    albedo[..., 1] = 0.021
    albedo[..., 2] = 0.024
    albedo[..., 3] = 1.0

    height = np.full((res, res, 4), 0.50, dtype=np.float32)
    height[..., 3] = 1.0

    etch_alb = (0.095, 0.098, 0.104, 1.0)
    etch_hgt = (0.28, 0.28, 0.28, 1.0)

    draw_circle_norm(albedo, (0.16, 0.16), 34.0, (0.065, 0.068, 0.074, 1.0))
    draw_circle_norm(height, (0.16, 0.16), 34.0, (0.15, 0.15, 0.15, 1.0))

    draw_text_norm(albedo, "QFP48-01", (0.50, 0.50), 0.048, 0.076, 4.5, etch_alb, centered=True)
    draw_text_norm(height, "QFP48-01", (0.50, 0.50), 0.048, 0.076, 4.5, etch_hgt, centered=True)

    img_alb = make_image_from_numpy("T_QFP_Albedo", albedo, "sRGB")
    img_hgt = make_image_from_numpy("T_QFP_Height", height, "Non-Color")
    return img_alb, img_hgt


# ---------------------------------------------------------------------------
# PBR Material Builders
# ---------------------------------------------------------------------------

def _principled(name):
    mat = bpy.data.materials.new(name)
    nt = mat.node_tree
    bsdf = next(n for n in nt.nodes if n.type == "BSDF_PRINCIPLED")
    return mat, nt, bsdf


def build_pcb_material(name, img_alb, img_hgt, rough_min=0.10, rough_max=0.68,
                       bump_dist=0.000075, coat_weight=0.0, coat_rough=0.45, spec_level=0.34):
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


def build_qfp_top_material(name, img_alb, img_hgt):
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


def build_solder_paste_material(name="M_SolderPaste"):
    """Matte granular grey solder paste shader."""
    mat, nt, bsdf = _principled(name)
    bsdf.inputs["Base Color"].default_value = (0.33, 0.34, 0.35, 1.0)
    bsdf.inputs["Metallic"].default_value = 0.28
    bsdf.inputs["Roughness"].default_value = 0.72
    bsdf.inputs["Specular IOR Level"].default_value = 0.40

    tc = nt.nodes.new("ShaderNodeTexCoord")
    vor = nt.nodes.new("ShaderNodeTexVoronoi")
    vor.inputs["Scale"].default_value = 8500.0
    nt.links.new(tc.outputs["Object"], vor.inputs["Vector"])

    bump = nt.nodes.new("ShaderNodeBump")
    bump.inputs["Strength"].default_value = 0.45
    bump.inputs["Distance"].default_value = 0.000025
    nt.links.new(vor.outputs["Distance"], bump.inputs["Height"])
    nt.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])
    return mat


def build_shared_board_materials():
    """Return dict of consistent PCB, ENIG gold, mirror solder, QFP, and 0402 materials."""
    pcb_alb, pcb_hgt = generate_black_pcb_textures(BOARD_W, BOARD_H, qfp_half_mm=3.5)
    qfp_alb, qfp_hgt = generate_qfp_top_textures()
    return {
        "pcb": build_pcb_material("M_BlackPCB", pcb_alb, pcb_hgt),
        "gold": build_metal_material("M_ENIG_Gold", (1.000, 0.766, 0.336),
                                     0.12, 0.20, noise_scale=1500.0, bump_strength=0.02, coat_weight=0.05),
        "solder_mirror": build_metal_material("M_MirrorSilverSolder", (0.972, 0.960, 0.915),
                                              0.04, 0.09, noise_scale=2000.0, bump_strength=0.01, coat_weight=0.15),
        "paste": build_solder_paste_material("M_SolderPaste"),
        "qfp_epoxy": build_qfp_top_material("M_QFP_Epoxy", qfp_alb, qfp_hgt),
        "qfp_lead": build_metal_material("M_QFP_Lead", (0.90, 0.90, 0.91),
                                         0.10, 0.16, noise_scale=1800.0),
        "res_body": build_dielectric_material("M_0402_ResBody", (0.020, 0.022, 0.025),
                                              0.46, 0.58, scale=2200.0, bump_str=0.04, spec_level=0.25),
        "cap_body": build_dielectric_material("M_0402_CapBody", (0.46, 0.29, 0.14),
                                              0.32, 0.46, scale=2000.0, bump_str=0.04, spec_level=0.35),
        "end_cap": build_metal_material("M_0402_EndCap", (0.95, 0.95, 0.94),
                                        0.08, 0.14, noise_scale=1800.0),
    }


# ---------------------------------------------------------------------------
# Board Layout & Reusable Component Builders
# ---------------------------------------------------------------------------

def get_board_layout():
    """Return exact pad/component layout matching Shot B of Scene 1."""
    pitch = 0.5 * MM
    qfp_pads = []
    for i in range(12):
        off = (i - 5.5) * pitch
        qfp_pads.append((-4.38 * MM, off, 1.42 * MM, 0.30 * MM, (-3.5 * MM, off, Vector((-1.0, 0.0, 0.0)))))
        qfp_pads.append((4.38 * MM, off, 1.42 * MM, 0.30 * MM, (3.5 * MM, off, Vector((1.0, 0.0, 0.0)))))
        qfp_pads.append((off, -4.38 * MM, 0.30 * MM, 1.42 * MM, (off, -3.5 * MM, Vector((0.0, -1.0, 0.0)))))
        qfp_pads.append((off, 4.38 * MM, 0.30 * MM, 1.42 * MM, (off, 3.5 * MM, Vector((0.0, 1.0, 0.0)))))

    res_positions = []
    res_pads = []
    for idx in range(6):
        rx = (-3.75 + idx * 1.5) * MM
        for ry in (-7.2 * MM, 7.2 * MM):
            res_positions.append((rx, ry, math.pi * 0.5))
            for sign in (-1.0, 1.0):
                res_pads.append((rx, ry + sign * 0.52 * MM, 0.56 * MM, 0.54 * MM))

    cap_positions = []
    cap_pads = []
    for idx in range(6):
        cy = (-3.75 + idx * 1.5) * MM
        for cx in (-7.2 * MM, 7.2 * MM):
            cap_positions.append((cx, cy, 0.0))
            for sign in (-1.0, 1.0):
                cap_pads.append((cx + sign * 0.52 * MM, cy, 0.54 * MM, 0.56 * MM))

    via_coords = [
        (-5.8 * MM, -5.8 * MM), (5.8 * MM, -5.8 * MM), (-5.8 * MM, 5.8 * MM), (5.8 * MM, 5.8 * MM),
        (-9.2 * MM, -2.5 * MM), (-9.2 * MM, 2.5 * MM), (9.2 * MM, -2.5 * MM), (9.2 * MM, 2.5 * MM),
        (-2.5 * MM, -9.2 * MM), (2.5 * MM, -9.2 * MM), (-2.5 * MM, 9.2 * MM), (2.5 * MM, 9.2 * MM),
    ]
    return {
        "qfp_pads": qfp_pads,
        "res_positions": res_positions,
        "res_pads": res_pads,
        "cap_positions": cap_positions,
        "cap_pads": cap_pads,
        "via_coords": via_coords,
    }


def append_0402_to_bmesh(bm_body, bm_caps, bm_solder, cx, cy, z_pad_top, yaw=0.0, add_solder=True):
    body_l = 0.60 * MM
    cap_l = 0.22 * MM
    w = 0.48 * MM
    h = 0.34 * MM
    z_base = z_pad_top + 0.03 * MM

    xf = Matrix.Translation((cx, cy, z_base)) @ Matrix.Rotation(yaw, 4, "Z")
    ret_b = bmesh.ops.create_cube(bm_body, size=1.0)
    for v in ret_b["verts"]:
        v.co = xf @ Vector((v.co.x * body_l, v.co.y * w, (v.co.z + 0.5) * h))

    for sign in (-1.0, 1.0):
        ret_c = bmesh.ops.create_cube(bm_caps, size=1.0)
        x_off = sign * (body_l * 0.5 + cap_l * 0.38)
        for v in ret_c["verts"]:
            p = Vector((v.co.x * cap_l + x_off, v.co.y * (w + 0.05 * MM),
                        (v.co.z + 0.5) * (h + 0.05 * MM) - 0.025 * MM))
            v.co = xf @ p

    if not add_solder or bm_solder is None:
        return

    for sign in (-1.0, 1.0):
        segs = 6
        fx_inner = sign * (body_l * 0.5 + cap_l * 0.72)
        fx_outer = sign * (0.72 * MM)
        fw = 0.46 * MM
        fh = 0.26 * MM
        top_l, top_r, bot_l, bot_r = [], [], [], []
        bz = -0.03 * MM
        rot_z = Matrix.Translation((cx, cy, 0.0)) @ Matrix.Rotation(yaw, 4, "Z")
        for s in range(segs + 1):
            t = s / float(segs)
            px = fx_inner + (fx_outer - fx_inner) * t
            pz = z_pad_top + 0.025 * MM + fh * ((1.0 - t) ** 1.8)
            top_l.append(bm_solder.verts.new(rot_z @ Vector((px, -fw * 0.5, pz))))
            top_r.append(bm_solder.verts.new(rot_z @ Vector((px, fw * 0.5, pz))))
            bot_l.append(bm_solder.verts.new(rot_z @ Vector((px, -fw * 0.5, bz))))
            bot_r.append(bm_solder.verts.new(rot_z @ Vector((px, fw * 0.5, bz))))
        for s in range(segs):
            bm_solder.faces.new((top_l[s], top_r[s], top_r[s + 1], top_l[s + 1]))
            bm_solder.faces.new((bot_l[s + 1], bot_r[s + 1], bot_r[s], bot_l[s]))
            bm_solder.faces.new((bot_l[s], top_l[s], top_l[s + 1], bot_l[s + 1]))
            bm_solder.faces.new((top_r[s], bot_r[s], bot_r[s + 1], top_r[s + 1]))
        bm_solder.faces.new((bot_l[0], bot_r[0], top_r[0], top_l[0]))
        bm_solder.faces.new((top_l[-1], top_r[-1], bot_r[-1], bot_l[-1]))


def append_gullwing_to_bmesh(bm_leads, bm_solder, px, py, side_dir, z_pad_top, add_solder=True):
    fwd = side_dir.normalized()
    right = Vector((-fwd.y, fwd.x, 0.0))

    lead_w = 0.17 * MM
    lead_t = 0.11 * MM
    pts = [
        (-0.08 * MM, 0.62 * MM),
        (0.28 * MM, 0.62 * MM),
        (0.42 * MM, 0.48 * MM),
        (0.58 * MM, 0.18 * MM),
        (0.75 * MM, 0.11 * MM),
        (1.08 * MM, 0.11 * MM),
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

    if not add_solder or bm_solder is None:
        return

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


def build_bare_black_pcb(col, mats, prefix="PCB"):
    """Build matte-black PCB substrate + ENIG gold pads + vias."""
    layout = get_board_layout()

    bm_board = bmesh.new()
    add_rounded_box(bm_board, (0.0, 0.0, -BOARD_T * 0.5), (BOARD_W, BOARD_H, BOARD_T),
                    bevel=0.22 * MM, bevel_segs=2)
    ob_board = finalize_bmesh(bm_board, f"{prefix}_Board", col, mat=mats["pcb"],
                              smooth=True, board_uv=(BOARD_W * 0.5, BOARD_H * 0.5))
    add_weighted_normal(ob_board)

    bm_gold = bmesh.new()
    for cx, cy, sx, sy, _ in layout["qfp_pads"]:
        add_rounded_box(bm_gold, (cx, cy, PAD_ZC), (sx, sy, PAD_H), bevel=0.015 * MM, bevel_segs=1)
    for cx, cy, sx, sy in layout["res_pads"]:
        add_rounded_box(bm_gold, (cx, cy, PAD_ZC), (sx, sy, PAD_H), bevel=0.015 * MM, bevel_segs=1)
    for cx, cy, sx, sy in layout["cap_pads"]:
        add_rounded_box(bm_gold, (cx, cy, PAD_ZC), (sx, sy, PAD_H), bevel=0.015 * MM, bevel_segs=1)
    for vx, vy in layout["via_coords"]:
        ret_v = bmesh.ops.create_cone(bm_gold, cap_ends=True, cap_tris=True, segments=20,
                                      radius1=0.28 * MM, radius2=0.28 * MM, depth=PAD_H)
        for v in ret_v["verts"]:
            v.co += Vector((vx, vy, PAD_ZC))

    ob_gold = finalize_bmesh(bm_gold, f"{prefix}_ENIGPads", col, mat=mats["gold"],
                             smooth=True, uv_scale=600.0)
    add_weighted_normal(ob_gold)
    ob_gold.parent = ob_board
    return ob_board, ob_gold, layout


def build_paste_deposits(col, mat_paste, prefix="Paste"):
    """Build crisp matte-grey solder paste bricks on every ENIG gold pad."""
    layout = get_board_layout()
    bm = bmesh.new()
    paste_h = 0.11 * MM
    paste_zc = Z_PAD_TOP + paste_h * 0.5 - 0.015 * MM  # overlaps pad slightly, clears top by 0.095mm

    for cx, cy, sx, sy, _ in layout["qfp_pads"]:
        add_rounded_box(bm, (cx, cy, paste_zc), (sx * 0.78, sy * 0.72, paste_h), bevel=0.012 * MM, bevel_segs=1)
    for cx, cy, sx, sy in layout["res_pads"]:
        add_rounded_box(bm, (cx, cy, paste_zc), (sx * 0.78, sy * 0.78, paste_h), bevel=0.015 * MM, bevel_segs=1)
    for cx, cy, sx, sy in layout["cap_pads"]:
        add_rounded_box(bm, (cx, cy, paste_zc), (sx * 0.78, sy * 0.78, paste_h), bevel=0.015 * MM, bevel_segs=1)

    ob_paste = finalize_bmesh(bm, f"{prefix}_Deposits", col, mat=mat_paste, smooth=True, uv_scale=900.0)
    add_weighted_normal(ob_paste)
    return ob_paste


def build_standalone_0402(name, col, is_cap, mats):
    """Build a single 0402 SMD resistor or capacitor centered at local (0,0,0) pad-contact base."""
    bm = bmesh.new()
    body_l = 0.60 * MM
    cap_l = 0.22 * MM
    w = 0.48 * MM
    h = 0.34 * MM

    add_rounded_box(bm, (0.0, 0.0, h * 0.5), (body_l, w, h), bevel=0.015 * MM, bevel_segs=1, mat_index=0)
    for sign in (-1.0, 1.0):
        x_off = sign * (body_l * 0.5 + cap_l * 0.38)
        add_rounded_box(bm, (x_off, 0.0, h * 0.5), (cap_l, w + 0.05 * MM, h + 0.05 * MM),
                        bevel=0.015 * MM, bevel_segs=1, mat_index=1)

    ob = finalize_bmesh(bm, name, col, mat=None, smooth=False, uv_scale=1200.0)
    ob.data.materials.append(mats["cap_body"] if is_cap else mats["res_body"])
    ob.data.materials.append(mats["end_cap"])
    return ob


def build_qfp_mcu_assembly(col, mats, prefix="QFP"):
    """Build standalone QFP-48 MCU + 48 gull-wing leads parented to MCU body."""
    layout = get_board_layout()

    bm_qfp = bmesh.new()
    add_rounded_box(bm_qfp, (0.0, 0.0, 0.76 * MM), (7.0 * MM, 7.0 * MM, 1.32 * MM),
                    bevel=0.14 * MM, bevel_segs=2)
    ob_qfp = finalize_bmesh(bm_qfp, f"{prefix}_MCU", col, mat=mats["qfp_epoxy"],
                            smooth=True, board_uv=(3.5 * MM, 3.5 * MM))
    add_weighted_normal(ob_qfp)

    bm_leads = bmesh.new()
    for _, _, _, _, (px, py, sdir) in layout["qfp_pads"]:
        append_gullwing_to_bmesh(bm_leads, None, px, py, sdir, Z_PAD_TOP, add_solder=False)
    ob_leads = finalize_bmesh(bm_leads, f"{prefix}_Leads", col, mat=mats["qfp_lead"], smooth=True, uv_scale=1000.0)
    ob_leads.parent = ob_qfp
    return ob_qfp, ob_leads


def build_reflowed_pcb_assembly(col, mats, prefix="ReflowPCB"):
    """Build the complete reflowed matte-black PCB with ENIG gold, QFP-48, 0402 arrays, and mirror fillets."""
    ob_board, ob_gold, layout = build_bare_black_pcb(col, mats, prefix=prefix)

    bm_qfp = bmesh.new()
    add_rounded_box(bm_qfp, (0.0, 0.0, 0.76 * MM), (7.0 * MM, 7.0 * MM, 1.32 * MM),
                    bevel=0.14 * MM, bevel_segs=2)
    ob_qfp = finalize_bmesh(bm_qfp, f"{prefix}_QFP_MCU", col, mat=mats["qfp_epoxy"],
                            smooth=True, board_uv=(3.5 * MM, 3.5 * MM))
    add_weighted_normal(ob_qfp)
    ob_qfp.parent = ob_board

    bm_leads = bmesh.new()
    bm_solder = bmesh.new()
    for _, _, _, _, (px, py, sdir) in layout["qfp_pads"]:
        append_gullwing_to_bmesh(bm_leads, bm_solder, px, py, sdir, Z_PAD_TOP, add_solder=True)

    bm_rb = bmesh.new()
    bm_cb = bmesh.new()
    bm_ec = bmesh.new()
    for rx, ry, yaw in layout["res_positions"]:
        append_0402_to_bmesh(bm_rb, bm_ec, bm_solder, rx, ry, Z_PAD_TOP, yaw=yaw, add_solder=True)
    for cx, cy, yaw in layout["cap_positions"]:
        append_0402_to_bmesh(bm_cb, bm_ec, bm_solder, cx, cy, Z_PAD_TOP, yaw=yaw, add_solder=True)

    obs = [ob_board, ob_gold, ob_qfp]
    for name, bm, mat, sm in (
        (f"{prefix}_QFPLeads", bm_leads, mats["qfp_lead"], True),
        (f"{prefix}_MirrorSolder", bm_solder, mats["solder_mirror"], True),
        (f"{prefix}_0402Res", bm_rb, mats["res_body"], False),
        (f"{prefix}_0402Caps", bm_cb, mats["cap_body"], False),
        (f"{prefix}_0402EndCaps", bm_ec, mats["end_cap"], False),
    ):
        o = finalize_bmesh(bm, name, col, mat=mat, smooth=sm, uv_scale=1000.0)
        o.parent = ob_board
        obs.append(o)
    return ob_board, obs


# ---------------------------------------------------------------------------
# Studio Lighting, World, Compositor & EEVEE Configuration
# ---------------------------------------------------------------------------

def setup_studio_lighting(col, prefix="Studio", energy_scale=1.0):
    """3-point studio rim lighting rig matching Scene 1 Shot B lookdev."""
    specs = [
        (f"{prefix}_Key", (0.16, 0.10), 0.65 * energy_scale, (0.98, 0.99, 1.0), Vector((-0.07, -0.13, 0.24)), Vector((0.0, 0.0, 0.4 * MM))),
        (f"{prefix}_Fill", (0.26, 0.20), 0.20 * energy_scale, (0.72, 0.84, 1.0), Vector((0.20, -0.12, 0.16)), Vector((0.0, 0.0, 0.2 * MM))),
        (f"{prefix}_RimBack", (0.22, 0.025), 0.55 * energy_scale, (0.94, 0.97, 1.0), Vector((0.14, 0.20, 0.08)), Vector((0.0, 0.0, 0.4 * MM))),
        (f"{prefix}_RimSide", (0.18, 0.025), 0.40 * energy_scale, (1.0, 0.94, 0.86), Vector((-0.22, 0.12, 0.06)), Vector((-2.0 * MM, 0.0, 0.3 * MM))),
    ]
    lights = []
    for name, (sx, sy), energy, color, loc, tgt in specs:
        ld = bpy.data.lights.new(name, "AREA")
        ld.shape = "RECTANGLE"
        ld.size = sx
        ld.size_y = sy
        ld.energy = energy
        ld.color = color
        lo = bpy.data.objects.new(name, ld)
        link_object(lo, col)
        lo.location = loc
        lo.rotation_euler = (tgt - loc).to_track_quat("-Z", "Y").to_euler()
        lights.append(lo)
    return lights


def setup_world_and_compositor(scene, bg_strength=0.25, glare_thresh=2.2, glare_strength=0.06):
    world = bpy.data.worlds.new("StudioDark")
    scene.world = world
    bg = next(n for n in world.node_tree.nodes if n.type == "BACKGROUND")
    bg.inputs["Color"].default_value = (0.018, 0.020, 0.024, 1.0)
    bg.inputs["Strength"].default_value = bg_strength

    cng = bpy.data.node_groups.new("Scene_Comp", "CompositorNodeTree")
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
    glare.inputs["Threshold"].default_value = glare_thresh
    glare.inputs["Strength"].default_value = glare_strength
    glare.inputs["Size"].default_value = 6

    cng.links.new(rl.outputs["Image"], glare.inputs["Image"])
    cng.links.new(glare.outputs["Image"], out.inputs[0])


def configure_scene_eevee(scene, frame_start=1, frame_end=90, samples=48):
    scene.unit_settings.system = "METRIC"
    scene.unit_settings.scale_length = 1.0
    scene.unit_settings.length_unit = "METERS"

    r = scene.render
    r.engine = "BLENDER_EEVEE"
    r.resolution_x = 1080
    r.resolution_y = 1920
    r.resolution_percentage = 100
    r.fps = 30
    scene.frame_start = frame_start
    scene.frame_end = frame_end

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


def render_frame_list(scene, frames, out_dir, single_path=None):
    os.makedirs(out_dir, exist_ok=True)
    files = []
    for f in frames:
        scene.frame_set(f)
        out_path = single_path if single_path else os.path.join(out_dir, f"frame_{f:04d}.png")
        if os.path.exists(out_path):
            try:
                os.remove(out_path)
            except OSError:
                pass
        scene.render.filepath = out_path
        bpy.ops.render.render(write_still=True)
        files.append(out_path)
    return files
