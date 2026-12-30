"use strict";
/* Unidades, despliegue y simulación en el tiempo. La lista de unidades se guarda solo en este navegador. */
const CLAVE = "deriva-unidades", CAMPOS = { base: ["Base", "t", 1], posicion: ["Posición de la base", "t", 1],
  velocidad_kt: ["Tránsito, kt"], busqueda_kt: ["Búsqueda, kt"], autonomia_h: ["Autonomía útil, h"], altura_m: ["Altura de vuelo u ojos, m"],
  alistamiento_min: ["Alistamiento, min"], horas: ["Horas en zona", "n", 0, "4"], barrido_mn: ["Ancho de barrido sin corregir, mn", "n", 1, "del manual, si es persona"],
  entrada: ["Entrada en zona (UTC)", "h", 1] };
let flota = [], inicial = [], tipos = {}, plan = null, turnoLlegada = 0, andando = null;
const capaPlan = L.layerGroup().addTo(mapa), capaMovil = L.layerGroup().addTo(mapa);
const hora = iso => utc(iso, { day: "2-digit", month: "2-digit", hour: "2-digit", minute: "2-digit" });
const guardar = () => { try { localStorage.setItem(CLAVE, JSON.stringify(flota.map(({ eta, entrada, ...u }) => u))); } catch { /* sin almacén, vale para esta sesión */ } };
const planError = t => { $("#plan-error").textContent = t || ""; $("#plan-error").hidden = !t; };

const listas = fetch("api/unidades").then(r => r.json()).then(d => {
  tipos = d.tipos; inicial = d.flota;
  let mia = null;
  try { mia = JSON.parse(localStorage.getItem(CLAVE)); } catch { /* lista estropeada: la inicial */ }
  flota = Array.isArray(mia) ? mia : structuredClone(inicial);
  pintarFlota();
}).catch(() => planError("No se ha podido leer la lista de unidades."));

const zonaPlan = () => resultado?.horizontes[elegido].zonas[$("#plan-zona").value || 0];
function medio(u) {
  const m = { ...u, base: u.base || "" };
  for (const [k, [nombre, tipo]] of Object.entries(CAMPOS)) {
    if (tipo === "t") continue;
    if (tipo === "h") { m[k] = u[k] ? u[k] + "Z" : null; continue; }
    const t = String(u[k] ?? "").trim().replace(",", ".");
    if (t && isNaN(+t)) throw Error(`${u.nombre}: ${nombre.toLowerCase()} no es un número`);
    if (!t && k !== "horas" && k !== "barrido_mn") throw Error(`${u.nombre}: falta ${nombre.toLowerCase()}`);
    m[k] = t ? +t : null;
  }
  return m;
}
async function pedir(que, datos) {
  const r = await fetch("api/" + que, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(datos) })
    .catch(() => { throw Error("No hay conexión con el motor. ¿Sigue abierto?"); });
  const d = await r.json().catch(() => ({}));
  if (!r.ok) throw Error(d.error || "No se ha podido calcular el despliegue.");
  return d;
}

