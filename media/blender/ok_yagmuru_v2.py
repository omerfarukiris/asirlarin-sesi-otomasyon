"""Ok yağmuru aksiyon çekimi, 2. deneme (20 Ara 2026, kullanıcı: "evet, Mac'te ok yağmuru denemesini yap").

Katman 1, izdüşüm: kanalın boyalı resmi (FLUX) derinlik haritasıyla 3B kabartma olur; ölçülü bir kamera
(yaklaşma + hafif yana kayma) resmin içine girer. Resmin "arkası" görünmesin diye hareket küçük tutulur.
Katman 2, gerçek fizik:
  - iki Bizans sancağı (1176: kırmızı zemin, altın haç) kumaş simülasyonuyla rüzgârda dalgalanır;
  - yoldan Mantaflow tozu kalkar;
  - oklar iki yamaçtan kavis çizip yola iner, uçarken yörüngeye döner, saplanıp kalır.
Katman 3 (boya.py): 3B öğeler ayrı bir geçişte saydam arka planla da çizilir; Mac'te OpenCV ile boyalı
görünüme çevrilip resmin üstüne konur. Böylece oklar, sancaklar ve toz resmin fırça tarzında görünür.

Kullanım: blender -b -P ok_yagmuru_v2.py -- <resim.png> <derinlik.png> <çıktı> [kare] [önizleme kare no]
rossark-motion-skill: tek saat, tohumlu gecikme/hız/boy, ease-in-out kamera, ışınlanma yok."""
import math
import os
import random
import sys

import bpy
from mathutils import Vector

a = sys.argv[sys.argv.index("--") + 1:]
IMG, DEP, OUT = a[0], a[1], a[2].rstrip("/")
FRAMES = int(a[3]) if len(a) > 3 else 96
ONIZLEME = int(a[4]) if len(a) > 4 else 0
FPS = 24
R = random.Random(1176)
W, H = 9.0, 16.0
DERIN = 5.0

bpy.ops.wm.read_factory_settings(use_empty=True)
sc = bpy.context.scene
sc.frame_start, sc.frame_end = 1, FRAMES
sc.render.fps = FPS
sc.render.resolution_x, sc.render.resolution_y = 1080, 1920
sc.render.resolution_percentage = 50 if ONIZLEME else 100
for eng in ("BLENDER_EEVEE_NEXT", "BLENDER_EEVEE"):
    try:
        sc.render.engine = eng
        break
    except TypeError:
        continue
try:
    sc.eevee.taa_render_samples = 16 if ONIZLEME else 32
    sc.eevee.volumetric_tile_size = "4"
except (AttributeError, TypeError):
    pass
sc.view_settings.view_transform = "Standard"
sc.view_settings.look = "None"
sc.render.image_settings.file_format = "PNG"
sc.render.image_settings.color_mode = "RGBA"
try:
    sc.render.use_motion_blur = True
    sc.render.motion_blur_shutter = 0.5
except AttributeError:
    pass


def emis(name, color, strength=1.0):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    nt.nodes.clear()
    o = nt.nodes.new("ShaderNodeOutputMaterial")
    e = nt.nodes.new("ShaderNodeEmission")
    e.inputs["Color"].default_value = (*color, 1)
    e.inputs["Strength"].default_value = strength
    nt.links.new(e.outputs[0], o.inputs["Surface"])
    return m


# ---------------------------------------------------------------- layer 1: the painting as a relief
bpy.ops.mesh.primitive_plane_add(size=1)
yuzey = bpy.context.active_object
yuzey.name = "resim_yuzey"
yuzey.scale = (W, H, 1)
bpy.ops.object.transform_apply(scale=True)
yuzey.rotation_euler = (math.radians(90), 0, 0)
bpy.ops.object.mode_set(mode="EDIT")
bpy.ops.mesh.subdivide(number_cuts=200)
bpy.ops.object.mode_set(mode="OBJECT")
resim = bpy.data.images.load(IMG)
derin = bpy.data.images.load(DEP)
derin.colorspace_settings.name = "Non-Color"
tx = bpy.data.textures.new("derinlik", "IMAGE")
tx.image = derin
tx.extension = "EXTEND"
dm = yuzey.modifiers.new("derinlik", "DISPLACE")
dm.texture, dm.texture_coords, dm.direction, dm.strength, dm.mid_level = tx, "UV", "Z", DERIN, 0.0
yuzey.modifiers.new("yumusak", "SMOOTH").iterations = 5

rm = bpy.data.materials.new("resim")
rm.use_nodes = True
rn = rm.node_tree
rn.nodes.clear()
ro = rn.nodes.new("ShaderNodeOutputMaterial")
re_ = rn.nodes.new("ShaderNodeEmission")
rt = rn.nodes.new("ShaderNodeTexImage")
rt.image, rt.extension = resim, "EXTEND"
rn.links.new(rt.outputs["Color"], re_.inputs["Color"])
rn.links.new(re_.outputs[0], ro.inputs["Surface"])
yuzey.data.materials.append(rm)

