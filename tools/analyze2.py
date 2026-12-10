# -*- coding: utf-8 -*-
import os, sys, json, collections
from pathlib import Path
sys.stdout.reconfigure(encoding="utf-8")

ROOT = Path(r"D:\descargas\Biblioteca Láser +50.000 Diseños-20260926T011333Z-1-001\Biblioteca Láser +50.000 Diseños")
LIGHT = {".svg", ".pdf"}
IMG = {".jpg", ".jpeg", ".png", ".gif", ".webp", ".bmp", ".tif", ".tiff", ".jfif"}
VECTOR = {".svg", ".dxf", ".cdr", ".eps", ".dwg", ".ai", ".plt"}

groups = collections.defaultdict(list)
for dirpath, _, filenames in os.walk(ROOT):
    for fn in filenames:
        p = Path(dirpath) / fn
        if p.suffix.lower() in {".ini", ".db", ".log", ".err", ".txt", ".html", ".url"}:
            continue
        groups[(str(p.parent), p.stem.lower())].append(p)

stats = collections.Counter()
light_bytes = 0
designs_all = 0
covered = 0
only_img = 0
only_heavy = 0
for (folder, stem), paths in groups.items():
    designs_all += 1
    exts = {p.suffix.lower() for p in paths}
    has_light = bool(exts & LIGHT)
    has_img = bool(exts & IMG)
    has_vec = bool(exts & VECTOR)
    if has_light:
        covered += 1
        light_bytes += sum(p.stat().st_size for p in paths if p.suffix.lower() in LIGHT)
        stats["light"] += 1
    elif has_img:
        only_img += 1
        stats["only_img"] += 1
    else:
        only_heavy += 1
        stats["only_heavy"] += 1

print(f"Grupos (carpeta+stem) = diseños aprox: {designs_all}")
print(f"Con SVG/PDF (descargable liviano): {covered}  ({light_bytes/1048576:.1f} MB)")
print(f"Solo imágenes: {only_img}")
print(f"Solo formatos pesados (CDR/DXF/EPS/DWG/ZIP...): {only_heavy}")
print()
# Formatos combinados por grupo
combo = collections.Counter()
for (folder, stem), paths in groups.items():
    exts = tuple(sorted({p.suffix.lower() for p in paths}))
    combo[exts] += 1
print("=== COMBINACIONES MÁS FRECUENTES ===")
for exts, c in combo.most_common(20):
    print(f"{c:5}  {' '.join(exts)}")
print()
# ¿Cuántos PDFs parecen catálogos/instrucciones?
sus = [p for (f, s), ps in groups.items() for p in ps if p.suffix.lower() == ".pdf" and any(k in p.name.lower() for k in ("catal", "instruct", "instruc", "manual", "assemble", "readme"))]
print(f"PDFs tipo catálogo/manual: {len(sus)}")
for p in sus[:15]:
    print("  ", p.relative_to(ROOT))

# Herramientas de imagen
print()
for mod in ("PIL", "cairosvg", "fitz", "ezdxf", "fusepy"):
    try:
        m = __import__(mod)
        print(f"{mod}: OK {getattr(m,'__version__','')}")
    except Exception as e:
        print(f"{mod}: NO ({type(e).__name__})")
