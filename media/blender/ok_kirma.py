"""Ok kırma çekimi (23 Ara 2026, "Kırılan Ok" örneği): bir ya da daha çok ok gerilir, `kir` saniyesinde ortadan
kırılır (yavaş çekimde kıymıklar) ya da demet dayanıp geri doğrulur.
Kullanım: blender -b -P ok_kirma.py -- <çıktı klasörü> '<json>'
json: {"sn":5.9,"fps":30,"n":1,"ger":3.9,"kir":4.75 veya null,"dogrul":2.0,"kareler":[...],"yuzde":100}"""
import json
import math
import random
import sys

import bpy
from mathutils import Vector

a = sys.argv[sys.argv.index("--") + 1:]
OUT, C = a[0].rstrip("/"), json.loads(a[1])
FPS, N = C.get("fps", 30), int(C.get("n", 1))
F = lambda s: 1 + s * FPS   # noqa: E731
R = random.Random(40 + N)
bpy.ops.wm.read_factory_settings(use_empty=True)
sc = bpy.context.scene
sc.frame_start, sc.frame_end, sc.render.fps = 1, int(round(C["sn"] * FPS)), FPS
sc.render.resolution_x, sc.render.resolution_y, sc.render.resolution_percentage = 1080, 1920, C.get("yuzde", 100)
for eng in ("BLENDER_EEVEE_NEXT", "BLENDER_EEVEE"):
    try:
        sc.render.engine = eng
        break
    except TypeError:
        continue
for k, v in (("taa_render_samples", 40), ("use_raytracing", True), ("use_shadows", True)):
    try:
        setattr(sc.eevee, k, v)
    except (AttributeError, TypeError):
        pass
sc.view_settings.view_transform = "Standard"
sc.render.image_settings.file_format = "PNG"
sc.render.use_motion_blur, sc.render.motion_blur_shutter = True, 0.35


def mat(ad, renk, puruz=0.6, metal=0.0, damar=None, isik=0.0):
    m = bpy.data.materials.new(ad)
    m.use_nodes = True
    nt = m.node_tree
    b = next(n for n in nt.nodes if n.type == "BSDF_PRINCIPLED")
    b.inputs["Base Color"].default_value = (*renk, 1)
    b.inputs["Roughness"].default_value, b.inputs["Metallic"].default_value = puruz, metal
    if isik:
        b.inputs["Emission Color"].default_value, b.inputs["Emission Strength"].default_value = (*renk, 1), isik
    if damar:   # wood grain along the shaft
        co, mp = nt.nodes.new("ShaderNodeTexCoord"), nt.nodes.new("ShaderNodeMapping")
        mp.inputs["Scale"].default_value = (1.2, 26, 26)
        no, cr = nt.nodes.new("ShaderNodeTexNoise"), nt.nodes.new("ShaderNodeValToRGB")
        no.inputs["Scale"].default_value, no.inputs["Detail"].default_value = 2.2, 8
        cr.color_ramp.elements[0].position, cr.color_ramp.elements[1].position = 0.36, 0.66
        cr.color_ramp.elements[0].color, cr.color_ramp.elements[1].color = (*damar, 1), (*renk, 1)
        bu = nt.nodes.new("ShaderNodeBump")
        bu.inputs["Strength"].default_value = 0.35
        nt.links.new(co.outputs["Object"], mp.inputs[0])
        nt.links.new(mp.outputs[0], no.inputs["Vector"])
        nt.links.new(no.outputs[0], cr.inputs[0])
        nt.links.new(cr.outputs[0], b.inputs["Base Color"])
        nt.links.new(no.outputs[0], bu.inputs["Height"])
        nt.links.new(bu.outputs[0], b.inputs["Normal"])
    return m


AHSAP = mat("ahsap", (0.42, 0.21, 0.085), 0.5, damar=(0.13, 0.055, 0.02))
TAZE = mat("taze", (0.86, 0.62, 0.34), 0.8)
TUY = mat("tuy", (0.62, 0.55, 0.45), 0.9)
KIZIL = mat("kizil", (0.42, 0.03, 0.025), 0.8)
DEMIR = mat("demir", (0.32, 0.31, 0.30), 0.35, 0.9)
DERI = mat("deri", (0.10, 0.045, 0.02), 0.7)

L, RR = 3.0, 0.075     # half length, radius: a stout war arrow, seen close
BUK = 0.62 if C.get("kir") else 0.30


def egri(x):
    return BUK * (1 - (x / L) ** 2)


