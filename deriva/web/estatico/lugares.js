"use strict";
/* Nomenclátor de la costa: escondido en Capas, Carta. Busca puertos, playas, calas y cabos, los enseña si se pide, y completa la salida y la llegada de una travesía. */
const TIPOS_LUGAR = { puerto: ["Puertos", "#0f4a96"], playa: ["Playas", "#b07a1e"], cala: ["Calas y ensenadas", "#0b7a75"], cabo: ["Cabos y puntas", "#5b6273"], isla: ["Islas e islotes", "#5b6273"], faro: ["Faros", "#8a3f6b"], pueblo: ["Poblaciones", "#333a45"] };
const lugares = { ver: false, tipos: ["puerto", "playa", "cala"], ...vista.lugares }, capaLugares = L.layerGroup().addTo(mapa), ZOOM_LUGARES = 10;
let turnoLugar = 0;
const guardarLugares = () => recordarVista({ lugares });
const escrito = x => `${x.nombre} · ${enMinutos(x.lat, 1, "NS")} ${enMinutos(x.lon, 3, "EW")}`;
const buscarLugares = async t => t.trim().length < 2 ? [] : fetch("api/nomenclator?texto=" + encodeURIComponent(t.trim())).then(r => r.ok ? r.json() : []).catch(() => []);
const pieLugar = x => [TIPOS_LUGAR[x.tipo][0].replace(/s$/, "").replace("Poblacione", "Población").replace("Calas y ensenada", "Cala").replace("Cabos y punta", "Cabo").replace("Islas e islote", "Isla"), x.junto].filter(Boolean).join(" · ");

/** Lista de propuestas debajo de un campo. Con flechas, Intro y Escape. */
function conPropuestas(campo, elegir) {
  const lista = nodo("div", null, "propuestas"); lista.hidden = true; lista.setAttribute("role", "listbox"); lista.id = "propuestas-" + (campo.name || campo.id);
  campo.setAttribute("role", "combobox"); campo.setAttribute("aria-autocomplete", "list"); campo.setAttribute("aria-controls", lista.id); campo.setAttribute("aria-expanded", false); campo.autocomplete = "off"; campo.after(lista);
  let turno = 0, espera, hay = [], en = -1;
  const cerrar = () => { turno++; clearTimeout(espera); lista.hidden = true; en = -1; campo.setAttribute("aria-expanded", false); campo.removeAttribute("aria-activedescendant"); };
  const marcar = i => { en = i; [...lista.children].forEach((e, k) => { e.setAttribute("aria-selected", k === i); if (k === i) { campo.setAttribute("aria-activedescendant", e.id); e.scrollIntoView({ block: "nearest" }); } }); };
  campo.addEventListener("input", () => {
    clearTimeout(espera); const t = campo.value, mio = ++turno; if (/\d/.test(t) || t.trim().length < 2) return cerrar();
    espera = setTimeout(async () => {
      const r = await buscarLugares(t); if (mio !== turno) return;
      hay = r; if (!r.length) return cerrar(); en = -1;
      lista.replaceChildren(...r.map((x, i) => {
        const b = nodo("div", null, "propuesta"); b.id = `${lista.id}-${i}`; b.setAttribute("role", "option"); b.append(nodo("b", x.nombre), nodo("small", pieLugar(x)));
        b.onpointerdown = e => { e.preventDefault(); cerrar(); elegir(x); }; return b;
      })); lista.hidden = false; campo.setAttribute("aria-expanded", true);
    }, 160);
  });
  campo.addEventListener("keydown", e => {
    if (lista.hidden) return;
    if (e.key === "ArrowDown" || e.key === "ArrowUp") { e.preventDefault(); marcar((en + (e.key === "ArrowDown" ? 1 : en < 0 ? 0 : -1) + hay.length) % hay.length); }
    else if (e.key === "Enter" && en >= 0) { e.preventDefault(); const x = hay[en]; cerrar(); elegir(x); }
    else if (e.key === "Escape") { e.stopPropagation(); cerrar(); }
  });
  campo.addEventListener("blur", cerrar);
}
const ponerLugar = (k, x) => { form[k].value = escrito(x); if (k === "tr_destino") form.tr_quitados.value = ""; leerSitios(); cambio(); };
for (const k of SITIOS) conPropuestas(form[k], x => ponerLugar(k, x));

