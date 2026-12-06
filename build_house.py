"""LOKAL A2 - builds the 3D model in Blender from plan_dom.json.

How to use (Blender 4.2+):
  A) In Blender: Scripting tab -> Open -> build_house.py -> Run Script.
     plan_dom.json must sit next to the .py file (or set PLAN_PATH below).
  B) From the command line (builds, saves dom.blend and renders previews):
     blender -b -P build_house.py -- --save dom.blend --render renders

Running it again rebuilds the model (the LOKAL_A2 collection is deleted and recreated),
so geometry changes are made in plan_dom.json, and furniture/materials go in other collections.

Plan coordinates: X right, Y down the drawing  ->  Blender: X = x, Y = -y, Z up.
"""
import json
import math
import os
import sys

import bmesh
import bpy
from mathutils import Vector

PLAN_PATH = ""          # leave empty = plan_dom.json next to this script
ROOT = "LOKAL_A2"


# ----------------------------------------------------------------------------- input

def plan_path():
    if PLAN_PATH:
        return PLAN_PATH
    cands = []
    try:
        cands.append(os.path.join(os.path.dirname(os.path.abspath(__file__)), "plan_dom.json"))
    except NameError:
        pass
    for t in bpy.data.texts:                       # script opened in the Text Editor
        if t.filepath:
            cands.append(os.path.join(os.path.dirname(bpy.path.abspath(t.filepath)), "plan_dom.json"))
    if bpy.data.filepath:
        cands.append(os.path.join(os.path.dirname(bpy.data.filepath), "plan_dom.json"))
    for c in cands:
        if os.path.isfile(c):
            return c
    raise FileNotFoundError("plan_dom.json not found - set PLAN_PATH at the top of the script")


def cli_args():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    out = {}
    i = 0
    while i < len(argv):
        if argv[i].startswith("--"):
            key = argv[i][2:]
            if i + 1 < len(argv) and not argv[i + 1].startswith("--"):
                out[key] = argv[i + 1]
                i += 2
                continue
            out[key] = True
        i += 1
    return out


# ----------------------------------------------------------------------------- scene helpers

def clear_root():
    root = bpy.data.collections.get(ROOT)
    if not root:
        return
    def walk(c):
        for ch in list(c.children):
            walk(ch)
        for ob in list(c.objects):
            data = ob.data
            bpy.data.objects.remove(ob, do_unlink=True)
            if data is not None and data.users == 0:
                if isinstance(data, bpy.types.Mesh):
                    bpy.data.meshes.remove(data)
                elif isinstance(data, bpy.types.Curve):
                    bpy.data.curves.remove(data)
                elif isinstance(data, bpy.types.Light):
                    bpy.data.lights.remove(data)
                elif isinstance(data, bpy.types.Camera):
                    bpy.data.cameras.remove(data)
        bpy.data.collections.remove(c)
    walk(root)


def coll(name, parent):
    c = bpy.data.collections.new(name)
    parent.children.link(c)
    return c


_MATS = {}


def mat(name, color, rough=0.6, metal=0.0, alpha=1.0, transmission=0.0):
    key = name
    if key in _MATS:
        return _MATS[key]
    m = bpy.data.materials.get(name) or bpy.data.materials.new(name)
    m.use_nodes = True
    bsdf = m.node_tree.nodes.get("Principled BSDF")
    bsdf.inputs["Base Color"].default_value = (*color, 1.0)
    bsdf.inputs["Roughness"].default_value = rough
    bsdf.inputs["Metallic"].default_value = metal
    bsdf.inputs["Alpha"].default_value = alpha
    if "Transmission Weight" in bsdf.inputs:
        bsdf.inputs["Transmission Weight"].default_value = transmission
    m.diffuse_color = (*color, alpha)                # colour in Solid viewport mode
    if alpha < 1.0:
        try:
            m.surface_render_method = "BLENDED"
        except AttributeError:
            m.blend_method = "BLEND"
    _MATS[key] = m
    return m


