"use strict";
/* Ajustes del mapa y de la respuesta: qué se ve del caso, qué hay en un punto, hasta dónde se busca, la propuesta para la zona SAR de al lado y las gráficas. */
const respuesta = { sinTierra: true, ...ajustes.leer("garbi-respuesta", {}) };
// De serie, solo nuestra zona SAR y la propuesta para la vecina. Lo guardado antes de que fuera así se pone al día una vez.
if (respuesta.serie !== 2) Object.assign(respuesta, { respetar: true, vecina: true, serie: 2 });
const capaExtras = L.layerGroup().addTo(mapa), capaVecina = L.layerGroup().addTo(mapa);

/* ---------- Zonas SAR ---------- */
const NOMBRE_SAR = { espana: "España", francia: "Francia", italia: "Italia", argelia: "Argelia", marruecos: "Marruecos", otra: "Otra zona SAR" };
const COLOR_SAR = { espana: "var(--poc)", francia: "#7f9bb8", italia: "#b39a6a", argelia: "var(--pod)", marruecos: "#a06a5c", otra: "var(--otra)" };
const contornoSar = k => LIMITES_SAR[k].cerrada ??= [...LIMITES_SAR[k].linea, ...LIMITES_SAR[k].tierra];
function dentroDe(poligono, la, lo) {
  let si = false;
  for (let i = 0, j = poligono.length - 1; i < poligono.length; j = i++) {
    const [a, b] = poligono[i], [c, d] = poligono[j];
    if ((a > la) !== (c > la) && lo < (d - b) * (la - a) / (c - a) + b) si = !si;
  }
  return si;
}
/** Donde valen estos límites; los del Cantábrico, Galicia y Canarias no están. */
const hayLimites = (la, lo) => la >= 34 && la <= 44.5 && lo >= -7.45 && lo <= 12 && !(la > 42.6 && lo < 2);
const zonaSar = (la, lo) => dentroDe(contornoSar("sar_es"), la, lo) ? "espana" : dentroDe(contornoSar("sar_dz"), la, lo) ? "argelia" : lo < -2 && la < 36 ? "marruecos" : dentroDe(contornoSar("sar_fr"), la, lo) ? "francia" : lo >= 7.4 && la >= 38 ? "italia" : "otra";
/** Cuánto cae en cada zona SAR: [{ lat, lon, peso }] -> { espana, francia, italia… }, de 0 a 1. */
function repartoSar(puntos) {
  const s = Object.fromEntries(Object.keys(NOMBRE_SAR).map(k => [k, 0])); let total = 0;
  for (const { lat, lon, peso } of puntos) { s[zonaSar(lat, lon)] += peso; total += peso; }
  for (const k in s) s[k] /= total || 1;
  return s;
}
const puntosDe = r => Array.from(r.valores, (v, c) => ({ lat: r.sur + (Math.floor(c / r.columnas) + .5) * (r.norte - r.sur) / r.filas, lon: r.oeste + (c % r.columnas + .5) * (r.este - r.oeste) / r.columnas, peso: v })).filter(x => x.peso > 0);
const repartos = new WeakMap();
const repartoProb = r => { if (!repartos.has(r)) repartos.set(r, repartoSar(puntosDe(r))); return repartos.get(r); };
const conSar = () => resultado && hayLimites(...resultado.lkp);
const soloSar = () => respuesta.respetar && !!conSar();

/* ---------- SAR EXT oculto ---------- */
const tapando = () => vista.sarExt && !!conSar();
const tapado = ({ lat, lon }) => tapando() && zonaSar(lat, lon) !== "espana";
function recortar() {
  const p = mapa.getPane("caso"), si = tapando(), aviso = $("#tapado"), r = resultado?.horizontes[elegido].relieve;
  p.style.clipPath = si ? `polygon(${contornoSar("sar_es").map(q => { const { x, y } = mapa.latLngToLayerPoint(q); return `${x}px ${y}px`; }).join(",")})` : "";
  const fuera = si && r ? 1 - repartoProb(r).espana : 0;
  aviso.hidden = !si || en3d; aviso.textContent = `SAR EXT oculto · ${fuera >= 0.0005 ? `${cifra(fuera * 100, fuera < 0.1 ? 1 : 0)} % de la probabilidad, sin mostrar` : "sin probabilidad fuera"}`;
}
mapa.on("zoomend viewreset", recortar);
function casillaSarExt() {
  if (!conSar()) return [];
  const l = nodo("label", null, "ancha"), i = nodo("input"), d = nodo("span", "SAR EXT oculto");
  i.type = "checkbox"; i.checked = vista.sarExt; i.id = "sar-ext";
  i.onchange = () => { recordarVista({ sarExt: i.checked }); if (i.checked) LIMITES_SAR.sar_es.poner(true); dibujar(resultado.horizontes[elegido]); if (plan) mover(); };
  d.append(nodo("small", "Tapa en el mapa lo que cae fuera de la zona SAR española")); l.append(i, d);
  return [nodo("h4", "Límites"), l];
}

