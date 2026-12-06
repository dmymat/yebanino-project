"""Draws clean 2D plans from plan_dom.json.

Outputs (next to this script):
  plan_parter.png / plan_poddasze.png   - 100 px = 1 m, for a background in Sweet Home 3D / Blender
  plan_parter.svg / plan_poddasze.svg   - vectors, 1 unit = 1 cm
  plan_dom.dxf                          - for CAD / SketchUp / Blender (metres, both floors side by side)

Run:  python make_plan_2d.py
"""
import json
import math
import os

from PIL import Image, ImageDraw, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
PX = 100          # pixels per metre in the PNG
MARGIN = 1.6      # metres around the plan


def load():
    with open(os.path.join(HERE, "plan_dom.json"), encoding="utf-8") as f:
        return json.load(f)


def wall_rect(w, a, b):
    """Rectangle (x0, y0, x1, y1) of the part of wall w between positions a and b along its axis."""
    h = w["t"] / 2
    if w["axis"] == "x":
        return (a, w["at"] - h, b, w["at"] + h)
    return (w["at"] - h, a, w["at"] + h, b)


def solid_spans(w):
    """Spans along the wall without openings."""
    spans, cur = [], w["from"]
    for o in sorted(w.get("openings", []), key=lambda o: o["from"]):
        if o["from"] > cur:
            spans.append((cur, o["from"]))
        cur = max(cur, o["to"])
    if cur < w["to"]:
        spans.append((cur, w["to"]))
    return spans


def floor_bounds(fl):
    xs, ys = [], []
    for w in fl["walls"]:
        x0, y0, x1, y1 = wall_rect(w, w["from"], w["to"])
        xs += [x0, x1]
        ys += [y0, y1]
    return min(xs), min(ys), max(xs), max(ys)


def font(size):
    for name in ("segoeui.ttf", "arial.ttf"):
        try:
            return ImageFont.truetype(name, size)
        except OSError:
            pass
    return ImageFont.load_default()


