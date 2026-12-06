# Blender 4.2 (Cycles): 360° equirectangular panoramas of the LOKAL A2 model.
# Scene = GLB exported from the web viewer (?export). Plan coords (X right, Y down) -> Blender (X, -Y, Z up).
# usage: blender -b -P render_pano.py -- <points.json> <point id|all> [samples] [width]
import bpy, json, math, os, sys, time
from mathutils import Vector

HERE = os.path.dirname(os.path.abspath(__file__))
argv = sys.argv[sys.argv.index('--') + 1:]
cfg = json.load(open(argv[0], encoding='utf-8'))
which = argv[1]
SAMPLES = int(argv[2]) if len(argv) > 2 else cfg.get('samples', 96)
WIDTH = int(argv[3]) if len(argv) > 3 else cfg.get('width', 4096)
OUT = os.path.join(HERE, 'pano'); os.makedirs(OUT, exist_ok=True)
FLOOR_Z = {'Parter': 0.0, 'Poddasze': 2.95}
CEIL = 2.7


def P(x, y, z=0.0):
    return Vector((x, -y, z))


def load_scene(glb):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.gltf(filepath=glb)
    for m in bpy.data.materials:
        fix_material(m)
    for o in bpy.data.objects:
        if o.type == 'MESH' and o.active_material and o.active_material.name.startswith('glass'):
            o.visible_shadow = False                    # glass panes let the sun through


def fix_material(m):
    n = m.name
    if not m.use_nodes:
        return
    nt = m.node_tree
    bsdf = next((x for x in nt.nodes if x.type == 'BSDF_PRINCIPLED'), None)
    out = next((x for x in nt.nodes if x.type == 'OUTPUT_MATERIAL'), None)
    if n.startswith('glass'):
        for x in list(nt.nodes):
            if x is not out:
                nt.nodes.remove(x)
        tr = nt.nodes.new('ShaderNodeBsdfTransparent'); tr.inputs[0].default_value = (0.93, 0.97, 0.98, 1)
        gl = nt.nodes.new('ShaderNodeBsdfGlossy'); gl.inputs['Roughness'].default_value = 0.02
        fr = nt.nodes.new('ShaderNodeFresnel'); fr.inputs['IOR'].default_value = 1.5
        mx = nt.nodes.new('ShaderNodeMixShader')
        nt.links.new(fr.outputs[0], mx.inputs[0]); nt.links.new(tr.outputs[0], mx.inputs[1]); nt.links.new(gl.outputs[0], mx.inputs[2])
        nt.links.new(mx.outputs[0], out.inputs[0])
        m.blend_method = 'BLEND'
        return
    if bsdf is None:
        return
    if n.startswith('lamp'):
        bsdf.inputs['Emission Color'].default_value = (1.0, 0.86, 0.66, 1); bsdf.inputs['Emission Strength'].default_value = 6
    if n.startswith('mirror'):
        bsdf.inputs['Metallic'].default_value = 1; bsdf.inputs['Roughness'].default_value = 0.02
    if n.startswith(('wall', 'slab', 'ext')):
        bsdf.inputs['Roughness'].default_value = 0.9


def setup_world_and_render():
    sc = bpy.context.scene
    w = bpy.data.worlds.new('sky'); sc.world = w; w.use_nodes = True
    nt = w.node_tree; bg = nt.nodes['Background']
    sky = nt.nodes.new('ShaderNodeTexSky'); sky.sky_type = 'NISHITA'
    sky.sun_disc = False; sky.sun_elevation = math.radians(28); sky.altitude = 200
    nt.links.new(sky.outputs[0], bg.inputs[0]); bg.inputs[1].default_value = cfg.get('sky', 0.35)
    sun = bpy.data.lights.new('sun', 'SUN'); sun.energy = cfg.get('sun', 3.5); sun.angle = math.radians(1.5)
    sun.color = (1.0, 0.95, 0.88)
    so = bpy.data.objects.new('sun', sun); sc.collection.objects.link(so)
    d = Vector(cfg.get('sun_dir', (0.45, -0.8, -0.45))).normalized()      # direction the light travels (Blender coords)
    so.rotation_euler = (-d).to_track_quat('Z', 'Y').to_euler()
    for L in cfg['lights']:                                               # warm ceiling area lights per room
        x0, y0, x1, y1 = L['rect']; z = FLOOR_Z[L['f']] + L.get('h', CEIL) - 0.03
        a = bpy.data.lights.new('room', 'AREA'); a.shape = 'RECTANGLE'
        a.size, a.size_y = abs(x1 - x0), abs(y1 - y0)
        a.energy = max(30, cfg.get('w_per_m2', 22) * a.size * a.size_y) * L.get('k', 1)
        a.color = (1.0, 0.85, 0.68)
        o = bpy.data.objects.new('room', a); sc.collection.objects.link(o)
        o.location = P((x0 + x1) / 2, (y0 + y1) / 2, z)                  # area lights face -Z (down) by default
    r = sc.render; r.engine = 'CYCLES'
    cy = sc.cycles; cy.device = 'CPU'; cy.samples = SAMPLES; cy.use_adaptive_sampling = True; cy.adaptive_threshold = 0.02
    cy.use_denoising = True; cy.denoiser = 'OPENIMAGEDENOISE'; cy.max_bounces = 8; cy.diffuse_bounces = 4
    cy.glossy_bounces = 4; cy.transmission_bounces = 8; cy.transparent_max_bounces = 16; cy.sample_clamp_indirect = 6
    cy.use_light_tree = True
    sc.view_settings.view_transform = 'AgX'; sc.view_settings.look = 'AgX - Medium High Contrast'
    sc.view_settings.exposure = cfg.get('exposure', 0.0)
    r.resolution_x = WIDTH; r.resolution_y = WIDTH // 2; r.resolution_percentage = 100
    r.image_settings.file_format = 'JPEG'; r.image_settings.quality = 88


def render_point(pt):
    sc = bpy.context.scene
    cam = bpy.data.cameras.new('pano'); cam.type = 'PANO'; cam.panorama_type = 'EQUIRECTANGULAR'
    cam.clip_start = 0.05
    co = bpy.data.objects.new('pano', cam); sc.collection.objects.link(co); sc.camera = co
    co.location = P(pt['x'], pt['y'], FLOOR_Z[pt['f']] + pt.get('h', 1.5))
    dx, dy = pt['look'][0] - pt['x'], pt['look'][1] - pt['y']
    co.rotation_euler = (math.radians(90), 0, math.atan2(-dx, -dy))      # image centre looks towards 'look'
    sc.render.filepath = os.path.join(OUT, pt['id'] + '.jpg')
    t = time.time(); bpy.ops.render.render(write_still=True)
    print(f"RENDERED {pt['id']} in {time.time() - t:.0f}s", flush=True)
    bpy.data.objects.remove(co)


pts = [p for p in cfg['points'] if which == 'all' or p['id'] == which]
by_glb = {}
for p in pts:
    by_glb.setdefault(p.get('variant', 1), []).append(p)
for v, group in by_glb.items():
    load_scene(os.path.join(HERE, f'house_v{v}.glb'))
    setup_world_and_render()
    for p in group:
        render_point(p)