/* ---------- Números, superficies, anillos y partículas ---------- */
/** Probabilidad por mn² en un punto y a una hora, con la deriva o con la búsqueda en marcha. */
function densidadEn(p, t) {
  const h = resultado.horizontes[elegido], r = h.relieve; if (!r) return null;
  if (capaDeriva.activa && !plan) return deriva?.pico ? muestra(deriva.vista, p) / (Math.max(...deriva.vista.valores) || 1) * deriva.pico : null;
  const h0 = Date.parse(h.instante), A = nubeEn(h0), B = nubeEn(t), f = A && B ? A[2] * A[3] / (B[2] * B[3]) : 1;
  return muestra(r, plan ? llevar(p, t, h0) : p) / 1000 * r.maximo * (plan ? f : 1);
}
/** Cuadros de lado redondo, en millas, que en pantalla dejen sitio a su número. */
function cuadros(r) {
  const grado = mapa.getSize().y / (mapa.getBounds().getNorth() - mapa.getBounds().getSouth()), lado = [0.5, 1, 2, 5, 10, 20, 50].find(l => l / 60 * grado >= 46) ?? 100;
  const la0 = (r.sur + r.norte) / 2, dy = lado / 60, dx = dy / Math.cos(la0 * Math.PI / 180), s = new Map(); let total = 0;
  for (const { lat, lon, peso } of puntosDe(r)) { const k = Math.floor(lat / dy) + "," + Math.floor(lon / dx); s.set(k, (s.get(k) ?? 0) + peso); total += peso; }
  return { lado, lista: [...s].map(([k, v]) => { const [i, j] = k.split(",").map(Number); return { lat: (i + .5) * dy, lon: (j + .5) * dx, poc: v / total }; }) };
}
const letrero = (p, texto, clase, ancho = 60) => L.marker(p, { icon: L.divIcon({ html: nodo("span", texto, "numero " + clase), className: "", iconSize: [ancho, 16] }), interactive: false, keyboard: false, zIndexOffset: 1250 }).addTo(capaExtras);
let extras = null;  // lo último pintado: a qué hora, y si los letreros valen todavía
function pintarExtras(t) {
  recortar(); pintarParticulas(t);
  const firma = [elegido, plan?.crudo?.length, !!plan, capaDeriva.activa, mapa.getZoom(), vista.sarExt, ...OPCIONALES.map(c => visibles.has(c))].join();
  if (extras?.firma === firma && extras.de === resultado && plan && Math.abs(extras.t - t) < 3e5) return;  // con la película en marcha no hace falta a cada fotograma
  extras = { t, firma, de: resultado }; capaExtras.clearLayers();
  const h = resultado.horizontes[elegido], h0 = Date.parse(h.instante), marco = mapa.getBounds().pad(.1);
  if (visibles.has("porcentajes") && h.relieve && !(capaDeriva.activa && !plan)) {
    const { lista } = cuadros(h.relieve), junta = Math.max(...lista.map(c => c.poc)) > 0.5;   // de tan lejos, un número no dice nada
    for (const c of lista) {
      if (c.poc < 0.0005 || junta) continue;
      const p = plan ? llevar([c.lat, c.lon], h0, t) : [c.lat, c.lon];
      if (marco.contains(p) && !tapado({ lat: p[0], lon: p[1] })) letrero(p, cifra(c.poc * 100, c.poc < 0.0995 ? 1 : 0), "", 40);
    }
  }
  if (visibles.has("superficie")) {
    const puestos = [], poner = (vs, texto) => {
      // En la primera esquina libre, de norte a sur.
      const v = [...vs].sort((a, b) => b[0] - a[0]).find(q => { const a = mapa.latLngToContainerPoint(q); return puestos.every(b => Math.abs(a.x - b.x) > 90 || Math.abs(a.y - b.y) > 20); }); if (!v) return;
      if (tapado({ lat: v[0], lon: v[1] })) return;
      const q = mapa.latLngToContainerPoint(v); puestos.push(q);
      const m = nodo("span", texto, "numero superficie"); L.marker(v, { icon: L.divIcon({ html: m, className: "", iconSize: [160, 16], iconAnchor: [80, 20] }), interactive: false, keyboard: false, zIndexOffset: 1250 }).addTo(capaExtras);
    };
    if (plan) for (const u of plan.van) poner(u.vertices, `${u.nombre}: ${cifra(u.area, 1)} mn²`);
    else if (!capaDeriva.activa) for (const z of h.zonas) if (visibles.has(z.capa)) poner(z.vertices, `${cifra(z.area, z.area < 10 ? 1 : 0)} mn²`);
  }
  if (visibles.has("anillos")) {
    const c = resultado.lkp, lejos = Math.max(1, ...h.zonas.flatMap(z => z.vertices).map(v => mapa.distance(c, v) / 1852)), paso = [1, 2, 5, 10, 20, 50, 100].find(x => lejos / x <= 5) ?? 200;
    for (let k = 1; k <= Math.ceil(lejos / paso); k++) {
      L.circle(c, { radius: k * paso * 1852, color: "#55646f", weight: 1, opacity: .7, dashArray: "2 5", fill: false, interactive: false }).addTo(capaExtras);
      letrero([c[0] + k * paso / 60, c[1]], `${k * paso} mn`, "anillo");
    }
  }
}
mapa.on("zoomend", () => { if (resultado && !en3d && extras) pintarExtras(extras.t); });
mapa.on("moveend", () => { if (resultado && !en3d && extras) { extras.firma = ""; pintarExtras(extras.t); } });

