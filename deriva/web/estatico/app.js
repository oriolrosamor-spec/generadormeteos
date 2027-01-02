"use strict";
const $ = s => document.querySelector(s);
const form = $("#caso");
const ESTILO = {
  amplia: { color: "#16222b", weight: 1.2, fill: false },
  prioritaria: { color: "#16222b", weight: 2.4, fill: false },
  iamsar: { color: "#6a4ce2", weight: 1.6, dashArray: "7 5", fill: false },
};
const CAPAS = { celdas: "Mapa de probabilidad", curvas: "Curvas de nivel", porcentajes: "% de probabilidad en números", particulas: "Partículas (Monte Carlo)",
  prioritaria: "Zona prioritaria", amplia: "Zona amplia", iamsar: "Área IAMSAR", datums: "Tres dátums", superficie: "Superficie en mn²", combinaciones: "Centro según cada combinación",
  trackline: "Línea de deriva y ruta", anillos: "Anillos de distancia al LKP", viento: "Viento", corriente: "Corriente" };
const GRUPOS = { "Probabilidad": ["celdas", "curvas", "porcentajes", "particulas"], "Zonas": ["prioritaria", "amplia", "iamsar", "datums", "superficie", "combinaciones"], "Deriva": ["trackline", "anillos"], "Mar": ["viento", "corriente"] };
const OPCIONALES = ["porcentajes", "particulas", "superficie", "anillos"];  // apagadas hasta que se piden
const vista = { ocultas: [], pedidas: [], sarExt: false, anchoDer: null, opacidad: 80, detalle: "fino", ritmo: "1", menuFuera: false, pliegues: {}, mapa: null, ...ajustes.leer("garbi-vista", {}) };  // cómo se ve, de una sesión a otra
const recordarVista = d => { Object.assign(vista, d); ajustes.guardar("garbi-vista", vista); };
const visibles = new Set(Object.keys(CAPAS).filter(c => OPCIONALES.includes(c) ? vista.pedidas.includes(c) : !vista.ocultas.includes(c)));
let limpio = false;  // mapa sin símbolos: solo el caso
const seVen = c => visibles.has(c) && !limpio;
/** Quita o pone una capa del caso, se pulse donde se pulse. */
function ponerVisible(c, si) {
  si ? visibles.add(c) : visibles.delete(c);
  recordarVista({ ocultas: Object.keys(CAPAS).filter(x => !visibles.has(x) && !OPCIONALES.includes(x)), pedidas: OPCIONALES.filter(x => visibles.has(x)) });
  if (si && limpio && DEL_CASO.includes(c)) limpiarMapa(false);
  casillasCaso(); dibujar(resultado.horizontes[elegido]); if (plan) mover();
}
let modo = null, numeroCaso = 0, guardado = true;  // «emergencia» o «simulacion»; cada caso nuevo cambia de número
let resultado = null, elegido = 0, marca = null, detalle = vista.detalle, opacidad = vista.opacidad / 100, en3d = false;

const nodo = (tipo, texto, clase) => {
  const n = document.createElement(tipo);
  if (texto != null) n.textContent = texto;
  if (clase) n.className = clase;
  return n;
};
const cifra = (v, d = 0) => v.toLocaleString("es-ES", { minimumFractionDigits: d, maximumFractionDigits: d });
const porcentaje = v => `${cifra(v * 100)} %`;
/** POC, POD y POS: ninguna búsqueda garantiza el 100 %. */
const aCien = v => v > .99 ? "> 99 %" : `${cifra(v * 100, 1)} %`;

/* ---------- Mapa ---------- */
const mapa = L.map("mapa", { preferCanvas: true }).setView([39.4, 2.6], 8);
const ign = L.tileLayer("https://www.ign.es/wmts/ign-base?layer=IGNBaseTodo&style=default&tilematrixset=GoogleMapsCompatible" +
  "&Service=WMTS&Request=GetTile&Version=1.0.0&Format=image/jpeg&TileMatrix={z}&TileCol={x}&TileRow={y}",
  { maxZoom: 17, attribution: "© Instituto Geográfico Nacional" });
/* La carta electrónica oficial. Licencia del IHM: uso no comercial y citando la fuente. */
const carta = L.tileLayer("https://ideihm.covam.es/ihmcache/wmts?service=WMTS&request=GetTile&version=1.0.0&layer=RasterENC&style=default" +
  "&tilematrixset=googlemapscompatible&TileMatrix={z}&TileRow={y}&TileCol={x}&format=image/png",
  { maxZoom: 17, attribution: "Carta: © Instituto Hidrográfico de la Marina, no válida para navegar" });
const relieve = L.tileLayer("https://tiles.emodnet-bathymetry.eu/2020/baselayer/web_mercator/{z}/{x}/{y}.png", { maxZoom: 17, maxNativeZoom: 12, attribution: "Relieve: © EMODnet Bathymetry" });
const marino = L.tileLayer("https://tiles.openseamap.org/seamark/{z}/{x}/{y}.png",
  { maxZoom: 17, zIndex: 2, attribution: "© OpenSeaMap, de referencia" }).addTo(mapa);
const escala = L.control.scale({ imperial: false, maxWidth: 120 });
escala._updateMetric = function (metros) {
  const mn = metros / 1852, n = mn >= 1 ? this._getRoundNum(mn) : this._getRoundNum(mn * 10) / 10;
  this._updateScale(this._mScale, `${cifra(n, n < 1 ? 1 : 0)} mn`, n / mn);
};
escala.addTo(mapa);
const capa = L.layerGroup().addTo(mapa);
mapa.createPane("caso").style.zIndex = 390;   // lo que se puede tapar fuera de la zona SAR: debajo de las unidades y de los dibujos

function marcar(lat, lon) {
  marca?.remove();
  marca = L.circleMarker([lat, lon], { radius: 7, color: "#fff", weight: 2, fillColor: "#dc3c3d", fillOpacity: 1 })
    .bindTooltip("LKP", { permanent: true, direction: "left", offset: [-6, 0], className: "lkp" }).addTo(mapa);
}
mapa.on("click", e => {
  if (cerrarConToque()) return;
  if (editor) return;  // soltar un asa de la zona no es elegir posición
  if (herramienta) return tocarUtil(e);
  if (resultado && !(campoMapa && esTravesia() && !form.hidden)) return abrirFicha(e.latlng.wrap());  // con zonas en pantalla, un toque pregunta; no cambia el caso
  if (form.hidden) return;  // sin el formulario a la vista, un toque en el mapa no puede cambiar el caso
  const { lat, lng } = e.latlng.wrap();
  if (esTravesia()) return tocarTravesia(lat, lng);
  const uno = (v, ancho, letras) => {
    const d = Math.round(Math.abs(v) * 600);
    return `${String(Math.floor(d / 600)).padStart(ancho, "0")} ${(d % 600 / 10).toFixed(1).padStart(4, "0")} ${letras[+(v < 0)]}`;
  };
  form.posicion.value = `${uno(lat, 2, "NS")} ${uno(lng, 3, "EW")}`;
  leerPosicion(false);
  cambio();
});

/* ---------- Formulario ---------- */
let turnoPosicion = 0;
async function leerPosicion(mover) {
  const nota = $("#posicion-nota"), texto = form.posicion.value.trim(), turno = ++turnoPosicion;
  nota.className = "";
  if (!texto) { nota.textContent = "Escríbela o pulsa en el mapa."; marca?.remove(); marca = null; return; }
  const r = await fetch("api/posicion?texto=" + encodeURIComponent(texto)).catch(() => null);
  const d = await r?.json().catch(() => null);
  if (turno !== turnoPosicion || !d) return;
  if (!r.ok) { nota.textContent = d.error; nota.className = "mal"; marca?.remove(); marca = null; return; }
  nota.textContent = d.texto;
  marcar(d.lat, d.lon);
  if (mover) mapa.setView([d.lat, d.lon], Math.max(mapa.getZoom(), 9), { animate: false });
}
form.posicion.addEventListener("change", () => leerPosicion(true));

