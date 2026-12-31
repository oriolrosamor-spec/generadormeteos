"use strict";
/* Herramientas de carta: distancia y demora, marcación, track, área y círculo. Las líneas rectas del mapa son loxodrómicas, y así se miden.
   Cada dibujo se enciende y se apaga en Capas, y se guarda con el caso. */
const AZUL = "#0b57d0", UTILES = {
  distancia: { texto: "Distancia y demora", ayuda: "Toca el punto de salida y el de llegada. La demora es verdadera.", hasta: 2 },
  marcacion: { texto: "Marcación", ayuda: "Escribe el rumbo del barco. Toca el barco y luego lo que marca.", hasta: 2, campo: "rumbo" },
  track: { texto: "Track", ayuda: "Toca cada punto de la derrota. Doble toque o Terminar para acabar.", campo: "nudos" },
  area: { texto: "Área", ayuda: "Toca las esquinas. Doble toque o Terminar para cerrarla." },
  circulo: { texto: "Círculo", ayuda: "Toca el centro y luego el borde. Con el radio escrito, basta el centro.", hasta: 2, campo: "radio" } };
let herramienta = null, puntos = [], dibujos = [];
const capaDibujos = L.layerGroup().addTo(mapa), capaBorrador = L.layerGroup().addTo(mapa), RAD = Math.PI / 180;

const isometrica = la => Math.log(Math.tan(Math.PI / 4 + la * RAD / 2));
/** [millas, demora verdadera] a rumbo fijo de un punto a otro. */
function loxodromica([la, lo], [la2, lo2]) {
  const dla = la2 - la, dlo = ((lo2 - lo + 540) % 360) - 180, dy = isometrica(la2) - isometrica(la), rumbo = Math.atan2(dlo * RAD, dy);
  const q = Math.abs(dy) > 1e-9 ? dla * RAD / dy : Math.cos(la * RAD);
  return [60 * Math.hypot(dla, q * dlo), (rumbo / RAD + 360) % 360];
}
/** [mn², perímetro en mn] de un polígono. */
function superficie(p) {
  let a = 0, borde = 0;
  p.forEach(([la, lo], i) => { const [la2, lo2] = p[(i + 1) % p.length]; a += (lo2 - lo) * RAD * (2 + Math.sin(la * RAD) + Math.sin(la2 * RAD)); borde += loxodromica([la, lo], [la2, lo2])[0]; });
  return [Math.abs(a) / 2 * (60 / RAD) ** 2, borde];
}
const tresCifras = g => `${String(Math.round(g) % 360).padStart(3, "0")}°`, millas = m => `${cifra(m, m < 10 ? 2 : 1)} mn`;
const horasMin = h => { const m = Math.round(h * 60); return m < 60 ? `${m} min` : `${Math.floor(m / 60)} h ${String(m % 60).padStart(2, "0")} min`; };
function marcacionDe(demora, rumbo) {
  const m = Math.round(((demora - rumbo) % 360 + 360) % 360) % 360;
  return m === 0 ? "marcación por la proa" : m === 180 ? "marcación por la popa" : `marcación ${m < 180 ? m : 360 - m}° ${m < 180 ? "Er" : "Br"}`;
}