bpy.ops.mesh.primitive_plane_add(size=1, location=(0, 12, 0))
arka = bpy.context.active_object
arka.name = "resim_arka"
arka.scale = (W * 2.4, H * 2.4, 1)
arka.rotation_euler = (math.radians(90), 0, 0)
arka.data.materials.append(rm)

world = bpy.data.worlds.new("dunya")
sc.world = world
world.use_nodes = True
world.node_tree.nodes["Background"].inputs["Color"].default_value = (0.9, 0.55, 0.3, 1)
world.node_tree.nodes["Background"].inputs["Strength"].default_value = 0.6

bpy.ops.object.light_add(type="SUN")
gun = bpy.context.active_object
gun.data.energy, gun.data.color = 2.5, (1.0, 0.76, 0.52)
gun.rotation_euler = (math.radians(60), 0, math.radians(-35))


def nokta(u, v, one=0.0):
    """World point on the relief for picture coords u (0 left..1 right), v (0 bottom..1 top)."""
    px, py = int(u * (derin.size[0] - 1)), int(v * (derin.size[1] - 1))
    d = derin.pixels[(py * derin.size[0] + px) * derin.channels]
    return Vector(((u - 0.5) * W, -d * DERIN - one, (v - 0.5) * H))


OGELER = []   # every 3D element, for the transparent elements-only pass

# ---------------------------------------------------------------- layer 2a: Byzantine banners in the wind
def sancak_dokusu():
    """Red field with a gold cross (Komnenian Byzantium, 1176); painted in code, 256x160."""
    w, h = 256, 160
    img = bpy.data.images.new("bizans_sancak", w, h)
    px = []
    for y in range(h):
        for x in range(w):
            cross = (abs(x - w * 0.42) < 14) or (abs(y - h * 0.5) < 12 and w * 0.18 < x < w * 0.66)
            cross = cross and 18 < y < h - 18 and 30 < x < w * 0.82
            c = (0.86, 0.62, 0.16) if cross else (0.46 + 0.04 * math.sin(x * 0.3), 0.05, 0.06)
            px += [*c, 1.0]
    img.pixels = px
    return img


doku = sancak_dokusu()
sm = bpy.data.materials.new("sancak")
sm.use_nodes = True
sn = sm.node_tree
sb = sn.nodes["Principled BSDF"]
st_ = sn.nodes.new("ShaderNodeTexImage")
st_.image = doku
sn.links.new(st_.outputs["Color"], sb.inputs["Base Color"])
sb.inputs["Roughness"].default_value = 0.85
sm.use_backface_culling = False
direk_m = emis("direk", (0.10, 0.06, 0.03))

bpy.ops.object.effector_add(type="WIND", location=(-6, -8, 0))
ruzgar = bpy.context.active_object
ruzgar.rotation_euler = (0, math.radians(90), math.radians(10))
ruzgar.field.strength = 900
ruzgar.field.noise = 4.0
ruzgar.field.flow = 0.6

for u, v, boy in ((0.43, 0.33, 2.6), (0.60, 0.27, 2.9)):
    taban = nokta(u, v, one=0.5)
    bpy.ops.mesh.primitive_cylinder_add(vertices=8, radius=0.035, depth=boy, location=taban + Vector((0, 0, boy / 2)))
    direk = bpy.context.active_object
    direk.data.materials.append(direk_m)
    OGELER.append(direk)
    bpy.ops.mesh.primitive_grid_add(x_subdivisions=24, y_subdivisions=16, size=1,
                                    location=taban + Vector((0.55, 0, boy - 0.45)))
    bez = bpy.context.active_object
    bez.scale = (1.1, 0.75, 1)
    bez.rotation_euler = (math.radians(90), 0, 0)
    bpy.ops.object.transform_apply(scale=True, rotation=True)
    vg = bez.vertex_groups.new(name="direk")
    xs = [vv.co.x for vv in bez.data.vertices]
    vg.add([vv.index for vv in bez.data.vertices if vv.co.x <= min(xs) + 1e-4], 1.0, "REPLACE")   # nailed to the pole
    cl = bez.modifiers.new("kumas", "CLOTH")
    cl.settings.vertex_group_mass = "direk"
    cl.settings.quality = 6
    cl.settings.mass = 0.08
    cl.settings.air_damping = 0.6
    cl.settings.tension_stiffness = 8
    cl.settings.bending_stiffness = 0.2
    cl.point_cache.frame_start, cl.point_cache.frame_end = 1, FRAMES
    bez.modifiers.new("yumusak", "SUBSURF").levels = 1
    bez.data.materials.append(sm)
    OGELER.append(bez)