function notaHora() {
  const t = new Date(form.hora.value + "Z");
  $("#hora-nota").textContent = isNaN(t) ? "" : "Hora peninsular y Baleares: " + t.toLocaleString("es-ES",
    { timeZone: "Europe/Madrid", weekday: "short", day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" });
}
const ponerHora = horas => { form.hora.value = new Date(Date.now() - horas * 36e5).toISOString().slice(0, 16); notaHora(); };
$("#atajos-hora").addEventListener("click", e => {
  if (e.target.dataset.h) { ponerHora(+e.target.dataset.h); cambio(); }
});
form.hora.addEventListener("input", notaHora);

function boton(nombre, texto, pulsado) {
  const b = nodo("button", texto);
  b.type = "button"; b.dataset.objeto = nombre; b.setAttribute("aria-pressed", pulsado);
  $("#objetos").append(b);
}
const FRECUENTES = { "persona": "Persona", "persona con chaleco, consciente": "Persona con chaleco", "balsa con lastre": "Balsa",
  "kayak": "Kayak", "tabla de surf": "Tabla", "lancha": "Lancha", "patera": "Patera", "velero": "Velero", "pesquero": "Pesquero" };
for (const [n, t] of Object.entries(FRECUENTES)) boton(n, t, n === "persona");
/* «Persona» viene puesta; lo primero que se elige la cambia. Después, se suman. */
let objetoDeSerie = true;
const quitarDeSerie = b => { if (objetoDeSerie && b.dataset.objeto !== "persona") $("#objetos [data-objeto=persona]").setAttribute("aria-pressed", false); objetoDeSerie = false; };
$("#objetos").addEventListener("click", e => {
  const b = e.target.closest("button"); if (!b) return; quitarDeSerie(b);
  b.setAttribute("aria-pressed", b.getAttribute("aria-pressed") !== "true"); if (b.dataset.objeto === "patera" && b.getAttribute("aria-pressed") === "true" && !form.posicion.value.trim() && !haciaAtras()) ponerTipo("travesia"); cambio();
});
/** La eslora solo se pregunta si se busca un barco: con ella se sabe a qué distancia se ve. */
const CON_ESLORA = /lancha|patera|embarcación|barca|moto|pesquero|velero|vela |buque/;
const verEslora = () => { const n = document.querySelectorAll('#objetos [aria-pressed="true"]').length, x = $("#objetos-nota"); x.hidden = n < 2; x.textContent = `Se calculan los ${n}, cada uno con su deriva. Para quitar uno, púlsalo.`;
  $("#caja-eslora").hidden = ![...document.querySelectorAll('#objetos [aria-pressed="true"]')].some(b => CON_ESLORA.test(b.dataset.objeto)); };
const eslora = () => { const v = +form.eslora.value.trim().replace(",", "."); return !$("#caja-eslora").hidden && v > 0 && v <= 400 ? v : null; };
new MutationObserver(verEslora).observe($("#objetos"), { subtree: true, childList: true, attributes: true, attributeFilter: ["aria-pressed"] });
fetch("api/objetos").then(r => r.json()).then(d => {
  const grupo = (titulo, lista) => {
    const g = document.createElement("optgroup"); g.label = titulo;
    for (const [v, t] of lista) g.append(new Option(t, v));
    $("#otro").append(g);
  };
  for (const [titulo, nombres] of d.grupos) grupo(titulo, nombres.filter(n => !(n in FRECUENTES)).map(n => [n, n[0].toUpperCase() + n.slice(1)]));
}).catch(() => {});
$("#otro").addEventListener("change", e => {
  const o = e.target.selectedOptions[0];
  if (o.value) {
    const ya = [...document.querySelectorAll("#objetos button")].find(b => b.dataset.objeto === o.value);
    if (!ya) boton(o.value, o.text, true);
    const b = ya ?? $("#objetos").lastElementChild; quitarDeSerie(b); b.setAttribute("aria-pressed", true);
  }
  e.target.value = "";
});

const etiqueta = c => c.getAttribute("aria-label") || c.closest("label")?.firstChild.textContent.trim() || c.name;
function numero(campo) {
  const t = campo.value.trim().replace(",", ".");
  if (!t) return null;
  if (!/^-?\d+(\.\d+)?$/.test(t)) throw Error(`${etiqueta(campo)}: «${campo.value}» no es un número`);
  return +t;
}
function flujo(cual) {
  const [d, v] = [numero(form[cual + "_dir"]), numero(form[cual + "_kt"])];
  if (d == null && v == null) return null;
  if (v === 0) return [d ?? 0, 0];
  if (d == null || v == null) throw Error(`Falta la ${d == null ? "dirección" : "velocidad"} ${cual === "viento" ? "del viento" : "de la corriente"}`);
  return [d, v];
}
/* ---------- Quién elige los parámetros ---------- */
let manual = false, turnoElige = 0;
/** En AUTOMÁTICO lo escrito a mano no se borra, pero no cuenta. */
const cuenta = c => manual || !c.closest(".solo-manual");
const CAMPO = { combinar: "#fuentes", abatimientos: "[name=ab1_0]" }, campoDe = k => $(CAMPO[k] ?? `[name=a_${k}]`);
function elige(quien) {
  manual = quien === "manual"; form.dataset.elige = manual ? "manual" : "ia";
  for (const b of $("#eleccion").children) b.setAttribute("aria-pressed", b.dataset.elige === form.dataset.elige);
}
elige("ia");
$("#eleccion").addEventListener("click", async e => {
  const b = e.target.closest("button"); if (!b || b.dataset.elige === form.dataset.elige) return;
  // Si no hay nada escrito a mano, el resultado que se ve sigue valiendo.
  const pide = () => { try { return JSON.stringify(leerCaso()); } catch { return ""; } }, antes = pide();
  elige(b.dataset.elige); if (pide() !== antes) cambio();
  if (!manual) return;
  $("#parametros").open = true;
  if (resultado?.parametros) return marcarParametros(resultado.parametros);
  // Sin caso calculado, se pregunta qué recomienda; si aún faltan datos, saldrá al calcular.
  const turno = ++turnoElige;
  try {
    const r = await fetch("api/recomendar", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(leerCaso()) });
    if (r.ok && turno === turnoElige) marcarParametros(await r.json());
  } catch { /* falta la posición o la hora */ }
});
/** Junto a cada campo, la luz de lo puesto y lo recomendado. */
function marcarParametros(fichas) {
  for (const m of form.querySelectorAll(".consejo")) m.remove();
  for (const f of fichas) {
    const c = campoDe(f.clave); if (!c) continue;
    if (c.tagName === "INPUT" && f.clave !== "abatimientos") c.placeholder = f.recomendado;
    const m = nodo("small", null, "consejo"); m.dataset.campo = f.clave;
    m.append(nodo("b", LUZ[f.luz], "luz " + f.luz), f.a_mano && f.luz !== "buena" ? ` Recomendado: ${f.recomendado}. ${f.motivo}` : ` ${f.valor}. ${f.motivo}`);
    (c.closest(".tres") ?? c).after(m);
  }
}
/** Lo que se ha usado en el caso, con su porqué en una línea. */
function pintarParametros() {
  const fichas = resultado.parametros ?? [], ver = fichas.filter(f => f.principal), mias = fichas.filter(f => f.a_mano).length;
  $("#elegidos").hidden = !ver.length;
  $("#elegidos > summary").textContent = mias ? `Parámetros: ${mias} a mano, el resto de GARBÍ` : "Parámetros elegidos por GARBÍ";
  $("#elegidos-lista").replaceChildren(...ver.map(f => {
    const p = nodo("p"); p.append(nodo("b", LUZ[f.luz], "luz " + f.luz), ` ${f.nombre}: `, nodo("b", f.valor), nodo("small", (f.a_mano && f.luz !== "buena" ? `Recomendado: ${f.recomendado}. ` : "") + f.motivo));
    return p;
  }));
  if (manual) marcarParametros(fichas);
}
form.addEventListener("input", e => e.target.closest("label, .campo")?.querySelector(".consejo .luz")?.remove());  // hasta recalcular no se sabe
function leerCaso() {
  const ruta = esTravesia() ? leerTravesia() : null;
  if (!ruta && !form.posicion.value.trim()) throw Error(haciaAtras() ? "Falta la posición del hallazgo" : "Falta la última posición conocida");
  if (!ruta && !form.hora.value) throw Error("Falta la hora");
  const objetos = [...document.querySelectorAll('#objetos [aria-pressed="true"]')].map(b => b.dataset.objeto);
  if (!objetos.length) throw Error("Elige al menos un objeto");
  const ajustes = {};
  for (const c of form.querySelectorAll('[name^="a_"]')) {
    const v = c.value.trim(); if (!v || !cuenta(c)) continue;
    const tipo = c.dataset.tipo;
    ajustes[c.name.slice(2)] = tipo === "si" ? true : tipo === "t" ? v : tipo === "metodos" ? v.split(" ")
      : tipo === "pct" ? numero(c) / 100
      : tipo === "lista" ? v.split(/[\s;]+/).map(x => {
          const n = +x.replace(",", ".").replace(/^\+|h$/gi, "");
          if (!(n > 0)) throw Error(`Horizontes: «${x}» no es un número de horas`);
          return n;
        })
      : numero(c);
  }
  const cada = manual ? numero(form.cada_min) : null;
  if (cada != null) {
    // Pasos calculados de verdad hasta el último horizonte escrito; sin horizontes, 6 h.
    const fin = Math.max(...(ajustes.horizontes_h ?? [6])) * 60, n = fin / cada;
    if (!(cada >= 5) || n > 72) throw Error("Salida cada: mínimo 5 minutos y como mucho 72 pasos hasta el último horizonte");
    ajustes.horizontes_h = [...Array.from({ length: Math.ceil(n) - 1 }, (_, i) => (i + 1) * cada / 60), fin / 60];
  }
  const abatimientos = !manual ? [] : [1, 2].map(f => [0, 1, 2].map(i => numero(form[`ab${f}_${i}`]))).filter(f => f.some(x => x != null));
  if (abatimientos.some(f => f[0] == null)) throw Error("Abatimiento: falta el multiplicador");
  if (abatimientos.length) ajustes.abatimientos = abatimientos.map(f => f.map(x => x ?? 0));
  const utc = v => v ? v + "Z" : null;
  const sola = ruta || haciaAtras();   // hacia atrás se parte de una sola hora y posición
  return { posicion: ruta ? ruta.origen[0] : form.posicion.value, hora: ruta ? ruta.salida[0] : utc(form.hora.value), travesia: ruta, baliza: leerBaliza(), objetos, viento: manual ? flujo("viento") : null, corriente: manual ? flujo("corriente") : null, elegir: true,
    hora_hasta: sola ? null : utc(form.hora_hasta.value), posicion_hasta: sola ? null : form.posicion_hasta.value.trim() || null, ajustes, combinar: manual ? $("#fuentes").value : "auto", experiencia };
}

/* ---------- Semáforo de fuentes ---------- */
const NOTAS = { fiable: "Fiable", normal: "Sin opinión", dudosa: "Dudosa", no_usar: "No usar" };
const LUZ = { buena: "●", regular: "▲", mala: "■" };
const luzDe = l => nodo("b", `${LUZ[l]} ${l[0].toUpperCase()}${l.slice(1)}`, "luz " + l);
/* LED del título: lo peor entre lo que ha llegado y, con un caso calculado, la calidad de lo que ha usado. */
const LED = { negro: "sin datos recibidos", rojo: "faltan datos esenciales", naranja: "datos limitados", amarillo: "disponibilidad o calidad parcial", verde: "datos al día" };
const COLORES_LED = Object.keys(LED);
let recibido = { led: "negro", texto: "Comprobando" };
function pintarLed() {
  const peores = ["viento", "corriente"].flatMap(m => {
    const usadas = (resultado?.calidad ?? []).filter(f => f.magnitud === m && f.usada).map(f => f.luz);
    return !usadas.length || usadas.includes("buena") ? [] : [{ magnitud: m, led: usadas.includes("regular") ? "amarillo" : "naranja" }];
  });
  const led = COLORES_LED[Math.min(COLORES_LED.indexOf(recibido.led), ...peores.map(x => COLORES_LED.indexOf(x.led)))];
  const texto = [recibido.texto, ...peores.map(x => `Calidad ${x.led === "naranja" ? "baja" : "media"} de ${x.magnitud === "viento" ? "el viento" : "la corriente"} en este caso`.replace("de el", "del"))].filter(Boolean).join(". ");
  const b = $("#led"); b.dataset.led = led; b.title = `Estado de los datos: ${LED[led]}${texto ? `. ${texto}` : ""}`; b.setAttribute("aria-label", b.title);
  const punto = nodo("i", null, "led"); punto.dataset.led = led;
  $("#estado-resumen").replaceChildren(punto, nodo("b", LED[led][0].toUpperCase() + LED[led].slice(1)), ...(texto ? [nodo("small", texto)] : []));
}
$("#led").onclick = () => { verPanel("capas"); $("#pliegue-mar").open = true; $("#estado-datos").scrollIntoView({ block: "start" }); };
async function pintarEstado() {
  try {
    const r = await fetch("/api/estado");
    if (!r.ok) throw new Error(r.status);
    const { fuentes, faltan, led } = await r.json(), tarde = fuentes.filter(f => f.luz !== "buena").length;
    recibido = { led, texto: [faltan.length ? `Sin datos de ${faltan.join(" ni de ")}: introducir manualmente` : "", tarde ? `${tarde} de ${fuentes.length} fuentes con retraso o sin respuesta` : ""].filter(Boolean).join(". ") };
    pintarLed();
    $("#estado-lista").replaceChildren(...fuentes.map(f => {
      const d = nodo("div", null, "fuente"), cab = nodo("p");
      cab.append(luzDe(f.luz), ` ${f.magnitud} · ${f.nombre}`);
      d.append(cab, nodo("small", f.motivo + (f.hasta ? ` · llega al ${f.hasta.slice(8, 10)}/${f.hasta.slice(5, 7)} ${f.hasta.slice(11, 16)} UTC` : "")));
      return d;
    }));
    pintarLuces(fuentes);
  } catch { recibido = { led: "negro", texto: "No se ha podido comprobar el estado" }; pintarLed(); }
}
let experiencia = {};
try {
  const guardada = Object.entries(ajustes.leer("deriva-fuentes", {}));
  experiencia = Object.fromEntries(guardada.filter(([, v]) => v in NOTAS));
} catch { /* sin valoración guardada */ }
function pintarCalidad() {
  const { calidad, sugerencia } = resultado; pintarLed();
  $("#sugerencia").replaceChildren(...sugerencia.textos.map(t => nodo("p", t)));
  if (sugerencia.combinar && manual) {
    const b = nodo("button", "Combinar y recalcular"); b.type = "button";
    b.onclick = () => { $("#fuentes").value = "todo"; cambio(); form.requestSubmit(); };
    $("#sugerencia").append(b);
  }
  $("#calidad").replaceChildren(...["viento", "corriente"].flatMap(m => {
    const suyas = calidad.filter(f => f.magnitud === m);
    if (!suyas.length) return [];
    return [nodo("h4", m === "viento" ? "Viento" : "Corriente"), ...suyas.map(f => {
      const d = nodo("div", null, "fuente"), s = document.createElement("select");
      const cab = nodo("p"); cab.append(nodo("b", `${LUZ[f.luz]} ${f.luz[0].toUpperCase()}${f.luz.slice(1)}`, "luz " + f.luz), ` ${f.nombre}${f.usada ? " · en uso" : ""}`);
      if (f.acierto) cab.append(nodo("span", ` · acierta ${f.acierto} de cada 100`));
      for (const [v, t] of Object.entries(NOTAS)) s.append(new Option(t, v));
      s.value = f.experiencia; s.setAttribute("aria-label", `Tu experiencia con ${f.nombre}, ${m}`);
      s.onchange = () => {
        experiencia[f.clave] = s.value; cambio();
        ajustes.guardar("deriva-fuentes", experiencia);
      };
      d.append(cab, nodo("small", f.motivos.join(" · ")));
      if (f.experiencia) d.append(s);  // una boya no se valora: solo contrasta
      return d;
    })];
  }));
}

const error = t => { $("#error").textContent = t || ""; $("#error").hidden = !t; };
let calculando = false, version = 0;
function cambio() { version++; error(); if (resultado) $("#viejo").hidden = false; }
form.addEventListener("input", e => { if (e.target.id !== "hipotesis") cambio(); });  // lo escrito ahí no cuenta hasta pulsar Interpretar

form.addEventListener("submit", async e => {
  e.preventDefault();
  if (calculando) return;
  let caso;
  error();
  if (esTravesia()) { await leerSitios(); if (calculando) return; }   // recién escritos, puede que aún no estén situados
  try { caso = leerCaso(); } catch (x) { return error(x.message); }
  const b = $("#calcular"), t0 = Date.now(), deEsta = version, deCaso = numeroCaso;
  calculando = b.disabled = true;
  const reloj = setInterval(() => { b.textContent = `Calculando… ${Math.round((Date.now() - t0) / 1000)} s`; }, 250);
  try {
    const r = await fetch("api/calcular", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(caso) })
      .catch(() => { throw Error("No hay conexión con el motor. ¿Sigue abierto?"); });
    const d = await r.json().catch(() => ({}));
    if (deCaso === numeroCaso) {  // si no, ya se ha empezado otro caso
      if (!r.ok) throw Error(d.error || "El cálculo ha fallado. Revisa los datos y prueba otra vez.");
      resultado = d; resultado.pedido = caso; guardado = false;
      planNuevoCaso();
      // Con salida cada pocos minutos interesa el final: desde ahí la barra recorre todos los pasos.
      elegido = d.horizontes.length > 10 ? d.horizontes.length - 1 : Math.min(elegido, d.horizontes.length - 1);
      // Si se tocó algo mientras calculaba, el resultado ya nace viejo.
      $("#viejo").hidden = deEsta === version;
      derechaCerrada = false; mostrar(true); acomodar(); pedirFrio(); sugerirUnidades();
      if (matchMedia("(max-width: 760px)").matches) $("main").scrollIntoView({ behavior: "smooth" });
    }
  } catch (x) { if (deCaso === numeroCaso) error(x.message); }
  clearInterval(reloj);
  calculando = b.disabled = false; b.textContent = "Calcular zonas";
});

