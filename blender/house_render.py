# Blender 4.2 (Cycles): photoreal 360° of the living room (variant 1).
# Architecture from house_v1.glb; living-room furniture rebuilt (bevelled, PBR textures) + Poly Haven CC0 models.
# Plan (X right, Y down) -> Blender (X, -Y, Z up).
# usage: blender -b -P living_room.py -- <width> <samples> [out name] [exposure]
import bpy, bmesh, glob, json, math, os, re, sys, time
import numpy as np
from mathutils import Vector, Matrix

HERE = os.path.dirname(os.path.abspath(__file__))
A = os.path.join(HERE, 'assets')
argv = sys.argv[sys.argv.index('--') + 1:] if '--' in sys.argv else []
# usage: blender -b -P house_render.py -- <width> <samples> <point ids, comma separated | all> [suffix]
WIDTH = int(argv[0]) if argv else 1600
SAMPLES = int(argv[1]) if len(argv) > 1 else 32
WHICH = argv[2] if len(argv) > 2 else 'all'
SUFFIX = argv[3] if len(argv) > 3 else ''
EXPOSURE = 0.0
POINTS = {   # id: floor, x, y, look x, look y, eye height
    'parter_vitalnia': ('Parter', 2.3, 3.0, 4.6, 0.8, 1.45),
    'parter_kuhnya': ('Parter', 2.4, 7.5, 5.0, 7.3, 1.45),
    'parter_wc': ('Parter', 0.85, 7.3, 0.42, 5.985, 1.4),
    'poddasze_spalnia': ('Poddasze', 2.2, 8.0, 4.47, 7.86, 1.45),
    'poddasze_vanna': ('Poddasze', 3.35, 5.5, 4.85, 5.34, 1.45),
    'poddasze_dytyacha': ('Poddasze', 3.8, 1.8, 4.87, 0.84, 1.45),
    'poddasze_kabinet': ('Poddasze', 1.6, 1.7, 0.35, 0.67, 1.45),
    # attic variant 2: bedroom and kids' room swapped (scene from house_v2.glb)
    'poddasze_spalnia_v2': ('Poddasze', 3.9, 1.6, 4.47, 3.4, 1.45),
    'poddasze_dytyacha_v2': ('Poddasze', 1.9, 7.6, 4.87, 7.59, 1.45),
}
VARIANT = 2 if WHICH != 'all' and all(x.endswith('_v2') for x in WHICH.split(',')) else 1
if VARIANT == 2:
    POINTS = {k: v for k, v in POINTS.items() if k.endswith('_v2')}
else:
    POINTS = {k: v for k, v in POINTS.items() if not k.endswith('_v2')}
BED, PILLOWS, THROW = (48, 113, 114) if VARIANT == 1 else (73, 125, 126)
DROP = {0, 1, 2, 3, 4} | set(range(78, 88)) | {144, 145}       # living-room items rebuilt here (frames 88/89 stay)

bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.import_scene.gltf(filepath=os.path.join(HERE, f'house_v{VARIANT}.glb'))
SC = bpy.context.scene
COL = bpy.data.collections.new('living'); SC.collection.children.link(COL)

# ---------- remove old living-room furniture ----------
gone = set()
for o in list(bpy.data.objects):
    m = re.match(r'^F(\d+)_', o.name)
    if m and int(m.group(1)) in DROP:
        gone.add(o); gone.update(o.children_recursive)
for o in gone:
    bpy.data.objects.remove(o, do_unlink=True)
for o in list(bpy.data.objects):
    if o.type == 'LIGHT':
        bpy.data.objects.remove(o, do_unlink=True)


# ---------- materials ----------
def nodes(m):
    m.use_nodes = True
    return m.node_tree, m.node_tree.nodes['Principled BSDF']


def tex(aid, kind, res='2k'):
    f = glob.glob(os.path.join(A, aid, 'textures', f'{aid}_{kind}_{res}.*'))
    return f[0] if f else None


def tex_mat(name, aid, size, res='2k', tint=None, rough=None, nstr=1.0, world=False, rot=0.0, sheen=0.0, desat=False, hs=None):
    m = bpy.data.materials.new(name); nt, b = nodes(m); L = nt.links.new
    mp = nt.nodes.new('ShaderNodeMapping'); mp.inputs['Scale'].default_value = (1 / size,) * 3
    mp.inputs['Rotation'].default_value = (0, 0, math.radians(rot))
    if world:
        L(nt.nodes.new('ShaderNodeNewGeometry').outputs['Position'], mp.inputs[0])
    else:
        L(nt.nodes.new('ShaderNodeTexCoord').outputs['Object'], mp.inputs[0])

    def img(kind, data):
        p = tex(aid, kind, res)
        if not p:
            return None
        n = nt.nodes.new('ShaderNodeTexImage'); n.image = bpy.data.images.load(p, check_existing=True)
        if data:
            n.image.colorspace_settings.name = 'Non-Color'
        n.projection = 'BOX'; n.projection_blend = 0.3
        L(mp.outputs[0], n.inputs[0]); return n
    d = img('diff', False)
    if desat or hs:
        h_ = nt.nodes.new('ShaderNodeHueSaturation')
        h_.inputs['Saturation'].default_value = 0.0 if desat else hs[0]
        if hs:
            h_.inputs['Value'].default_value = hs[1]
        L(d.outputs[0], h_.inputs['Color']); d = h_
    if tint:
        mx = nt.nodes.new('ShaderNodeMix'); mx.data_type = 'RGBA'; mx.blend_type = 'MULTIPLY'
        mx.inputs[0].default_value = 1.0; mx.inputs[7].default_value = (*tint, 1)
        L(d.outputs[0], mx.inputs[6]); L(mx.outputs[2], b.inputs['Base Color'])
    else:
        L(d.outputs[0], b.inputs['Base Color'])
    r = img('rough', True)
    if rough is not None:
        b.inputs['Roughness'].default_value = rough
    elif r:
        L(r.outputs[0], b.inputs['Roughness'])
    nm = img('nor_gl', True)
    if nm:
        nn = nt.nodes.new('ShaderNodeNormalMap'); nn.inputs['Strength'].default_value = nstr
        L(nm.outputs[0], nn.inputs['Color']); L(nn.outputs[0], b.inputs['Normal'])
    if sheen:
        b.inputs['Sheen Weight'].default_value = sheen; b.inputs['Sheen Roughness'].default_value = 0.5
    return m


def flat(name, rgb, rough=0.5, metal=0.0, coat=0.0):
    m = bpy.data.materials.new(name); nt, b = nodes(m)
    b.inputs['Base Color'].default_value = (*rgb, 1); b.inputs['Roughness'].default_value = rough
    b.inputs['Metallic'].default_value = metal; b.inputs['Coat Weight'].default_value = coat
    return m


