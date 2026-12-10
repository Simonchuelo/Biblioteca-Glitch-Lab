import json
from collections import Counter

with open("site/data/catalog.json", encoding="utf-8") as fh:
    d = json.load(fh)

print("items", len(d["items"]))
for p in d["packs"]:
    print(f"  {p['count']:5d}  {p['label']}")

hits = [
    (it["id"], it["t"], f["n"], f["u"])
    for it in d["items"]
    for f in it.get("fl", [])
    if "goofysoccer" in f["n"].lower()
]
print("goofysoccer:", hits)
