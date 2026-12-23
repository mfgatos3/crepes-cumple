/* ==========================================================================
   Combo de cumpleaños de Federico · Crepes & Waffles
   (Sin precios ni límite visible para invitados; soporta múltiples pedidos
    desde el mismo celular siempre que usen nombres diferentes).
   ========================================================================== */

// 👇 Cambia esto por tu URL de Cloudflare Tunnel (https://xxxx.trycloudflare.com)
const API_URL = "https://suspended-interested-activity-sweet.trycloudflare.com";

// Truco: también puedes pasarla en el link sin volver a publicar:
//   https://tuusuario.github.io/repo/?api=https://xxxx.trycloudflare.com
const API = (new URLSearchParams(location.search).get("api") || API_URL).replace(/\/+$/, "");

const EVENT_TITLE = "Federico cumple 15 🎂";
const MENU_URL = "menu.json";

/* ------------------------------------------------------------------------ */

const CATEGORIAS = ["Crepes", "Waffles", "Copas", "Helados", "Bebidas"];
const ESTILO = {
  Crepes:  { emoji: "🥞", ph: "linear-gradient(135deg,#8a5a3c,#43281b)" },
  Waffles: { emoji: "🧇", ph: "linear-gradient(135deg,#b07a3f,#5b3a1f)" },
  Gofres:  { emoji: "🍫", ph: "linear-gradient(135deg,#7b4a33,#3a2218)" },
  Copas:   { emoji: "🍨", ph: "linear-gradient(135deg,#a1615b,#4a2a26)" },
  Helados: { emoji: "🍦", ph: "linear-gradient(135deg,#c08d7a,#5a3a30)" },
  Bebidas: { emoji: "🥤", ph: "linear-gradient(135deg,#c9893a,#6a3f1c)" },
};
const EMOJI_SUB = {
  Jugos: "🧃",
  Limonadas: "🍋",
  Batidos: "🥤",
  "Sodas artesanales": "🫧",
  Café: "☕",
  "Café frío": "🧊",
  "Té y aromática": "🍵",
  Chocolates: "🍫",
};
const LS_SEL = "combo-cumple:seleccion";
const LS_DRAFT = "combo-cumple:borrador";
const LS_ENVIADOS = "combo-cumple:enviados";

const $ = (s, el = document) => el.querySelector(s);
const norm = (s) => (s || "").toString().normalize("NFD").replace(/[\u0300-\u036f]/g, "").toLowerCase().replace(/\s+/g, " ").trim();
const esc = (s) => (s ?? "").toString().replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const tipoDe = (p) => (p.categoria === "Bebidas" ? "bebida" : "postre");

const state = {
  productos: [],
  byId: new Map(),
  cards: new Map(),
  sel: { postre: null, bebida: null },
  maxCombo: 0,
  filtro: "Todos",
  q: "",
};

/* ---------------------------- Carga inicial ---------------------------- */
document.addEventListener("DOMContentLoaded", init);

async function init() {
  $("#event-title").textContent = EVENT_TITLE;
  checkServer();

  try {
    const res = await fetch(MENU_URL, { cache: "no-cache" });
    if (!res.ok) throw new Error(res.status);
    const data = await res.json();
    state.productos = Array.isArray(data) ? data : data.productos;
    state.maxCombo = !Array.isArray(data) && Number(data.presupuesto_max) > 0 ? Number(data.presupuesto_max) : 0;
  } catch {
    $("#menu").innerHTML = `<p class="loading">No pude cargar <code>menu.json</code> 😕<br><small>Si abriste el archivo con doble clic, sirve la carpeta con <code>python -m http.server</code>.</small></p>`;
    return;
  }

  state.productos.forEach((p) => state.byId.set(p.id, p));

  // Restaurar selección y borrador de nombre en curso (si recarga sin haber enviado)
  try {
    const s = JSON.parse(localStorage.getItem(LS_SEL) || "{}");
    if (state.byId.has(s.postre)) state.sel.postre = s.postre;
    if (state.byId.has(s.bebida)) state.sel.bebida = s.bebida;
    if (state.sel.postre && state.sel.bebida && !comboValido(state.byId.get(state.sel.postre), state.byId.get(state.sel.bebida))) {
      state.sel.bebida = null;
      localStorage.setItem(LS_SEL, JSON.stringify(state.sel));
    }
    const d = JSON.parse(localStorage.getItem(LS_DRAFT) || "{}");
    if (d.nombre) $("#nombre-main").value = d.nombre;
    if (d.notas) $("#notas-main").value = d.notas;
    if (d.saborHelado) {
      $("#sabor-helado-main").value = d.saborHelado;
      $("#sabor-helado").value = d.saborHelado;
    }
  } catch {}

  renderChips();
  renderMenu();
  bindUI();
  showSentOrders();
  applyFilter();
  update();
}

