"""Boyalı resimden gerçek 3B aksiyon çekimi (20 Ara 2026, kullanıcı: "aksiyon sahneleri için blender denemesi").

Kanalın boyalı resmi (FLUX) ve derinlik haritası (Depth Anything) Blender'da yoğun bir yüzeye dönüşür: yakın yerler
kameraya doğru çıkar, uzaklar geride kalır. Resim kendi renginde (ışıksız) görünür, yani çizim tarzı değişmez.
Önüne gerçek 3B oklar uçar: iki yamaçtan kavis çizerek gelir, uçarken yönleri yörüngeye döner, yere saplanıp kalır.
Kamera yavaşça ilerler ve hafifçe yana kayar, böylece resim derinlikle açılır (gerçek paralaks).

Kullanım: blender -b -P boyali_3b.py -- <resim.png> <derinlik.png> <çıktı klasörü> [kare] [önizleme 1]
rossark-motion-skill: tek saat, tohumlu gecikme/hız, ease-in-out kamera, ışınlanma yok, nesne birden belirmez."""
import math
import random
import sys

import bpy
from mathutils import Vector

a = sys.argv[sys.argv.index("--") + 1:]
IMG, DEP, OUT = a[0], a[1], a[2].rstrip("/")
FRAMES = int(a[3]) if len(a) > 3 else 120
PREVIEW = len(a) > 4 and a[4] == "1"
FPS = 24
R = random.Random(1176)
W, H = 9.0, 16.0          # the picture plane, 9:16 like the video
DERIN = 5.5               # how far the nearest parts come out of the picture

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
    sc.eevee.taa_render_samples = 16 if PREVIEW else 32
except AttributeError:
    pass
sc.view_settings.view_transform = "Standard"      # keep the painting's own colours
sc.view_settings.look = "None"
sc.render.image_settings.file_format = "PNG"
try:
    sc.render.use_motion_blur = True          # fast arrows streak a little, like a real camera
    sc.render.motion_blur_shutter = 0.6
except AttributeError:
    pass
sc.render.filepath = OUT + "/k_"

# ---------------------------------------------------------------- the painting as a relief
bpy.ops.mesh.primitive_plane_add(size=1, location=(0, 0, 0))
yuzey = bpy.context.active_object
yuzey.scale = (W, H, 1)
bpy.ops.object.transform_apply(scale=True)
yuzey.rotation_euler = (math.radians(90), 0, 0)    # stands up, faces -Y (the camera)
bpy.ops.object.mode_set(mode="EDIT")
bpy.ops.mesh.subdivide(number_cuts=180)
bpy.ops.object.mode_set(mode="OBJECT")
yuzey.data.uv_layers.active  # plane keeps its 0..1 UVs

resim = bpy.data.images.load(IMG)
derin = bpy.data.images.load(DEP)
derin.colorspace_settings.name = "Non-Color"
tx = bpy.data.textures.new("derinlik", "IMAGE")
tx.image = derin
tx.extension = "EXTEND"
d = yuzey.modifiers.new("derinlik", "DISPLACE")
d.texture = tx
d.texture_coords = "UV"
d.direction = "Z"          # local Z = towards the camera once the plane stands up
d.strength = DERIN
d.mid_level = 0.0
sm = yuzey.modifiers.new("yumusak", "SMOOTH")
sm.iterations = 4

m = bpy.data.materials.new("resim")
m.use_nodes = True
nt = m.node_tree
nt.nodes.clear()
o = nt.nodes.new("ShaderNodeOutputMaterial")
e = nt.nodes.new("ShaderNodeEmission")
t = nt.nodes.new("ShaderNodeTexImage")
t.image = resim
t.extension = "EXTEND"
nt.links.new(t.outputs["Color"], e.inputs["Color"])
e.inputs["Strength"].default_value = 1.0
nt.links.new(e.outputs[0], o.inputs["Surface"])
yuzey.data.materials.append(m)

# behind everything: the same painting, far and big, so no gap shows at the edges when the camera moves
bpy.ops.mesh.primitive_plane_add(size=1, location=(0, 14, 0))
arka = bpy.context.active_object
arka.scale = (W * 2.6, H * 2.6, 1)
arka.rotation_euler = (math.radians(90), 0, 0)
arka.data.materials.append(m)

