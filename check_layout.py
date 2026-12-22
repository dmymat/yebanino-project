"""Checks the furniture layout from furniture.json against plan_dom.json.

  - collisions: furniture vs walls / shafts / stairs / other furniture
  - use zone:   free space in front of each item (to open a wardrobe, sit at a desk, use a WC...)
  - doors:      door swing area must be free
  - passage:    every use zone must be reachable from the entrance / top of the stairs
                by a person needing a 0.60 m wide path

Run:  python check_layout.py     -> report in the console + checks/kontrola_<floor>.png
"""
import json
import os

import numpy as np
from PIL import Image, ImageDraw

HERE = os.path.dirname(os.path.abspath(__file__))
RES = 0.02                    # raster cell, m
PERSON_R = 0.27               # 0.54 m body width (doors 0.6-0.7 m must still pass)
X0, Y0, X1, Y1 = -0.8, -1.0, 6.0, 10.6

SIZES = {"chair": (0.45, 0.5), "bar_stool": (0.4, 0.4), "office_chair": (0.6, 0.6)}
NOT_ON_FLOOR = {"decor", "rug", "pendant", "hood", "mirror", "tiles", "kitchen_wall", "towels", "socket"}
SEATS = {"chair", "bar_stool", "office_chair"}
# required free depth in front of the item (m) and a human-readable name
USE = {
    "sofa": (0.40, "диван"), "corner_sofa": (0.0, "кутовий диван"),   # seats are reached from the open side of the L, not checked "tv_unit": (0.50, "ТВ-тумба"), "kitchen_base": (0.90, "кухонна шафа"),
    "fridge": (0.90, "холодильник"), "wardrobe": (0.60, "шафа"), "shelves": (0.60, "стелаж"),
    "toilet": (0.60, "унітаз"), "small_basin": (0.55, "умивальник"), "vanity": (0.70, "умивальник"),
    "shower": (0.70, "душ"), "washer_stack": (0.70, "пралки"), "desk": (0.75, "стіл"),
    "bench": (0.55, "лавка"), "tech_corner": (0.60, "котел / бойлер"), "laundry_basket": (0.40, "кошик"),
    "low_cabinet": (0.50, "тумба"), "dresser": (0.60, "комод"), "bed": (0.50, "ліжко"), "bar_top": (0.0, "барна стійка"),
    "bath_cabinet": (0.50, "шафка"), "toddler_bed": (0.50, "дитяче ліжко"), "kids_table": (0.0, "дитячий столик"), "corner_shelves": (0.50, "кутові полиці"), "printer_cabinet": (0.70, "шафа з 3D-принтерами"), "pantry_shelves": (0.50, "стелаж комори"), "chest_freezer": (0.55, "морозилка"),
}
FRONT = {0: (0, 1), 90: (1, 0), 180: (0, -1), 270: (-1, 0)}
START = {"Parter": (1.5, 9.35), "Poddasze": (1.8, 6.2)}


def load():
    with open(os.path.join(HERE, "plan_dom.json"), encoding="utf-8") as f:
        plan = json.load(f)
    with open(os.path.join(HERE, "furniture.json"), encoding="utf-8") as f:
        furn = json.load(f)
    return plan, furn


class Grid:
    def __init__(self):
        self.nx = int((X1 - X0) / RES)
        self.ny = int((Y1 - Y0) / RES)

    def idx(self, r):
        x0, y0, x1, y1 = r
        return (slice(max(0, int(round((min(y0, y1) - Y0) / RES))), max(0, int(round((max(y0, y1) - Y0) / RES)))),
                slice(max(0, int(round((min(x0, x1) - X0) / RES))), max(0, int(round((max(x0, x1) - X0) / RES)))))

    def new(self, val=False):
        return np.full((self.ny, self.nx), val)


def item_rect(it):
    if it["t"] == "tiles":
        return (it["x0"], it["y0"], it["x1"], it["y1"])
    w, d = it.get("w"), it.get("d")
    if w is None:
        w, d = SIZES.get(it["t"], (0.5, 0.5))
    r = int(it.get("r", 0)) % 360
    hx, hy = (w / 2, d / 2) if r % 180 == 0 else (d / 2, w / 2)
    return (it["x"] - hx, it["y"] - hy, it["x"] + hx, it["y"] + hy)


def front_zone(it, depth):
    x0, y0, x1, y1 = item_rect(it)
    fx, fy = FRONT[int(it.get("r", 0)) % 360]
    if fx == 1:
        return (x1, y0, x1 + depth, y1)
    if fx == -1:
        return (x0 - depth, y0, x0, y1)
    if fy == 1:
        return (x0, y1, x1, y1 + depth)
    return (x0, y0 - depth, x1, y0)


