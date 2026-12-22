# 🤖 AGENTS.md — Guía de relevo para otro agente (Antigravity) en Laptop / otro PC

Si el usuario abrió este repositorio en su **laptop u otro computador** (por ejemplo, porque se fue la luz o el Wi-Fi en el PC de escritorio) y te pide **"poner todo a correr"** o **"hacer el relevo del servidor"**, sigue exactamente esta guía.

---

## 1. Contexto rápido del proyecto

- **Qué es:** Web app para que los invitados al **cumpleaños 15 de Federico** elijan **1 postre + 1 bebida** de Crepes & Waffles antes de llegar al restaurante.
- **Repositorio GitHub:** `https://github.com/mfgatos3/crepes-cumple` (cuenta GitHub: `mfgatos3`).
- **Frontend público (GitHub Pages):** `https://mfgatos3.github.io/crepes-cumple/`
  - Se despliega automáticamente con `.github/workflows/pages.yml` cada vez que se hace `git push` con cambios en `frontend/`.
  - **Reglas importantes (NO romper):**
    1. **Cero precios y cero límite de presupuesto para los invitados:** los invitados **no** deben ver precios ni ningún tope de $30.000 en la web ni al enviar.
    2. **Precios privados solo para el organizador:** el backend lee los precios reales desde `frontend/menu.json` y calcula la cuenta total y el promedio por persona únicamente en la vista privada `/resumen`.
    3. **Nombre obligatorio y visible:** el invitado escribe su nombre arriba (o al confirmar).
    4. **Varios pedidos desde el mismo celular:** permitido siempre y cuando los **nombres sean diferentes** (si un nombre ya existe, el backend devuelve `409` para no sobrescribir a nadie).
- **Backend local:** Flask (`backend/app.py`) corriendo en `127.0.0.1:5000`, expuesto a internet por HTTPS con **Cloudflare Tunnel (`cloudflared`)**.

---

## 2. Pasos exactos para levantar todo en esta nueva máquina

### Paso A — Preparar entorno Python y levantar el backend (puerto 5000)

**En Linux / macOS:**
```bash
cd backend
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/python app.py
```

**En Windows (PowerShell):**
```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\pip install -r requirements.txt
.\.venv\Scripts\python app.py
```

*(Si ejecutas como agente, lánzalo en segundo plano / daemon y verifica `curl -s http://127.0.0.1:5000/salud` → `{"ok":true,...}`).*

---

### Paso B — Instalar (si falta) y levantar `cloudflared` hacia `http://127.0.0.1:5000`

Primero revisa si `cloudflared` ya existe (`which cloudflared` o `~/.local/bin/cloudflared`). Si no está instalado:

- **Linux x86_64 (sin sudo):**
  ```bash
  mkdir -p ~/.local/bin
  curl -sL "https://github.com/cloudflare/cloudflared/releases/latest/download/cloudflared-linux-amd64" -o ~/.local/bin/cloudflared
  chmod +x ~/.local/bin/cloudflared
  ```
- **Linux ARM64 (sin sudo):** cambia `amd64` por `arm64`.
- **macOS:** `brew install cloudflared`
- **Windows:** `winget install --id Cloudflare.cloudflared -e`

Luego levanta el túnel en segundo plano (daemon):
```bash
cloudflared tunnel --no-autoupdate --url http://127.0.0.1:5000
```

Copia de los logs la URL pública `https://xxxx-xxxx-xxxx-xxxx.trycloudflare.com` y verifica que responda:
```bash
curl -s https://xxxx-xxxx-xxxx-xxxx.trycloudflare.com/salud
```

---

### Paso C — Conectar la web de los invitados al nuevo túnel

Los invitados probablemente **ya tienen en WhatsApp** el link `https://mfgatos3.github.io/crepes-cumple/`. Tienes dos formas de apuntarlo al nuevo túnel de la laptop:

#### Opción 1 (Recomendada): Actualizar `API_URL` y hacer push para que el MISMO link siga funcionando
1. Edita la línea 8 de `frontend/js/app.js`:
   ```js
   const API_URL = "https://NUEVO-TUNEL.trycloudflare.com";
   ```
2. Si esta laptop aún no tiene sesión de GitHub iniciada:
   - Puedes bajar `gh` sin sudo en Linux:
     ```bash
     mkdir -p ~/.local/bin
     GH_VER=$(curl -sI https://github.com/cli/cli/releases/latest | grep -i '^location:' | sed -E 's|.*/tag/v([0-9.]+).*|\1|' | tr -d '\r')
     curl -sL "https://github.com/cli/cli/releases/download/v${GH_VER}/gh_${GH_VER}_linux_amd64.tar.gz" | tar -xz -C /tmp
     mv "/tmp/gh_${GH_VER}_linux_amd64/bin/gh" ~/.local/bin/gh && chmod +x ~/.local/bin/gh
     printf '\n' | ~/.local/bin/gh auth login -h github.com -p https -w -s workflow
     ~/.local/bin/gh auth setup-git
     ```
   - Pásale al usuario el código de `https://github.com/login/device` para autorizar como `mfgatos3`.
3. Haz commit y push:
   ```bash
   git config user.name "mfgatos3"
   git config user.email "mfgatos3@users.noreply.github.com"
   git add frontend/js/app.js
   git commit -m "Apuntar API_URL al túnel de laptop"
   git push origin main
   ```
4. En ~30 segundos GitHub Actions redespliega y **`https://mfgatos3.github.io/crepes-cumple/` queda conectado automáticamente a la laptop** (el punto arriba a la derecha pasará a verde **«En línea»**).

#### Opción 2 (Emergencia inmediata sin push ni login en GitHub)
`frontend/js/app.js` acepta el parámetro `?api=` en la URL. El usuario puede compartir directamente este link y funciona al instante sin republicar nada:
```text
https://mfgatos3.github.io/crepes-cumple/?api=https://NUEVO-TUNEL.trycloudflare.com
```

---

## 3. Cómo recuperar pedidos previos si ya habían pedido en el PC de escritorio

`backend/pedidos.json` está en `.gitignore` para no exponer nombres de invitados en un repositorio público. Si antes del corte ya habían entrado pedidos en el PC de escritorio:

1. **Si el PC de escritorio sigue accesible o el usuario copió el archivo:** basta con colocar `pedidos.json` dentro de `backend/pedidos.json` (no hace falta reiniciar Flask; lo lee en cada petición).
2. **Si el usuario solo tiene una captura de pantalla o texto de `/resumen` en su celular:** puedes reconstruir `backend/pedidos.json` fácilmente buscando cada producto en `frontend/menu.json`. El formato exacto de `backend/pedidos.json` es una lista JSON así:

```json
[
  {
    "id": "a1b2c3d4",
    "nombre": "Nombre Invitado",
    "postre": {
      "id": "crepe-nutella",
      "nombre": "Crepe de Nutella®",
      "precio": 16900
    },
    "bebida": {
      "id": "limonada-coco",
      "nombre": "Limonada de Coco",
      "precio": 11600
    },
    "total": 28500,
    "notas": "sin nueces",
    "timestamp": "2026-12-22T16:30:00"
  }
]
```

---

## 4. Links que debes entregarle al usuario cuando termines

Cuando dejes todo corriendo en la laptop, entrégale siempre estos dos links verificados:

1. **Link para invitados:** `https://mfgatos3.github.io/crepes-cumple/` (o con `?api=...` si usaste la Opción 2).
2. **Link privado de resumen (consolidado para el mesero + precios + total):**
   - En la laptop: `http://localhost:5000/resumen`
   - En su celular: `https://NUEVO-TUNEL.trycloudflare.com/resumen`
