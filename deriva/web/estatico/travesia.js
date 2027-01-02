"use strict";
/* Una embarcación que salió hacia un sitio y no llegó. De cada cosa, un valor o dos: con dos, vale cualquiera de los de en medio. */
const SITIOS = ["tr_origen", "tr_origen2", "tr_destino", "tr_destino2"], situados = {};   // {campo: {de: lo escrito, lat, lon, texto, nombre}}
const esTravesia = () => form.tipo_caso.value === "travesia";
let campoMapa = null, capaRuta = null, turnoRuta = 0;
const haciaAtras = () => form.a_hacia_atras.value === "1";
/** FORWARD o BACKTRACK. Debajo, lo que cabe en cada uno: una travesía solo va hacia delante. */
function ponerSentido(atras) {
  form.a_hacia_atras.value = form.dataset.sentido = atras ? "1" : "";
  for (const b of $("#sentido").children) b.setAttribute("aria-pressed", b.dataset.sentido === form.a_hacia_atras.value);
  $("#tipo-caso [data-tipo-caso=punto]").textContent = atras ? "Hallazgo" : "Última posición"; $("#tipo-caso [data-tipo-caso=travesia]").hidden = atras;
  ponerTipo(atras && esTravesia() ? "punto" : form.tipo_caso.value);
}
$("#sentido").addEventListener("click", e => { const b = e.target.closest("button"); if (b && b.dataset.sentido !== form.a_hacia_atras.value) { ponerSentido(b.dataset.sentido === "1"); cambio(); } });
function ponerTipo(tipo) {
  if (tipo === "travesia" && haciaAtras()) { form.tipo_caso.value = tipo; form.a_hacia_atras.value = ""; return ponerSentido(false); }
  form.tipo_caso.value = tipo; const t = esTravesia(), atras = haciaAtras();
  for (const b of $("#tipo-caso").children) b.setAttribute("aria-pressed", b.dataset.tipoCaso === tipo);
  const baliza = tipo === "baliza"; $("#baliza").hidden = !baliza;
  $("label[for=posicion]").textContent = baliza ? "Posición de la alerta" : atras ? "Posición del hallazgo" : "Última posición conocida (LKP)"; $("label[for=hora]").textContent = baliza ? "Hora de esa posición (UTC)" : atras ? "Hora del hallazgo (UTC)" : "Hora (UTC)";
  $("#travesia").hidden = !t; $("#caja-posicion").hidden = $("#caja-hora").hidden = t;
  if (t) { marca?.remove(); marca = null; leerSitios(); } else { capaRuta?.remove(); capaRuta = null; leerPosicion(false); }
  notaSalida(); notaGobierno();
}
$("#tipo-caso").addEventListener("click", e => { const b = e.target.closest("button"); if (b && b.dataset.tipoCaso !== form.tipo_caso.value) { ponerTipo(b.dataset.tipoCaso); if (b.dataset.tipoCaso === "baliza") ponerBaliza(); cambio(); } });

/* ---------- Radiobaliza: la posición es la de la alerta, con su error, y con ella no siempre está quien se busca ---------- */
const CON_BALIZA = { EPIRB: ["balsa con lastre", "radiobaliza suelta"], ELT: ["balsa con lastre", "persona con chaleco, consciente"], PLB: ["persona con chaleco, consciente"] };
const ponerBaliza = () => ponerObjetos(CON_BALIZA[form.ba_tipo.value]);
form.ba_tipo.addEventListener("change", () => { ponerBaliza(); notaBaliza(); });
const notaBaliza = () => {
  const g = form.ba_por.value === "gnss"; form.ba_error.placeholder = g ? "0,24" : "2,7";
  $("#ba-nota").textContent = { EPIRB: "De barco. ", ELT: "De aeronave. ", PLB: "Personal. " }[form.ba_tipo.value] + (g ? "La calcula la propia baliza. Mira en el mensaje si es reciente: puede ser de antes de caer al agua." : "Si el mensaje trae su error esperado, ponlo. Si trae dos posiciones, A y B, sin resolver, calcula primero la más probable y luego la otra.");
};
form.ba_por.addEventListener("change", notaBaliza);
const leerBaliza = () => form.tipo_caso.value !== "baliza" ? null : { tipo: form.ba_tipo.value, por: form.ba_por.value, error95_mn: numero(form.ba_error) };