/* ------------------------------ Render ------------------------------ */
function renderChips() {
  const counts = Object.fromEntries(CATEGORIAS.map((c) => [c, state.productos.filter((p) => p.categoria === c).length]));
  const cats = ["Todos", ...CATEGORIAS.filter((c) => counts[c])];
  $("#chips").innerHTML = cats
    .map((c) => {
      const emoji = c === "Todos" ? "✨" : ESTILO[c]?.emoji || "";
      const n = c === "Todos" ? state.productos.length : counts[c];
      return `<button type="button" class="chip" data-cat="${esc(c)}" aria-pressed="${c === state.filtro}">${emoji} ${esc(c)} <small>${n}</small></button>`;
    })
    .join("");
}

function renderMenu() {
  const menu = $("#menu");
  menu.innerHTML = "";
  for (const cat of CATEGORIAS) {
    const items = state.productos.filter((p) => p.categoria === cat);
    if (!items.length) continue;

    const section = document.createElement("section");
    section.className = "section";
    section.dataset.cat = cat;
    section.innerHTML = `<div class="section__head"><h2 class="section__title">${ESTILO[cat]?.emoji || ""} ${esc(cat)}</h2>
      <span class="section__hint">${cat === "Bebidas" ? "Elige 1 bebida" : "Elige 1 postre"}</span></div>`;

    const subs = [...new Set(items.map((p) => p.subcategoria || ""))];
    for (const sub of subs) {
      const group = document.createElement("div");
      group.className = "group";
      if (sub && sub !== cat) group.innerHTML = `<h3 class="sub">${esc(sub)}</h3>`;
      const grid = document.createElement("div");
      grid.className = "grid";
      items.filter((p) => (p.subcategoria || "") === sub).forEach((p) => grid.appendChild(cardEl(p)));
      group.appendChild(grid);
      section.appendChild(group);
    }
    menu.appendChild(section);
  }
}

function placeholder(p) {
  const st = ESTILO[p.categoria] || ESTILO.Bebidas;
  let emoji = EMOJI_SUB[p.subcategoria] || st.emoji;
  if (/agua/i.test(p.nombre)) emoji = "💧";
  const div = document.createElement("div");
  div.className = "ph";
  div.style.setProperty("--ph", st.ph);
  div.innerHTML = `<span>${emoji}</span>`;
  return div;
}

function cardEl(p) {
  const el = document.createElement("article");
  el.className = "card";
  el.tabIndex = 0;
  el.setAttribute("role", "button");
  el.dataset.id = p.id;
  el._search = norm([p.nombre, p.descripcion, p.subcategoria, p.categoria, ...(p.alergenos || [])].join(" "));

  const tags = (p.alergenos || [])
    .map((a) => `<span class="tag ${/nuec|man/i.test(a) ? "tag--nuts" : ""}">${esc(a)}</span>`)
    .join("");

  el.innerHTML = `
    <div class="card__media"></div>
    <span class="card__check" aria-hidden="true">✓</span>
    <div class="card__body">
      <h4 class="card__name">${esc(p.nombre)}</h4>
      <p class="card__desc">${esc(p.descripcion)}</p>
      ${tags ? `<div class="card__foot">${tags}</div>` : ""}
    </div>`;

  const media = $(".card__media", el);
  if (p.imagen) {
    const img = new Image();
    img.alt = p.nombre;
    img.loading = "lazy";
    img.decoding = "async";
    img.addEventListener("error", () => img.replaceWith(placeholder(p)), { once: true });
    img.src = p.imagen;
    media.appendChild(img);
  } else {
    media.appendChild(placeholder(p));
  }

  state.cards.set(p.id, el);
  return el;
}