const lienzo = mapa.getPane("caso").appendChild(nodo("canvas", null, "leaflet-zoom-hide")); lienzo.style.cssText = "position:absolute;pointer-events:none;z-index:300";
/** Una muestra de las partículas del cálculo, cada una en su sitio a esa hora. */
function pintarParticulas(t) {
  const p = resultado?.particulas, g = lienzo.getContext("2d"), ver = p && visibles.has("particulas") && !en3d; lienzo.hidden = !ver; if (!ver) return;
  const { x: w, y: h } = mapa.getSize(), e = devicePixelRatio || 1; lienzo.width = w * e; lienzo.height = h * e; lienzo.style.width = w + "px"; lienzo.style.height = h + "px";
  L.DomUtil.setPosition(lienzo, mapa.containerPointToLayerPoint([0, 0])); g.scale(e, e);
  const ts = p.ms ??= p.tiempos.map(x => Date.parse(x)), s = ts.at(-1) < ts[0] ? -1 : 1, n = ts.findIndex(x => (x - t) * s >= 0), k = n < 0 ? ts.length - 1 : n, a = Math.max(k - 1, 0), f = a === k ? 1 : Math.max(0, Math.min(1, (t - ts[a]) / (ts[k] - ts[a])));
  g.fillStyle = "#1f2a6b"; g.strokeStyle = "#ffffffb0"; g.lineWidth = .8;
  for (let i = 0; i < p.lat[k].length; i++) {
    if (p.lat[k][i] == null || p.lat[a][i] == null) continue;
    const q = mapa.latLngToContainerPoint([mitad(p.lat[a][i], p.lat[k][i], f), mitad(p.lon[a][i], p.lon[k][i], f)]);
    if (q.x < 0 || q.y < 0 || q.x > w || q.y > h) continue;
    g.beginPath(); g.arc(q.x, q.y, 1.7, 0, 7); g.fill(); g.stroke();
  }
}

/* ---------- Temperatura del mar ---------- */
mapa.createPane("agua").style.zIndex = 350;
function pintarAgua(c) {
  const d = c.datos, todos = d.minimo ? null : d.grados.flat().filter(x => x != null);
  if (todos) { d.minimo = Math.min(...todos); d.tope = Math.max(...todos); }
  const na = d.lats.length, no = d.lons.length, [pa, po] = [d.lats[1] - d.lats[0], d.lons[1] - d.lons[0]];
  if (!d.imagen) {
    const merc = la => Math.asinh(Math.tan(la * Math.PI / 180)), q = nodo("canvas"), alto = na * 2, a = merc(d.lats[0] - pa / 2), b = merc(d.lats.at(-1) + pa / 2); q.width = no; q.height = alto;
    const g = q.getContext("2d"), im = g.createImageData(no, alto);
    for (let y = 0; y < alto; y++) {
      const la = Math.atan(Math.sinh(b - (y + .5) / alto * (b - a))) * 180 / Math.PI, i = Math.max(0, Math.min(na - 1, Math.round((la - d.lats[0]) / pa)));
      for (let x = 0; x < no; x++) { const v = d.grados[i][x]; if (v == null) continue; const f = (v - d.minimo) / (d.tope - d.minimo || 1); im.data.set([mitad(226, 10, f), mitad(244, 92, f), mitad(243, 104, f), 255], (y * no + x) * 4); }
    }
    g.putImageData(im, 0, 0); d.imagen = q.toDataURL();
  }
  L.imageOverlay(d.imagen, [[d.lats[0] - pa / 2, d.lons[0] - po / 2], [d.lats.at(-1) + pa / 2, d.lons.at(-1) + po / 2]], { opacity: .5, pane: "agua", interactive: false }).addTo(c.grupo);
  const v = mapa.getBounds(), cada = Math.max(1, Math.ceil(78 / (mapa.getSize().x / (v.getEast() - v.getWest()) * po)));
  for (let i = Math.floor(cada / 2); i < na; i += cada) for (let j = Math.floor(cada / 2); j < no; j += cada)
    if (d.grados[i][j] != null && v.contains([d.lats[i], d.lons[j]])) L.marker([d.lats[i], d.lons[j]], { icon: L.divIcon({ html: nodo("span", cifra(d.grados[i][j], 1) + "°", "numero agua"), className: "", iconSize: [40, 16] }), interactive: false, keyboard: false }).addTo(c.grupo);
}
/** La del agua que esté más cerca, si la capa está bajada. */
function aguaEn(la, lo) {
  const d = encendidas.agua && DEL_MAR.agua.datos; if (!d) return null;
  const i = Math.round((la - d.lats[0]) / (d.lats[1] - d.lats[0])), j = Math.round((lo - d.lons[0]) / (d.lons[1] - d.lons[0])), v = d.grados[i]?.[j];
  return v == null ? null : { grados: v, hora: d.hora };
}

