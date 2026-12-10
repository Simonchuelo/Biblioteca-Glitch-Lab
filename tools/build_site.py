# -*- coding: utf-8 -*-
"""
Genera el sitio estático a partir del pack de diseños.

- Agrupa archivos del mismo diseño (misma carpeta lógica + mismo nombre base).
- Fusiona variantes que están en carpetas de formato (SVG/, PDF/, DXF/...).
- Extrae SVG/PDF de los ZIP sin descomprimir el resto.
- Copia solo formatos livianos a site/files/ (deduplicados por contenido).
- Genera miniaturas WebP en site/thumbs/.
- Escribe site/data/catalog.json.

Uso:
    python tools/build_site.py
    python tools/build_site.py --limit 80 --out site_test
    python tools/build_site.py --no-zips
"""
from __future__ import annotations

import argparse
import hashlib
import io
import json
import os
import re
import shutil
import sys
import time
import unicodedata
import zipfile
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")

ROOT_DEFAULT = Path(
    r"D:\descargas\Biblioteca Láser +50.000 Diseños-20260926T011333Z-1-001\Biblioteca Láser +50.000 Diseños"
)
OUT_DEFAULT = Path(__file__).resolve().parent.parent / "site"
LIGHT_EXTS = {".svg", ".pdf"}
IMAGE_EXTS = {".jpg", ".jpeg", ".png", ".gif", ".webp", ".bmp", ".tif", ".tiff", ".jfif"}
# Carpetas que solo indican el formato: no sirven como categoría y se fusionan.
FORMAT_DIRS = {
    "svg", "pdf", "dxf", "eps", "cdr", "dwg", "ai", "plt", "zip", "rar",
    "png", "jpg", "jpeg", "webp", "images", "imagenes", "imágenes",
    "preview", "previews", "vector", "vectors",
}
GENERIC_DIRS = FORMAT_DIRS | {
    "bundle", "archivos", "files", "file", "laser", "laser cut", "laser-cut",
    "cut files", "manual", "manuales",
    "instrucciones", "instructions", "documentos", "docs", "otros", "other",
    "designs", "disenos", "diseños", "diseno", "diseño", "design",
}
JUNK_EXTS = {".ini", ".db", ".log", ".err", ".ds_store", ".url", ".txt", ".html"}

# Diseños excluidos a mano porque sus SVG se ven en blanco (sin geometría visible).
SKIP_STEMS = {
    "102413_3mm_original_svg",
    "102413_4mm_svg",
    "102413_6mm_svg",
    "102891_3mm_original_svg",
    "102891_4mm_svg",
    "102891_6mm_svg",
}

PACK_LABELS = {
    "biblioteca laser +50.000": "Biblioteca principal",
    "pack candybar": "Pack Candybar",
    "pack candybar 2": "Pack Candybar 2",
    "bonus 1 pack premium de disenos exclusivos": "Bonus 1 · Premium",
    "bonus 4 calculadora de costos y ganancias": "Bonus 4 · Calculadora",
    "bonus 5 pack de frases vendibles": "Bonus 5 · Frases",
    "upsell 10 350 disenos de lampara 3d": "Upsell 10 · Lámparas 3D",
    "upsell 1 +100 dragones": "Upsell 1 · Dragones",
    "upsell 2 800 personajes": "Upsell 2 · Personajes",
    "upsell 4 3d dinos puzzles": "Upsell 4 · Dinos 3D",
    "upsell 5 pack hallowen": "Upsell 5 · Halloween",
    "upsell 6 llaveros pokemon": "Upsell 6 · Llaveros Pokémon",
    "upsell 8 pack mascotas 250llaveros imanes mascotas": "Upsell 8 · Mascotas",
    "upsell 9 150 juegos y juguetes": "Upsell 9 · Juegos y juguetes",
}
MANUAL_WORDS = ("catalogo", "catálogo", "catalog", "manual", "instruc", "assemble", "readme", "guia", "guía")
GENERIC_TITLE_WORDS = {
    "copia", "copy", "copia de", "copy of", "design", "diseño", "diseno",
    "imagen", "image", "archivo", "file", "vector", "final", "nuevo", "new",
    "sin titulo", "sin título", "untitled", "svg", "pdf", "dxf", "cdr", "eps", "dwg",
}


# ----------------------------- utilidades -----------------------------

def strip_accents(s: str) -> str:
    n = unicodedata.normalize("NFKD", s)
    return "".join(c for c in n if not unicodedata.combining(c))


def norm_key(s: str) -> str:
    s = strip_accents(s).lower()
    s = re.sub(r"[^a-z0-9+]+", " ", s)
    return re.sub(r"\s+", " ", s).strip()


