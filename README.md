# 🎂 Combo de cumpleaños · Crepes & Waffles

> 🤖 **¿Estás abriendo esto con Antigravity en otra PC o laptop de respaldo?** Lee **[AGENTS.md](AGENTS.md)**: tiene todas las instrucciones paso a paso para levantar el servidor, crear el nuevo túnel de Cloudflare, reconectar GitHub Pages y recuperar pedidos previos.

Los invitados escriben su nombre y eligen **1 postre + 1 bebida** desde el celular (sin ver precios ni límite); tú ves el consolidado con precios y total de la cuenta en `/resumen`.

```
crepes-cumple/
├── frontend/          → GitHub Pages (HTML/CSS/JS puro)
│   ├── index.html
│   ├── css/styles.css
│   ├── js/app.js      → const API_URL = "..." (arriba del archivo)
│   ├── menu.json      → productos (el backend también lo lee para validar precios)
│   └── img/<id>.jpg   → fotos opcionales; si falta una, sale un placeholder
├── backend/           → Flask local (tu PC)
│   ├── app.py
│   ├── requirements.txt
│   ├── templates/resumen.html
│   └── pedidos.json   → se crea solo
└── .github/workflows/pages.yml → publica frontend/ en GitHub Pages
```

## 1. Backend local

```bash
cd backend
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python app.py
```

- Resumen para el restaurante: <http://localhost:5000/resumen>
- JSON: <http://localhost:5000/pedidos>
- Varias personas pueden pedir desde el **mismo celular** siempre que usen **nombres diferentes** (si un nombre ya existe, pide agregar apellido/apodo para no sobrescribir a nadie). Para borrar o corregir uno, edita `backend/pedidos.json`.

## 2. Túnel HTTPS con Cloudflare (otra terminal)

```bash
sudo pacman -S cloudflared        # Arch. Otros: https://developers.cloudflare.com/cloudflare-one/connections/connect-networks/downloads/
cloudflared tunnel --url http://localhost:5000
```

Copia la URL `https://xxxx.trycloudflare.com` que imprime. ⚠️ Cambia cada vez que reinicias `cloudflared`.

## 3. Conectar el frontend

**Opción A** – edita `frontend/js/app.js` y haz push:

```js
const API_URL = "https://xxxx.trycloudflare.com";
```

**Opción B (sin volver a publicar)** – comparte el link con el parámetro `api`:

```
https://TUUSUARIO.github.io/TUREPO/?api=https://xxxx.trycloudflare.com
```

El punto verde/rojo arriba a la derecha indica si el servidor responde.

## 4. Publicar en GitHub Pages

```bash
git init && git add . && git commit -m "Combo cumple"
git branch -M main
git remote add origin https://github.com/TUUSUARIO/TUREPO.git
git push -u origin main
```

En GitHub: **Settings → Pages → Source: GitHub Actions**. El workflow publica `frontend/` en cada push.

## Probar todo en local

```bash
# terminal 1
cd backend && source .venv/bin/activate && python app.py
# terminal 2
cd frontend && python -m http.server 8000
```

Abre <http://localhost:8000> (no abras `index.html` con doble clic: `fetch("menu.json")` no funciona con `file://`).

## Notas

- **CORS**: por defecto acepta `https://*.github.io` y `localhost`. Para restringir a tu dominio exacto:
  `ALLOWED_ORIGINS="https://tuusuario.github.io" python app.py`
- **Fotos**: guarda `frontend/img/<id>.jpg` usando el `id` de `menu.json` (ej. `crepe-nutella.jpg`). También puedes importarlas de una página guardada con `Ctrl+S` ("Página web, completa" o `.mhtml`) usando:
  `python3 tools/importar_fotos_rappi.py ~/Descargas/rappi.html --aplicar`
- **Menú/precios**: edita `frontend/menu.json`; el backend lo relee en cada pedido.
- `/resumen` es público mientras el túnel esté arriba; apaga `cloudflared` al terminar.
