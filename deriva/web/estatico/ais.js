"use strict";
/* Barcos con AIS frente al cálculo hacia atrás. El fichero se lee en este ordenador; con el caso se guardan los barcos de la zona, en `resultado.ais`. */
const capaAis = L.layerGroup().addTo(mapa);
let turnoAis = 0, zonaAis = "utc", abiertoAis = null;
const TOPE_AIS = 8;

/** Grados y minutos, como en el resto de la app. */
const gradosMin = (la, lo) => [[la, "N", "S", 2], [lo, "E", "W", 3]].map(([v, a, b, n]) => { const m = Math.round(Math.abs(v) * 600); return `${String(Math.floor(m / 600)).padStart(n, "0")}°${cifra(m % 600 / 10, 1).padStart(4, "0")}'${v < 0 ? b : a}`; }).join(" ");
const nubeAis = () => resultado.nube_atras;
const llamado = b => b.nombre ? `${b.nombre}` : `MMSI ${b.id}`;
const haceAis = h => new Date(Date.parse(resultado.nube_atras.t0) - h * 36e5).toISOString();
const cuandoAis = h => utc(haceAis(h), { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" }) + " UTC";
/** Qué quiere decir su sitio dentro de la nube, a esa hora. */
const sitioAis = n => n <= 0.5 ? "por la zona más probable" : n <= 0.9 ? "por la zona amplia" : "rozando la zona amplia";

function ventanaAis() {
  const fin = nubeAis().horas.at(-1), leer = (id, falta) => { const t = $(id)?.value.trim().replace(",", ".") ?? ""; return t ? +t : falta; };
  const [a, b] = [leer("#ais-desde", 0), leer("#ais-hasta", fin)];
  if (!(a >= 0 && b > a && b <= fin)) throw Error(`Pon entre 0 y ${cifra(fin)} horas, de menos a más.`);
  return [a, b];
}
async function cruzarAis() {
  const r = resultado, a = r.ais, turno = ++turnoAis; abiertoAis = null;
  try {
    a.ventana = ventanaAis(); a.fallo = null; a.lista = null; pintarAis();
    const d = await pedir("ais/cruzar", { nube: nubeAis(), barcos: a.barcos, desde_h: a.ventana[0], hasta_h: a.ventana[1] });
    if (turno !== turnoAis || resultado !== r) return;
    a.lista = d.barcos; guardado = false;
  } catch (x) { if (turno !== turnoAis || resultado !== r) return; a.fallo = x.message; a.lista = null; }
  pintarAis();
}
async function traerAis(leyendo, nombre, inventado) {
  // Con otro fichero del mismo caso se mantienen las horas; de un caso a otro, no.
  const r = resultado, turno = ++turnoAis, ventana = r.ais?.ventana ?? [0, nubeAis().horas.at(-1)];
  [$("#ais-desde").value, $("#ais-hasta").value] = ventana.map(v => cifra(v, v % 1 ? 1 : 0));
  r.ais = { leyendo: true, ventana }; pintarAis();
  try {
    const d = await leyendo();
    if (turno !== turnoAis || resultado !== r) return;
    r.ais = { ...d, fichero: nombre, inventado, ventana }; guardado = false;
    if (d.barcos.length) return cruzarAis();
    r.ais.lista = [];
  } catch (x) { if (turno !== turnoAis || resultado !== r) return; r.ais = { fallo: x.message, ventana }; }
  pintarAis();
}
function leerAis(f) {
  const n = nubeAis(), t0 = Date.parse(n.t0), plano = m => m.flat();
  const [la, lo] = [plano(n.lat), plano(n.lon)], extremo = (v, c) => v.reduce((a, b) => c(a, b));
  const q = new URLSearchParams({ desde: new Date(t0 - n.horas.at(-1) * 36e5).toISOString(), hasta: n.t0, zona: zonaAis,
    sur: extremo(la, Math.min), norte: extremo(la, Math.max), oeste: extremo(lo, Math.min), este: extremo(lo, Math.max) });
  traerAis(async () => {
    const r = await fetch("api/ais/leer?" + q, { method: "POST", headers: { "Content-Type": "application/octet-stream" }, body: f }).catch(() => { throw Error("No hay conexión con el motor. ¿Sigue abierto?"); });
    const d = await r.json().catch(() => ({})); if (!r.ok) throw Error(d.error || "No se ha podido leer el fichero."); return d;
  }, f.name, false);
}
$("#ais-desde").onchange = $("#ais-hasta").onchange = cruzarAis;
$("#fichero-ais").onchange = e => { const f = e.target.files[0]; e.target.value = ""; if (f) leerAis(f); };

function pintarAis() {
  const caja = $("#ais"), cuerpo = $("#ais-cuerpo"), a = resultado?.ais; capaAis.clearLayers();
  caja.hidden = !resultado?.nube_atras; if (caja.hidden) return;
  const p = (t, clase) => nodo("p", t, clase), partes = [], boton = (t, f, clase) => { const b = nodo("button", t, clase); b.type = "button"; b.onclick = f; return b; };
  caja.querySelector("summary").textContent = a?.lista ? `Barcos con AIS: ${a.lista.length ? `${a.lista.length} por la zona` : "ninguno por la zona"}` : "Barcos con AIS";
  // Quieta en la página: rehacerla borraría lo que se está escribiendo.
  $("#ais-ventana").hidden = !a?.barcos?.length;
  if (a?.barcos?.length && !a.fallo) for (const [id, v] of [["#ais-desde", a.ventana[0]], ["#ais-hasta", a.ventana[1]]]) if (document.activeElement !== $(id)) $(id).value = cifra(v, v % 1 ? 1 : 0);
  if (a?.inventado) partes.push(p("Barcos inventados, para probar. No son reales.", "pasa"));
  if (a?.leyendo) { cuerpo.replaceChildren(p("Leyendo el fichero…")); return; }
  if (a?.barcos?.length) {
    if (!a.lista && !a.fallo) partes.push(p("Cruzando…"));
  }
  if (a?.fallo) { const f = p(a.fallo, "fallo"); f.setAttribute("role", "alert"); partes.push(f); }
  if (a?.lista) {
    if (!a.lista.length) partes.push(p(`Ninguno de los ${cifra(a.total)} barcos del fichero coincide en sitio y hora.`));
    const ol = nodo("ol", null, "ais-lista");
    for (const b of a.lista.slice(0, TOPE_AIS)) {
      const li = nodo("li"), x = boton(null, () => verAis(b));
      x.setAttribute("aria-pressed", abiertoAis === b.id);
      const barra = nodo("i"); barra.style.width = Math.max(b.relativa * 100, 2) + "%";
      x.append(nodo("b", llamado(b)), nodo("small", [b.tipo, `pasó ${sitioAis(b.nivel)} hace ${cifra(b.hace_h, b.hace_h < 10 ? 1 : 0)} h`].filter(Boolean).join(" · ")), barra);
      li.append(x); ol.append(li);
      if (abiertoAis === b.id) {
        const d = nodo("div", null, "ais-detalle"), pos = nodo("p", "Punto de más coincidencia: ");
        pos.append(nodo("b", cuandoAis(b.hace_h)), `, en ${gradosMin(b.lat, b.lon)}`); d.append(pos, p(b.dentro_h >= 0.3 ? `Estuvo ${cifra(b.dentro_h, 1)} h dentro de la zona amplia de cada hora${b.parado ? ", parado o casi" : ""}.` : "Pasó muy poco rato por la zona."));
        for (const [de, a_] of b.huecos.slice(0, 3)) d.append(p(`Sin señal del ${cuandoAis(de)} al ${cuandoAis(a_)}: no se sabe por dónde fue.`, "pasa"));
        d.append(p(`MMSI ${b.id}`)); li.append(d); dibujarAis(b);
      }
    }
    if (a.lista.length) partes.push(ol);
    if (a.lista.length > TOPE_AIS) partes.push(p(`Y ${a.lista.length - TOPE_AIS} más, con menos coincidencia.`));
    if (a.lista.length && a.ventana[1] - a.ventana[0] > 48) partes.push(p("Estrecha las horas en el agua si puedes: es lo que más acerca al barco bueno.", "pasa"));
    partes.push(p("Dice a quién preguntar, no quién fue. Muchas embarcaciones pequeñas no llevan AIS y no salen aquí.", "nota-frio"));
    if (a.avisos?.length && !a.inventado) partes.push(...a.avisos.map(t => p(t, "pasa")));
  }
  if (!a?.barcos) partes.push(p("Carga el histórico AIS de la zona y GARBÍ busca qué barcos pasaron por donde pudo estar, a la misma hora."));
  const zona = nodo("label", "Horas del fichero "), s = nodo("select"); s.append(new Option("en UTC", "utc"), new Option("en hora local", "local")); s.value = zonaAis; s.onchange = () => { zonaAis = s.value; }; zona.append(s);
  const fila = nodo("div", null, "ais-botones");
  fila.append(boton(a?.barcos ? "Cargar otro fichero" : "Cargar fichero AIS", () => $("#fichero-ais").click()));
  if (accion.simulacion) fila.append(boton("Probar con barcos inventados", () => traerAis(() => pedir("ais/inventados", nubeAis()), "inventados", true)));
  partes.push(zona, fila);
  if (a?.barcos && !a.inventado) partes.push(p(`${a.fichero}: ${cifra(a.total)} barcos a esas horas, ${cifra(a.barcos.length)} cerca`));
  cuerpo.replaceChildren(...partes);
}
/** El barco, sobre la zona de la hora más cercana a cuando pasó. */
function verAis(b) {
  if (abiertoAis === b.id) { abiertoAis = null; return pintarAis(); }
  abiertoAis = b.id;
  const lejos = h => Math.abs(Math.abs(h.horas) - b.hace_h);
  elegido = resultado.horizontes.reduce((m, h, i, t) => lejos(h) < lejos(t[m]) ? i : m, 0);
  mostrar(false);
  volar([resultado.lkp, [b.lat, b.lon], ...resultado.horizontes[elegido].zonas.flatMap(z => z.vertices)]);
}
function dibujarAis(b) {
  let tramo = [], antes = null; const tramos = [tramo];
  for (const [t, la, lo] of b.traza) { if (antes && t - antes > 1800) tramos.push(tramo = []); tramo.push([la, lo]); antes = t; }
  for (const [color, weight] of [["#fff", 5], ["#d8590b", 2.5]]) L.polyline(tramos, { color, weight, interactive: false }).addTo(capaAis);
  L.circleMarker([b.lat, b.lon], { radius: 7, color: "#fff", weight: 2.5, fillColor: "#d8590b", fillOpacity: 1, interactive: false }).addTo(capaAis);
  const e = nodo("span", `${llamado(b)} · ${utc(haceAis(b.hace_h), { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" })}`, "etiqueta-ais");
  L.marker([b.lat, b.lon], { icon: L.divIcon({ html: e, className: "", iconSize: [300, 36], iconAnchor: [313, -4] }), interactive: false, zIndexOffset: 1600 }).addTo(capaAis);
}
