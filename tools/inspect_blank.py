import json
import os
import xml.etree.ElementTree as ET
from PIL import Image
import numpy as np

with open("site/data/catalog.json", encoding="utf-8") as fh:
    data = json.load(fh)

ids = ["d00906", "d00907", "d00908", "d00909", "d00910", "d00911", "d00905", "d00912"]

by_id = {it["id"]: it for it in data["items"]}
NS = "{http://www.w3.org/2000/svg}"
DRAW = {"path", "rect", "circle", "ellipse", "polygon", "polyline", "line", "text", "use", "image"}

for did in ids:
    it = by_id.get(did)
    if not it:
        continue
    print("=" * 60)
    print(did, "|", it["t"], "|", it["c"])
    for f in it.get("fl", []):
        p = os.path.join("site", f["u"].replace("/", os.sep))
        print(" archivo:", f["n"], "bytes:", os.path.getsize(p) if os.path.exists(p) else "FALTA")
        try:
            tree = ET.parse(p)
            root = tree.getroot()
            counts = {}
            for el in root.iter():
                tag = el.tag.split("}")[-1]
                if tag in DRAW:
                    counts[tag] = counts.get(tag, 0) + 1
            print("  viewBox:", root.get("viewBox"), "width:", root.get("width"), "height:", root.get("height"))
            print("  elementos:", counts or "NINGUNO")
            paths = [el for el in root.iter() if el.tag.split("}")[-1] == "path"]
            dl = sum(len(el.get("d", "")) for el in paths)
            print("  path data chars:", dl)
        except Exception as e:
            print("  error parse:", e)
    th = os.path.join("site", it["th"])
    if os.path.exists(th):
        im = Image.open(th).convert("RGB")
        a = np.array(im)
        gray = a.mean(axis=2)
        bright = (gray > 60).mean()
        print("  thumb:", im.size, "std:", round(float(gray.std()), 1), "bright%:", round(float(bright) * 100, 2), "colors:", len(np.unique(a.reshape(-1, 3), axis=0)))
    else:
        print("  thumb FALTA")