async function leerSitios() {
  const turno = ++turnoRuta, malos = {}; let otra = false;
  await Promise.all(SITIOS.map(async k => {
    const de = form[k].value.trim(); if (!de) { delete situados[k]; return; }
    if (situados[k]?.de === de) return;
    delete situados[k];
    const r = await fetch("api/sitio?texto=" + encodeURIComponent(de)).catch(() => null), d = await r?.json().catch(() => null);
    if (form[k].value.trim() !== de) return;
    if (d?.tramo) {   // una isla grande: su costa sur, de punta a punta
      const base = k.replace("2", ""); if (k !== base) { malos[k] = `«${de}» es una isla entera: pon un sitio de su costa`; return; }
      if (base === "tr_destino" && d.destinos) { situados[k] = { de, nombre: de, destinos: d.destinos }; form.tr_destino2.value = ""; delete situados.tr_destino2; return; }
      [form[base].value, form[base + "2"].value] = d.tramo; otra = true; return;
    }
    if (r?.ok && d?.destinos && "costa" in d) {   // una costa entera: «Francia», «la península»
      const base = k.replace("2", ""), sale = base === "tr_origen";
      if (k !== base || sale && !d.costa) { malos[k] = sale && !d.costa ? `«${de}» es muy grande: pon de qué puerto salió` : `«${de}» es una costa entera: ponla en la primera casilla`; return; }
      situados[k] = sale ? { de, nombre: d.nombre, costa: d.costa } : { de, nombre: d.nombre, destinos: d.destinos };
      form[base + "2"].value = ""; delete situados[base + "2"]; return;
    }
    if (r?.ok && d) situados[k] = { ...d, de }; else malos[k] = d?.error ?? "GARBÍ no contesta";
  }));
  if (otra) return leerSitios();
  if (turno !== turnoRuta || !esTravesia()) return;
  for (const k of ["tr_origen", "tr_destino"]) {
    const n = $(`[data-nota=${k}]`), mal = malos[k] ?? malos[k + "2"], van = [situados[k], situados[k + "2"]].filter(Boolean);
    n.className = mal ? "mal" : "";
    n.textContent = mal ?? (van.length ? van.map(s => s.costa ? `${s.nombre}: toda la costa por igual. Con el puerto, la zona se reduce mucho` : s.nombre ? `${s.nombre}, ${s.texto}` : s.texto).join(" a ") : "Un sitio, unas coordenadas o un toque en el mapa. Si no se sabe, los dos extremos de la costa.");
  }
  const tramo = k => situados[k]?.costa ? situados[k].costa.map(s => [s.lat, s.lon]) : [situados[k], situados[k + "2"]].filter(Boolean).map(s => [s.lat, s.lon]);
  const varios = situados.tr_destino?.destinos; pintarDestinos(varios);
  if (varios) { const n = $("[data-nota=tr_destino]"); n.className = ""; n.textContent = "Varias derrotas, a partes iguales. Quita las que no encajen."; }
  const o = tramo("tr_origen"), d = varios ? quedan().map(x => x.puntos.map(p => [p.lat, p.lon])) : [tramo("tr_destino")].filter(x => x.length); dibujarRuta({ origen: o, destino: d });
  if (o.length && d.length) ponerGiros(o, d, turno);
  if (o.length && d.length && !resultado) mapa.fitBounds([...o, ...d.flat()], { padding: [50, 50], animate: false });
}
/** La misma ruta, por donde de verdad se puede ir sin cruzar tierra. */
const MENORES = ["velero", "velero a palo seco", "velero desarbolado", "barca con consola", "lancha", "embarcación deportiva", "kayak", "tabla de surf", "windsurf", "kitesurf", "moto de agua", "patín de pedales", "vela ligera"];
/** A qué distancia de la costa se supone que iba: lo elegido o, si no, por el objeto y la eslora. */
function navegaComo() {
  const v = form.tr_navega.value; if (v !== "auto") return v;
  const o = [...document.querySelectorAll('#objetos [aria-pressed="true"]')].map(b => b.dataset.objeto);
  return o.includes("buque a la deriva") ? "altura" : !o.some(x => MENORES.includes(x)) ? "" : eslora() >= 24 ? "altura" : "cabotaje";
}
form.tr_navega.addEventListener("change", () => leerSitios());
async function ponerGiros(o, d, turno) {
  const medio = p => p.length > 2 ? p[p.length >> 1] : [(p[0][0] + p.at(-1)[0]) / 2, (p[0][1] + p.at(-1)[1]) / 2], en = ([la, lo]) => `${la.toFixed(4)}, ${lo.toFixed(4)}`;
  const giros = await Promise.all(d.map(x => fetch(`api/derrota?de=${encodeURIComponent(en(medio(o)))}&a=${encodeURIComponent(en(medio(x)))}&navega=${navegaComo()}`).then(r => r.ok ? r.json() : []).catch(() => [])));
  if (turno !== turnoRuta) return;
  const con = new Map(giros.filter(g => g.length > 1).flat().map(x => [x.nombre, x]));
  pintarRutas(d.length === 1 ? [...con.values()] : []);
  for (const [i, g] of giros.entries()) { const q = g.filter(x => !rutasFuera().includes(x.nombre)); if (q.length && q.length < g.length) giros[i] = [{ ...q[0], parte: 1 }]; }
  if (turno === turnoRuta && esTravesia() && !resultado && giros.some(g => g.length > 1 || g[0]?.giros.length)) dibujarRuta({ origen: o, destino: d, giros: [giros.map(g => g[0]?.giros ?? [])], otras: [giros.map(g => g[1]?.giros ?? null)], pasos: [...new Set(giros.filter(g => g.length > 1).flatMap(g => g.map(x => x.nombre)))], parte: giros[0]?.[1]?.parte });
}
const rutasFuera = () => form.tr_sin.value.split("|").filter(Boolean);
/** Con dos rutas posibles, cuánto mide cada una y qué parte se le da; se puede quitar una, pero no las dos. */
function pintarRutas(dos) {
  const fuera = rutasFuera().filter(n => dos.some(x => x.nombre === n)); form.tr_sin.value = fuera.join("|");
  $("#tr-rutas").replaceChildren(...(dos.length < 2 ? [] : [nodo("p", "Rutas posibles", "apunte"), ...dos.map(x => {
    const l = nodo("label"), c = nodo("input"); c.type = "checkbox"; c.checked = !fuera.includes(x.nombre); c.disabled = c.checked && fuera.length === dos.length - 1;
    c.onchange = () => { form.tr_sin.value = (c.checked ? fuera.filter(n => n !== x.nombre) : [...fuera, x.nombre]).join("|"); leerSitios(); cambio(); };
    l.append(c, ` ${x.nombre[0].toUpperCase() + x.nombre.slice(1)}: ${x.millas} mn` + (fuera.length ? "" : `, ${Math.round(100 * x.parte)} %`)); return l;
  })]));
}
const quitados = () => form.tr_quitados.value.split("|").filter(Boolean), quedan = () => situados.tr_destino.destinos.filter(x => !quitados().includes(x.nombre));
function pintarDestinos(varios) {
  $("#tr-destinos").replaceChildren(...(varios ?? []).map(({ nombre }) => {
    const l = nodo("label"), c = nodo("input"); c.type = "checkbox"; c.checked = !quitados().includes(nombre);
    c.onchange = () => { form.tr_quitados.value = (c.checked ? quitados().filter(x => x !== nombre) : [...quitados(), nombre]).join("|"); leerSitios(); cambio(); };
    l.append(c, " " + nombre); return l;
  }));
}
/** Lo navegado hasta el último contacto: se ve, pero ahí no se busca. */
let previa = null;
/** El tramo de salida, el de destino y las rutas que quería hacer, en discontinuo; continua, por dónde la llevaría el mar. */
function dibujarRuta({ origen, destino, traza, giros, otras, pasos, parte }, texto) {
  capaRuta?.remove(); capaRuta = L.layerGroup().addTo(mapa); marca?.remove(); marca = null;
  if (typeof destino[0]?.[0] === "number") { destino = [destino]; traza = traza && [traza]; }   // un caso guardado antes de haber varios destinos
  const linea = (p, o) => L.polyline(p, { interactive: false, ...o }).addTo(capaRuta);
  if (previa && form.tr_origen.value === previa.origen) linea(previa.puntos, { color: "#55646f", weight: 1.6, dashArray: "1 6", lineCap: "round" });
  if (origen.length && destino.length) {
    const por = (k, i) => giros?.at(k)?.[i] ?? [], otra = (k, i) => otras?.at(k)?.[i], rutas = destino.flatMap((d, i) => [[origen[0], ...por(0, i), d[0]], [origen.at(-1), ...por(-1, i), d.at(-1)],
      ...(otra(0, i) ? [[origen[0], ...otra(0, i), d[0]]] : []), ...(otra(-1, i) ? [[origen.at(-1), ...otra(-1, i), d.at(-1)]] : [])]);
    for (const r of rutas.filter((r, i) => rutas.findIndex(x => `${x}` === `${r}`) === i)) { linea(r, { color: "#fff", weight: 4, opacity: .7 }); const l = linea(r, { color: "#0f4a96", weight: 2, dashArray: "7 6", interactive: !!texto }); if (texto) l.bindTooltip(nodo("span", texto), { className: "ruta-nota" }); }
  }
  // Con dos pasos posibles, el nombre de cada uno a mitad de la parte en que se separan.
  if (pasos?.length === 2 && destino.length === 1) [giros, otras].forEach((g, i) => {
    const q = g?.[0]?.[0]?.[0], o = origen[0], p = q && [q[0] + .14 * (o[0] - q[0]), q[1] + .14 * (o[1] - q[1])]; if (p) L.marker(p, { icon: L.divIcon({ html: nodo("span", pasos[i] + (parte ? ` ·\u00a0${Math.round(100 * (i ? parte : 1 - parte))}\u00a0%` : ""), "paso"), className: "", iconSize: [150, 16], iconAnchor: i ? [-8, 8] : [158, 8] }), interactive: false, keyboard: false }).addTo(capaRuta);
  });
  for (const t of traza ?? []) if (t.length > 1) { linea(t, { color: "#fff", weight: 5, opacity: .8 }); linea(t, { color: "#0f4a96", weight: 3, interactive: true }).bindTooltip("Por dónde la llevarían la corriente y el viento si no corrigiera, saliendo a media hora y a media velocidad", { sticky: true, className: "ruta-nota" }); }
  for (const [p, color, letra] of [[origen, "#dc3c3d", previa && form.tr_origen.value === previa.origen ? "Último contacto" : "Salida"], ...destino.map((d, i) => [d, "#0f4a96", i ? null : "Destino"])]) {
    if (p.length > 1) { linea(p, { color: "#fff", weight: 8 }); linea(p, { color, weight: 5 }); }
    p.forEach((q, i) => { const c = L.circleMarker(q, { radius: 6, color: "#fff", weight: 2, fillColor: color, fillOpacity: 1 }).addTo(capaRuta); if (!i && letra) c.bindTooltip(letra, { permanent: true, direction: "left", offset: [-6, 0], className: "lkp" }); });
  }
}
for (const caja of document.querySelectorAll("[data-sitios]")) {
  const k = caja.dataset.sitios;
  for (const n of k === "tr_origen" ? ["Tipasa", "Argel", "Dellys", "Bugía", "Jijel"] : ["Formentera", "Ibiza", "Cabrera", "Mallorca", "Menorca"]) {
    const b = nodo("button", n); b.type = "button"; b.onclick = () => { form[k].value = n; form[k + "2"].value = ""; if (k === "tr_destino") form.tr_quitados.value = ""; leerSitios(); cambio(); }; caja.append(b);
  }
}
for (const k of SITIOS) { form[k].addEventListener("change", leerSitios); form[k].addEventListener("focus", () => { campoMapa = k; }); }
/** El toque va al campo en el que se está; si no, al primero de los dos obligatorios que falte. */
function tocarTravesia(lat, lon) {
  const k = campoMapa ?? ["tr_origen", "tr_destino"].find(c => !form[c].value.trim()); if (!k) return;
  const uno = (v, ancho, letras) => { const d = Math.round(Math.abs(v) * 600); return `${String(Math.floor(d / 600)).padStart(ancho, "0")} ${(d % 600 / 10).toFixed(1).padStart(4, "0")} ${letras[+(v < 0)]}`; };
  form[k].value = `${uno(lat, 2, "NS")} ${uno(lon, 3, "EW")}`; campoMapa = null; leerSitios(); cambio();
}
function notaSalida() {
  const [a, b] = [form.tr_salida, form.tr_salida2].map(c => c.value ? hora(c.value + "Z") : null);
  const local = c => new Date(c.value + "Z").toLocaleString("es-ES", { timeZone: "Europe/Madrid", weekday: "short", day: "numeric", hour: "2-digit", minute: "2-digit" });
  $("#tr-hora-nota").textContent = !a ? "Con una hora sola, es la exacta. Con dos, cualquiera entre las dos." : `Hora de Baleares: ${local(form.tr_salida)}${b ? ` a ${local(form.tr_salida2)}` : ", hora exacta"}`;
}
for (const c of [form.tr_salida, form.tr_salida2]) c.addEventListener("input", notaSalida);
$("#tr-atajos").addEventListener("click", e => {
  const t = e.target.dataset.tr; if (!t) return;
  const pon = (c, ms) => { c.value = new Date(ms).toISOString().slice(0, 16); }, ahora = Date.now();
  if (t === "anoche") {   // de las 20 h de ayer a las 6 h de hoy, en hora de Baleares
    const h = new Date(ahora).toLocaleString("sv-SE", { timeZone: "Europe/Madrid" }), desfase = Date.parse(h.replace(" ", "T") + "Z") - ahora, dia = Date.parse(h.slice(0, 10) + "T00:00Z") - desfase;
    pon(form.tr_salida, dia - 4 * 36e5); pon(form.tr_salida2, Math.min(dia + 6 * 36e5, ahora));
  } else { const [a, b] = t.split(" "); pon(form.tr_salida, ahora - a * 36e5); pon(form.tr_salida2, ahora - b * 36e5); }
  notaSalida(); cambio();
});
const DESVIO = { incierto: 15, rumbo: 15, gps: 3 }, GOBIERNO = { gps: "Corrige y se ciñe a su ruta.", rumbo: "No corrige: la corriente y el viento también la desvían mientras navega.",
  incierto: "Un tercio va a rumbo sin corregir, otro corrige cada varias horas y otro va a rumbo hasta ver un faro. Es un supuesto, no una medida." };
