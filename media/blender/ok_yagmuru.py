"""Blender aksiyon sahnesi denemesi (20 Ara 2026, kullanıcı: "aksiyon sahneleri için blender denemesi yap").

Miryokefalon geçidi, 1176: dar vadide ilerleyen Bizans kolu (arabalar, mızraklar, kırmızı zemin üstünde altın haçlı
sancaklar), iki yamaçta Selçuklu okçuları (düz lacivert sancaklar), yamaçlardan kavis çizip kola inen ok yağmuru,
toz, gün batımı ışığı, yavaş ilerleyen kamera. Her şey koddan üretilir (model indirmeden); boyalı görünüm render
sonrasında media/blender/boya.py ile verilir.

Kullanım: blender -b -P ok_yagmuru.py -- <çıktı klasörü> [kare sayısı] [önizleme]
rossark-motion-skill: tek saat (kare numarası), her ok kendi tohumlu gecikmesi/hızıyla, ışınlanma yok,
oklar düşerken eğimleri yola göre döner (teğet), yere değince saplanıp kalır."""
import math
import random
import sys

import bpy
from mathutils import Vector

argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
OUT = argv[0] if argv else "/tmp/blender_ok"
FRAMES = int(argv[1]) if len(argv) > 1 else 120
PREVIEW = len(argv) > 2 and argv[2] == "1"
FPS = 24
R = random.Random(1176)

# ---------------------------------------------------------------- clean scene
bpy.ops.wm.read_factory_settings(use_empty=True)
sc = bpy.context.scene
sc.frame_start, sc.frame_end = 1, FRAMES
sc.render.fps = FPS
sc.render.resolution_x, sc.render.resolution_y = 1080, 1920
sc.render.resolution_percentage = 50 if PREVIEW else 100
for eng in ("BLENDER_EEVEE_NEXT", "BLENDER_EEVEE"):
    try:
        sc.render.engine = eng
        break
    except TypeError:
        continue
try:
    sc.eevee.taa_render_samples = 16 if PREVIEW else 48
except AttributeError:
    pass
sc.render.image_settings.file_format = "PNG"
sc.render.filepath = OUT.rstrip("/") + "/k_"
sc.view_settings.look = "None"


def mat(name, color, rough=0.8, emit=0.0):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    b = m.node_tree.nodes.get("Principled BSDF")
    b.inputs["Base Color"].default_value = (*color, 1)
    b.inputs["Roughness"].default_value = rough
    if emit:
        b.inputs["Emission Color"].default_value = (*color, 1)
        b.inputs["Emission Strength"].default_value = emit
    return m


M = {
    "kaya": mat("kaya", (0.42, 0.25, 0.15)), "kaya2": mat("kaya2", (0.30, 0.18, 0.11)),
    "yol": mat("yol", (0.62, 0.43, 0.26)), "bizans": mat("bizans", (0.38, 0.06, 0.07)),
    "zirh": mat("zirh", (0.45, 0.44, 0.42), 0.35), "ten": mat("cubbe", (0.33, 0.24, 0.16)),
    "selcuk": mat("selcuk", (0.10, 0.12, 0.26)), "ahsap": mat("ahsap", (0.28, 0.17, 0.09)),
    "ok": mat("ok", (0.16, 0.11, 0.07)), "tuy": mat("tuy", (0.85, 0.80, 0.70)),
    "altin": mat("altin", (0.85, 0.62, 0.18), 0.3), "lacivert": mat("lacivert", (0.06, 0.10, 0.30)),
}

# ---------------------------------------------------------------- terrain: a narrow pass along +Y
def height(x, y):
    floor = 0.0
    side = max(0.0, abs(x) - 4.0)
    ridge = side ** 1.35 * 0.9                              # slopes rise on both sides of the road
    ridge += 1.6 * math.sin(y * 0.11 + x * 0.05) + 0.9 * math.sin(y * 0.27 - x * 0.2)
    return floor + ridge * min(1.0, side / 2.0) + 0.15 * math.sin(x * 1.3 + y * 0.7)


