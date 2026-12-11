"""
蓝光中学 3D 校园 —— Blender 建模脚本
用法（二选一）：
  1) 命令行： blender --background --python build_blender.py
  2) Blender 里打开 Scripting 工作区，Open 本文件后 Run Script
运行后在脚本同目录生成 campus.blend 和 campus_from_blender.glb。
坐标：x=东，y=北，z=上（米）。布局依据航拍视频 + 实拍照片。
"""
import bpy, math, os, random
random.seed(20261211)
OUT = os.path.dirname(os.path.abspath(__file__)) if "__file__" in globals() else os.getcwd()

# ---------- clear scene ----------
bpy.ops.object.select_all(action="SELECT")
bpy.ops.object.delete()
for coll in (bpy.data.meshes, bpy.data.curves, bpy.data.cameras, bpy.data.lights):
    pass

_mats = {}
def mat(name, rgb, rough=0.9, metallic=0.0):
    if name in _mats:
        return _mats[name]
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    bsdf = m.node_tree.nodes["Principled BSDF"]
    bsdf.inputs["Base Color"].default_value = (*rgb, 1.0)
    bsdf.inputs["Roughness"].default_value = rough
    bsdf.inputs["Metallic"].default_value = metallic
    _mats[name] = m
    return m

def C(h):
    return tuple(int(h[i:i+2], 16) / 255 for i in (0, 2, 4))

BRICK = mat("brick", C("a35f49")); BRICK2 = mat("brick2", C("a86a52"))
GLASS = mat("glass", C("3d5568"), 0.25, 0.35); ROOF = mat("roof", C("8d8d89"))
TRIM = mat("trim", C("7c4a3a")); GOLD = mat("gold", C("c9a24d"), 0.35, 0.6)
RED = mat("red", C("c22e22"), 0.6); GREEN = mat("green", C("4d7a3e"))
DARK = mat("dark", C("232a33"), 0.6); WHITE = mat("white", C("f0f0ea"))

def box(name, x, z_south, h_center, w, d, h, material, ry=0):
    """x=east, z_south=south-positive (Three.js convention), converted to Blender y=-z."""
    bpy.ops.mesh.primitive_cube_add(size=1, location=(x, -z_south, h_center))
    o = bpy.context.active_object
    o.name = name
    o.dimensions = (w, d, h)
    o.rotation_euler[2] = -ry
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    if material:
        o.data.materials.append(material)
    return o

def cyl(name, x, z_south, h_center, r, h, material, vertices=16):
    bpy.ops.mesh.primitive_cylinder_add(vertices=vertices, radius=r, depth=h,
                                        location=(x, -z_south, h_center))
    o = bpy.context.active_object; o.name = name
    if material: o.data.materials.append(material)
    return o

def sphere(name, x, z_south, h_center, r, material, sz=1.0):
    bpy.ops.mesh.primitive_uv_sphere_add(radius=r, location=(x, -z_south, h_center))
    o = bpy.context.active_object; o.name = name; o.scale.z = sz
    bpy.ops.object.shade_smooth()
    if material: o.data.materials.append(material)
    return o

def cone(name, x, z_south, h_center, r, h, material, vertices=16):
    bpy.ops.mesh.primitive_cone_add(vertices=vertices, radius1=r, radius2=0, depth=h,
                                    location=(x, -z_south, h_center))
    o = bpy.context.active_object; o.name = name
    if material: o.data.materials.append(material)
    return o

def prism_roof(name, x, z_south, base_h, w, d, h, material, ry=0):
    """Pitched roof via a rotated, squashed cube trick is ugly; build mesh directly."""
    hw, hd = w / 2, d / 2
    verts = [(-hw, -hd, 0), (hw, -hd, 0), (hw, hd, 0), (-hw, hd, 0),
             (-hw, 0, h), (hw, 0, h)]
    faces = [(0, 1, 5, 4), (3, 2, 5, 4), (0, 4, 3), (1, 2, 5), (0, 3, 2, 1)]
    me = bpy.data.meshes.new(name)
    me.from_pydata(verts, [], faces); me.update()
    o = bpy.data.objects.new(name, me)
    o.location = (x, -z_south, base_h); o.rotation_euler[2] = -ry
    bpy.context.collection.objects.link(o)
    if material: me.materials.append(material)
    return o

