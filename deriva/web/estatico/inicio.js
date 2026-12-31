"use strict";
/* Pantalla inicial: capas del mapa, menú, casos guardados y los dos botones grandes. Carga la última: usa todo lo demás. */
const PREFERENCIAS = "garbi-capas", MIAS = "garbi-mis-capas";
const leerGuardado = (clave, otro) => { try { return JSON.parse(localStorage.getItem(clave)) ?? otro; } catch { return otro; } };
const avisoCapas = t => { $("#capas-error").textContent = t || ""; $("#capas-error").hidden = !t; };

/* ---------- Capas de ahora ---------- */
const DEL_MAR = {
  viento: { texto: "Viento", fuentes: ["arome", "arpege", "ecmwf"], si: true },
  corriente: { texto: "Corriente", fuentes: ["socib", "medsea", "smoc"], si: true },
  ola: { texto: "Oleaje", fuentes: ["sapo", "mfwam"], si: false },
  radares: { texto: "Radares de corriente", fuentes: ["radar", "radar_ebro"], si: false },
  boyas: { texto: "Boyas", fuentes: ["boyas", "boyas_puertos"], si: true } };
const DEL_CASO = ["viento", "corriente"];  // con un caso calculado mandan los suyos, que son de otra hora
const encendidas = { ...Object.fromEntries(Object.entries(DEL_MAR).map(([k, c]) => [k, c.si])), marino: true, ign: true, bases: true, sar_es: false, sar_dz: false, ...leerGuardado(PREFERENCIAS, {}) };
const recordar = () => { try { localStorage.setItem(PREFERENCIAS, JSON.stringify(encendidas)); } catch { /* solo esta sesión */ } };
const PALABRA = { buena: "Al día", regular: "Con retraso", mala: "Sin datos" };

/** Una casilla con su nota debajo; devuelve lo que hace falta para cambiarla después. */
function casilla(donde, texto, puesta, alCambiar, nota = "") {
  const l = nodo("label", null, "capa"), i = nodo("input"), d = nodo("span"), s = nodo("small", nota), luz = nodo("span");
  i.type = "checkbox"; i.checked = puesta; i.onchange = () => alCambiar(i.checked);
  d.append(texto, s); l.append(i, d, luz); $(donde).append(l);
  return { fila: l, control: i, nota: t => { s.textContent = t; }, luz: l => { luz.className = "luz " + l; luz.textContent = `${LUZ[l]} ${PALABRA[l]}`; } };
}
for (const [k, c] of Object.entries(DEL_MAR)) {
  c.grupo = L.layerGroup().addTo(mapa);
  c.fila = casilla("#capas-mar", c.texto, encendidas[k], si => { if (resultado && DEL_CASO.includes(k)) return ponerVisible(k, si); encendidas[k] = si; recordar(); if (si && limpio) limpiarMapa(false); verCapa(k); });
}
const horaCorta = iso => utc(iso, { hour: "2-digit", minute: "2-digit" }) + " UTC";
const seVe = k => encendidas[k] && !limpio && !(resultado && DEL_CASO.includes(k));
async function verCapa(k) {
  const c = DEL_MAR[k];
  if (!seVe(k)) { c.grupo.clearLayers(); if (!encendidas[k]) c.fila.nota(""); return; }
  if (c.datos && Date.now() - c.leido < 6e5) return pintarCapa(k);
  if (c.bajando) return;
  c.bajando = true; if (!c.datos) c.fila.nota("Bajando…");
  try {
    const r = await fetch("api/mapa/" + k), d = await r.json().catch(() => ({}));
    if (!r.ok) throw Error(d.error || "El motor ha fallado al leerla");
    c.datos = d; c.leido = Date.now();
    c.fila.nota(k === "radares" ? d.radares.map(x => `${x.nombre.replace("Radar HF de", "").replace(/^l /, "").trim()}, ${horaCorta(x.hora)}`).join(" · ")
      : k === "boyas" ? `${d.boyas.length} boyas: pulsa una para ver qué mide` : `${d.nombre}, ${horaCorta(d.hora)}`);
  } catch (x) { c.datos = null; c.fila.nota(x instanceof SyntaxError || x instanceof TypeError ? "No se ha podido leer" : x.message); }
  c.bajando = false;
  pintarCapa(k);
}
/** Menos símbolos cuanto más lejos, y solo los que se ven. */
function aclarar(puntos) {
  const z = mapa.getZoom(), paso = z <= 7 ? 0.5 : z === 8 ? 0.375 : z === 9 ? 0.25 : 0.125, marco = mapa.getBounds().pad(0.05), en = v => Math.abs(v / paso - Math.round(v / paso)) < 1e-6;
  return puntos.filter(([la, lo]) => en(la) && en(lo) && marco.contains([la, lo]));
}
const simbolo = (grupo, la, lo, html, texto, lado = 40) => L.marker([la, lo], { icon: L.divIcon({ html, className: "", iconSize: [lado, lado] }), keyboard: false, interactive: !!texto })
  .addTo(grupo).bindTooltip(nodo("span", texto || ""));