def terrain():
    nx, ny, sx, sy = 120, 220, 0.5, 0.6
    verts, faces = [], []
    for j in range(ny):
        for i in range(nx):
            x, y = (i - nx / 2) * sx, (j - 30) * sy
            verts.append((x, y, height(x, y)))
    for j in range(ny - 1):
        for i in range(nx - 1):
            a = j * nx + i
            faces.append((a, a + 1, a + nx + 1, a + nx))
    me = bpy.data.meshes.new("arazi")
    me.from_pydata(verts, [], faces)
    me.update()
    ob = bpy.data.objects.new("arazi", me)
    sc.collection.objects.link(ob)
    for p in me.polygons:
        p.use_smooth = True
    me.materials.append(M["kaya"])
    me.materials.append(M["yol"])
    me.materials.append(M["kaya2"])
    for p in me.polygons:
        c = sum((me.vertices[v].co for v in p.vertices), Vector()) / len(p.vertices)
        p.material_index = 1 if abs(c.x) < 4.2 else (2 if (int(c.x * 3) + int(c.y * 2)) % 5 == 0 else 0)
    return ob


terrain()

# ---------------------------------------------------------------- figures (linked duplicates: cheap)
def piece(kind, loc, scale=1.0):
    if kind == "cyl":
        bpy.ops.mesh.primitive_cylinder_add(vertices=10, radius=0.5, depth=1, location=loc)
    elif kind == "cone":
        bpy.ops.mesh.primitive_cone_add(vertices=10, radius1=0.5, depth=1, location=loc)
    elif kind == "ball":
        bpy.ops.mesh.primitive_uv_sphere_add(segments=10, ring_count=6, radius=0.5, location=loc)
    else:
        bpy.ops.mesh.primitive_cube_add(size=1, location=loc)
    ob = bpy.context.active_object
    ob.scale = (scale, scale, scale) if isinstance(scale, (int, float)) else scale
    return ob


def build_template(name, robe, helmet, shield_mat, spear=True):
    parts = []
    body = piece("cone", (0, 0, 0.75), (0.42, 0.42, 1.5)); body.data.materials.append(robe); parts.append(body)
    head = piece("ball", (0, 0, 1.62), 0.32); head.data.materials.append(M["ten"]); parts.append(head)
    hel = piece("cone", (0, 0, 1.86), (0.3, 0.3, 0.32)); hel.data.materials.append(helmet); parts.append(hel)
    sh = piece("cyl", (0.28, 0.12, 1.05), (0.42, 0.42, 0.06)); sh.rotation_euler = (math.radians(90), 0, math.radians(80))
    sh.data.materials.append(shield_mat); parts.append(sh)
    if spear:
        sp = piece("cyl", (-0.25, 0, 1.6), (0.03, 0.03, 2.6)); sp.data.materials.append(M["ahsap"]); parts.append(sp)
    bpy.ops.object.select_all(action="DESELECT")
    for p in parts:
        p.select_set(True)
    bpy.context.view_layer.objects.active = parts[0]
    bpy.ops.object.join()
    ob = bpy.context.active_object
    ob.name = name
    ob.location = (0, -200, -50)   # template parked out of sight
    return ob


asker = build_template("bizansli", M["bizans"], M["zirh"], M["zirh"])
okcu = build_template("selcuklu", M["selcuk"], M["ahsap"], M["lacivert"], spear=False)


def place(template, loc, rot=0.0):
    ob = template.copy()
    sc.collection.objects.link(ob)
    ob.location = loc
    ob.rotation_euler = (0, 0, rot)
    return ob


# the Byzantine column marching away from the camera along +Y
kol = []
for row in range(70):
    for col in range(4):
        x = (col - 1.5) * 1.05 + R.uniform(-0.18, 0.18)
        y = 6 + row * 1.25 + R.uniform(-0.2, 0.2)
        kol.append(place(asker, (x, y, height(x, y)), math.radians(R.uniform(-8, 8))))

