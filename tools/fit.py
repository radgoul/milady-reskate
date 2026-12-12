# blender -b --factory-startup --python fit.py -- <donor_or_model.glb> <milady.glb> <out_dir>
#
# Fits the Mixamo-rigged Milady onto a ReSkate full-body costume's game rig:
#   1. Imports the donor exactly the way ReSkate Studio's add-on does, and records Studio's reference.
#   2. Moves every Milady vertex so her joints land on the donor's joints (per-bone affine
#      transforms blended by her own Mixamo weights), keeping her head shape.
#   3. Splits her into the donor's parts (RS_LOD0_SECTION#) by body region.
#   4. Copies skin weights from the donor's matching part (so each part only uses bones that
#      part already uses), limits to 4 influences, normalises.
#   5. Runs Studio's own cosmetic_check, then exports like Studio's export_send.
# The donor armature is never edited.
import sys, json, math
from pathlib import Path
import bpy
import numpy as np
from mathutils import Vector, Matrix

args = sys.argv[sys.argv.index("--") + 1:]
DONOR, MILADY, OUT = Path(args[0]), Path(args[1]), Path(args[2])
OUT.mkdir(parents=True, exist_ok=True)
import os
# Folder holding ReSkate Studio's Blender add-on (reskate_studio). Set RESKATE_STUDIO to your
# ReSkate Studio install folder, e.g.  set RESKATE_STUDIO=D:\Tools\ReSkate Studio
ADDON_PARENT = Path(os.environ.get("RESKATE_STUDIO", "ReSkate Studio")) / "Native" / "Blender"
sys.path.insert(0, str(ADDON_PARENT))
sys.dont_write_bytecode = True
from reskate_studio import cosmetic_check  # Studio's own rules

log_lines = []
def log(*a):
    s = " ".join(str(x) for x in a); print("FIT:", s); log_lines.append(s)

# ---------------------------------------------------------------- 1. donor, as Studio imports it
for o in list(bpy.data.objects):
    bpy.data.objects.remove(o, do_unlink=True)
bpy.ops.import_scene.gltf(filepath=str(DONOR), import_shading="NORMALS", disable_bone_shape=True)
donor_objs = list(bpy.data.objects)
rig = next(o for o in donor_objs if o.type == "ARMATURE")
donor_meshes = {o.name: o for o in donor_objs if o.type == "MESH"}
cosmetic_check.record(bpy.context.scene)
reference = cosmetic_check.reference_of(bpy.context.scene)
log("donor rig", rig.name, "bones", len(rig.data.bones), "parts", sorted(donor_meshes))

def section_of(name):
    import re
    m = re.search(r"RS_LOD0_SECTION(\d+)", name)
    return int(m.group(1)) if m else None

donor_by_section = {section_of(n): o for n, o in donor_meshes.items() if section_of(n) is not None}
section_names = {i: o.name for i, o in donor_by_section.items()}

def dj(name, tail=False):
    b = rig.data.bones[name]
    return rig.matrix_world @ (b.tail_local if tail else b.head_local)

# ---------------------------------------------------------------- 2. Milady
before = set(bpy.data.objects)
bpy.ops.import_scene.gltf(filepath=str(MILADY), import_shading="NORMALS", disable_bone_shape=True)
mil_objs = [o for o in bpy.data.objects if o not in before]
marm = next(o for o in mil_objs if o.type == "ARMATURE")
mmesh = next(o for o in mil_objs if o.type == "MESH")
mbones = {b.name.split(":")[-1].rsplit("_", 1)[0]: b for b in marm.data.bones}  # "LeftArm" -> bone

def mj(name, tail=False):
    b = mbones[name]
    return marm.matrix_world @ (b.tail_local if tail else b.head_local)

# per-bone targets: (milady from, milady to) -> (donor from, donor to), perpendicular scale
G = (dj("Hips")[2] - dj("LeftFoot")[2]) / (mj("Hips")[2] - mj("LeftFoot")[2])   # leg-height ratio
TORSO_W = (dj("LeftArm")[0] - dj("RightArm")[0]) / (mj("LeftArm")[0] - mj("RightArm")[0])
HEAD_S = G
log(f"scale: legs {G:.3f}, shoulders {TORSO_W:.3f}, head {HEAD_S:.3f}")

