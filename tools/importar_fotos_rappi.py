#!/usr/bin/env python3
"""
Importa fotos en alta definición desde una página de Rappi guardada con el navegador:
  - Ctrl+S → "Página web, completa" (.html + carpeta *_files/)
  - Ctrl+S → "Página web, un solo archivo" (.mhtml)

Si el HTML guardado contiene las URLs originales del CDN público (images.rappi.com),
descarga la versión nítida (768x576) en paralelo; si no hay red, usa la miniatura local.

Uso:
    python3 tools/importar_fotos_rappi.py ~/Descargas/rappi.html                   # vista previa
    python3 tools/importar_fotos_rappi.py ~/Descargas/rappi.html --aplicar         # guarda nuevas
    python3 tools/importar_fotos_rappi.py ~/Descargas/rappi.html --aplicar --forzar # reemplaza todas
"""
from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor
import difflib
import email
import html as html_lib
import io
import json
import re
import sys
import unicodedata
import urllib.request
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import unquote

from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
MENU = ROOT / "frontend" / "menu.json"
IMG_DIR = ROOT / "frontend" / "img"

STOP = {"de", "del", "la", "el", "y", "con", "en", "a", "al", "los", "las", "o", "sin"}
CAT_WORDS = {"crepe", "copa", "batido", "helado"}
GENERIC_ALT = {"image", "imagen", "foto", "product", "producto", "logo", "icon", "rappi", "crepes"}
IGNORE_TEXT = {"agregar", "anadir", "añadir", "nuevo", "popular", "mas vendido", "más vendido"}

# Alias conocidos entre nombres abreviados de Rappi y nuestro menu.json
ALIAS_EXACTOS = {
    "coca cola original": "gaseosa",
    "agua manantial sin gas": "agua-manantial",
    "agua manantial gas": "agua-manantial-gas",
    "mini waffle d'yuca": "mini-waffle-yuca-sencillo",
    "mini waffle d'yuca doble": "mini-waffle-yuca-doble",
    "mini waffle miel": "mini-waffle-mantequilla-syrup",
    "mini waffle tradicional": "mini-waffle-mantequilla-syrup",
}

EXCLUIR_RAPPI = re.compile(
    r"\b(sopa|salsa|vinagreta|pesto|hogao|masa|jalea|coulis|panne\s*cook|pita|ensalada|1\s*lt|1[.,]5\s*lt|800\s*ml|250\s*ml)\b",
    re.I,
)


def norm(s: str) -> str:
    s = unicodedata.normalize("NFD", s.lower())
    s = "".join(c for c in s if unicodedata.category(c) != "Mn")
    s = s.replace("®", " ").replace("’", "'").replace("-", " ")
    # Quitar medidas de vasos/botellas (pero conservar "470 ml" de helados de temporada)
    s = re.sub(r"(?<!470)\s*\b(?:9|11|12|16|300|330|375|477|500|750)\s*(?:oz|ml)\b", " ", s)
    s = re.sub(r"\b470\s*ml\b", "470ml", s)
    s = re.sub(r"[^a-z0-9' ]+", " ", s)
    return re.sub(r"\s+", " ", s).strip()


def singular(t: str) -> str:
    if len(t) > 4 and t.endswith("s") and not t.endswith(("ss", "is")):
        return t[:-1]
    return t


def tokens(s: str, drop_cat: bool = False) -> set[str]:
    out = {singular(t) for t in norm(s).split() if t not in STOP}
    if drop_cat and len(out - CAT_WORDS) >= 1:
        out = out - CAT_WORDS
    return out


def extraer_srcset(srcset: str) -> str:
    partes = [p.strip().split()[0] for p in srcset.split(",") if p.strip()]
    return partes[-1] if partes else ""


class Collector(HTMLParser):
    def __init__(self):
        super().__init__()
        self.events: list[tuple[str, object]] = []
        self._skip = 0

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag in ("script", "style", "noscript"):
            self._skip += 1
        if tag == "img":
            srcs = [
                a.get("src") or "",
                a.get("data-src") or "",
                extraer_srcset(a.get("srcset") or ""),
                extraer_srcset(a.get("data-srcset") or ""),
            ]
            alt = (a.get("alt") or a.get("title") or "").strip()
            self.events.append(("img", {"srcs": [s for s in srcs if s], "alt": alt}))

    def handle_endtag(self, tag):
        if tag in ("script", "style", "noscript") and self._skip:
            self._skip -= 1

    def handle_data(self, data):
        if not self._skip and (t := re.sub(r"\s+", " ", data).strip()) and len(t) > 2:
            self.events.append(("text", t))


def texto_valido(t: str) -> bool:
    if len(t) < 3 or len(t) > 90:
        return False
    if re.search(r"\$\s?\d|^\d+\s?%|^\+\s?\d", t):
        return False
    return norm(t) not in IGNORE_TEXT


