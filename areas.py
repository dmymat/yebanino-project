"""Finish areas (m²) per floor, computed from plan_dom.json + furniture.json (same geometry as the 3D model).

python areas.py          -> prints a table per room and writes nothing
build_viewer.py imports compute() and embeds the result into docs/index.html (side panel).

Method: the floor plan is rasterised on a 1 cm grid. Each free cell belongs to a room (smallest room rect wins,
the living room is what is left). Wall area of a room = length of its boundary against solid walls / shafts x the
ceiling height at that point (the attic uses the real sloped-ceiling height), minus door / window openings,
plus the dormer cheek triangles. Wall tiles = the "tiles" panels of furniture.json (+ tiled WC installation boxes,
shower tray rim). Ceiling = room plan area, sloped parts stretched by the slope. Stairs: treads, risers and the
side faces that look into the living room.
"""
import json
import math
import os

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
RES = 0.01
WC, BATH, KITCHEN, LIVING = '1/5', '2/3', '1/3', '1/4'


def load():
    plan = json.load(open(os.path.join(HERE, 'plan_dom.json'), encoding='utf-8'))
    furn = json.load(open(os.path.join(HERE, 'furniture.json'), encoding='utf-8'))
    return plan, furn


def wall_rect(w):
    t = w['t'] / 2
    if w['axis'] == 'x':
        return w['from'], w['at'] - t, w['to'], w['at'] + t
    return w['at'] - t, w['from'], w['at'] + t, w['to']


def tri_plane(tr):
    (x1, y1, z1), (x2, y2, z2), (x3, y3, z3) = tr
    a = np.array([[x1, y1, 1], [x2, y2, 1], [x3, y3, 1]], float)
    return np.linalg.solve(a, [z1, z2, z3])          # z = p0*x + p1*y + p2


def in_tri(px, py, tr):
    (x1, y1, _), (x2, y2, _), (x3, y3, _) = tr
    d = (y2 - y3) * (x1 - x3) + (x3 - x2) * (y1 - y3)
    a = ((y2 - y3) * (px - x3) + (x3 - x2) * (py - y3)) / d
    b = ((y3 - y1) * (px - x3) + (x1 - x3) * (py - y3)) / d
    return (a >= -1e-9) & (b >= -1e-9) & (1 - a - b >= -1e-9)


def ceiling_fn(fl):
    """vectorised ceiling height + slope stretch factor at plan points (X, Y)"""
    H = fl['height']

    def f(X, Y):
        Z = np.full(X.shape, H, float); K = np.ones(X.shape, float)
        if fl['name'] == 'Parter':                     # WC under the stair soffit (heights as tiled in the model)
            m = (X < 1.31) & (Y > 5.5) & (Y < 5.8); Z[m] = 1.8
            m = (X < 1.31) & (Y >= 5.8) & (Y < 6.66); Z[m] = 2.05
        for s in fl.get('roof_slopes', []):
            x0, x1 = s['x']; ya, yb = sorted((s['y_low'], s['y_high']))
            m = (X >= x0) & (X <= x1) & (Y >= ya) & (Y <= yb)
            t = (Y[m] - s['y_low']) / (s['y_high'] - s['y_low'])
            Z[m] = s['z_low'] + t * (s['z_high'] - s['z_low'])
            K[m] = math.hypot(1, (s['z_high'] - s['z_low']) / (s['y_high'] - s['y_low']))
        for tr in fl.get('ceiling_tris', []):
            p = tri_plane(tr); m = in_tri(X, Y, tr)
            Z[m] = p[0] * X[m] + p[1] * Y[m] + p[2]; K[m] = math.sqrt(1 + p[0] ** 2 + p[1] ** 2)
        return Z, K
    return f