/* ---------- Ficha de un punto ---------- */
const enMinutos = (v, ancho, letras) => { const d = Math.round(Math.abs(v) * 600); return `${String(Math.floor(d / 600)).padStart(ancho, "0")} ${(d % 600 / 10).toFixed(1).padStart(4, "0")} ${letras[+(v < 0)]}`; };
function abrirFicha({ lat, lng }) {
  const h = resultado.horizontes[elegido], t = plan ? plan.t ?? plan.t0 : capaDeriva.activa ? deriva.t : Date.parse(h.instante), e = nodo("div", null, "ficha"), dato = (n, v) => { const p = nodo("p", n + ": "); p.append(nodo("b", v)); e.append(p); };
  e.append(nodo("h4", `${enMinutos(lat, 2, "NS")} · ${enMinutos(lng, 3, "EW")}`), nodo("p", `${hora(t)} UTC`));
  const d = densidadEn([lat, lng], t);
  if (d != null) {
    dato("Probabilidad", d < 5e-6 ? "0 % por mn²" : `${densidad(d)} % por mn²`);
    if (d >= 5e-6 && !capaDeriva.activa) {
      // Qué parte de la probabilidad está en sitios al menos tan probables como este.
      const r = h.relieve, aqui = muestra(r, plan ? llevar([lat, lng], t, Date.parse(h.instante)) : [lat, lng]); let mas = 0, total = 0;
      for (const v of r.valores) { total += v; if (v >= aqui) mas += v; }
      const k = NIVELES.find(n => mas / total <= n.parte + 0.005); dato("Curva de nivel", k ? `dentro del ${cifra(k.parte * 100)} %` : "fuera del 90 %");
    }
  }
  const f = flujoMar(lat, lng, t), a = aguaEn(lat, lng);
  if (f?.viento) dato("Viento", `desde ${grados(aRumbo(f.viento) + 180)} · ${cifra(Math.hypot(...f.viento))} kt`);
  if (f?.corriente) dato("Corriente", `hacia ${grados(aRumbo(f.corriente))} · ${cifra(Math.hypot(...f.corriente), 1)} kt`);
  if (a) dato("Agua", `${cifra(a.grados, 1)} °C, ${hora(a.hora)} UTC`);
  const [la, lo] = resultado.lkp, millas = mapa.distance([la, lo], [lat, lng]) / 1852;
  dato("Desde el LKP", `${cifra(millas, 1)} mn al ${grados((hacia([la, lo], [lat, lng]) * 180 / Math.PI + 360) % 360)}`);
  if (hayLimites(lat, lng)) dato("Zona SAR", NOMBRE_SAR[zonaSar(lat, lng)]);
  const v = L.popup({ maxWidth: 280, autoPanPadding: [50, 50] }).setLatLng([lat, lng]);
  if (!form.hidden && !esTravesia()) {
    const b = nodo("button", "Usar como posición"); b.type = "button";
    b.onclick = () => { form.posicion.value = `${enMinutos(lat, 2, "NS")} ${enMinutos(lng, 3, "EW")}`; leerPosicion(false); cambio(); mapa.closePopup(v); };
    e.append(b);
  }
  e.append(nodo("small", matchMedia("(pointer: coarse)").matches ? "Mantener pulsado: ajustes" : "Botón derecho: ajustes"));
  const sitio = nodo("p"); e.append(sitio);
  fetch(`api/nomenclator/cerca?lat=${lat}&lon=${lng}`).then(r => r.json()).then(x => { if (x?.nombre) { sitio.append("Lugar más próximo: ", nodo("b", `${x.nombre}, ${cifra(x.millas, 1)} mn`)); v.update(); } }).catch(() => {});
  v.setContent(e).openOn(mapa);
}