/** Lleva el mapa al lugar y deja usarlo. */
function irALugar(x) {
  mapa.setView([x.lat, x.lon], Math.max(mapa.getZoom(), 12)); fichaLugar(x);
}
function fichaLugar(x) {
  const e = nodo("div", null, "ficha"), v = L.popup({ maxWidth: 260 }).setLatLng([x.lat, x.lon]), b = (t, f) => { const n = nodo("button", t); n.type = "button"; n.onclick = () => { mapa.closePopup(v); f(); }; e.append(n); };
  e.append(nodo("h4", x.nombre), nodo("p", pieLugar(x)), nodo("p", `${enMinutos(x.lat, 1, "NS")} · ${enMinutos(x.lon, 3, "EW")}`));
  if (document.body.dataset.modo) { const a = k => () => { verPanel("caso"); if (!esTravesia()) ponerTipo("travesia"); ponerLugar(k, x); }; b("Salió de aquí", a("tr_origen")); b("Iba hacia aquí", a("tr_destino")); }
  v.setContent(e).openOn(mapa);
}
async function pintarLugares() {
  const turno = ++turnoLugar, nota = $("#lugares-nota"); capaLugares.clearLayers(); nota.textContent = ""; if (!lugares.ver || !lugares.tipos.length) return;
  if (mapa.getZoom() < ZOOM_LUGARES) { nota.textContent = "Acercar el mapa para verlos"; return; }
  const m = mapa.getBounds(), d = await fetch(`api/nomenclator/mapa?sur=${m.getSouth()}&norte=${m.getNorth()}&oeste=${m.getWest()}&este=${m.getEast()}&tipos=${lugares.tipos.join()}`).then(r => r.json()).catch(() => null);
  if (turno !== turnoLugar || !d?.lugares) return;
  if (d.total > d.lugares.length) nota.textContent = `${d.lugares.length} de ${d.total}: acercar el mapa para verlos todos`;
  const puestos = [];   // rótulos sin pisarse; el punto queda siempre
  for (const x of d.lugares) {
    const p = mapa.latLngToContainerPoint([x.lat, x.lon]), w = x.nombre.length * 6.4 + 14, caja = [p.x, p.y - 8, p.x + w, p.y + 8], cabe = puestos.every(q => caja[2] < q[0] || caja[0] > q[2] || caja[3] < q[1] || caja[1] > q[3]); if (cabe) puestos.push(caja);
    const c = L.circleMarker([x.lat, x.lon], { radius: 4, weight: 1.5, color: "#fff", fillColor: TIPOS_LUGAR[x.tipo][1], fillOpacity: 1, bubblingMouseEvents: false }).on("click", () => fichaLugar(x)).addTo(capaLugares);
    c.bindTooltip(nodo("span", x.nombre), { permanent: cabe, direction: "right", offset: [4, 0], className: "rotulo-lugar" });
  }
}
mapa.on("moveend", pintarLugares);
{
  const caja = nodo("details", null, "pliegue sub"), campo = nodo("input"), tipos = nodo("div", null, "tipos-lugar"), id = "buscar-lugar"; campo.id = id; campo.placeholder = "Puerto, playa, cala…"; campo.spellcheck = false;
  const l = nodo("label", "Buscar en la costa española y argelina"); l.htmlFor = id; const hueco = nodo("div", null, "campo"); hueco.append(l, campo);
  caja.append(nodo("summary", "Nomenclátor de la costa"), hueco); caja.id = "pliegue-lugares"; $("#pliegue-carta").append(caja);
  conPropuestas(campo, x => { campo.value = x.nombre; irALugar(x); });
  const ver = nodo("label", null, "capa"), c = nodo("input"), d = nodo("span", "Mostrar en el mapa"), nota = nodo("small"); nota.id = "lugares-nota"; c.type = "checkbox"; c.id = "ver-lugares"; c.checked = lugares.ver; d.append(nota); ver.append(c, d);
  c.onchange = () => { lugares.ver = c.checked; tipos.hidden = !c.checked; guardarLugares(); pintarLugares(); };
  tipos.hidden = !lugares.ver;
  for (const [k, [t, color]] of Object.entries(TIPOS_LUGAR)) {
    const e = nodo("label"), q = nodo("input"), i = nodo("i"); q.type = "checkbox"; q.checked = lugares.tipos.includes(k); i.style.background = color;
    q.onchange = () => { lugares.tipos = Object.keys(TIPOS_LUGAR).filter(x => x === k ? q.checked : lugares.tipos.includes(x)); guardarLugares(); pintarLugares(); }; e.append(q, i, t); tipos.append(e);
  }
  caja.append(ver, tipos, nodo("small", "Nombres: NGBE, CC-BY 4.0 ign.es; Argelia, GeoNames, CC-BY 4.0")); pintarLugares();
}
