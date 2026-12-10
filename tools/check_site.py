import json
import os

base = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "site")
with open(os.path.join(base, "data", "catalog.json"), encoding="utf-8") as fh:
    data = json.load(fh)

items = data["items"]
missing_f = []
missing_t = []
no_thumb = 0
files = 0
pdf_only = 0

for it in items:
    if not it.get("th"):
        no_thumb += 1
    elif not os.path.exists(os.path.join(base, it["th"])):
        missing_t.append(it["th"])
    for f in it.get("fl", []):
        files += 1
        if not os.path.exists(os.path.join(base, f["u"])):
            missing_f.append(f["u"])

print("items", len(items))
print("files", files)
print("sin_thumb", no_thumb)
print("missing_files", len(missing_f), missing_f[:3])
print("missing_thumbs", len(missing_t), missing_t[:3])
print("meta", data.get("meta"))