def clean_pack_label(name: str) -> str:
    key = norm_key(name)
    if key in PACK_LABELS:
        return PACK_LABELS[key]
    for k, label in PACK_LABELS.items():
        if key.startswith(k[:18]):
            return label
    s = re.sub(r"[^\w\s+\-.,()]", "", name, flags=re.UNICODE)
    s = re.sub(r"^(upsell|bonus)\s*", r"\1 ", s, flags=re.IGNORECASE)
    s = s.replace("_", " ")
    s = re.sub(r"\s+", " ", s).strip(" .-")
    return s[:60] or name


def short_pack(label: str) -> str:
    return re.sub(r"^(Upsell|Bonus)\s*\d+\s*[·:]\s*", "", label, flags=re.IGNORECASE).strip() or label


def is_generic_title(title: str) -> bool:
    low = strip_accents(title).lower().strip(" .-_")
    base = re.sub(r"\s*\(?\d+\)?$", "", low).strip()
    base = re.sub(r"\s+(svg|pdf|dxf|cdr|eps|dwg)$", "", base).strip()
    if not base:
        return True
    return base in GENERIC_TITLE_WORDS


def title_from_stem(stem: str) -> str:
    s = stem
    s = re.sub(r"^sku[\s_-]*\d+[\s_-]*", "", s, flags=re.IGNORECASE)
    s = re.sub(r"^\d{3,}[\s_-]+", "", s)
    s = re.sub(r"^[a-z]\)\s*", "", s, flags=re.IGNORECASE)
    s = s.replace("_", " ").replace("+", " + ")
    s = re.sub(r"(?<=\w)-(?=\w)", " ", s)
    s = re.sub(r"\s+", " ", s).strip(" .-_")
    if not s:
        return ""
    if s.isupper() and len(s) > 3:
        s = s.title()
    else:
        s = s[0].upper() + s[1:]
    return s[:90]


def trailing_number(s: str) -> str:
    m = re.search(r"(\d+)\s*$", s)
    return m.group(1) if m else ""


def is_manual(stem: str) -> bool:
    low = strip_accents(stem).lower()
    return any(w in low for w in MANUAL_WORDS)


def human_size(n: int) -> str:
    v = float(n)
    for unit in ("B", "KB", "MB", "GB"):
        if v < 1024 or unit == "GB":
            return f"{v:.0f} {unit}" if unit == "B" else f"{v:.1f} {unit}"
        v /= 1024
    return f"{v:.1f} GB"


def clean_category(name: str) -> str:
    s = name.strip().strip("!-_ ")
    s = re.sub(r"[\s._-]+(svg|pdf|dxf|cdr|eps|dwg|ai|plt)$", "", s, flags=re.IGNORECASE)
    s = re.sub(r"\s+", " ", s).strip(" .-_!")
    return s[:70]


def is_numeric_dir(name: str) -> bool:
    return bool(re.fullmatch(r"\d+([.,_-]\d+)?", name.strip()))


def is_meaningful_dir(name: str) -> bool:
    """True si el nombre de carpeta sirve como categoría legible."""
    n = name.strip()
    if not n or is_numeric_dir(n):
        return False
    if norm_key(n) in GENERIC_DIRS:
        return False
    low = strip_accents(n).lower()
    if re.search(r"\.(svg|pdf|dxf|cdr|eps|dwg|ai|plt|zip|rar|png|jpe?g|webp|gif|bmp|tiff?)$", low):
        return False
    if len(n) > 60:
        return False
    return True


# ----------------------------- modelo -----------------------------

@dataclass
class FileRec:
    path: Path            # ruta real (o del ZIP si es entrada interna)
    ext: str
    size: int
    parent: Path          # carpeta lógica
    stem: str
    rel: Path
    zip_entry: str | None = None
    zip_folder: str | None = None

    @property
    def name(self) -> str:
        return Path(self.zip_entry).name if self.zip_entry else self.path.name

    @property
    def is_zip_entry(self) -> bool:
        return self.zip_entry is not None


@dataclass
class Design:
    parent: Path
    logical_parent: Path
    stem: str
    files: list[FileRec] = field(default_factory=list)
    pack_label: str = ""
    category: str = ""
    title: str = ""
    manual: bool = False
    thumb_src: FileRec | None = None


# ----------------------------- escaneo -----------------------------