def bed_side_zones(it, depth):
    """Long sides of a bed (the bed's length runs along local z)."""
    x0, y0, x1, y1 = item_rect(it)
    if int(it.get("r", 0)) % 180 == 0:      # length along Y -> long sides are left/right
        return [(x0 - depth, y0 + 0.3, x0, y1), (x1, y0 + 0.3, x1 + depth, y1)]
    return [(x0, y0 - depth, x1, y0), (x0, y1, x1, y1 + depth)]


def dining_chairs(it):
    out = []
    n = it.get("chairs", 0)
    w, d = it["w"], it["d"]
    r = int(it.get("r", 0)) % 360
    for i in range(n):
        for side in (-1, 1):
            lx, lz = -w / 2 + (i + 0.5) * w / n, side * (d / 2 + 0.12)
            if r == 0:
                cx, cy = lx, lz
            elif r == 90:
                cx, cy = lz, -lx
            elif r == 180:
                cx, cy = -lx, -lz
            else:
                cx, cy = -lz, lx
            sx, sy = (0.45, 0.5) if r % 180 == 0 else (0.5, 0.45)
            out.append((it["x"] + cx - sx / 2, it["y"] + cy - sy / 2, it["x"] + cx + sx / 2, it["y"] + cy + sy / 2))
    return out


def wall_rects(fl):
    rects = []
    for w in fl["walls"]:
        h = w["t"] / 2

        def R(a, b):
            return (a, w["at"] - h, b, w["at"] + h) if w["axis"] == "x" else (w["at"] - h, a, w["at"] + h, b)
        cur = w["from"]
        for o in sorted(w.get("openings", []), key=lambda o: o["from"]):
            if o["from"] > cur:
                rects.append(R(cur, o["from"]))
            if o["sill"] > 0.05:
                rects.append(R(o["from"], o["to"]))
            cur = max(cur, o["to"])
        if cur < w["to"]:
            rects.append(R(cur, w["to"]))
    for b in fl.get("boxes", []):
        if b["kind"] == "counter" or b["min"][2] > 1.0:   # counters come from furniture; high boxes (beams under the stairs) don't block the floor
            continue
        rects.append((b["min"][0], b["min"][1], b["max"][0], b["max"][1]))
    for rl in fl.get("railings", []):
        us = [p[0] for p in rl["profile"]]
        rects.append((rl["at"] - 0.03, min(us), rl["at"] + 0.03, max(us)) if rl["axis"] == "y"
                     else (min(us), rl["at"] - 0.03, max(us), rl["at"] + 0.03))
    st = fl.get("stairs")
    if st:
        x0, x1 = st["width_x"]
        y_end = st.get("blocked_to_y", st["end_winder"]["path"][-1][1])   # under the high part of the flight people can walk (WC)
        rects.append((x0, st["start_winder"]["path"][1][1], x1, y_end))
    return rects


def door_swings(fl):
    out = []
    for w in fl["walls"]:
        for o in w.get("openings", []):
            if o["kind"] != "door" or o.get("slide"):     # sliding doors do not swing
                continue
            L = o["to"] - o["from"]
            sg = 1 if o.get("flip") else -1
            if w["axis"] == "x":
                out.append((w["id"], (o["from"], min(w["at"], w["at"] + sg * L), o["to"], max(w["at"], w["at"] + sg * L))))
            else:
                out.append((w["id"], (min(w["at"], w["at"] - sg * L), o["from"], max(w["at"], w["at"] - sg * L), o["to"])))
    return out


def overlap(a, b, tol=0.015):
    return min(a[2], b[2]) - max(a[0], b[0]) > tol and min(a[3], b[3]) - max(a[1], b[1]) > tol


def dilate(mask, r_cells):
    """Binary dilation with a disk (numpy only)."""
    out = mask.copy()
    ys, xs = np.nonzero(np.ones((2 * r_cells + 1, 2 * r_cells + 1)))
    for dy, dx in zip(ys - r_cells, xs - r_cells):
        if dx * dx + dy * dy > r_cells * r_cells:
            continue
        sh = np.roll(np.roll(mask, dy, 0), dx, 1)
        out |= sh
    return out


def flood(free, start):
    from collections import deque
    seen = np.zeros_like(free)
    if not free[start]:
        return seen
    q = deque([start])
    seen[start] = True
    H, W = free.shape
    while q:
        y, x = q.popleft()
        for dy, dx in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            ny, nx = y + dy, x + dx
            if 0 <= ny < H and 0 <= nx < W and free[ny, nx] and not seen[ny, nx]:
                seen[ny, nx] = True
                q.append((ny, nx))
    return seen