seg = {}
def chain(mname, m_from, m_to, d_from, d_to, perp):
    seg[mname] = (mj(m_from), mj(m_to), dj(d_from), dj(d_to), perp)

chain("Hips", "Hips", "Spine", "Hips", "Spine", TORSO_W)
chain("Spine", "Spine", "Spine1", "Spine", "Spine1", TORSO_W)
chain("Spine1", "Spine1", "Spine2", "Spine1", "Spine2", TORSO_W)
chain("Spine2", "Spine2", "Neck", "Spine2", "Neck", TORSO_W)
# Neck: keep HER neck length (scaled by G) instead of stretching it to the game's long neck;
# the head then sits lower than the game's Head joint by the difference.
NECK_LEN = (mj("Head") - mj("Neck")).length * G
_ndir = (dj("Head") - dj("Neck")).normalized()
HEAD_AT = dj("Neck") + _ndir * NECK_LEN
seg["Neck"] = (mj("Neck"), mj("Head"), dj("Neck"), HEAD_AT, G)
log(f"neck: hers {NECK_LEN:.3f} m vs game {(dj('Head') - dj('Neck')).length:.3f} m; head lowered {(dj('Head') - HEAD_AT).length:.3f} m")
for s in ("Left", "Right"):
    chain(s + "Shoulder", s + "Shoulder", s + "Arm", s + "Shoulder", s + "Arm", G)
    chain(s + "Arm", s + "Arm", s + "ForeArm", s + "Arm", s + "ForeArm", G)
    chain(s + "ForeArm", s + "ForeArm", s + "Hand", s + "ForeArm", s + "Hand", G)
    chain(s + "Hand", s + "Hand", s + "HandIndex1", s + "Hand", s + "HandMiddle1", G)
    chain(s + "UpLeg", s + "UpLeg", s + "Leg", s + "UpLeg", s + "Leg", G)
    chain(s + "Leg", s + "Leg", s + "Foot", s + "Leg", s + "Foot", G)
    chain(s + "Foot", s + "Foot", s + "ToeBase", s + "Foot", s + "ToeBase", G)

def seg_matrix(m0, m1, d0, d1, perp, uniform=None):
    """Affine map taking Milady's segment m0->m1 onto the donor's d0->d1: rotate the direction,
    scale along it to the donor's length, scale across it by `perp`."""
    u = (m1 - m0); L_m = u.length; u.normalize()
    v = (d1 - d0); L_d = v.length; v.normalize()
    R = u.rotation_difference(v).to_matrix().to_4x4()
    k = L_d / L_m if uniform is None else uniform
    p = perp if uniform is None else uniform
    # scale matrix in Milady's frame: k along u, p across
    uu = np.outer(u, u)
    S3 = p * np.eye(3) + (k - p) * uu
    S = Matrix([list(S3[0]) + [0], list(S3[1]) + [0], list(S3[2]) + [0], [0, 0, 0, 1]])
    return Matrix.Translation(d0) @ R @ S @ Matrix.Translation(-m0)

T = {}
for name, (m0, m1, d0, d1, perp) in seg.items():
    T[name] = seg_matrix(m0, m1, d0, d1, perp)
# Head: same rotation as Milady (upright), uniform scale, pivot on the head joint.
T["Head"] = Matrix.Translation(HEAD_AT) @ Matrix.Scale(HEAD_S, 4) @ Matrix.Translation(-mj("Head"))
# Ends follow their parent segment's rotation but keep proportions.
def follow(child, parent, scale):
    R = T[parent].to_3x3().normalized()  # rotation part (approx)
    pivot_m, pivot_d = mj(child), T[parent] @ mj(child)
    return Matrix.Translation(pivot_d) @ (R.to_4x4() @ Matrix.Scale(scale, 4)) @ Matrix.Translation(-pivot_m)
for s in ("Left", "Right"):
    T[s + "ToeBase"] = follow(s + "ToeBase", s + "Foot", G)
    T[s + "Toe_End"] = T[s + "ToeBase"]
    for f in ("Thumb", "Index"):
        for i in range(1, 5):
            if f"{s}Hand{f}{i}" in mbones:
                T[f"{s}Hand{f}{i}"] = T[s + "Hand"]