def boucle(name, rgb):
    """curly boucle fabric: voronoi loops as bump, darker in the cavities, strong sheen"""
    m = bpy.data.materials.new(name); nt, b = nodes(m); L = nt.links.new
    tc = nt.nodes.new('ShaderNodeTexCoord')
    vo = nt.nodes.new('ShaderNodeTexVoronoi'); vo.inputs['Scale'].default_value = 260; vo.inputs['Randomness'].default_value = 1
    L(tc.outputs['Object'], vo.inputs['Vector'])
    no = nt.nodes.new('ShaderNodeTexNoise'); no.inputs['Scale'].default_value = 900; no.inputs['Detail'].default_value = 4
    L(tc.outputs['Object'], no.inputs['Vector'])
    mr = nt.nodes.new('ShaderNodeMapRange'); mr.inputs['From Min'].default_value = 0.0; mr.inputs['From Max'].default_value = 0.55
    mr.inputs['To Min'].default_value = 1.0; mr.inputs['To Max'].default_value = 0.0
    L(vo.outputs['Distance'], mr.inputs['Value'])
    mul = nt.nodes.new('ShaderNodeMath'); mul.operation = 'MULTIPLY'
    L(mr.outputs[0], mul.inputs[0]); L(no.outputs['Fac'], mul.inputs[1])
    bu = nt.nodes.new('ShaderNodeBump'); bu.inputs['Strength'].default_value = 0.8; bu.inputs['Distance'].default_value = 0.0025
    L(mul.outputs[0], bu.inputs['Height']); L(bu.outputs[0], b.inputs['Normal'])
    cr = nt.nodes.new('ShaderNodeValToRGB'); cr.color_ramp.elements[0].position = 0.05
    cr.color_ramp.elements[0].color = (rgb[0] * 0.88, rgb[1] * 0.87, rgb[2] * 0.85, 1); cr.color_ramp.elements[1].color = (*rgb, 1)
    cr.color_ramp.elements[1].position = 0.45
    L(mul.outputs[0], cr.inputs['Fac']); L(cr.outputs['Color'], b.inputs['Base Color'])
    b.inputs['Roughness'].default_value = 0.95
    return m


def sheer(name, rgb):
    m = bpy.data.materials.new(name); m.use_nodes = True; nt = m.node_tree; nt.nodes.clear(); L = nt.links.new
    out = nt.nodes.new('ShaderNodeOutputMaterial')
    di = nt.nodes.new('ShaderNodeBsdfDiffuse'); di.inputs['Color'].default_value = (*rgb, 1)
    tl = nt.nodes.new('ShaderNodeBsdfTranslucent'); tl.inputs['Color'].default_value = (*rgb, 1)
    tr = nt.nodes.new('ShaderNodeBsdfTransparent')
    m1 = nt.nodes.new('ShaderNodeMixShader'); m1.inputs[0].default_value = 0.55
    L(di.outputs[0], m1.inputs[1]); L(tl.outputs[0], m1.inputs[2])
    m2 = nt.nodes.new('ShaderNodeMixShader'); m2.inputs[0].default_value = 0.45
    L(m1.outputs[0], m2.inputs[1]); L(tr.outputs[0], m2.inputs[2]); L(m2.outputs[0], out.inputs[0])
    return m


M = dict(
    plaster=boucle('barashek_plaster', (0.86, 0.85, 0.82)),
    worktop=flat('black_worktop', (0.018, 0.018, 0.02), 0.32),
    loak=tex_mat('light_oak', 'oak_veneer_01', 1.0, nstr=0.35, hs=(0.75, 1.3)),
    knit=tex_mat('knit_throw', 'knitted_fleece', 0.35, res='1k', tint=(0.95, 0.90, 0.80), desat=True, nstr=1.2, sheen=0.5),
    linen=sheer('linen_sheer', (0.93, 0.90, 0.84)),
    matte=flat('matte_white', (0.85, 0.84, 0.81), 0.6),
    floor=tex_mat('laminate', 'laminate_floor_02', 1.7, world=True, rot=90, nstr=0.6),
    oak=tex_mat('oak_veneer', 'oak_veneer_01', 1.2, nstr=0.4),
    sofa=tex_mat('sofa_fabric', 'jersey_melange', 0.45, tint=(0.62, 0.62, 0.61), nstr=0.8, sheen=0.4, desat=True),
    rug=tex_mat('jute_rug', 'hessian_230', 0.5, tint=(1.0, 0.95, 0.85), nstr=1.0),
    marble=tex_mat('marble', 'marble_01', 1.5, rough=0.18, nstr=0.2),
    white=flat('satin_white', (0.80, 0.79, 0.76), 0.38),
    black=flat('black_metal', (0.02, 0.02, 0.022), 0.35, 0.6),
    tvbody=flat('tv_body', (0.015, 0.015, 0.016), 0.3, 0.3),
    screen=flat('tv_screen', (0.004, 0.005, 0.006), 0.04, coat=1.0),
    fruitO=flat('orange', (0.75, 0.28, 0.03), 0.45),
    fruitA=flat('apple', (0.55, 0.06, 0.04), 0.3),
)

for m in bpy.data.materials:                                   # tune the GLB architecture materials
    if not m.use_nodes or m.name in [x.name for x in M.values()]:
        continue
    nt = m.node_tree; b = next((x for x in nt.nodes if x.type == 'BSDF_PRINCIPLED'), None)
    out = next((x for x in nt.nodes if x.type == 'OUTPUT_MATERIAL'), None)
    if m.name == 'glass':
        nt.nodes.clear(); out = nt.nodes.new('ShaderNodeOutputMaterial'); out.target = 'ALL'
        tr = nt.nodes.new('ShaderNodeBsdfTransparent'); tr.inputs[0].default_value = (0.95, 0.98, 0.98, 1)
        gl = nt.nodes.new('ShaderNodeBsdfGlossy'); gl.inputs['Roughness'].default_value = 0.0
        fr = nt.nodes.new('ShaderNodeFresnel'); fr.inputs['IOR'].default_value = 1.52
        mx = nt.nodes.new('ShaderNodeMixShader')
        nt.links.new(fr.outputs[0], mx.inputs[0]); nt.links.new(tr.outputs[0], mx.inputs[1])
        nt.links.new(gl.outputs[0], mx.inputs[2]); nt.links.new(mx.outputs[0], out.inputs[0])
        continue
    if b is None:
        continue
    if m.name in ('wall', 'slab', 'ext'):
        b.inputs['Base Color'].default_value = (0.86, 0.85, 0.82, 1); b.inputs['Roughness'].default_value = 0.92
    elif m.name == 'white':
        b.inputs['Base Color'].default_value = (0.80, 0.79, 0.76, 1); b.inputs['Roughness'].default_value = 0.35
    elif m.name in ('frame', 'door', 'doorLeaf'):
        b.inputs['Roughness'].default_value = 0.4
    elif m.name == 'steel':
        b.inputs['Metallic'].default_value = 1; b.inputs['Roughness'].default_value = 0.25
    elif m.name == 'mirror':
        b.inputs['Metallic'].default_value = 1; b.inputs['Roughness'].default_value = 0.02