def check_floor(fl, items, G):
    problems = []
    walk = G.new(False)
    for room in fl["rooms"]:
        for r in room["rects"]:
            walk[G.idx(r)] = True
    for w in fl["walls"]:                         # doorways are walkable
        if w.get("ext"):
            continue
        h = w["t"] / 2 + 0.01
        for o in w.get("openings", []):
            if o["sill"] <= 0.05:
                r = (o["from"], w["at"] - h, o["to"], w["at"] + h) if w["axis"] == "x" else (w["at"] - h, o["from"], w["at"] + h, o["to"])
                walk[G.idx(r)] = True
    walls = wall_rects(fl)
    obst = G.new(False)
    for r in walls:
        obst[G.idx(r)] = True

    solid = []                                   # (name, rect, item)
    for it in items:
        if it["t"] in NOT_ON_FLOOR or it.get("z", 0) > 1.0:   # wall-hung above head height
            continue
        name = f'{it.get("room", "?")} {USE.get(it["t"], (0, it["t"]))[1]}'
        solid.append((name, item_rect(it), it))
        if it.get("w2"):                         # L-shaped sofa: the return at the local +x end, towards the front
            r_ = int(it.get("r", 0)) % 360
            sx, sy = {0: (1, 0), 90: (0, -1), 180: (-1, 0), 270: (0, 1)}[r_]
            if it.get("mirror"):
                sx, sy = -sx, -sy
            fx, fy = FRONT[r_]
            w_, d_ = it["w"], it["d"]
            pts = [(it["x"] + sx * a + fx * b, it["y"] + sy * a + fy * b) for a in (w_ / 2 - d_, w_ / 2) for b in (d_ / 2, it["w2"] - d_ / 2)]
            xs, ys = [p[0] for p in pts], [p[1] for p in pts]
            solid.append((f'{it.get("room", "?")} диван (кут)', (min(xs), min(ys), max(xs), max(ys)), dict(it, t="sofa_return")))
        if it.get("frame"):                      # concealed WC frame: full width, 0.2 m deep, at the back
            fr = dict(it, t="frame", w=it["frame"], d=0.2)
            fx, fy = FRONT[int(it.get("r", 0)) % 360]
            fr["x"] -= fx * (it["d"] / 2 - 0.1); fr["y"] -= fy * (it["d"] / 2 - 0.1)
            sx, sy = {0: (1, 0), 90: (0, -1), 180: (-1, 0), 270: (0, 1)}[int(it.get("r", 0)) % 360]
            fr["x"] += sx * it.get("frame_off", 0); fr["y"] += sy * it.get("frame_off", 0)
            solid.append((f'{it.get("room", "?")} інсталяція', item_rect(fr), fr))
        if it["t"] == "dining_table":
            for c in dining_chairs(it):
                solid.append((f'{it.get("room", "?")} стілець', c, {"t": "chair"}))

    # 1) collisions with walls / stairs
    st = fl.get("stairs")
    stairs_rect = None
    if st:
        stairs_rect = (st["width_x"][0], st["start_winder"]["path"][1][1], st["width_x"][1], st.get("blocked_to_y", st["end_winder"]["path"][-1][1]))
    for name, r, it in solid:
        for wr in walls:
            if it.get("under_stairs") and wr == stairs_rect:   # low item in the open space under the flight
                continue
            if overlap(r, wr):
                problems.append(f"КОЛІЗІЯ зі стіною/сходами: {name} {tuple(round(v, 2) for v in r)}")
                break
        inside = walk[G.idx(r)]
        if inside.size and inside.mean() < 0.97:
            problems.append(f"ВИХОДИТЬ за межі кімнат: {name}")
    # 2) collisions between items (seats may tuck under tables / bar)
    for i in range(len(solid)):
        for j in range(i + 1, len(solid)):
            a, b = solid[i], solid[j]
            pair = {a[2]["t"], b[2]["t"]}
            if pair & SEATS and pair & {"dining_table", "desk", "bar_top", "chair"}:
                continue
            if pair in ({"toilet", "frame"}, {"corner_sofa", "sofa_return"}):
                continue
            if overlap(a[1], b[1]):
                problems.append(f"КОЛІЗІЯ: {a[0]} ↔ {b[0]}")
    # 3) door swings
    for wid, sw in door_swings(fl):
        for name, r, it in solid:
            if overlap(sw, r):
                problems.append(f"ДВЕРІ ({wid}) б'ються об: {name}")

    obst_noseat = obst.copy()
    for name, r, it in solid:
        obst[G.idx(r)] = True
        if it["t"] not in SEATS:
            obst_noseat[G.idx(r)] = True
    obst_nokitchen = obst_noseat.copy()          # L-shaped kitchen: the corner of one run is the worktop of the other
    for name, r, it in solid:
        if it["t"] == "kitchen_base":
            obst_nokitchen[G.idx(r)] = False
    for wr in walls:
        obst_nokitchen[G.idx(wr)] = True
    free = walk & ~obst
    free_use = walk & ~obst_noseat               # a chair in front of a desk does not block the desk
    rc = int(round(PERSON_R / RES))
    body_free = ~dilate(~free_use, rc)           # cells where a person fits (chairs / stools can be pushed aside)
    sy, sx = int((START[fl["name"]][1] - Y0) / RES), int((START[fl["name"]][0] - X0) / RES)
    reach = flood(body_free, (sy, sx))
    reach_area = dilate(reach, rc)               # area actually touched by the person

    # 4) use zones
    zones = []
    for name, r, it in solid:
        t = it["t"]
        if t not in USE or USE[t][0] == 0:
            continue
        depth = USE[t][0]
        if "use_dir" in it:
            it = dict(it, r={(0, 1): 0, (1, 0): 90, (0, -1): 180, (-1, 0): 270}[tuple(it["use_dir"])])
        cand = [tuple(it["use_rect"])] if "use_rect" in it else bed_side_zones(it, depth) if t == "bed" else [front_zone(it, depth)]
        ok_any = False
        for z in cand:
            sl = G.idx(z)
            fz = (walk & ~obst_nokitchen) if t == "kitchen_base" else free_use
            fr = fz[sl].mean() if fz[sl].size else 0
            rc_ = reach_area[sl].mean() if reach_area[sl].size else 0
            zones.append((z, fr > 0.85 and rc_ > 0.6))
            if fr > 0.85 and rc_ > 0.6:
                ok_any = True
        if not ok_any:
            problems.append(f"НЕЗРУЧНО/НЕДОСЯЖНО: {name} — перед ним менше {depth:.2f} м вільного місця або туди не пройти")
    return problems, walk, obst, solid, reach_area, zones, walls


