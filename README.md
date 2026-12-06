# LOKAL A2 — 3D

Schematic furnished 3D model of a two-storey flat (Parter + Poddasze), viewable in the browser and on mobile.

- Live page: GitHub Pages from `docs/` (`docs/index.html`).
- Source of truth: `plan_dom.json` (walls, openings, rooms, roof) and `furniture.json` (furniture, decor).
- `build_viewer.py` — builds `docs/index.html` from `viewer_template.html` + the JSON files.
- `make_plan_2d.py` — 2D plans (PNG / SVG / DXF).
- `check_layout.py` — collisions, use zones and reachability check (`checks/`).