for o in bpy.data.objects:
    if o.type != 'MESH':
        continue
    names = [s.material.name for s in o.material_slots if s.material]
    if 'glass' in names:
        o.visible_shadow = False
    if o.name.startswith('floor_1/4_wood'):
        o.data.materials.clear(); o.data.materials.append(M['floor'])
    top = o
    while top.parent is not None and not re.match(r'^F\d+_', top.name):
        top = top.parent
    kitchen = bool(re.match(r'^F(5|6|11|12|13)_', top.name))
    for s in o.material_slots:
        if s.material and s.material.name == 'wall':
            s.link = 'OBJECT'; s.material = M['plaster']
        elif kitchen and s.material and s.material.name == 'white':
            s.link = 'OBJECT'; s.material = M['loak']
        elif kitchen and s.material and s.material.name in ('stone', 'marble'):
            s.link = 'OBJECT'; s.material = M['worktop']
        elif s.material and s.material.name == 'oak':
            s.material = M['oak']
        elif s.material and s.material.name == 'stone':
            s.material = M['marble']


# ---------- procedural furniture (three.js-local coordinates under a root) ----------
def root(name, x, y, r=0.0, mirror=False, z=0.0, parent=None):
    e = bpy.data.objects.new(name, None); COL.objects.link(e)
    e.location = (x, -y, z) if parent is None else (x, -y, z)
    e.rotation_euler = (0, 0, math.radians(r))
    if mirror:
        e.scale = (-1, 1, 1)
    if parent:
        e.parent = parent
    return e


def bx(par, mat, x0, y0, z0, x1, y1, z1, bev=0.006, seg=3, name='box'):
    """box given in three-local coords (x right, y up, z front) -> Blender local (x, -z, y)"""
    me = bpy.data.meshes.new(name); bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0)
    sx, sy, sz = abs(x1 - x0), abs(z1 - z0), abs(y1 - y0)
    bmesh.ops.scale(bm, vec=(sx, sy, sz), verts=bm.verts)
    bmesh.ops.translate(bm, vec=((x0 + x1) / 2, -(z0 + z1) / 2, (y0 + y1) / 2), verts=bm.verts)
    bm.to_mesh(me); bm.free()
    for p in me.polygons:
        p.use_smooth = True
    o = bpy.data.objects.new(name, me); COL.objects.link(o); o.parent = par
    me.materials.append(mat)
    if bev:
        b = o.modifiers.new('bevel', 'BEVEL'); b.width = min(bev, sx / 2.05, sy / 2.05, sz / 2.05)
        b.segments = seg; b.limit_method = 'ANGLE'; b.harden_normals = False
        if seg >= 4:
            b.profile = 0.6
    return o


def cushion(par, mat, x0, y0, z0, x1, y1, z1, r=0.045):
    o = bx(par, mat, x0, y0, z0, x1, y1, z1, bev=r, seg=6, name='cushion')
    s = o.modifiers.new('sub', 'SUBSURF'); s.levels = 1; s.render_levels = 2
    return o


def cyl(par, mat, rad, h, x, y0, z, verts=32):
    me = bpy.data.meshes.new('cyl'); bm = bmesh.new()
    bmesh.ops.create_cone(bm, cap_ends=True, segments=verts, radius1=rad, radius2=rad, depth=h)
    bmesh.ops.translate(bm, vec=(x, -z, y0 + h / 2), verts=bm.verts)
    bm.to_mesh(me); bm.free()
    for p in me.polygons:
        p.use_smooth = True
    o = bpy.data.objects.new('cyl', me); COL.objects.link(o); o.parent = par; me.materials.append(mat)
    return o


def sphere(par, mat, rad, x, y, z):
    me = bpy.data.meshes.new('sph'); bm = bmesh.new()
    bmesh.ops.create_uvsphere(bm, u_segments=24, v_segments=16, radius=rad)
    bmesh.ops.scale(bm, vec=(1, 1, 0.92), verts=bm.verts)
    bmesh.ops.translate(bm, vec=(x, -z, y + rad * 0.92), verts=bm.verts)
    bm.to_mesh(me); bm.free()
    for p in me.polygons:
        p.use_smooth = True
    o = bpy.data.objects.new('sph', me); COL.objects.link(o); o.parent = par; me.materials.append(mat)
    return o


def leg(par, mat, x, z, h, r0, r1, y0=0.0, verts=24):
    """tapered round leg in three-local coords: bottom radius r0, top r1"""
    me = bpy.data.meshes.new('leg'); bm = bmesh.new()
    bmesh.ops.create_cone(bm, cap_ends=True, segments=verts, radius1=r0, radius2=r1, depth=h)
    bmesh.ops.translate(bm, vec=(x, -z, y0 + h / 2), verts=bm.verts)
    bm.to_mesh(me); bm.free()
    for p in me.polygons:
        p.use_smooth = True
    o = bpy.data.objects.new('leg', me); COL.objects.link(o); o.parent = par; me.materials.append(mat)
    return o


def oval(par, mat, rx, rz, y0, h, segs=96):
    me = bpy.data.meshes.new('oval'); bm = bmesh.new()
    bmesh.ops.create_cone(bm, cap_ends=True, segments=segs, radius1=1, radius2=1, depth=h)
    bmesh.ops.scale(bm, vec=(rx, rz, 1), verts=bm.verts)
    bmesh.ops.translate(bm, vec=(0, 0, y0 + h / 2), verts=bm.verts)
    bm.to_mesh(me); bm.free()
    for p in me.polygons:
        p.use_smooth = True
    o = bpy.data.objects.new('oval', me); COL.objects.link(o); o.parent = par; me.materials.append(mat)
    b = o.modifiers.new('bevel', 'BEVEL'); b.width = 0.008; b.segments = 4; b.limit_method = 'ANGLE'
    return o


# L-shaped sofa 2 x 2 (item 2): grey fabric, 4 cm back/arm, no return arm, light-oak tapered legs
S = root('sofa', 4.825, 1.0, 270, mirror=True)
w, d, w2, bt, at = 2.0, 0.95, 2.0, 0.04, 0.04
zr = -d / 2 + w2
LH = 0.13                                                   # leg height


def blk(x0, z0, x1, z1):
    bx(S, M['sofa'], x0, LH, z0, x1, 0.40, z1, bev=0.025, seg=4)
    for (x, z) in [(x0 + 0.07, z0 + 0.07), (x1 - 0.07, z0 + 0.07), (x0 + 0.07, z1 - 0.07), (x1 - 0.07, z1 - 0.07)]:
        leg(S, M['loak'], x, z, LH, 0.016, 0.022)