/* ---------- Resultado ---------- */
const utc = (iso, op) => new Date(iso).toLocaleString("es-ES", { timeZone: "UTC", ...op });

function mostrar(encuadrar) {
  const h = resultado.horizontes[elegido];
  $("#vacio").hidden = true; $("#lleno").hidden = false;
  hayResultado();
  pintarHorizontes();
  mapa.invalidateSize();
  $("#titulo").textContent = `${h.etiqueta} · ${utc(h.instante, { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" })} UTC`;
  const dato = (nombre, sentido, [dir, kt], dec) => {
    const p = nodo("p", `${nombre} en la zona: `);
    p.append(nodo("b", kt < 0.05 ? "nulo" : `${sentido} ${String(Math.round(dir) % 360).padStart(3, "0")}° · ${cifra(kt, dec)} kt`));
    return p;
  };
  $("#ambiente").replaceChildren(dato("Viento", "desde", h.viento, 0), dato("Corriente", "hacia", h.corriente, 1),
    ...(resultado.derrota ? [resultado.travesia ? plegado("Qué se supone de la travesía", resultado.derrota) : nodo("p", resultado.derrota, "supuesto")] : []));
  $("#de-donde").replaceChildren(...["Viento", "Corriente"].map(n => nodo("p", `${n}: ${resultado.fuentes[n]}`)));
  $("#zonas").replaceChildren(...h.zonas.map(tarjeta));
  const textos = [...resultado.avisos];
  if (h.combinaciones.length) textos.push(`${h.combinaciones.length} combinaciones: sus centros se separan hasta ${cifra(h.separacion, 1)} mn a las ${h.etiqueta}.`);
  if (h.varadas >= 0.005 && elegido < resultado.horizontes.length - 1) textos.unshift(`${porcentaje(h.varadas)} de la probabilidad ${h.etiqueta.startsWith("-") ? "estaba pegada a la costa" : "está ya en la costa"} a las ${h.etiqueta}.`);
  $("#avisos").replaceChildren(...(textos.length ? [pliegueAvisos("avisos", textos)] : []));
  pintarCalidad(); pintarParametros(); pintarFrio(); pintarInformeDeriva(); pintarAis();
  const hay = new Set([...(h.combinaciones.length ? ["combinaciones"] : []), "viento", "corriente", "trackline", "anillos", ...h.zonas.map(z => z.capa), ...(h.zonas.length ? ["superficie"] : []), ...(resultado.datums?.length ? ["datums"] : []),
    ...(h.celdas.length ? ["celdas"] : []), ...(h.relieve ? ["curvas", "porcentajes"] : []), ...(resultado.particulas ? ["particulas"] : [])]);
  $("#ajuste-prob").hidden = !hay.has("celdas");
  $("#boton3d").hidden = !h.relieve;
  $("#aclarar").hidden = en3d;
  if (!h.relieve) ver3d(false);
  const fila = c => {
    const t = CAPAS[c], l = nodo("label"), i = document.createElement("input");
    i.type = "checkbox"; i.checked = visibles.has(c); i.dataset.capa = c;
    i.onchange = () => ponerVisible(c, i.checked);
    l.append(i);
    if (c === "viento" || c === "corriente") {
      const m = nodo("span", null, "muestra simbolo"); m.innerHTML = c === "viento" ? barba(15, 90) : flecha(0.5, 90); l.append(m);
    } else if (["prioritaria", "amplia", "iamsar"].includes(c)) l.append(nodo("span", null, "muestra " + c));
    l.append(t);
    return l;
  };
  $("#capas").replaceChildren(...Object.entries(GRUPOS).flatMap(([t, cs]) => { const si = cs.filter(c => hay.has(c)); return si.length ? [nodo("h4", t), ...si.map(fila)] : []; }), ...casillaSarExt()); $("#ajustes-vacio").hidden = true;
  dibujar(h);
  planHorizonte(); pintarGraficas(); pedirVecina();
  if (encuadrar) mapa.fitBounds(L.latLngBounds([resultado.lkp, ...h.zonas.flatMap(z => z.vertices)]), { padding: [24, 24], maxZoom: 14, animate: false });
}