# ---------------------------------------------------------------- layer 2b: dust drifting up from the road
# (Mantaflow did not bake in background mode; an animated-noise volume is steadier and costs almost nothing)
yol = nokta(0.5, 0.15, one=0.9)
bpy.ops.mesh.primitive_cube_add(size=1, location=yol + Vector((0, 0, 1.3)))
alan = bpy.context.active_object
alan.name = "toz_alani"
alan.scale = (W * 0.8, 2.2, 3.2)
tm = bpy.data.materials.new("toz")
tm.use_nodes = True
tn = tm.node_tree
tn.nodes.clear()
to = tn.nodes.new("ShaderNodeOutputMaterial")
pv = tn.nodes.new("ShaderNodeVolumePrincipled")
pv.inputs["Color"].default_value = (0.86, 0.62, 0.42, 1)
koor = tn.nodes.new("ShaderNodeTexCoord")
gur = tn.nodes.new("ShaderNodeTexNoise")
gur.noise_dimensions = "4D"
gur.inputs["Scale"].default_value = 2.2
gur.inputs["Detail"].default_value = 4.0
gur.inputs["W"].default_value = 0.0
kayd = tn.nodes.new("ShaderNodeMapping")                 # the dust drifts sideways and upwards over the shot
tn.links.new(koor.outputs["Object"], kayd.inputs["Vector"])
tn.links.new(kayd.outputs["Vector"], gur.inputs["Vector"])
yuk = tn.nodes.new("ShaderNodeSeparateXYZ")               # thick at the ground, thin higher up
tn.links.new(koor.outputs["Object"], yuk.inputs["Vector"])
inis = tn.nodes.new("ShaderNodeMapRange")
inis.inputs["From Min"].default_value, inis.inputs["From Max"].default_value = -0.5, 0.45
inis.inputs["To Min"].default_value, inis.inputs["To Max"].default_value = 1.0, 0.0
tn.links.new(yuk.outputs["Z"], inis.inputs["Value"])
ramp = tn.nodes.new("ShaderNodeMapRange")
ramp.inputs["From Min"].default_value, ramp.inputs["From Max"].default_value = 0.45, 0.75
ramp.inputs["To Min"].default_value, ramp.inputs["To Max"].default_value = 0.0, 1.0
tn.links.new(gur.outputs["Fac"], ramp.inputs["Value"])
carp = tn.nodes.new("ShaderNodeMath")
carp.operation = "MULTIPLY"
tn.links.new(ramp.outputs["Result"], carp.inputs[0])
tn.links.new(inis.outputs["Result"], carp.inputs[1])
yog = tn.nodes.new("ShaderNodeMath")
yog.operation = "MULTIPLY"
yog.inputs[1].default_value = 1.6
tn.links.new(carp.outputs[0], yog.inputs[0])
tn.links.new(yog.outputs[0], pv.inputs["Density"])
tn.links.new(pv.outputs[0], to.inputs["Volume"])
alan.data.materials.append(tm)
for f, (wv, lx, lz) in ((1, (0.0, 0.0, 0.0)), (FRAMES, (1.1, -0.35, -0.45))):   # evolve + drift, linear
    gur.inputs["W"].default_value = wv
    gur.inputs["W"].keyframe_insert("default_value", frame=f)
    kayd.inputs["Location"].default_value = (lx, 0, lz)
    kayd.inputs["Location"].keyframe_insert("default_value", frame=f)
OGELER.append(alan)

# ---------------------------------------------------------------- layer 2c: the arrow volley
def ok_sablon():
    parts = []
    bpy.ops.mesh.primitive_cylinder_add(vertices=6, radius=0.016, depth=0.95, rotation=(0, math.radians(90), 0))
    parts.append(bpy.context.active_object)
    bpy.ops.mesh.primitive_cone_add(vertices=6, radius1=0.04, depth=0.13, location=(0.53, 0, 0),
                                    rotation=(0, math.radians(90), 0))
    parts.append(bpy.context.active_object)
    for ang in (0, 120, 240):
        bpy.ops.mesh.primitive_plane_add(size=1, location=(-0.4, 0, 0), rotation=(math.radians(ang), 0, 0))
        f = bpy.context.active_object
        f.scale = (0.15, 0.045, 1)
        parts.append(f)
    bpy.ops.object.select_all(action="DESELECT")
    for p in parts:
        p.select_set(True)
    bpy.context.view_layer.objects.active = parts[0]
    bpy.ops.object.join()
    ok = bpy.context.active_object
    bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
    ok.data.materials.append(emis("ok", (0.05, 0.032, 0.02)))
    ok.location = (0, -50, -60)
    ok.name = "ok_sablon"
    return ok