def draw(fl, G, walk, obst, solid, reach, zones, walls, path):
    S = 60
    im = Image.new("RGB", (G.nx * S // 50, G.ny * S // 50), "white")
    small = np.zeros((G.ny, G.nx, 3), np.uint8)
    small[:] = (235, 235, 235)
    small[walk] = (255, 255, 255)
    small[reach & walk] = (214, 240, 214)
    small[obst] = (200, 200, 200)
    im = Image.fromarray(small).resize((G.nx * 3, G.ny * 3), Image.NEAREST)
    d = ImageDraw.Draw(im)

    def P(x, y):
        return ((x - X0) / RES * 3, (y - Y0) / RES * 3)
    for r in walls:
        d.rectangle([*P(r[0], r[1]), *P(r[2], r[3])], fill=(60, 60, 60))
    for name, r, it in solid:
        d.rectangle([*P(r[0], r[1]), *P(r[2], r[3])], outline=(40, 80, 160), width=2)
    for z, ok in zones:
        d.rectangle([*P(z[0], z[1]), *P(z[2], z[3])], outline=(30, 150, 30) if ok else (220, 30, 30), width=2)
    im.save(path)


def main():
    plan, furn = load()
    G = Grid()
    os.makedirs(os.path.join(HERE, "checks"), exist_ok=True)
    total = 0
    for fl in plan["floors"]:
        all_items = [i for i in furn["items"] if i["f"] == fl["name"]]
        vl = lambda i: [i["variant"]] if isinstance(i.get("variant"), int) else (i.get("variant") or [])
        variants = sorted({v for i in all_items for v in vl(i)}) or [None]
        for v in variants:     # layout options: items without "variant" belong to every option
            items = [i for i in all_items if "variant" not in i or v in vl(i)]
            problems, walk, obst, solid, reach, zones, walls = check_floor(fl, items, G)
            sfx = f"_v{v}" if v else ""
            draw(fl, G, walk, obst, solid, reach, zones, walls, os.path.join(HERE, "checks", f'kontrola_{fl["name"].lower()}{sfx}.png'))
            print(f'== {fl["name"]}{" variant " + str(v) if v else ""}: {len(solid)} items, {len(problems)} problems')
            for p in problems:
                print("  -", p)
            total += len(problems)
    print("TOTAL PROBLEMS:", total)


if __name__ == "__main__":
    import sys
    sys.stdout.reconfigure(encoding="utf-8")
    main()