def materials():
    return {
        "wall": mat("A2_Sciana", (0.90, 0.89, 0.86), 0.9),
        "ext": mat("A2_Sciana_zewn", (0.80, 0.79, 0.76), 0.9),
        "wood": mat("A2_Podloga_drewno", (0.50, 0.34, 0.21), 0.45),
        "tile": mat("A2_Plytki", (0.72, 0.72, 0.70), 0.25),
        "slab": mat("A2_Strop", (0.93, 0.93, 0.92), 0.9),
        "concrete": mat("A2_Beton", (0.45, 0.45, 0.44), 0.9),
        "glass": mat("A2_Szklo", (0.75, 0.85, 0.90), 0.02, alpha=0.18, transmission=1.0),
        "frame": mat("A2_Rama_antracyt", (0.08, 0.08, 0.09), 0.4),
        "door": mat("A2_Drzwi_zewn", (0.10, 0.10, 0.11), 0.5),
        "stairs": mat("A2_Schody_dab", (0.58, 0.40, 0.25), 0.4),
        "counter": mat("A2_Zabudowa", (0.95, 0.95, 0.94), 0.35),
        "cabinet": mat("A2_Zabudowa", (0.95, 0.95, 0.94), 0.35),
        "furn": mat("A2_Meble_szkic", (0.62, 0.64, 0.66), 0.8),
        "ground": mat("A2_Teren", (0.42, 0.47, 0.38), 0.95),
    }


def link_mesh(name, bm, material, collection):
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    me.materials.append(material)
    ob = bpy.data.objects.new(name, me)
    collection.objects.link(ob)
    return ob


def prism(name, poly_xy, z0, z1, material, collection):
    """Vertical prism from a plan polygon [(x, y), ...] (plan coords)."""
    if z1 - z0 < 1e-4 or len(poly_xy) < 3:
        return None
    bm = bmesh.new()
    bot = [bm.verts.new((x, -y, z0)) for x, y in poly_xy]
    top = [bm.verts.new((x, -y, z1)) for x, y in poly_xy]
    bm.faces.new(bot)
    bm.faces.new(list(reversed(top)))
    n = len(poly_xy)
    for i in range(n):
        j = (i + 1) % n
        bm.faces.new((bot[i], bot[j], top[j], top[i]))
    return link_mesh(name, bm, material, collection)


def box(name, x0, y0, z0, x1, y1, z1, material, collection):
    x0, x1 = sorted((x0, x1))
    y0, y1 = sorted((y0, y1))
    if x1 - x0 < 1e-4 or y1 - y0 < 1e-4:
        return None
    return prism(name, [(x0, y0), (x1, y0), (x1, y1), (x0, y1)], z0, z1, material, collection)


def panel(name, axis, at, t, pts_uz, material, collection):
    """Vertical panel of thickness t whose outline is (u, z) points; u runs along the wall axis."""
    bm = bmesh.new()
    def V(u, z, s):
        off = at + s * t / 2
        return bm.verts.new((u, -off, z) if axis == "x" else (off, -u, z))
    a = [V(u, z, -1) for u, z in pts_uz]
    b = [V(u, z, 1) for u, z in pts_uz]
    bm.faces.new(a)
    bm.faces.new(list(reversed(b)))
    n = len(a)
    for i in range(n):
        j = (i + 1) % n
        bm.faces.new((a[i], a[j], b[j], b[i]))
    return link_mesh(name, bm, material, collection)


def wall_box(w, a, b, z0, z1, base, material, collection, name):
    h = w["t"] / 2
    if w["axis"] == "x":
        return box(name, a, w["at"] - h, base + z0, b, w["at"] + h, base + z1, material, collection)
    return box(name, w["at"] - h, a, base + z0, w["at"] + h, b, base + z1, material, collection)


# ----------------------------------------------------------------------------- building parts

def build_walls(fl, M, c_walls, c_open):
    base = fl["elevation"]
    for w in fl["walls"]:
        H = w.get("h", fl["height"])
        m = M["ext"] if w.get("ext") else M["wall"]
        cur = w["from"]
        k = 0
        for o in sorted(w.get("openings", []), key=lambda o: o["from"]):
            if o["from"] > cur:
                wall_box(w, cur, o["from"], 0, H, base, m, c_walls, f'{fl["name"]}_{w["id"]}_{k}'); k += 1
            if o["sill"] > 0:
                wall_box(w, o["from"], o["to"], 0, o["sill"], base, m, c_walls, f'{fl["name"]}_{w["id"]}_parapet{k}')
            if o["head"] < H:
                wall_box(w, o["from"], o["to"], o["head"], H, base, m, c_walls, f'{fl["name"]}_{w["id"]}_nadproze{k}')
            build_opening(fl, w, o, M, c_open, k)
            cur = max(cur, o["to"])
        if cur < w["to"]:
            wall_box(w, cur, w["to"], 0, H, base, m, c_walls, f'{fl["name"]}_{w["id"]}_{k}')


