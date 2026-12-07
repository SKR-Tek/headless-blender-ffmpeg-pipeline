"""Scene 2 (0:03-0:15, 360 frames — Stencil & Solder Paste).

Laser-cut brushed stainless steel stencil aligned over the bare matte-black ENIG
PCB. An angled stainless squeegee sweeps smoothly across the stencil, rolling a
bead of matte-grey solder paste and filling the apertures, then the stencil lifts
vertically to reveal crisp, uniform paste deposits on the gold pads.

Usage:
  blender -b --factory-startup --python-exit-code 1 -P scripts/scene02_stencil.py -- --preview
  blender -b --factory-startup --python-exit-code 1 -P scripts/scene02_stencil.py -- --frames 1-360
"""
import argparse
import math
import os
import sys

import bmesh
import bpy
from mathutils import Euler, Vector

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import pcb_common as pc  # noqa: E402

MM = pc.MM


def build_brushed_steel_material(name="M_BrushedSteel"):
    mat, nt, bsdf = pc._principled(name)
    bsdf.inputs["Base Color"].default_value = (0.64, 0.65, 0.67, 1.0)
    bsdf.inputs["Metallic"].default_value = 1.0

    tc = nt.nodes.new("ShaderNodeTexCoord")
    mp = nt.nodes.new("ShaderNodeMapping")
    mp.inputs["Scale"].default_value = (120.0, 2400.0, 120.0)  # horizontal brushed streaks
    nt.links.new(tc.outputs["Object"], mp.inputs["Vector"])

    noise = nt.nodes.new("ShaderNodeTexNoise")
    noise.inputs["Scale"].default_value = 4.0
    noise.inputs["Detail"].default_value = 8.0
    nt.links.new(mp.outputs["Vector"], noise.inputs["Vector"])

    mr = nt.nodes.new("ShaderNodeMapRange")
    mr.inputs["From Min"].default_value = 0.25
    mr.inputs["From Max"].default_value = 0.75
    mr.inputs["To Min"].default_value = 0.16
    mr.inputs["To Max"].default_value = 0.28
    nt.links.new(noise.outputs["Fac"], mr.inputs["Value"])
    nt.links.new(mr.outputs["Result"], bsdf.inputs["Roughness"])

    bump = nt.nodes.new("ShaderNodeBump")
    bump.inputs["Strength"].default_value = 0.045
    bump.inputs["Distance"].default_value = 0.000012
    nt.links.new(noise.outputs["Fac"], bump.inputs["Height"])
    nt.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])
    return mat


def build_laser_cut_stencil(col, layout, mat_steel):
    """Build an exact grid-subdivided manifold stainless steel stencil with clean pad apertures."""
    # Slightly narrower than 36x48mm PCB (34x44mm) so matte-black PCB edge frames the stencil cleanly
    sw, sh = 34.0 * MM, 44.0 * MM
    st_thick = 0.12 * MM

    # Collect aperture rectangles (cx, cy, hx, hy) aligned directly to ENIG pad centers
    apertures = []
    for cx, cy, sx, sy, _ in layout["qfp_pads"]:
        apertures.append((cx, cy, sx * 0.44, sy * 0.40))
    for cx, cy, sx, sy in layout["res_pads"]:
        apertures.append((cx, cy, sx * 0.44, sy * 0.44))
    for cx, cy, sx, sy in layout["cap_pads"]:
        apertures.append((cx, cy, sx * 0.44, sy * 0.44))

    xs = {-sw * 0.5, sw * 0.5}
    ys = {-sh * 0.5, sh * 0.5}
    for cx, cy, hx, hy in apertures:
        xs.add(round(cx - hx, 7))
        xs.add(round(cx + hx, 7))
        ys.add(round(cy - hy, 7))
        ys.add(round(cy + hy, 7))

    xs = sorted(xs)
    ys = sorted(ys)

    def in_aperture(mx, my):
        for cx, cy, hx, hy in apertures:
            if abs(mx - cx) < hx - 1e-8 and abs(my - cy) < hy - 1e-8:
                return True
        return False

    bm = bmesh.new()
    grid = [[None] * len(xs) for _ in range(len(ys))]
    for j, y in enumerate(ys):
        for i, x in enumerate(xs):
            grid[j][i] = bm.verts.new((x, y, 0.0))

    for j in range(len(ys) - 1):
        my = 0.5 * (ys[j] + ys[j + 1])
        for i in range(len(xs) - 1):
            mx = 0.5 * (xs[i] + xs[i + 1])
            if not in_aperture(mx, my):
                bm.faces.new((grid[j][i], grid[j][i + 1], grid[j + 1][i + 1], grid[j + 1][i]))

    # Remove unused vertices inside apertures before extruding
    for v in list(bm.verts):
        if not v.link_faces:
            bm.verts.remove(v)

    ret = bmesh.ops.extrude_face_region(bm, geom=bm.faces[:])
    top_verts = [g for g in ret["geom"] if isinstance(g, bmesh.types.BMVert)]
    for v in top_verts:
        v.co.z += st_thick

    ob_stencil = pc.finalize_bmesh(bm, "Shot2_Stencil", col, mat=mat_steel, smooth=False, uv_scale=80.0)
    return ob_stencil