world = bpy.data.worlds.new("dunya")
sc.world = world
world.use_nodes = True
world.node_tree.nodes["Background"].inputs["Color"].default_value = (0.9, 0.55, 0.3, 1)


def plane_point(u, v):
    """World point on the relief for picture coords u (0 left..1 right), v (0 bottom..1 top)."""
    px, py = int(u * (derin.size[0] - 1)), int(v * (derin.size[1] - 1))
    i = (py * derin.size[0] + px) * derin.channels
    dval = derin.pixels[i]
    return Vector(((u - 0.5) * W, -dval * DERIN, (v - 0.5) * H))


# ---------------------------------------------------------------- arrows
def ok_sablon():
    bpy.ops.mesh.primitive_cylinder_add(vertices=6, radius=0.018, depth=1.0, location=(0, 0, -60))
    sap = bpy.context.active_object
    sap.rotation_euler = (0, math.radians(90), 0)
    bpy.ops.object.transform_apply(rotation=True)
    bpy.ops.mesh.primitive_cone_add(vertices=6, radius1=0.045, depth=0.14, location=(0.56, 0, -60))
    uc = bpy.context.active_object
    uc.rotation_euler = (0, math.radians(90), 0)
    bpy.ops.object.transform_apply(rotation=True)
    parts = [sap, uc]
    for ang in (0, 120, 240):   # three feathers
        bpy.ops.mesh.primitive_plane_add(size=1, location=(-0.42, 0, -60))
        f = bpy.context.active_object
        f.scale = (0.16, 0.05, 1)
        f.rotation_euler = (math.radians(ang), 0, 0)
        parts.append(f)
    mm = bpy.data.materials.new("ok")   # flat dark ink, like the painting's own outlines (no CG shading)
    mm.use_nodes = True
    mn = mm.node_tree
    mn.nodes.clear()
    mo = mn.nodes.new("ShaderNodeOutputMaterial")
    me_ = mn.nodes.new("ShaderNodeEmission")
    me_.inputs["Color"].default_value = (0.055, 0.035, 0.022, 1)
    me_.inputs["Strength"].default_value = 1.0
    mn.links.new(me_.outputs[0], mo.inputs["Surface"])
    bpy.ops.object.select_all(action="DESELECT")
    for p in parts:
        p.select_set(True)
        p.data.materials.append(mm)
    bpy.context.view_layer.objects.active = sap
    bpy.ops.object.join()
    ok = bpy.context.active_object
    for v in ok.data.vertices:          # put the geometry around the object's own origin (shaft along +X)
        v.co -= Vector((0, 0, 0))
    bpy.ops.object.origin_set(type="ORIGIN_GEOMETRY", center="BOUNDS")
    me = ok.data
    c = sum((v.co for v in me.vertices), Vector()) / len(me.vertices)
    for v in me.vertices:
        v.co -= c
    ok.location = (0, 0, -60)
    return ok


sablon = ok_sablon()
bpy.ops.object.light_add(type="SUN", location=(0, -20, 20))
gun = bpy.context.active_object
gun.data.energy = 3.0
gun.data.color = (1.0, 0.78, 0.55)
gun.rotation_euler = (math.radians(55), 0, math.radians(20))

