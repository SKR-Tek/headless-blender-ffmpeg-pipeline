"""Scene 4 (0:30-0:45, 450 frames — OTG Reflow Oven & Solder Melt).

Camera looks through the glass door of a modified benchtop OTG reflow oven with
glowing red-orange quartz heater elements, the populated matte-black PCB on a
metal rack, and an animated solder coalescence/melt transition (frames 240-360)
where dull grey paste liquefies into bright mirror-silver solder fillets.

Usage:
  blender -b --factory-startup --python-exit-code 1 -P scripts/scene04_oven.py -- --preview
  blender -b --factory-startup --python-exit-code 1 -P scripts/scene04_oven.py -- --frames 1-450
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


def build_oven_glass_material(name="M_Shot4_OvenGlass"):
    mat, nt, bsdf = pc._principled(name)
    mat.surface_render_method = "BLENDED"
    bsdf.inputs["Base Color"].default_value = (0.86, 0.92, 0.96, 1.0)
    bsdf.inputs["Metallic"].default_value = 0.0
    bsdf.inputs["Roughness"].default_value = 0.04
    bsdf.inputs["IOR"].default_value = 1.52
    bsdf.inputs["Alpha"].default_value = 0.07  # subtle reflections while keeping interior crystal clear
    bsdf.inputs["Coat Weight"].default_value = 0.35
    bsdf.inputs["Coat Roughness"].default_value = 0.02
    return mat


def build_quartz_material(name="M_Shot4_QuartzElement"):
    """Animated glowing red-orange quartz heater shader."""
    mat, nt, bsdf = pc._principled(name)
    bsdf.inputs["Base Color"].default_value = (0.18, 0.04, 0.02, 1.0)
    bsdf.inputs["Metallic"].default_value = 0.0
    bsdf.inputs["Roughness"].default_value = 0.14
    bsdf.inputs["Coat Weight"].default_value = 0.6
    bsdf.inputs["Coat Roughness"].default_value = 0.06
    bsdf.inputs["Emission Color"].default_value = (1.0, 0.18, 0.015, 1.0)
    bsdf.inputs["Emission Strength"].default_value = 12.0
    return mat, bsdf


def build_dynamic_solder_material(name="M_Shot4_DynamicSolder"):
    """Shader smoothly transitioning from dull granular grey paste (0) to mirror liquid silver (1)."""
    mat, nt, bsdf = pc._principled(name)
    val = nt.nodes.new("ShaderNodeValue")
    val.name = "MeltProgress"
    val.outputs[0].default_value = 0.0

    tc = nt.nodes.new("ShaderNodeTexCoord")
    vor = nt.nodes.new("ShaderNodeTexVoronoi")
    vor.inputs["Scale"].default_value = 8500.0
    nt.links.new(tc.outputs["Object"], vor.inputs["Vector"])

    # Base Color mix: dull grey paste -> bright silver
    mix_col = nt.nodes.new("ShaderNodeMix")
    mix_col.data_type = "RGBA"
    mix_col.inputs["A"].default_value = (0.33, 0.34, 0.35, 1.0)
    mix_col.inputs["B"].default_value = (0.972, 0.960, 0.915, 1.0)
    nt.links.new(val.outputs[0], mix_col.inputs["Factor"])
    nt.links.new(mix_col.outputs["Result"], bsdf.inputs["Base Color"])

    # Metallic: 0.28 -> 1.0
    mr_met = nt.nodes.new("ShaderNodeMapRange")
    mr_met.inputs["To Min"].default_value = 0.28
    mr_met.inputs["To Max"].default_value = 1.00
    nt.links.new(val.outputs[0], mr_met.inputs["Value"])
    nt.links.new(mr_met.outputs["Result"], bsdf.inputs["Metallic"])

    # Roughness: 0.72 -> 0.045
    mr_rgh = nt.nodes.new("ShaderNodeMapRange")
    mr_rgh.inputs["To Min"].default_value = 0.72
    mr_rgh.inputs["To Max"].default_value = 0.045
    nt.links.new(val.outputs[0], mr_rgh.inputs["Value"])
    nt.links.new(mr_rgh.outputs["Result"], bsdf.inputs["Roughness"])

    # Coat Weight: 0.0 -> 0.18
    mr_coat = nt.nodes.new("ShaderNodeMapRange")
    mr_coat.inputs["To Min"].default_value = 0.0
    mr_coat.inputs["To Max"].default_value = 0.18
    nt.links.new(val.outputs[0], mr_coat.inputs["Value"])
    nt.links.new(mr_coat.outputs["Result"], bsdf.inputs["Coat Weight"])
    bsdf.inputs["Coat Roughness"].default_value = 0.03

    # Granular bump strength melts out: 0.45 -> 0.01
    mr_bmp = nt.nodes.new("ShaderNodeMapRange")
    mr_bmp.inputs["To Min"].default_value = 0.45
    mr_bmp.inputs["To Max"].default_value = 0.01
    nt.links.new(val.outputs[0], mr_bmp.inputs["Value"])

    bump = nt.nodes.new("ShaderNodeBump")
    bump.inputs["Distance"].default_value = 0.000025
    nt.links.new(mr_bmp.outputs["Result"], bump.inputs["Strength"])
    nt.links.new(vor.outputs["Distance"], bump.inputs["Height"])
    nt.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])
    return mat, val


def build_otg_oven(col, mat_quartz, mat_glass):
    """Build benchtop OTG reflow oven chamber, metal rack, quartz tubes, and glass door."""
    mat_cavity = pc.build_metal_material("M_Shot4_OvenCavity", (0.28, 0.29, 0.31),
                                         0.26, 0.40, noise_scale=220.0, bump_strength=0.05)
    mat_rack = pc.build_metal_material("M_Shot4_OvenRack", (0.58, 0.60, 0.62),
                                       0.16, 0.28, noise_scale=300.0, bump_strength=0.03)
    mat_bezel = pc.build_dielectric_material("M_Shot4_OvenBezel", (0.025, 0.026, 0.030),
                                             0.38, 0.50, scale=400.0, bump_str=0.04, spec_level=0.35)

    # 1. Oven inner cavity box (open at front y=-28mm, extending back to y=+65mm)
    cw, cd, ch = 130.0 * MM, 93.0 * MM, 82.0 * MM
    cy_mid = 18.5 * MM
    wall_t = 3.0 * MM
    bm_cav = bmesh.new()
    pc.add_rounded_box(bm_cav, (0.0, 65.0 * MM, 4.0 * MM), (cw, wall_t, ch), bevel=0.3 * MM, bevel_segs=1)
    pc.add_rounded_box(bm_cav, (-cw * 0.5, cy_mid, 4.0 * MM), (wall_t, cd, ch), bevel=0.3 * MM, bevel_segs=1)
    pc.add_rounded_box(bm_cav, (cw * 0.5, cy_mid, 4.0 * MM), (wall_t, cd, ch), bevel=0.3 * MM, bevel_segs=1)
    pc.add_rounded_box(bm_cav, (0.0, cy_mid, -ch * 0.5 + 4.0 * MM), (cw, cd, wall_t), bevel=0.3 * MM, bevel_segs=1)
    pc.add_rounded_box(bm_cav, (0.0, cy_mid, ch * 0.5 + 4.0 * MM), (cw, cd, wall_t), bevel=0.3 * MM, bevel_segs=1)
    ob_cav = pc.finalize_bmesh(bm_cav, "Shot4_Oven_Chamber", col, mat=mat_cavity, smooth=True, uv_scale=20.0)
    pc.add_weighted_normal(ob_cav)

    # 2. Metal wire/rail reflow rack supporting PCB (PCB bottom is z = -1.6mm)
    bm_rack = bmesh.new()
    z_rack = -1.6 * MM - 0.9 * MM
    for x_bar in (-14.0 * MM, -6.0 * MM, 6.0 * MM, 14.0 * MM, -32.0 * MM, 32.0 * MM):
        pc.add_rounded_box(bm_rack, (x_bar, cy_mid, z_rack), (1.8 * MM, cd - 8.0 * MM, 1.8 * MM),
                           bevel=0.25 * MM, bevel_segs=1)
    for y_cross in (-18.0 * MM, 0.0 * MM, 18.0 * MM, 36.0 * MM):
        pc.add_rounded_box(bm_rack, (0.0, y_cross, z_rack - 1.6 * MM), (cw - 6.0 * MM, 2.2 * MM, 1.8 * MM),
                           bevel=0.25 * MM, bevel_segs=1)
    ob_rack = pc.finalize_bmesh(bm_rack, "Shot4_Oven_Rack", col, mat=mat_rack, smooth=True, uv_scale=40.0)
    pc.add_weighted_normal(ob_rack)

    # 3. Four Glowing Quartz Heater Tubes (2 upper visible in background, 2 lower under rack)
    bm_q = bmesh.new()
    tube_coords = [
        (8.0 * MM, 24.0 * MM),
        (30.0 * MM, 20.0 * MM),
        (-10.0 * MM, -16.0 * MM),
        (22.0 * MM, -16.0 * MM),
    ]
    for ty, tz in tube_coords:
        ret = bmesh.ops.create_cone(bm_q, cap_ends=True, cap_tris=True, segments=24,
                                    radius1=2.6 * MM, radius2=2.6 * MM, depth=cw - 10.0 * MM)
        for v in ret["verts"]:
            v.co = Vector((v.co.z, v.co.x + ty, v.co.y + tz))
    ob_quartz = pc.finalize_bmesh(bm_q, "Shot4_Oven_QuartzTubes", col, mat=mat_quartz, smooth=True, uv_scale=30.0)

    # 4. Oven Front Door Bezel & Tempered Glass Window (4mm forward of chamber front edge y=-28mm)
    y_door = -32.0 * MM
    bm_door = bmesh.new()
    frame_w = 10.0 * MM
    # Top, bottom, left, right bezel strips framing a generous clear viewing window
    pc.add_rounded_box(bm_door, (0.0, y_door, 40.0 * MM), (cw + 12.0 * MM, 3.5 * MM, frame_w), bevel=0.4 * MM, bevel_segs=2)
    pc.add_rounded_box(bm_door, (0.0, y_door, -32.0 * MM), (cw + 12.0 * MM, 3.5 * MM, frame_w), bevel=0.4 * MM, bevel_segs=2)
    pc.add_rounded_box(bm_door, (-cw * 0.5, y_door, 4.0 * MM), (frame_w, 3.5 * MM, ch + 4.0 * MM), bevel=0.4 * MM, bevel_segs=2)
    pc.add_rounded_box(bm_door, (cw * 0.5, y_door, 4.0 * MM), (frame_w, 3.5 * MM, ch + 4.0 * MM), bevel=0.4 * MM, bevel_segs=2)
    ob_door = pc.finalize_bmesh(bm_door, "Shot4_Oven_DoorFrame", col, mat=mat_bezel, smooth=True, uv_scale=25.0)
    pc.add_weighted_normal(ob_door)

    bm_glass = bmesh.new()
    pc.add_rounded_box(bm_glass, (0.0, y_door, 4.0 * MM), (cw - frame_w, 0.8 * MM, ch - frame_w), bevel=0.0, bevel_segs=1)
    ob_glass = pc.finalize_bmesh(bm_glass, "Shot4_Oven_DoorGlass", col, mat=mat_glass, smooth=False, uv_scale=20.0)
    return ob_cav, ob_rack, ob_quartz, ob_door, ob_glass


def build_populated_oven_pcb(col, mats, mat_solder_dyn):
    """Build populated PCB with shrinking paste bricks & emerging liquid silver solder fillets."""
    ob_board, ob_gold, layout = pc.build_bare_black_pcb(col, mats, prefix="Shot4_PCB")

    # QFP-48 MCU + leads (seated cleanly at solder level)
    ob_qfp, _ = pc.build_qfp_mcu_assembly(col, mats, prefix="Shot4_QFP")
    ob_qfp.parent = ob_board

    # 0402 arrays (bodies & caps)
    bm_rb = bmesh.new()
    bm_cb = bmesh.new()
    bm_ec = bmesh.new()
    for rx, ry, yaw in layout["res_positions"]:
        pc.append_0402_to_bmesh(bm_rb, bm_ec, None, rx, ry, pc.Z_PAD_TOP, yaw=yaw, add_solder=False)
    for cx, cy, yaw in layout["cap_positions"]:
        pc.append_0402_to_bmesh(bm_cb, bm_ec, None, cx, cy, pc.Z_PAD_TOP, yaw=yaw, add_solder=False)
    for name, bm, mat in (
        ("Shot4_0402Res", bm_rb, mats["res_body"]),
        ("Shot4_0402Caps", bm_cb, mats["cap_body"]),
        ("Shot4_0402EndCaps", bm_ec, mats["end_cap"]),
    ):
        o = pc.finalize_bmesh(bm, name, col, mat=mat, smooth=False, uv_scale=1200.0)
        o.parent = ob_board

    # 1. Paste deposits (dull grey bricks -> shrink inward into liquid fillets during frames 240-325)
    ob_paste = pc.build_paste_deposits(col, mat_solder_dyn, prefix="Shot4_Paste")
    ob_paste.parent = ob_board

    # 2. Mirror-silver reflow fillets (emerge smoothly from pad level during frames 240-360)
    bm_fillets = bmesh.new()
    bm_dummy_leads = bmesh.new()
    for _, _, _, _, (px, py, sdir) in layout["qfp_pads"]:
        pc.append_gullwing_to_bmesh(bm_dummy_leads, bm_fillets, px, py, sdir, pc.Z_PAD_TOP, add_solder=True)
    bm_dummy_leads.free()
    bm_dummy_b, bm_dummy_c = bmesh.new(), bmesh.new()
    for rx, ry, yaw in layout["res_positions"]:
        pc.append_0402_to_bmesh(bm_dummy_b, bm_dummy_c, bm_fillets, rx, ry, pc.Z_PAD_TOP, yaw=yaw, add_solder=True)
    for cx, cy, yaw in layout["cap_positions"]:
        pc.append_0402_to_bmesh(bm_dummy_b, bm_dummy_c, bm_fillets, cx, cy, pc.Z_PAD_TOP, yaw=yaw, add_solder=True)
    bm_dummy_b.free()
    bm_dummy_c.free()

    ob_fillets = pc.finalize_bmesh(bm_fillets, "Shot4_LiquidFillets", col, mat=mat_solder_dyn, smooth=True, uv_scale=1000.0)
    ob_fillets.parent = ob_board

    return ob_board, ob_paste, ob_fillets


def build_scene(samples=48):
    pc.clear_scene()
    scene = bpy.context.scene
    pc.configure_scene_eevee(scene, frame_start=1, frame_end=450, samples=samples)
    pc.setup_world_and_compositor(scene, bg_strength=0.18, glare_thresh=1.8, glare_strength=0.10)

    col_oven = pc.ensure_collection("Shot4_Oven")
    col_pcb = pc.ensure_collection("Shot4_PCB")
    col_lights = pc.ensure_collection("Shot4_Lights")
    col_cam = pc.ensure_collection("Camera_Rig")

    mats = pc.build_shared_board_materials()
    mat_glass = build_oven_glass_material()
    mat_quartz, bsdf_quartz = build_quartz_material()
    mat_solder_dyn, val_melt = build_dynamic_solder_material()

    build_otg_oven(col_oven, mat_quartz, mat_glass)
    _, ob_paste, ob_fillets = build_populated_oven_pcb(col_pcb, mats, mat_solder_dyn)

    # Animate solder coalescence & melt synced to 300s IPC curve:
    #   Frame 270 (180s): crosses 217C upward -> melting begins
    #   Frame 322 (215s): peak 245C -> full mirror-liquid silver fillets
    #   Frame 367-450 (245-300s): stays gleaming through solidification & cooling
    for f, mval in ((1, 0.0), (269, 0.0), (275, 0.22), (300, 0.72), (322, 1.0), (450, 1.0)):
        val_melt.outputs[0].default_value = mval
        val_melt.outputs[0].keyframe_insert("default_value", frame=f)

    # Paste bricks sink & draw inward (270-322) while concave fillets emerge smoothly (270-322)
    for f, sc_p, z_p in ((1, (1.0, 1.0, 1.0), 0.0), (270, (1.0, 1.0, 1.0), 0.0),
                         (322, (0.94, 0.94, 0.22), -0.05 * MM), (450, (0.94, 0.94, 0.22), -0.05 * MM)):
        ob_paste.scale = sc_p
        ob_paste.location.z = z_p
        ob_paste.keyframe_insert("scale", frame=f)
        ob_paste.keyframe_insert("location", frame=f)

    for f, sz_f, z_f in ((1, 0.15, -0.04 * MM), (269, 0.15, -0.04 * MM),
                         (296, 0.62, -0.015 * MM), (322, 1.0, 0.0), (450, 1.0, 0.0)):
        ob_fillets.scale = (1.0, 1.0, sz_f)
        ob_fillets.location.z = z_f
        ob_fillets.keyframe_insert("scale", frame=f)
        ob_fillets.keyframe_insert("location", frame=f)

    pc.set_interpolation(ob_paste, interp="BEZIER")
    pc.set_interpolation(ob_fillets, interp="BEZIER")

    # Studio rim lighting (toned slightly so warm red-orange quartz heat dominates inside oven)
    pc.setup_studio_lighting(col_lights, prefix="Shot4_Studio", energy_scale=0.62)

    # Animated Quartz Heat Lights synced with thermal curve
    l_top_d = bpy.data.lights.new("Shot4_QuartzLight_Top", "AREA")
    l_top_d.shape = "RECTANGLE"
    l_top_d.size = 0.09
    l_top_d.size_y = 0.02
    l_top_d.color = (1.0, 0.22, 0.025)
    l_top = bpy.data.objects.new("Shot4_QuartzLight_Top", l_top_d)
    pc.link_object(l_top, col_lights)
    l_top.location = Vector((0.0, 12.0 * MM, 20.0 * MM))
    l_top.rotation_euler = (Vector((0.0, 0.0, 0.0)) - l_top.location).to_track_quat("-Z", "Y").to_euler()

    l_bot_d = bpy.data.lights.new("Shot4_QuartzLight_Bot", "AREA")
    l_bot_d.shape = "RECTANGLE"
    l_bot_d.size = 0.09
    l_bot_d.size_y = 0.02
    l_bot_d.color = (1.0, 0.18, 0.02)
    l_bot = bpy.data.objects.new("Shot4_QuartzLight_Bot", l_bot_d)
    pc.link_object(l_bot, col_lights)
    l_bot.location = Vector((0.0, -4.0 * MM, -12.0 * MM))
    l_bot.rotation_euler = (Vector((0.0, 0.0, 0.0)) - l_bot.location).to_track_quat("-Z", "Y").to_euler()

    heat_profile = [
        (1, 1.5, 0.02, (0.85, 0.06, 0.005)),
        (112, 6.5, 0.09, (0.98, 0.12, 0.01)),
        (247, 14.5, 0.20, (1.0, 0.18, 0.014)),
        (270, 18.0, 0.24, (1.0, 0.21, 0.016)),
        (322, 24.0, 0.32, (1.0, 0.26, 0.022)),
        (367, 14.0, 0.18, (1.0, 0.16, 0.012)),
        (450, 1.5, 0.02, (0.85, 0.05, 0.005)),
    ]
    for f, em_str, l_en, em_col in heat_profile:
        bsdf_quartz.inputs["Emission Strength"].default_value = em_str
        bsdf_quartz.inputs["Emission Color"].default_value = (*em_col, 1.0)
        bsdf_quartz.inputs["Emission Strength"].keyframe_insert("default_value", frame=f)
        bsdf_quartz.inputs["Emission Color"].keyframe_insert("default_value", frame=f)
        l_top_d.energy = l_en
        l_bot_d.energy = l_en * 0.55
        l_top_d.keyframe_insert("energy", frame=f)
        l_bot_d.keyframe_insert("energy", frame=f)

    # Camera outside glass door (y = -45mm to -40mm, looking through y = -32mm glass into oven)
    cam_data = bpy.data.cameras.new("HeroCam")
    cam_data.lens = 75.0
    cam_data.sensor_width = 36.0
    cam_data.sensor_fit = "HORIZONTAL"
    cam_data.clip_start = 0.5 * MM
    cam_data.clip_end = 500.0 * MM
    cam_data.dof.use_dof = True
    cam_data.dof.aperture_fstop = 44.0

    cam = bpy.data.objects.new("HeroCam", cam_data)
    pc.link_object(cam, col_cam)
    scene.camera = cam

    focus_tgt = bpy.data.objects.new("HeroCam_Focus", None)
    focus_tgt.empty_display_size = 1.0 * MM
    pc.link_object(focus_tgt, col_cam)
    cam_data.dof.focus_object = focus_tgt

    # Target slightly lower-front in world Z so the board sits in upper-middle frame above Thermal HUD
    for f, loc, tgt in (
        (1, Vector((-15.0 * MM, -46.0 * MM, 15.5 * MM)), Vector((-0.8 * MM, -4.5 * MM, -2.5 * MM))),
        (225, Vector((-13.5 * MM, -42.5 * MM, 13.8 * MM)), Vector((-0.8 * MM, -4.2 * MM, -2.5 * MM))),
        (360, Vector((-12.0 * MM, -39.5 * MM, 12.2 * MM)), Vector((-1.0 * MM, -4.0 * MM, -2.5 * MM))),
        (450, Vector((-13.0 * MM, -41.0 * MM, 13.0 * MM)), Vector((-1.0 * MM, -4.0 * MM, -2.5 * MM))),
    ):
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
    p = argparse.ArgumentParser(description="Scene 4: OTG Reflow Oven")
    p.add_argument("--preview", action="store_true", help="Render midpoint frame 225 to renders/preview_all/scene04_raw_mid.png")
    p.add_argument("--frames", default="1-450")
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
        pc.render_frame_list(scene, [225], out_dir, single_path=os.path.join(out_dir, "scene04_raw_mid.png"))
    else:
        out_dir = os.path.abspath(args.out or os.path.join("renders", "scene04"))
        pc.render_frame_list(scene, pc.expand_frames(args.frames), out_dir)


if __name__ == "__main__":
    main()