const ESCALAR = { viento: ([, , u, v]) => [barba(Math.hypot(u, v), (aRumbo([u, v]) + 180) % 360), `Viento desde ${grados(aRumbo([u, v]) + 180)} · ${cifra(Math.hypot(u, v))} kt`],
  corriente: ([, , u, v]) => Math.hypot(u, v) >= 0.05 && [flecha(Math.hypot(u, v), aRumbo([u, v])), `Corriente hacia ${grados(aRumbo([u, v]))} · ${cifra(Math.hypot(u, v), 1)} kt`],
  ola: ([, , m]) => { const e = nodo("div", cifra(m, 1), "ola"); return [e, `Ola de ${cifra(m, 1)} m`]; } };
function pintarCapa(k) {
  const c = DEL_MAR[k]; c.grupo.clearLayers();
  if (!seVe(k) || !c.datos) return;
  if (k === "radares") for (const r of c.datos.radares) for (const [la, lo, u, v] of aclarar(r.puntos)) {
    const e = nodo("div", null, "medido"); e.innerHTML = flecha(Math.hypot(u, v), aRumbo([u, v]));
    simbolo(c.grupo, la, lo, e, `${r.nombre}, ${horaCorta(r.hora)}: hacia ${grados(aRumbo([u, v]))} · ${cifra(Math.hypot(u, v), 1)} kt`);
  } else if (k === "boyas") for (const b of c.datos.boyas) {
    const e = nodo("div", null, "ficha-boya"); e.append(nodo("b", b.nombre));
    if (b.viento) e.append(nodo("p", `Viento desde ${grados(aRumbo([b.viento.u, b.viento.v]) + 180)} · ${cifra(Math.hypot(b.viento.u, b.viento.v))} kt, ${horaCorta(b.viento.hora)}`));
    if (b.corriente) e.append(nodo("p", `Corriente hacia ${grados(aRumbo([b.corriente.u, b.corriente.v]))} · ${cifra(Math.hypot(b.corriente.u, b.corriente.v), 1)} kt, ${horaCorta(b.corriente.hora)}`));
    if (b.ola) e.append(nodo("p", `Ola de ${cifra(b.ola.altura, 1)} m, ${horaCorta(b.ola.hora)}`));
    L.circleMarker([b.lat, b.lon], { radius: 8, color: "#fff", weight: 2.5, fillColor: "#e08a00", fillOpacity: 1, bubblingMouseEvents: false }).bindTooltip(e).bindPopup(e.cloneNode(true)).addTo(c.grupo);
  } else for (const p of aclarar(c.datos.puntos)) { const s = ESCALAR[k](p); if (s) simbolo(c.grupo, p[0], p[1], ...s); }
}
mapa.on("moveend", () => { for (const k in DEL_MAR) if (k !== "boyas") pintarCapa(k); });
const refrescar = () => { for (const k in DEL_MAR) verCapa(k); };
/** Del estado de las fuentes a una luz por capa: verde si están todas, roja si no queda ninguna. */
function pintarLuces(fuentes) {
  for (const c of Object.values(DEL_MAR)) {
    const suyas = fuentes.filter(f => c.fuentes.includes(f.clave)).map(f => f.luz);
    if (suyas.length) c.fila.luz(suyas.every(x => x === "buena") ? "buena" : suyas.every(x => x === "mala") ? "mala" : "regular");
  }
}