/* ---------- La ventana de ajustes ---------- */
/* Botón izquierdo, qué hay en ese punto; derecho (o el dedo pulsado), los ajustes. */
const ventana = $("#ajustes");
function verAjustes(cual) {
  for (const k of ["mapa", "respuesta"]) { $("#ajustes-" + k).hidden = k !== cual; $(`[data-ajustes=${k}]`).setAttribute("aria-pressed", k === cual); }
}
function situarAjustes(x, y) {
  const v = $("#vista").getBoundingClientRect(), { offsetWidth: w, offsetHeight: h } = ventana;
  ventana.style.left = Math.max(8, Math.min(x, v.width - w - 8)) + "px"; ventana.style.top = Math.max(8, Math.min(y, v.height - h - 8)) + "px";
}
function abrirAjustes(e) {
  if (!modo || editor || herramienta) return;   // en la pantalla inicial no hay nada que ajustar
  e.preventDefault(); mapa.closePopup();
  const v = $("#vista").getBoundingClientRect(); ventana.hidden = false; ventana.style.maxHeight = v.height - 16 + "px"; verAjustes(resultado ? "mapa" : "respuesta");
  situarAjustes(e.clientX - v.left + 4, e.clientY - v.top + 4); $("#ajustes-cerrar").focus({ preventScroll: true });
}
function cerrarAjustes() { ventana.hidden = true; }
for (const id of ["#mapa", "#monte"]) { $(id).addEventListener("contextmenu", abrirAjustes); }
// Safari en iPhone y iPad no avisa al dejar el dedo pulsado: Leaflet sí.
mapa.on("contextmenu", e => { if (ventana.hidden) abrirAjustes(e.originalEvent); });
$("#ajustes-cerrar").onclick = cerrarAjustes;
$("#ajustes-cab").addEventListener("click", e => { const k = e.target.dataset.ajustes; if (!k) return; verAjustes(k); situarAjustes(ventana.offsetLeft, ventana.offsetTop); });
$("#ajustes-cab").addEventListener("pointerdown", e => {
  if (e.button || e.target.closest("button")) return;
  const c = e.currentTarget, [x, y] = [e.clientX - ventana.offsetLeft, e.clientY - ventana.offsetTop]; c.setPointerCapture(e.pointerId);
  const mueve = m => situarAjustes(m.clientX - x, m.clientY - y); c.addEventListener("pointermove", mueve); c.addEventListener("lostpointercapture", () => c.removeEventListener("pointermove", mueve), { once: true });
});
addEventListener("keydown", e => { if (e.key === "Escape") cerrarAjustes(); });
/** Con la ventana abierta, el primer toque en el mapa solo la cierra. Devuelve si estaba abierta. */
function cerrarConToque() { const si = !ventana.hidden; cerrarAjustes(); return si; }

/* ---------- Ajustes de la respuesta ---------- */
/** Los que están puestos se leen en el panel: con la ventana cerrada no pueden actuar sin que se sepa. */
function decirRespuesta() {
  const v = id => $(id).value.trim(), t = [!respuesta.sinTierra && "también sobre tierra", !respuesta.respetar && "también fuera de la zona SAR de España", v("#plan-cobertura") && `cobertura ${v("#plan-cobertura")}`, $("#plan-fatiga").value !== "1" && "tripulación fatigada", v("#plan-visibilidad") && `visibilidad ${v("#plan-visibilidad")} mn`, v("#plan-ola") && `ola ${v("#plan-ola")} m`].filter(Boolean), p = $("#respuesta-puesta");
  p.hidden = !t.length; p.textContent = `Ajustes de la respuesta: ${t.join(" · ")}`;
}
$("#ajustes-respuesta").addEventListener("input", decirRespuesta);
const avisarRespuesta = () => { const n = $("#respuesta-nota"); n.hidden = !(plan && (!!plan.ajustes?.respetar_sar !== respuesta.respetar || (plan.ajustes?.sin_tierra ?? true) !== respuesta.sinTierra)); n.textContent = "Para aplicarlo a este despliegue: «Desplegar unidades»."; };
for (const [id, k] of [["#sin-tierra", "sinTierra"], ["#respetar-sar", "respetar"], ["#con-vecina", "vecina"]]) {
  $(id).checked = respuesta[k];
  $(id).onchange = e => {
    respuesta[k] = e.target.checked; ajustes.guardar("garbi-respuesta", respuesta);
    if (e.target.checked && k !== "sinTierra") { LIMITES_SAR.sar_es.poner(true); if (k === "vecina") LIMITES_SAR.sar_dz.poner(true); }
    avisarRespuesta(); decirRespuesta(); if (!resultado) return;
    if (k === "vecina") pedirVecina(); else if (!plan) sugerirUnidades();
  };
}

decirRespuesta();