def scan(root: Path, include_zips: bool = True) -> tuple[list[FileRec], list[dict]]:
    out: list[FileRec] = []
    errors: list[dict] = []
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames.sort()
        for fn in sorted(filenames):
            p = Path(dirpath) / fn
            ext = p.suffix.lower()
            if fn.startswith(".") or ext in JUNK_EXTS:
                continue
            try:
                size = p.stat().st_size
            except OSError:
                continue
            if size == 0:
                continue
            rel = p.relative_to(root)
            if ext == ".zip" and include_zips:
                try:
                    with zipfile.ZipFile(p) as z:
                        for info in z.infolist():
                            if info.is_dir():
                                continue
                            inner_ext = Path(info.filename).suffix.lower()
                            if inner_ext not in (LIGHT_EXTS | IMAGE_EXTS):
                                continue
                            if info.file_size <= 0 or info.file_size > 80 * 1024 * 1024:
                                continue
                            inner = Path(info.filename)
                            folder = "" if str(inner.parent) == "." else str(inner.parent)
                            out.append(FileRec(
                                path=p, ext=inner_ext, size=info.file_size,
                                parent=p.parent, stem=inner.stem,
                                rel=rel, zip_entry=info.filename, zip_folder=folder,
                            ))
                except Exception as e:
                    errors.append({"file": str(rel), "stage": "zip", "error": str(e)})
            elif ext in (LIGHT_EXTS | IMAGE_EXTS):
                out.append(FileRec(p, ext, size, p.parent, p.stem, rel))
    return out, errors


def logical_parent(f: FileRec) -> Path:
    """Sube por carpetas de formato (SVG/, PDF/...) para agrupar el mismo diseño."""
    p = f.parent
    for _ in range(4):
        if norm_key(p.name) in FORMAT_DIRS and p.parent != p:
            p = p.parent
        else:
            break
    return p


def folder_context(parent: Path, pack_dir: Path) -> str:
    """Etiqueta de respaldo usando la ruta de carpetas (ej. 'Diseños 4')."""
    parts: list[str] = []
    cur = parent
    while cur != pack_dir and cur != cur.parent:
        name = cur.name.strip()
        if name and norm_key(name) not in FORMAT_DIRS:
            parts.append(name)
        cur = cur.parent
    parts.reverse()
    if len(parts) < 2:
        return ""
    return clean_category(" ".join(parts[-2:]))


def pick_category(parent: Path, pack_dir: Path) -> str:
    cur = parent
    candidates: list[str] = []
    while cur != pack_dir and cur != cur.parent:
        name = cur.name.strip()
        if is_meaningful_dir(name):
            candidates.append(name)
        cur = cur.parent
    if not candidates:
        return "General"
    return clean_category(candidates[0]) or "General"


def category_from_zip(f: FileRec) -> str:
    """Usa la carpeta interna del ZIP como categoría cuando es descriptiva."""
    if not f.zip_folder:
        return ""
    parts = [p for p in Path(f.zip_folder).parts if is_meaningful_dir(p)]
    return clean_category(parts[-1]) if parts else ""


def find_preview(design: Design, images: list[FileRec], fallback: FileRec) -> FileRec:
    if not images:
        return fallback
    nstem = norm_key(design.stem)
    zpath = fallback.path if fallback.is_zip_entry else None

    def score(img: FileRec) -> tuple[int, int, int, int]:
        ni = norm_key(img.stem)
        if ni == nstem:
            rank = 0
        elif ni.startswith(nstem) or nstem.startswith(ni):
            rank = 1
        elif nstem in ni or ni in nstem:
            rank = 2
        else:
            rank = 9
        ext_rank = {".png": 0, ".webp": 1, ".jpg": 2, ".jpeg": 2, ".jfif": 2, ".gif": 3, ".bmp": 4, ".tif": 5, ".tiff": 5}.get(img.ext, 6)
        same_zip = 0 if (zpath is None and not img.is_zip_entry) or (zpath is not None and img.path == zpath) else 1
        return (rank, same_zip, ext_rank, -img.size)

    best = min(images, key=score)
    return best if score(best)[0] < 9 else fallback