/* ---------- Carta y bases ---------- */
const ponerCapa = (capa, k) => { encendidas[k] && (!limpio || k === "ign") ? capa.addTo(mapa) : capa.remove(); };
/* De lejos, OpenSeaMap manda las imágenes vacías y parecería que no funciona: hasta acercarse, los faros los pone GARBÍ. */
const FARO = `<svg viewBox="0 0 9 13" width="9" height="13" aria-hidden="true"><path d="M3 5h3l1 7.500H2z" fill="#fff" stroke="#1f2a6b" stroke-width=".9" stroke-linejoin="round"/><path d="M2.700 7.200h3.600l.3 2.300H2.400z" fill="#1f2a6b"/><path d="M3.100 2.600h2.800V5H3.100z" fill="#f5b800" stroke="#1f2a6b" stroke-width=".8"/><path d="M2.500 2.600L4.500.6l2 2z" fill="#1f2a6b"/></svg>`;
const CERCA = 12, capaFaros = L.layerGroup();
let llegan = 0, fallan = 0, losFaros = [];
const lienzoCarta = document.createElement("canvas").getContext("2d", { willReadFrequently: true }); lienzoCarta.canvas.width = lienzoCarta.canvas.height = 256;
/** Si la imagen trae algo pintado; las de donde no hay nada marcado llegan transparentes. */
function conDibujo(img) {
  try { lienzoCarta.clearRect(0, 0, 256, 256); lienzoCarta.drawImage(img, 0, 0, 256, 256); return lienzoCarta.getImageData(0, 0, 256, 256).data.some((v, i) => i % 4 === 3 && v); } catch { return true; }
}
/** Si alguna de las que se ven ahora trae algo. */
function hayMarcas() {
  const m = mapa.getContainer().getBoundingClientRect();
  return Object.values(marino._tiles).some(({ el, current }) => { if (!current || !el.conDibujo) return false; const r = el.getBoundingClientRect(); return r.right > m.left && r.left < m.right && r.bottom > m.top && r.top < m.bottom; });
}
fetch("api/faros").then(r => r.json()).then(d => { losFaros = d; pintarFaros(); }).catch(() => { /* sin faros de lejos */ });
function pintarFaros() {
  const si = mapa.hasLayer(marino) && mapa.getZoom() < CERCA;
  si ? capaFaros.addTo(mapa) : capaFaros.remove();
  if (si && !capaFaros.getLayers().length) for (const p of losFaros)
    L.marker(p, { icon: L.divIcon({ html: FARO, className: "faro", iconSize: [9, 13], iconAnchor: [4.5, 12] }), alt: "Faro", keyboard: false, bubblingMouseEvents: true }).bindTooltip("Faro. Acerca el mapa para ver las balizas de OpenSeaMap").addTo(capaFaros);
}
function cartaDice(nota) {
  if (!encendidas.marino) return nota;
  if (limpio) return "⚠ Escondido: el mapa está limpio. Pulsa el ojo tachado del mapa para volver a verlo";
  if (fallan > llegan) return "⚠ Este ordenador no consigue bajar OpenSeaMap: la red o el navegador bloquea tiles.openseamap.org";
  return mapa.getZoom() < CERCA ? "Desde aquí, solo los faros. Acércate a la costa para ver balizas, luces y puertos" : hayMarcas() ? "Hay balizas, luces o puertos en esta vista" : "En esta vista OpenSeaMap no tiene nada marcado";
}
for (const [k, capa, texto, nota] of [["marino", marino, "OpenSeaMap", "Balizas y puertos, de referencia"], ["ign", ign, "Mapa base del IGN", ""]]) {
  const fila = casilla("#capas-carta", texto, encendidas[k], si => { encendidas[k] = si; recordar(); if (si && limpio && k !== "ign") limpiarMapa(false); ponerCapa(capa, k); avisa(); }, nota);
  const avisa = k === "marino" ? () => { fila.nota(cartaDice(nota)); pintarFaros(); } : () => {};
  if (k === "marino") {
    const b = nodo("button", "Ver las balizas de Palma"); b.type = "button";
    b.onclick = () => { if (!fila.control.checked || limpio) { fila.control.checked = true; fila.control.onchange(); } mapa.setView([39.553, 2.632], 14); };
    $("#capas-carta").append(b);
    marino.on("loading", () => { llegan = fallan = 0; }).on("tileload", e => { llegan++; e.tile.conDibujo = conDibujo(e.tile); }).on("tileerror", () => { fallan++; }).on("load", avisa).on("add remove", avisa).redraw();   // las primeras se pidieron antes de escuchar
  }
  mapa.on("zoomend moveend", avisa); ponerCapa(capa, k); avisa();
}
/* Límites SAR: vértices de los mapas del Manual SAR de Salvamento Marítimo, vol. II (2025), págs. 376 a 449. Son líneas y no áreas:
   el mapa no las cierra por tierra. Las dos comparten la frontera; la argelina va a trazos para que se vean ambas. */