/* ---------- Lista de unidades ---------- */
function pintarFlota() {
  const abiertas = new Set([...document.querySelectorAll("#flota details[open]")].map(d => d.dataset.i));
  $("#flota").replaceChildren(...flota.map((u, i) => {
    const caja = nodo("div", null, "unidad"), fila = nodo("div"), c = nodo("input"), l = nodo("label"), eta = nodo("span", null, "eta");
    c.type = "checkbox"; c.id = "u" + i; c.checked = !!u.va; c.disabled = !u.operativa;
    c.onchange = () => { u.va = c.checked; u.tocada = true; };
    l.htmlFor = c.id; l.append(nodo("b", u.nombre), nodo("small", u.operativa ? u.base : "No operativa"));
    if (u.operativa && u.eta !== undefined) eta.textContent = u.eta == null ? "sin paso" : `${Math.floor(u.eta)} h ${String(Math.floor(u.eta % 1 * 60)).padStart(2, "0")} min`;
    eta.title = "Desde la movilización hasta el centro de la zona";
    fila.append(c, l, eta);
    const d = nodo("details"), datos = nodo("div", null, "datos");
    d.dataset.i = i; d.open = abiertas.has(String(i));
    const campo = (texto, control, ancho) => { const e = nodo("label", texto, ancho ? "ancho" : ""); e.append(control); datos.append(e); };
    const entrada = (k, tipo, pista) => {
      const x = nodo("input"); x.value = tipo === "n" ? String(u[k] ?? "").replace(".", ",") : u[k] ?? "";
      if (tipo === "h") x.type = "datetime-local"; else if (tipo === "n") x.inputMode = "decimal";
      if (pista) x.placeholder = pista;
      x.onchange = () => { u[k] = x.value.trim(); u.revisar = ""; guardar(); if (["posicion", "velocidad_kt", "alistamiento_min", "nombre"].includes(k)) { pintarFlota(); llegadas(); } };
      return x;
    };
    campo("Nombre", entrada("nombre", "t"), 1);
    const s = nodo("select"); s.append(...Object.entries(tipos).map(([v, t]) => new Option(t, v, false, v === u.tipo)));
    s.onchange = () => { u.tipo = s.value; guardar(); llegadas(); }; campo("Tipo", s, 1);
    for (const [k, [t, tipo, ancho, pista]] of Object.entries(CAMPOS)) campo(t, entrada(k, tipo || "n", pista), ancho);
    const b = nodo("button", u.operativa ? "Marcar no operativa" : "Marcar operativa"), q = nodo("button", "Quitar");
    b.type = q.type = "button";
    b.onclick = () => { u.operativa = !u.operativa; if (!u.operativa) u.va = false; guardar(); pintarFlota(); llegadas(); };
    q.onclick = () => { flota.splice(i, 1); guardar(); pintarFlota(); };
    datos.append(b, q);
    d.append(nodo("summary", u.revisar ? "Datos · por revisar" : "Datos"));
    if (u.revisar) d.append(nodo("small", "Provisional: " + u.revisar));
    d.append(datos); caja.append(fila, d);
    return caja;
  }));
}
$("#unidad-nueva").onclick = () => {
  flota.push({ nombre: "Nueva unidad", tipo: "salvamar", base: "", posicion: zonaPlan()?.centro || "", velocidad_kt: 25, busqueda_kt: 15, autonomia_h: 10,
    altura_m: 3, alistamiento_min: 20, operativa: true, revisar: "todos los datos" });
  guardar(); pintarFlota();
  const d = $("#flota").lastChild.querySelector("details"); d.open = true; d.querySelector("input").focus();
};
$("#flota-inicial").onclick = () => {
  if (!confirm("Se pierden tus cambios en la lista de unidades. ¿Restaurarla?")) return;
  flota = structuredClone(inicial); guardar(); pintarFlota(); llegadas();
};

async function llegadas() {
  const z = zonaPlan(), turno = ++turnoLlegada;
  if (!z || !$("#plan").open) return;
  await listas;
  planError();
  try {
    const lista = flota.filter(u => u.operativa);
    const r = await pedir("llegadas", { zona: z, unidades: lista.map(medio) });
    if (turno !== turnoLlegada) return;
    lista.forEach((u, i) => { u.eta = r[i] && r[i].horas; });
    flota.sort((a, b) => (a.operativa ? a.eta ?? 1e6 : 1e7) - (b.operativa ? b.eta ?? 1e6 : 1e7));
    // Propuesta: la aérea y las dos de superficie que antes llegan. En cuanto se toca, manda la persona.
    if (!flota.some(u => u.tocada)) {
      const aerea = u => ["helicoptero", "avion"].includes(u.tipo), van = flota.filter(u => u.operativa && u.eta != null);
      const si = new Set([...van.filter(aerea).slice(0, 1), ...van.filter(u => !aerea(u)).slice(0, 2)]);
      flota.forEach(u => { u.va = si.has(u); });
    }
    pintarFlota();
  } catch (x) { if (turno === turnoLlegada) planError(x.message); }
}
$("#plan").addEventListener("toggle", e => { if (e.target === $("#plan")) llegadas(); });
$("#plan-zona").addEventListener("change", () => { quitarPlan(); llegadas(); });