blk(-w / 2 + 0.003, -d / 2, w / 2, d / 2); blk(w / 2 - d, d / 2, w / 2, zr)
bx(S, M['sofa'], -w / 2, LH, -d / 2, w / 2, 0.80, -d / 2 + bt + 0.06, bev=0.03, seg=4)
bx(S, M['sofa'], w / 2 - bt - 0.06, LH, -d / 2, w / 2, 0.80, zr, bev=0.03, seg=4)
bx(S, M['sofa'], -w / 2, LH, -d / 2, -w / 2 + at + 0.02, 0.60, d / 2, bev=0.02, seg=4)
bt2 = bt + 0.06


def run(a, b, f):
    n = max(1, round((b - a) / 0.7)); cw = (b - a) / n
    for i in range(n):
        f(a + i * cw, a + (i + 1) * cw)


def seat_main(x0, x1):
    cushion(S, M['sofa'], x0 + 0.008, 0.40, -d / 2 + bt2, x1 - 0.008, 0.53, d / 2 - 0.01)
    if x1 < w / 2 - d + 0.05:
        cushion(S, M['sofa'], x0 + 0.02, 0.53, -d / 2 + bt2, x1 - 0.02, 0.80, -d / 2 + bt2 + 0.17, r=0.06)


run(-w / 2 + at + 0.02, w / 2 - bt2, seat_main)


def seat_ret(z0, z1):
    cushion(S, M['sofa'], w / 2 - d + 0.01, 0.40, z0 + 0.008, w / 2 - bt2, 0.53, z1 - 0.008)
    cushion(S, M['sofa'], w / 2 - bt2 - 0.17, 0.53, z0 + 0.02, w / 2 - bt2, 0.80, z1 - 0.02, r=0.06)


run(d / 2, zr, seat_ret)
cushion(S, M['sofa'], w / 2 - bt2 - 0.22, 0.53, -d / 2 + bt2, w / 2 - bt2, 0.80, d / 2 - 0.04, r=0.06)
cushion(S, M['knit'], -w / 2 + at + 0.06, 0.53, -0.05, -w / 2 + at + 0.50, 0.575, 0.32, r=0.02)     # folded knit throw

# bake the mirror into the meshes: a negative object scale flips the box-projected normal maps (black faces)
for c in S.children:
    c.data = c.data.copy(); c.data.transform(Matrix.Scale(-1, 4, (1, 0, 0))); c.data.flip_normals()
S.scale = (1, 1, 1)

# dresser 2.2 x 0.5 x 0.72 (item 0): matte white fronts, light-oak top and legs, oak knobs
D = root('dresser', 0.25, 1.25, 90)
w, d, h = 2.2, 0.5, 0.72
DL = 0.15
for x in (-w / 2 + 0.07, 0, w / 2 - 0.07):
    for z in (-d / 2 + 0.07, d / 2 - 0.07):
        leg(D, M['loak'], x, z, DL, 0.015, 0.02)
bx(D, M['matte'], -w / 2, DL, -d / 2, w / 2, h - 0.025, d / 2 - 0.02, bev=0.002)
bx(D, M['loak'], -w / 2 - 0.005, h - 0.025, -d / 2, w / 2 + 0.005, h + 0.03, d / 2 + 0.005, bev=0.004)
n = 3; mw = (w - 0.02) / n; rh = (h - 0.025 - DL - 0.01) / 3
for mi in range(n):
    for ri in range(3):
        x0 = -w / 2 + 0.01 + mi * mw; y0 = DL + 0.005 + ri * rh
        bx(D, M['matte'], x0 + 0.002, y0 + 0.002, d / 2 - 0.02, x0 + mw - 0.002, y0 + rh - 0.002, d / 2, bev=0.0015, seg=2)
        cx = x0 + mw / 2; cy = y0 + rh / 2
        bx(D, M['loak'], cx - 0.016, cy - 0.016, d / 2, cx + 0.016, cy + 0.016, d / 2 + 0.025, bev=0.014, seg=5)

# 75" TV on a centre pedestal (item 144) + soundbar (78)
T = root('tv', 0.0, 1.25, 90, z=0.75)
tw, th = 1.68, 0.97
bx(T, M['black'], -0.22, 0, 0.08, 0.22, 0.012, 0.32, bev=0.004)
bx(T, M['black'], -0.035, 0.012, 0.12, 0.035, 0.13, 0.15, bev=0.004)
bx(T, M['tvbody'], -tw / 2, 0.12, 0.07, tw / 2, 0.12 + th, 0.095, bev=0.003)
bx(T, M['screen'], -tw / 2 + 0.006, 0.126, 0.095, tw / 2 - 0.006, 0.12 + th - 0.006, 0.0955, bev=0)
SB = root('soundbar', 0.42, 1.25, 90, z=0.75)
bx(SB, M['tvbody'], -0.45, 0, -0.04, 0.45, 0.065, 0.05, bev=0.012, seg=4)

# dining table 1.8 x 0.9 (item 4): solid light oak, round tapered legs; 6 oak chairs with spindle-free curved backs
DT = root('dining', 4.4, 3.61, 0)
w, d = 1.8, 0.9
bx(DT, M['loak'], -w / 2, 0.725, -d / 2, w / 2, 0.76, d / 2, bev=0.006, seg=3)
bx(DT, M['loak'], -w / 2 + 0.12, 0.65, -d / 2 + 0.09, w / 2 - 0.12, 0.725, d / 2 - 0.09, bev=0.003)   # apron
for sx in (-1, 1):
    for sz in (-1, 1):
        leg(DT, M['loak'], sx * (w / 2 - 0.15), sz * (d / 2 - 0.12), 0.725, 0.022, 0.032)


def chair(par, x, z, r):
    c = root('chair', x, z, r, parent=par)
    for sx in (-1, 1):
        leg(c, M['loak'], sx * 0.19, 0.18, 0.44, 0.014, 0.018)                 # front legs
        leg(c, M['loak'], sx * 0.19, -0.19, 0.80, 0.014, 0.018)                # rear legs run up into the back
    bx(c, M['loak'], -0.215, 0.44, -0.21, 0.215, 0.465, 0.22, bev=0.008, seg=3)            # seat
    cushion(c, M['sofa'], -0.19, 0.465, -0.18, 0.19, 0.49, 0.19, r=0.012)                  # thin grey seat pad
    bx(c, M['loak'], -0.215, 0.66, -0.215, 0.215, 0.79, -0.19, bev=0.01, seg=3)            # back rail
    bx(c, M['loak'], -0.19, 0.2, -0.2, 0.19, 0.225, -0.18, bev=0.004)                       # stretcher


n = 3
for i in range(n):
    for side in (-1, 1):
        chair(DT, -w / 2 + (i + 0.5) * w / n, side * (d / 2 + 0.14), 180 if side > 0 else 0)

# oval light-oak coffee table (replaces item 3), long axis along the sofa
CT = root('coffee', 3.55, 1.75, 0)
oval(CT, M['loak'], 0.30, 0.56, 0.37, 0.03)
oval(CT, M['loak'], 0.24, 0.48, 0.12, 0.018)                                 # lower shelf
for (x, z) in [(-0.17, -0.36), (0.17, -0.36), (-0.17, 0.36), (0.17, 0.36)]:
    leg(CT, M['loak'], x, z, 0.37, 0.014, 0.02)

