# Biblioteca Glitch Lab

Catálogo web estático de diseños para corte y grabado láser. Permite buscar,
filtrar, previsualizar y descargar archivos **SVG** y **PDF** desde el navegador.

- 🔎 Búsqueda instantánea en español (ignora acentos y mayúsculas).
- 🗂️ Filtros por pack, categoría y formato.
- 🖼️ Vista previa en miniatura de cada diseño.
- ⬇️ Descarga archivo por archivo con el nombre original.
- 📱 Diseño responsive (celular, tablet y escritorio).
- ☕ Donación opcional vía [Cafecito](https://cafecito.app/luketah).

Sitio publicado: <https://simonchuelo.github.io/Biblioteca-Glitch-Lab/>

## Estructura

```
.
├── index.html
├── favicon.svg
├── .nojekyll            # evita el procesado de Jekyll en GitHub Pages
├── assets/
│   ├── styles.css
│   ├── app.js
│   ├── config.js        # marca, donaciones y avisos
│   └── glitchlab-logo.webp
├── data/
│   ├── catalog.json     # índice de diseños
│   └── build_report.json
├── files/               # SVG y PDF descargables
├── thumbs/              # miniaturas WebP
└── tools/               # generador del sitio (no se sirve en Pages)
```

## Ver el sitio localmente

```powershell
python -m http.server 8000 --directory .
```

Abrí <http://localhost:8000>. No abras `index.html` con doble clic: el navegador
bloquea la carga de `catalog.json` por seguridad.

## Regenerar el catálogo

Requiere Python 3.10+ y las dependencias de `requirements.txt`.

```powershell
python -m pip install -r requirements.txt
python tools/build_site.py
```

El generador recorre la biblioteca local, agrupa variantes del mismo diseño,
copia solo SVG/PDF, crea las miniaturas y escribe `data/catalog.json`.

Para comprobar que no falte ningún archivo ni miniatura:

```powershell
python tools/check_site.py
```

## Cafecito

La donación está configurada en `assets/config.js` con el usuario `luketah`.
Para desactivarla, poné `enabled: false`.

## Créditos

Interfaz y generador hechos a medida para este catálogo. Sin dependencias de
JavaScript externas: funciona offline una vez generado.