/** Título siempre a la vista y lo demás a un clic. Recuerda lo que estaba abierto al cambiar de horizonte. */
const abiertos = new Set();
function plegable(clave, titulo, clase, ...dentro) {
  const d = nodo("details", null, "pliegue " + clase), s = nodo("summary");
  s.append(...titulo); d.append(s, ...dentro); d.open = abiertos.has(clave);
  d.addEventListener("toggle", () => { d.open ? abiertos.add(clave) : abiertos.delete(clave); });
  return d;
}
/** Los avisos, cerrados, siguen diciendo que están ahí. */
const pliegueAvisos = (clave, textos) => plegable(clave, [`⚠ ${textos.length} aviso${textos.length > 1 ? "s" : ""}`], "ojo", ...textos.map(t => nodo("p", t)));

function tarjeta(z) {
  const cab = nodo("span", null, "cab");
  cab.append(nodo("span", null, "muestra " + z.capa), nodo("span", z.nombre), nodo("span", `${cifra(z.area, z.area < 10 ? 1 : 0)} mn²`, "area"));
  if (z.poc != null) { const p = nodo("b", porcentaje(z.poc)); p.title = "Probabilidad de contener el objeto (POC)"; cab.append(p); }
  const datos = [nodo("p", "Centro " + z.centro),
    nodo("p", `${cifra(z.largo, 1)} × ${cifra(z.ancho, 1)} mn · eje ${String(Math.round(z.eje) % 180).padStart(3, "0")}° · ${cifra(z.area, z.area < 10 ? 1 : 0)} mn²`)];
  for (const [k, donde] of Object.entries(z.tres ?? {})) datos.push(nodo("p", `${DATUM[k]}: ${donde}`));
  const ol = nodo("ol");
  ol.append(...z.vertices_texto.map(v => nodo("li", v)));
  const b = nodo("button", "Copiar vértices"); b.type = "button";
  b.onclick = () => copiar(b, `${z.nombre} ${resultado.horizontes[elegido].etiqueta}\n${z.vertices_texto.join("\n")}`);
  return plegable("zona " + z.nombre, [cab], "zona", ...datos, ol, b);
}

