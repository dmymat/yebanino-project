"""Builds docs/index.html (the 3D viewer) from viewer_template.html + plan_dom.json + furniture.json.

Run after any change to the JSON files:   python build_viewer.py
The docs/ folder is ready for GitHub Pages (Settings -> Pages -> Branch: main, folder: /docs).
"""
import json
import os

import areas

HERE = os.path.dirname(os.path.abspath(__file__))


def main():
    with open(os.path.join(HERE, "viewer_template.html"), encoding="utf-8") as f:
        html = f.read()
    with open(os.path.join(HERE, "plan_dom.json"), encoding="utf-8") as f:
        plan = json.load(f)
    with open(os.path.join(HERE, "furniture.json"), encoding="utf-8") as f:
        furn = json.load(f)
    html = html.replace("/*__PLAN__*/null", json.dumps(plan, ensure_ascii=False))
    html = html.replace("/*__FURN__*/null", json.dumps(furn, ensure_ascii=False))
    html = html.replace("/*__AREAS__*/null", json.dumps(areas.summary(areas.compute()), ensure_ascii=False))
    out = os.path.join(HERE, "docs")
    os.makedirs(out, exist_ok=True)
    with open(os.path.join(out, "index.html"), "w", encoding="utf-8") as f:
        f.write(html)
    open(os.path.join(out, ".nojekyll"), "w").close()
    print("written docs/index.html")


if __name__ == "__main__":
    main()