def building(name, x, z, w, d, floors, base=BRICK):
    h = floors * 3.6
    box(name, x, z, h / 2, w, d, h, base)
    box(name + "_slab", x, z, h + 0.25, w + 0.7, d + 0.7, 0.55, TRIM)
    for f in range(floors):  # window strips
        y = f * 3.6 + 2.1
        if w >= d:
            box(f"{name}_win{f}s", x, z + d / 2 + 0.06, y, w * 0.88, 0.12, 1.5, GLASS)
            box(f"{name}_win{f}n", x, z - d / 2 - 0.06, y, w * 0.88, 0.12, 1.5, GLASS)
        else:
            box(f"{name}_win{f}e", x + w / 2 + 0.06, z, y, 0.12, d * 0.88, 1.5, GLASS)
            box(f"{name}_win{f}w", x - w / 2 - 0.06, z, y, 0.12, d * 0.88, 1.5, GLASS)

def text_obj(name, body, x, z_south, h, size, material):
    bpy.ops.object.text_add(location=(x, -z_south, h), rotation=(math.pi / 2, 0, 0))
    o = bpy.context.active_object; o.name = name
    o.data.body = body; o.data.size = size
    o.data.align_x = "CENTER"; o.data.align_y = "CENTER"
    o.data.extrude = 0.18
    if material: o.data.materials.append(material)
    return o

def tree(x, z, s=1.0):
    cyl("trunk_white", x, z, 0.62 * s, 0.38 * s, 1.25 * s, WHITE, 8)
    cyl("trunk", x, z, 2.3 * s, 0.28 * s, 4.6 * s, mat("bark", C("4a3a30")), 8)
    sphere("canopy", x, z, 6.7 * s, 2.9 * s,
           mat("leaf" + random.choice("abcd"),
               C(random.choice(["4d7a3e", "5c8a45", "3f7040", "6b9a4e"]))), 0.95)

# ---------- ground & surfaces ----------
box("campus_ground", 0, 0, -0.3, 470, 380, 0.6, mat("lawn", C("86a86b")))
box("plaza", 0, 8, 0.04, 118, 96, 0.12, mat("plaza_tile", C("c2c5c7")))
box("avenue", 0, 118, 0.05, 17, 128, 0.12, mat("road", C("9b9b97")))
box("avenue_line", 0, 118, 0.12, 0.5, 128, 0.06, mat("yellow", C("c8a83c")))
box("garden_w", -56, 118, 0.03, 64, 104, 0.1, mat("garden", C("74a05a")))
box("garden_e", 56, 118, 0.03, 64, 104, 0.1, mat("garden", C("74a05a")))
box("garden_n", 0, -118, 0.04, 86, 52, 0.1, mat("garden_n", C("6f9a55")))
box("track", 152, -118, 0.05, 158, 98, 0.12, mat("track_red", C("b84a38")))
box("football", 152, -118, 0.14, 118, 62, 0.1, mat("field", C("3f8f4f")))
box("basketball", 146, 18, 0.05, 64, 54, 0.12, mat("court", C("a8503c")))

# ---------- main building ----------
building("main_west", -42, -64, 54, 20, 6)
building("main_east", 42, -64, 54, 20, 6)
box("main_glass", 0, -64, 11.75, 30, 22, 23.5, GLASS)
box("main_crown", 0, -64, 24.1, 32, 24, 1.2, TRIM)
sphere("golden_dome", 0, -64, 24.6, 6.2, GOLD, 0.72)
box("entrance_canopy", 0, -49.5, 5.2, 26, 7, 0.35, mat("canopy_glass", C("bcd2dd"), 0.2))
for dx in (-9, -3, 3, 9):
    sphere("lantern", dx, -47.5, 4.1, 1.05, RED, 0.85)
