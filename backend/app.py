"""
Backend local para el combo de cumpleaños de Federico en Crepes & Waffles.

Endpoints:
  GET  /salud      -> ping (lo usa el frontend para mostrar "servidor conectado")
  GET  /menu       -> el mismo menu.json que usa el frontend
  POST /pedido     -> { nombre, postre_id, bebida_id, notas }
  GET  /pedidos    -> JSON con pedidos, consolidado por producto y total
  GET  /resumen    -> vista HTML privada para leer en el restaurante (con precios y total)

Correr:  python app.py   (puerto 5000 por defecto, cambiar con PORT=xxxx)
"""
from __future__ import annotations

import json
import os
import re
import threading
import unicodedata
import uuid
from datetime import datetime
from pathlib import Path

from flask import Flask, jsonify, render_template, request
from flask_cors import CORS

# ----------------------------------------------------------------------------
# Configuración
# ----------------------------------------------------------------------------
BASE_DIR = Path(__file__).resolve().parent
MENU_PATH = Path(os.getenv("MENU_PATH", BASE_DIR.parent / "frontend" / "menu.json"))
PEDIDOS_PATH = Path(os.getenv("PEDIDOS_PATH", BASE_DIR / "pedidos.json"))
PORT = int(os.getenv("PORT", "5000"))

# Orígenes permitidos (CORS). Por defecto: cualquier *.github.io + localhost.
# Para restringir a tu dominio exacto:
#   ALLOWED_ORIGINS="https://tuusuario.github.io" python app.py
_DEFAULT_ORIGINS = [
    r"https://[a-zA-Z0-9-]+\.github\.io",
    r"http://localhost(:\d+)?",
    r"http://127\.0\.0\.1(:\d+)?",
]
ALLOWED_ORIGINS = [o.strip() for o in os.getenv("ALLOWED_ORIGINS", "").split(",") if o.strip()] or _DEFAULT_ORIGINS

app = Flask(__name__)
app.json.ensure_ascii = False
CORS(app, origins=ALLOWED_ORIGINS, methods=["GET", "POST", "OPTIONS"], allow_headers=["Content-Type"])

_lock = threading.Lock()


# ----------------------------------------------------------------------------
# Utilidades
# ----------------------------------------------------------------------------
def cargar_menu_completo() -> tuple[dict[str, dict], int]:
    """Devuelve ({id: producto}, presupuesto_max). Se relee en cada petición."""
    data = json.loads(MENU_PATH.read_text(encoding="utf-8"))
    if isinstance(data, dict):
        productos = data["productos"]
        max_combo = int(data.get("presupuesto_max") or 0)
    else:
        productos = data
        max_combo = 0
    return {p["id"]: p for p in productos}, max_combo


def cargar_menu() -> dict[str, dict]:
    """Devuelve {id: producto}. Se relee en cada petición para que edites menu.json en caliente."""
    return cargar_menu_completo()[0]


def cargar_pedidos() -> list[dict]:
    if not PEDIDOS_PATH.exists():
        return []
    try:
        return json.loads(PEDIDOS_PATH.read_text(encoding="utf-8") or "[]")
    except json.JSONDecodeError:
        PEDIDOS_PATH.rename(PEDIDOS_PATH.with_suffix(f".corrupto-{int(datetime.now().timestamp())}.json"))
        return []