def yarim(yon, jag, y0, z0):
    """One half of an arrow (yon -1: feathers, +1: head) with a jagged inner end; shape key 'egil' bends it."""
    v, f, mi = [], [], []
    K, S = 20, 40

    def halka(xs, r, m):
        b0 = len(v)
        for i, xf in enumerate(xs):
            for k in range(K):
                t = 2 * math.pi * k / K
                v.append((xf(k), math.cos(t) * r[i], math.sin(t) * r[i]))
        for i in range(len(xs) - 1):
            for k in range(K):
                k2 = (k + 1) % K
                q = (b0 + i * K + k, b0 + i * K + k2, b0 + (i + 1) * K + k2, b0 + (i + 1) * K + k)
                f.append(q if yon > 0 else q[::-1])
                mi.append(m)
        return b0
    xs = [(lambda k, u=i / S: jag[k] * (1 - u) ** 6 + yon * u * L * 0.93) for i in range(S + 1)]
    b0 = halka(xs, [RR] * (S + 1), 0)
    v.append((sum(jag) / K - yon * 0.10, 0, 0))   # fresh wood inside the break
    c = len(v) - 1
    for k in range(K):
        q = (b0 + k, b0 + (k + 1) % K, c)
        f.append(q[::-1] if yon > 0 else q)
        mi.append(1)
    if yon > 0:   # iron head with a socket
        u = [2.70, 2.80, 2.82, 3.0, 3.42]
        halka([(lambda k, q=q: q) for q in u], [RR * 1.18, RR * 1.12, RR * 1.9, RR * 1.75, 0.002], 3)
    else:
        for j in range(3):   # three vanes
            t = math.pi / 2 + j * 2 * math.pi / 3
            n = 14
            b1 = len(v)
            for i in range(n + 1):
                s = i / n
                x = -2.78 + s * 0.95
                hh = 0.20 * math.sin(math.pi * min(1, s * 1.05 + 0.02)) ** 0.55 * (1 - 0.45 * s)
                for r in (RR * 0.9, RR + hh):
                    v.append((x - (0.10 if r > RR else 0), math.cos(t) * r, math.sin(t) * r))
            for i in range(n):
                f.append((b1 + 2 * i, b1 + 2 * i + 1, b1 + 2 * i + 3, b1 + 2 * i + 2))
                mi.append(4 if j == 0 else 2)
        for q in (-1.80, -2.80):   # crimson thread bindings
            halka([(lambda k, w=q + d: w) for d in (-0.05, 0.05)], [RR * 1.10] * 2, 4)
    me = bpy.data.meshes.new("yarim")
    me.from_pydata(v, [], f)
    for m in (AHSAP, TAZE, TUY, DEMIR, KIZIL):
        me.materials.append(m)
    for p, m in zip(me.polygons, mi):
        p.material_index, p.use_smooth = m, m != 1
    o = bpy.data.objects.new("yarim", me)
    sc.collection.objects.link(o)
    o.shape_key_add(name="Basis")
    s = o.shape_key_add(name="egil")
    for i, p in enumerate(v):
        dz = egri(p[0])
        eg = math.atan(-2 * BUK * p[0] / L ** 2)
        s.data[i].co = (p[0] - math.sin(eg) * p[2], p[1], dz + math.cos(eg) * p[2])
    o.location = (0, y0, z0)
    return o, s


YER = {1: [(0, 0)], 2: [(0, 0.16), (0, -0.16)], 3: [(0, 0.26), (-0.05, 0), (0, -0.26)],
       4: [(0.0, 0.075), (0.0, -0.075), (-0.14, 0.075), (-0.14, -0.075)]}[N]
GER, KIR = float(C.get("ger", 0.5)), C.get("kir")
KOK = bpy.data.objects.new("kok", None)
sc.collection.objects.link(KOK)
KOK.rotation_euler = (0, math.radians(C.get("aci", -34)), 0)


def kare(o, yol, sn, deger=None):
    if deger is not None:
        setattr(o, yol, deger)
    o.keyframe_insert(yol, frame=F(sn))