const FRONTERA = [[39, 4 + 40 / 60], [38 + 20 / 60, 3.75], [36.25, -1.5], [35 + 50 / 60, -2.1]];
const LIMITES_SAR = {
  sar_es: { texto: "Zona SAR de España", nota: "Mediterráneo y golfo de Cádiz, según el Manual SAR", rotulo: "SAR ESPAÑA", color: "#b3261e", donde: [[38.62, 3.55], [36.5, -2.6]],
    linea: [[42.437, 3.177], [42, 4 + 40 / 60], ...FRONTERA, [35 + 50 / 60, -7.383], [35.967, -7.383], [37.17, -7.425]] },
  sar_dz: { texto: "Zona SAR de Argelia", nota: "La que dibuja el Manual SAR; sin contrastar con fuente argelina", rotulo: "SAR ARGELIA", color: "#1b6e3c", trazos: "7 7", donde: [[37.75, 3.55], [36.35, 0.1]],
    linea: [[35.1, -2.21], ...[...FRONTERA].reverse(), [39, 8], [36.95, 8.64]] } };
for (const [k, z] of Object.entries(LIMITES_SAR)) {
  const capa = L.layerGroup([L.polyline(z.linea, { color: z.color, weight: 1.6, opacity: 0.9, dashArray: z.trazos, interactive: false }),
    ...z.donde.map(p => { const e = nodo("span", z.rotulo, "limite"); e.style.color = z.color; return L.marker(p, { icon: L.divIcon({ html: e, className: "", iconSize: [110, 16] }), interactive: false, keyboard: false, zIndexOffset: 1200 }); })]);
  casilla("#capas-carta", z.texto, encendidas[k], si => { encendidas[k] = si; recordar(); ponerCapa(capa, k); }, z.nota);
  ponerCapa(capa, k);
}
const capaBases = L.layerGroup(), sitios = {};
/** Con el caso delante, el mapa solo: ni viento, ni corriente, ni balizas, ni bases. Las casillas se quedan como estaban. */
function limpiarMapa(si) {
  limpio = si; $("#limpio").setAttribute("aria-pressed", si); $("#limpio").title = si ? "Volver a poner los símbolos" : "Limpiar el mapa"; $("#limpio").setAttribute("aria-label", $("#limpio").title);
  for (const k in DEL_MAR) verCapa(k);
  for (const [k, c] of Object.entries(QUITABLES)) ponerCapa(c, k);
  if (resultado) { dibujar(resultado.horizontes[elegido]); if (plan) mover(); }
}
const QUITABLES = { marino, bases: capaBases };
$("#limpio").onclick = () => limpiarMapa(!limpio);
casilla("#capas-medios", "Bases de las unidades", encendidas.bases, si => { encendidas.bases = si; recordar(); if (si && limpio) limpiarMapa(false); ponerCapa(capaBases, "bases"); }, "Pulsa un icono para ver qué unidad es");
ponerCapa(capaBases, "bases");
let turnoBases = 0;
listas.then(() => pintarBases());
async function pintarBases() {
  const turno = ++turnoBases, lista = flota.filter(u => u.operativa);
  await Promise.all(lista.map(async u => {
    if (u.posicion in sitios) return;
    const r = await fetch("api/posicion?texto=" + encodeURIComponent(u.posicion)).catch(() => null);
    if (r) sitios[u.posicion] = r.ok ? await r.json() : null;
  }));
  if (turno !== turnoBases) return;
  juntarBases();
}
/** Las que se pisarían en el mapa van juntas, cada una con su icono. */
function juntarBases() {
  capaBases.clearLayers();
  const juntas = [];
  for (const u of flota.filter(u => u.operativa && sitios[u.posicion])) {
    const p = sitios[u.posicion], q = mapa.project([p.lat, p.lon]), otra = juntas.find(j => Math.abs(j.q.x - q.x) < 20 * (j.us.length + 1) && Math.abs(j.q.y - q.y) < 28);
    otra ? otra.us.push(u) : juntas.push({ p, q, us: [u] });
  }
  for (const { p, us } of juntas) {
    const e = nodo("div", null, "ficha-boya"); e.append(...us.map(u => nodo("p", u.nombre)));
    const caja = nodo("div", null, "base"), ancho = 40 * us.length; caja.append(...us.map(u => iconoUnidad(u.tipo)));
    L.marker([p.lat, p.lon], { icon: L.divIcon({ html: caja, className: "", iconSize: [ancho, 28] }), alt: us.map(u => u.nombre).join(", "), zIndexOffset: 1000, bubblingMouseEvents: false })
      .bindTooltip(e).bindPopup(e.cloneNode(true)).addTo(capaBases);
  }
}
mapa.on("zoomend", juntarBases);