/* ------------------------------ Filtros ------------------------------ */
function comboValido(a, b) {
  if (!state.maxCombo || !a || !b) return true;
  return Number(a.precio) + Number(b.precio) <= state.maxCombo;
}

function esCompatible(p) {
  if (!state.maxCombo) return true;
  const postre = state.sel.postre ? state.byId.get(state.sel.postre) : null;
  const bebida = state.sel.bebida ? state.byId.get(state.sel.bebida) : null;
  if (postre && bebida) return true; // Ambos elegidos: deja ver todo para cambiar
  const t = tipoDe(p);
  if (t === "bebida" && postre) return comboValido(postre, p);
  if (t === "postre" && bebida) return comboValido(p, bebida);
  return true;
}

function applyFilter() {
  const terms = norm(state.q).split(/\s+/).filter(Boolean);
  let visibles = 0;
  let totalCompat = 0;
  const catCompat = Object.fromEntries(CATEGORIAS.map((c) => [c, 0]));
  for (const section of document.querySelectorAll(".section")) {
    const cat = section.dataset.cat;
    const catOk = state.filtro === "Todos" || cat === state.filtro;
    let secCount = 0;
    for (const group of section.querySelectorAll(".group")) {
      let gCount = 0;
      for (const card of group.querySelectorAll(".card")) {
        const p = state.byId.get(card.dataset.id);
        const compat = esCompatible(p);
        if (compat) {
          catCompat[cat] = (catCompat[cat] || 0) + 1;
          totalCompat++;
        }
        const ok = catOk && compat && terms.every((t) => card._search.includes(t));
        card.hidden = !ok;
        if (ok) gCount++;
      }
      group.hidden = gCount === 0;
      secCount += gCount;
    }
    section.hidden = secCount === 0;
    visibles += secCount;
  }
  $("#empty").hidden = visibles > 0;
  document.querySelectorAll(".chip").forEach((c) => {
    const cat = c.dataset.cat;
    c.setAttribute("aria-pressed", cat === state.filtro);
    const sm = $("small", c);
    if (sm) sm.textContent = cat === "Todos" ? totalCompat : (catCompat[cat] || 0);
  });
}

function setFiltro(cat, scroll = true) {
  state.filtro = cat;
  applyFilter();
  const chip = document.querySelector(`.chip[data-cat="${CSS.escape(cat)}"]`);
  chip?.scrollIntoView({ inline: "center", block: "nearest", behavior: "smooth" });
  if (scroll) {
    const top = $("#menu").getBoundingClientRect().top + scrollY - $("#toolbar").offsetHeight - 8;
    if (scrollY > top) scrollTo({ top, behavior: "smooth" });
  }
}

/* ------------------------------ Selección ------------------------------ */
let jumpTimer;
function scrollToBebidas() {
  if (state.q) {
    $("#search").value = "";
    state.q = "";
    applyFilter();
  }
  if (state.filtro !== "Todos" && state.filtro !== "Bebidas") {
    setFiltro("Bebidas", true);
    return;
  }
  const sec = document.querySelector('.section[data-cat="Bebidas"]');
  if (!sec) return;
  const top = sec.getBoundingClientRect().top + scrollY - $("#toolbar").offsetHeight - 8;
  scrollTo({ top: Math.max(0, top), behavior: "smooth" });
}

function toggle(id) {
  const p = state.byId.get(id);
  if (!p) return;
  const t = tipoDe(p);
  clearTimeout(jumpTimer);
  if (state.sel[t] === id) {
    state.sel[t] = null;
  } else {
    state.sel[t] = id;
    const otro = t === "postre" ? "bebida" : "postre";
    const otroProd = state.sel[otro] ? state.byId.get(state.sel[otro]) : null;
    if (otroProd && !comboValido(p, otroProd)) {
      state.sel[otro] = null;
    }
    if (!state.sel[otro]) {
      toast(t === "postre" ? "¡Postre elegido! Ahora elige tu bebida 🥤" : "¡Bebida elegida! Ahora elige tu postre 🍨");
      if (t === "postre") {
        jumpTimer = setTimeout(scrollToBebidas, 220);
      }
    }
  }
  localStorage.setItem(LS_SEL, JSON.stringify(state.sel));
  applyFilter();
  update();
}

