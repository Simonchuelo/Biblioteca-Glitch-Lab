import json
import os
import sys
from collections import Counter

CATALOG = "site/data/catalog.json"
REPORT = "site/data/build_report.json"

TARGETS = {
    "102413_3mm_original_SVG.svg",
    "102413_4mm_SVG.svg",
    "102413_6mm_SVG.svg",
    "102891_3mm_original_SVG.svg",
    "102891_4mm_SVG.svg",
    "102891_6mm_SVG.svg",
}


def path_of(rel: str) -> str:
    return os.path.join("site", rel.replace("/", os.sep))


def unique_sums(items):
    files = {}
    thumbs = {}
    for it in items:
        for f in it.get("fl", []):
            files[f["u"]] = f["s"]
        if it.get("th"):
            thumbs[it["th"]] = os.path.getsize(path_of(it["th"])) if os.path.exists(path_of(it["th"])) else 0
    return sum(files.values()), sum(thumbs.values()), len(files)


with open(CATALOG, encoding="utf-8") as fh:
    data = json.load(fh)

items = data["items"]
removed = []
keep = []
for it in items:
    names = {f["n"] for f in it.get("fl", [])}
    (removed if names & TARGETS else keep).append(it)

keep_urls = {f["u"] for it in keep for f in it.get("fl", [])}
keep_thumbs = {it["th"] for it in keep if it.get("th")}

del_files = sorted({f["u"] for it in removed for f in it.get("fl", []) if f["u"] not in keep_urls})
del_thumbs = sorted({it["th"] for it in removed if it.get("th") and it["th"] not in keep_thumbs})

bytes_removed = sum(os.path.getsize(path_of(u)) for u in del_files if os.path.exists(path_of(u)))
thumb_removed = sum(os.path.getsize(path_of(t)) for t in del_thumbs if os.path.exists(path_of(t)))

print("Diseños a eliminar:", len(removed))
for it in removed:
    print(f"  {it['id']}  {it['t']}  |  {it['c']}  |  {', '.join(f['n'] for f in it.get('fl', []))}")
print()
print("Archivos físicos a borrar:", len(del_files), f"({bytes_removed / 1024:.1f} KB)")
for u in del_files:
    print("  ", u)
print("Miniaturas a borrar:", len(del_thumbs), f"({thumb_removed / 1024:.1f} KB)")
for t in del_thumbs:
    print("  ", t)

print()
print("Antes: items", len(items), "| meta.total", data["meta"].get("total"))
print("Después: items", len(keep))
tb, thb, nfiles = unique_sums(keep)
print("Sumas únicas después: files", nfiles, "bytes", tb, "thumbs", thb)
print("meta actual: totalBytes", data["meta"].get("totalBytes"), "thumbBytes", data["meta"].get("thumbBytes"))

if "--apply" not in sys.argv:
    print()
    print("DRY-RUN. Para aplicar: python tools/remove_blank_designs.py --apply")
    raise SystemExit(0)

for rel in del_files + del_thumbs:
    p = path_of(rel)
    if os.path.exists(p):
        os.remove(p)

pack_counts = Counter(it["p"] for it in keep)
cat_counts = Counter((it["p"], it["c"]) for it in keep)

data["packs"] = [
    {**p, "count": pack_counts[p["label"]]}
    for p in data["packs"]
    if pack_counts.get(p["label"], 0) > 0
]

newcats = []
seen = set()
for c in data["categories"]:
    k = (c["pack"], c["name"])
    n = cat_counts.get(k, 0)
    if n > 0:
        newcats.append({**c, "count": n})
        seen.add(k)
for (pack, name), n in cat_counts.items():
    if (pack, name) not in seen:
        newcats.append({"pack": pack, "name": name, "count": n})
data["categories"] = newcats

data["items"] = keep
data["meta"]["total"] = len(keep)
data["meta"]["totalBytes"] = tb
data["meta"]["thumbBytes"] = thb

tmp = CATALOG + ".tmp"
with open(tmp, "w", encoding="utf-8") as fh:
    json.dump(data, fh, ensure_ascii=False, separators=(",", ":"))
os.replace(tmp, CATALOG)

catalog_bytes = os.path.getsize(CATALOG)
report = json.load(open(REPORT, encoding="utf-8")) if os.path.exists(REPORT) else {}
report["designs"] = len(keep)
report["files_copied"] = nfiles
report["bytes"] = tb
report["thumb_bytes"] = thb
report["catalog_mb"] = round(catalog_bytes / (1024 * 1024), 2)
with open(REPORT, "w", encoding="utf-8") as fh:
    json.dump(report, fh, ensure_ascii=False, indent=1)
    fh.write("\n")

print()
print("APLICADO. Nuevo total:", len(keep))