/* ---------- Despliegue ---------- */
function planNuevoCaso() {
  const fin = resultado.horizontes.at(-1).instante, ahora = new Date().toISOString();
  $("#plan-aviso").value = (ahora < fin && ahora > resultado.caso.inicio ? ahora : resultado.caso.inicio).slice(0, 16);
  quitarPlan();
}
function planHorizonte() {
  const s = $("#plan-zona"), antes = s.selectedOptions[0]?.text;
  s.replaceChildren(...resultado.horizontes[elegido].zonas.map((z, i) => new Option(z.nombre, i, false, z.nombre === antes)));
  if (plan && plan.horizonte !== elegido) quitarPlan();
  llegadas();
}
function quitarPlan() {
  plan = null; parar(); capaPlan.clearLayers(); capaMovil.clearLayers();
  $("#reloj").hidden = true; $("#plan-resultado").replaceChildren(); mapa.invalidateSize();
}
const numeroDe = (id, nombre) => {
  const t = $(id).value.trim().replace(",", "."); if (!t) return null;
  if (!(+t > 0)) throw Error(`${nombre}: tiene que ser un número mayor que cero`);
  return +t;
};
$("#desplegar").onclick = async () => {
  const b = $("#desplegar"), h = resultado.horizontes[elegido], z = zonaPlan(), deEste = elegido;
  planError(); quitarPlan(); b.disabled = true;
  try {
    if (!$("#plan-aviso").value) throw Error("Falta la hora de movilización");
    const van = flota.filter(u => u.va && u.operativa);
    if (!van.length) throw Error("Marca al menos una unidad");
    const visibilidad = numeroDe("#plan-visibilidad", "Visibilidad");
    const d = await pedir("desplegar", { zona: z, unidades: van.map(medio), instante: h.instante, aviso: $("#plan-aviso").value + "Z", viento_kt: h.viento[1],
      objetos: resultado.objetos, relieve: h.relieve, cobertura: numeroDe("#plan-cobertura", "Cobertura") ?? 1, fatiga: +$("#plan-fatiga").value, caso: resultado.caso });
    if (deEste !== elegido) return;
    plan = { ...d, horizonte: elegido, zona: z, visibilidad };
    plan.van = d.unidades.filter(u => !u.error);
    pintarPlan();
  } catch (x) { planError(x.message); } finally { b.disabled = false; }
};