g = 9.81
for dalga, f0 in enumerate((int(FPS * 0.2), int(FPS * 1.5), int(FPS * 2.8))):
    for k in range(26):
        sol = k % 2 == 0
        start = Vector((-W * 0.85 if sol else W * 0.85, R.uniform(-DERIN - 5.0, -DERIN - 1.5), H * R.uniform(0.35, 0.6)))
        hedef = plane_point(R.uniform(0.18, 0.82), R.uniform(0.08, 0.42)) + Vector((0, -0.3, 0))   # the road and the column
        T = R.uniform(1.0, 1.45)
        v = (hedef - start) / T
        v.z += 0.5 * g * T * 0.55            # a flatter arc than real gravity reads better on screen
        gg = g * 0.55
        ob = sablon.copy()
        sc.collection.objects.link(ob)
        s = R.uniform(0.9, 1.35)   # nearer arrows a little bigger
        ob.scale = (s, s * 1.5, s * 1.5)
        gecik = f0 + R.randint(0, int(FPS * 0.45))
        n = int(T * FPS)
        ob.location = start + Vector((0, 0, 60))           # waits far above the frame until its moment
        ob.keyframe_insert("location", frame=1)
        ob.keyframe_insert("location", frame=max(2, gecik - 1))
        for kk in range(0, n + 1, 2):
            tt = kk / FPS
            ob.location = start + v * tt + Vector((0, 0, -0.5 * gg * tt * tt))
            hiz = v + Vector((0, 0, -gg * tt))
            ob.rotation_euler = hiz.to_track_quat("X", "Z").to_euler()
            ob.keyframe_insert("location", frame=gecik + kk)
            ob.keyframe_insert("rotation_euler", frame=gecik + kk)
        son = v + Vector((0, 0, -gg * T))
        ob.location = hedef + son.normalized() * 0.25      # stuck in the ground
        ob.rotation_euler = son.to_track_quat("X", "Z").to_euler()
        ob.keyframe_insert("location", frame=gecik + n + 1)
        ob.keyframe_insert("rotation_euler", frame=gecik + n + 1)

for ob in sc.objects:
    if ob.animation_data and ob.animation_data.action and ob.name.startswith("Cylinder"):
        try:
            fcs = ob.animation_data.action.fcurves
        except AttributeError:   # Blender 5: layered actions
            fcs = [fc for lay in ob.animation_data.action.layers for st in lay.strips
                   for cb in st.channelbags for fc in cb.fcurves]
        for fc in fcs:
            for kp in fc.keyframe_points:
                kp.interpolation = "LINEAR"
            if fc.keyframe_points:
                fc.keyframe_points[0].interpolation = "CONSTANT"

# ---------------------------------------------------------------- dust drifting in front of the column
bpy.ops.mesh.primitive_cube_add(size=1, location=(0, -DERIN - 1.0, -H * 0.32))
toz = bpy.context.active_object
toz.scale = (W * 1.2, 3, H * 0.22)
tm = bpy.data.materials.new("toz")
tm.use_nodes = True
tn = tm.node_tree
tn.nodes.clear()
to = tn.nodes.new("ShaderNodeOutputMaterial")
vol = tn.nodes.new("ShaderNodeVolumePrincipled")
vol.inputs["Color"].default_value = (0.95, 0.68, 0.42, 1)
vol.inputs["Density"].default_value = 0.05
tn.links.new(vol.outputs[0], to.inputs["Volume"])
toz.data.materials.append(tm)

# ---------------------------------------------------------------- camera: slow dolly in + a little sideways
bpy.ops.object.camera_add()
cam = bpy.context.active_object
sc.camera = cam
cam.data.lens = 50
cam.data.sensor_fit = "VERTICAL"
mesafe = (H / 2) / math.tan(math.atan(cam.data.sensor_height / (2 * cam.data.lens)))
for f in range(1, FRAMES + 1, 2):
    u = (f - 1) / max(FRAMES - 1, 1)
    e2 = u * u * (3 - 2 * u)
    cam.location = (0.9 - 1.8 * e2, -mesafe * (0.98 - 0.18 * e2), 0.4 - 0.6 * e2)
    cam.rotation_euler = (math.radians(90 + 1.5 * e2), 0, math.radians(-1.2 + 2.4 * e2))
    cam.keyframe_insert("location", frame=f)
    cam.keyframe_insert("rotation_euler", frame=f)

if len(a) > 4 and a[4] == "2":
    exec(open("/private/tmp/claude-501/s/995152417216/scratchpad/blender/dbg.py").read())
elif PREVIEW:
    sc.frame_set(int(FPS * 1.2))
    sc.render.filepath = OUT + "/onizleme.png"
    bpy.ops.render.render(write_still=True)
else:
    bpy.ops.render.render(animation=True)
print("BLENDER BITTI", OUT)