function update() {
  for (const [id, card] of state.cards) {
    const p = state.byId.get(id);
    const selected = state.sel[tipoDe(p)] === id;
    card.classList.toggle("is-selected", selected);
    card.setAttribute("aria-pressed", selected);
  }

  for (const t of ["postre", "bebida"]) {
    const slot = $(`#slot-${t}`);
    const p = state.sel[t] && state.byId.get(state.sel[t]);
    slot.classList.toggle("is-filled", !!p);
    $(".slot__name", slot).textContent = p ? p.nombre : "Toca para elegir";
  }

  const pasos = (state.sel.postre ? 1 : 0) + (state.sel.bebida ? 1 : 0);
  const listo = pasos === 2;
  const nombreArriba = $("#nombre-main").value.trim();

  $("#budget-fill").style.width = pasos * 50 + "%";
  $("#budget-step").textContent = `${pasos} / 2`;
  $("#tray").classList.toggle("is-ready", listo);

  let msg;
  if (listo) msg = nombreArriba ? `¡Combo listo para ${nombreArriba}! ✨` : "¡Combo completo! Falta confirmar tu nombre";
  else if (state.sel.postre) msg = "Ahora elige tu bebida 🥤";
  else if (state.sel.bebida) msg = "Ahora elige tu postre 🍨";
  else msg = "Elige 1 postre y 1 bebida";
  $("#budget-msg").textContent = msg;

  const esBola = state.sel.postre === "bola-de-helado";
  const flavorMain = $("#flavor-field-main");
  if (flavorMain) flavorMain.hidden = !esBola;

  const btn = $("#btn-continuar");
  btn.disabled = !listo;
  btn.textContent = listo ? "Enviar pedido →" : "Enviar pedido";
}

/* ------------------------------ UI / eventos ------------------------------ */
function saveDraft() {
  localStorage.setItem(
    LS_DRAFT,
    JSON.stringify({
      nombre: $("#nombre-main").value,
      notas: $("#notas-main").value,
      saborHelado: $("#sabor-helado-main").value,
    })
  );
}

function bindUI() {
  $("#chips").addEventListener("click", (e) => {
    const chip = e.target.closest(".chip");
    if (chip) setFiltro(chip.dataset.cat);
  });

  let t;
  $("#search").addEventListener("input", (e) => {
    clearTimeout(t);
    t = setTimeout(() => { state.q = e.target.value; applyFilter(); }, 120);
  });

  $("#menu").addEventListener("click", (e) => {
    const card = e.target.closest(".card");
    if (card) toggle(card.dataset.id);
  });
  $("#menu").addEventListener("keydown", (e) => {
    const card = e.target.closest(".card");
    if (card && (e.key === "Enter" || e.key === " ")) { e.preventDefault(); toggle(card.dataset.id); }
  });

  // Sincronizar campos de arriba con el diálogo de confirmación
  $("#nombre-main").addEventListener("input", () => {
    $("#nombre").value = $("#nombre-main").value;
    saveDraft();
    update();
  });
  $("#notas-main").addEventListener("input", () => {
    $("#notas").value = $("#notas-main").value;
    saveDraft();
  });
  $("#nombre").addEventListener("input", () => {
    $("#nombre-main").value = $("#nombre").value;
    $("#nombre").closest(".field").classList.remove("is-invalid");
    $("#nombre-err").hidden = true;
    $("#form-error").hidden = true;
    saveDraft();
    update();
  });
  $("#notas").addEventListener("input", () => {
    $("#notas-main").value = $("#notas").value;
    $("#sabor-helado").closest(".field").classList.remove("is-invalid");
    $("#sabor-err").hidden = true;
    saveDraft();
  });
  $("#sabor-helado-main").addEventListener("input", () => {
    $("#sabor-helado").value = $("#sabor-helado-main").value;
    saveDraft();
  });
  $("#sabor-helado").addEventListener("input", () => {
    $("#sabor-helado-main").value = $("#sabor-helado").value;
    $("#sabor-helado").closest(".field").classList.remove("is-invalid");
    $("#sabor-err").hidden = true;
    saveDraft();
  });

  // Tocar un slot: si está vacío filtra esa categoría; si está lleno, lleva a la tarjeta
  document.querySelectorAll(".slot").forEach((slot) =>
    slot.addEventListener("click", () => {
      const tipo = slot.dataset.tipo;
      const id = state.sel[tipo];
      if (!id) {
        $("#search").value = ""; state.q = "";
        setFiltro(tipo === "bebida" ? "Bebidas" : "Todos");
        if (tipo === "postre") {
          document.querySelector('.section[data-cat="Crepes"]')?.scrollIntoView({ behavior: "smooth" });
        }
        return;
      }
      const card = state.cards.get(id);
      if (card.hidden) { $("#search").value = ""; state.q = ""; setFiltro("Todos", false); }
      card.scrollIntoView({ behavior: "smooth", block: "center" });
      card.animate([{ transform: "scale(1)" }, { transform: "scale(1.03)" }, { transform: "scale(1)" }], { duration: 400 });
    })
  );

  $("#btn-continuar").addEventListener("click", openDialog);
  $("#dlg-close").addEventListener("click", () => $("#dlg").close());
  $("#btn-ok").addEventListener("click", () => $("#dlg").close());
  $("#btn-otro").addEventListener("click", () => {
    $("#dlg").close();
    $("#search").value = "";
    state.q = "";
    setFiltro("Todos", false);
    $("#guest-box").scrollIntoView({ behavior: "smooth", block: "center" });
    setTimeout(() => $("#nombre-main").focus(), 250);
  });
  $("#dlg").addEventListener("click", (e) => { if (e.target === e.currentTarget) e.currentTarget.close(); });
  $("#form").addEventListener("submit", submit);
}