/** Lo que se dibuja y se dice de cada uno: {lineas, circulo, rotulos: [[punto, texto]], resumen}. */
function describir({ tipo, puntos: p, rumbo, nudos, radio }) {
  const medio = (a, b) => [(a[0] + b[0]) / 2, (a[1] + b[1]) / 2];
  if (tipo === "circulo") {
    const r = radio ?? (p[1] ? loxodromica(p[0], p[1])[0] : 0), t = `Radio ${millas(r)}`;
    return { circulo: r, rotulos: r ? [[p[0], t]] : [], resumen: `${t} · ${cifra(Math.PI * r * r, 1)} mn²` };
  }
  if (tipo === "area") {
    if (p.length < 3) return { rotulos: [], resumen: "" };
    const [a, borde] = superficie(p), t = `${cifra(a, a < 100 ? 1 : 0)} mn²`;
    return { rotulos: [[L.latLngBounds(p).getCenter(), t]], resumen: `${t} · contorno ${millas(borde)}` };
  }
  const tramos = p.slice(1).map((b, i) => [...loxodromica(p[i], b), medio(p[i], b)]), total = tramos.reduce((s, [d]) => s + d, 0);
  if (!tramos.length) return { rotulos: [], resumen: "" };
  if (tipo === "track") {
    const t = `Total ${millas(total)}` + (nudos ? ` · ${horasMin(total / nudos)} a ${cifra(nudos, nudos % 1 ? 1 : 0)} kt` : "");
    return { rotulos: [...tramos.map(([d, r, m]) => [m, `${tresCifras(r)} · ${millas(d)}`]), ...(tramos.length > 1 || nudos ? [[p.at(-1), t]] : [])], resumen: t };
  }
  const [d, r, m] = tramos[0], t = `${tipo === "marcacion" && rumbo != null ? marcacionDe(r, rumbo) + " · " : ""}demora ${tresCifras(r)} · ${millas(d)}`;
  return { rotulos: [[m, t]], resumen: t };
}
function trazar(d, capa) {
  const q = describir(d), linea = d.tipo === "area" ? L.polygon : L.polyline, nada = { interactive: false };
  if (q.circulo) { const c = [d.puntos[0], { ...nada, radius: q.circulo * 1852 }]; L.circle(c[0], { ...c[1], color: "#fff", weight: 5, opacity: .8, fill: false }).addTo(capa); L.circle(c[0], { ...c[1], color: AZUL, weight: 2.5, fillOpacity: .06 }).addTo(capa); }
  else if (d.puntos.length > 1 && d.tipo !== "circulo") { linea(d.puntos, { ...nada, color: "#fff", weight: 5, opacity: .8, fill: false }).addTo(capa); linea(d.puntos, { ...nada, color: AZUL, weight: 2.5, fill: d.tipo === "area", fillOpacity: .1 }).addTo(capa); }
  for (const p of d.tipo === "circulo" ? d.puntos.slice(0, 1) : d.puntos) L.circleMarker(p, { ...nada, radius: 4, color: "#fff", weight: 1.5, fillColor: AZUL, fillOpacity: 1 }).addTo(capa);
  for (const [p, t] of q.rotulos) L.tooltip({ permanent: true, direction: "top", offset: [0, -5], className: "lkp medida" }).setLatLng(p).setContent(nodo("span", t)).addTo(capa);
  return q;
}
function pintarDibujos() {
  capaDibujos.clearLayers(); const caja = $("#capas-dibujos"); caja.replaceChildren();
  $("#dibujos-cuantos").textContent = dibujos.length ? ` (${dibujos.length})` : "";
  if (!dibujos.length) return caja.append(nodo("small", "Ninguno todavía. Se hacen con el compás del mapa"));
  if (dibujos.length > 1) { const t = casilla("#capas-dibujos", "Todos", dibujos.every(d => d.si), si => { for (const d of dibujos) d.si = si; pintarDibujos(); }); t.control.indeterminate = !dibujos.every(d => d.si) && dibujos.some(d => d.si); }
  dibujos.forEach(d => {
    const q = d.si ? trazar(d, capaDibujos) : describir(d), f = casilla("#capas-dibujos", d.nombre, d.si, si => { d.si = si; pintarDibujos(); }, q.resumen), b = nodo("button", "Quitar");
    b.type = "button"; b.setAttribute("aria-label", "Quitar " + d.nombre); b.onclick = e => { e.preventDefault(); dibujos = dibujos.filter(x => x !== d); pintarDibujos(); };
    f.fila.lastChild.replaceWith(b);
  });
}
/** Los de un caso guardado: solo lo que se entiende. */
function ponerDibujos(lista) {
  const numero = v => typeof v === "number" && isFinite(v);
  dibujos = (Array.isArray(lista) ? lista : []).filter(d => d?.tipo in UTILES && Array.isArray(d.puntos) && d.puntos.length && d.puntos.every(p => Array.isArray(p) && p.length === 2 && p.every(numero))).map(d => ({ ...d, si: d.si !== false, nombre: String(d.nombre ?? UTILES[d.tipo].texto) }));
  pintarDibujos();
}