# jute rug 2.0 x 1.6 (item 1)
R = root('rug', 3.3, 1.2, 0)
bx(R, M['rug'], -1.0, 0.0, -0.8, 1.0, 0.012, 0.8, bev=0.004)


# sheer linen curtains on a ceiling track at the garden glazing (X 1.1..3.93), stacked at both sides
def curtain(x0, x1, y=0.07, ztop=2.68, amp=0.035, pitch=0.11):
    nx = int((x1 - x0) / 0.008) + 1; zs = [0.012, ztop]
    verts, faces = [], []
    for i in range(nx):
        x = x0 + (x1 - x0) * i / (nx - 1)
        for z in zs:
            verts.append((x, -(y + amp * math.sin(2 * math.pi * (x - x0) / pitch)), z))
    for i in range(nx - 1):
        a = i * 2; faces.append((a, a + 2, a + 3, a + 1))
    me = bpy.data.meshes.new('curtain'); me.from_pydata(verts, [], faces)
    for p in me.polygons:
        p.use_smooth = True
    o = bpy.data.objects.new('curtain', me); COL.objects.link(o); me.materials.append(M['linen'])
    so = o.modifiers.new('solid', 'SOLIDIFY'); so.thickness = 0.002
    return o


curtain(0.70, 1.45); curtain(3.62, 4.30)
TR = root('track', 2.5, 0.07, 0, z=2.68)
bx(TR, M['matte'], -1.85, 0, -0.012, 1.85, 0.02, 0.012, bev=0.002)


# ---------- Poly Haven models ----------
def fix_images(aid):
    for im in bpy.data.images:
        if not im.filepath:
            continue
        p = bpy.path.abspath(im.filepath)
        if im.source == 'FILE' and not os.path.exists(p):
            cand = glob.glob(os.path.join(A, '*', 'textures', os.path.basename(p.replace('\\', '/'))))
            if cand:
                im.filepath = cand[0]


def append(aid, res, names=None):
    path = glob.glob(os.path.join(A, aid, f'{aid}_{res}.blend'))[0]
    with bpy.data.libraries.load(path, link=False) as (src, dst):
        dst.objects = [n for n in src.objects if names is None or n in names]
    objs = [o for o in dst.objects if o is not None and o.type == 'MESH']
    for o in objs:
        COL.objects.link(o)
    fix_images(aid)
    return objs


def group(objs, name):
    """parent empty at the objects' bounding-box centre"""
    bpy.context.view_layer.update()
    pts = [o.matrix_world @ Vector(c) for o in objs for c in o.bound_box]
    lo = Vector([min(p[i] for p in pts) for i in range(3)]); hi = Vector([max(p[i] for p in pts) for i in range(3)])
    e = bpy.data.objects.new(name, None); COL.objects.link(e); e.location = (lo + hi) / 2
    bpy.context.view_layer.update()
    for o in objs:
        if o.parent is None or o.parent not in objs:
            mw = o.matrix_world.copy(); o.parent = e; o.matrix_world = mw
    return e


def place(e, x, y, z, rz=0.0, rx=0.0, ry=0.0):
    """put the group's centre at plan (x, y) with its bottom on height z"""
    e.rotation_euler = (math.radians(rx), math.radians(ry), math.radians(rz))
    e.location = (x, -y, 0); bpy.context.view_layer.update()
    kids = [c for c in e.children_recursive if c.type == 'MESH']
    zmin = min((c.matrix_world @ Vector(cc)).z for c in kids for cc in c.bound_box)
    e.location.z += z - zmin
    return e


def dup(e, name):
    n = bpy.data.objects.new(name, None); COL.objects.link(n)
    for c in e.children:
        k = c.copy(); COL.objects.link(k); k.parent = n; k.matrix_parent_inverse = c.matrix_parent_inverse.copy()
    n.location = e.location.copy()
    return n


pil = append('throw_pillows_01', '1k')
p1 = group([o for o in pil if o.name.endswith('pillow01')], 'pillow1')
p2 = group([o for o in pil if o.name.endswith('pillow02')], 'pillow2')
p3 = dup(p2, 'pillow3')
place(p1, 4.60, 0.40, 0.50, rz=-75)          # on the return/back corner (checked on preview)
place(p2, 4.95, 1.55, 0.50, rz=-90)
place(p3, 3.75, 0.35, 0.50, rz=8)


def recolor(e, tint, val=1.6):
    """natural linen tones: desaturate the asset's base colour and multiply by a tint"""
    for o in [c for c in e.children_recursive if c.type == 'MESH']:
        for sl in o.material_slots:
            m = sl.material.copy(); sl.link = 'OBJECT'; sl.material = m
            nt = m.node_tree; b = next(x for x in nt.nodes if x.type == 'BSDF_PRINCIPLED')
            lk = b.inputs['Base Color'].links
            if not lk:
                continue
            src = lk[0].from_socket
            hs = nt.nodes.new('ShaderNodeHueSaturation'); hs.inputs['Saturation'].default_value = 0.0
            hs.inputs['Value'].default_value = val
            mx = nt.nodes.new('ShaderNodeMix'); mx.data_type = 'RGBA'; mx.blend_type = 'MULTIPLY'
            mx.inputs[0].default_value = 1.0; mx.inputs[7].default_value = (*tint, 1)
            nt.links.new(src, hs.inputs['Color']); nt.links.new(hs.outputs[0], mx.inputs[6])
            nt.links.new(mx.outputs[2], b.inputs['Base Color'])


recolor(p1, (0.86, 0.80, 0.70))       # oatmeal linen
recolor(p2, (0.74, 0.50, 0.38))       # muted terracotta
recolor(p3, (0.62, 0.66, 0.54))       # sage

v1 = group(append('ceramic_vase_01', '1k'), 'vase1'); place(v1, 4.95, 3.55, 0.76)
v3 = group(append('ceramic_vase_03', '1k'), 'vase3'); place(v3, 0.25, 0.25, 0.75)
bowl = group(append('wooden_bowl_01', '1k'), 'bowl'); place(bowl, 4.2, 3.61, 0.76)
FR = root('fruit', 4.2, 3.61, 0, z=0.775)
for (x, z, r, m) in [(-0.05, -0.03, 0.038, 'fruitO'), (0.05, 0.02, 0.036, 'fruitO'), (0.0, 0.07, 0.035, 'fruitA'), (-0.02, -0.08, 0.034, 'fruitA')]:
    sphere(FR, M[m], r, x, 0, z)
con = group(append('gaming_console', '1k'), 'console'); place(con, 0.25, 0.62, 0.75, rz=90)

bk = append('decorative_book_set_01', '1k')
by = {o.name: o for o in bk}
cat = [o for o in bk if o.name.startswith('catalogue')][:1]
keep = ['book_hardcover_01_cover34', 'book_hardcover_01_cover47', 'book_softcover_01_cover12',
        'book_hardcover_01_cover13', 'book_hardcover_01_cover62']