def build_opening(fl, w, o, M, c, k):
    base = fl["elevation"]
    kind = o["kind"]
    if kind in ("door", "passage"):         # interior doorway - left open
        return
    fr = 0.06
    a, b, s, hd = o["from"], o["to"], o["sill"], o["head"]
    nm = f'{fl["name"]}_{w["id"]}_{kind}{k}'
    depth = 0.08
    ww = dict(w, t=depth)
    if kind == "door_ext":
        wall_box(dict(w, t=0.06), a + 0.02, b - 0.02, s, hd - 0.02, base, M["door"], c, nm + "_skrzydlo")
        return
    # frame
    wall_box(ww, a, a + fr, s, hd, base, M["frame"], c, nm + "_rama_L")
    wall_box(ww, b - fr, b, s, hd, base, M["frame"], c, nm + "_rama_P")
    wall_box(ww, a, b, s, s + fr, base, M["frame"], c, nm + "_rama_D")
    wall_box(ww, a, b, hd - fr, hd, base, M["frame"], c, nm + "_rama_G")
    if kind == "glassdoor" or (b - a) > 1.15:   # mullion on wide openings
        mid = (a + b) / 2
        wall_box(ww, mid - fr / 2, mid + fr / 2, s, hd, base, M["frame"], c, nm + "_slupek")
    wall_box(dict(w, t=0.02), a + fr, b - fr, s + fr, hd - fr, base, M["glass"], c, nm + "_szyba")


def build_boxes(fl, M, c):
    base = fl["elevation"]
    for bx in fl.get("boxes", []):
        m = {"wall": M["wall"], "counter": M["counter"], "cabinet": M["cabinet"]}.get(bx["kind"], M["wall"])
        (x0, y0, z0), (x1, y1, z1) = bx["min"], bx["max"]
        box(f'{fl["name"]}_{bx["id"]}', x0, y0, base + z0, x1, y1, base + z1, m, c)


def build_railings(fl, M, c):
    base = fl["elevation"]
    for rl in fl.get("railings", []):
        prof = rl["profile"]
        pts = [(u, base + z) for u, z in prof] + [(u, base + z + rl["height"]) for u, z in reversed(prof)]
        panel(f'{fl["name"]}_{rl["id"]}', rl["axis"], rl["at"], rl["t"], pts, M["glass"], c)
        # handrail
        top = [(u, base + z + rl["height"]) for u, z in prof]
        for i in range(len(top) - 1):
            (u0, z0), (u1, z1) = top[i], top[i + 1]
            panel(f'{fl["name"]}_{rl["id"]}_pochwyt{i}', rl["axis"], rl["at"], 0.05,
                  [(u0, z0), (u1, z1), (u1, z1 + 0.04), (u0, z0 + 0.04)], M["frame"], c)


def split_path(path, n):
    """Divide a polyline into n equal-length parts; returns a list of point lists."""
    segs = [(Vector(path[i]), Vector(path[i + 1])) for i in range(len(path) - 1)]
    total = sum((b - a).length for a, b in segs)
    def point_at(d):
        for a, b in segs:
            L = (b - a).length
            if d <= L + 1e-9:
                return a + (b - a) * (d / L if L else 0)
            d -= L
        return segs[-1][1]
    parts = []
    for i in range(n):
        d0, d1 = total * i / n, total * (i + 1) / n
        pts = [point_at(d0)]
        acc = 0.0
        for a, b in segs:                       # polyline corners inside this part
            acc += (b - a).length
            if d0 + 1e-6 < acc < d1 - 1e-6:
                pts.append(b)
        pts.append(point_at(d1))
        parts.append(pts)
    return parts


