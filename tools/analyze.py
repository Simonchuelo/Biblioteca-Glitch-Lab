# -*- coding: utf-8 -*-
"""Analiza la estructura del pack para decidir qué incluir en la web."""
import os, sys, json, zipfile, collections
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")

ROOT = Path(r"D:\descargas\Biblioteca Láser +50.000 Diseños-20260926T011333Z-1-001\Biblioteca Láser +50.000 Diseños")
LIGHT = {".svg", ".pdf"}
IMG = {".jpg", ".jpeg", ".png", ".gif", ".webp", ".bmp", ".tif", ".tiff", ".jfif"}

def main():
    files = []
    for dirpath, dirnames, filenames in os.walk(ROOT):
        for fn in filenames:
            p = Path(dirpath) / fn
            try:
                size = p.stat().st_size
            except OSError:
                size = 0
            files.append((p, p.suffix.lower(), size))

    ext_count = collections.Counter()
    ext_size = collections.Counter()
    for p, ext, size in files:
        ext_count[ext] += 1
        ext_size[ext] += size

    # Carpetas hoja (con archivos directos)
    leaf = collections.defaultdict(list)
    for p, ext, size in files:
        leaf[str(p.parent)].append((p, ext, size))

    fmt_presence = collections.Counter()
    coverage = collections.Counter()
    leaf_stats = []
    for folder, items in leaf.items():
        exts = {e for _, e, _ in items}
        for e in exts:
            fmt_presence[e] += 1
        light_size = sum(s for _, e, s in items if e in LIGHT)
        has_img = any(e in IMG for _, e, _ in items)
        has_svg = ".svg" in exts
        has_pdf = ".pdf" in exts
        key = (has_svg, has_pdf, has_img)
        coverage[key] += 1
        leaf_stats.append({
            "folder": folder.replace(str(ROOT), ""),
            "files": len(items),
            "formats": sorted(x for x in exts if x),
            "light_mb": round(light_size / 1048576, 1),
            "total_mb": round(sum(s for _, _, s in items) / 1048576, 1),
        })

    # Stems únicos: agrupa el mismo diseño en distintos formatos
    stems = collections.Counter()
    for p, ext, size in files:
        stems[p.stem.lower()] += 1

    # ZIPs: tamaños y contenido
    zips = [(p, s) for p, e, s in files if e == ".zip"]
    zips.sort(key=lambda x: x[1], reverse=True)
    zip_ext = collections.Counter()
    zip_total_uncompressed = 0
    bad_zips = 0
    for zp, _ in zips:
        try:
            with zipfile.ZipFile(zp) as z:
                for info in z.infolist():
                    if not info.is_dir():
                        zip_ext[Path(info.filename).suffix.lower()] += 1
                        zip_total_uncompressed += info.file_size
        except Exception:
            bad_zips += 1

    print("=== RESUMEN ===")
    print(f"Archivos totales: {len(files)}")
    print(f"Carpetas con archivos: {len(leaf)}")
    print(f"Stems únicos (aprox. diseños): {len(stems)}")
    print()
    print("=== FORMATOS ===")
    for e, c in ext_count.most_common():
        print(f"{e or '(sin ext)':10} {c:6}  {ext_size[e]/1048576:8.1f} MB")
    print()
    print("=== PRESENCIA POR CARPETA ===")
    for e, c in fmt_presence.most_common():
        print(f"{e or '(sin ext)':10} en {c:5} carpetas")
    print()
    print("=== COBERTURA (tiene_svg, tiene_pdf, tiene_imagen) -> carpetas ===")
    for k, v in sorted(coverage.items(), key=lambda x: -x[1]):
        print(f"svg={k[0]} pdf={k[1]} img={k[2]} -> {v}")
    print()
    print(f"ZIPs: {len(zips)} | malos: {bad_zips} | contenido sin comprimir: {zip_total_uncompressed/1048576:.1f} MB")
    print("Extensiones dentro de ZIPs:")
    for e, c in zip_ext.most_common(15):
        print(f"  {e or '(sin ext)':10} {c}")
    print()
    print("=== 10 ZIPs MÁS GRANDES ===")
    for zp, s in zips[:10]:
        print(f"  {s/1048576:7.1f} MB  {zp.relative_to(ROOT)}")
    print()
    print("=== CARPETAS MÁS GRANDES (total) ===")
    for st in sorted(leaf_stats, key=lambda x: -x["total_mb"])[:10]:
        print(f"  {st['total_mb']:8.1f} MB total / {st['light_mb']:7.1f} MB svg+pdf  {st['files']:4} arch  {st['folder']}")

    out = {
        "total_files": len(files),
        "leaf_folders": len(leaf),
        "unique_stems": len(stems),
        "ext_count": dict(ext_count),
        "ext_size": dict(ext_size),
        "coverage": {f"svg={k[0]},pdf={k[1]},img={k[2]}": v for k, v in coverage.items()},
        "leaf_stats": leaf_stats,
    }
    (Path(__file__).parent / "analysis.json").write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")

if __name__ == "__main__":
    main()