def build_designs(files: list[FileRec], root: Path) -> tuple[list[Design], list[dict]]:
    errors: list[dict] = []
    light = [f for f in files if f.ext in LIGHT_EXTS and f.stem.lower() not in SKIP_STEMS]
    groups: dict[tuple[str, str, str], list[FileRec]] = defaultdict(list)
    for f in light:
        lp = logical_parent(f)
        if f.is_zip_entry:
            key = (str(f.path), "zip", f.zip_folder or "", f.stem.lower())
        else:
            key = (str(lp), "dir", f.stem.lower())
        groups[key].append(f)

    images_by_parent: dict[str, list[FileRec]] = defaultdict(list)
    for f in files:
        if f.ext in IMAGE_EXTS:
            images_by_parent[str(logical_parent(f))].append(f)

    designs: list[Design] = []
    for key, fs in groups.items():
        f0 = fs[0]
        lp = logical_parent(f0)
        pack_dir = root / f0.rel.parts[0]
        d = Design(parent=f0.parent, logical_parent=lp, stem=f0.stem, files=sorted(fs, key=lambda x: (x.ext != ".svg", x.name)))
        d.pack_label = clean_pack_label(pack_dir.name)
        d.category = (category_from_zip(f0) if f0.is_zip_entry else "") or pick_category(lp, pack_dir)
        d.manual = is_manual(f0.stem)

        title = title_from_stem(f0.stem)
        if not title or is_generic_title(title):
            if d.category != "General":
                base = d.category
            else:
                base = folder_context(lp, pack_dir) or short_pack(d.pack_label)
            num = trailing_number(f0.stem)
            title = f"{base} {num}".strip() if num else base
        d.title = title
        imgs = images_by_parent.get(str(lp), [])
        d.thumb_src = find_preview(d, imgs, d.files[0])

        designs.append(d)

    designs.sort(key=lambda d: (d.pack_label.lower(), d.category.lower(), d.title.lower(), d.stem.lower()))

    # Evita títulos repetidos dentro del mismo pack+categoría
    counts: Counter = Counter()
    for d in designs:
        k = (d.pack_label, d.category, d.title.lower())
        counts[k] += 1
        if counts[k] > 1:
            d.title = f"{d.title} ({counts[k]})"

    return designs, errors


# ----------------------------- miniaturas -----------------------------

def read_bytes(f: FileRec) -> bytes:
    if f.is_zip_entry:
        with zipfile.ZipFile(f.path) as z:
            return z.read(f.zip_entry)  # type: ignore[arg-type]
    return f.path.read_bytes()


def render_thumb(f: FileRec, dst: Path, max_px: int = 520) -> tuple[int, int] | None:
    from PIL import Image

    Image.MAX_IMAGE_PIXELS = 120_000_000
    try:
        if f.ext in IMAGE_EXTS:
            from PIL import ImageOps
            data = read_bytes(f)
            im = Image.open(io.BytesIO(data))
            im = ImageOps.exif_transpose(im)
            if im.mode in ("RGBA", "LA", "P"):
                im = im.convert("RGBA")
                bg = Image.new("RGB", im.size, "white")
                bg.paste(im, mask=im.split()[-1])
                im = bg
            else:
                im = im.convert("RGB")
        else:
            import pymupdf
            if f.is_zip_entry:
                doc = pymupdf.open(stream=read_bytes(f), filetype=f.ext.lstrip("."))
            else:
                doc = pymupdf.open(str(f.path))
            try:
                if doc.page_count == 0:
                    return None
                page = doc[0]
                r = page.rect
                zoom = max_px / max(r.width, r.height, 1.0)
                zoom = min(max(zoom, 0.02), 6.0)
                pix = page.get_pixmap(matrix=pymupdf.Matrix(zoom, zoom), alpha=False)
                im = Image.open(io.BytesIO(pix.tobytes("png"))).convert("RGB")
            finally:
                doc.close()
        im.thumbnail((max_px, max_px), Image.LANCZOS)
        im.save(dst, "WEBP", quality=82, method=4)
        return im.size
    except Exception:
        return None


# ----------------------------- construcción -----------------------------

def safe_rmtree(p: Path):
    if p.exists():
        shutil.rmtree(p)