function openDialog() {
  const postre = state.byId.get(state.sel.postre);
  const bebida = state.byId.get(state.sel.bebida);
  $("#dlg-summary").innerHTML = `
    <li>🍨 ${esc(postre.nombre)}</li>
    <li>🥤 ${esc(bebida.nombre)}</li>`;
  $("#nombre").value = $("#nombre-main").value;
  $("#notas").value = $("#notas-main").value;
  const esBola = state.sel.postre === "bola-de-helado";
  $("#flavor-field").hidden = !esBola;
  $("#sabor-helado").value = $("#sabor-helado-main").value;
  $("#sabor-helado").closest(".field").classList.remove("is-invalid");
  $("#sabor-err").hidden = true;
  $("#nombre").closest(".field").classList.remove("is-invalid");
  $("#nombre-err").hidden = true;
  $("#form").hidden = false;
  $("#dlg-ok").hidden = true;
  $("#form-error").hidden = true;
  $("#dlg").showModal();
  if (!$("#nombre").value.trim()) {
    setTimeout(() => $("#nombre").focus(), 50);
  } else if (esBola && !$("#sabor-helado").value.trim() && !$("#notas").value.trim()) {
    setTimeout(() => $("#sabor-helado").focus(), 50);
  }
}

async function submit(e) {
  e.preventDefault();
  const nombre = $("#nombre").value.trim();
  const notasBase = $("#notas").value.trim();
  const esBola = state.sel.postre === "bola-de-helado";
  const saborHelado = esBola ? $("#sabor-helado").value.trim() : "";
  const errBox = $("#form-error");

  if (!nombre) {
    $("#nombre").closest(".field").classList.add("is-invalid");
    $("#nombre-err").hidden = false;
    $("#nombre").focus();
    return;
  }

  if (esBola && !saborHelado && !notasBase) {
    $("#sabor-helado").closest(".field").classList.add("is-invalid");
    $("#sabor-err").hidden = false;
    $("#sabor-helado").focus();
    return;
  }

  const notas = (saborHelado ? `Sabor bola de helado: ${saborHelado}${notasBase ? " · " + notasBase : ""}` : notasBase).slice(0, 300);

  // Verificar si desde este mismo celular ya enviaron con ese nombre
  const enviados = getSentOrders();
  const repetidoLocal = enviados.find((o) => norm(o.nombre) === norm(nombre));
  if (repetidoLocal) {
    errBox.textContent = `Ya enviaste un pedido a nombre de «${repetidoLocal.nombre}». Usa otro nombre o agrega el apellido para la siguiente persona.`;
    errBox.hidden = false;
    $("#nombre").closest(".field").classList.add("is-invalid");
    $("#nombre").focus();
    return;
  }

  const btn = $("#btn-enviar");
  btn.disabled = true;
  btn.textContent = "Enviando…";
  errBox.hidden = true;

  const ctrl = new AbortController();
  const timer = setTimeout(() => ctrl.abort(), 15000);
  try {
    const res = await fetch(`${API}/pedido`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ nombre, postre_id: state.sel.postre, bebida_id: state.sel.bebida, notas }),
      signal: ctrl.signal,
    });
    const data = await res.json().catch(() => ({}));
    if (!res.ok || !data.ok) throw new Error(data.error || `Error del servidor (${res.status}).`);

    const ped = data.pedido;
    enviados.push({
      id: ped.id,
      nombre: ped.nombre,
      postre: ped.postre.nombre,
      bebida: ped.bebida.nombre,
    });
    localStorage.setItem(LS_ENVIADOS, JSON.stringify(enviados));

    // Limpiar todo para que otra persona pueda pedir desde este mismo celular
    state.sel = { postre: null, bebida: null };
    localStorage.removeItem(LS_SEL);
    localStorage.removeItem(LS_DRAFT);
    $("#nombre-main").value = "";
    $("#notas-main").value = "";
    $("#sabor-helado-main").value = "";
    $("#nombre").value = "";
    $("#notas").value = "";
    $("#sabor-helado").value = "";
    applyFilter();
    update();
    showSentOrders();

    $("#ok-title").textContent = "¡Pedido guardado!";
    $("#ok-text").innerHTML = `Gracias, <b>${esc(ped.nombre)}</b>.<br>🍨 ${esc(ped.postre.nombre)}<br>🥤 ${esc(ped.bebida.nombre)}`;
    $("#form").hidden = true;
    $("#dlg-ok").hidden = false;
  } catch (err) {
    const red = err.name === "AbortError" || err instanceof TypeError;
    errBox.textContent = red
      ? "No pude conectar con el servidor 😕. Revisa tu conexión e inténtalo de nuevo, o avísale al organizador."
      : err.message;
    errBox.hidden = false;
  } finally {
    clearTimeout(timer);
    btn.disabled = false;
    btn.textContent = "Confirmar y enviar";
  }
}