def build_squeegee(col, mat_steel, mat_holder):
    """Angled stainless steel squeegee blade + anodized aluminum clamp bar (origin at bottom wiping edge)."""
    blade_w = 28.0 * MM
    blade_h = 10.0 * MM
    blade_t = 0.55 * MM

    bm_b = bmesh.new()
    # Bottom edge sits cleanly at local Z=0 (no dipping below Z=0 when tilted)
    pc.add_rounded_box(bm_b, (0.0, 0.0, blade_h * 0.5 + 0.03 * MM), (blade_w, blade_t, blade_h),
                       bevel=0.05 * MM, bevel_segs=2)
    ob_blade = pc.finalize_bmesh(bm_b, "Shot2_SqueegeeBlade", col, mat=mat_steel, smooth=True, uv_scale=120.0)
    pc.add_weighted_normal(ob_blade)

    bm_h = bmesh.new()
    pc.add_rounded_box(bm_h, (0.0, 0.0, blade_h + 2.5 * MM), (blade_w + 2.0 * MM, 3.6 * MM, 5.5 * MM),
                       bevel=0.22 * MM, bevel_segs=2)
    ob_holder = pc.finalize_bmesh(bm_h, "Shot2_SqueegeeHolder", col, mat=mat_holder, smooth=True, uv_scale=80.0)
    pc.add_weighted_normal(ob_holder)
    ob_holder.parent = ob_blade
    return ob_blade, ob_holder


def build_paste_bead(col, mat_paste):
    """Rolling solder paste bead pushed ahead of the squeegee blade (aligned along Y)."""
    bm = bmesh.new()
    bmesh.ops.create_cone(bm, cap_ends=True, cap_tris=True, segments=20,
                          radius1=0.65 * MM, radius2=0.65 * MM, depth=26.0 * MM)
    for v in bm.verts:
        # Align cylinder along Y axis with subtle organic lumpiness
        x = v.co.x
        y = v.co.z
        z = v.co.y
        lump = 1.0 + 0.10 * math.sin(y * 1600.0) + 0.06 * math.cos(y * 3100.0)
        v.co = Vector((x * 1.15 * lump, y, max(-0.02 * MM, z * 0.75 * lump + 0.42 * MM)))
    ob = pc.finalize_bmesh(bm, "Shot2_PasteBead", col, mat=mat_paste, smooth=True, uv_scale=400.0)
    return ob


def build_animated_paste_cols(col, layout, mat_paste, sweep_start_f=41, sweep_end_f=220,
                              x_start=-10.5 * MM, x_end=10.5 * MM):
    """Group paste bricks into X-columns aligned directly on ENIG pads, filling behind squeegee."""
    cols = {}
    for cx, cy, sx, sy, _ in layout["qfp_pads"]:
        key = round(cx, 6)
        cols.setdefault(key, []).append((cx, cy, sx * 0.80, sy * 0.72))
    for cx, cy, sx, sy in layout["res_pads"]:
        key = round(cx, 6)
        cols.setdefault(key, []).append((cx, cy, sx * 0.80, sy * 0.80))
    for cx, cy, sx, sy in layout["cap_pads"]:
        key = round(cx, 6)
        cols.setdefault(key, []).append((cx, cy, sx * 0.80, sy * 0.80))

    # Flush with stencil top (0.178mm) when filled, overlapping pad top (0.050mm) cleanly
    paste_h = 0.145 * MM
    paste_zc = pc.Z_PAD_TOP + paste_h * 0.5 - 0.017 * MM
    z_hidden = -0.18 * MM

    col_obs = []
    for idx, (x_key, pads) in enumerate(sorted(cols.items())):
        bm = bmesh.new()
        for cx, cy, wx, wy in pads:
            pc.add_rounded_box(bm, (cx, cy, paste_zc), (wx, wy, paste_h), bevel=0.010 * MM, bevel_segs=1)
        ob = pc.finalize_bmesh(bm, f"Shot2_PasteCol_{idx:02d}", col, mat=mat_paste, smooth=True, uv_scale=900.0)
        pc.add_weighted_normal(ob)

        frac = (x_key - x_start) / max(1e-6, (x_end - x_start))
        f_pass = sweep_start_f + frac * (sweep_end_f - sweep_start_f)
        f_pre = max(1, int(round(f_pass)) - 2)
        f_post = min(360, int(round(f_pass)) + 2)

        ob.location.z = z_hidden
        ob.keyframe_insert("location", frame=1)
        ob.keyframe_insert("location", frame=f_pre)
        ob.location.z = 0.0
        ob.keyframe_insert("location", frame=f_post)
        ob.keyframe_insert("location", frame=360)
        pc.set_interpolation(ob, interp="LINEAR")
        col_obs.append(ob)
    return col_obs