/* Símbolos: solo reciben números, así que el SVG es seguro como HTML. */
const svg = (giro, d, color) => `<svg viewBox="-20 -20 40 40" width="40" height="40"><g transform="rotate(${+giro})" fill="none" stroke-linecap="round" stroke-linejoin="round">` +
  `<path d="${d}" stroke="#fff" stroke-width="5" opacity=".8"/><path d="${d}" stroke="${color}" stroke-width="2"/></g></svg>`;
function barba(kt, desde) {
  // Convenio del hemisferio norte: el asta apunta a donde nace el viento. Banderín 50, barba 10, media 5 kt.
  let n = Math.round(kt / 5) * 5, y = -18, d = "M0 0V-18";
  if (!n) return svg(0, "M-3 0a3 3 0 1 0 6 0a3 3 0 1 0 -6 0", "#16222b");
  for (; n >= 50; n -= 50, y += 6) d += `M0 ${y}L9 ${y + 2}L0 ${y + 5}`;
  for (; n >= 10; n -= 10, y += 4) d += `M0 ${y}L9 ${y - 3}`;
  if (n) { if (y === -18) y += 4; d += `M0 ${y}L5 ${y - 1.6}`; }
  return svg(desde, d, "#16222b");
}
function flecha(kt, hacia) {
  const l = Math.min(6 + kt * 12, 18);
  return svg(hacia, `M0 ${l}V${-l}M-5 ${-l + 6}L0 ${-l}L5 ${-l + 6}`, "#0f4a96");
}
/** Viento y corriente en un punto y una hora, en nudos y hacia donde empujan. null fuera de lo calculado. */
function flujoEn(lat, lon, t, c = resultado.campo) {
  const ts = c.ms ??= c.tiempos.map(x => Date.parse(x)), n = c.lons.length;
  if (t < ts[0] - 18e5 || t > ts.at(-1) + 18e5) return null;
  const b = Math.max(1, ts.findIndex(x => x >= t)), k = ts.at(-1) < t ? ts.length - 1 : b, g = ts.length > 1 ? Math.max(0, Math.min(1, (t - ts[k - 1]) / (ts[k] - ts[k - 1]))) : 0;
  const eje = (v, xs) => { const f = Math.max(0, Math.min(xs.length - 1.001, (v - xs[0]) / (xs.at(-1) - xs[0]) * (xs.length - 1))), i = Math.floor(f); return [i, f - i]; };
  const [i, p] = eje(lat, c.lats), [j, q] = eje(lon, c.lons), suma = [0, 0, 0, 0], peso = [0, 0];
  for (const [m, w0] of [[Math.max(0, k - 1), 1 - g], [k, g]]) for (const [a, w1] of [[i, 1 - p], [i + 1, p]]) for (const [d, w2] of [[j, 1 - q], [j + 1, q]]) {
    const x = c.valores[Math.min(m, ts.length - 1)][a * n + d], w = w0 * w1 * w2; if (!x) continue;
    for (const z of [0, 1]) if (x[2 * z] != null) { suma[2 * z] += w * x[2 * z]; suma[2 * z + 1] += w * x[2 * z + 1]; peso[z] += w; }
  }
  const [viento, corriente] = [0, 1].map(z => peso[z] > 0.4 ? [suma[2 * z] / peso[z], suma[2 * z + 1] / peso[z]] : null);
  return viento || corriente ? { viento, corriente } : null;
}
/** Lo mismo en cualquier sitio del mar con datos: en la zona, lo calculado; fuera, la malla de alrededor (los casos antiguos no la llevan). */
function flujoMar(lat, lon, t) {
  const en = c => c && lat >= c.lats[0] && lat <= c.lats.at(-1) && lon >= c.lons[0] && lon <= c.lons.at(-1);
  if (en(resultado.campo)) { const f = flujoEn(lat, lon, t); return f?.corriente ? f : null; }   // ahí, sin corriente es tierra
  return en(resultado.lejos) ? flujoEn(lat, lon, t, resultado.lejos) : null;
}
const aRumbo = ([u, v]) => (Math.atan2(u, v) * 180 / Math.PI + 360) % 360;
const grados = v => String(Math.round(v) % 360).padStart(3, "0") + "°";
const textoFlujo = f => [seVen("viento") && f.viento && `Viento desde ${grados(aRumbo(f.viento) + 180)} · ${cifra(Math.hypot(...f.viento))} kt`,
  seVen("corriente") && f.corriente && `Corriente hacia ${grados(aRumbo(f.corriente))} · ${cifra(Math.hypot(...f.corriente), 1)} kt`].filter(Boolean);
