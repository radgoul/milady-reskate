# blender -b --python measure.py -- <donor.glb> <milady.glb>
# Prints world-space joint positions of both rigs and mesh bounds, after Blender's glTF import.
import sys, bpy
from mathutils import Vector

args = sys.argv[sys.argv.index("--") + 1:]

def load(path):
    before = set(bpy.data.objects)
    bpy.ops.import_scene.gltf(filepath=path, import_shading="NORMALS", disable_bone_shape=True)
    return [o for o in bpy.data.objects if o not in before]

def report(tag, objs, names):
    arm = next(o for o in objs if o.type == "ARMATURE")
    print(f"== {tag}: armature {arm.name} bones={len(arm.data.bones)} matrix_world scale={tuple(round(v,4) for v in arm.matrix_world.to_scale())}")
    for n in names:
        b = arm.data.bones.get(n)
        if b is None:
            print(f"  {n}: MISSING"); continue
        h = arm.matrix_world @ b.head_local
        t = arm.matrix_world @ b.tail_local
        print(f"  {n}: head=({h.x:.3f},{h.y:.3f},{h.z:.3f}) tail=({t.x:.3f},{t.y:.3f},{t.z:.3f})")
    for o in objs:
        if o.type == "MESH":
            pts = [o.matrix_world @ v.co for v in o.data.vertices]
            mn = Vector((min(p.x for p in pts), min(p.y for p in pts), min(p.z for p in pts)))
            mx = Vector((max(p.x for p in pts), max(p.y for p in pts), max(p.z for p in pts)))
            print(f"  mesh {o.name}: verts={len(pts)} min=({mn.x:.3f},{mn.y:.3f},{mn.z:.3f}) max=({mx.x:.3f},{mx.y:.3f},{mx.z:.3f}) groups={len(o.vertex_groups)} shapekeys={len(o.data.shape_keys.key_blocks) if o.data.shape_keys else 0} uv={[u.name for u in o.data.uv_layers]}")
    return arm

core = ["Hips","Spine","Spine1","Spine2","Spine3","Neck","Neck1","Head","LeftShoulder","LeftArm","LeftForeArm","LeftHand","LeftHandIndex1","LeftHandMiddle1","LeftHandThumb1","LeftUpLeg","LeftLeg","LeftFoot","LeftToeBase","RightArm","RightHand","RightFoot"]
d = load(args[0])
report("DONOR", d, core)
m = load(args[1])
mix = [n for n in (b.name for b in next(o for o in m if o.type=="ARMATURE").data.bones)]
want = ["Hips_01","Spine_02","Spine1_03","Spine2_04","Neck_05","Head_06","HeadTop_End_07","LeftShoulder_010","LeftArm_011","LeftForeArm_012","LeftHand_013","LeftHandIndex1_020","LeftHandThumb1_014","LeftUpLeg_042","LeftLeg_043","LeftFoot_044","LeftToeBase_045","LeftToe_End_046"]
names = [next((x for x in mix if x.endswith(w)), "?"+w) for w in want]
report("MILADY", m, names)