/* ---------- Propuesta para la zona SAR adyacente ---------- */
let turnoVecina = 0, idiomaVecina = "es";
const TEXTOS = {
  es: { idioma: "Español", titulo: "PROPUESTA DE BÚSQUEDA", zona: { francia: "ZONA SAR DE FRANCIA", italia: "ZONA SAR DE ITALIA", marruecos: "ZONA SAR DE MARRUECOS", argelia: "ZONA SAR DE ARGELIA", otra: "ZONA SAR ADYACENTE" }, objeto: "Objeto de la búsqueda", lkp: "Última posición conocida", valida: "Área válida para", area: "Área", centro: "centro", eje: "eje", esquinas: "Vértices", poc: "Probabilidad contenida (POC)", parte: "Probabilidad total en esa zona SAR", deriva: "Deriva prevista", patron: "Patrón sugerido", tramos: "trayectos paralelos al eje", sep: "Separación entre trayectos", superficie: "superficie", aerea: "aeronave", propia: "igual al ancho de barrido de cada unidad", fin: "Propuesta calculada, sujeta a la decisión del coordinador de esa zona SAR." },
  en: { idioma: "English", titulo: "PROPOSED SEARCH", zona: { francia: "FRANCE SEARCH AND RESCUE REGION", italia: "ITALY SEARCH AND RESCUE REGION", marruecos: "MOROCCO SEARCH AND RESCUE REGION", argelia: "ALGERIA SEARCH AND RESCUE REGION", otra: "ADJACENT SEARCH AND RESCUE REGION" }, objeto: "Search object", lkp: "Last known position", valida: "Area valid for", area: "Area", centro: "centre", eje: "axis", esquinas: "Corner points", poc: "Probability of containment (POC)", parte: "Total probability in that region", deriva: "Expected drift", patron: "Suggested pattern", tramos: "parallel tracks along the axis", sep: "Track spacing", superficie: "surface unit", aerea: "aircraft", propia: "equal to the sweep width of each unit", fin: "Computed proposal, subject to the decision of the SAR coordinator of that region." },
  fr: { idioma: "Français", titulo: "PROPOSITION DE RECHERCHE", zona: { francia: "RÉGION SAR FRANÇAISE", italia: "RÉGION SAR ITALIENNE", marruecos: "RÉGION SAR MAROCAINE", argelia: "RÉGION SAR ALGÉRIENNE", otra: "RÉGION SAR ADJACENTE" }, objeto: "Objet de la recherche", lkp: "Dernière position connue", valida: "Zone valable pour", area: "Zone", centro: "centre", eje: "axe", esquinas: "Sommets", poc: "Probabilité de présence (POC)", parte: "Probabilité totale dans cette région", deriva: "Dérive prévue", patron: "Circuit suggéré", tramos: "routes parallèles à l'axe", sep: "Espacement des routes", superficie: "navire", aerea: "aéronef", propia: "égal à la largeur de balayage de chaque unité", fin: "Proposition calculée, soumise à la décision du coordonnateur SAR de cette région." } };
const OBJETO = { "persona": ["Person in water", "Personne à l'eau"], "persona con chaleco, consciente": ["Person in water with lifejacket", "Personne à l'eau avec gilet de sauvetage"], "balsa con lastre": ["Liferaft", "Radeau de survie"],
  "kayak": ["Kayak", "Kayak"], "tabla de surf": ["Surfboard", "Planche de surf"], "lancha": ["Motorboat", "Canot à moteur"], "patera": ["Small open boat", "Petite embarcation ouverte"], "velero": ["Sailing vessel", "Voilier"], "pesquero": ["Fishing vessel", "Navire de pêche"] };
