"""Scene 3 (0:15-0:30, 450 frames — SMD Placement with Precision ESD Tweezers).

Macro shot of precision black anti-static ESD tweezers rapidly picking and placing
0402 capacitors/resistors and the hero QFP48 MCU onto grey paste-coated ENIG pads
with a subtle downward seating motion.

Usage:
  blender -b --factory-startup --python-exit-code 1 -P scripts/scene03_tweezers.py -- --preview
  blender -b --factory-startup --python-exit-code 1 -P scripts/scene03_tweezers.py -- --frames 1-450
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


def build_esd_tweezers(col):
    """Build precision curved-tip black ESD tweezers rigged to tip pinch center."""
    mat_arm = pc.build_dielectric_material("M_Shot3_ESDTweezers", (0.022, 0.024, 0.028),
                                           0.34, 0.44, scale=1400.0, bump_str=0.05, spec_level=0.45)
    mat_tip = pc.build_metal_material("M_Shot3_TweezerTipSteel", (0.42, 0.43, 0.45),
                                      0.18, 0.28, noise_scale=1600.0, bump_strength=0.03)

    rig = bpy.data.objects.new("Shot3_Tweezers_Rig", None)
    rig.empty_display_size = 1.0 * MM
    pc.link_object(rig, col)

    def make_arm(name, side_sign):
        bm = bmesh.new()
        # Centerline from tip (z=0) up to rear handle (z=42mm)
        # Tip bends slightly forward in -Y for clear overhead camera visibility
        pts = [
            (side_sign * 0.30 * MM, 0.0, 0.0, 0.26 * MM, 0.35 * MM),
            (side_sign * 0.48 * MM, 0.6 * MM, 3.0 * MM, 0.42 * MM, 0.50 * MM),
            (side_sign * 1.15 * MM, 1.8 * MM, 9.0 * MM, 0.65 * MM, 1.25 * MM),
            (side_sign * 1.65 * MM, 2.8 * MM, 20.0 * MM, 0.78 * MM, 2.20 * MM),
            (side_sign * 1.15 * MM, 3.6 * MM, 34.0 * MM, 0.80 * MM, 2.50 * MM),
            (side_sign * 0.90 * MM, 4.0 * MM, 44.0 * MM, 0.75 * MM, 2.20 * MM),
        ]
        rings = []
        for idx, (x, y, z, hx, hy) in enumerate(pts):
            c = Vector((x, y, z))
            v0 = bm.verts.new(c + Vector((-hx, -hy, 0.0)))
            v1 = bm.verts.new(c + Vector((hx, -hy, 0.0)))
            v2 = bm.verts.new(c + Vector((hx, hy, 0.0)))
            v3 = bm.verts.new(c + Vector((-hx, hy, 0.0)))
            rings.append((v0, v1, v2, v3, idx))
        for k in range(len(rings) - 1):
            a0, a1, a2, a3, _ = rings[k]
            b0, b1, b2, b3, _ = rings[k + 1]
            m_idx = 1 if k == 0 else 0  # metallic gripping tip at very bottom, black ESD arm above
            for quad in ((a0, a1, b1, b0), (a1, a2, b2, b1), (a2, a3, b3, b2), (a3, a0, b0, b3)):
                f = bm.faces.new(quad)
                f.material_index = m_idx
        f_bot = bm.faces.new((rings[0][3], rings[0][2], rings[0][1], rings[0][0]))
        f_bot.material_index = 1
        f_top = bm.faces.new((rings[-1][0], rings[-1][1], rings[-1][2], rings[-1][3]))
        f_top.material_index = 0

        ob = pc.finalize_bmesh(bm, name, col, mat=None, smooth=True, uv_scale=120.0)
        ob.data.materials.append(mat_arm)
        ob.data.materials.append(mat_tip)
        pc.add_weighted_normal(ob)
        ob.parent = rig
        return ob

    arm_l = make_arm("Shot3_Tweezers_ArmL", -1.0)
    arm_r = make_arm("Shot3_Tweezers_ArmR", 1.0)
    return rig, arm_l, arm_r


def set_jaw_width(arm_l, arm_r, half_gap, frame):
    """Set horizontal X offset of the two tweezer tips at given frame."""
    arm_l.location = Vector((-half_gap, 0.0, 0.0))
    arm_r.location = Vector((half_gap, 0.0, 0.0))
    arm_l.keyframe_insert("location", frame=frame)
    arm_r.keyframe_insert("location", frame=frame)


def build_scene(samples=48):
    pc.clear_scene()
    scene = bpy.context.scene
    pc.configure_scene_eevee(scene, frame_start=1, frame_end=450, samples=samples)
    pc.setup_world_and_compositor(scene)

    col_pcb = pc.ensure_collection("Shot3_PCB")
    col_parts = pc.ensure_collection("Shot3_Components")
    col_tools = pc.ensure_collection("Shot3_Tweezers")
    col_lights = pc.ensure_collection("Shot3_Lights")
    col_cam = pc.ensure_collection("Camera_Rig")

    mats = pc.build_shared_board_materials()
    _, _, layout = pc.build_bare_black_pcb(col_pcb, mats, prefix="Shot3_PCB")
    pc.build_paste_deposits(col_pcb, mats["paste"], prefix="Shot3_Paste")

    rig, arm_l, arm_r = build_esd_tweezers(col_tools)
    rig.rotation_euler = Euler((math.radians(32.0), math.radians(-12.0), math.radians(-24.0)), "XYZ")

    # Build 0402 parts: first 16 pre-placed, last 8 rapidly picked & placed (frames 1-192)
    z_paste_top = pc.Z_PAD_TOP + 0.095 * MM
    z_seated = pc.Z_PAD_TOP + 0.055 * MM
    all_0402_specs = [(rx, ry, yaw, False) for rx, ry, yaw in layout["res_positions"]] + \
                     [(cx, cy, yaw, True) for cx, cy, yaw in layout["cap_positions"]]

    # Order the 8 animated 0402s cleanly in the camera's front-center view (y <= 0)
    animated_indices = [0, 2, 4, 6, 8, 12, 14, 16]
    animated_obs = []
    for idx, (px, py, yaw, is_cap) in enumerate(all_0402_specs):
        ob = pc.build_standalone_0402(f"Shot3_0402_{idx:02d}", col_parts, is_cap, mats)
        ob.rotation_euler = Euler((0.0, 0.0, yaw), "XYZ")
        if idx not in animated_indices:
            ob.location = Vector((px, py, z_seated))
        else:
            animated_obs.append((ob, px, py, yaw))

    # Rapid 0402 placement choreography (frames 1-192, 24 frames each)
    for k, (ob, px, py, yaw) in enumerate(animated_obs):
        f0 = 1 + k * 24
        f_hover = f0 + 9
        f_touch = f0 + 14
        f_seat = f0 + 18
        f_lift = f0 + 23

        pick_start = Vector((px + 5.5 * MM, py - 4.0 * MM, 6.0 * MM))
        hover_pos = Vector((px, py, z_paste_top + 1.2 * MM))
        touch_pos = Vector((px, py, z_paste_top))
        seat_pos = Vector((px, py, z_seated))

        # Part tracks tweezers from off-screen feeder down onto pad, squishes 0.04mm into paste
        ob.location = pick_start
        ob.keyframe_insert("location", frame=1 if k == 0 else max(1, f0 - 1))
        ob.location = pick_start
        ob.keyframe_insert("location", frame=f0)
        ob.location = hover_pos
        ob.keyframe_insert("location", frame=f_hover)
        ob.location = touch_pos
        ob.keyframe_insert("location", frame=f_touch)
        ob.location = seat_pos
        ob.keyframe_insert("location", frame=f_seat)
        ob.keyframe_insert("location", frame=450)

        # Tweezers grip 0402 (half-gap = 0.25mm), press down, open to 0.55mm, lift away
        tip_z_off = 0.20 * MM
        rig.location = pick_start + Vector((0.0, 0.0, tip_z_off))
        rig.keyframe_insert("location", frame=f0)
        set_jaw_width(arm_l, arm_r, 0.26 * MM, f0)

        rig.location = hover_pos + Vector((0.0, 0.0, tip_z_off))
        rig.keyframe_insert("location", frame=f_hover)

        rig.location = touch_pos + Vector((0.0, 0.0, tip_z_off))
        rig.keyframe_insert("location", frame=f_touch)

        rig.location = seat_pos + Vector((0.0, 0.0, tip_z_off))
        rig.keyframe_insert("location", frame=f_seat)
        set_jaw_width(arm_l, arm_r, 0.26 * MM, f_seat)
        set_jaw_width(arm_l, arm_r, 0.58 * MM, f_seat + 2)

        rig.location = seat_pos + Vector((1.5 * MM, -1.0 * MM, 3.2 * MM))
        rig.keyframe_insert("location", frame=f_lift)

    # Hero QFP-48 MCU Placement (Frames 198-395; Frame 225 midpoint shows gripping descent!)
    ob_qfp, _ = pc.build_qfp_mcu_assembly(col_parts, mats, prefix="Shot3_QFP")
    qfp_start = Vector((4.8 * MM, 2.5 * MM, 6.2 * MM))
    qfp_hover = Vector((0.0, 0.0, 1.55 * MM))   # near frame 225 midpoint!
    qfp_touch = Vector((0.0, 0.0, 0.045 * MM))
    qfp_seated = Vector((0.0, 0.0, 0.005 * MM))

    for f, loc in ((1, qfp_start), (198, qfp_start), (235, qfp_hover), (295, qfp_touch),
                   (320, qfp_seated), (450, qfp_seated)):
        ob_qfp.location = loc
        ob_qfp.keyframe_insert("location", frame=f)

    # Tweezers open wide to grip QFP epoxy sides cleanly above the gull-wing leads (7.0mm package)
    qfp_grip_z = 0.98 * MM
    rig.location = qfp_start + Vector((0.0, 0.0, qfp_grip_z))
    rig.keyframe_insert("location", frame=198)
    set_jaw_width(arm_l, arm_r, 3.30 * MM, 198)

    rig.location = qfp_hover + Vector((0.0, 0.0, qfp_grip_z))
    rig.keyframe_insert("location", frame=235)
    set_jaw_width(arm_l, arm_r, 3.24 * MM, 235)

    rig.location = qfp_touch + Vector((0.0, 0.0, qfp_grip_z))
    rig.keyframe_insert("location", frame=295)

    rig.location = qfp_seated + Vector((0.0, 0.0, qfp_grip_z))
    rig.keyframe_insert("location", frame=320)
    set_jaw_width(arm_l, arm_r, 3.24 * MM, 325)
    set_jaw_width(arm_l, arm_r, 4.10 * MM, 340)

    rig.location = Vector((6.0 * MM, 4.0 * MM, 14.0 * MM))
    rig.keyframe_insert("location", frame=385)
    rig.keyframe_insert("location", frame=450)

    pc.set_interpolation(rig, interp="BEZIER")
    pc.set_interpolation(arm_l, interp="BEZIER")
    pc.set_interpolation(arm_r, interp="BEZIER")
    pc.set_interpolation(ob_qfp, interp="BEZIER")
    for ob, _, _, _ in animated_obs:
        pc.set_interpolation(ob, interp="BEZIER")

    # Studio 3-point rim lighting
    pc.setup_studio_lighting(col_lights, prefix="Shot3_Studio")

    # Camera: tracks active placement zone smoothly into the final populated hero board
    cam_data = bpy.data.cameras.new("HeroCam")
    cam_data.lens = 42.0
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

    for f, loc, tgt in (
        (1, Vector((-10.5 * MM, -16.8 * MM, 8.2 * MM)), Vector((-2.5 * MM, -3.5 * MM, 0.3 * MM))),
        (195, Vector((-11.2 * MM, -17.5 * MM, 9.2 * MM)), Vector((-1.2 * MM, -1.8 * MM, 0.6 * MM))),
        (225, Vector((-11.0 * MM, -17.2 * MM, 9.0 * MM)), Vector((-0.8 * MM, -1.2 * MM, 0.9 * MM))),
        (340, Vector((-9.5 * MM, -15.5 * MM, 7.6 * MM)), Vector((-1.4 * MM, -1.8 * MM, 0.4 * MM))),
        (450, Vector((-7.2 * MM, -12.0 * MM, 5.8 * MM)), Vector((-1.8 * MM, -2.2 * MM, 0.3 * MM))),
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
    p = argparse.ArgumentParser(description="Scene 3: SMD Placement with ESD Tweezers")
    p.add_argument("--preview", action="store_true", help="Render midpoint frame 225 to renders/preview_all/scene03_mid.png")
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
        pc.render_frame_list(scene, [225], out_dir, single_path=os.path.join(out_dir, "scene03_mid.png"))
    else:
        out_dir = os.path.abspath(args.out or os.path.join("renders", "scene03"))
        pc.render_frame_list(scene, pc.expand_frames(args.frames), out_dir)


if __name__ == "__main__":
    main()