# ox carts and a siege frame inside the column
for k in range(7):
    y = 14 + k * 11
    cart = piece("cube", (2.0 if k % 2 else -2.0, y, 0.9), (1.4, 2.4, 0.8)); cart.data.materials.append(M["ahsap"])
    for dx in (-0.8, 0.8):
        w = piece("cyl", (cart.location.x + dx, y, 0.45), (0.45, 0.45, 0.12))
        w.rotation_euler = (0, math.radians(90), 0); w.data.materials.append(M["ahsap"])
frame = piece("cube", (0, 40, 3.2), (0.25, 0.25, 6)); frame.data.materials.append(M["ahsap"])
arm = piece("cube", (0, 40.5, 5.8), (0.2, 4.5, 0.2)); arm.rotation_euler = (math.radians(25), 0, 0); arm.data.materials.append(M["ahsap"])


def banner(loc, cloth, mark=None, h=4.2):
    pole = piece("cyl", (loc[0], loc[1], loc[2] + h / 2), (0.05, 0.05, h)); pole.data.materials.append(M["ahsap"])
    bpy.ops.mesh.primitive_plane_add(size=1, location=(loc[0] + 0.55, loc[1], loc[2] + h - 0.6))
    fl = bpy.context.active_object
    fl.scale = (1.1, 1, 0.8); fl.rotation_euler = (math.radians(90), 0, 0)
    bpy.ops.object.modifier_add(type="SUBSURF"); fl.modifiers[-1].levels = 3
    wave = fl.modifiers.new("dalga", "WAVE")      # the cloth ripples in the wind
    wave.height, wave.width, wave.speed, wave.narrowness = 0.12, 0.6, 0.18, 1.2
    wave.use_normal = True
    fl.data.materials.append(cloth)
    if mark == "hac":   # Byzantine: a gold cross on the red field
        for sx, sz in ((0.12, 0.55), (0.45, 0.12)):
            bpy.ops.mesh.primitive_plane_add(size=1, location=(fl.location.x, fl.location.y - 0.02, fl.location.z))
            c = bpy.context.active_object
            c.scale = (sx, 1, sz); c.rotation_euler = (math.radians(90), 0, 0); c.data.materials.append(M["altin"])


for y in (12, 30, 52, 74):
    banner((R.choice((-2.2, 2.2)), y, 0.0), M["bizans"], "hac")

# Seljuk archers along both ridges, facing the road
okcular = []
for side in (-1, 1):
    for k in range(26):
        y = 4 + k * 3.2 + R.uniform(-0.6, 0.6)
        x = side * R.uniform(11.5, 15.0)
        z = height(x, y)
        okcular.append(place(okcu, (x, y, z), math.radians(90 if side < 0 else -90)))
    for y in (10, 34, 60):
        x = side * 13.5
        banner((x, y, height(x, y)), M["lacivert"], None, 3.6)

# ---------------------------------------------------------------- arrow volley (keyframed arcs)
bpy.ops.mesh.primitive_cylinder_add(vertices=6, radius=0.025, depth=1.3, location=(0, -210, -50))
ok_t = bpy.context.active_object
ok_t.data.materials.append(M["ok"])
ok_t.rotation_euler = (0, math.radians(90), 0)
bpy.ops.object.transform_apply(rotation=True)          # shaft along local +X
bpy.ops.mesh.primitive_cone_add(vertices=6, radius1=0.06, depth=0.18, location=(0.72, -210, -50))
uc = bpy.context.active_object
uc.rotation_euler = (0, math.radians(90), 0)
uc.data.materials.append(M["zirh"])
bpy.ops.mesh.primitive_plane_add(size=0.22, location=(-0.6, -210, -50))
tuy = bpy.context.active_object
tuy.data.materials.append(M["tuy"])
for o in (ok_t, uc, tuy):
    o.select_set(True)
bpy.context.view_layer.objects.active = ok_t
bpy.ops.object.join()
ok_t = bpy.context.active_object