def draw_png(fl, path):
    bx0, by0, bx1, by1 = floor_bounds(fl)
    ox, oy = bx0 - MARGIN, by0 - MARGIN
    W = int((bx1 - bx0 + 2 * MARGIN) * PX)
    H = int((by1 - by0 + 2 * MARGIN) * PX) + 60
    im = Image.new("RGB", (W, H), "white")
    d = ImageDraw.Draw(im)

    def P(x, y):
        return ((x - ox) * PX, (y - oy) * PX + 60)

    def rect(r, **kw):
        (a, b), (c, e) = P(r[0], r[1]), P(r[2], r[3])
        d.rectangle([min(a, c), min(b, e), max(a, c), max(b, e)], **kw)

    # room floors
    tint = {"wood": (247, 240, 228), "tile": (230, 236, 242)}
    for room in fl["rooms"]:
        for r in room["rects"]:
            rect(r, fill=tint.get(room["finish"], (245, 245, 245)))

    # stairs (ground floor) - outline only
    st = fl.get("stairs")
    if st:
        sx0, sx1 = st["width_x"]
        y0, y1 = st["flight"]["y_from"], st["flight"]["y_to"]
        n = st["flight"]["steps"]
        for i in range(n + 1):
            y = y0 + (y1 - y0) * i / n
            d.line([P(sx0, y), P(sx1, y)], fill=(120, 120, 120), width=2)
        for key in ("start_winder", "end_winder"):
            wd = st[key]
            pts = wd["path"]
            d.line([P(*p) for p in pts], fill=(120, 120, 120), width=2)
            for p in pts:
                d.line([P(*wd["pivot"]), P(*p)], fill=(170, 170, 170), width=1)
        rect((sx0, st["start_winder"]["path"][1][1], sx1, st["end_winder"]["path"][-1][1]), outline=(90, 90, 90), width=2)

    # boxes (shafts, counters, cabinets)
    for bx in fl.get("boxes", []):
        if bx["min"][2] > 1.0:      # high beams/closures under the stairs are not drawn in plan
            continue
        r = (bx["min"][0], bx["min"][1], bx["max"][0], bx["max"][1])
        if bx["kind"] == "wall":
            rect(r, fill=(60, 60, 60))
        else:
            rect(r, fill=(225, 225, 225), outline=(110, 110, 110), width=2)

    # walls
    for w in fl["walls"]:
        col = (40, 40, 40) if w.get("ext") else (70, 70, 70)
        if w.get("h", fl["height"]) < 2.0:          # knee walls drawn lighter
            col = (120, 120, 120)
        for a, b in solid_spans(w):
            rect(wall_rect(w, a, b), fill=col)
        for o in w.get("openings", []):
            r = wall_rect(w, o["from"], o["to"])
            if o["kind"] == "passage":
                rect(r, fill="white")
                continue
            if o["kind"] in ("door", "door_ext"):
                # door: gap + leaf + swing arc
                rect(r, fill="white")
                width = o["to"] - o["from"]
                if o.get("slide"):                          # sliding door: leaf drawn parked beside the opening
                    off = (w["t"] / 2 + 0.03) * o.get("side", 1)
                    a2 = o["from"] - width if o["slide"] < 0 else o["to"]
                    if w["axis"] == "x":
                        d.line([P(a2, w["at"] + off), P(a2 + width, w["at"] + off)], fill=(150, 60, 60), width=3)
                    else:
                        d.line([P(w["at"] + off, a2), P(w["at"] + off, a2 + width)], fill=(150, 60, 60), width=3)
                    continue
                import math
                sw = 1 if o.get("flip") else -1            # swing side, same convention as the 3D viewer
                hinge_to = o.get("hinge") == "to"
                along = o["to"] if hinge_to else o["from"]
                dirn = -1 if hinge_to else 1              # from the hinge towards the free jamb
                if w["axis"] == "x":
                    H = (along, w["at"]); U = (dirn, 0); S = (0, sw)
                else:
                    H = (w["at"], along); U = (0, dirn); S = (-sw, 0)
                tip = (H[0] + S[0] * width, H[1] + S[1] * width)
                d.line([P(*H), P(*tip)], fill=(150, 60, 60), width=2)
                pts = [P(H[0] + width * (math.cos(t) * U[0] + math.sin(t) * S[0]), H[1] + width * (math.cos(t) * U[1] + math.sin(t) * S[1]))
                       for t in [k * math.pi / 2 / 24 for k in range(25)]]
                d.line(pts, fill=(190, 120, 120), width=1)
                continue
            else:
                # window / glass door: three thin lines
                rect(r, fill="white", outline=(40, 40, 40), width=1)
                if w["axis"] == "x":
                    d.line([P(o["from"], w["at"]), P(o["to"], w["at"])], fill=(40, 110, 200), width=3)
                else:
                    d.line([P(w["at"], o["from"]), P(w["at"], o["to"])], fill=(40, 110, 200), width=3)

    for rl in fl.get("railings", []):
        (ya, _), (yb, _) = rl["profile"][0], rl["profile"][-1]
        d.line([P(rl["at"], ya), P(rl["at"], yb)], fill=(40, 110, 200), width=2)

    for sl in fl.get("roof_slopes", []):
        x0, x1 = sl["x"]
        rect((x0, min(sl["y_low"], sl["y_high"]), x1, max(sl["y_low"], sl["y_high"])), outline=(200, 140, 60), width=1)

    # labels
    f1, f2 = font(26), font(20)
    for room in fl["rooms"]:
        x, y = P(*room["label"])
        d.text((x, y - 16), f'{room["id"]}  {room["ua"]}', fill=(20, 20, 20), font=f1, anchor="mm")
        d.text((x, y + 14), f'{room["area"]:.2f} m²', fill=(90, 90, 90), font=f2, anchor="mm")

    # overall dimensions (interior)
    ix0, iy0, ix1, iy1 = 0.0, 0.0, 5.30, 9.70
    yd = by1 + 0.6
    d.line([P(ix0, yd), P(ix1, yd)], fill="black", width=2)
    for x in (ix0, ix1):
        d.line([P(x, yd - 0.12), P(x, yd + 0.12)], fill="black", width=2)
    d.text(P((ix0 + ix1) / 2, yd + 0.25), f"{ix1 - ix0:.2f} m (wewn.)", fill="black", font=f2, anchor="mm")
    xd = bx1 + 0.6
    d.line([P(xd, iy0), P(xd, iy1)], fill="black", width=2)
    for y in (iy0, iy1):
        d.line([P(xd - 0.12, y), P(xd + 0.12, y)], fill="black", width=2)
    d.text(P(xd + 0.45, (iy0 + iy1) / 2), f"{iy1 - iy0:.2f} m", fill="black", font=f2, anchor="mm")

    # 1 m scale bar + title
    sx, sy = bx0, by1 + 1.2
    d.rectangle([*P(sx, sy - 0.05), *P(sx + 1, sy + 0.05)], fill="black")
    d.text(P(sx + 1.15, sy), "1 m", fill="black", font=f2, anchor="lm")
    d.text((20, 15), f'LOKAL A2 - {fl["name"].upper()}   (skala: 100 px = 1 m)', fill="black", font=font(30))
    im.save(path)