for o in bk:
    if o.name not in keep and o not in cat:
        bpy.data.objects.remove(o, do_unlink=True)
z = 0.39                                      # stack of 2 on the coffee table
for i, nme in enumerate(keep[:2]):
    b = group([by[nme]], 'book'); place(b, 3.45, 1.55, z, rz=15 + i * 9, ry=90)
    z += by[nme].dimensions.x
if cat:
    place(group([cat[0]], 'catalogue'), 3.45, 1.55, z, rz=30, ry=90)
z = 0.75                                      # stack of 3 on the dresser
for i, nme in enumerate(keep[2:]):
    b = group([by[nme]], 'book'); place(b, 0.25, 2.05, z, rz=90 + i * 6, ry=90)
    z += by[nme].dimensions.x


# ================= whole house: soften GLB furniture, natural materials, rebuilt hero pieces =================
M['bedlinen'] = tex_mat('bed_linen', 'jersey_melange', 0.3, tint=(0.96, 0.95, 0.92), hs=(0.0, 1.8), nstr=0.4, sheen=0.3)
M['sage'] = tex_mat('sage_fabric', 'jersey_melange', 0.35, tint=(0.60, 0.66, 0.54), desat=True, nstr=0.8, sheen=0.4)
M['oatmeal'] = tex_mat('oat_fabric', 'jersey_melange', 0.35, tint=(0.88, 0.80, 0.68), hs=(0.0, 1.3), nstr=0.8, sheen=0.4)
M['ceramic'] = flat('ceramic_white', (0.88, 0.88, 0.86), 0.06, coat=0.6)
M['linen_heavy'] = sheer('linen_heavy', (0.86, 0.82, 0.75))
for n_ in ('linen_heavy',):
    mm = M[n_].node_tree.nodes
    mx2 = [x for x in mm if x.type == 'MIX_SHADER'][1]; mx2.inputs[0].default_value = 0.12   # less see-through
M['knit_mustard'] = tex_mat('knit_mustard', 'knitted_fleece', 0.3, res='1k', tint=(0.95, 0.80, 0.55), hs=(0.0, 2.2), nstr=1.2, sheen=0.5)
M['knit_grey'] = tex_mat('knit_grey', 'knitted_fleece', 0.3, res='1k', tint=(0.84, 0.86, 0.87), hs=(0.0, 2.2), nstr=1.2, sheen=0.5)

REBUILT = {BED, 51, 55, 57, PILLOWS, THROW, 140, 141, 142, 143}
gone = set()
for o in list(bpy.data.objects):
    m_ = re.match(r'^F(\d+)_', o.name)
    if m_ and int(m_.group(1)) in REBUILT:
        gone.add(o); gone.update(o.children_recursive)
for o in gone:
    bpy.data.objects.remove(o, do_unlink=True)

GLBMAP = {'fabric': 'sofa', 'fabric2': 'sofa', 'cushion': 'oatmeal', 'duvet': 'bedlinen', 'linen': 'bedlinen',
          'oak': 'loak', 'oak_veneer': 'loak', 'white': 'matte', 'ceramic': 'ceramic', 'pipe': 'black'}
RUGS = {53: 'rug', 61: 'knit_mustard', 106: 'knit_grey', 76: 'rug', 71: 'knit_mustard'}


def ftop(o):
    p = o
    while p is not None:
        mm_ = re.match(r'^F(\d+)_', p.name)
        if mm_:
            return int(mm_.group(1))
        p = p.parent
    return None


for o in bpy.data.objects:                                  # laminate on every wood floor (attic too)
    if o.name.startswith('floor_') and '_wood' in o.name and o.type == 'MESH':
        o.data.materials.clear(); o.data.materials.append(M['floor'])
welded = set()
for o in list(bpy.data.objects):
    if o.type != 'MESH' or o.name in COL.objects:
        continue
    idx = ftop(o)
    if idx is None:
        continue
    for sl in o.material_slots:
        cur = sl.material
        if not cur:
            continue
        new = M[RUGS[idx]] if idx in RUGS else (M[GLBMAP[cur.name]] if cur.name in GLBMAP else None)
        if new:
            sl.link = 'OBJECT'; sl.material = new
    me = o.data
    if me.name not in welded:
        welded.add(me.name)
        bm = bmesh.new(); bm.from_mesh(me)
        bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-5)
        bm.to_mesh(me); bm.free()
        if me.has_custom_normals:
            with bpy.context.temp_override(object=o, active_object=o, selected_objects=[o]):
                bpy.ops.mesh.customdata_custom_splitnormals_clear()
        for p in me.polygons:
            p.use_smooth = True
        me.set_sharp_from_angle(angle=math.radians(30))
    dims = [x for x in o.dimensions if x > 1e-4]
    if dims and len(me.polygons) < 4000:
        b_ = o.modifiers.new('bevel', 'BEVEL'); b_.width = min(0.006, min(dims) * 0.2); b_.segments = 2
        b_.limit_method = 'ANGLE'; b_.angle_limit = math.radians(30); b_.harden_normals = False
print('softened meshes:', len(welded), flush=True)

FZ = {'Parter': 0.0, 'Poddasze': 2.95}
IT = json.load(open(os.path.join(HERE, '..', 'furniture.json'), encoding='utf-8'))['items']


def item_root(i, name, z=0.0):
    it = IT[i]
    return root(name, it['x'], it['y'], it.get('r', 0), mirror=it.get('mirror', False), z=FZ[it['f']] + it.get('z', 0) + z), it


# double bed 2/2 (item 48): light-oak frame, upholstered headboard with oak shelf, soft bedding
B, it = item_root(BED, 'bed')
w, d, hb = it['w'], it['d'], it.get('headboard', 0.12); z0 = -d / 2 + hb
bx(B, M['loak'], -w / 2, 0.08, z0, w / 2, 0.30, d / 2, bev=0.01)
for (x, z) in [(-w / 2 + 0.06, z0 + 0.06), (w / 2 - 0.06, z0 + 0.06), (-w / 2 + 0.06, d / 2 - 0.06), (w / 2 - 0.06, d / 2 - 0.06)]:
    leg(B, M['loak'], x, z, 0.08, 0.022, 0.026)
cushion(B, M['sofa'], -w / 2, 0.08, -d / 2, w / 2, 1.0, z0, r=0.03)
bx(B, M['loak'], -w / 2 - 0.03, 1.0, -d / 2, w / 2 + 0.03, 1.03, z0 + 0.01, bev=0.004)
cushion(B, M['bedlinen'], -w / 2 + 0.02, 0.30, z0 + 0.02, w / 2 - 0.02, 0.50, d / 2 - 0.02, r=0.04)          # mattress
cushion(B, M['bedlinen'], -w / 2 - 0.03, 0.34, z0 + 0.62, w / 2 + 0.03, 0.57, d / 2 + 0.03, r=0.07)         # duvet
cushion(B, M['bedlinen'], -w / 2 - 0.02, 0.55, z0 + 0.55, w / 2 + 0.02, 0.61, z0 + 0.86, r=0.025)            # turned-down edge
n = 2; pw = (w - 0.16) / n
for i in range(n):
    cushion(B, M['bedlinen'], -w / 2 + 0.08 + i * pw + 0.02, 0.50, z0 + 0.04, -w / 2 + 0.08 + (i + 1) * pw - 0.02, 0.68, z0 + 0.42, r=0.07)