def dimensiones_validas(data: bytes) -> bool:
    try:
        with Image.open(io.BytesIO(data)) as im:
            return im.width >= 90 and im.height >= 90
    except Exception:
        return False


def cargar_fuente(path: Path) -> tuple[str, dict[str, bytes]]:
    if path.suffix.lower() in (".mhtml", ".mht"):
        msg = email.message_from_bytes(path.read_bytes())
        html = ""
        recursos: dict[str, bytes] = {}
        for part in msg.walk():
            ctype = part.get_content_type()
            loc = (part.get("Content-Location") or "").strip()
            cid = (part.get("Content-ID") or "").strip("<> ")
            payload = part.get_payload(decode=True) or b""
            if ctype == "text/html" and not html:
                charset = part.get_content_charset() or "utf-8"
                html = payload.decode(charset, errors="ignore")
            elif ctype.startswith("image/") and len(payload) >= 400:
                if loc:
                    recursos[loc] = payload
                    recursos[loc.split("?")[0]] = payload
                if cid:
                    recursos[f"cid:{cid}"] = payload
        return html, recursos
    return path.read_text(encoding="utf-8", errors="ignore"), {}


def resolver_local(srcs: list[str], base_dir: Path, recursos: dict[str, bytes]) -> bytes | None:
    for raw in srcs:
        if not raw or raw.startswith("data:"):
            continue
        if recursos:
            for key in (raw, raw.split("?")[0], unquote(raw)):
                if key in recursos and dimensiones_validas(recursos[key]):
                    return recursos[key]
        limpio = unquote(raw.split("?")[0]).removeprefix("file://")
        if limpio.startswith(("http://", "https://")):
            continue
        f = (base_dir / limpio).resolve()
        if f.is_file() and f.stat().st_size >= 400:
            data = f.read_bytes()
            if dimensiones_validas(data):
                return data
    return None


def extraer_hd_urls(html: str) -> dict[str, str]:
    """Extrae pares {titulo: url_hd} del estado JSON incrustado en el HTML guardado."""
    dec = html_lib.unescape(html)
    pares: dict[str, str] = {}
    for m in re.finditer(r'"title":\[0,"([^"]+)"\],"imageURL":\[0,"(https://images\.rappi\.com/products/[^"?]+)', dec):
        pares[m.group(1).strip()] = m.group(2)
    for m in re.finditer(
        r'"name":"([^"]+)"[^{}]{0,300}"image(?:Url|URL)?":"(https://images\.rappi\.com/products/[^"?]+)', dec
    ):
        pares.setdefault(m.group(1).strip(), m.group(2))
    return pares


def puntuar(nombre_rappi: str, prod: dict) -> float:
    if EXCLUIR_RAPPI.search(nombre_rappi):
        return 0.0
    nr = norm(nombre_rappi)
    # Alias directo
    nr_sin_plural = " ".join(singular(w) for w in nr.split() if w not in {"de", "del", "la", "el", "con"})
    for clave, pid in ALIAS_EXACTOS.items():
        if nr == clave or nr_sin_plural == clave:
            return 0.99 if prod["id"] == pid else 0.0

    # No confundir "mini waffle" con "waffle" normal ni con "gofre"
    tr_raw = {singular(t) for t in nr.split()}
    tp_raw = {singular(t) for t in norm(prod["nombre"]).split()}
    for marcador in ("mini", "gofre", "470ml", "doble"):
        if (marcador in tr_raw) != (marcador in tp_raw):
            return 0.0

    best = 0.0
    for drop in (False, True):
        tn = tokens(nombre_rappi, drop_cat=drop)
        tp = tokens(prod["nombre"], drop_cat=drop)
        if not tn or not tp:
            continue
        jacc = len(tn & tp) / len(tn | tp)
        seq = difflib.SequenceMatcher(None, " ".join(sorted(tn)), " ".join(sorted(tp))).ratio()
        sc = (0.65 * jacc + 0.35 * seq) * (0.96 if drop else 1.0)
        if sc > best:
            best = sc
    return best