/* ---------- Mis capas ---------- */
const COLORES = ["#a3195b", "#0b6e4f", "#5b3cc4", "#8a5a00", "#006a8e"];
let mias = [];
function pintarMia(c) {
  c.grupo?.remove();
  if (c.si) c.grupo = L.geoJSON(c.geojson, { style: { color: c.color, weight: 2.5, fillOpacity: 0.12 },
    pointToLayer: (_, p) => L.circleMarker(p, { radius: 6, color: "#fff", weight: 2, fillColor: c.color, fillOpacity: 1 }),
    onEachFeature: (f, l) => l.bindTooltip(nodo("span", f.properties?.nombre || c.nombre), { sticky: true }) }).addTo(mapa);
}
function pintarMias() {
  $("#capas-mias").replaceChildren();
  for (const c of mias) {
    const f = casilla("#capas-mias", c.nombre, c.si, si => { c.si = si; pintarMia(c); guardarMias(); }), q = nodo("button", "Quitar"), m = nodo("i", null, "color");
    m.style.background = c.color; q.type = "button"; q.setAttribute("aria-label", "Quitar " + c.nombre);
    q.onclick = e => { e.preventDefault(); c.grupo?.remove(); mias = mias.filter(x => x !== c); pintarMias(); guardarMias(); };
    f.fila.lastChild.replaceWith(q); f.fila.insertBefore(m, f.fila.children[1]);
  }
  if (!mias.length) $("#capas-mias").append(nodo("small", "Ninguna todavía"));
}
const desnuda = ({ nombre, geojson, si, color }) => ({ nombre, geojson, si, color });
function guardarMias() {
  try { localStorage.setItem(MIAS, JSON.stringify(mias.map(desnuda))); return true; }
  catch { localStorage.removeItem(MIAS); return false; }
}
function anadirMias(capas) {
  for (const c of capas) mias.push({ si: true, ...c, color: COLORES[mias.length % COLORES.length] });
  for (const c of mias) pintarMia(c);
  pintarMias();
}
const enBase64 = f => new Promise((si, no) => { const l = new FileReader(); l.onload = () => si(l.result.split(",")[1] ?? ""); l.onerror = () => no(Error(`${f.name}: no se puede leer`)); l.readAsDataURL(f); });
async function importar(ficheros) {
  verPanel("capas"); avisoCapas("Leyendo…");
  try {
    if (ficheros.reduce((s, f) => s + f.size, 0) > 6e7) throw Error("Demasiado grande: prueba con menos capas a la vez");
    const d = await pedir("importar", { archivos: await Promise.all(ficheros.map(async f => ({ nombre: f.name, datos: await enBase64(f) }))) });
    const antes = mias.length; anadirMias(d.capas);
    const cabe = guardarMias(), marco = L.featureGroup(mias.slice(antes).map(c => c.grupo)).getBounds();
    if (marco.isValid()) mapa.fitBounds(marco, { paddingTopLeft: [30, 30], paddingBottomRight: [30, modo ? 30 : 170], maxZoom: 13 });
    avisoCapas([...d.avisos, ...(cabe ? [] : ["Las capas son muy grandes para recordarlas: se irán al cerrar"])].join(". "));
  } catch (x) { avisoCapas(x.message); }
}
$("#fichero-capa").onchange = e => { const f = [...e.target.files]; e.target.value = ""; if (f.length) importar(f); };
// También se pueden soltar encima del mapa.
$("#vista").addEventListener("dragover", e => e.preventDefault());
$("#vista").addEventListener("drop", e => {
  e.preventDefault(); const f = [...e.dataTransfer.files]; if (!f.length) return;
  f.length === 1 && /\.garbi$/i.test(f[0].name) ? abrir(f[0]) : importar(f);
});