g = 9.81
volleys = [(int(FPS * 0.3), 0.6), (int(FPS * 1.6), 0.6), (int(FPS * 2.9), 0.5)]
for f0, spread in volleys:
    for a in okcular[::2]:
        start = Vector(a.location) + Vector((0, 0, 1.8))
        target = Vector((R.uniform(-2.5, 2.5), a.location.y + R.uniform(2, 14), 0))
        target.z = height(target.x, target.y)
        T = R.uniform(1.15, 1.6) * (1 - spread * 0.2)       # flight time, seeded per arrow
        v = (target - start) / T
        v.z += 0.5 * g * T                                    # ballistic launch velocity
        ob = ok_t.copy()
        sc.collection.objects.link(ob)
        delay = f0 + R.randint(0, int(FPS * 0.5))
        n = int(T * FPS)
        ob.hide_render = True
        ob.keyframe_insert("hide_render", frame=1)
        ob.hide_render = False
        ob.keyframe_insert("hide_render", frame=delay)
        for k in range(0, n + 1, 2):
            t = k / FPS
            pos = start + v * t + Vector((0, 0, -0.5 * g * t * t))
            vel = v + Vector((0, 0, -g * t))
            ob.location = pos
            ob.rotation_euler = vel.to_track_quat("X", "Z").to_euler()   # arrow points along its flight
            ob.keyframe_insert("location", frame=delay + k)
            ob.keyframe_insert("rotation_euler", frame=delay + k)
        # stuck in the ground: stays where it landed, slightly sunk
        ob.location = target + (v + Vector((0, 0, -g * T))).normalized() * 0.35
        ob.keyframe_insert("location", frame=delay + n + 1)

# ---------------------------------------------------------------- dust and light
bpy.ops.mesh.primitive_cube_add(size=1, location=(0, 40, 2.5))
toz = bpy.context.active_object
toz.scale = (14, 90, 5)
tm = bpy.data.materials.new("toz"); tm.use_nodes = True
nt = tm.node_tree; nt.nodes.clear()
out = nt.nodes.new("ShaderNodeOutputMaterial")
vol = nt.nodes.new("ShaderNodeVolumePrincipled")
vol.inputs["Color"].default_value = (0.85, 0.55, 0.32, 1)
vol.inputs["Density"].default_value = 0.035
nt.links.new(vol.outputs[0], out.inputs["Volume"])
toz.data.materials.append(tm)

world = bpy.data.worlds.new("dunya"); sc.world = world; world.use_nodes = True
bg = world.node_tree.nodes.get("Background")
bg.inputs["Color"].default_value = (0.95, 0.52, 0.28, 1)
bg.inputs["Strength"].default_value = 0.9

bpy.ops.object.light_add(type="SUN", location=(0, 0, 30))
gunes = bpy.context.active_object
gunes.data.energy = 4.5
gunes.data.color = (1.0, 0.72, 0.45)
gunes.rotation_euler = (math.radians(72), 0, math.radians(200))   # low sun behind the pass

# ---------------------------------------------------------------- camera: slow dolly over the column + tiny shake
bpy.ops.object.camera_add()
cam = bpy.context.active_object
sc.camera = cam
cam.data.lens = 24
for f in range(1, FRAMES + 1, 4):
    u = (f - 1) / max(FRAMES - 1, 1)
    e = u * u * (3 - 2 * u)                                  # ease in-out
    cam.location = (3.5 - 2.0 * e + 0.06 * math.sin(f * 0.9), -6 + 9 * e, 5.5 + 1.5 * e + 0.05 * math.sin(f * 1.3))
    look = Vector((0, 30 + 8 * e, 3.5)) - Vector(cam.location)
    cam.rotation_euler = look.to_track_quat("-Z", "Y").to_euler()
    cam.keyframe_insert("location", frame=f)
    cam.keyframe_insert("rotation_euler", frame=f)

if PREVIEW:
    sc.frame_set(int(FPS * 2.2))
    sc.render.filepath = OUT.rstrip("/") + "/onizleme.png"
    bpy.ops.render.render(write_still=True)
else:
    bpy.ops.render.render(animation=True)
print("BLENDER BITTI", OUT)