T["HeadTop_End"] = T["Head"]

# blend per vertex with Milady's own weights
mw = mmesh.matrix_world
co = np.array([tuple(mw @ v.co) for v in mmesh.data.vertices])
gname = {g.index: g.name.split(":")[-1].rsplit("_", 1)[0] for g in mmesh.vertex_groups}
new = np.zeros_like(co)
dominant = []
missing = set()
for vi, v in enumerate(mmesh.data.vertices):
    acc = np.zeros(3); wsum = 0.0; best = (0, None)
    p = Vector(co[vi])
    for g in v.groups:
        n = gname[g.group]; w = g.weight
        if w <= 0: continue
        base = n
        while base not in T:
            # walk to parent bone name until a mapped one
            b = mbones.get(base)
            if b is None or b.parent is None: base = "Hips"; break
            base = b.parent.name.split(":")[-1].rsplit("_", 1)[0]
        if base != n: missing.add(n)
        acc += w * np.array(T[base] @ p); wsum += w
        if w > best[0]: best = (w, n)
    new[vi] = acc / wsum if wsum > 0 else np.array(T["Hips"] @ p)
    dominant.append(best[1] or "Hips")
if missing: log("bones following a parent's transform:", sorted(missing))

# build the fitted mesh object (world space, identity transform)
# her own weights, kept for the hands (index survives the split through an attribute)
own_w = [{gname[g.group]: g.weight for g in v.groups if g.weight > 0} for v in mmesh.data.vertices]
me = mmesh.data.copy(); me.name = "milady_fitted"
_oi = me.attributes.new("orig_index", "INT", "POINT")
_oi.data.foreach_set("value", list(range(len(me.vertices))))
for vi, v in enumerate(me.vertices):
    v.co = Vector(new[vi])
fitted = bpy.data.objects.new("milady_fitted", me)
bpy.context.scene.collection.objects.link(fitted)
fitted.vertex_groups.clear() if hasattr(fitted.vertex_groups, "clear") else None
if me.has_custom_normals:
    me.normals_split_custom_set([(0, 0, 0)] * len(me.loops))  # zero = clear to auto normals
for poly in me.polygons:
    poly.use_smooth = True

z = new[:, 2]
log(f"fitted height: min z {z.min():.3f}, max z {z.max():.3f}; donor footwear min z {min((rig.matrix_world @ Vector()).z, min(v.co.z for v in donor_by_section[2].data.vertices)):.3f}")

# remove Milady's source objects
for o in mil_objs:
    bpy.data.objects.remove(o, do_unlink=True)

# ---------------------------------------------------------------- 3. split into the donor's parts
def region(n):
    if n in ("Head", "HeadTop_End", "Neck"): return 4
    if "Hand" in n: return 3
    if "Foot" in n or "Toe" in n: return 2
    if "UpLeg" in n or n.endswith("Leg") or n == "Hips": return 1
    return 5
vreg = np.array([region(n) for n in dominant])
face_reg = []
for poly in me.polygons:
    r = vreg[list(poly.vertices)]
    vals, counts = np.unique(r, return_counts=True)
    face_reg.append(int(vals[np.argmax(counts)]))
face_reg = np.array(face_reg)

milady_mat = None
for m in bpy.data.materials:
    if m.name.startswith("Material.001"):
        milady_mat = m

def solid_image(name, rgba, size=256):
    img = bpy.data.images.new(name, size, size, alpha=False, float_buffer=False)
    img.colorspace_settings.name = "Non-Color"
    img.pixels.foreach_set(np.tile(np.array(rgba, dtype=np.float32), size * size))
    img.pack()
    return img

FLAT_NORMAL = solid_image("milady_flat_normal", (0.5, 0.5, 1.0, 1.0))
ORM = solid_image("milady_orm", (1.0, 0.75, 0.0, 1.0))   # occlusion 1, roughness 0.75 (matte), metal 0

def gltf_settings_group():
    g = bpy.data.node_groups.get("glTF Material Output")
    if g is None:
        g = bpy.data.node_groups.new("glTF Material Output", "ShaderNodeTree")
        g.interface.new_socket("Occlusion", in_out="INPUT", socket_type="NodeSocketFloat")
    return g