for no, (y, z) in enumerate(YER):
    jag = [0.16 * (R.random() - 0.5) + 0.10 * math.sin(k * 1.9 + no) for k in range(20)]
    gec = no * 0.045
    for yon in (-1, 1):
        o, s = yarim(yon, jag, y, z)
        o.parent = KOK
        kare(s, "value", 0, 0.0)
        kare(s, "value", max(0.01, GER), 0.03)
        if KIR:
            k = float(KIR) + gec
            n = int((k - GER) * FPS)
            for i in range(1, n):          # the strain grows and trembles
                u = i / n
                kare(s, "value", GER + i / FPS, 0.03 + 0.97 * u ** 1.6 + 0.018 * u * math.sin(i * 2.1))
            kare(s, "value", k, 1.0)
            kare(s, "value", k + 0.10, 0.12)
            kare(s, "value", k + 0.19, -0.05)
            kare(s, "value", k + 0.33, 0.0)
            kare(o, "location", k)
            kare(o, "rotation_euler", k)
            hiz, don = R.uniform(0.75, 1.0), R.uniform(0.5, 0.8)
            son = C["sn"] + 0.1
            t = k
            while t < son:                 # a kick, then slow motion
                t += 1 / 15
                d = t - k
                yol = 0.42 * (1 - math.exp(-d * 9)) + 0.20 * d
                kare(o, "location", t, Vector((yon * yol * hiz, y - (0.3 + no * 0.2) * yol, z + 0.35 * yol - 0.10 * d * d)))
                kare(o, "rotation_euler", t, (yon * 0.5 * yol, -yon * don * yol * 1.1, yon * 0.35 * yol))
        else:
            dog = float(C.get("dogrul", 2.0))
            n = int((dog - GER) * FPS)
            for i in range(1, n):
                u = i / n
                kare(s, "value", GER + i / FPS, min(1, 1.15 * u ** 0.7) + 0.035 * u * math.sin(i * 2.3 + no))
            for i in range(20):            # it springs back and rings
                kare(s, "value", dog + i / FPS, math.exp(-i / 5) * math.cos(i * 1.35))

if N == 4:   # leather cord around the bundle
    for x in (-0.09, -0.03, 0.03, 0.09, -1.25, -1.19, 1.25, 1.31):
        bpy.ops.mesh.primitive_torus_add(major_radius=0.185, minor_radius=0.030, location=(x, -0.07, 0),
                                         rotation=(0, math.radians(90), 0), major_segments=32, minor_segments=10)
        o = bpy.context.active_object
        o.data.materials.append(DERI)
        o.parent = KOK
        for t in range(0, int(C["sn"] * 30) + 1, 2):   # rides on the bend
            dog, tt = float(C.get("dogrul", 2.0)), t / 30
            u = min(1, max(0, (tt - GER) / (dog - GER)))
            d = 1.0 * min(1, 1.15 * u ** 0.7) if tt < dog else math.exp(-(tt - dog) * 6) * math.cos((tt - dog) * 40)
            kare(o, "location", tt, (x, -0.07, egri(x) * d))

if KIR:   # splinters: a burst, then slow motion
    for i in range(90 * min(N, 2)):
        u = R.uniform(0.04, 0.20)
        bpy.ops.mesh.primitive_cone_add(vertices=4, radius1=R.uniform(0.006, 0.018), radius2=0.001, depth=u)
        o = bpy.context.active_object
        o.data.materials.append(TAZE if R.random() < 0.7 else AHSAP)
        o.parent = KOK
        y, z = R.choice(YER)
        k = float(KIR) + R.uniform(0, 0.03)
        v = Vector((R.gauss(0, 0.9), R.gauss(-0.7, 0.8), R.gauss(0.75, 0.8))) * R.uniform(0.5, 1.6)
        r0, w = [R.uniform(0, 6.28) for _ in range(3)], [R.uniform(-7, 7) for _ in range(3)]
        p0 = Vector((R.uniform(-0.12, 0.12), y, z + BUK))
        kare(o, "scale", 0, (0, 0, 0))
        kare(o, "scale", k - 0.02, (0, 0, 0))
        kare(o, "scale", k, (1, 1, 1))
        t = k
        while t < C["sn"] + 0.1:
            d = t - k
            q = 0.55 * (1 - math.exp(-d * 7)) + 0.28 * d
            kare(o, "location", t, p0 + v * q + Vector((0, 0, -0.35 * d * d)))
            kare(o, "rotation_euler", t, [a0 + b * q for a0, b in zip(r0, w)])
            t += 1 / 15

for i in range(34):   # warm motes floating in the lamplight
    bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=1, radius=R.uniform(0.004, 0.010))
    o = bpy.context.active_object
    o.data.materials.append(bpy.data.materials.get("zerre") or mat("zerre", (1.0, 0.36, 0.08), 0.5, isik=2.2))
    p = Vector((R.uniform(-2.6, 2.6), R.uniform(-2.2, 4.0), R.uniform(-4.2, 4.2)))
    kare(o, "location", 0, p)
    kare(o, "location", C["sn"], p + Vector((R.uniform(-0.25, 0.25), 0, R.uniform(0.15, 0.7))))