for sx in (-42, 42):
    box("pergola_beam", sx, -55.5, 25.3, 52, 1.1, 0.9, TRIM)
    for i in range(5):
        box("pergola_post", sx - 24 + i * 12, -55.5, 23.4, 0.8, 0.8, 3.4, TRIM)
text_obj("roof_letters", "蓝 光 中 学", 0, -55, 29.5, 7.5, mat("letters", C("5a3a34"), 0.6))
text_obj("slogan_e", "教育改变命运", 42, -53.6, 13.5, 3.0, GOLD)
text_obj("slogan_w", "文化铸造思想", -42, -53.6, 13.5, 3.0, GOLD)

# ---------- west teaching + dorms ----------
for i, (x, z, d) in enumerate([(-98, -38, 66), (-132, -38, 66), (-98, 32, 52), (-132, 32, 52)]):
    building(f"teaching_w{i}", x, z, 16, d, 4)
    box(f"blue_banner{i}", x + 8.2, z, 4.6, 0.3, d - 8, 1.8, mat("banner_blue", C("2e7fc2"), 0.7))
for z in (-38, 32):
    box("corridor_bridge", -115, z, 7.4, 20, 10, 1.1, BRICK)
    box("corridor_bridge2", -115, z, 14.6, 20, 10, 1.1, BRICK)
text_obj("ziqiang", "自强楼", -89.4, -70, 10, 3.0, mat("sign_blue", C("1d4e9e"), 0.6))
PINK = mat("pink_roof", C("c65b74"), 0.75)
for i, (x, z) in enumerate([(-176, -142), (-176, -112), (-176, -82), (-140, -142)]):
    building(f"dorm{i}", x, z, 54, 15, 5, BRICK2)
    prism_roof(f"dorm_roof{i}", x, z, 18.2, 55, 16.5, 3.4, PINK)
building("dorm_w", -196, -30, 15, 60, 5, BRICK2)
prism_roof("dorm_w_roof", -196, -30, 18.2, 61, 16.5, 3.4, PINK, math.pi / 2)

# ---------- east teaching + arched halls ----------
building("teaching_e1", 98, -38, 16, 60, 4)
building("teaching_e2", 98, 28, 16, 44, 4)
building("teaching_e3", 140, 58, 44, 15, 4)
for i, (x, z, w, d) in enumerate([(140, -58, 38, 22), (140, -28, 38, 20)]):
    building(f"hall{i}", x, z, w, d, 2, BRICK)
    prism_roof(f"hall_roof{i}", x, z, 7.4, w, d, 4.5, mat("arch_roof", C("b9c4c6"), 0.5))

# ---------- gate ----------
box("gate_sign_wall", -26, 184, 2.3, 46, 1.6, 4.6, DARK)
text_obj("gate_name", "蓝 光 中 学", -26, 185.2, 2.4, 3.6, GOLD)
hedge = cyl("gate_hedge", -26, 193, 0.65, 7.5, 1.3, GREEN, 24)
hedge.scale.x = 3.6
building("guard_house", 38, 180, 10, 8, 1, BRICK)
SAIL = mat("sail_white", C("f4f1e6"), 0.65)
for x, z, s in [(12, 182, 1), (21, 178, 1.25), (30, 182, 1)]:
    cyl("canopy_pole", x, z, 4.5, 0.26, 9, mat("pole", C("d8dde0"), 0.4), 10)
    cone("canopy_sail", x, z, 10.6, 7.5 * s, 4.6, SAIL, 4)

# ---------- plaza details ----------
cyl("globe_base", 0, 60, 0.55, 5.0, 1.1, DARK, 20)
cyl("globe_pole", 0, 60, 4.2, 0.85, 6.4, mat("steel", C("8b949c"), 0.4), 12)
sphere("globe", 0, 60, 10.4, 3.1, mat("globe_blue", C("2e6fb0"), 0.45))
for z in (34, 12, -10, -30):
    box("bust_base", -52, z, 0.95, 1.7, 1.7, 1.9, DARK)
    sphere("bust", -52, z, 2.55, 0.62, DARK, 1.1)
    box("lamp_pillar", -56, z + 5, 2.8, 0.55, 0.55, 5.6, DARK)
    box("lamp_gold", -56, z + 5, 3.6, 0.62, 0.62, 3.4, GOLD)