def build(root: Path, out: Path, limit: int | None = None, include_zips: bool = True) -> dict:
    t0 = time.time()
    print(f"Escaneando: {root}")
    files, scan_errors = scan(root, include_zips)
    zip_entries = sum(1 for f in files if f.is_zip_entry)
    print(f"  {len(files)} archivos ({zip_entries} dentro de ZIP)")

    designs, build_errors = build_designs(files, root)
    errors = scan_errors + build_errors
    print(f"  {len(designs)} diseños únicos con SVG/PDF")
    if limit:
        designs = designs[:limit]
        print(f"  Limitado a {len(designs)} para prueba")

    out.mkdir(parents=True, exist_ok=True)
    files_dir = out / "files"
    thumbs_dir = out / "thumbs"
    data_dir = out / "data"
    safe_rmtree(files_dir)
    safe_rmtree(thumbs_dir)
    safe_rmtree(data_dir)
    files_dir.mkdir(parents=True)
    thumbs_dir.mkdir(parents=True)
    data_dir.mkdir(parents=True)

    hash_cache: dict[str, Path] = {}
    seen_content: dict[tuple, str] = {}
    items = []
    pack_counts: Counter = Counter()
    cat_counts: Counter = Counter()
    total_bytes = 0
    thumb_bytes = 0
    reused = 0
    t1 = time.time()

    for idx, d in enumerate(designs, 1):
        out_files = []
        digests = []
        for f in d.files:
            try:
                data = read_bytes(f)
            except Exception as e:
                errors.append({"file": str(f.rel), "stage": "read", "error": str(e)})
                continue
            digest = hashlib.sha1(data).hexdigest()
            digests.append(digest)
            key = f"{digest}{f.ext}"
            target = hash_cache.get(key)
            if target is None:
                target = files_dir / f"f_{digest[:18]}{f.ext}"
                try:
                    target.write_bytes(data)
                    hash_cache[key] = target
                    total_bytes += len(data)
                except OSError as e:
                    errors.append({"file": str(f.rel), "stage": "copy", "error": str(e)})
                    continue
            else:
                reused += 1
            out_files.append({"u": f"files/{target.name}", "n": f.name, "s": len(data), "e": f.ext.lstrip(".")})
        if not out_files:
            continue

        content_sig = tuple(sorted(digests))
        if content_sig in seen_content:
            continue
        seen_content[content_sig] = str(d.logical_parent)
        did = f"d{len(items) + 1:05d}"

        thumb_rel = f"thumbs/{did}.webp"
        thumb_path = thumbs_dir / f"{did}.webp"
        shape = render_thumb(d.thumb_src or d.files[0], thumb_path)
        if shape is None:
            errors.append({"file": str((d.thumb_src or d.files[0]).rel), "stage": "thumb", "error": "no se pudo renderizar"})
            thumb_rel = ""
        else:
            thumb_bytes += thumb_path.stat().st_size

        pid = norm_key(d.pack_label).replace(" ", "-") or "pack"
        item = {
            "id": did,
            "t": d.title,
            "p": d.pack_label,
            "pid": pid,
            "c": d.category,
            "f": sorted({f.ext.lstrip(".") for f in d.files}),
            "th": thumb_rel,
            "fl": out_files,
        }
        if d.manual:
            item["m"] = 1
        items.append(item)
        pack_counts[d.pack_label] += 1
        cat_counts[(d.pack_label, d.category)] += 1

        if idx % 100 == 0 or idx == len(designs):
            elapsed = time.time() - t1
            rate = idx / elapsed if elapsed else 0
            print(f"  {idx}/{len(designs)} · {len(items)} listos · {human_size(total_bytes)} · {rate:.1f}/s")

    packs = [
        {"label": label, "id": norm_key(label).replace(" ", "-"), "count": count}
        for label, count in sorted(pack_counts.items(), key=lambda x: (-x[1], x[0]))
    ]
    categories = [
        {"pack": pack, "name": cat, "count": count}
        for (pack, cat), count in sorted(cat_counts.items(), key=lambda x: (x[0][0], -x[1], x[0][1]))
    ]
    catalog = {
        "meta": {
            "generated": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "source": str(root),
            "total": len(items),
            "formats": sorted({e for it in items for e in it["f"]}),
            "totalBytes": total_bytes,
            "thumbBytes": thumb_bytes,
            "zipEntries": zip_entries,
        },
        "packs": packs,
        "categories": categories,
        "items": items,
    }
    catalog_path = data_dir / "catalog.json"
    catalog_path.write_text(json.dumps(catalog, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")

    report = {
        "designs": len(items),
        "files_copied": len(hash_cache),
        "files_reused": reused,
        "bytes": total_bytes,
        "thumb_bytes": thumb_bytes,
        "errors": errors[:200],
        "error_count": len(errors),
        "seconds": round(time.time() - t0, 1),
        "catalog_mb": round(catalog_path.stat().st_size / 1048576, 2),
    }
    (data_dir / "build_report.json").write_text(json.dumps(report, ensure_ascii=False, indent=1), encoding="utf-8")
    print("\n=== LISTO ===")
    print(json.dumps(report, ensure_ascii=False, indent=1))
    return report


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", type=Path, default=ROOT_DEFAULT)
    ap.add_argument("--out", type=Path, default=OUT_DEFAULT)
    ap.add_argument("--limit", type=int, default=None)
    ap.add_argument("--no-zips", action="store_true")
    args = ap.parse_args()
    if not args.root.exists():
        print(f"No existe la carpeta de origen: {args.root}")
        sys.exit(1)
    build(args.root, args.out, args.limit, include_zips=not args.no_zips)


if __name__ == "__main__":
    main()