def full_pbr(mat):
    """Base colour = Milady.png (kept), plus a flat normal map and an ORM picture, the three
    slots Studio exports a costume material as (appearance, normal, orm)."""
    mat.use_nodes = True
    nt = mat.node_tree
    bsdf = next(n for n in nt.nodes if n.type == "BSDF_PRINCIPLED")
    nrm_tex = nt.nodes.new("ShaderNodeTexImage"); nrm_tex.image = FLAT_NORMAL
    nmap = nt.nodes.new("ShaderNodeNormalMap")
    nt.links.new(nrm_tex.outputs["Color"], nmap.inputs["Color"])
    nt.links.new(nmap.outputs["Normal"], bsdf.inputs["Normal"])
    orm_tex = nt.nodes.new("ShaderNodeTexImage"); orm_tex.image = ORM
    sep = nt.nodes.new("ShaderNodeSeparateColor")
    nt.links.new(orm_tex.outputs["Color"], sep.inputs["Color"])
    nt.links.new(sep.outputs["Green"], bsdf.inputs["Roughness"])
    nt.links.new(sep.outputs["Blue"], bsdf.inputs["Metallic"])
    grp = nt.nodes.new("ShaderNodeGroup"); grp.node_tree = gltf_settings_group()
    nt.links.new(sep.outputs["Red"], grp.inputs["Occlusion"])
    mat.use_backface_culling = True   # the game's costume materials are single-sided

# Texture-array parts (Top 5, Bottom 1, Footwear 2 use the game's *_ta materials, 2 layers): from a model,
# Studio builds layer 2 from the TOP half and layer 1 from the BOTTOM half of the base-colour picture,
# and the game samples layer 1 with the part's own UV0. So those parts get her texture stacked twice
# (1024x2048): each half Studio cuts out is her whole texture. Head (4) and hands (3) use the plain one.
TA_SECTIONS = {1, 2, 5}
_stacked = None
def stacked_image(img):
    global _stacked
    if _stacked is None:
        w, h = img.size
        px = np.empty(w * h * 4, dtype=np.float32); img.pixels.foreach_get(px)
        _stacked = bpy.data.images.new(img.name.rsplit(".", 1)[0] + "_stacked", w, h * 2, alpha=False)
        _stacked.colorspace_settings.name = img.colorspace_settings.name
        _stacked.pixels.foreach_set(np.concatenate([px, px]))
        _stacked.pack()
    return _stacked