/* ---------- Paneles ---------- */
let informesAbiertos = false, derechaCerrada = false;
function verPanel(cual) {
  $("#panel-capas").hidden = cual !== "capas"; $("#panel-unidades").hidden = cual !== "unidades"; form.hidden = cual !== "caso";
  // La lista de unidades es una sola: va donde se mira.
  (cual === "unidades" ? $("#panel-unidades") : $("#hueco-flota")).append($("#flota-caja"));
  for (const b of document.querySelectorAll("nav [data-panel]")) b.setAttribute("aria-pressed", b.dataset.panel === cual);
  $("#volver-caso").hidden = !modo;
  acomodar();
}
function acomodar() {
  document.body.classList.toggle("en-inicio", !modo);
  document.body.classList.toggle("sin-derecha", derechaCerrada || !(modo || informesAbiertos));
  const d = $("#derecha-boton"); d.hidden = !(modo || informesAbiertos); d.textContent = derechaCerrada ? "‹" : "›"; d.title = derechaCerrada ? "Mostrar el panel" : "Esconder el panel"; d.setAttribute("aria-label", d.title); d.setAttribute("aria-expanded", !derechaCerrada);
  document.body.dataset.modo = modo ?? "";
  $("#arranque").hidden = !!modo; $("#menu-ajustes").hidden = !modo; $("#modo").hidden = !modo;
  $("#modo").textContent = $("#modo-nota").textContent = modo === "emergencia" ? "EMERGENCIA" : modo ? "SIMULACIÓN" : "";
  $("nav [data-menu=informes]").setAttribute("aria-pressed", informesAbiertos);
  mapa.invalidateSize(); menusCaso();
}
/** Lo que necesita un caso calculado o un despliegue no se puede pulsar hasta que lo hay. */
function menusCaso() {
  for (const b of document.querySelectorAll("[data-pide]")) b.disabled = b.dataset.pide === "plan" ? !plan?.srutxt : b.dataset.pide === "unidades" ? !plan?.van.length : !resultado;
}
/** Las dos listas de casillas, la de Capas y la del caso, dicen lo mismo. */
function casillasCaso() {
  for (const k of DEL_CASO) DEL_MAR[k].fila.control.checked = resultado ? visibles.has(k) : encendidas[k];
  for (const i of document.querySelectorAll("#capas [data-capa]")) i.checked = visibles.has(i.dataset.capa);
}
function hayResultado() {
  for (const k of DEL_CASO) DEL_MAR[k].grupo.clearLayers();
  casillasCaso(); $("#limpio").hidden = false;
  $("#capas-mar-nota").hidden = false; menusCaso();
}