function pintarPlan() {
  const caja = $("#plan-resultado"), p = (t, c) => nodo("p", t, c);
  caja.replaceChildren(...plan.unidades.map(u => {
    const s = nodo("section", null, "salida"); s.append(nodo("h4", u.nombre));
    if (u.error) { s.append(p("⚠ " + u.error[0].toUpperCase() + u.error.slice(1), "ojo")); return s; }
    const t = nodo("table"), cab = nodo("tr"), fila = nodo("tr");
    for (const [n, v] of [["POC", u.poc], ["POD", u.pod], ["POS", u.pos]]) { cab.append(nodo("th", n)); fila.append(nodo("td", `${cifra(v * 100, 1)} %`)); }
    t.append(cab, fila);
    const [, alto, az] = u.sol[1];
    s.append(p(`Sale ${hora(u.salida)} · entra ${hora(u.entrada)}`), p(`Deja la zona ${hora(u.fin)} · base ${hora(u.regreso)} UTC`), t,
      p(`Empieza en ${u.comienzo}`),
      p(`Tramos cada ${cifra(u.separacion, u.separacion < 0.1 ? 3 : 2)} mn · ${cifra(u.traza_mn)} mn de búsqueda · ${cifra(u.area, 1)} mn²`),
      p(`Barrido ${cifra(u.barrido, u.barrido < 0.1 ? 3 : 2)} mn · cobertura ${cifra(u.cobertura, 1)} · esfuerzo ${cifra(u.esfuerzo, 1)} mn²`),
      p(alto > 0 ? `Sol a media búsqueda: ${cifra(alto)}° de altura, al ${String(Math.round(az) % 360).padStart(3, "0")}°` : "Sol bajo el horizonte a media búsqueda"),
      ...u.avisos.map(a => p("⚠ " + a, "ojo")));
    return s;
  }));
  const total = nodo("section", null, "salida");
  total.append(nodo("h4", "En conjunto"), p(`Cubren ${cifra(plan.area, 1)} de ${cifra(plan.zona_area)} mn² · POC ${cifra(plan.poc * 100, 1)} % · POS ${cifra(plan.pos * 100, 1)} %`));
  if (plan.queda != null) total.append(p(`Si no aparece, en la zona queda un ${cifra(plan.queda * 100, 1)} % de probabilidad.`));
  if (plan.srutxt) {
    const a = nodo("button", "Bajar SRUtxt"); a.type = "button";
    a.onclick = () => {
      // SARMAP escribe en Latin-1, no en UTF-8.
      const bytes = Uint8Array.from(plan.srutxt, c => c.charCodeAt(0) < 256 ? c.charCodeAt(0) : 63), url = URL.createObjectURL(new Blob([bytes], { type: "text/plain" }));
      const e = nodo("a"); e.href = url; e.download = "SRUreport.txt"; e.click(); setTimeout(() => URL.revokeObjectURL(url), 1000);
    };
    total.append(a);
  }
  caja.append(total);
  if (!plan.van.length) return;
  if (en3d) ver3d(false);
  for (const u of plan.van) {
    for (const x of u.traza) x[0] = Date.parse(x[0]);
    for (const x of u.sol) x[0] = Date.parse(x[0]);
    u.t0 = Date.parse(u.entrada); u.t1 = Date.parse(u.fin);
  }
  plan.t0 = Math.min(...plan.van.map(u => u.traza[0][0])); plan.t1 = Math.max(...plan.van.map(u => u.traza.at(-1)[0]));
  $("#reloj").hidden = false; $("#tiempo").value = 0;
  mapa.invalidateSize();
  fijo(); mover();
  mapa.fitBounds(L.latLngBounds(plan.van.flatMap(u => [...u.vertices, ...plan.zona.vertices])), { padding: [24, 24], animate: false });
}

/* ---------- Simulación ---------- */
function fijo() {
  capaPlan.clearLayers();
  L.polygon(plan.zona.vertices, { color: "#b01226", weight: 2, dashArray: "8 6", fillColor: "#d6283b", fillOpacity: 0.3, interactive: false }).addTo(capaPlan);
  for (const u of plan.van) {
    L.polyline(u.ruta, { color: "#16222b", weight: 2, dashArray: "2 6", interactive: false }).addTo(capaPlan);
    L.polygon(u.vertices, { color: "#16222b", weight: 2, fill: false }).bindTooltip(u.nombre, { sticky: true }).addTo(capaPlan);
    L.polyline(u.puntos, { color: "#7a0d1b", weight: 1, dashArray: "4 4", interactive: false }).addTo(capaPlan);
  }
}
const mitad = (a, b, f) => a + (b - a) * f;
/** Puntos a rumbo y distancia en mn; vale para las pocas millas de una huella. */
const desde = ([la, lo], rumbo, mn) => [la + mn * Math.cos(rumbo) / 60, lo + mn * Math.sin(rumbo) / 60 / Math.cos(la * Math.PI / 180)];
const hacia = (a, b) => Math.atan2((b[1] - a[1]) * Math.cos(a[0] * Math.PI / 180), b[0] - a[0]);