def stairs_area(fl, rise):
    st = fl.get('stairs')
    if not st:
        return None
    r = rise / st['risers']
    x0, x1 = st['width_x']
    treads, risers, side, k = 0.0, 0.0, 0.0, 0
    blocked = st.get('blocked_to_y', 99)

    def split(path, n):
        pts = [np.array(p, float) for p in path]
        segs = list(zip(pts[:-1], pts[1:])); total = sum(np.linalg.norm(b - a) for a, b in segs)

        def at(d):
            for a, b in segs:
                L = np.linalg.norm(b - a)
                if d <= L + 1e-9:
                    return a + (b - a) * (d / L if L else 0)
                d -= L
            return segs[-1][1]
        out = []
        for i in range(n):
            d0, d1 = total * i / n, total * (i + 1) / n; ps = [at(d0)]; acc = 0
            for a, b in segs:
                acc += np.linalg.norm(b - a)
                if d0 + 1e-6 < acc < d1 - 1e-6:
                    ps.append(b)
            ps.append(at(d1)); out.append(ps)
        return out

    def poly_area(ps):
        return abs(sum(ps[i][0] * ps[i - 1][1] - ps[i - 1][0] * ps[i][1] for i in range(len(ps)))) / 2

    def winder(wd):
        nonlocal treads, risers, side, k
        piv = np.array(wd['pivot'], float)
        for ps in split(wd['path'], wd['steps']):
            k += 1
            treads += poly_area([piv] + ps)
            risers += np.linalg.norm(ps[0] - piv) * r
            th = min(k * r, 0.32)
            for a, b in zip(ps[:-1], ps[1:]):                   # outer edges open to the room: the garden-side edge (y = min)
                if abs(a[1] - b[1]) < 1e-6 and a[1] < 3.0:
                    side += abs(b[0] - a[0]) * th
    winder(st['start_winder'])
    f = st['flight']; d = (f['y_to'] - f['y_from']) / f['steps']
    for i in range(f['steps']):
        k += 1
        ya, yb = f['y_from'] + i * d, f['y_from'] + (i + 1) * d
        treads += (x1 - x0) * d; risers += (x1 - x0) * r
        side += max(0.0, min(yb, blocked) - ya) * min(k * r, 0.32)     # face towards the living room (x = x1), up to the WC wall
    winder(st['end_winder'])
    risers += (x1 - x0) * r                                             # last riser up to the attic floor
    return {'treads': treads, 'risers': risers, 'side': side, 'total': treads + risers + side, 'n': st['risers']}