/* ---------- Casos ---------- */
function limpiar() {
  numeroCaso++; version++; turnoSugerir++; $("#unidades-sugeridas").hidden = true; turnoPosicion++; turnoLlegada++; turnoAis++; abiertoAis = null; derechaCerrada = false;
  parar(); plan = null; deriva = null; resultado = null; elegido = 0; guardado = true;
  for (const c of [capa, capaFlujo, capaDeriva, capaCentro, capaDatums, capaCurvas, capaPlan, capaMovil, capaPropuesta, capaAis]) c.clearLayers();
  capaDeriva.activa = false; imagen = null; marca?.remove(); marca = null;
  form.reset(); elige("ia"); for (const m of form.querySelectorAll(".consejo")) m.remove();
  ponerHora(0); error(); $("#posicion-nota").textContent = "Escríbela o pulsa en el mapa."; $("#posicion-nota").className = "";
  ponerObjetos(["persona"]);
  // Ni la ola, ni la visibilidad, ni las unidades marcadas de otro caso pueden colarse en este.
  for (const id of ["#plan-ola", "#plan-visibilidad", "#plan-cobertura", "#plan-aviso"]) $(id).value = "";
  $("#plan-fatiga").value = "1"; $("#plan").open = false; abiertos.clear(); planError();
  for (const u of flota) { u.va = false; delete u.tocada; delete u.eta; } pintarFlota();
  $("#plan-resultado").replaceChildren(); $("#pestanas").replaceChildren();
  $("#lleno").hidden = $("#viejo").hidden = $("#boton3d").hidden = $("#aclarar").hidden = true; $("#vacio").hidden = false;
  ver3d(false);
  ponerTipo("punto"); casillasCaso(); $("#limpio").hidden = true; limpiarMapa(false); $("#sugerido").hidden = true;
  $("#capas-mar-nota").hidden = true; refrescar();
}
function ponerObjetos(lista) {
  for (const b of document.querySelectorAll("#objetos button")) {
    if (!(b.dataset.objeto in FRECUENTES)) b.remove(); else b.setAttribute("aria-pressed", lista.includes(b.dataset.objeto));
  }
  for (const o of lista) if (!(o in FRECUENTES)) boton(o, [...$("#otro").options].find(x => x.value === o)?.text ?? o, true);
}
const seguro = () => guardado || !resultado || confirm("El caso que tienes en pantalla no está guardado. ¿Dejarlo?");
$("#arranque").addEventListener("click", e => {
  const b = e.target.closest("[data-modo]"); if (!b) return;
  limpiar(); modo = b.dataset.modo; accion.simulacion = modo !== "emergencia";
  verPanel("caso"); form.posicion.focus();
});
$("#volver-caso").onclick = () => verPanel("caso");
/** Con los datos y el resultado: al abrirlo sale lo que se vio, aunque la previsión ya sea otra. */
function guardarCaso() {
  const campos = Object.fromEntries([...form.elements].filter(c => c.name).map(c => [c.name, c.value]));
  bajarFichero([JSON.stringify({ garbi: 1, guardado: new Date().toISOString(), modo, campos, objetos: [...document.querySelectorAll('#objetos [aria-pressed="true"]')].map(b => b.dataset.objeto),
    combinar: $("#fuentes").value, elige: form.dataset.elige, viejo: !$("#viejo").hidden, elegido, resultado, plan: plan?.crudo ?? null, accion, capas: mias.map(desnuda) })],
  "application/json", `GARBI_${modo}_${resultado.caso.inicio.slice(0, 16).replace(/[:]/g, "")}.garbi`);
  guardado = true;
}
async function abrir(f) {
  if (!seguro()) return;
  let d, otro;
  try {
    d = JSON.parse(await f.text()); otro = d.plan && JSON.parse(d.plan);
    if (d.garbi !== 1 || !["emergencia", "simulacion"].includes(d.modo) || !d.resultado.horizontes.length || !d.campos || !Array.isArray(d.objetos)) throw 0;
  } catch { return alert("Este fichero no es un caso de GARBÍ o está estropeado."); }
  try {
    limpiar(); modo = d.modo;
    for (const [k, v] of Object.entries(d.campos)) if (form.elements[k]) form.elements[k].value = v;
    ponerObjetos(d.objetos); $("#fuentes").value = d.combinar; elige(d.elige ?? "manual"); notaHora(); ponerTipo(form.tipo_caso.value || "punto");
    if (d.capas?.length) { for (const c of mias) c.grupo?.remove(); mias = []; anadirMias(d.capas); }
    verPanel("caso");
    resultado = d.resultado; elegido = otro ? otro.horizonte : Math.min(d.elegido, resultado.horizontes.length - 1);
    planNuevoCaso(); Object.assign(accion, d.accion);
    mostrar(true); $("#viejo").hidden = !d.viejo;
    if (otro) {
      plan = otro; plan.crudo = d.plan; plan.van = plan.unidades.filter(u => !u.error);
      const zona = [...$("#plan-zona").options].find(o => o.text === (plan.zona.base ?? plan.zona.nombre)); if (zona) $("#plan-zona").value = zona.value;
      $("#plan-aviso").value = plan.aviso.slice(0, 16); $("#plan").open = true; pintarPlan(); $("#unidades-sugeridas").hidden = true;
    } else sugerirUnidades();
    guardado = true;
  } catch { modo = null; limpiar(); verPanel("capas"); alert("No se ha podido abrir el caso: el fichero está incompleto."); }
}
$("#fichero-caso").onchange = e => { const f = e.target.files[0]; e.target.value = ""; if (f) abrir(f); };
addEventListener("beforeunload", e => { if (resultado && !guardado) e.preventDefault(); });