const capaFlujo = L.layerGroup().addTo(mapa), capaDeriva = L.layerGroup().addTo(mapa), capaCentro = L.layerGroup().addTo(mapa);
const DATUM = { izquierda: "Dátum izquierdo", centro: "Dátum centro", derecha: "Dátum derecho" };
/** Los tres dátums IAMSAR a una hora, con el camino hecho hasta ahí. Izquierda y derecha, mirando a sotavento. */
function datumsEn(t) {
  if (!visibles.has("datums")) return [];
  return (resultado.datums ?? []).map(d => {
    const ts = d.ms ??= d.ruta.map(x => Date.parse(x[0])), signo = ts.at(-1) < ts[0] ? -1 : 1, k = ts.findIndex(x => (x - t) * signo >= 0);
    const ruta = d.ruta.slice(0, k < 0 ? undefined : k).map(x => x.slice(1));
    if (k === 0) ruta.push(d.ruta[0].slice(1));
    else if (k > 0) { const f = (t - ts[k - 1]) / (ts[k] - ts[k - 1]); ruta.push([1, 2].map(i => mitad(d.ruta[k - 1][i], d.ruta[k][i], f))); }
    return { ruta, lat: ruta.at(-1)[0], lon: ruta.at(-1)[1], letra: d.lado[0].toUpperCase(), nombre: DATUM[d.lado] + (resultado.objetos.length > 1 ? ` · ${d.objeto}` : "") };
  });
}
const capaDatums = L.layerGroup().addTo(mapa);
/** Dónde va la letra de cada punto [x, y] para que no se pisen: encima, a un lado, al otro o debajo. Nulo si no cabe: queda el punto. */
function sitiosLetra(puntos, cajas = []) {
  const ocupado = [...cajas, ...puntos.map(([x, y]) => [x - 4, y - 4, x + 4, y + 4])];
  return puntos.map(([x, y], k) => {
    const s = [[0, -16], [-15, 0], [15, 0], [0, 17], [-13, -13], [13, -13], [-13, 14], [13, 14]].find(([a, b]) => {
      const c = [x + a - 8, y + b - 9, x + a + 8, y + b + 9];
      return !ocupado.some((q, n) => n !== cajas.length + k && c[0] < q[2] && c[2] > q[0] && c[1] < q[3] && c[3] > q[1]);
    });
    if (s) ocupado.push([x + s[0] - 8, y + s[1] - 9, x + s[0] + 8, y + s[1] + 9]);
    return s ?? null;
  });
}
/** En el mapa, el punto y su letra: I, C y D. El nombre entero sale al pasar por encima. */
function ponerDatums(t, centro) {
  capaDatums.clearLayers(); capaDatums.t = t; capaDatums.c = centro;
  const ds = datumsEn(t).filter(d => !tapado(d)), px = p => { const { x, y } = mapa.latLngToContainerPoint(p); return [x, y]; }, c = centro && px([centro.lat, centro.lon]);
  const sitios = sitiosLetra(ds.map(d => px([d.lat, d.lon])), c ? [[c[0] - 9, c[1] - 9, c[0] + 9, c[1] + 9], plan ? [c[0] - 200, c[1] - 18, c[0] - 9, c[1] + 18] : [c[0] + 9, c[1] - 18, c[0] + 200, c[1] + 18]] : []);
  ds.forEach((d, k) => {
    const e = nodo("div", null, "datum"), s = sitios[k];
    if (s) { const l = nodo("b", d.letra); l.style.transform = `translate(${s[0]}px, ${s[1]}px)`; e.append(l); }
    L.marker([d.lat, d.lon], { icon: L.divIcon({ html: e, className: "", iconSize: [18, 18] }), alt: d.nombre, zIndexOffset: 1600 }).bindTooltip(nodo("span", d.nombre)).addTo(capaDatums);
  });
}
mapa.on("zoomend", () => { if (resultado && capaDatums.getLayers().length) ponerDatums(capaDatums.t, capaDatums.c); });
mapa.on("moveend", () => { if (resultado?.horizontes[elegido] && !en3d) simbolos(); });
/** Las flechas que caen debajo de una letra no dicen nada y la ensucian. */
function apartarFlechas() {
  const letras = [...document.querySelectorAll("#mapa .centro p, #mapa .flujo, #mapa .lkp")].map(e => { const r = document.createRange(); r.selectNodeContents(e); return r.getBoundingClientRect(); });
  capaFlujo.eachLayer(m => {
    const e = m.getElement(); if (!e || e.querySelector(".flujo")) return;
    const q = e.getBoundingClientRect(), pisa = letras.some(l => l.width && q.left + 8 < l.right && q.right - 8 > l.left && q.top + 8 < l.bottom && q.bottom - 8 > l.top);
    e.style.visibility = pisa ? "hidden" : "";
  });
}
/** Punto verde en el centro de la probabilidad, unido por una línea discontinua a la última posición, que no se mueve. */
function ponerCentro(t, sim) {
  capaCentro.clearLayers(); capaDatums.clearLayers();
  const c = centroEn(t, sim); if (!c) return ponerDatums(t);
  if (!resultado.hasta && visibles.has("trackline")) for (const [color, weight] of [["#fff", 4], ["#0b7a3e", 2]]) L.polyline([resultado.lkp, [c.lat, c.lon]], { color, weight, dashArray: "6 7", interactive: false, pane: "caso" }).addTo(capaCentro);
  if (tapado(c)) { apartarFlechas(); return ponerDatums(t); }
  L.circleMarker([c.lat, c.lon], { radius: 7, color: "#fff", weight: 2.5, fillColor: "#0b7a3e", fillOpacity: 1, interactive: false }).addTo(capaCentro);
  const e = nodo("div", null, "centro" + (plan ? " izquierda" : "")); e.append(...c.textos.map(x => nodo("p", x)));
  L.marker([c.lat, c.lon], { icon: L.divIcon({ html: e, className: "", iconSize: [300, 36], iconAnchor: [plan ? 313 : -13, 18] }), interactive: false, zIndexOffset: 1500 }).addTo(capaCentro);
  apartarFlechas(); ponerDatums(t, c);
}
/** Con la simulación en marcha, los vectores son los de su hora, dentro de la zona; si no, los del horizonte. */
function simbolos() {
  capaFlujo.clearLayers();
  const poner = (la, lo, html, texto) => L.marker([la, lo], { icon: L.divIcon({ html, className: "", iconSize: [40, 40] }), keyboard: false })
    .bindTooltip(texto).addTo(capaFlujo);
  const marco = plan ? plan.zona.vertices : capaDeriva.activa ? [[deriva.r.sur, deriva.r.oeste], [deriva.r.norte, deriva.r.este]] : null;
  const t = plan ? plan.t ?? plan.t0 : capaDeriva.activa ? deriva.t : Date.parse(resultado.horizontes[elegido].instante);
  if (marco) {
    const [las, los] = [0, 1].map(k => marco.map(v => v[k])), en = (a, f) => Math.min(...a) + (Math.max(...a) - Math.min(...a)) * f;
    const centro = flujoEn(...(!plan && nubeEn(t) || [en(las, .5), en(los, .5)]).slice(0, 2), t);
    const rotulo = nodo("div", null, "flujo"), textos = centro ? textoFlujo(centro) : ["Sin datos de viento y corriente a esta hora"];
    rotulo.append(...textos.map(x => nodo("p", x)));
    if (textos.length) L.marker([en(las, 1), en(los, .5)], { icon: L.divIcon({ html: rotulo, className: "", iconSize: [230, 44], iconAnchor: [115, mapa.latLngToContainerPoint([en(las, 1), en(los, .5)]).y < 56 ? -6 : 50] }), zIndexOffset: 1400, interactive: false }).addTo(capaFlujo);
  }
  // Todo el mar a la vista, con la misma separación en pantalla a cualquier zoom; más sueltos con unidades o con la simulación en marcha.
  const b = mapa.getBounds(), grado = mapa.getSize().x / (b.getEast() - b.getWest()), minimo = (marco && !resultado.travesia ? 100 : 62) / grado;
  const doble = 2 ** Math.ceil(Math.log2(minimo)), paso = doble * .75 >= minimo ? doble * .75 : doble;
  const ejes = [[b.getSouth(), b.getNorth()], [b.getWest(), b.getEast()]].map(([x, y]) => Array.from({ length: Math.max(0, Math.floor(y / paso) - Math.ceil(x / paso) + 1) }, (_, k) => (Math.ceil(x / paso) + k) * paso));
  for (const la of ejes[0]) for (const lo of ejes[1]) {
    const f = flujoMar(la, lo, t); if (!f) continue;
    const [vk, ck] = [f.viento, f.corriente].map(x => x && Math.hypot(...x));
    if (seVen("viento") && f.viento) { const d = (aRumbo(f.viento) + 180) % 360; poner(la, lo, barba(vk, d), `Viento desde ${grados(d)} · ${cifra(vk)} kt`); }
    if (seVen("corriente") && ck >= 0.05) { const d = aRumbo(f.corriente); poner(la, lo, flecha(ck, d), `Corriente hacia ${grados(d)} · ${cifra(ck, 1)} kt`); }
  }
  apartarFlechas();
  if (!plan && !capaDeriva.activa) ponerCentro(Date.parse(resultado.horizontes[elegido].instante));
}

