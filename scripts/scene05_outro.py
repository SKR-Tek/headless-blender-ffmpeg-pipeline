"""Scene 5 (0:45-1:00, 450 frames — PCB Removal & SKR Tek 3D Outro).

Frames 1-270 (0:45-0:54):
  The OTG oven door opens and insulated tweezers slide the fully soldered,
  gleaming matte-black PCB out of the chamber into clean studio rim light.

Frames 271-450 (0:54-1:00):
  Smooth dark fade and camera pull-back into an extruded, beveled 3D metallic
  SKR Tek logo reveal (imports assets/skrtek_logo.svg if present, otherwise
  extrudes bold 3D SKR Tek geometry) with sweeping rim lighting.

Usage:
  blender -b --factory-startup --python-exit-code 1 -P scripts/scene05_outro.py -- --preview
  blender -b --factory-startup --python-exit-code 1 -P scripts/scene05_outro.py -- --frames 1-450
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


def key_hide_render(ob, visible_start, visible_end, total_frames=450):
    from bpy_extras import anim_utils
    for f, hide in ((1, visible_start > 1), (visible_start, False), (visible_end + 1, True)):
        if 1 <= f <= total_frames:
            ob.hide_render = hide
            ob.keyframe_insert("hide_render", frame=f)
    ad = ob.animation_data
    if ad and ad.action and ad.action_slot:
        cb = anim_utils.action_ensure_channelbag_for_slot(ad.action, ad.action_slot)
        for fc in cb.fcurves:
            if fc.data_path == "hide_render":
                for kp in fc.keyframe_points:
                    kp.interpolation = "CONSTANT"


def build_oven_for_removal(col):
    """Build OTG oven chamber, rack, and hinged glass door for Scene 5 removal."""
    mat_cavity = pc.build_metal_material("M_Shot5_OvenCavity", (0.26, 0.27, 0.29),
                                         0.26, 0.40, noise_scale=220.0, bump_strength=0.05)
    mat_rack = pc.build_metal_material("M_Shot5_OvenRack", (0.58, 0.60, 0.62),
                                       0.16, 0.28, noise_scale=300.0, bump_strength=0.03)
    mat_bezel = pc.build_dielectric_material("M_Shot5_OvenBezel", (0.025, 0.026, 0.030),
                                             0.38, 0.50, scale=400.0, bump_str=0.04, spec_level=0.35)
    mat_glass = pc._principled("M_Shot5_OvenGlass")[0]
    mat_glass.surface_render_method = "BLENDED"
    bsdf_g = next(n for n in mat_glass.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
    bsdf_g.inputs["Base Color"].default_value = (0.86, 0.92, 0.96, 1.0)
    bsdf_g.inputs["Roughness"].default_value = 0.04
    bsdf_g.inputs["Alpha"].default_value = 0.08
    bsdf_g.inputs["Coat Weight"].default_value = 0.35

    cw, cd, ch = 130.0 * MM, 93.0 * MM, 82.0 * MM
    cy_mid = 18.5 * MM
    wall_t = 3.0 * MM

    bm_cav = bmesh.new()
    pc.add_rounded_box(bm_cav, (0.0, 65.0 * MM, 4.0 * MM), (cw, wall_t, ch), bevel=0.3 * MM, bevel_segs=1)
    pc.add_rounded_box(bm_cav, (-cw * 0.5, cy_mid, 4.0 * MM), (wall_t, cd, ch), bevel=0.3 * MM, bevel_segs=1)
    pc.add_rounded_box(bm_cav, (cw * 0.5, cy_mid, 4.0 * MM), (wall_t, cd, ch), bevel=0.3 * MM, bevel_segs=1)
    pc.add_rounded_box(bm_cav, (0.0, cy_mid, -ch * 0.5 + 4.0 * MM), (cw, cd, wall_t), bevel=0.3 * MM, bevel_segs=1)
    pc.add_rounded_box(bm_cav, (0.0, cy_mid, ch * 0.5 + 4.0 * MM), (cw, cd, wall_t), bevel=0.3 * MM, bevel_segs=1)
    ob_cav = pc.finalize_bmesh(bm_cav, "Shot5_Oven_Chamber", col, mat=mat_cavity, smooth=True, uv_scale=20.0)
    pc.add_weighted_normal(ob_cav)

    bm_rack = bmesh.new()
    z_rack = -1.6 * MM - 0.9 * MM
    for x_bar in (-14.0 * MM, -6.0 * MM, 6.0 * MM, 14.0 * MM, -32.0 * MM, 32.0 * MM):
        pc.add_rounded_box(bm_rack, (x_bar, cy_mid, z_rack), (1.8 * MM, cd - 8.0 * MM, 1.8 * MM),
                           bevel=0.25 * MM, bevel_segs=1)
    for y_cross in (-18.0 * MM, 0.0 * MM, 18.0 * MM, 36.0 * MM):
        pc.add_rounded_box(bm_rack, (0.0, y_cross, z_rack - 1.6 * MM), (cw - 6.0 * MM, 2.2 * MM, 1.8 * MM),
                           bevel=0.25 * MM, bevel_segs=1)
    ob_rack = pc.finalize_bmesh(bm_rack, "Shot5_Oven_Rack", col, mat=mat_rack, smooth=True, uv_scale=40.0)
    pc.add_weighted_normal(ob_rack)

    # Hinged front door pivoted along bottom front edge (y = -32mm, z = -32mm)
    door_pivot = bpy.data.objects.new("Shot5_Oven_DoorPivot", None)
    door_pivot.location = Vector((0.0, -32.0 * MM, -32.0 * MM))
    pc.link_object(door_pivot, col)

    bm_door = bmesh.new()
    frame_w = 10.0 * MM
    pc.add_rounded_box(bm_door, (0.0, 0.0, 72.0 * MM), (cw + 12.0 * MM, 4.0 * MM, frame_w), bevel=0.4 * MM, bevel_segs=2)
    pc.add_rounded_box(bm_door, (0.0, 0.0, 0.0), (cw + 12.0 * MM, 4.0 * MM, frame_w), bevel=0.4 * MM, bevel_segs=2)
    pc.add_rounded_box(bm_door, (-cw * 0.5, 0.0, 36.0 * MM), (frame_w, 4.0 * MM, ch + 4.0 * MM), bevel=0.4 * MM, bevel_segs=2)
    pc.add_rounded_box(bm_door, (cw * 0.5, 0.0, 36.0 * MM), (frame_w, 4.0 * MM, ch + 4.0 * MM), bevel=0.4 * MM, bevel_segs=2)
    # Brushed stainless door handle bar on exterior (-Y) face
    pc.add_rounded_box(bm_door, (0.0, -5.0 * MM, 72.0 * MM), (64.0 * MM, 3.2 * MM, 4.2 * MM), bevel=0.5 * MM, bevel_segs=2)
    ob_door = pc.finalize_bmesh(bm_door, "Shot5_Oven_DoorFrame", col, mat=mat_bezel, smooth=True, uv_scale=25.0)
    pc.add_weighted_normal(ob_door)
    ob_door.parent = door_pivot

    bm_glass = bmesh.new()
    pc.add_rounded_box(bm_glass, (0.0, 0.0, 36.0 * MM), (cw - frame_w, 0.8 * MM, ch - frame_w), bevel=0.0, bevel_segs=1)
    ob_glass = pc.finalize_bmesh(bm_glass, "Shot5_Oven_DoorGlass", col, mat=mat_glass, smooth=False, uv_scale=20.0)
    ob_glass.parent = door_pivot

    return door_pivot, [ob_cav, ob_rack, ob_door, ob_glass]


def build_insulated_tweezers(col):
    """Build heat-insulated silicone-grip tweezers for removing the reflowed PCB."""
    mat_steel = pc.build_metal_material("M_Shot5_TweezerSteel", (0.82, 0.84, 0.86),
                                        0.15, 0.24, noise_scale=800.0, bump_strength=0.02)
    mat_grip = pc.build_dielectric_material("M_Shot5_InsulatedGrip", (0.040, 0.046, 0.056),
                                            0.50, 0.65, scale=1600.0, bump_str=0.10, spec_level=0.30)

    rig = bpy.data.objects.new("Shot5_Tweezers_Rig", None)
    rig.empty_display_size = 2.0 * MM
    pc.link_object(rig, col)

    def make_arm(name, is_top):
        bm = bmesh.new()
        # Horizontal flat clamping jaws (y=0..-10mm) rising gently along handle (-Y) so tips
        # clamp top (+Z) and bottom (-Z) of the 1.6mm PCB edge without dipping into rack wires.
        if is_top:
            pts = [
                (0.0, 0.0, 0.13 * MM, 1.35 * MM, 0.38 * MM),
                (0.0, -9.5 * MM, 0.22 * MM, 1.55 * MM, 0.42 * MM),
                (0.0, -22.0 * MM, 1.45 * MM, 1.95 * MM, 0.60 * MM),
                (0.0, -38.0 * MM, 3.20 * MM, 2.35 * MM, 0.90 * MM),  # insulated grip sleeve start
                (0.0, -56.0 * MM, 4.70 * MM, 2.50 * MM, 1.00 * MM),
                (0.0, -72.0 * MM, 5.50 * MM, 2.25 * MM, 1.60 * MM),
            ]
        else:
            pts = [
                (0.0, 0.0, 0.00 * MM, 1.35 * MM, 0.25 * MM),
                (0.0, -9.5 * MM, 0.08 * MM, 1.55 * MM, 0.30 * MM),
                (0.0, -22.0 * MM, 0.95 * MM, 1.95 * MM, 0.55 * MM),
                (0.0, -38.0 * MM, 2.40 * MM, 2.35 * MM, 0.85 * MM),  # insulated grip sleeve start
                (0.0, -56.0 * MM, 4.20 * MM, 2.50 * MM, 0.95 * MM),
                (0.0, -72.0 * MM, 5.50 * MM, 2.25 * MM, 1.60 * MM),
            ]
        rings = []
        for idx, (x, y, z, hx, hz) in enumerate(pts):
            c = Vector((x, y, z))
            v0 = bm.verts.new(c + Vector((-hx, 0.0, -hz)))
            v1 = bm.verts.new(c + Vector((hx, 0.0, -hz)))
            v2 = bm.verts.new(c + Vector((hx, 0.0, hz)))
            v3 = bm.verts.new(c + Vector((-hx, 0.0, hz)))
            rings.append((v0, v1, v2, v3, idx))
        for k in range(len(rings) - 1):
            a0, a1, a2, a3, _ = rings[k]
            b0, b1, b2, b3, _ = rings[k + 1]
            m_idx = 1 if k >= 2 else 0  # silicone sleeve on rear handle
            for quad in ((a0, a1, b1, b0), (a1, a2, b2, b1), (a2, a3, b3, b2), (a3, a0, b0, b3)):
                f = bm.faces.new(quad)
                f.material_index = m_idx
        f_front = bm.faces.new((rings[0][3], rings[0][2], rings[0][1], rings[0][0]))
        f_front.material_index = 0
        f_back = bm.faces.new((rings[-1][0], rings[-1][1], rings[-1][2], rings[-1][3]))
        f_back.material_index = 1

        ob = pc.finalize_bmesh(bm, name, col, mat=None, smooth=True, uv_scale=80.0)
        ob.data.materials.append(mat_steel)
        ob.data.materials.append(mat_grip)
        pc.add_weighted_normal(ob)
        ob.parent = rig
        return ob

    arm_top = make_arm("Shot5_Tweezers_Top", True)
    arm_bot = make_arm("Shot5_Tweezers_Bot", False)
    return rig, arm_top, arm_bot


def convert_font_to_clean_mesh(font_ob, name, col, mat, uv_scale=30.0):
    """Convert a Blender FONT/CURVE object to a clean manifold MESH via Data API."""
    bpy.context.view_layer.update()
    dg = bpy.context.evaluated_depsgraph_get()
    eval_ob = font_ob.evaluated_get(dg)
    me = bpy.data.meshes.new_from_object(eval_ob)
    me.name = name

    bm = bmesh.new()
    bm.from_mesh(me)
    bmesh.ops.remove_doubles(bm, verts=bm.verts[:], dist=1e-5)
    bmesh.ops.dissolve_degenerate(bm, edges=bm.edges[:], dist=1e-6)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])
    pc.box_project_uvs(bm, scale=uv_scale)
    bm.to_mesh(me)
    bm.free()

    me.polygons.foreach_set("use_smooth", [True] * len(me.polygons))
    me.validate()
    me.update()
    me.materials.clear()
    me.materials.append(mat)

    ob = bpy.data.objects.new(name, me)
    ob.matrix_world = font_ob.matrix_world.copy()
    pc.link_object(ob, col)
    pc.add_weighted_normal(ob, angle_deg=35.0)

    # Remove temporary curve object & curve data
    curve_data = font_ob.data
    bpy.data.objects.remove(font_ob, do_unlink=True)
    if curve_data and curve_data.users == 0:
        bpy.data.curves.remove(curve_data)
    return ob


def build_skrtek_logo(col):
    """Import assets/skrtek_logo.svg if present, else generate extruded 3D metallic SKR Tek logo."""
    mat_silver = pc.build_metal_material("M_Shot5_LogoSilver", (0.90, 0.91, 0.93),
                                         0.18, 0.26, noise_scale=120.0, bump_strength=0.02, coat_weight=0.10)
    mat_gold = pc.build_metal_material("M_Shot5_LogoGold", (1.000, 0.766, 0.336),
                                       0.16, 0.24, noise_scale=120.0, bump_strength=0.02, coat_weight=0.10)

    svg_path = os.path.join(os.getcwd(), "assets", "skrtek_logo.svg")
    if os.path.exists(svg_path) and hasattr(bpy.ops.import_curve, "svg"):
        before = set(bpy.data.objects)
        bpy.ops.import_curve.svg(filepath=svg_path)
        imported = [o for o in bpy.data.objects if o not in before]
        obs = []
        for idx, o in enumerate(imported):
            if o.type == "CURVE":
                o.data.extrude = 0.008
                o.data.bevel_depth = 0.0012
                o.data.bevel_resolution = 3
            ob_m = convert_font_to_clean_mesh(o, f"Shot5_Logo_SVG_{idx:02d}", col, mat_silver)
            obs.append(ob_m)
        return obs

    logo_obs = []
    # Extruded bold "SKR" in brushed silver-chrome
    f_skr = bpy.data.curves.new("SKR_Curve", type="FONT")
    f_skr.body = "SKR"
    f_skr.align_x = "CENTER"
    f_skr.align_y = "CENTER"
    f_skr.size = 0.055
    f_skr.extrude = 0.007
    f_skr.bevel_depth = 0.0014
    f_skr.bevel_resolution = 3
    f_skr.space_character = 1.08
    ob_skr_c = bpy.data.objects.new("SKR_Curve", f_skr)
    pc.link_object(ob_skr_c, col)
    ob_skr_c.location = Vector((0.0, 0.0, 0.024))
    ob_skr_c.rotation_euler = Euler((math.radians(90.0), 0.0, 0.0), "XYZ")
    ob_skr = convert_font_to_clean_mesh(ob_skr_c, "Shot5_Logo_SKR", col, mat_silver, uv_scale=25.0)
    logo_obs.append(ob_skr)

    # Extruded sleek "TEK" in polished ENIG gold
    f_tek = bpy.data.curves.new("TEK_Curve", type="FONT")
    f_tek.body = "TEK"
    f_tek.align_x = "CENTER"
    f_tek.align_y = "CENTER"
    f_tek.size = 0.032
    f_tek.extrude = 0.0055
    f_tek.bevel_depth = 0.0010
    f_tek.bevel_resolution = 3
    f_tek.space_character = 1.38
    ob_tek_c = bpy.data.objects.new("TEK_Curve", f_tek)
    pc.link_object(ob_tek_c, col)
    ob_tek_c.location = Vector((0.0, 0.0, -0.026))
    ob_tek_c.rotation_euler = Euler((math.radians(90.0), 0.0, 0.0), "XYZ")
    ob_tek = convert_font_to_clean_mesh(ob_tek_c, "Shot5_Logo_TEK", col, mat_gold, uv_scale=25.0)
    logo_obs.append(ob_tek)

    # Precision PCB trace accent bar & ENIG pad terminals flanking TEK
    bm_bar = bmesh.new()
    pc.add_rounded_box(bm_bar, (0.0, 0.0, -0.002), (0.118, 0.008, 0.0032), bevel=0.0008, bevel_segs=2)
    for sx in (-1.0, 1.0):
        ret_p = bmesh.ops.create_cone(bm_bar, cap_ends=True, cap_tris=True, segments=24,
                                      radius1=0.0042, radius2=0.0042, depth=0.010)
        for v in ret_p["verts"]:
            v.co = Vector((v.co.x + sx * 0.062, v.co.z, v.co.y - 0.002))
    ob_bar = pc.finalize_bmesh(bm_bar, "Shot5_Logo_TraceBar", col, mat=mat_gold, smooth=True, uv_scale=25.0)
    pc.add_weighted_normal(ob_bar)
    logo_obs.append(ob_bar)

    return logo_obs


def build_scene(samples=48):
    pc.clear_scene()
    scene = bpy.context.scene
    pc.configure_scene_eevee(scene, frame_start=1, frame_end=450, samples=samples)
    pc.setup_world_and_compositor(scene, bg_strength=0.20, glare_thresh=2.0, glare_strength=0.08)

    col_oven = pc.ensure_collection("Shot5_Oven")
    col_pcb = pc.ensure_collection("Shot5_PCB")
    col_twz = pc.ensure_collection("Shot5_Tweezers")
    col_logo = pc.ensure_collection("Shot5_Logo")
    col_lights = pc.ensure_collection("Shot5_Lights")
    col_cam = pc.ensure_collection("Camera_Rig")

    mats = pc.build_shared_board_materials()
    door_pivot, oven_obs = build_oven_for_removal(col_oven)
    ob_pcb_root, pcb_obs = pc.build_reflowed_pcb_assembly(col_pcb, mats, prefix="Shot5_PCB")
    twz_rig, arm_top, arm_bot = build_insulated_tweezers(col_twz)
    logo_obs = build_skrtek_logo(col_logo)

    # --- Part A Animation (Frames 1-270): Door swings outward/downward -> tweezers clamp & slide PCB level along rack ---
    # 1. Door rotates OUTWARD & DOWNWARD (+X rotation rotates +Z toward -Y)
    for f, deg in ((1, 0.0), (24, 52.0), (55, 108.0), (270, 108.0)):
        door_pivot.rotation_euler = Euler((math.radians(deg), 0.0, 0.0), "XYZ")
        door_pivot.keyframe_insert("rotation_euler", frame=f)
    pc.set_interpolation(door_pivot, interp="BEZIER")

    # 2. Insulated tweezers reach straight between rack rails (x=10mm), clamp 8.5mm onto front edge (y=-15.5mm), slide PCB level at z=0
    pcb_rest = Vector((0.0, 0.0, 0.0))
    pcb_start_pull = Vector((0.0, -4.0 * MM, 0.0))
    pcb_out = Vector((0.0, -46.0 * MM, 0.0))
    pcb_end = Vector((0.0, -54.0 * MM, 0.0))
    pcb_rot_level = Euler((0.0, 0.0, 0.0), "XYZ")

    grip_local = Vector((10.0 * MM, -15.5 * MM, -0.8 * MM))
    twz_yaw = Euler((0.0, 0.0, 0.0), "XYZ")
    twz_start = Vector((10.0 * MM, -82.0 * MM, -0.8 * MM))
    twz_approach = grip_local.copy()
    twz_pull_start = pcb_start_pull + grip_local
    twz_out = pcb_out + grip_local
    twz_end = pcb_end + grip_local

    for f, loc in (
        (1, pcb_rest),
        (108, pcb_rest),
        (120, pcb_start_pull),
        (230, pcb_out),
        (270, pcb_end),
    ):
        ob_pcb_root.location = loc
        ob_pcb_root.rotation_euler = pcb_rot_level
        ob_pcb_root.keyframe_insert("location", frame=f)
        ob_pcb_root.keyframe_insert("rotation_euler", frame=f)
    pc.set_interpolation(ob_pcb_root, interp="BEZIER")

    # Clamped jaw_z=1.05mm -> top tip bottom=0.00mm (PCB top), bot tip top=-1.60mm (PCB bottom)
    for f, loc, jaw_z in (
        (1, twz_start, 1.75 * MM),
        (45, twz_start, 1.75 * MM),
        (95, twz_approach, 1.75 * MM),
        (108, twz_approach, 1.05 * MM),
        (120, twz_pull_start, 1.05 * MM),
        (230, twz_out, 1.05 * MM),
        (270, twz_end, 1.05 * MM),
    ):
        twz_rig.location = loc
        twz_rig.rotation_euler = twz_yaw
        twz_rig.keyframe_insert("location", frame=f)
        twz_rig.keyframe_insert("rotation_euler", frame=f)
        arm_top.location.z = jaw_z
        arm_bot.location.z = -jaw_z
        arm_top.keyframe_insert("location", frame=f)
        arm_bot.keyframe_insert("location", frame=f)
    pc.set_interpolation(twz_rig, interp="BEZIER")
    pc.set_interpolation(arm_top, interp="BEZIER")
    pc.set_interpolation(arm_bot, interp="BEZIER")

    # Visibility split: Oven/PCB/Tweezers visible 1-270; Logo visible 271-450
    for ob in oven_obs + pcb_obs + [arm_top, arm_bot]:
        key_hide_render(ob, 1, 270)
    for ob in logo_obs:
        key_hide_render(ob, 271, 450)

    # --- Lighting ---
    # Part A Studio Lighting + subtle rim/fill on outward oven door edge and rack rails
    part_a_lights = pc.setup_studio_lighting(col_lights, prefix="Shot5_Studio", energy_scale=1.15)
    for lo in part_a_lights:
        lo.location += Vector((0.0, -48.0 * MM, 0.0))
        key_hide_render(lo, 1, 270)

    l_ext_d = bpy.data.lights.new("Shot5_ExtractionTopKey", "AREA")
    l_ext_d.shape = "RECTANGLE"
    l_ext_d.size = 0.18
    l_ext_d.size_y = 0.14
    l_ext_d.energy = 1.45
    l_ext_d.color = (0.98, 0.99, 1.0)
    l_ext = bpy.data.objects.new("Shot5_ExtractionTopKey", l_ext_d)
    pc.link_object(l_ext, col_lights)
    l_ext.location = Vector((-0.04, -0.02, 0.22))
    l_ext.rotation_euler = (Vector((0.0, -0.045, 0.0)) - l_ext.location).to_track_quat("-Z", "Y").to_euler()
    key_hide_render(l_ext, 1, 270)

    l_door_d = bpy.data.lights.new("Shot5_DoorRackFill", "AREA")
    l_door_d.shape = "RECTANGLE"
    l_door_d.size = 0.20
    l_door_d.size_y = 0.10
    l_door_d.energy = 0.75
    l_door_d.color = (0.90, 0.95, 1.0)
    l_door = bpy.data.objects.new("Shot5_DoorRackFill", l_door_d)
    pc.link_object(l_door, col_lights)
    l_door.location = Vector((-0.10, -0.17, 0.08))
    l_door.rotation_euler = (Vector((0.0, -0.055, -0.025)) - l_door.location).to_track_quat("-Z", "Y").to_euler()
    key_hide_render(l_door, 1, 270)

    l_mouth_d = bpy.data.lights.new("Shot5_ChamberMouthFill", "AREA")
    l_mouth_d.shape = "RECTANGLE"
    l_mouth_d.size = 0.14
    l_mouth_d.size_y = 0.06
    l_mouth_d.energy = 0.85
    l_mouth_d.color = (0.96, 0.98, 1.0)
    l_mouth = bpy.data.objects.new("Shot5_ChamberMouthFill", l_mouth_d)
    pc.link_object(l_mouth, col_lights)
    l_mouth.location = Vector((0.04, -0.12, 0.038))
    l_mouth.rotation_euler = (Vector((0.01, -0.02, 0.0)) - l_mouth.location).to_track_quat("-Z", "Y").to_euler()
    key_hide_render(l_mouth, 1, 270)

    # Part B Balanced Studio + Sweeping Rim Lighting for 3D SKR Tek Logo (Frames 271-450)
    l_logo_front_d = bpy.data.lights.new("Shot5_LogoFrontSoftbox", "AREA")
    l_logo_front_d.shape = "RECTANGLE"
    l_logo_front_d.size = 0.44
    l_logo_front_d.size_y = 0.36
    l_logo_front_d.energy = 1.65
    l_logo_front_d.color = (1.0, 0.98, 0.95)
    l_logo_front = bpy.data.objects.new("Shot5_LogoFrontSoftbox", l_logo_front_d)
    pc.link_object(l_logo_front, col_lights)
    l_logo_front.location = Vector((0.0, -0.34, -0.02))
    l_logo_front.rotation_euler = (Vector((0, 0, -0.005)) - l_logo_front.location).to_track_quat("-Z", "Y").to_euler()
    key_hide_render(l_logo_front, 271, 450)

    l_logo_key_d = bpy.data.lights.new("Shot5_LogoKey", "AREA")
    l_logo_key_d.shape = "RECTANGLE"
    l_logo_key_d.size = 0.28
    l_logo_key_d.size_y = 0.18
    l_logo_key_d.energy = 1.4
    l_logo_key_d.color = (0.95, 0.97, 1.0)
    l_logo_key = bpy.data.objects.new("Shot5_LogoKey", l_logo_key_d)
    pc.link_object(l_logo_key, col_lights)
    l_logo_key.location = Vector((-0.14, -0.24, 0.14))
    l_logo_key.rotation_euler = (Vector((0, 0, 0)) - l_logo_key.location).to_track_quat("-Z", "Y").to_euler()
    key_hide_render(l_logo_key, 271, 450)

    l_logo_low_d = bpy.data.lights.new("Shot5_LogoLowFill", "AREA")
    l_logo_low_d.shape = "RECTANGLE"
    l_logo_low_d.size = 0.32
    l_logo_low_d.size_y = 0.12
    l_logo_low_d.energy = 1.25
    l_logo_low_d.color = (1.0, 0.92, 0.78)
    l_logo_low = bpy.data.objects.new("Shot5_LogoLowFill", l_logo_low_d)
    pc.link_object(l_logo_low, col_lights)
    l_logo_low.location = Vector((0.12, -0.22, -0.14))
    l_logo_low.rotation_euler = (Vector((0, 0, -0.024)) - l_logo_low.location).to_track_quat("-Z", "Y").to_euler()
    key_hide_render(l_logo_low, 271, 450)

    l_logo_rim1_d = bpy.data.lights.new("Shot5_LogoRimCool", "AREA")
    l_logo_rim1_d.shape = "RECTANGLE"
    l_logo_rim1_d.size = 0.30
    l_logo_rim1_d.size_y = 0.06
    l_logo_rim1_d.energy = 3.2
    l_logo_rim1_d.color = (0.76, 0.90, 1.0)
    l_logo_rim1 = bpy.data.objects.new("Shot5_LogoRimCool", l_logo_rim1_d)
    pc.link_object(l_logo_rim1, col_lights)
    key_hide_render(l_logo_rim1, 271, 450)

    l_logo_rim2_d = bpy.data.lights.new("Shot5_LogoRimGold", "AREA")
    l_logo_rim2_d.shape = "RECTANGLE"
    l_logo_rim2_d.size = 0.30
    l_logo_rim2_d.size_y = 0.06
    l_logo_rim2_d.energy = 2.8
    l_logo_rim2_d.color = (1.0, 0.88, 0.65)
    l_logo_rim2 = bpy.data.objects.new("Shot5_LogoRimGold", l_logo_rim2_d)
    pc.link_object(l_logo_rim2, col_lights)
    key_hide_render(l_logo_rim2, 271, 450)

    for f, x1, x2 in ((271, -0.18, 0.18), (450, 0.16, -0.16)):
        l_logo_rim1.location = Vector((x1, 0.14, 0.11))
        l_logo_rim1.rotation_euler = (Vector((0, 0, 0)) - l_logo_rim1.location).to_track_quat("-Z", "Y").to_euler()
        l_logo_rim1.keyframe_insert("location", frame=f)
        l_logo_rim1.keyframe_insert("rotation_euler", frame=f)

        l_logo_rim2.location = Vector((x2, 0.12, -0.09))
        l_logo_rim2.rotation_euler = (Vector((0, 0, 0)) - l_logo_rim2.location).to_track_quat("-Z", "Y").to_euler()
        l_logo_rim2.keyframe_insert("location", frame=f)
        l_logo_rim2.keyframe_insert("rotation_euler", frame=f)
    pc.set_interpolation(l_logo_rim1, interp="BEZIER")
    pc.set_interpolation(l_logo_rim2, interp="BEZIER")

    # Smooth dark fade across cut (255->270 fade out, 271->292 fade in) via Exposure
    for f, exp in ((1, 0.0), (252, 0.0), (270, -6.5), (271, -6.5), (294, 0.15), (450, 0.15)):
        scene.view_settings.exposure = exp
        scene.view_settings.keyframe_insert("exposure", frame=f)

    # --- Camera ---
    cam_data = bpy.data.cameras.new("HeroCam")
    cam_data.lens = 42.0
    cam_data.sensor_width = 36.0
    cam_data.sensor_fit = "HORIZONTAL"
    cam_data.clip_start = 0.5 * MM
    cam_data.clip_end = 1000.0 * MM
    cam_data.dof.use_dof = True
    cam_data.dof.aperture_fstop = 40.0

    cam = bpy.data.objects.new("HeroCam", cam_data)
    pc.link_object(cam, col_cam)
    scene.camera = cam

    focus_tgt = bpy.data.objects.new("HeroCam_Focus", None)
    focus_tgt.empty_display_size = 2.0 * MM
    pc.link_object(focus_tgt, col_cam)
    cam_data.dof.focus_object = focus_tgt

    # Part A camera pulled back/wider (35mm) so front oven frame, outward door, rack rails & tweezers read cleanly
    cam_keys = [
        (1, Vector((-36.0 * MM, -162.0 * MM, 44.0 * MM)), Vector((0.0, -28.0 * MM, -6.0 * MM)), 44.0, 35.0),
        (24, Vector((-36.0 * MM, -164.0 * MM, 44.0 * MM)), Vector((0.0, -32.0 * MM, -7.0 * MM)), 44.0, 35.0),
        (120, Vector((-32.0 * MM, -162.0 * MM, 40.0 * MM)), Vector((2.0 * MM, -32.0 * MM, -6.0 * MM)), 44.0, 35.0),
        (230, Vector((-28.0 * MM, -168.0 * MM, 38.0 * MM)), Vector((2.0 * MM, -48.0 * MM, -6.0 * MM)), 44.0, 35.0),
        (270, Vector((-26.0 * MM, -168.0 * MM, 37.0 * MM)), Vector((2.0 * MM, -52.0 * MM, -6.0 * MM)), 44.0, 35.0),
        (271, Vector((-0.02, -0.15, 0.00)), Vector((0.0, 0.0, 0.0)), 11.0, 42.0),
        (450, Vector((0.0, -0.34, 0.0)), Vector((0.0, 0.0, 0.0)), 11.0, 42.0),
    ]
    for f, loc, tgt, fstop, lens_mm in cam_keys:
        cam.location = loc
        cam.rotation_euler = (tgt - loc).to_track_quat("-Z", "Y").to_euler()
        cam.keyframe_insert("location", frame=f)
        cam.keyframe_insert("rotation_euler", frame=f)
        focus_tgt.location = tgt
        focus_tgt.keyframe_insert("location", frame=f)
        cam_data.dof.aperture_fstop = fstop
        cam_data.dof.keyframe_insert("aperture_fstop", frame=f)
        cam_data.lens = lens_mm
        cam_data.keyframe_insert("lens", frame=f)

    pc.set_interpolation(cam, interp="BEZIER", constant_frames=(270,))
    pc.set_interpolation(focus_tgt, interp="BEZIER", constant_frames=(270,))
    pc.set_interpolation(cam_data, interp="BEZIER", constant_frames=(270,))
    return scene


def main():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    p = argparse.ArgumentParser(description="Scene 5: PCB Removal & SKR Tek Outro")
    p.add_argument("--preview", action="store_true", help="Render midpoint frame 225 to renders/preview_all/scene05_mid.png")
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
        pc.render_frame_list(scene, [225], out_dir, single_path=os.path.join(out_dir, "scene05_mid.png"))
    else:
        out_dir = os.path.abspath(args.out or os.path.join("renders", "scene05"))
        pc.render_frame_list(scene, pc.expand_frames(args.frames), out_dir)


if __name__ == "__main__":
    main()