/** En papel no hay clics: se imprime todo abierto y luego se deja como estaba. */
let cerrados = [];
addEventListener("beforeprint", () => { cerrados = [...document.querySelectorAll("#lleno details:not([open])")]; for (const d of cerrados) d.open = true; });
addEventListener("afterprint", () => { for (const d of cerrados) d.open = false; });

/* ---------- Alejarse y acercarse ---------- */
const VISTAS = { general: () => mapa.flyTo([39.4, 2.6], 8, { duration: 1.2 }),
  zona: () => volar([...(resultado.hasta ? [resultado.hasta] : []), resultado.lkp, ...resultado.horizontes[elegido].zonas.flatMap(z => z.vertices)]),
  unidades: () => volar(plan.van.flatMap(u => u.vertices)) };
const volar = puntos => mapa.flyToBounds(L.latLngBounds(puntos), { padding: [30, 30], maxZoom: 15, duration: 1.2 });
$("#vistas").addEventListener("click", e => VISTAS[e.target.dataset.vista]?.());
$("#zoom3d").addEventListener("click", e => { if (e.target.dataset.por) monte.acercar(+e.target.dataset.por); });

/* ---------- Menú ---------- */
const MENU = {
  nuevo() { if (!seguro()) return; modo = null; limpiar(); informesAbiertos = false; verPanel("capas"); },
  abrir: () => $("#fichero-caso").click(), guardar: guardarCaso, importar: () => $("#fichero-capa").click(),
  gpx: () => bajarGpx(), sru: () => bajarSru(), imprimir: () => print(),
  // El mismo botón abre y cierra. Con zonas en pantalla, al cerrar se queda la columna, que es suya.
  informes() {
    informesAbiertos = !informesAbiertos; derechaCerrada = !informesAbiertos && !resultado; $("#diario").open = informesAbiertos; acomodar();
    informesAbiertos ? $("#diario").scrollIntoView({ block: "start" }) : $("#resultado").scrollTo(0, 0);
  },
  ajustes() { verPanel("caso"); elige("manual"); const d = $("#parametros"); d.open = true; d.scrollIntoView({ block: "start" }); } };
// Si se pliega o se abre pulsando su título, el botón de arriba lo sabe.
$("#diario").addEventListener("toggle", () => { if (informesAbiertos !== $("#diario").open) { informesAbiertos = $("#diario").open; acomodar(); } });
$("#derecha-boton").onclick = () => { derechaCerrada = !derechaCerrada; acomodar(); };
document.addEventListener("click", e => {
  const m = e.target.closest("[data-menu]"), p = e.target.closest("[data-panel]"), a = $(".menu");
  if (m || !e.target.closest(".menu")) a.open = false;
  if (m) MENU[m.dataset.menu]();
  if (p) verPanel(p.dataset.panel);
});
addEventListener("keydown", e => { if (e.key === "Escape") $(".menu").open = false; });

const reloj = () => {
  const t = new Date(), h = z => t.toLocaleTimeString("es-ES", { timeZone: z, hour: "2-digit", minute: "2-digit" });
  $("#ahora").replaceChildren(nodo("b", h("UTC") + " UTC"), ` · ${h("Europe/Madrid")} local`);
};
reloj(); setInterval(reloj, 5000);
{ const g = leerGuardado(MIAS, []); anadirMias(Array.isArray(g) ? g : []); }
verPanel("capas"); refrescar(); setInterval(refrescar, 15 * 60 * 1000);
pintarEstado(); setInterval(pintarEstado, 15 * 60 * 1000);