const valorUtil = k => { const c = $(`#util-${k}`), t = c.value.trim().replace(",", "."), v = +t; return t && isFinite(v) && v >= 0 && (k === "rumbo" ? v <= 360 : v > 0) ? v : null; };
const aMedias = p => { const c = UTILES[herramienta].campo; return { tipo: herramienta, puntos: p, ...(c && valorUtil(c) != null ? { [c]: valorUtil(c) } : {}) }; };
function aLapiz(raton) {
  capaBorrador.clearLayers(); if (!herramienta) return;
  const p = raton && puntos.length ? [...puntos, raton] : puntos, q = p.length ? trazar(aMedias(p), capaBorrador) : null;
  $("#util-lee").textContent = q?.resumen || UTILES[herramienta].ayuda;
  $("#util-deshacer").disabled = !puntos.length; $("#util-fin").hidden = !!UTILES[herramienta].hasta; $("#util-fin").disabled = puntos.length < (herramienta === "area" ? 3 : 2);
}
function usar(cual) {
  herramienta = cual; puntos = []; const c = cual && UTILES[cual].campo;
  for (const b of document.querySelectorAll("[data-util]")) b.setAttribute("aria-pressed", b.dataset.util === cual);
  for (const l of document.querySelectorAll("[data-campo-util]")) l.hidden = l.dataset.campoUtil !== c;
  $("#util-lee").textContent = cual ? "" : "Elige qué quieres medir."; $("#util-orden").hidden = !cual;
  $("#mapa").classList.toggle("midiendo", !!cual); cual ? mapa.doubleClickZoom.disable() : mapa.doubleClickZoom.enable();
  aLapiz();
}
function terminar() {
  if (!herramienta) return;
  const d = aMedias(puntos), falta = herramienta === "area" ? 3 : herramienta === "circulo" && d.radio ? 1 : 2;
  if (puntos.length < falta) return;
  if (herramienta === "marcacion" && d.rumbo == null) { puntos.pop(); aLapiz(); $("#util-lee").textContent = "Falta el rumbo del barco, de 0 a 360."; return $("#util-rumbo").focus(); }
  const n = dibujos.filter(x => x.tipo === herramienta).length + 1;
  dibujos.push({ ...d, si: true, nombre: `${UTILES[herramienta].texto} ${n}` }); puntos = []; pintarDibujos(); aLapiz();
  $("#util-lee").textContent = describir(dibujos.at(-1)).resumen; if (resultado) guardado = false;
}
function abrirUtiles(si) { $("#utiles").hidden = !si; $("#compas").setAttribute("aria-pressed", si); if (!si) usar(null); }
/** El toque es de la herramienta, no de la posición del caso. */
function tocarUtil(e) {
  const { lat, lng } = e.latlng.wrap(), u = UTILES[herramienta], otro = puntos.at(-1);
  if (otro && mapa.latLngToContainerPoint(otro).distanceTo(mapa.latLngToContainerPoint([lat, lng])) < 4) return;     // el segundo de un doble toque
  puntos.push([lat, lng]);
  if (puntos.length === u.hasta || (herramienta === "circulo" && valorUtil("radio"))) terminar(); else aLapiz();
}
mapa.on("mousemove", e => { if (herramienta && puntos.length) { const { lat, lng } = e.latlng.wrap(); aLapiz([lat, lng]); } });
mapa.on("dblclick", () => { if (herramienta && !UTILES[herramienta].hasta) terminar(); });
for (const [k, u] of Object.entries(UTILES)) { const b = nodo("button", u.texto); b.type = "button"; b.dataset.util = k; b.onclick = () => usar(herramienta === k ? null : k); $("#util-cuales").append(b); }
$("#compas").onclick = () => abrirUtiles($("#utiles").hidden);
$("#util-fin").onclick = terminar;
$("#util-deshacer").onclick = () => { puntos.pop(); aLapiz(); };
$("#util-cerrar").onclick = () => abrirUtiles(false);
for (const c of document.querySelectorAll("#utiles input")) c.addEventListener("input", () => aLapiz());
addEventListener("keydown", e => { if (e.key !== "Escape" || !herramienta) return; if (puntos.length) { puntos = []; aLapiz(); } else usar(null); });
$("#mover").addEventListener("click", e => { const d = e.target.closest("[data-mover]")?.dataset.mover.split(",").map(Number); if (d) { const t = mapa.getSize(); mapa.panBy([d[0] * t.x * .3, d[1] * t.y * .3]); } });
usar(null); setTimeout(pintarDibujos);
