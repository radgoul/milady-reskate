# blender -b <milady_fit.blend> --python render_preview.py -- <out_dir>
# Renders the fitted costume: rest pose front + side, and a test pose (squat, arms up, head turn)
# so skinning problems show.
import sys, math, bpy
from pathlib import Path
from mathutils import Vector, Euler

out = Path(sys.argv[sys.argv.index("--") + 1:][0]); out.mkdir(parents=True, exist_ok=True)
scene = bpy.context.scene
rig = next(o for o in scene.objects if o.type == "ARMATURE")

scene.render.engine = "BLENDER_WORKBENCH"
scene.display.shading.light = "STUDIO"
scene.display.shading.color_type = "TEXTURE"
scene.render.resolution_x, scene.render.resolution_y = 900, 1200
scene.render.film_transparent = False
scene.world = scene.world or bpy.data.worlds.new("w")

cam_data = bpy.data.cameras.new("cam"); cam_data.type = "ORTHO"; cam_data.ortho_scale = 2.4
cam = bpy.data.objects.new("cam", cam_data); scene.collection.objects.link(cam); scene.camera = cam

def shoot(name, angle_deg):
    a = math.radians(angle_deg)
    # game rig faces -Y in Blender space; put the camera in front
    cam.location = Vector((math.sin(a) * 4, -math.cos(a) * 4, 1.05))
    cam.rotation_euler = Euler((math.radians(90), 0, a), "XYZ")
    scene.render.filepath = str(out / f"{name}.png")
    bpy.ops.render.render(write_still=True)

shoot("rest_front", 0)
shoot("rest_side", 90)
shoot("rest_back", 180)

from mathutils import Matrix
def rot(bone, axis, deg):
    """Rotate a bone about a WORLD axis through its head (parents first)."""
    pb = rig.pose.bones.get(bone)
    if pb is None:
        print("no bone", bone); return
    bpy.context.view_layer.update()
    head = pb.head.copy()                     # armature space, posed
    R = Matrix.Rotation(math.radians(deg), 4, axis)
    pb.matrix = Matrix.Translation(head) @ R @ Matrix.Translation(-head) @ pb.matrix
    bpy.context.view_layer.update()

# character faces -Y: +X rotation tips a bone's lower end toward -Y (forward)
rot("Spine1", "X", 15)
for s, sign in (("Left", 1), ("Right", -1)):
    rot(s + "UpLeg", "X", 70)        # thigh forward
    rot(s + "Leg", "X", -100)        # shin back (knee bend)
    rot(s + "Arm", "Y", -55 * sign)  # arm out/up
    rot(s + "ForeArm", "X", 60)      # elbow bend
rot("Head", "Z", 30)
for s_ in ("Left", "Right"):            # curl the fingers into a fist
    for f in ("Thumb", "Index", "Middle", "Ring", "Pinky"):
        for i in (1, 2, 3):
            pb = rig.pose.bones.get(f"{s_}Hand{f}{i}")
            if pb: pb.rotation_mode = "XYZ"; pb.rotation_euler.z += math.radians(-60)
bpy.context.view_layer.update()
shoot("pose_front", 0)
shoot("pose_34", 35)
print("RENDERED", out)