def build_stairs(fl, total_rise, M, c):
    st = fl.get("stairs")
    if not st:
        return
    base = fl["elevation"]
    r = total_rise / st["risers"]
    x0, x1 = st["width_x"]
    k = 0
    wd = st["start_winder"]
    for pts in split_path(wd["path"], wd["steps"]):
        k += 1
        poly = [tuple(wd["pivot"])] + [(p.x, p.y) for p in pts]
        prism(f'{fl["name"]}_stopien_{k:02d}', poly, base, base + k * r, M["stairs"], c)
    fl_ = st["flight"]
    d = (fl_["y_to"] - fl_["y_from"]) / fl_["steps"]
    for i in range(fl_["steps"]):
        k += 1
        y0 = fl_["y_from"] + i * d
        box(f'{fl["name"]}_stopien_{k:02d}', x0, y0, base, x1, y0 + d, base + k * r, M["stairs"], c)
    wd = st["end_winder"]
    for pts in split_path(wd["path"], wd["steps"]):
        k += 1
        poly = [tuple(wd["pivot"])] + [(p.x, p.y) for p in pts]
        prism(f'{fl["name"]}_stopien_{k:02d}', poly, base, base + k * r, M["stairs"], c)


def build_floor_finishes(fl, M, c):
    base = fl["elevation"]
    for i, room in enumerate(fl["rooms"]):
        for j, r in enumerate(room["rects"]):
            top = base + 0.010 + 0.002 * i               # later rooms sit a hair higher (no z-fighting)
            box(f'{fl["name"]}_podloga_{room["id"].replace("/", "-")}_{j}', r[0], r[1], base, r[2], r[3], top,
                M.get(room["finish"], M["wood"]), c)


def build_labels(fl, c):
    base = fl["elevation"]
    font = None
    for fp in (r"C:\Windows\Fonts\segoeui.ttf", r"C:\Windows\Fonts\arial.ttf",
               "/System/Library/Fonts/Supplemental/Arial.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"):
        if os.path.isfile(fp):
            font = bpy.data.fonts.load(fp, check_existing=True)
            break
    lm = mat("A2_Opis", (0.05, 0.05, 0.05), 1.0)
    for room in fl["rooms"]:
        cu = bpy.data.curves.new(f'opis_{room["id"]}', "FONT")
        cu.body = f'{room["id"]} {room["ua"]}\n{room["area"]:.2f} m²'
        cu.align_x = "CENTER"
        cu.align_y = "CENTER"
        cu.size = 0.22
        if font:
            cu.font = font
        ob = bpy.data.objects.new(f'{fl["name"]}_opis_{room["id"]}', cu)
        x, y = room["label"]
        ob.location = (x, -y, base + 0.05)
        ob.data.materials.append(lm)
        c.objects.link(ob)


def build_lights(fl, c):
    base = fl["elevation"]
    for room in fl["rooms"]:
        if not room["rects"]:
            continue
        r = max(room["rects"], key=lambda r: (r[2] - r[0]) * (r[3] - r[1]))
        sx, sy = r[2] - r[0], r[3] - r[1]
        ld = bpy.data.lights.new(f'{fl["name"]}_swiatlo_{room["id"]}', "AREA")
        ld.shape = "RECTANGLE"
        ld.size, ld.size_y = sx * 0.6, sy * 0.6
        ld.energy = 22 * sx * sy
        ld.color = (1.0, 0.92, 0.82)
        ob = bpy.data.objects.new(ld.name, ld)
        ob.location = ((r[0] + r[2]) / 2, -(r[1] + r[3]) / 2, base + fl["height"] - 0.05)
        c.objects.link(ob)