def build_scene(samples=48):
    pc.clear_scene()
    scene = bpy.context.scene
    pc.configure_scene_eevee(scene, frame_start=1, frame_end=360, samples=samples)
    pc.setup_world_and_compositor(scene)

    col_pcb = pc.ensure_collection("Shot2_PCB")
    col_tools = pc.ensure_collection("Shot2_StencilTools")
    col_lights = pc.ensure_collection("Shot2_Lights")
    col_cam = pc.ensure_collection("Camera_Rig")

    mats = pc.build_shared_board_materials()
    # Darken & matte-up paste slightly so grey paste deposits contrast sharply against brushed steel & gold pads
    bsdf_p = next(n for n in mats["paste"].node_tree.nodes if n.type == "BSDF_PRINCIPLED")
    bsdf_p.inputs["Base Color"].default_value = (0.20, 0.21, 0.23, 1.0)
    bsdf_p.inputs["Metallic"].default_value = 0.18
    bsdf_p.inputs["Roughness"].default_value = 0.78

    mat_steel = build_brushed_steel_material("M_Shot2_BrushedSteel")
    mat_holder = pc.build_dielectric_material("M_Shot2_SqueegeeHolder", (0.03, 0.035, 0.042),
                                              0.35, 0.48, scale=800.0, bump_str=0.04, spec_level=0.35)

    _, _, layout = pc.build_bare_black_pcb(col_pcb, mats, prefix="Shot2_PCB")
    ob_stencil = build_laser_cut_stencil(col_tools, layout, mat_steel)
    ob_blade, _ = build_squeegee(col_tools, mat_steel, mat_holder)
    ob_bead = build_paste_bead(col_tools, mats["paste"])
    build_animated_paste_cols(col_pcb, layout, mats["paste"], sweep_start_f=41, sweep_end_f=220,
                              x_start=-10.5 * MM, x_end=10.5 * MM)

    # Stencil sits flat & parallel 0.008mm above ENIG pads (top at 0.058 + 0.120 = 0.178mm)
    z_stencil_rest = pc.Z_PAD_TOP + 0.008 * MM
    z_stencil_top = z_stencil_rest + 0.12 * MM

    # 1. Stencil animation: lower (1-40), flat (41-255), vertical lift completely above camera view (256-325)
    for f, z_val in ((1, z_stencil_rest + 2.5 * MM), (40, z_stencil_rest),
                     (255, z_stencil_rest), (325, z_stencil_rest + 18.0 * MM), (360, z_stencil_rest + 18.0 * MM)):
        ob_stencil.location = Vector((0.0, 0.0, z_val))
        ob_stencil.keyframe_insert("location", frame=f)
    pc.set_interpolation(ob_stencil, interp="BEZIER")

    # 2. Squeegee blade rides directly on stencil top (z = z_stencil_top) sweeping -10.5mm -> +10.5mm
    x_start, x_end = -10.5 * MM, 10.5 * MM
    sq_rot = Euler((0.0, math.radians(-24.0), math.radians(90.0)), "XYZ")
    ob_blade.rotation_euler = sq_rot

    for f, x_val, z_val in (
        (1, x_start, z_stencil_top + 6.0 * MM),
        (40, x_start, z_stencil_top),
        (180, 1.8 * MM, z_stencil_top),   # midpoint: filled paste left, rolling bead center, open ENIG gold right!
        (220, x_end, z_stencil_top),
        (255, x_end + 10.0 * MM, z_stencil_top + 18.0 * MM),
        (360, x_end + 10.0 * MM, z_stencil_top + 18.0 * MM),
    ):
        ob_blade.location = Vector((x_val, 0.0, z_val))
        ob_blade.keyframe_insert("location", frame=f)
    pc.set_interpolation(ob_blade, interp="LINEAR", constant_frames=())

    # 3. Rolling paste bead on +X leading edge of squeegee blade
    for f, x_val, z_val, sc in (
        (1, x_start + 0.75 * MM, z_stencil_top + 6.0 * MM, (1.0, 1.0, 1.0)),
        (40, x_start + 0.75 * MM, z_stencil_top, (1.0, 1.0, 1.0)),
        (180, 2.55 * MM, z_stencil_top, (0.95, 0.90, 0.90)),
        (220, x_end + 0.75 * MM, z_stencil_top, (0.85, 0.75, 0.75)),
        (255, x_end + 10.75 * MM, z_stencil_top + 18.0 * MM, (0.5, 0.4, 0.4)),
        (360, x_end + 10.75 * MM, z_stencil_top + 18.0 * MM, (0.01, 0.01, 0.01)),
    ):
        ob_bead.location = Vector((x_val, 0.0, z_val))
        ob_bead.scale = sc
        ob_bead.keyframe_insert("location", frame=f)
        ob_bead.keyframe_insert("scale", frame=f)
    pc.set_interpolation(ob_bead, interp="LINEAR")

    # Studio 3-point rim lighting (elevated soft key + controlled rim so stencil apertures & gold pads read sharply)
    pc.setup_studio_lighting(col_lights, prefix="Shot2_Studio", energy_scale=0.42)
    l_top_d = bpy.data.lights.new("Shot2_TopSoftFill", "AREA")
    l_top_d.shape = "RECTANGLE"
    l_top_d.size = 0.22
    l_top_d.size_y = 0.22
    l_top_d.energy = 0.45
    l_top_d.color = (0.96, 0.98, 1.0)
    l_top = bpy.data.objects.new("Shot2_TopSoftFill", l_top_d)
    pc.link_object(l_top, col_lights)
    l_top.location = Vector((0.02, -0.06, 0.24))
    l_top.rotation_euler = (Vector((0.0, 0.0, 0.0)) - l_top.location).to_track_quat("-Z", "Y").to_euler()

    # Camera: elevated ~38 deg macro angle + deep sharp DOF so apertures, paste & squeegee are crisp with zero skew
    cam_data = bpy.data.cameras.new("HeroCam")
    cam_data.lens = 45.0
    cam_data.sensor_width = 36.0
    cam_data.sensor_fit = "HORIZONTAL"
    cam_data.clip_start = 0.5 * MM
    cam_data.clip_end = 500.0 * MM
    cam_data.dof.use_dof = True
    cam_data.dof.aperture_fstop = 56.0

    cam = bpy.data.objects.new("HeroCam", cam_data)
    pc.link_object(cam, col_cam)
    scene.camera = cam

    focus_tgt = bpy.data.objects.new("HeroCam_Focus", None)
    focus_tgt.empty_display_size = 1.0 * MM
    pc.link_object(focus_tgt, col_cam)
    cam_data.dof.focus_object = focus_tgt

    cam_keyframes = [
        (1, Vector((-11.0 * MM, -19.5 * MM, 15.5 * MM)), Vector((-0.5 * MM, -1.5 * MM, 0.2 * MM))),
        (180, Vector((-9.5 * MM, -18.0 * MM, 14.5 * MM)), Vector((0.0, -0.5 * MM, 0.2 * MM))),
        (255, Vector((-9.5 * MM, -18.0 * MM, 14.5 * MM)), Vector((-0.5 * MM, -0.8 * MM, 0.2 * MM))),
        (360, Vector((-7.5 * MM, -15.5 * MM, 12.0 * MM)), Vector((-1.0 * MM, -1.2 * MM, 0.15 * MM))),
    ]
    for f, loc, tgt in cam_keyframes:
        cam.location = loc
        cam.rotation_euler = (tgt - loc).to_track_quat("-Z", "Y").to_euler()
        cam.keyframe_insert("location", frame=f)
        cam.keyframe_insert("rotation_euler", frame=f)
        focus_tgt.location = tgt
        focus_tgt.keyframe_insert("location", frame=f)
    pc.set_interpolation(cam, interp="BEZIER")
    pc.set_interpolation(focus_tgt, interp="BEZIER")
    return scene


def main():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    p = argparse.ArgumentParser(description="Scene 2: Stencil & Solder Paste")
    p.add_argument("--preview", action="store_true", help="Render midpoint frame 180 to renders/preview_all/scene02_mid.png")
    p.add_argument("--frames", default="1-360")
    p.add_argument("--out", default="")
    p.add_argument("--samples", type=int, default=48)
    p.add_argument("--build-only", action="store_true")
    p.add_argument("--save-blend", default="")
    args = p.parse_args(argv)

    scene = build_scene(samples=args.samples)
    if args.save_blend:
        sp = os.path.abspath(args.save_blend)
        os.makedirs(os.path.dirname(sp), exist_ok=True)
        bpy.ops.wm.save_as_mainfile(filepath=sp)
    if args.build_only:
        return
    if args.preview:
        out_dir = os.path.abspath(args.out or os.path.join("renders", "preview_all"))
        pc.render_frame_list(scene, [180], out_dir, single_path=os.path.join(out_dir, "scene02_mid.png"))
    else:
        out_dir = os.path.abspath(args.out or os.path.join("renders", "scene02"))
        pc.render_frame_list(scene, pc.expand_frames(args.frames), out_dir)


if __name__ == "__main__":
    main()