def isik(ad, tip, yer, guc, renk, boy=2.0):
    d = bpy.data.lights.new(ad, tip)
    d.energy, d.color = guc, renk
    if tip == "AREA":
        d.size = boy
    o = bpy.data.objects.new(ad, d)
    sc.collection.objects.link(o)
    o.location = yer
    o.rotation_euler = (Vector((0, 0, 0)) - Vector(yer)).to_track_quat("-Z", "Y").to_euler()
    return d


ana = isik("ana", "AREA", (-3.2, -3.4, 3.6), 760, (1.0, 0.62, 0.30), 1.6)
isik("kontur", "AREA", (2.6, 2.6, 3.4), 1100, (1.0, 0.40, 0.16), 1.2)
isik("dolgu", "AREA", (3.5, -4.5, -3.0), 90, (0.25, 0.55, 0.70), 4)
for i in range(0, int(C["sn"] * 10) + 1):   # lamp flicker
    ana.energy = 760 * (1 + 0.05 * math.sin(i * 0.9) * math.sin(i * 0.37 + 1))
    ana.keyframe_insert("energy", frame=F(i / 10))

w = bpy.data.worlds.new("dunya")
sc.world = w
w.use_nodes = True
w.node_tree.nodes["Background"].inputs["Color"].default_value = (0.012, 0.010, 0.012, 1)
bpy.ops.mesh.primitive_plane_add(size=40, location=(0, 9, 0), rotation=(math.radians(90), 0, 0))   # dark felt wall, lamplit pool
d = bpy.context.active_object
dm = bpy.data.materials.new("duvar")
dm.use_nodes = True
nt = dm.node_tree
nt.nodes.clear()
ou, em, gr, cr, mp, co = (nt.nodes.new(x) for x in ("ShaderNodeOutputMaterial", "ShaderNodeEmission", "ShaderNodeTexGradient",
                                                     "ShaderNodeValToRGB", "ShaderNodeMapping", "ShaderNodeTexCoord"))
gr.gradient_type = "SPHERICAL"
mp.inputs["Scale"].default_value = (0.105, 0.075, 1)
cr.color_ramp.elements[0].color, cr.color_ramp.elements[1].color = (0.006, 0.010, 0.013, 1), (0.20, 0.050, 0.014, 1)
if C.get("arka"):   # a blurred painting of the scene behind the arrow
    tx = nt.nodes.new("ShaderNodeTexImage")
    tx.image, tx.extension = bpy.data.images.load(C["arka"]), "EXTEND"
    nt.links.new(tx.outputs["Color"], em.inputs[0])
    d.scale = (0.2885, 0.505, 1)
else:
    nt.links.new(co.outputs["Object"], mp.inputs[0])
    nt.links.new(mp.outputs[0], gr.inputs[0])
    nt.links.new(gr.outputs[0], cr.inputs[0])
    nt.links.new(cr.outputs[0], em.inputs[0])
nt.links.new(em.outputs[0], ou.inputs[0])
d.data.materials.append(dm)

cd = bpy.data.cameras.new("kam")
cam = bpy.data.objects.new("kam", cd)
sc.collection.objects.link(cam)
sc.camera = cam
cd.lens, cd.sensor_fit = 50, "VERTICAL"
cd.sensor_height = 36
cd.dof.use_dof, cd.dof.focus_distance, cd.dof.aperture_fstop = True, 8.0, 0.9
u0, u1 = C.get("kam", [8.6, 7.0])
for i in range(int(C["sn"] * FPS) + 1):
    t = i / FPS
    x = t / C["sn"]
    y = -(u0 + (u1 - u0) * (0.8 * x + 0.2 * x * x * (3 - 2 * x)))
    s = 0.0
    if KIR and t >= KIR:
        s = 0.10 * math.exp(-(t - KIR) * 7)
    cam.location = (0.35 * (x - 0.5) + s * math.sin(t * 97), y, 0.25 + s * math.cos(t * 83))
    cam.rotation_euler = (math.radians(90), 0, math.radians(2.0 * (x - 0.5)))
    cd.dof.focus_distance = -y
    cam.keyframe_insert("location", frame=1 + i)
    cam.keyframe_insert("rotation_euler", frame=1 + i)
    cd.dof.keyframe_insert("focus_distance", frame=1 + i)

if C.get("kareler"):
    for k in C["kareler"]:
        sc.frame_set(int(F(k)))
        sc.render.filepath = f"{OUT}/on_{N}_{k:.2f}.png"
        bpy.ops.render.render(write_still=True)
else:
    sc.render.filepath = f"{OUT}/k_####"
    bpy.ops.render.render(animation=True)