def build_ceilings(fl, M, c):
    base = fl["elevation"]
    H = fl["height"]
    t = fl.get("slab_above", 0.2)
    for i, r in enumerate(fl.get("ceiling_rects", [])):
        box(f'{fl["name"]}_sufit_{i}', r[0], r[1], base + H, r[2], r[3], base + H + t, M["slab"], c)
    for i, s in enumerate(fl.get("roof_slopes", [])):
        x0, x1 = s["x"]
        pts = [(s["y_low"], base + s["z_low"]), (s["y_high"], base + s["z_high"]),
               (s["y_high"], base + s["z_high"] + 0.15), (s["y_low"], base + s["z_low"] + 0.15)]
        # sloped ceiling: a panel along Y, extruded across x0..x1
        bm = bmesh.new()
        A = [bm.verts.new((x0, -u, z)) for u, z in pts]
        B = [bm.verts.new((x1, -u, z)) for u, z in pts]
        bm.faces.new(A)
        bm.faces.new(list(reversed(B)))
        for k in range(4):
            j = (k + 1) % 4
            bm.faces.new((A[k], A[j], B[j], B[k]))
        link_mesh(f'{fl["name"]}_skos_{i}', bm, M["slab"], c)
        # triangular dormer cheek between the full-height part and the slope
        yl, yh = s["y_low"], s["y_high"]
        panel(f'{fl["name"]}_lukarna_policzek_{i}', "y", x0, 0.10,
              [(yl, base + s["z_low"]), (yh, base + s["z_high"]), (yl, base + s["z_high"])], M["wall"], c)


def build_slab(fl, M, c):
    sl = fl.get("floor_slab")
    if not sl:
        return
    base = fl["elevation"]
    for i, r in enumerate(sl["rects"]):
        box(f'{fl["name"]}_strop_{i}', r[0], r[1], base - sl["thickness"], r[2], r[3], base, M["slab"], c)


def build_furniture(items, elev, M, c, prefix):
    for it in items:
        (x0, y0, z0), (x1, y1, z1) = it["min"], it["max"]
        box(f'{prefix}_{it["id"]}', x0, y0, elev + z0, x1, y1, elev + z1, M["furn"], c)


# ----------------------------------------------------------------------------- cameras / views

def look_at(ob, target):
    d = Vector(target) - ob.location
    ob.rotation_euler = d.to_track_quat("-Z", "Y").to_euler()


def camera(name, c, loc, target=None, lens=35, ortho=None, rot=None):
    cd = bpy.data.cameras.new(name)
    cd.lens = lens
    cd.clip_end = 200
    if ortho:
        cd.type = "ORTHO"
        cd.ortho_scale = ortho
    ob = bpy.data.objects.new(name, cd)
    ob.location = loc
    c.objects.link(ob)
    if target is not None:
        look_at(ob, target)
    if rot is not None:
        ob.rotation_euler = rot
    return ob


VIEWS = {
    # view name: (camera, hidden collections)
    "parter_gora":      ("Kam_Parter_gora",      ["Poddasze", "Poddasze_Sufit"]),
    "parter_3d":        ("Kam_Parter_3D",        ["Poddasze", "Parter_Opisy"]),
    "poddasze_gora":    ("Kam_Poddasze_gora",    ["Poddasze_Sufit", "Parter_Opisy"]),
    "poddasze_3d":      ("Kam_Poddasze_3D",      ["Poddasze_Sufit", "Parter_Opisy", "Poddasze_Opisy"]),
    "salon":            ("Kam_Salon",            ["Parter_Opisy", "Poddasze_Opisy"]),
    "sypialnia_2_2":    ("Kam_Sypialnia_2_2",    ["Parter_Opisy", "Poddasze_Opisy"]),
}


def set_view(view):
    cam, hidden = VIEWS[view]
    for c in bpy.data.collections[ROOT].children_recursive:
        h = c.name in hidden
        c.hide_render = h
        c.hide_viewport = h
    bpy.context.scene.camera = bpy.data.objects[cam]


# ----------------------------------------------------------------------------- main