/* ------------------------------ Extras ------------------------------ */
function getSentOrders() {
  try {
    const arr = JSON.parse(localStorage.getItem(LS_ENVIADOS) || "[]");
    return Array.isArray(arr) ? arr : [];
  } catch {
    return [];
  }
}

function showSentOrders() {
  const enviados = getSentOrders();
  const box = $("#prev-order");
  if (!enviados.length) {
    box.hidden = true;
    return;
  }
  const items = enviados
    .map((o) => `<li class="sent-pill"><b>${esc(o.nombre)}</b>: ${esc(o.postre)} + ${esc(o.bebida)}</li>`)
    .join("");
  box.innerHTML = `<p class="notice__title">✅ Pedidos enviados desde este celular (${enviados.length}):</p><ul class="sent-list">${items}</ul>`;
  box.hidden = false;
}

async function checkServer() {
  const el = $("#status");
  const label = $("span", el);
  const ctrl = new AbortController();
  const timer = setTimeout(() => ctrl.abort(), 7000);
  try {
    const res = await fetch(`${API}/salud`, { signal: ctrl.signal });
    if (!res.ok) throw new Error();
    el.className = "status ok";
    label.textContent = "En línea";
  } catch {
    el.className = "status down";
    label.textContent = "Servidor desconectado";
    el.title = `No responde ${API}`;
  } finally {
    clearTimeout(timer);
  }
}

let toastTimer;
function toast(msg) {
  const el = $("#toast");
  el.textContent = msg;
  el.hidden = false;
  el.style.animation = "none"; void el.offsetWidth; el.style.animation = "";
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => (el.hidden = true), 2600);
}