for i in range(6):
    box("pingpong", 50, 38 - i * 13, 0.85, 2.8, 1.6, 0.16, mat("table_blue", C("2456a8"), 0.55))
for z in (150, 112, 76):
    box("red_banner", 0, z, 7.6, 30, 0.15, 1.7, RED)

# ---------- garden stone & sails ----------
sphere("inscribed_stone", -44, 96, 2.0, 2.4, mat("stone", C("cfd0c8"), 0.95), 1.25)
cone("sail_red", -30, 128, 5, 3.2, 10, RED, 3)
cone("sail_yellow", -36, 124, 3.8, 2.4, 7.5, mat("sail_yellow", C("e0a52e"), 0.6), 3)

# ---------- colourful flags over avenue ----------
flag_mats = [mat(f"flag{i}", C(c), 0.8)
             for i, c in enumerate(["e84a5f", "f2c230", "3fa7d6", "59c135", "f27bb5"])]
for zi, z in enumerate(range(66, 175, 6)):
    for i in range(13):
        x = -13 + i * (26 / 12)
        y = 8.0 - math.sin(i / 12 * math.pi) * 1.1
        box("flag", x, z, y, 1.1, 0.06, 1.15, flag_mats[(i + zi) % 5])

# ---------- trees ----------
pts = []
for z in range(64, 177, 11):
    pts += [(-13.5, z, 1), (13.5, z, 1)]
for z in range(-34, 51, 12):
    pts += [(-63, z, .95), (63, z, .95)]
for _ in range(110):
    side = random.choice([-1, 1])
    pts.append((side * (26 + random.random() * 58), 62 + random.random() * 112, .8 + random.random() * .5))
for _ in range(55):
    pts.append((-72 + random.random() * 144, -146 + random.random() * 52, .8 + random.random() * .5))
for _ in range(44):
    a = random.random() * 2 * math.pi
    pts.append((152 + math.cos(a) * 90, -118 + math.sin(a) * 60, .85))
for x, z, s in pts:
    tree(x, z, s)

# ---------- surrounding towers ----------
for i in range(9):
    building(f"tower_n{i}", -210 + i * 52, -228, 38, 20, 13 + (i * 7) % 6,
             mat("tower_beige", C("c9b394")) if i % 2 else mat("tower_grey", C("b7b3ac")))
for i in range(5):
    building(f"tower_e{i}", 268, -160 + i * 72, 20, 40, 12 + (i * 5) % 6, mat("tower_beige", C("c9b394")))
for i in range(5):
    building(f"tower_w{i}", -268, -140 + i * 72, 20, 40, 11 + (i * 3) % 6, mat("tower_beige", C("c9b394")))

# ---------- sun + camera ----------
bpy.ops.object.light_add(type="SUN", location=(220, -160, 300))
sun = bpy.context.active_object
sun.data.energy = 3.0
sun.rotation_euler = (math.radians(52), 0, math.radians(215))
bpy.ops.object.camera_add(location=(215, -335, 195))
cam = bpy.context.active_object
cam.rotation_euler = (math.radians(62), 0, math.radians(180 - 33))
bpy.context.scene.camera = cam
bpy.context.scene.render.engine = "BLENDER_EEVEE_NEXT" if hasattr(
    bpy.context.scene, "eevee") else bpy.context.scene.render.engine

# ---------- save + export ----------
blend_path = os.path.join(OUT, "campus.blend")
bpy.ops.wm.save_as_mainfile(filepath=blend_path)
try:
    bpy.ops.export_scene.gltf(filepath=os.path.join(OUT, "campus_from_blender.glb"),
                              export_format="GLB")
except Exception as e:
    print("GLB export skipped:", e)
print("Saved:", blend_path, "objects:", len(bpy.data.objects))