def build():
    path = plan_path()
    with open(path, encoding="utf-8") as f:
        data = json.load(f)
    clear_root()
    _MATS.clear()
    scene = bpy.context.scene
    root = bpy.data.collections.new(ROOT)
    scene.collection.children.link(root)
    M = materials()
    floors = data["floors"]

    for idx, fl in enumerate(floors):
        n = fl["name"]
        cf = coll(n, root)
        cw, co = coll(f"{n}_Sciany", cf), coll(f"{n}_OknaDrzwi", cf)
        cp, cz = coll(f"{n}_Podlogi", cf), coll(f"{n}_Zabudowa", cf)
        cl, cs = coll(f"{n}_Opisy", cf), coll(f"{n}_Swiatla", cf)
        cm = coll(f"{n}_Meble_szkic", cf)
        build_walls(fl, M, cw, co)
        build_boxes(fl, M, cz)
        build_railings(fl, M, cz)
        build_slab(fl, M, cp)
        build_floor_finishes(fl, M, cp)
        build_labels(fl, cl)
        build_lights(fl, cs)
        build_furniture(data.get("furniture_sketch", {}).get(n, []), fl["elevation"], M, cm, n)
        if fl.get("stairs"):
            rise = floors[idx + 1]["elevation"] - fl["elevation"] if idx + 1 < len(floors) else fl["height"]
            build_stairs(fl, rise, M, coll(f"{n}_Schody", cf))
        if fl.get("ceiling_rects") or fl.get("roof_slopes"):
            build_ceilings(fl, M, coll(f"{n}_Sufit", cf))

    # ground slab + terrain
    ct = coll("Teren", root)
    box("Plyta_fundamentowa", -0.25, -0.40, -0.30, 5.70, 10.08, 0.0, M["concrete"], ct)
    bpy.ops.mesh.primitive_plane_add(size=60, location=(2.65, -4.85, -0.03))
    g = bpy.context.active_object
    g.name = "Teren_grunt"
    g.data.materials.append(M["ground"])
    for c in g.users_collection:
        c.objects.unlink(g)
    ct.objects.link(g)
    sd = bpy.data.lights.new("Slonce", "SUN")
    sd.energy = 3.5
    sd.angle = math.radians(2.0)
    sun = bpy.data.objects.new("Slonce", sd)
    sun.rotation_euler = (math.radians(48), 0, math.radians(35))
    ct.objects.link(sun)

    # cameras
    cc = coll("Kamery", root)
    ctr = (2.65, -4.85)
    e1 = floors[1]["elevation"] if len(floors) > 1 else 0
    camera("Kam_Parter_gora", cc, (ctr[0], ctr[1], 30), ortho=11.6, rot=(0, 0, math.radians(90)))
    camera("Kam_Poddasze_gora", cc, (ctr[0], ctr[1], 40), ortho=11.6, rot=(0, 0, math.radians(90)))
    camera("Kam_Parter_3D", cc, (12.5, -16.5, 19.0), target=(2.65, -4.85, 0.0), lens=50)
    camera("Kam_Poddasze_3D", cc, (12.5, -16.5, e1 + 19.0), target=(2.65, -4.85, e1), lens=50)
    camera("Kam_Salon", cc, (5.05, -6.05, 1.45), target=(1.4, -0.2, 1.15), lens=16)
    camera("Kam_Sypialnia_2_2", cc, (5.0, -9.2, e1 + 1.45), target=(0.6, -7.0, e1 + 1.10), lens=16)

    # world + render
    world = scene.world or bpy.data.worlds.new("World")
    scene.world = world
    world.use_nodes = True
    bg = world.node_tree.nodes.get("Background")
    bg.inputs["Color"].default_value = (0.78, 0.84, 0.92, 1)
    bg.inputs["Strength"].default_value = 0.8
    try:
        scene.render.engine = "BLENDER_EEVEE_NEXT"
    except TypeError:
        scene.render.engine = "BLENDER_EEVEE"
    ee = scene.eevee
    for attr, val in (("use_raytracing", True), ("taa_render_samples", 64), ("use_shadows", True)):
        if hasattr(ee, attr):
            setattr(ee, attr, val)
    scene.render.resolution_x, scene.render.resolution_y = 1600, 1100
    scene.unit_settings.system = "METRIC"
    set_view("parter_3d")
    print(f"LOKAL A2 built from {path}")


def render_all(outdir):
    os.makedirs(outdir, exist_ok=True)
    for v in VIEWS:
        set_view(v)
        bpy.context.scene.render.filepath = os.path.join(outdir, f"{v}.png")
        bpy.ops.render.render(write_still=True)
        print("rendered", v)
    set_view("parter_3d")


if __name__ == "__main__":
    build()
    args = cli_args()
    if "render" in args:
        render_all(os.path.abspath(args["render"]))
    if "save" in args:
        bpy.ops.wm.save_as_mainfile(filepath=os.path.abspath(args["save"]))