for i, (mat, cx) in enumerate([('sage', -0.36), ('oatmeal', 0.0), ('sage', 0.36)]):
    cushion(B, M[mat], cx - 0.22, 0.56, z0 + 0.36, cx + 0.22, 0.96, z0 + 0.50, r=0.06)                        # upright cushions
cushion(B, M['knit'], -w / 2 - 0.035, 0.57, d / 2 - 0.62, w / 2 + 0.035, 0.61, d / 2 - 0.18, r=0.02)          # knit throw
for sx in (-1, 1):
    bx(B, M['knit'], sx * (w / 2 + 0.02), 0.33, d / 2 - 0.62, sx * (w / 2 + 0.045), 0.6, d / 2 - 0.18, bev=0.01, seg=3)


# office chairs (items 51, 55): five-star base, grey upholstered seat and back
def office_chair(i):
    C, it = item_root(i, 'office_chair')
    for k in range(5):
        a = k * 2 * math.pi / 5
        s_ = bx(C, M['black'], 0.0, 0.05, -0.016, 0.30, 0.075, 0.016, bev=0.006); s_.rotation_euler.z = a
        sphere(C, M['black'], 0.025, 0.29 * math.cos(a), 0.0, -0.29 * math.sin(a))
    leg(C, bpy.data.materials['steel'], 0, 0, 0.40, 0.024, 0.024, y0=0.07)
    bx(C, M['black'], -0.24, 0.44, -0.23, 0.24, 0.47, 0.24, bev=0.01)
    cushion(C, M['sofa'], -0.25, 0.47, -0.24, 0.25, 0.54, 0.26, r=0.03)
    bx(C, M['black'], -0.03, 0.47, -0.30, 0.03, 0.66, -0.27, bev=0.006)
    cushion(C, M['sofa'], -0.23, 0.60, -0.32, 0.23, 1.06, -0.25, r=0.035)
    for sx in (-1, 1):
        bx(C, M['black'], sx * 0.25 - 0.012, 0.50, -0.06, sx * 0.25 + 0.012, 0.68, -0.02, bev=0.005)
        bx(C, M['black'], sx * 0.25 - 0.025, 0.68, -0.16, sx * 0.25 + 0.025, 0.70, 0.10, bev=0.008)


if VARIANT == 1:
    office_chair(51)       # desk chair of the v1 bedroom
office_chair(55)


# office shelves (item 57): light-oak open shelving filled with real books (Poly Haven book set) and a few objects
import random
rnd_ = random.Random(7)
SH, it = item_root(57, 'shelves')
w, d, h = it['w'], it['d'], it['h']
bx(SH, M['loak'], -w / 2, 0, -d / 2, -w / 2 + 0.02, h, d / 2, bev=0.003)
bx(SH, M['loak'], w / 2 - 0.02, 0, -d / 2, w / 2, h, d / 2, bev=0.003)
tmpl = append('decorative_book_set_01', '1k')
tmpl = [o for o in tmpl if o.name.startswith('book_')]
for o in tmpl:
    o.hide_render = True; o.hide_viewport = True
deco = [v3, bowl]
for i in range(5):
    y = 0.1 + i * (h - 0.1) / 4.5
    bx(SH, M['loak'], -w / 2, y, -d / 2, w / 2, y + 0.02, d / 2, bev=0.003)
    if i == 4:
        continue
    x = -w / 2 + 0.04
    while x < w / 2 - 0.25:
        if rnd_.random() < 0.18:                                   # a small ceramic / bowl instead of books
            src = rnd_.choice(deco); k = dup(src, 'shelf_deco'); k.parent = SH
            k.location = (x + 0.1, d / 2 - 0.16, y + 0.02 + 0.001)
            k.rotation_euler = (0, 0, 0); k.scale = (0.7, 0.7, 0.7)
            bpy.context.view_layer.update()
            kids = [c for c in k.children_recursive if c.type == 'MESH']
            zmin = min((c.matrix_world @ Vector(cc)).z for c in kids for cc in c.bound_box)
            k.location.z += (SH.matrix_world.translation.z + y + 0.02) - zmin
            x += 0.28; continue
        for _ in range(rnd_.randint(5, 11)):
            t_ = rnd_.choice(tmpl); bb = [Vector(c) for c in t_.bound_box]
            bw = max(v.x for v in bb) - min(v.x for v in bb)
            if x + bw > w / 2 - 0.04:
                break
            k = t_.copy(); COL.objects.link(k); k.hide_render = False; k.hide_viewport = False
            k.parent = SH; k.matrix_parent_inverse = Matrix.Identity(4); k.rotation_euler = (0, 0, rnd_.uniform(-0.02, 0.02))
            cx = (max(v.x for v in bb) + min(v.x for v in bb)) / 2; cy = (max(v.y for v in bb) + min(v.y for v in bb)) / 2
            k.location = (x + bw / 2 - cx, (d / 2 - 0.1) - cy - rnd_.uniform(0, 0.02), y + 0.02 - min(v.z for v in bb))
            x += bw + 0.002
        x += rnd_.uniform(0.08, 0.22)

# curtains (items 140-143): linen panels gathered at both sides of a black rod
def wave_panel(par, mat, x0, x1, y0, y1, z, amp=0.03, pitch=0.1):
    nx = int((x1 - x0) / 0.008) + 1; verts, faces = [], []
    for i in range(nx):
        x = x0 + (x1 - x0) * i / (nx - 1); zz = z + amp * math.sin(2 * math.pi * (x - x0) / pitch)
        verts += [(x, -zz, y0), (x, -zz, y1)]
    for i in range(nx - 1):
        a = i * 2; faces.append((a, a + 2, a + 3, a + 1))
    me = bpy.data.meshes.new('curtain'); me.from_pydata(verts, [], faces)
    for p in me.polygons:
        p.use_smooth = True
    o = bpy.data.objects.new('curtain', me); COL.objects.link(o); o.parent = par; me.materials.append(mat)
    o.modifiers.new('solid', 'SOLIDIFY').thickness = 0.002
    return o


for i in (140, 141, 142, 143):
    C, it = item_root(i, 'curtains')
    w, h, y0, pw = it['w'], it['h'], it.get('drop', 0.02), it.get('pw', 0.34)
    bx(C, M['black'], -w / 2 - 0.02, h - 0.01, 0.07, w / 2 + 0.02, h + 0.01, 0.09, bev=0.009, seg=4)
    for sx in (-1, 1):
        x0 = -w / 2 + 0.02 if sx < 0 else w / 2 - 0.02 - pw
        wave_panel(C, M['linen_heavy'], x0, x0 + pw, y0, h - 0.02, 0.08, amp=0.035, pitch=0.09)