function mover() {
  if (!plan) return;
  const t = mitad(plan.t0, plan.t1, $("#tiempo").value / 1000);
  let pos = 0, area = 0;
  capaMovil.clearLayers();
  for (const u of plan.van) {
    const tr = u.traza; let k = tr.findIndex(x => x[0] > t); if (k < 0) k = tr.length;
    const i = Math.max(k - 1, 0), a = tr[i], b = tr[Math.min(k, tr.length - 1)];
    const f = b[0] > a[0] ? Math.max(0, Math.min(1, (t - a[0]) / (b[0] - a[0]))) : 0, aqui = [mitad(a[1], b[1], f), mitad(a[2], b[2], f)];
    const verde = [];
    for (let j = 1; j < tr.length; j++) {
      if (tr[j][3] !== "busca" || tr[j - 1][3] !== "busca" || tr[j - 1][0] >= t) continue;
      const p = [tr[j - 1][1], tr[j - 1][2]], q = tr[j][0] <= t ? [tr[j][1], tr[j][2]] : aqui, r = hacia(p, q), w = u.barrido / 2, d = Math.PI / 2;
      verde.push([[desde(p, r - d, w), desde(q, r - d, w), desde(q, r + d, w), desde(p, r + d, w)]]);
    }
    if (verde.length) L.polygon(verde, { color: "#0c4a27", weight: 1, fillColor: "#1c8a4c", fillOpacity: 0.8, interactive: false }).addTo(capaMovil);
    const hecho = Math.max(0, Math.min(1, (t - u.t0) / (u.t1 - u.t0)));
    pos += u.pos * hecho; area += u.area * Math.min(u.cobertura, 1) * hecho;
    const rumbo = b === a ? 0 : hacia([a[1], a[2]], [b[1], b[2]]);
    if (t >= u.t0 && t <= u.t1) {
      const alcance = Math.min(u.horizonte, plan.visibilidad ?? Infinity);
      L.circle(aqui, { radius: alcance * 1852, color: "#0f4a96", weight: 1.5, dashArray: "3 5", fill: false, interactive: false }).addTo(capaMovil);
      const m = +(t > u.sol[1][0]), [s0, s1] = [u.sol[m], u.sol[m + 1]], g = Math.max(0, Math.min(1, (t - s0[0]) / (s1[0] - s0[0])));
      const alto = mitad(s0[1], s1[1], g), az = mitad(s0[2], s1[2], g) * Math.PI / 180;
      if (alto > 0 && alto < 30) {
        const arco = Array.from({ length: 13 }, (_, n) => desde(aqui, az + (n - 6) * Math.PI / 36, Math.min(alcance, 3)));
        L.polygon([aqui, ...arco], { color: "#8a6a00", weight: 1, fillColor: "#ffd23f", fillOpacity: 0.45, interactive: false }).addTo(capaMovil);
      }
    }
    const e = nodo("div", null, "medio"), forma = u.aerea ? "M0 -10L3 -2L10 3L3 3L2 9L-2 9L-3 3L-10 3L-3 -2Z" : "M0 -10L5 -2V9H-5V-2Z";
    e.innerHTML = `<svg width="28" height="28" viewBox="-14 -14 28 28"><path transform="rotate(${+(rumbo * 180 / Math.PI)})" d="${forma}" fill="#ffd23f" stroke="#16222b" stroke-width="2"/></svg>`;
    e.append(nodo("span", u.nombre));
    L.marker(aqui, { icon: L.divIcon({ html: e, className: "", iconSize: [28, 28] }), interactive: false, zIndexOffset: 1000 }).addTo(capaMovil);
  }
  $("#estado").textContent = `${hora(t)} UTC · barrido ${cifra(area / plan.zona_area * 100, 1)} % de la zona · POS acumulada ${cifra(pos * 100, 1)} %`;
}
function parar() { cancelAnimationFrame(andando); andando = null; $("#marcha").textContent = "▶"; $("#marcha").setAttribute("aria-label", "Reproducir"); }
$("#marcha").onclick = () => {
  if (andando) return parar();
  const r = $("#tiempo"); if (+r.value >= 1000) r.value = 0;
  $("#marcha").textContent = "❚❚"; $("#marcha").setAttribute("aria-label", "Pausar");
  // Todo el despliegue en 40 s.
  let antes = performance.now(), v = +r.value;
  const paso = ahora => {
    if (ahora - antes > 40) { v += (ahora - antes) / 40; antes = ahora; r.value = v; mover(); }
    if (v >= 1000) return parar();
    andando = requestAnimationFrame(paso);
  };
  r.step = "any"; andando = requestAnimationFrame(paso);
};
$("#tiempo").addEventListener("input", () => { parar(); mover(); });