def recolectar_entradas(path: Path) -> list[tuple[str, str | None, bytes | None]]:
    """Lista de (nombre_producto, hd_url_opcional, bytes_locales_opcionales)."""
    html, recursos = cargar_fuente(path)
    hd_por_titulo = extraer_hd_urls(html)
    hd_por_archivo = {Path(u).name: u for u in hd_por_titulo.values()}

    c = Collector()
    c.feed(html)
    entradas: list[tuple[str, str | None, bytes | None]] = []
    vistos: set[str] = set()

    for i, (kind, val) in enumerate(c.events):
        if kind != "img":
            continue
        data_local = resolver_local(val["srcs"], path.parent, recursos)
        fname = next((Path(unquote(s.split("?")[0])).name for s in val["srcs"] if s), "")
        hd_url = hd_por_archivo.get(fname)

        alt = val["alt"]
        if len(alt) >= 3 and norm(alt) not in GENERIC_ALT:
            hd_url = hd_por_titulo.get(alt, hd_url)
            if data_local or hd_url:
                entradas.append((alt, hd_url, data_local))
                vistos.add(alt)
        elif data_local or hd_url:
            for offset in (1, -1, 2, -2, 3, -3):
                j = i + offset
                if 0 <= j < len(c.events) and c.events[j][0] == "text" and texto_valido(c.events[j][1]):
                    txt = c.events[j][1]
                    entradas.append((txt, hd_por_titulo.get(txt, hd_url), data_local))
                    vistos.add(txt)

    # Añadir productos del JSON hidratado cuyas miniaturas no estaban renderizadas
    for titulo, url in hd_por_titulo.items():
        if titulo not in vistos:
            f_local = path.parent / f"{path.stem}_files" / Path(url).name
            b_local = f_local.read_bytes() if f_local.is_file() and dimensiones_validas(f_local.read_bytes()) else None
            entradas.append((titulo, url, b_local))

    return entradas


def descargar_hd(url: str) -> bytes | None:
    try:
        req = urllib.request.Request(
            f"{url}?d=600x600&e=jpeg&q=85",
            headers={"User-Agent": "Mozilla/5.0"},
        )
        with urllib.request.urlopen(req, timeout=12) as resp:
            data = resp.read()
            if dimensiones_validas(data):
                return data
    except Exception:
        pass
    return None


def main():
    ap = argparse.ArgumentParser(description="Importa fotos de una página guardada de Rappi.")
    ap.add_argument("archivo", type=Path, help="Ruta al archivo .html o .mhtml guardado con Ctrl+S")
    ap.add_argument("--aplicar", action="store_true", help="Guardar las imágenes en frontend/img/")
    ap.add_argument("--forzar", action="store_true", help="Sobrescribir imágenes que ya existan")
    ap.add_argument("--solo-local", action="store_true", help="No descargar HD desde images.rappi.com")
    ap.add_argument("--umbral", type=float, default=0.72, help="Similitud mínima (0-1, por defecto 0.72)")
    args = ap.parse_args()

    if not args.archivo.exists():
        sys.exit(f"No existe el archivo: {args.archivo}")

    productos = json.loads(MENU.read_text(encoding="utf-8"))["productos"]
    entradas = recolectar_entradas(args.archivo)
    if not entradas:
        sys.exit("No encontré imágenes en el archivo indicado.")

    elegidos: dict[str, tuple[float, str, str | None, bytes | None]] = {}
    for prod in productos:
        best = (0.0, "", None, None)
        for nombre, hd_url, b_local in entradas:
            sc = puntuar(nombre, prod)
            if sc > best[0]:
                best = (sc, nombre, hd_url, b_local)
        if best[0] >= args.umbral:
            elegidos[prod["id"]] = best

    IMG_DIR.mkdir(parents=True, exist_ok=True)
    a_guardar: list[tuple[str, str | None, bytes | None]] = []
    for pid, (score, nombre, hd_url, b_local) in sorted(elegidos.items()):
        dest = IMG_DIR / f"{pid}.jpg"
        ya_existe = dest.exists() and not args.forzar
        origen = "HD" if (hd_url and not args.solo_local) else "local"
        estado = "ya existe (usa --forzar)" if ya_existe else (f"guardar ({origen})" if args.aplicar else f"lista ({origen})")
        print(f"[{score:.2f}] {nombre[:42]:42} → {dest.name:36} {estado}")
        if args.aplicar and not ya_existe:
            a_guardar.append((pid, None if args.solo_local else hd_url, b_local))

    if args.aplicar and a_guardar:
        def procesar(item: tuple[str, str | None, bytes | None]) -> tuple[str, str]:
            pid, hd_url, b_local = item
            data = (descargar_hd(hd_url) if hd_url else None) or b_local
            if not data:
                return pid, "sin datos"
            im = Image.open(io.BytesIO(data)).convert("RGB")
            im.thumbnail((800, 800))
            im.save(IMG_DIR / f"{pid}.jpg", quality=84, optimize=True, progressive=True)
            return pid, f"{im.size[0]}x{im.size[1]}"

        with ThreadPoolExecutor(max_workers=10) as pool:
            resultados = list(pool.map(procesar, a_guardar))
        ok = sum(1 for _, r in resultados if "x" in r)
        print(f"\n¡Listo! Se guardaron {ok} fotos en {IMG_DIR}")

    con_foto = sum(1 for p in productos if (IMG_DIR / f"{p['id']}.jpg").exists())
    print(f"Emparejadas: {len(elegidos)} | Total en menú con foto: {con_foto}/{len(productos)}")
    if not args.aplicar:
        print("Vista previa lista. Vuelve a ejecutar con --aplicar (y --forzar si quieres reemplazar las existentes).")


if __name__ == "__main__":
    main()