function notaGobierno() {
  const g = form.tr_gobierno.value; form.tr_desvio.placeholder = DESVIO[g];
  $("#tr-gobierno-nota").textContent = GOBIERNO[g];
}
form.tr_gobierno.addEventListener("change", notaGobierno);
/** Lo que pide el servidor. `tope`: de ahora en adelante aún no ha podido pararse. */
function leerTravesia() {
  const par = k => {
    const n = k === "tr_origen" ? "de dónde salió" : "hacia dónde iba";
    if (!form[k].value.trim()) throw Error("Falta " + n);
    if (situados[k]?.de === form[k].value.trim() && situados[k].costa) return situados[k].costa.map(s => s.texto);
    return [k, k + "2"].filter(c => form[c].value.trim()).map(c => { if (situados[c]?.de !== form[c].value.trim()) throw Error(`No sé situar «${form[c].value.trim()}», ${n}`); return situados[c].texto; });
  };
  const origen = par("tr_origen"), varios = form.tr_destino.value.trim() && situados.tr_destino?.de === form.tr_destino.value.trim() && situados.tr_destino.destinos;
  if (varios && !quedan().length) throw Error("Deja al menos un destino");
  const destino = varios ? quedan().map(x => x.puntos.map(p => p.texto)) : [par("tr_destino")], nombres = varios ? quedan().map(x => x.nombre) : [];
  if (!form.tr_salida.value) throw Error("Falta cuándo salió");
  const v = numero(form.tr_nudos), w = numero(form.tr_nudos2), d = numero(form.tr_desvio);
  return { origen, destino, nombres, salida: [form.tr_salida, form.tr_salida2].filter(c => c.value).map(c => c.value + "Z"),
    nudos: v == null && w == null ? [4, 8] : [v ?? w, w ?? v], desvio: (d ?? DESVIO[form.tr_gobierno.value]) / 100, gobierno: form.tr_gobierno.value, navega: navegaComo(), sin: rutasFuera(), abrigo: !manual, previa: previa && form.tr_origen.value === previa.origen ? previa.puntos : [],
    tope: form.tr_falta.value ? form.tr_falta.value + "Z" : new Date().toISOString(), ...(form.tr_visto.value && { visto: form.tr_visto.value + "Z" }) };
}
/** Una travesía propuesta (las reglas o Claude) -> los campos. */
function rellenarTravesia({ origen, destino, salida, nudos, visto, falta, gobierno, desvio, navega, sin, previa: hecha }) {
  previa = hecha ? { puntos: hecha, origen: origen[0] } : null;
  for (const [k, v] of [["tr_origen", origen], ["tr_destino", destino], ["tr_salida", salida], ["tr_nudos", nudos]]) { form[k].value = v?.[0] ?? ""; form[k + "2"].value = v?.[1] ?? ""; }
  form.tr_visto.value = visto ?? ""; form.tr_falta.value = falta ?? ""; form.tr_gobierno.value = gobierno ?? "incierto"; form.tr_desvio.value = desvio ?? ""; form.tr_navega.value = navega || "auto";
  form.tr_quitados.value = ""; form.tr_sin.value = (sin ?? []).join("|"); ponerTipo("travesia");
}
ponerSentido(haciaAtras()); notaBaliza();