/* ---------- Probabilidad: degradado, opacidad y 3D ---------- */
/** Con unidades desplegadas, a la mitad: lo que hay que ver es lo barrido y las trazas. */
const opaco = () => plan ? opacidad / 2 : opacidad;
let imagen = null;
function degradado(r) {
  // Una fila de píxeles por cada escalón igual en Mercator, que es como la estira el mapa.
  const merc = la => Math.asinh(Math.tan(la * Math.PI / 180)), alto = r.filas * 2;
  const c = document.createElement("canvas"); c.width = r.columnas; c.height = alto;
  const g = c.getContext("2d"), im = g.createImageData(c.width, alto), [a, b] = [merc(r.sur), merc(r.norte)];
  for (let y = 0; y < alto; y++) {
    const lat = Math.atan(Math.sinh(b - (y + 0.5) / alto * (b - a))) * 180 / Math.PI;
    const f = Math.max(0, Math.min(r.filas - 1, (lat - r.sur) / (r.norte - r.sur) * r.filas - 0.5)), i = Math.min(Math.floor(f), r.filas - 2);
    for (let x = 0; x < r.columnas; x++) {
      const v = ((1 - f + i) * r.valores[i * r.columnas + x] + (f - i) * r.valores[(i + 1) * r.columnas + x]) / 1000;
      im.data.set([...tono(v / (r.tope ?? 1)), 255 * Math.min(1, v / 0.06)], (y * c.width + x) * 4);
    }
  }
  g.putImageData(im, 0, 0);
  return c.toDataURL();
}
/** La gota: mucho tinte, poco o nada, un paso por toque. */
const TINTES = [[80, "mucho"], [35, "poco"], [0, "nada"]];
function pintarGota() {
  const v = opacidad * 100, ahora = v > 50 ? 0 : v > 0 ? 1 : 2, b = $("#aclarar"), texto = `Tinte del área de probabilidades: ${TINTES[ahora][1]}. Toca para ${TINTES[(ahora + 1) % 3][1]}`;
  b.dataset.tinte = ahora; b.title = texto; b.setAttribute("aria-label", texto);
}
$("#aclarar").addEventListener("click", () => {
  $("#opacidad").value = TINTES[(+$("#aclarar").dataset.tinte + 1) % 3][0];
  $("#opacidad").dispatchEvent(new Event("input"));
});
$("#opacidad").value = vista.opacidad; $("#opacidad-valor").textContent = `${vista.opacidad} %`;
for (const b of $("#detalle").children) b.setAttribute("aria-pressed", b.dataset.detalle === detalle);
pintarGota();
$("#opacidad").addEventListener("input", e => {
  opacidad = e.target.value / 100; recordarVista({ opacidad: +e.target.value }); pintarOcultas();
  pintarGota();
  $("#opacidad-valor").textContent = `${e.target.value} %`;
  if (detalle === "fino") imagen?.setOpacity(opaco()); else dibujar(resultado.horizontes[elegido]);
});
$("#detalle").addEventListener("click", e => {
  if (!e.target.dataset.detalle) return;
  detalle = e.target.dataset.detalle; recordarVista({ detalle });
  for (const b of $("#detalle").children) b.setAttribute("aria-pressed", b.dataset.detalle === detalle);
  dibujar(resultado.horizontes[elegido]);
});
mapa.on("mousemove", e => {
  const r = resultado?.horizontes[elegido].relieve, p = $("#lectura");
  if (!r || detalle !== "fino" || !visibles.has("celdas")) return;
  if (tapado({ lat: e.latlng.lat, lon: e.latlng.lng })) { p.hidden = true; return; }
  const i = Math.floor((e.latlng.lat - r.sur) / (r.norte - r.sur) * r.filas), j = Math.floor((e.latlng.lng - r.oeste) / (r.este - r.oeste) * r.columnas);
  const v = i >= 0 && j >= 0 && i < r.filas && j < r.columnas ? r.valores[i * r.columnas + j] / 1000 : 0;
  p.hidden = v < 0.01;
  p.textContent = `Aquí: ${cifra(v * r.maximo * 100, 2)} % por mn²`;
});
const monte = Monte($("#monte"));
function pintar3d() {
  const h = resultado.horizontes[elegido], sim = escena3d(), t = plan && sim ? plan.t : sim ? deriva.t : Date.parse(h.instante), r = sim?.r ?? h.relieve;
  // La vista elige los puntos según el zoom; aquí, lo que hay en cada uno a la hora que se está viendo.
  const vectores = { en: (lat, lon) => { const f = flujoMar(lat, lon, t); return f && { viento: seVen("viento") && f.viento, corriente: seVen("corriente") && f.corriente }; } };
  // El rótulo da los valores del centro de la nube, que es donde empujan.
  const c = flujoEn(...(nubeEn(t) ?? [(r.sur + r.norte) / 2, (r.oeste + r.este) / 2]).slice(0, 2), t);
  vectores.texto = c ? textoFlujo(c) : [];
  vectores.centro = centroEn(t, sim);
  vectores.datums = datumsEn(t);
  if (c && vectores.centro) Object.assign(vectores.centro, { viento: seVen("viento") && c.viento, corriente: seVen("corriente") && c.corriente });
  monte.pintar(h, resultado.lkp, visibles, sim, vectores);
}
let costaPedida = false;
function ver3d(si) {
  en3d = si;
  $("#monte").hidden = !si; $("#zoom3d").hidden = !si; $("#vistas").hidden = $("#mover").hidden = $("#compas").hidden = si; if (si) abrirUtiles(false);
  $("#boton3d").setAttribute("aria-pressed", si);
  $("#aclarar").hidden = si;
  $("#lectura").hidden = true;
  if (si) pintar3d(); else if (plan) mover();
  if (si && !costaPedida) { costaPedida = true; fetch("api/costa").then(x => x.json()).then(monte.ponerCosta).catch(() => { costaPedida = false; }); }
  verReloj(true);
}
$("#boton3d").addEventListener("click", () => ver3d(!en3d));