sablon = ok_sablon()
gg = 9.81 * 0.55
for f0 in (int(FPS * 0.15), int(FPS * 1.35), int(FPS * 2.55)):
    for k in range(18):
        sol = k % 2 == 0
        bas = nokta(R.uniform(0.04, 0.30) if sol else R.uniform(0.70, 0.96), R.uniform(0.50, 0.78), one=0.6)
        hedef = nokta(R.uniform(0.28, 0.72), R.uniform(0.06, 0.36), one=0.25)
        T = R.uniform(0.95, 1.35)
        v = (hedef - bas) / T + Vector((0, 0, 0.5 * gg * T))
        ob = sablon.copy()
        sc.collection.objects.link(ob)
        s = R.uniform(0.85, 1.25)
        ob.scale = (s, s, s)
        gecik = f0 + R.randint(0, int(FPS * 0.5))
        n = int(T * FPS)
        ob.location = bas + Vector((0, 0, 60))
        ob.keyframe_insert("location", frame=1)
        ob.keyframe_insert("location", frame=max(2, gecik - 1))
        for kk in range(0, n + 1, 2):
            tt = kk / FPS
            ob.location = bas + v * tt + Vector((0, 0, -0.5 * gg * tt * tt))
            ob.rotation_euler = (v + Vector((0, 0, -gg * tt))).to_track_quat("X", "Z").to_euler()
            ob.keyframe_insert("location", frame=gecik + kk)
            ob.keyframe_insert("rotation_euler", frame=gecik + kk)
        son = (v + Vector((0, 0, -gg * T))).normalized()
        ob.location = hedef + son * 0.22
        ob.rotation_euler = son.to_track_quat("X", "Z").to_euler()
        ob.keyframe_insert("location", frame=gecik + n + 1)
        ob.keyframe_insert("rotation_euler", frame=gecik + n + 1)
        ob.location = hedef + son * 1.6       # driven in and gone: never a standing "spear" in the road
        ob.keyframe_insert("location", frame=gecik + n + 6)
        ad = ob.animation_data.action
        try:
            fcs = list(ad.fcurves)
        except AttributeError:
            fcs = [fc for lay in ad.layers for strip in lay.strips for cb in strip.channelbags for fc in cb.fcurves]
        for fc in fcs:
            for kp in fc.keyframe_points:
                kp.interpolation = "LINEAR"
            fc.keyframe_points[0].interpolation = "CONSTANT"
        OGELER.append(ob)

# ---------------------------------------------------------------- camera: small, eased move (no "behind" showing)
bpy.ops.object.camera_add()
cam = bpy.context.active_object
sc.camera = cam
cam.data.lens = 50
cam.data.sensor_fit = "VERTICAL"
mesafe = (H / 2) / math.tan(math.atan(cam.data.sensor_height / (2 * cam.data.lens)))
for f in range(1, FRAMES + 1, 2):
    u = (f - 1) / max(FRAMES - 1, 1)
    e2 = u * u * (3 - 2 * u)
    cam.location = (0.22 - 0.44 * e2, -mesafe * (0.88 - 0.08 * e2), 0.1 - 0.2 * e2)   # starts inside the picture: edges never show
    cam.rotation_euler = (math.radians(90 + 0.5 * e2), 0, math.radians(-0.4 + 0.8 * e2))
    cam.keyframe_insert("location", frame=f)
    cam.keyframe_insert("rotation_euler", frame=f)

# ---------------------------------------------------------------- bake the simulations once
os.makedirs(OUT, exist_ok=True)
son_kare = ONIZLEME or FRAMES
for f in range(1, son_kare + 1):     # stepping the frames fills the cloth caches
    sc.frame_set(f)


def cek(on_ek, kare=None):
    sc.render.filepath = OUT + "/" + on_ek
    if kare:
        sc.frame_set(kare)
        sc.render.filepath = OUT + f"/{on_ek}{kare:04d}.png"
        bpy.ops.render.render(write_still=True)
    else:
        bpy.ops.render.render(animation=True)


cek("a_", ONIZLEME or None)                 # pass A: everything
tut = bpy.data.materials.new("tut")         # pass B: only the 3D elements, on a transparent background
tut.use_nodes = True
tut.node_tree.nodes.clear()
tut.node_tree.links.new(tut.node_tree.nodes.new("ShaderNodeHoldout").outputs[0],
                        tut.node_tree.nodes.new("ShaderNodeOutputMaterial").inputs["Surface"])
for ob in (yuzey, arka):
    ob.data.materials[0] = tut
sc.render.film_transparent = True
cek("b_", ONIZLEME or None)
print("BLENDER BITTI", OUT)