def use_stacked(mat):
    bsdf = next(n for n in mat.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
    tex = bsdf.inputs["Base Color"].links[0].from_node
    tex.image = stacked_image(tex.image)

def studio_uv_sets(mesh):
    """TEXCOORD_0 = her UVs (the game's UV0), TEXCOORD_1 = zero, as most of Mousie's parts."""
    src = mesh.uv_layers[0]; src.name = "UV0"
    uv = np.zeros(len(mesh.loops) * 2, dtype=np.float32); src.data.foreach_get("uv", uv)
    z = np.zeros_like(uv); z[1::2] = 1.0   # Blender (0,1) = glTF (0,0)
    l1 = mesh.uv_layers.new(name="UV1"); l1.data.foreach_set("uv", z)
    mesh.uv_layers.active_index = 0
parts = {}
for sec in sorted(set(face_reg)):
    pme = me.copy()
    pob = bpy.data.objects.new("tmp", pme)
    bpy.context.scene.collection.objects.link(pob)
    import bmesh
    bm = bmesh.new(); bm.from_mesh(pme)
    bm.faces.ensure_lookup_table()
    kill = [f for f in bm.faces if face_reg[f.index] != sec]
    bmesh.ops.delete(bm, geom=kill, context="FACES")
    loose = [v for v in bm.verts if not v.link_faces]
    bmesh.ops.delete(bm, geom=loose, context="VERTS")
    bm.to_mesh(pme); bm.free()
    donor_part = donor_by_section[sec]
    name = donor_part.name                      # keep RS_LOD0_SECTION#_<mat> exactly
    donor_part.name = name + ".game"
    donor_part.data.name = donor_part.data.name + ".game"
    pob.name = name; pme.name = name
    # material named like the game's part, carrying Milady's texture
    gm = donor_part.data.materials[0] if donor_part.data.materials else None
    mat = milady_mat.copy(); mat.name = (gm.name if gm else name) + ".milady"
    full_pbr(mat)
    if sec in TA_SECTIONS: use_stacked(mat)
    pme.materials.clear(); pme.materials.append(mat)
    studio_uv_sets(pme)
    parts[sec] = pob
    log(f"part {sec} {name}: verts {len(pme.vertices)} faces {len(pme.polygons)}")
bpy.data.objects.remove(fitted, do_unlink=True)

# Accessories (section 0): Milady has nothing there, and a part left out keeps the game's own (Mousie's
# teeth and nose showed through her face). Fill it with one 2 mm triangle hidden inside her skull.
if 0 in donor_by_section and 0 not in parts:
    donor_part = donor_by_section[0]
    name = donor_part.name
    donor_part.name = name + ".game"; donor_part.data.name = donor_part.data.name + ".game"
    c = HEAD_AT + Vector((0, 0, 0.06))
    pme = bpy.data.meshes.new(name)
    h = 0.01  # 2 cm closed cube, well inside the skull
    cv = [c + Vector((x, y, z)) for x in (-h, h) for y in (-h, h) for z in (-h, h)]
    cf = [(0, 1, 3, 2), (4, 6, 7, 5), (0, 4, 5, 1), (2, 3, 7, 6), (0, 2, 6, 4), (1, 5, 7, 3)]
    pme.from_pydata(cv, [], cf)
    pme.uv_layers.new(name="UV0")
    pob = bpy.data.objects.new(name, pme); bpy.context.scene.collection.objects.link(pob)
    gm = donor_part.data.materials[0] if donor_part.data.materials else None
    mat = milady_mat.copy(); mat.name = (gm.name if gm else name) + ".milady"
    full_pbr(mat); pme.materials.append(mat)
    studio_uv_sets(pme)
    a = pme.attributes.new("orig_index", "INT", "POINT"); a.data.foreach_set("value", [0] * len(pme.vertices))
    parts[0] = pob
    log(f"part 0 {name}: placeholder cube inside the head")

# ---------------------------------------------------------------- 4. weights from the donor
# Body parts take weights from all the game's body parts together (so a garment that crosses two
# parts stays joined); the head takes them from the game's head part only (so it stays rigid).
# Afterwards a bone a part is not skinned to in the game moves to its nearest ancestor that is.
from mathutils.bvhtree import BVHTree
import bmesh as _bm

def source(sections):
    sbm = _bm.new(); owners = []
    for s in sections:
        src = donor_by_section[s]
        tmp = _bm.new(); tmp.from_mesh(src.data); tmp.transform(src.matrix_world)
        _bm.ops.triangulate(tmp, faces=tmp.faces[:])
        offset = len(sbm.verts)
        tmp.verts.ensure_lookup_table()
        vmap = [sbm.verts.new(v.co) for v in tmp.verts]
        for f in tmp.faces:
            sbm.faces.new([vmap[v.index] for v in f.verts])
        owners += [{src.vertex_groups[g.group].name: g.weight for g in v.groups if g.weight > 0} for v in src.data.vertices]
        tmp.free()
    sbm.verts.ensure_lookup_table(); sbm.faces.ensure_lookup_table()
    return sbm, BVHTree.FromBMesh(sbm), owners

body_src = source([1, 2, 3, 5])
head_src = source([4])

def part_bones(sec):
    src = donor_by_section[sec]; used = set()
    for v in src.data.vertices:
        for g in v.groups:
            if g.weight > 0: used.add(src.vertex_groups[g.group].name)
    return used

def fold(name, allowed):
    b = rig.data.bones.get(name)
    while b is not None and b.name not in allowed:
        b = b.parent
    return b.name if b is not None else None

for sec, pob in parts.items():
    sbm, tree, src_w = head_src if sec in (0, 4) else body_src
    allowed = part_bones(sec)
    orig = [0] * len(pob.data.vertices)
    pob.data.attributes["orig_index"].data.foreach_get("value", orig)
    folded_any = set()
    groups = {}
    for v in pob.data.vertices:
        p = pob.matrix_world @ v.co
        loc, nrm, fi, dist = tree.find_nearest(p)
        tri = sbm.faces[fi].verts
        a, b, c = (t.co for t in tri)
        # barycentric weights of loc in the triangle
        v0, v1, v2 = b - a, c - a, loc - a
        d00, d01, d11 = v0.dot(v0), v0.dot(v1), v1.dot(v1)
        d20, d21 = v2.dot(v0), v2.dot(v1)
        den = d00 * d11 - d01 * d01 or 1e-12
        wb = (d11 * d20 - d01 * d21) / den; wc = (d00 * d21 - d01 * d20) / den; wa = 1 - wb - wc
        mix = {}
        for t, bw in zip(tri, (wa, wb, wc)):
            bw = max(0.0, bw)
            for n, w in src_w[t.index].items():
                f = fold(n, allowed)
                if f is None: continue
                if f != n: folded_any.add(n)
                mix[f] = mix.get(f, 0.0) + w * bw
        if sec == 3:
            # hands: her own Mixamo hand/finger weights on the game's matching bones; the donor's
            # (forearm twist) weights only for the share her weights give to non-hand bones
            own = own_w[orig[v.index]]
            hand = {}
            for n, w in own.items():
                if "Hand" not in n: continue
                m = n
                for f in ("Thumb", "Index"):
                    if f in n:
                        m = n[:n.index(f) + len(f)] + str(min(int(n[-1]), 3)) if n[-1].isdigit() else n
                m = fold(m, allowed)
                if m: hand[m] = hand.get(m, 0.0) + w
            share = sum(hand.values())
            rest = {n: w for n, w in mix.items() if "Hand" not in n}
            rt = sum(rest.values())
            mix = {n: w * share for n, w in hand.items()}
            if rt > 0 and share < 1:
                for n, w in rest.items(): mix[n] = mix.get(n, 0.0) + w / rt * (1 - share)
            elif not mix:
                mix = {fold("LeftHand" if p.x > 0 else "RightHand", allowed): 1.0}
        top = sorted(mix.items(), key=lambda kv: -kv[1])[:4]
        tot = sum(w for _, w in top) or 1.0
        for n, w in top:
            w /= tot
            if w < 0.01: continue
            g = groups.get(n) or pob.vertex_groups.new(name=n)
            groups[n] = g
            g.add([v.index], w, "REPLACE")
    if folded_any:
        log(f"part {sec}: {len(folded_any)} bones from neighbouring parts moved to allowed parents")
    # renormalise after dropping tiny weights
    for v in pob.data.vertices:
        tot = sum(g.weight for g in v.groups)
        if tot > 0:
            for g in v.groups: g.weight /= tot
    # same groups Studio's part uses? (a bone the part isn't skinned to is refused)
    extra = {g.name for g in pob.vertex_groups} - allowed
    log(f"part {sec}: bones {len(pob.vertex_groups)}, outside the game part's bones: {sorted(extra) or 'none'}")
    pob.parent = rig
    arm_mod = pob.modifiers.new("Armature", "ARMATURE"); arm_mod.object = rig

# hide the game's own meshes (hidden meshes are left out of a send)
for o in donor_by_section.values():
    o.hide_set(True); o.hide_render = True
for o in donor_meshes.values():
    o.hide_set(True); o.hide_render = True

for pob in parts.values():
    pob.data.attributes.remove(pob.data.attributes["orig_index"])

# ---------------------------------------------------------------- 5. Studio's checks, save, export
findings = cosmetic_check.check(bpy.context.scene)
log("STUDIO CHECK:", len(findings), "findings")
for f in findings:
    log("  ", f.level.upper(), f.text)
bpy.ops.wm.save_as_mainfile(filepath=str(OUT / "milady_fit.blend"))
result = bpy.ops.export_scene.gltf(
    filepath=str(OUT / "milady_send.glb"), check_existing=False, export_format="GLB", use_visible=True, use_selection=False,
    export_apply=True, export_animations=False, export_skins=True, export_morph=True, export_cameras=False,
    export_lights=False, export_yup=True, export_image_format="AUTO", export_materials="EXPORT",
    export_all_influences=True, export_morph_normal=False)
log("export", result)
(OUT / "fit_log.txt").write_text("\n".join(log_lines), encoding="utf-8")