function textoVecina(z, idioma) {
  const x = TEXTOS[idioma], h = resultado.horizontes[elegido], n = (v, d = 0) => v.toLocaleString(idioma, { minimumFractionDigits: d, maximumFractionDigits: d }), sig = iso => new Date(iso).toISOString().slice(0, 16).replace("T", " ") + " UTC";
  const opcion = o => [...$("#otro").options].find(q => q.value === o)?.text ?? o, objetos = resultado.objetos.map(o => idioma !== "es" && OBJETO[o]?.[+(idioma === "fr")] || FRECUENTES[o] || opcion(o));
  const [la, lo] = resultado.lkp, c = nubeEn(Date.parse(h.instante)), rumbo = c && grados((hacia([la, lo], c) * 180 / Math.PI + 360) % 360), millas = c && mapa.distance([la, lo], c.slice(0, 2)) / 1852;
  return [`${x.titulo} · ${x.zona[z.cual]}`, "", `${x.objeto}: ${[...new Set(objetos)].join(", ")}`, `${x.lkp}: ${enMinutos(la, 2, "NS")}, ${enMinutos(lo, 3, "EW")} · ${sig(resultado.caso.inicio)}`,
    ...(c ? [`${x.deriva}: ${rumbo}, ${n(millas, 1)} NM`] : []), `${x.valida}: ${sig(h.instante)}`, "", `${x.area}: ${n(z.largo, 1)} × ${n(z.ancho, 1)} NM (${n(z.area)} NM²), ${x.eje} ${grados(z.eje % 180)}`, `${x.centro[0].toUpperCase() + x.centro.slice(1)}: ${enMinutos(z.lat, 2, "NS")}, ${enMinutos(z.lon, 3, "EW")}`,
    `${x.esquinas}:`, ...z.vertices.map((v, i) => `  ${i + 1}. ${enMinutos(v[0], 2, "NS")}, ${enMinutos(v[1], 3, "EW")}`), "", `${x.poc}: ${n(z.poc * 100, 1)} %`, `${x.parte}: ${n(z.parte * 100, 1)} %`,
    `${x.patron}: ${x.tramos}, ${grados(z.eje % 180)}/${grados(z.eje % 180 + 180)}`, `${x.sep}: ${z.barrido ? `${n(z.barrido.superficie, 2)} NM (${x.superficie}), ${n(z.barrido.aerea, 2)} NM (${x.aerea})` : x.propia}`, "", x.fin].join("\n");
}
async function pedirVecina() {
  const caja = $("#vecina"), turno = ++turnoVecina, r = resultado, h = r?.horizontes[elegido]; capaVecina.clearLayers();
  caja.hidden = !respuesta.vecina || !h?.relieve || !h.zonas.length || !conSar(); if (caja.hidden) return;
  const titulo = nodo("h4", "Zona SAR adyacente"); caja.replaceChildren(titulo, nodo("p", "Calculando…"));
  try {
    const zonas = await pedir("vecina", { zona: h.zonas[0], relieve: h.relieve, objetos: r.objetos });
    if (turno !== turnoVecina || r !== resultado) return;
    if (!zonas.length) { caja.hidden = true; return; }
    const pintar = () => caja.replaceChildren(titulo, ...zonas.flatMap(z => {
      const a = nodo("textarea"), fila = nodo("div", null, "fila"), b = nodo("button", "Copiar"), s = nodo("select"); a.readOnly = true; a.value = textoVecina(z, idiomaVecina); a.setAttribute("aria-label", "Texto de la propuesta");
      b.type = "button"; b.onclick = () => copiar(b, a.value); s.setAttribute("aria-label", "Idioma"); s.append(...Object.entries(TEXTOS).map(([k, x]) => new Option(x.idioma, k, false, k === idiomaVecina))); s.onchange = () => { idiomaVecina = s.value; pintar(); };
      fila.append(s, b); return [nodo("p", `${NOMBRE_SAR[z.cual]} · ${cifra(z.area)} mn² · POC ${aCien(z.poc)} de un ${cifra(z.parte * 100, 1)} % en esa zona`), a, fila];
    }), nodo("p", `GARBÍ no lo envía a nadie. Límites según el Manual SAR${zonas.some(z => /francia|italia/.test(z.cual)) ? "; entre Francia e Italia, aproximado" : ""}.`));
    pintar();
    for (const z of zonas) L.polygon(z.vertices, { color: "#1b6e3c", weight: 1.8, dashArray: "8 5", fill: false }).bindTooltip("Propuesta para la zona SAR adyacente", { sticky: true }).addTo(capaVecina);
  } catch (x) { if (turno === turnoVecina) caja.replaceChildren(titulo, nodo("p", x.message, "fallo")); }
}
function limpiarRespuesta() {
  turnoVecina++; extras = null; capaVecina.clearLayers(); capaExtras.clearLayers(); mapa.closePopup(); lienzo.hidden = true; mapa.getPane("caso").style.clipPath = "";
  $("#vecina").hidden = $("#graficas").hidden = $("#tapado").hidden = true;
}