# ---------- lighting ----------
world = bpy.data.worlds.new('hdri'); SC.world = world; world.use_nodes = True
wn = world.node_tree; bg = wn.nodes['Background']
env = wn.nodes.new('ShaderNodeTexEnvironment')
env.image = bpy.data.images.load(os.path.join(A, 'greenwich_park_02', 'greenwich_park_02_4k.hdr'))
W, H = env.image.size
px = np.empty(W * H * 4, dtype=np.float32); env.image.pixels.foreach_get(px)
lum = px.reshape(H, W, 4)[..., :3].sum(-1); row, col = np.unravel_index(np.argmax(lum), lum.shape)
u, v = (col + 0.5) / W, (row + 0.5) / H
phi = (u - 0.5) * 2 * math.pi                               # Blender env lookup: u = atan2(dy, -dx)/2pi + .5
sun = Vector((-math.cos(phi), math.sin(phi), 0))
target = Vector((0.55, 1.0, 0)).normalized()               # sun should come in through the garden glazing (+Y)
alpha = math.atan2(sun.y, sun.x) - math.atan2(target.y, target.x)
tc = wn.nodes.new('ShaderNodeTexCoord'); mp = wn.nodes.new('ShaderNodeMapping')
mp.inputs['Rotation'].default_value = (0, 0, alpha)
wn.links.new(tc.outputs['Generated'], mp.inputs[0]); wn.links.new(mp.outputs[0], env.inputs[0])
wn.links.new(env.outputs[0], bg.inputs[0]); bg.inputs[1].default_value = 1.0
print(f'HDRI sun pixel u={u:.3f} v={v:.3f} elev={(v - 0.5) * 180:.1f}deg rot={math.degrees(alpha):.1f}', flush=True)

LIGHTS = [('Parter', 0.6, 0.6, 4.6, 3.0), ('Parter', 3.6, 3.2, 5.0, 4.0), ('Parter', 1.6, 5.7, 4.9, 8.3),
          ('Parter', 1.5, 4.2, 3.0, 5.3), ('Parter', 0.2, 5.8, 1.1, 7.8),
          ('Poddasze', 0.2, 0.0, 2.4, 2.8), ('Poddasze', 2.8, 0.2, 3.15, 4.0), ('Poddasze', 3.2, 1.95, 5.1, 4.0),
          ('Poddasze', 1.3, 3.1, 2.45, 6.5), ('Poddasze', 2.8, 4.45, 5.1, 6.5),
          ('Poddasze', 0.2, 6.9, 3.1, 9.8), ('Poddasze', 3.2, 6.9, 5.1, 7.75)]
bpy.context.view_layer.update()
DG = bpy.context.evaluated_depsgraph_get()


def ceiling(fl, x, y):
    z0 = FZ[fl]
    hit, loc, *_ = SC.ray_cast(DG, Vector((x, -y, z0 + 1.0)), Vector((0, 0, 1)), distance=3.0)
    return loc.z if hit else z0 + 2.7


for (fl, x0, y0, x1, y1) in LIGHTS:                                # soft ceiling light, no fixtures
    zc = min(ceiling(fl, (x0 + x1) / 2, (y0 + y1) / 2), *(ceiling(fl, x, y) for x in (x0 + 0.05, x1 - 0.05) for y in (y0 + 0.05, y1 - 0.05)))
    a = bpy.data.lights.new('ceil', 'AREA'); a.shape = 'RECTANGLE'; a.size, a.size_y = x1 - x0, y1 - y0
    a.energy = 14 * a.size * a.size_y; a.color = (1.0, 0.96, 0.91)
    o = bpy.data.objects.new('ceil', a); SC.collection.objects.link(o)
    o.location = ((x0 + x1) / 2, -(y0 + y1) / 2, zc - 0.04)
    o.visible_camera = False; o.visible_glossy = False
    u = bpy.data.lights.new('bounce', 'AREA'); u.shape = 'RECTANGLE'; u.size, u.size_y = a.size, a.size_y
    u.energy = a.energy * 0.35; u.color = (1.0, 0.98, 0.95)
    uo = bpy.data.objects.new('bounce', u); SC.collection.objects.link(uo)
    uo.location = ((x0 + x1) / 2, -(y0 + y1) / 2, zc - 0.45); uo.rotation_euler = (math.pi, 0, 0)
    uo.visible_camera = False; uo.visible_glossy = False; uo.visible_shadow = False

# ---------- render ----------
r = SC.render; r.engine = 'CYCLES'
cy = SC.cycles; cy.device = 'CPU'; cy.samples = SAMPLES; cy.use_adaptive_sampling = True
cy.adaptive_threshold = 0.015 if SAMPLES > 64 else 0.04
cy.use_denoising = True; cy.denoiser = 'OPENIMAGEDENOISE'
cy.max_bounces = 10; cy.diffuse_bounces = 5; cy.glossy_bounces = 4; cy.transmission_bounces = 8
cy.transparent_max_bounces = 16; cy.sample_clamp_indirect = 8; cy.blur_glossy = 0.8
cy.caustics_reflective = False; cy.caustics_refractive = False; cy.use_light_tree = True
SC.view_settings.view_transform = 'AgX'; SC.view_settings.look = 'AgX - Medium High Contrast'
SC.view_settings.exposure = EXPOSURE
r.resolution_x = WIDTH; r.resolution_y = WIDTH // 2; r.resolution_percentage = 100
r.image_settings.file_format = 'JPEG'; r.image_settings.quality = 90

cam = bpy.data.cameras.new('pano'); cam.type = 'PANO'; cam.panorama_type = 'EQUIRECTANGULAR'; cam.clip_start = 0.05
co = bpy.data.objects.new('pano', cam); SC.collection.objects.link(co); SC.camera = co
os.makedirs(os.path.join(HERE, 'pano'), exist_ok=True)
bpy.ops.wm.save_as_mainfile(filepath=os.path.join(HERE, f'house_v{VARIANT}.blend'))
for pid, (fl, x, y, lx, ly, h) in POINTS.items():
    if WHICH != 'all' and pid not in WHICH.split(','):
        continue
    top = ceiling(fl, x, y) - FZ[fl]
    h = min(h, top - 0.25)
    co.location = (x, -y, FZ[fl] + h)
    co.rotation_euler = (math.radians(90), 0, math.atan2(-(lx - x), -(ly - y)))
    r.filepath = os.path.join(HERE, 'pano', pid + SUFFIX + '.jpg')
    t = time.time(); bpy.ops.render.render(write_still=True)
    print(f'RENDERED {pid}{SUFFIX} {WIDTH}px {SAMPLES}spp h={h:.2f} in {time.time() - t:.0f}s', flush=True)