def write_svg(fl, path):
    bx0, by0, bx1, by1 = floor_bounds(fl)
    ox, oy = bx0 - 1, by0 - 1
    W, H = (bx1 - bx0 + 2) * 100, (by1 - by0 + 2) * 100

    def c(v, o):
        return round((v - o) * 100, 1)

    out = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{W:.0f}" height="{H:.0f}" viewBox="0 0 {W:.0f} {H:.0f}">',
           '<rect width="100%" height="100%" fill="white"/>']
    for room in fl["rooms"]:
        for r in room["rects"]:
            out.append(f'<rect x="{c(r[0], ox)}" y="{c(r[1], oy)}" width="{c(r[2], r[0])}" height="{c(r[3], r[1])}" fill="#f5efe4" stroke="none"><title>{room["id"]} {room["name"]}</title></rect>')
    for bx in fl.get("boxes", []):
        if bx["min"][2] > 1.0:
            continue
        fill = "#3c3c3c" if bx["kind"] == "wall" else "#e1e1e1"
        out.append(f'<rect x="{c(bx["min"][0], ox)}" y="{c(bx["min"][1], oy)}" width="{c(bx["max"][0], bx["min"][0])}" height="{c(bx["max"][1], bx["min"][1])}" fill="{fill}" stroke="#666"/>')
    for w in fl["walls"]:
        for a, b in solid_spans(w):
            r = wall_rect(w, a, b)
            out.append(f'<rect x="{c(r[0], ox)}" y="{c(r[1], oy)}" width="{c(r[2], r[0])}" height="{c(r[3], r[1])}" fill="#282828"><title>{w["id"]}</title></rect>')
        for o in w.get("openings", []):
            r = wall_rect(w, o["from"], o["to"])
            col = "#9b3c3c" if o["kind"].startswith("door") else "#2870c8"
            out.append(f'<rect x="{c(r[0], ox)}" y="{c(r[1], oy)}" width="{c(r[2], r[0])}" height="{c(r[3], r[1])}" fill="none" stroke="{col}" stroke-width="2"><title>{o["kind"]}</title></rect>')
    for room in fl["rooms"]:
        x, y = room["label"]
        out.append(f'<text x="{c(x, ox)}" y="{c(y, oy)}" font-family="Segoe UI, Arial" font-size="22" text-anchor="middle">{room["id"]} {room["ua"]} {room["area"]:.2f} m²</text>')
    out.append("</svg>")
    with open(path, "w", encoding="utf-8") as f:
        f.write("\n".join(out))


def write_dxf(data, path):
    try:
        import ezdxf
    except ImportError:
        print("ezdxf not installed - skipping DXF")
        return
    doc = ezdxf.new("R2010")
    doc.units = ezdxf.units.M
    msp = doc.modelspace()
    for i, fl in enumerate(data["floors"]):
        dx = i * 8.0                      # floors side by side
        lay = fl["name"]
        for sub, col in (("_SCIANY", 7), ("_OKNA_DRZWI", 5), ("_POMIESZCZENIA", 3), ("_OPISY", 2)):
            doc.layers.add(lay + sub, color=col)

        def poly(r, layer):
            x0, y0, x1, y1 = r
            pts = [(x0 + dx, -y0), (x1 + dx, -y0), (x1 + dx, -y1), (x0 + dx, -y1)]
            msp.add_lwpolyline(pts, close=True, dxfattribs={"layer": layer})

        for w in fl["walls"]:
            for a, b in solid_spans(w):
                poly(wall_rect(w, a, b), lay + "_SCIANY")
            for o in w.get("openings", []):
                poly(wall_rect(w, o["from"], o["to"]), lay + "_OKNA_DRZWI")
        for bx in fl.get("boxes", []):
            if bx["min"][2] > 1.0:
                continue
            poly((bx["min"][0], bx["min"][1], bx["max"][0], bx["max"][1]), lay + "_SCIANY")
        for room in fl["rooms"]:
            for r in room["rects"]:
                poly(r, lay + "_POMIESZCZENIA")
            x, y = room["label"]
            msp.add_text(f'{room["id"]} {room["name"]} {room["area"]} m2', height=0.18,
                         dxfattribs={"layer": lay + "_OPISY"}).set_placement((x + dx, -y))
    doc.saveas(path)


if __name__ == "__main__":
    data = load()
    for fl in data["floors"]:
        n = fl["name"].lower()
        draw_png(fl, os.path.join(HERE, f"plan_{n}.png"))
        write_svg(fl, os.path.join(HERE, f"plan_{n}.svg"))
    write_dxf(data, os.path.join(HERE, "plan_dom.dxf"))
    print("done")