def guardar_pedidos(pedidos: list[dict]) -> None:
    tmp = PEDIDOS_PATH.with_suffix(".tmp")
    tmp.write_text(json.dumps(pedidos, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(tmp, PEDIDOS_PATH)  # escritura atómica


def normalizar(texto: str) -> str:
    t = unicodedata.normalize("NFD", texto.lower())
    t = "".join(c for c in t if unicodedata.category(c) != "Mn")
    return re.sub(r"\s+", " ", t).strip()


def cop(valor: int) -> str:
    return "$" + f"{round(valor):,}".replace(",", ".")


def construir_resumen(pedidos: list[dict]) -> dict:
    consolidado: dict[str, dict] = {}
    for p in pedidos:
        for tipo in ("postre", "bebida"):
            item = p[tipo]
            c = consolidado.setdefault(
                item["id"],
                {"id": item["id"], "nombre": item["nombre"], "tipo": tipo, "precio": item["precio"], "cantidad": 0, "personas": []},
            )
            c["cantidad"] += 1
            c["personas"].append(p["nombre"])
        for extra in p.get("extras") or []:
            sabor = str(extra.get("sabor", "") or "").strip()
            nombre = str(extra.get("nombre", "Bola de Helado"))
            clave = f"extra:{extra.get('id', nombre)}:{normalizar(sabor)}"
            c = consolidado.setdefault(
                clave,
                {
                    "id": clave,
                    "nombre": f"{nombre} ({sabor})" if sabor else nombre,
                    "tipo": "extra",
                    "precio": int(extra["precio"]),
                    "cantidad": 0,
                    "personas": [],
                },
            )
            c["cantidad"] += 1
            c["personas"].append(p["nombre"])
    orden = {"postre": 0, "extra": 1, "bebida": 2}
    items = sorted(consolidado.values(), key=lambda c: (orden.get(c["tipo"], 9), -c["cantidad"], c["nombre"]))
    for c in items:
        c["subtotal"] = c["cantidad"] * c["precio"]
    total = sum(p["total"] for p in pedidos)
    promedio = round(total / len(pedidos)) if pedidos else 0
    return {
        "pedidos": sorted(pedidos, key=lambda p: p["timestamp"]),
        "consolidado": items,
        "total_general": total,
        "promedio_persona": promedio,
        "cantidad_personas": len(pedidos),
    }


def error(msg: str, status: int = 400):
    return jsonify({"ok": False, "error": msg}), status


# ----------------------------------------------------------------------------
# Rutas
# ----------------------------------------------------------------------------
@app.get("/")
def index():
    return jsonify({"ok": True, "app": "combo-cumple", "endpoints": ["/salud", "/menu", "POST /pedido", "/pedidos", "/resumen"]})


@app.get("/salud")
def salud():
    return jsonify({"ok": True, "hora": datetime.now().isoformat(timespec="seconds")})


@app.get("/menu")
def menu():
    return jsonify(list(cargar_menu().values()))


@app.post("/pedido")
def crear_pedido():
    data = request.get_json(silent=True) or {}
    nombre = re.sub(r"\s+", " ", str(data.get("nombre", ""))).strip()
    postre_id = str(data.get("postre_id", "")).strip()
    bebida_id = str(data.get("bebida_id", "")).strip()
    notas = str(data.get("notas", "") or "").strip()

    if not nombre:
        return error("El nombre es obligatorio para saber de quién es el pedido.")
    if len(nombre) > 60:
        return error("El nombre es demasiado largo (máx. 60 caracteres).")
    if len(notas) > 300:
        return error("Las notas son demasiado largas (máx. 300 caracteres).")

    menu, max_combo = cargar_menu_completo()
    postre = menu.get(postre_id)
    bebida = menu.get(bebida_id)
    if not postre or postre.get("categoria") == "Bebidas":
        return error("Postre inválido.")
    if not bebida or bebida.get("categoria") != "Bebidas":
        return error("Bebida inválida.")

    extras_raw = data.get("extras") or []
    if not isinstance(extras_raw, list):
        return error("Adiciones inválidas.")
    extras = []
    for ex in extras_raw:
        if not isinstance(ex, dict):
            return error("Adición inválida.")
        prod = menu.get(str(ex.get("id", "")).strip())
        if not prod:
            return error("Adición inválida.")
        sabor = re.sub(r"\s+", " ", str(ex.get("sabor", "") or "")).strip()
        if len(sabor) > 100:
            return error("El sabor es demasiado largo (máx. 100 caracteres).")
        extras.append({
            "id": prod["id"],
            "nombre": prod["nombre"],
            "sabor": sabor,
            "precio": int(prod["precio"]),
        })

    total = int(postre["precio"]) + int(bebida["precio"]) + sum(e["precio"] for e in extras)
    if max_combo > 0 and total > max_combo:
        return error("Esa combinación no está disponible. Elige otra opción para tu combo.")

    pedido = {
        "id": uuid.uuid4().hex[:8],
        "nombre": nombre,
        "postre": {"id": postre["id"], "nombre": postre["nombre"], "precio": int(postre["precio"])},
        "bebida": {"id": bebida["id"], "nombre": bebida["nombre"], "precio": int(bebida["precio"])},
        "extras": extras,
        "total": total,
        "notas": notas,
        "timestamp": datetime.now().isoformat(timespec="seconds"),
    }

    with _lock:
        pedidos = cargar_pedidos()
        clave = normalizar(nombre)
        previo = next((p for p in pedidos if normalizar(p["nombre"]) == clave), None)
        if previo:
            return error(
                f"Ya hay un pedido a nombre de «{previo['nombre']}». "
                "Usa un nombre diferente o agrega tu apellido para distinguirlos.",
                409,
            )
        pedidos.append(pedido)
        guardar_pedidos(pedidos)

    # Respuesta pública sin precios para el invitado
    pedido_publico = {
        "id": pedido["id"],
        "nombre": pedido["nombre"],
        "postre": {"id": postre["id"], "nombre": postre["nombre"]},
        "bebida": {"id": bebida["id"], "nombre": bebida["nombre"]},
        "extras": [{"id": e["id"], "nombre": e["nombre"], "sabor": e["sabor"]} for e in extras],
        "notas": pedido["notas"],
        "timestamp": pedido["timestamp"],
    }
    return jsonify({"ok": True, "pedido": pedido_publico}), 201


@app.get("/pedidos")
def listar_pedidos():
    with _lock:
        pedidos = cargar_pedidos()
    return jsonify(construir_resumen(pedidos))


@app.get("/resumen")
def resumen():
    with _lock:
        pedidos = cargar_pedidos()
    r = construir_resumen(pedidos)
    texto_mesero = "\n".join(f"{c['cantidad']}x {c['nombre']}" for c in r["consolidado"])
    return render_template("resumen.html", r=r, cop=cop, texto_mesero=texto_mesero,
                           ahora=datetime.now().strftime("%d/%m/%Y %I:%M %p"))


if __name__ == "__main__":
    print(f"Menú:    {MENU_PATH}")
    print(f"Pedidos: {PEDIDOS_PATH}")
    print(f"Resumen: http://localhost:{PORT}/resumen")
    app.run(host="127.0.0.1", port=PORT, debug=False, threaded=True)