/* ---------- Gráficas ---------- */
function figura(titulo, ...dentro) { const f = nodo("figure", null, "grafica"); f.append(nodo("figcaption", titulo), ...dentro); return f; }
/** `tope`: el mismo en las tres, para que se puedan comparar entre sí. */
function barras(titulo, color, filas, tope) {
  const g = nodo("div", null, "barras");
  for (const [n, v] of filas) { const c = nodo("span"), i = nodo("i"); i.style.cssText = `width:${v / tope * 100}%;background:${color}`; i.title = `${n}: ${aCien(v)}`; c.append(i); g.append(nodo("span", n), c, nodo("b", `${aCien(v)}`)); }
  return figura(titulo, g);
}
function repartoBarra(titulo, s) {
  const b = nodo("div", null, "reparto"), l = nodo("p", null, "clave"); b.setAttribute("role", "img"); b.setAttribute("aria-label", titulo);
  for (const k in s) {
    if (s[k] < 0.0005) continue;
    const t = `${NOMBRE_SAR[k]} ${cifra(s[k] * 100, s[k] < 0.1 ? 1 : 0)} %`, i = nodo("i"), q = nodo("span"), m = nodo("i");
    i.style.cssText = `flex:${s[k]} 1 0;background:${COLOR_SAR[k]}`; i.title = t; m.style.background = COLOR_SAR[k]; q.append(...(BANDERAS[k] ? [m, bandera(k)] : [m]), t); b.append(i); l.append(q);
  }
  return figura(titulo, b, l);
}
/** POS acumulada mientras se busca: una sola línea, con su lectura al pasar por encima. Pulsar lleva la película a esa hora. */
function curvaPos() {
  const n = 60, v = Array.from({ length: n + 1 }, (_, i) => posDeriva(mitad(plan.t0, plan.t1, i / n))); if (v[0] == null) return null;
  // Medias de tres en tres, dos veces: quita los escalones de cada tramo sin dejar de crecer ni mover los extremos.
  for (let k = 0; k < 2; k++) { const a = [...v]; for (let i = 1; i < n; i++) v[i] = (a[i - 1] + a[i] + a[i + 1]) / 3; }
  const W = 320, H = 130, x0 = 34, x1 = 312, y0 = 104, y1 = 10, bruto = Math.max(v[n], 1e-4) * 100, paso = [.01, .02, .05, .1, .2, .5, 1, 2, 5, 10, 20, 25, 50].find(p => bruto / p <= 4) ?? 50, tope = Math.ceil(bruto / paso) * paso;
  const X = i => mitad(x0, x1, i / n), Y = p => mitad(y0, y1, p * 100 / tope), S = "http://www.w3.org/2000/svg", s = document.createElementNS(S, "svg"), pon = (t, a, texto) => { const e = document.createElementNS(S, t); for (const k in a) e.setAttribute(k, a[k]); if (texto != null) e.textContent = texto; s.append(e); return e; };
  s.setAttribute("viewBox", `0 0 ${W} ${H}`); s.setAttribute("role", "img"); s.setAttribute("aria-label", `POS acumulada: ${aCien(v[n])} al terminar`);
  for (let p = 0; p <= tope + 1e-9; p += paso) { const y = Y(p / 100); pon("line", { x1: x0, x2: x1, y1: y, y2: y, class: "reja" }); pon("text", { x: x0 - 5, y: y + 4, "text-anchor": "end", class: "flojo" }, cifra(p, paso < .1 ? 2 : paso < 1 ? 1 : 0)); }
  const corta = t => utc(new Date(t).toISOString(), { hour: "2-digit", minute: "2-digit" });
  for (const [f, a] of [[0, "start"], [.5, "middle"], [1, "end"]]) pon("text", { x: mitad(x0, x1, f), y: 120, "text-anchor": a, class: "flojo" }, corta(mitad(plan.t0, plan.t1, f)));
  const d = v.map((p, i) => `${i ? "L" : "M"}${X(i).toFixed(1)} ${Y(p).toFixed(1)}`).join("");
  pon("path", { d, fill: "none", stroke: "var(--pos)", "stroke-width": 1.8, "stroke-linejoin": "round" });
  const guia = pon("line", { y1, y2: y0, stroke: "var(--tinta2)", "stroke-width": 1, visibility: "hidden" }), bola = pon("circle", { r: 4, fill: "var(--pos)", stroke: "var(--fondo)", "stroke-width": 2, cx: X(n), cy: Y(v[n]) });
  const lee = nodo("p", null, "clave"), dice = i => { lee.textContent = `${corta(mitad(plan.t0, plan.t1, i / n))} UTC · POS ${aCien(v[i])}`; guia.setAttribute("x1", X(i)); guia.setAttribute("x2", X(i)); bola.setAttribute("cx", X(i)); bola.setAttribute("cy", Y(v[i])); }, donde = e => { const q = s.getBoundingClientRect(); return Math.round(Math.max(0, Math.min(1, ((e.clientX - q.left) / q.width * W - x0) / (x1 - x0))) * n); };
  s.style.cursor = "pointer"; s.onpointermove = e => { dice(donde(e)); guia.setAttribute("visibility", "visible"); }; s.onpointerleave = () => { dice(n); guia.setAttribute("visibility", "hidden"); };
  s.onclick = e => { parar(); $("#tiempo").value = donde(e) / n * 1000; mover(); }; dice(n);
  return figura("POS acumulada, con la deriva de la zona, %", s, lee);
}
function pintarGraficas() {
  const h = resultado.horizontes[elegido], g = [], van = plan?.van ?? []; avisarRespuesta();
  if (van.length) {
    const filas = (k, todo) => [...van.map(u => [u.nombre, u[k]]), ...(van.length > 1 ? [["En conjunto", todo]] : [])];
    const todo = { poc: plan.poc, pod: plan.poc ? plan.pos / plan.poc : 0, pos: plan.pos }, tope = Math.max(...van.flatMap(u => [u.poc, u.pod]), todo.poc, 1e-9);
    for (const [k, t] of [["poc", "POC · probabilidad en el área"], ["pod", "POD · probabilidad de detección"], ["pos", "POS · probabilidad de éxito"]]) g.push(barras(t, `var(--${k})`, filas(k, todo[k]), tope));
    const c = curvaPos(); if (c) g.push(c);
  }
  if (conSar() && h.relieve) {
    g.push(repartoBarra(`Probabilidad por zona SAR, ${h.etiqueta}`, repartoProb(h.relieve)));
    if (van.length) g.push(repartoBarra("Área de búsqueda por zona SAR", repartoSar(van.flatMap(u => { const [a, b, , d] = u.vertices, n = 24; return Array.from({ length: n * n }, (_, k) => { const f = (k % n + .5) / n, q = (Math.floor(k / n) + .5) / n; return { lat: a[0] + (b[0] - a[0]) * f + (d[0] - a[0]) * q, lon: a[1] + (b[1] - a[1]) * f + (d[1] - a[1]) * q, peso: u.area }; }); }))));
  }
  $("#graficas").hidden = !g.length; $("#graficas-cuerpo").replaceChildren(...g);
}