def compute():
    plan, furn = load()
    floors = plan['floors']
    out = []
    for fi, fl in enumerate(floors):
        rooms = fl['rooms']
        xs = [-1.0, 6.0]; ys = [-1.0, 11.0]
        nx, ny = int((xs[1] - xs[0]) / RES), int((ys[1] - ys[0]) / RES)
        cx = xs[0] + (np.arange(nx) + 0.5) * RES; cy = ys[0] + (np.arange(ny) + 0.5) * RES
        X, Y = np.meshgrid(cx, cy)                     # [ny, nx]

        def box(x0, y0, x1, y1):
            return (X > min(x0, x1)) & (X < max(x0, x1)) & (Y > min(y0, y1)) & (Y < max(y0, y1))
        solid = np.zeros(X.shape, bool)
        for w in fl['walls']:
            solid |= box(*wall_rect(w))
        for b in fl.get('boxes', []):
            if b['kind'] == 'wall' and b['min'][2] < 0.5:      # floor-standing only (not the closures up under the stair)
                solid |= box(b['min'][0], b['min'][1], b['max'][0], b['max'][1])
        lab = np.full(X.shape, -1, int)
        order = sorted(range(len(rooms)), key=lambda i: -sum((r[2] - r[0]) * (r[3] - r[1]) for r in rooms[i]['rects']))
        for i in order:                                # big first, smaller rooms overwrite
            for r in rooms[i]['rects']:
                lab[box(*r) & ~solid] = i
        st = fl.get('stairs')
        stair = np.zeros(X.shape, bool)
        if st:
            stair = box(st['width_x'][0], st['start_winder']['path'][1][1], st['width_x'][1], st.get('blocked_to_y', 0)) & (lab == rooms.index(next(r for r in rooms if r['id'] == LIVING)))
        Z, K = ceiling_fn(fl)(X, Y)
        cell = RES * RES
        R = {r['id']: {'floor': 0.0, 'ceil': 0.0, 'wall': 0.0, 'open': 0.0, 'tile_w': 0.0, 'extra': 0.0} for r in rooms}
        for i, room in enumerate(rooms):
            m = lab == i
            R[room['id']]['floor'] = float((m & ~stair).sum() * cell)
            R[room['id']]['ceil'] = float((K[m]).sum() * cell)
        # walls: room cell next to a solid cell (4-neighbourhood), height = ceiling there
        for dy, dx in ((0, 1), (0, -1), (1, 0), (-1, 0)):
            nb = np.roll(np.roll(solid, dy, 0), dx, 1)
            edge = (lab >= 0) & nb
            for i, room in enumerate(rooms):
                R[room['id']]['wall'] += float(Z[edge & (lab == i)].sum() * RES)
        for s in fl.get('roof_slopes', []):            # dormer cheek triangle (step from the dormer ceiling down to the slope)
            a = 0.5 * abs(s['y_high'] - s['y_low']) * ((s.get('cheek_top') or s['z_high']) - s['z_low'])
            j = lab[int((((s['y_low'] + s['y_high']) / 2) - ys[0]) / RES), int((s['x'][0] - 0.1 - xs[0]) / RES)]
            if j >= 0:
                R[rooms[j]['id']]['wall'] += a

        def room_at(x, y):
            i_, j_ = int((y - ys[0]) / RES), int((x - xs[0]) / RES)
            return lab[i_, j_] if 0 <= i_ < ny and 0 <= j_ < nx else -1
        for w in fl['walls']:                           # door / window openings
            for o in w.get('openings', []):
                if o['kind'] == 'passage':
                    continue
                mid = (o['from'] + o['to']) / 2
                for sgn in (-1, 1):
                    off = w['at'] + sgn * (w['t'] / 2 + 0.03)
                    x, y = (mid, off) if w['axis'] == 'x' else (off, mid)
                    j = room_at(x, y)
                    if j < 0:
                        continue
                    zc = float(ceiling_fn(fl)(np.array([x]), np.array([y]))[0][0])
                    R[rooms[j]['id']]['open'] += (o['to'] - o['from']) * max(0.0, min(o['head'], zc) - o['sill'])
        for it in furn['items']:                       # wall tiles
            if it['f'] != fl['name']:
                continue
            if it['t'] == 'tiles':
                R[it['room']]['tile_w'] += max(it['x1'] - it['x0'], it['y1'] - it['y0']) * (it['z1'] - it['z0'])
            elif it['t'] == 'toilet' and it.get('tiled'):  # tiled installation box 1.2 high, 0.2 deep: top + free sides
                fw = it.get('frame', it['w'])
                free_sides = 0 if fw >= 1.3 else 2
                R[it['room']]['extra'] += fw * 0.2 + free_sides * 0.2 * 1.2
            elif it['t'] == 'shower' and it.get('envelope'):
                R[it['room']]['extra'] += it['w'] * it.get('raise', 0.03)    # tray rim towards the room
        rise = floors[fi + 1]['elevation'] - fl['elevation'] if fi + 1 < len(floors) else fl['height']
        S = stairs_area(fl, rise)
        rr = []
        for room in rooms:
            v = R[room['id']]
            if room['id'] in (WC, BATH):                 # wet rooms: tiled floor to ceiling
                v['tile_w'] = max(v['tile_w'], v['wall'] - v['open'])
            v['tile_w'] += v['extra']
            paint = max(0.0, v['wall'] - v['open'] - v['tile_w'] + v['extra'])
            rr.append({'id': room['id'], 'ua': room['ua'], 'ua2': room.get('ua2'), 'finish': room['finish'],
                       'floor': round(v['floor'], 2), 'ceil': round(v['ceil'], 2), 'wall_gross': round(v['wall'], 2),
                       'open': round(v['open'], 2), 'tile_w': round(v['tile_w'], 2), 'paint': round(paint, 2)})
        out.append({'name': fl['name'], 'rooms': rr, 'stairs': {k: round(float(v), 2) for k, v in S.items()} if S else None})
    return out


def summary(data):
    res = []
    for f in data:
        rs = f['rooms']
        wet = [r for r in rs if r['id'] in (WC, BATH)]
        s = {
            'name': f['name'],
            'floor_tile': sum(r['floor'] for r in rs if r['finish'] == 'tile'),
            'floor_wood': sum(r['floor'] for r in rs if r['finish'] != 'tile'),
            'wall_tile': sum(r['tile_w'] for r in rs),
            'kitchen_tile': sum(r['tile_w'] for r in rs if r['id'] == KITCHEN),
            'wet': [{'id': r['id'], 'ua': r['ua'], 'floor': r['floor'], 'wall': r['tile_w']} for r in wet],
            'paint': sum(r['paint'] for r in rs),
            'ceil': sum(r['ceil'] for r in rs),
            'stairs': f['stairs'],
            'rooms': rs,
        }
        res.append({k: (round(v, 2) if isinstance(v, float) else v) for k, v in s.items()})
    return res


if __name__ == '__main__':
    import sys
    sys.stdout.reconfigure(encoding='utf-8')
    for f in summary(compute()):
        print('=====', f['name'])
        for r in f['rooms']:
            print(f"  {r['id']:4} {r['ua']:22} floor {r['floor']:6.2f} ({r['finish']:4}) ceil {r['ceil']:6.2f}  walls {r['wall_gross']:6.2f}"
                  f" - open {r['open']:5.2f} - tile {r['tile_w']:5.2f} = paint {r['paint']:6.2f}")
        print({k: v for k, v in f.items() if k != 'rooms'})