const capaCurvas = L.layerGroup().addTo(mapa), curvasDe = new WeakMap();
/** Las mismas curvas de nivel que en 3D, a filo: el % es la probabilidad que encierra cada una. Con unidades desplegadas van sin letra y `mueve` las lleva con el agua. */
function contornos(r, mueve = q => q) {
  capaCurvas.clearLayers();
  if (!visibles.has("curvas")) return;
  if (!curvasDe.has(r)) curvasDe.set(r, curvas(r));
  const puestos = [], lkp = resultado && mapa.latLngToContainerPoint(resultado.lkp);
  const centro = resultado && !plan && !capaDeriva.activa && centroEn(Date.parse(resultado.horizontes[elegido].instante)), rotulo = centro && mapa.latLngToContainerPoint([centro.lat, centro.lon]);
  const libre = a => !(rotulo && a.x > rotulo.x - 30 && a.x < rotulo.x + 220 && Math.abs(a.y - rotulo.y) < 28) && !(lkp && Math.abs(a.x - lkp.x) < 80 && Math.abs(a.y - lkp.y) < 26) && puestos.every(b => Math.abs(a.x - b.x) > 40 || Math.abs(a.y - b.y) > 18);
  curvasDe.get(r).forEach(({ parte, lineas }, k) => {
    const l = lineas.map(l => l.map(([i, j]) => [r.sur + (i + .5) / r.filas * (r.norte - r.sur), r.oeste + (j + .5) / r.columnas * (r.este - r.oeste)]).map(mueve)); if (!l.length) return;
    const dashArray = NIVELES[k].trazo.join(" ") || null;
    for (const [color, weight, opacity] of [["#5a1e08", 1.7, .4], ["#fff", .9, .82]]) L.polyline(l, { color, weight, opacity, dashArray, lineCap: "butt", interactive: false, pane: "caso" }).addTo(capaCurvas);
    if (plan) return;
    // El % va al sur de su curva, sin pisar otro, ni el LKP, ni el centro.
    const p = l.flat().sort((a, b) => a[0] - b[0]).find(q => !tapado({ lat: q[0], lon: q[1] }) && libre(mapa.latLngToContainerPoint(q)));
    if (!p) return;
    puestos.push(mapa.latLngToContainerPoint(p));
    L.marker(p, { icon: L.divIcon({ html: nodo("span", `${parte * 100} %`, "nivel"), className: "", iconSize: [36, 16] }), interactive: false, zIndexOffset: 1300 }).addTo(capaCurvas);
  });
}
/** La deriva en el mapa: la nube, el camino de su centro y los vectores de esa hora. Al final, la vista normal del horizonte. */
function dibujarDeriva() {
  const sim = escenaDeriva();
  capaDeriva.clearLayers();
  if (!sim) { if (capaDeriva.activa) { capaDeriva.activa = false; dibujar(resultado.horizontes[elegido]); } return; }
  const { r } = sim, marco = [[r.sur, r.oeste], [r.norte, r.este]];
  if (!capaDeriva.activa) {
    capaDeriva.activa = true; capa.clearLayers();
    imagen = L.imageOverlay(degradado(r), marco, { pane: "caso" }).addTo(capa);
    if (!mapa.getBounds().contains(marco)) mapa.fitBounds(marco, { animate: false });
  } else imagen.setUrl(degradado(r));
  imagen.setOpacity(visibles.has("celdas") ? opaco() : 0);
  deriva.vista = r; contornos(r);
  if (sim.rastro) for (const [color, weight] of [["#fff", 3.5], ["#0b7a3e", 1.8]]) L.polyline(sim.rastro, { color, weight, interactive: false, pane: "caso" }).addTo(capaDeriva);
  for (const u of sim.van ?? []) {
    const e = nodo("div", null, "medio"); e.innerHTML = plantaUnidad({ tipo: "buscado", nombre: "" }, u.rumbo * 180 / Math.PI, 0); e.append(nodo("span", u.nombre));
    L.marker([u.lat, u.lon], { icon: L.divIcon({ html: e, className: "", iconSize: [64, 64] }), interactive: false }).addTo(capaDeriva);
  }
  simbolos(); ponerCentro(deriva.t, sim); pintarExtras(deriva.t);
}
function dibujar(h) {
  // Cambiar una capa a media simulación no la saca de su hora.
  if (capaDeriva.activa && !plan && !en3d && escenaDeriva()) return dibujarDeriva();
  capaDeriva.activa = false; capaDeriva.clearLayers(); capaCurvas.clearLayers();
  capa.clearLayers();
  $("#lectura").hidden = true;
  if (en3d) pintar3d();
  if (visibles.has("celdas") && h.relieve && detalle === "fino") {
    imagen = L.imageOverlay(degradado(h.relieve), [[h.relieve.sur, h.relieve.oeste], [h.relieve.norte, h.relieve.este]],
      { opacity: opaco(), pane: "caso" }).addTo(capa);
  } else if (visibles.has("celdas") && h.celdas.length) {
    const max = h.celdas[0].poc;
    // Las celdas sueltas del último 1 % ensucian el mapa sin ayudar a decidir.
    let suma = 0;
    for (const c of h.celdas) {
      if (suma > 0.99) break;
      suma += c.poc;
      L.polygon(c.vertices, { stroke: false, fillColor: `rgb(${tono(c.poc / max)})`, fillOpacity: opaco(), pane: "caso" })
        .bindTooltip(`${cifra(c.poc * 100, 1)} % en esta celda`, { sticky: true }).addTo(capa);
    }
  }
  if (h.relieve) contornos(h.relieve);
  for (const z of [...h.zonas].reverse()) {
    if (!visibles.has(z.capa)) continue;
    // Borde blanco debajo para que la línea se lea sobre cualquier color.
    L.polygon(z.vertices, { color: "#fff", weight: ESTILO[z.capa].weight + 1.8, opacity: .75, fill: false, interactive: false, pane: "caso" }).addTo(capa);
    L.polygon(z.vertices, { ...ESTILO[z.capa], pane: "caso" }).bindTooltip(nodo("span", z.nombre), { sticky: true }).addTo(capa);
  }
  if (visibles.has("combinaciones")) for (const c of h.combinaciones.filter(c => !tapado(c))) {
    L.circleMarker([c.lat, c.lon], { radius: 4 + 6 * Math.sqrt(c.peso), color: "#fff", weight: 2, fillColor: "#0b7a75", fillOpacity: 1 })
      .bindTooltip(nodo("span", `${c.nombre} · peso ${porcentaje(c.peso)}`)).addTo(capa);
  }
  simbolos(); if (!plan) pintarExtras(Date.parse(h.instante));
  if (resultado.travesia) { dibujarRuta(resultado.travesia, resultado.derrota); if (!visibles.has("trackline")) capaRuta.remove(); } else marcar(...resultado.lkp);
  if (resultado.hasta && !resultado.travesia) L.polyline([resultado.lkp, resultado.hasta], { color: "#dc3c3d", weight: 3 }).bindTooltip(nodo("span", resultado.derrota || "Derrota")).addTo(capa);
}

function plegado(titulo, texto) { const d = nodo("details"); d.append(nodo("summary", titulo), nodo("p", texto, "supuesto")); return d; }
function bajarFichero(partes, tipo, nombre) {
  const a = nodo("a"), url = URL.createObjectURL(new Blob(partes, { type: tipo }));
  a.href = url; a.download = nombre; a.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}
function bajarGpx() {
  const h = resultado.horizontes[elegido];
  bajarFichero([h.gpx], "application/gpx+xml", `zonas_${h.etiqueta.replace(" ", "")}.gpx`);
}
async function copiar(b, texto) {
  const antes = b.textContent;
  try { await navigator.clipboard.writeText(texto); b.textContent = "Copiado"; }
  catch { b.textContent = "No se pudo copiar"; }
  setTimeout(() => { b.textContent = antes; }, 1500);
}
$("#acciones").addEventListener("click", e => {
  const h = resultado.horizontes[elegido];
  if (e.target.dataset.accion === "copiar") copiar(e.target, resultado.texto);
  if (e.target.dataset.accion === "imprimir") print();
  if (e.target.dataset.accion === "gpx") bajarGpx();
});

ponerHora(0);
