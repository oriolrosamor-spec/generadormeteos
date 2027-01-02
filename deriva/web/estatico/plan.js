"use strict";
/* Unidades, despliegue y simulación en el tiempo. La lista de unidades se guarda en este ordenador. */
const CLAVE = "deriva-unidades", CAMPOS = { base: ["Base", "t", 1], posicion: ["Posición de la base", "t", 1],
  velocidad_kt: ["Tránsito, kt"], busqueda_kt: ["Búsqueda, kt"], autonomia_h: ["Autonomía útil, h"], altura_m: ["Altura de vuelo u ojos, m", "n", 0, "automática"],
  alistamiento_min: ["Alistamiento de 9 a 17 h, min"], alistamiento_noche_min: ["De 17 a 9 h, min", "n", 0, "el mismo"], alcance_mn: ["Alcance desde la base, mn", "n", 0, "sin límite"], horas: ["Horas en zona", "n", 0, "4"], barrido_mn: ["Ancho de barrido sin corregir, mn", "n", 1, "automático, del manual"],
  organismo: ["De otro organismo", "t", 1, "propia de Salvamento Marítimo"], confirmar: ["Antes de contar con ella", "t", 1, "nada que confirmar"],
  entrada: ["Entrada en zona (UTC)", "h", 1] };
let sistemas = {}, patrones = {};
let flota = [], inicial = [], tipos = {}, plan = null, turnoLlegada = 0, andando = null;
const capaPlan = L.layerGroup().addTo(mapa), capaMovil = L.layerGroup().addTo(mapa);
const hora = iso => utc(iso, { day: "2-digit", month: "2-digit", hour: "2-digit", minute: "2-digit" });
const guardar = () => { pintarBases(); ajustes.guardar(CLAVE, flota.map(({ eta, entrada, patron, altura_caso, barrido_caso, ...u }) => u)); };
const esAerea = u => ["helicoptero", "avion"].includes(u.tipo);
const planError = t => { $("#plan-error").textContent = t || ""; $("#plan-error").hidden = !t; };

const listas = fetch("api/unidades").then(r => r.json()).then(d => {
  tipos = d.tipos; sistemas = d.sistemas; patrones = d.patrones; inicial = d.flota;
  const mia = ajustes.leer(CLAVE);
  flota = Array.isArray(mia) ? mia : structuredClone(inicial);
  // Las listas guardadas antes de tener horario, organismo y sistemas: se completan, y solo se cambia el alistamiento que nadie había tocado.
  let puestas = false;
  for (const u of flota) {
    if ("sistemas" in u) continue;
    const de = inicial.find(x => x.nombre === u.nombre); puestas = true;
    if (!de) { u.sistemas = {}; continue; }
    if (+u.alistamiento_min === 30 && ["avion", "helicoptero"].includes(u.tipo)) u.alistamiento_min = de.alistamiento_min;
    for (const k of ["alistamiento_noche_min", "organismo", "solo_costa", "confirmar", "sistemas"]) u[k] = structuredClone(de[k]);
  }
  // La altura de las aeronaves la pone GARBÍ según lo que se busca. Se vacía una sola vez, y solo si seguía en el valor de fábrica.
  for (const u of flota) if (esAerea(u) && !u.altura_vista) { if ([150, 300].includes(+u.altura_m)) u.altura_m = null; u.altura_vista = puestas = true; }
  // Los CN-235 dejan de estar disponibles de serie: en la lista guardada se cambia una sola vez, y quien los active los conserva.
  if (!ajustes.leer(CLAVE + "-cn235")) { for (const u of flota) if (/CN-235/.test(u.nombre)) u.operativa = u.va = false; puestas = true; ajustes.guardar(CLAVE + "-cn235", true); }
  if (puestas) guardar();
  // Las que GARBÍ trae nuevas se suman a la lista guardada una sola vez: si alguien las quita, no vuelven.
  let vistas = ajustes.leer(CLAVE + "-vistas");
  vistas ??= inicial.map(u => u.nombre).filter(n => !n.startsWith("SASEMAR 10"));
  const nuevas = inicial.filter(u => !vistas.includes(u.nombre) && !flota.some(x => x.nombre === u.nombre));
  if (nuevas.length) { flota.push(...structuredClone(nuevas)); guardar(); }
  ajustes.guardar(CLAVE + "-vistas", [...new Set([...vistas, ...inicial.map(u => u.nombre)])]);
  pintarFlota();
}).catch(() => planError("No se ha podido leer la lista de unidades."));

const zonaPlan = () => resultado?.horizontes[elegido].zonas[$("#plan-zona").value || 0];
function medio(u) {
  const m = { ...u, base: u.base || "", organismo: u.organismo || "", confirmar: u.confirmar || "", sistemas: u.sistemas ?? {}, patron: u.patron || "auto" };
  for (const [k, [nombre, tipo]] of Object.entries(CAMPOS)) {
    if (tipo === "t") continue;
    if (tipo === "h") { m[k] = u[k] ? u[k] + "Z" : null; continue; }
    const t = String(u[k] ?? "").trim().replace(",", ".");
    if (t && isNaN(+t)) throw Error(`${u.nombre}: ${nombre.toLowerCase()} no es un número`);
    if (!t && !(k === "altura_m" && esAerea(u)) && !["horas", "barrido_mn", "alcance_mn", "alistamiento_noche_min"].includes(k)) throw Error(`${u.nombre}: falta ${nombre.toLowerCase()}`);
    m[k] = t ? +t : null;
  }
  m.altura_m = u.altura_caso ?? m.altura_m; m.barrido_mn = u.barrido_caso ?? m.barrido_mn;
  return m;
}
async function pedir(que, datos) {
  const r = await fetch("api/" + que, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(/^(sugerir|desplegar|actualizar)$/.test(que) ? { ...datos, eslora_m: eslora() } : datos) })
    .catch(() => { throw Error("No hay conexión con el motor. ¿Sigue abierto?"); });
  const d = await r.json().catch(() => ({}));
  if (!r.ok) throw Error(d.error || "No se ha podido calcular el despliegue.");
  return d;
}

/* ---------- Lista de unidades ---------- */
function pintarFlota() {
  contarVan();
  const abiertas = new Set([...document.querySelectorAll("#flota details[open]")].map(d => d.dataset.i));
  $("#flota").replaceChildren(...flota.map((u, i) => {
    const caja = nodo("div", null, "unidad"), fila = nodo("div"), c = nodo("input"), l = nodo("label"), eta = nodo("span", null, "eta");
    c.type = "checkbox"; c.id = "u" + i; c.checked = !!u.va; c.disabled = !u.operativa;
    c.onchange = () => { u.va = c.checked; u.tocada = true; };
    l.htmlFor = c.id; l.append(nodo("b", u.nombre), nodo("small", u.operativa ? [u.base, u.organismo].filter(Boolean).join(" · ") : "No operativa"));
    if (u.operativa && u.eta !== undefined) eta.textContent = u.eta == null ? "sin paso" : `${Math.floor(u.eta)} h ${String(Math.floor(u.eta % 1 * 60)).padStart(2, "0")} min`;
    c.addEventListener("change", contarVan);
    eta.title = "Desde la movilización hasta el centro de la zona";
    fila.append(c, l, eta);
    const d = nodo("details"), datos = nodo("div", null, "datos");
    d.dataset.i = i; d.open = abiertas.has(String(i));
    const campo = (texto, control, ancho) => { const e = nodo("label", texto, ancho ? "ancho" : ""); e.append(control); datos.append(e); };
    const entrada = (k, tipo, pista) => {
      const x = nodo("input"); x.value = tipo === "n" ? String(u[k] ?? "").replace(".", ",") : u[k] ?? "";
      if (tipo === "h") x.type = "datetime-local"; else if (tipo === "n") x.inputMode = "decimal";
      if (pista) x.placeholder = pista;
      x.onchange = () => { u[k] = x.value.trim(); u.revisar = ""; guardar(); if (["posicion", "velocidad_kt", "alistamiento_min", "alistamiento_noche_min", "organismo", "nombre"].includes(k)) { pintarFlota(); llegadas(); } };
      return x;
    };
    campo("Nombre", entrada("nombre", "t"), 1);
    const s = nodo("select"); s.append(...Object.entries(tipos).map(([v, t]) => new Option(t, v, false, v === u.tipo)));
    s.onchange = () => { const era = esAerea(u); u.tipo = s.value; if (esAerea(u) !== era) { u.altura_m = era ? 3 : null; u.altura_vista = true; pintarFlota(); } guardar(); llegadas(); }; campo("Tipo", s, 1);
    for (const [k, [t, tipo, ancho, pista]] of Object.entries(CAMPOS)) campo(t, entrada(k, tipo || "n", k === "altura_m" && !esAerea(u) ? "" : pista), ancho);
    campo("Patrón de búsqueda", elegirPatron(u), 1);
    const sc = nodo("select"); sc.append(new Option("Área y costa", "", false, !u.solo_costa), new Option("Solo costeo", "1", false, !!u.solo_costa)); sc.onchange = () => { u.solo_costa = !!sc.value; guardar(); }; campo("Qué búsquedas hace", sc, 1);
    const ss = nodo("fieldset", null, "sistemas ancho"); ss.append(nodo("legend", "Sistemas a bordo"));
    for (const [k, t] of Object.entries(sistemas)) {
      const l = nodo("label", t), x = nodo("select"); x.append(...[["", "Por confirmar"], ["si", "Operativo"], ["no", "No lleva o fuera de servicio"]].map(([v, n]) => new Option(n, v, false, v === (u.sistemas?.[k] ?? ""))));
      x.onchange = () => { u.sistemas = { ...u.sistemas }; if (x.value) u.sistemas[k] = x.value; else delete u.sistemas[k]; guardar(); }; l.append(x); ss.append(l);
    }
    datos.append(ss);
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
/** «Automático» deja que GARBÍ lo elija y lo justifique. Vale para este caso: no se guarda con la unidad. */
function elegirPatron(u, tras, puesto) {
  const s = nodo("select"); s.setAttribute("aria-label", `Patrón de búsqueda de ${u.nombre}`);
  s.append(new Option(puesto && (u.patron || "auto") === "auto" ? `Automático: ${puesto}` : "Automático", "auto"), ...Object.entries(patrones).filter(([k]) => !u.solo_costa || k === "OS").map(([k, n]) => new Option(`${n} (${k})`, k)));
  s.value = u.solo_costa ? "OS" : u.patron || "auto"; s.disabled = !!u.solo_costa; s.onchange = () => { u.patron = s.value; tras?.(); };
  return s;
}
/** Altura y ancho de barrido de este caso: vacío, los pone GARBÍ. No se guardan con la unidad. */
function elegirMedidas(u, p, tras) {
  const campo = (k, texto, suyo, puesto, max) => {
    const l = nodo("label", texto), x = nodo("input"); x.inputMode = "decimal"; x.value = u[k] == null ? "" : String(u[k]).replace(".", ","); x.placeholder = puesto == null ? "automático" : `${puesto}${suyo ? "" : " (auto)"}`;
    x.onchange = () => { const t = x.value.trim().replace(",", "."), v = +t; if (t && !(v > 0 && v <= max)) { x.setCustomValidity(`Un número mayor que cero, hasta ${max}`); return x.reportValidity(); } x.setCustomValidity(""); if (t) u[k] = v; else delete u[k]; tras(); };
    l.append(x); return l;
  };
  const caja = nodo("div", null, "medidas"), bruto = p?.barrido && p.barrido / p.factores.reduce((a, b) => a * b, 1);
  if (esAerea(u)) caja.append(campo("altura_caso", "Altura, m", u.altura_m, p?.altura_m && cifra(p.altura_m), 3000));
  caja.append(campo("barrido_caso", "Ancho de barrido, mn", u.barrido_mn, bruto && cifra(bruto, bruto < 0.1 ? 3 : 2), 50));
  return caja;
}
/** Para el plan de acción y el equipo de a bordo, que trabajan en pies. */
const enPies = m => `${cifra(m)} m (${cifra(Math.round(m / 30.48) * 100)} ft)`;
/** Con la lista cerrada se sigue viendo quién va. */
function contarVan() {
  const van = flota.filter(u => u.va && u.operativa);
  $("#flota-van").textContent = van.length ? `Van ${van.length}: ${van.map(u => u.nombre).join(", ")}` : "Elegir unidades";
}
$("#unidad-nueva").onclick = () => {
  flota.push({ nombre: "Nueva unidad", tipo: "salvamar", base: "", posicion: zonaPlan()?.centro || "", velocidad_kt: 25, busqueda_kt: 15, autonomia_h: 10,
    altura_m: 3, alistamiento_min: 20, alistamiento_noche_min: 30, sistemas: {}, operativa: true, revisar: "todos los datos" });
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
    const r = await pedir("llegadas", { zona: z, unidades: lista.map(medio), ...($("#plan-aviso").value && { aviso: $("#plan-aviso").value + "Z" }) });
    if (turno !== turnoLlegada) return;
    lista.forEach((u, i) => { u.eta = r[i] && r[i].horas; });
    flota.sort((a, b) => (a.operativa ? a.eta ?? 1e6 : 1e7) - (b.operativa ? b.eta ?? 1e6 : 1e7));
    // Sin sugerencia aplicada: la aérea y las dos de superficie que antes llegan. En cuanto se toca, manda la persona.
    if (!aplicada && !flota.some(u => u.tocada)) {
      const aerea = esAerea, van = flota.filter(u => u.operativa && !u.solo_costa && u.eta != null);
      const si = new Set([...van.filter(aerea).slice(0, 1), ...van.filter(u => !aerea(u)).slice(0, 2)]);
      flota.forEach(u => { u.va = si.has(u); });
    }
    pintarFlota();
  } catch (x) { if (turno === turnoLlegada) planError(x.message); }
}
$("#plan").addEventListener("toggle", e => { if (e.target === $("#plan")) llegadas(); });
$("#plan-zona").addEventListener("change", () => { quitarPlan(); llegadas(); });

/* ---------- Unidades sugeridas ---------- */
let aplicada = false, turnoSugerir = 0;
const corta = iso => utc(iso, { hour: "2-digit", minute: "2-digit" });
const unBoton = (t, f, clase) => { const b = nodo("button", t, clase); b.type = "button"; b.onclick = f; return b; };
/** Tras calcular, qué unidades mandar, cuándo entran, cómo buscan y qué aporta cada una. En AUTOMÁTICO sale en la ventana central, ya
 *  desplegada en el mapa a falta de aceptarla; en MANUAL, en la columna y sin desplegar nada. */
async function sugerirUnidades() {
  const caja = $("#unidades-sugeridas"), turno = ++turnoSugerir, r = resultado, hs = r.horizontes.map((h, i) => ({ h, i })).filter(({ h }) => h.relieve && h.zonas.length && h.etiqueta[0] === "+");
  aplicada = false; ventanaBusqueda = null; caja.hidden = !hs.length; centro.medios(null); if (!hs.length) return centro.cerrar();
  const central = !manual, titulo = nodo("h4", soloSar() ? "Despliegue sugerido, dentro de la zona SAR de España" : "Despliegue sugerido");
  const abrir = () => unBoton("Elegir a mano", () => { centro.cerrar(); $("#plan").open = true; $("#plan").scrollIntoView({ block: "start" }); });
  const dice = (...x) => { caja.replaceChildren(titulo, ...x); if (central) centro.dice(...x.map(y => y.cloneNode(true))); };
  dice(nodo("p", "Comparando las unidades: salida, tránsito y probabilidad que aporta cada una…"));
  try {
    await listas; for (const u of flota) { delete u.patron; delete u.altura_caso; delete u.barrido_caso; }
    const d = await pedir("sugerir", { unidades: flota.filter(u => u.operativa).map(medio), aviso: $("#plan-aviso").value + "Z", objetos: r.objetos, respetar_sar: respuesta.respetar, sin_tierra: respuesta.sinTierra,
      linea: entorno(hs[0].h).es_ruta ? entorno(hs[0].h).linea : [],
      horizontes: hs.map(({ h }) => { const { costa, varadas, viento_de, hacia } = entorno(h); return { zona: h.zonas[0], instante: h.instante, viento_kt: h.viento[1], relieve: h.relieve, costa, varadas, viento_de, hacia }; }) });
    if (turno !== turnoSugerir || r !== resultado) return;
    if (!d.elegidas.length) { dice(nodo("p", d.todo_fuera ? "A estas horas toda la probabilidad cae fuera de la zona SAR de España: coordinar con el MRCC vecino. Para buscar también allí: Ajustes, «Respetar límites SAR»." : "Ninguna unidad llega a tiempo a estas zonas.")); caja.append(abrir()); return; }
    const { i } = hs[d.horizonte], marcar = () => {
      const si = new Set(d.elegidas.map(u => u.nombre)); for (const u of flota) u.va = u.operativa && si.has(u.nombre);
      aplicada = true; if (elegido !== i) { elegido = i; mostrar(true); } $("#plan-zona").value = 0;
      ventanaBusqueda = d.hasta ? { de: r, horizonte: i, desde: d.desde, hasta: d.hasta } : null; pintarFlota();
    };
    if (central && !plan) {
      marcar();
      if (!d.falta_barrido && !await $("#desplegar").onclick()) throw Error($("#plan-error").textContent || "No se ha podido desplegar la propuesta.");
      if (turno !== turnoSugerir) return;
      caja.replaceChildren(titulo, nodo("p", "Propuesta lista, a falta de aceptarla."), unBoton("Ver la propuesta", () => centro.abrir(), "principal"));
      return centro.medios(d);
    }
    caja.replaceChildren(titulo, ...listaSugerida(d, hs[d.horizonte].h, async e => {
      e.target.disabled = true; marcar(); $("#plan").open = true;
      if (!d.falta_barrido) await $("#desplegar").onclick();
      e.target.disabled = false; $(d.falta_barrido ? "#plan" : "#plan-resultado").scrollIntoView({ block: "nearest" });
    }, abrir()));
  } catch (x) { if (turno === turnoSugerir) { dice(nodo("p", x.message, "ojo")); caja.append(abrir()); } }
}
/** La propuesta en la columna derecha, sin desplegar. */
function listaSugerida(d, h, ver, abrir) {
  const lista = nodo("ol"), fila = nodo("div", null, "fila"), resto = nodo("details");
  for (const u of d.elegidas) {
    const l = nodo("li"); l.append(nodo("b", u.nombre), nodo("small", `sale ${corta(u.salida)}, en zona ${corta(u.entrada)} UTC${u.sube == null ? "" : ` · +${cifra(u.sube * 100, 1)} puntos de POS`}`),
      ...(u.patron ? [porquePatron(u)] : []), ...(u.organismo ? [nodo("small", `Hay que pedirla: ${u.organismo}`)] : [])); lista.append(l);
  }
  resto.append(nodo("summary", `Las otras ${d.fuera.length}`), ...d.fuera.map(u => nodo("p", `${u.nombre}: ${u.por}`)));
  fila.append(unBoton(d.falta_barrido ? "Marcar estas" : "Ver en el mapa", ver, "principal"), abrir);
  return [nodo("p", d.falta_barrido ? SIN_BARRIDO : `${h.zonas[0].nombre} ${h.etiqueta} · búsqueda de ${corta(d.desde)} a ${corta(d.hasta)} UTC · POS ${aCien(d.pos)} en ${cifra(d.area)} mn²`), lista,
    ...(d.costeo ?? []).map(u => nodo("p", `Costeo, a confirmar: ${u.nombre}, en zona ${corta(u.entrada)} UTC. ${u.porque}.`)),
    ...(d.noche ? [nodo("p", DE_NOCHE, "ojo")] : []), ...(d.fuera.length ? [resto] : []), fila];
}
const SIN_BARRIDO = "Las que antes llegan. Falta el ancho de barrido de cada unidad para este objeto: sin él no hay POD ni POS. Se pone en los datos de la unidad.";
const DE_NOCHE = "⚠ Parte es de noche: la POS está calculada con barrido visual de día y será menor.";
$("#plan-aviso").addEventListener("change", () => { ventanaBusqueda = null; if (resultado && !plan) sugerirUnidades(); else llegadas(); });

/* ---------- Despliegue ---------- */
function planNuevoCaso() {
  const fin = resultado.horizontes.at(-1).instante, ahora = new Date().toISOString();
  $("#plan-aviso").value = (ahora < fin && ahora > resultado.caso.inicio ? ahora : resultado.caso.inicio).slice(0, 16);
  accionNuevoCaso();
  quitarPlan();
}
function planHorizonte() {
  const s = $("#plan-zona"), antes = s.selectedOptions[0]?.text;
  s.replaceChildren(...resultado.horizontes[elegido].zonas.map((z, i) => new Option(z.nombre, i, false, z.nombre === antes)));
  if (plan && plan.horizonte !== elegido) quitarPlan(); else verReloj(true);
  llegadas();
}
function quitarPlan() {
  const habia = plan; plan = null; parar(); if (habia && resultado) { moverImagen(); simbolos(); } capaPlan.clearLayers(); capaMovil.clearLayers(); capaPropuesta.clearLayers(); terminarEditor();
  $("#plan-resultado").replaceChildren(); verReloj(); menusCaso(); if (habia && resultado) pintarGraficas();
}
const numeroDe = (id, nombre) => {
  const t = $(id).value.trim().replace(",", "."); if (!t) return null;
  if (!(+t > 0)) throw Error(`${nombre}: tiene que ser un número mayor que cero`);
  return +t;
};
/** A diferencia de los demás, aquí el cero vale: mar llana. */
const olaPuesta = () => {
  const t = $("#plan-ola").value.trim().replace(",", "."); if (!t) return null;
  if (!(+t >= 0)) throw Error("Altura de ola: tiene que ser un número, en metros");
  return +t;
};
/** Lo que el motor necesita para los patrones que no son un reparto de la zona: la derrota, la costa con partículas y el viento. */
function entorno(h) {
  const t = resultado.travesia, ruta = t ? (t.traza?.length === 1 && t.traza[0].length > 1 ? t.traza[0] : []) : resultado.hasta ? [resultado.lkp, resultado.hasta] : [], z = h.zonas[0];
  const salto = Math.ceil(ruta.length / 300) || 1, linea = ruta.filter((_, i) => i % salto === 0 || i === ruta.length - 1);
  return { linea: linea.length ? linea : z ? [resultado.lkp, [z.lat, z.lon]] : [], es_ruta: !!linea.length, costa: (h.en_costa ?? []).slice(0, 500), varadas: Math.min(h.pegadas ?? h.varadas ?? 0, 1), viento_de: h.viento[0], hacia: h.hacia };
}
let ventanaBusqueda = null;   // { de, horizonte, desde, hasta }: la de la propuesta, para que todas entren en cuanto lleguen
$("#desplegar").onclick = async () => {
  const b = $("#desplegar"), h = resultado.horizontes[elegido], z = zonaPlan(), deEste = elegido, deCaso = resultado;
  planError(); quitarPlan(); b.disabled = true;
  try {
    if (!$("#plan-aviso").value) throw Error("Falta la hora de movilización");
    const van = flota.filter(u => u.va && u.operativa);
    if (!van.length) throw Error("Marca al menos una unidad");
    const aviso = $("#plan-aviso").value + "Z", visibilidad = numeroDe("#plan-visibilidad", "Visibilidad");
    const medios = van.map(medio), ajustes = { ola_m: olaPuesta(), visibilidad_mn: visibilidad, cobertura: numeroDe("#plan-cobertura", "Cobertura"), fatiga: +$("#plan-fatiga").value, respetar_sar: respuesta.respetar, sin_tierra: respuesta.sinTierra, ...entorno(h),
      ...(ventanaBusqueda?.de === resultado && ventanaBusqueda.horizonte === elegido && { desde: ventanaBusqueda.desde, hasta: ventanaBusqueda.hasta }) };
    const d = await pedir("desplegar", { zona: z, unidades: medios, instante: h.instante, aviso, viento_kt: h.viento[1], ...ajustes,
      objetos: resultado.objetos, relieve: h.relieve, caso: resultado.caso });
    if (deEste !== elegido || deCaso !== resultado) return;
    plan = { ...d, horizonte: elegido, zona: z, visibilidad, aviso, medios, ajustes, ...resultado.actualizado };
    plan.crudo = JSON.stringify(plan); guardado = false;  // tal como llega: es lo que se guarda con el caso
    plan.van = d.unidades.filter(u => !u.error);
    pintarPlan(); return true;
  } catch (x) { planError(x.message); } finally { b.disabled = false; }
};

/** El SRUtxt va en Latin-1, no en UTF-8. */
const bajarSru = (texto = plan.srutxt, nombre = "SRUreport.txt") => bajarFichero([Uint8Array.from(texto, c => c.charCodeAt(0) < 256 ? c.charCodeAt(0) : 63)], "text/plain", nombre);
/** El mismo informe con una sola unidad: los conversores para FMS y consolas lo piden así. */
function bajarSruDe(u) {
  const [cabeza, ...bloques] = plan.srutxt.split(/(?=\tSRU Name: )/), suyo = bloques[plan.van.indexOf(u)];
  if (suyo) bajarSru(cabeza + suyo, `SRUreport_${u.nombre.normalize("NFD").replace(/[\u0300-\u036f]/g, "").replace(/[^A-Za-z0-9-]+/g, "_").replace(/_$/, "")}.txt`);
}

/** Una ruta por aeronave, con la altura en cada punto: el SRUtxt no la lleva. */
function bajarAlturas() {
  const limpio = t => t.replace(/[<>&"]/g, " ");
  const rutas = plan.van.filter(u => u.aerea).map(u => `<rte><name>${limpio(u.nombre)}</name><desc>${u.patron}, ${enPies(u.altura_m)}, ${cifra(u.busqueda_kt)} kt</desc>` +
    u.puntos.map(([la, lo], i) => `<rtept lat="${la.toFixed(6)}" lon="${lo.toFixed(6)}"><ele>${Math.round(u.altura_m)}</ele><name>${String(i + 1).padStart(2, "0")}</name></rtept>`).join("") + "</rte>");
  bajarFichero([`<?xml version="1.0" encoding="UTF-8"?>\n<gpx version="1.1" creator="GARBI" xmlns="http://www.topografix.com/GPX/1/1">${rutas.join("\n")}</gpx>`], "application/gpx+xml", "busqueda_con_alturas.gpx");
}

/** Cómo busca una unidad, por qué, y al abrirlo, por qué no de otra manera. */
function porquePatron(u) {
  const d = nodo("details", null, "pliegue porque"), c = nodo("summary"); c.append(nodo("b", u.patron_nombre), ` (${u.patron})`);
  d.append(c, nodo("p", u.porque || ""), ...porqueNo(u));
  return d;
}
const porqueNo = u => (u.descartados ?? []).map(x => { const p = nodo("p"); p.append(nodo("b", `${x.patron}: `), x.por); return p; });
/** Qué lleva operativo y qué no, según la ficha de la unidad. */
function equipo(u) {
  const s = plan.medios?.find(m => m.nombre === u.nombre)?.sistemas ?? {}, de = v => Object.keys(s).filter(k => s[k] === v && sistemas[k]).map(k => sistemas[k]);
  return [de("si").length && `Operativo: ${de("si").join(", ")}`, de("no").length && `No disponible: ${de("no").join(", ")}`].filter(Boolean).join(". ");
}
function pintarPlan() {
  menusCaso();
  const caja = $("#plan-resultado"), p = (t, c) => nodo("p", t, c);
  caja.replaceChildren(...resumenVersion(), ...(plan.van.length ? [decision()] : []), ...plan.unidades.map(u => {
    const s = nodo("section", null, "salida"); s.append(nodo("h4", u.nombre));
    if (u.error) { s.append(p("⚠ " + u.error[0].toUpperCase() + u.error.slice(1), "ojo")); return s; }
    const t = nodo("table"), cab = nodo("tr"), fila = nodo("tr");
    for (const [n, v] of [["POC", u.poc], ["POD", u.pod], ["POS", u.pos]]) { cab.append(nodo("th", n)); fila.append(nodo("td", `${aCien(v)}`)); }
    t.append(cab, fila);
    const [, alto, az] = u.sol[1];
    const corta = iso => utc(iso, { hour: "2-digit", minute: "2-digit" });
    s.append(p(`En zona de ${corta(u.entrada)} a ${corta(u.fin)} UTC`), ...(u.patron ? [porquePatron(u)] : []), ...(u.confirmar ? [p("⚠ " + u.confirmar, "ojo")] : []), t);
    if (u.avisos.length) s.append(pliegueAvisos("avisos " + u.nombre, u.avisos));
    s.append(plegable("detalle " + u.nombre, ["Detalle"], "mas", p(`${u.en_curso ? "Cambia de zona" : "Sale"} ${hora(u.salida)} · entra ${hora(u.entrada)}`), p(`Deja la zona ${hora(u.fin)} · base ${hora(u.regreso)} UTC`),
      p(`Empieza en ${u.comienzo}`),
      ...(u.medida ? [p(u.medida.replace("\n", ". ") + ".")] : []), ...(equipo(u) ? [p(equipo(u))] : []),
      p(`Tramos cada ${cifra(u.separacion, u.separacion < 0.1 ? 3 : 2)} mn · ${cifra(u.traza_mn)} mn de búsqueda · ${cifra(u.area, 1)} mn²`),
      p(`Barrido ${cifra(u.barrido, u.barrido < 0.1 ? 3 : 2)} mn · cobertura ${cifra(u.cobertura, 1)} · esfuerzo ${cifra(u.esfuerzo, 1)} mn²`),
      p(`${u.ola == null ? "" : `Ola ${cifra(u.ola, 1)} m · `}viento ${cifra(resultado.horizontes[plan.horizonte].viento[1])} kt: ${u.factores[0] < 1 ? `el barrido se queda en el ${cifra(u.factores[0] * 100)} %` : "no reducen el barrido"}`.replace(/^v/, "V")),
      ...(u.visibilidad ? [p(`Visibilidad ${cifra(u.visibilidad.mn, 1)} mn${u.visibilidad.fuente ? `, ${u.visibilidad.fuente}` : ""}${u.visibilidad.techo_ft ? ` · techo ${cifra(u.visibilidad.techo_ft)} ft` : ""}`)] : []),
      p(`Barrido sin corregir: ${u.barrido_de || "manual"}`),
      ...(u.aerea ? [p(`Altura de búsqueda ${enPies(u.altura_m)}: ${u.altura_de || "a mano"}`)] : []),
      p(alto > 0 ? `Sol a media búsqueda: ${cifra(alto)}° de altura, al ${String(Math.round(az) % 360).padStart(3, "0")}°` : "Sol bajo el horizonte a media búsqueda")), ...(plan.srutxt ? [unBoton("Bajar su SRUtxt", () => bajarSruDe(u))] : []), botonAccion("Plan de acción (PDF)", u));
    return s;
  }));
  const total = nodo("section", null, "salida");
  total.append(nodo("h4", "En conjunto"), p(`Cubren ${cifra(plan.area, 1)} ${plan.elegida || plan.propia ? "" : `de ${cifra(plan.zona_area)} `}mn² · POC ${aCien(plan.poc)} · POS ${aCien(plan.pos)}`));
  if (plan.elegida) total.append(p(`Tamaño y sitio elegidos por GARBÍ: los que dan más POS con estas unidades.${plan.doble > plan.pos ? ` Con el doble de unidades, la POS sería del ${aCien(plan.doble)}.` : ""}`));
  if (plan.respeta_sar) total.append(p(`Límites SAR respetados: toda la búsqueda queda dentro de la zona SAR de España.`));
  if (plan.queda != null) total.append(p(`Si no aparece, en la zona ${plan.zona.nombre || ""} queda un ${cifra(plan.queda * 100, 1)} % de probabilidad.`));
  const ola = plan.ola;
  if (ola?.fuente) total.append(p(`Ola: ${ola.fuente}${ola.pasada ? `, pasada ${hora(ola.pasada)} UTC` : ""}`));
  if (ola?.boya) {
    const m = ola.boya, d = m.modelo == null ? 0 : m.altura - m.modelo;
    total.append(p(`Boya ${m.nombre}, a ${cifra(m.millas)} mn: mide ${cifra(m.altura, 1)} m a las ${hora(m.hora)}${m.modelo == null ? "" : `; el modelo daba ${cifra(m.modelo, 1)} m`}`));
    if (Math.abs(d) >= 0.3) total.append(p(`⚠ La boya mide ${cifra(Math.abs(d), 1)} m ${d > 0 ? "más" : "menos"} que el modelo: valora poner la ola a mano.`, "ojo"));
  }
  if (ola?.faltan) total.append(p("⚠ Sin altura de ola para todas las unidades: ahí el barrido solo cuenta el viento. Se puede poner a mano.", "ojo"));
  if (plan.srutxt) {
    const a = nodo("button", "Bajar SRUtxt"); a.type = "button";
    a.onclick = () => bajarSru();
    total.append(a);
    if (plan.van.some(u => u.aerea)) { const g = nodo("button", "Bajar GPX con alturas"); g.type = "button"; g.onclick = bajarAlturas; total.append(g); }
  }
  if (plan.van.length) total.append(hojasAccion(), botonRegistrar(), botonActualizar());
  caja.append(total);
  if (!plan.van.length) return;
  for (const u of plan.van) {
    for (const x of u.traza) x[0] = +new Date(x[0]);  // vale también si ya estaba pintado
    for (const x of u.sol) x[0] = +new Date(x[0]);
    u.t0 = Date.parse(u.entrada); u.t1 = Date.parse(u.fin);
  }
  plan.t0 = Math.min(...plan.van.map(u => u.traza[0][0])); plan.t1 = Math.max(...plan.van.map(u => u.traza.at(-1)[0]));
  plan.suavizado = (plan.t1 - plan.t0) / duracion() * 1.1;
  const real = posDeriva(plan.t1);
  if (real != null) total.append(p(`Contando que la zona deriva mientras se busca: POS ${aCien(real)}.`));
  pintarGraficas();
  $("#tiempo").value = 0;
  verReloj();
  fijo(); mover();
  mapa.fitBounds(L.latLngBounds(plan.van.flatMap(u => [...u.vertices, ...plan.zona.vertices])), { padding: [24, 24], animate: false });
}

/* ---------- Simulación ---------- */
/** Centro y dispersión de la nube de partículas a una hora. Antes o después de lo calculado, se queda en el extremo. */
function nubeEn(t, r = resultado) {
  const p = r.pista; if (!p.length) return null;
  const ts = p.ms ??= p.map(x => Date.parse(x[0])), k = ts.findIndex(x => x >= t);
  if (k === 0 || ts.length === 1) return p[0].slice(1);
  if (k < 0) return p.at(-1).slice(1);
  const f = (t - ts[k - 1]) / (ts[k] - ts[k - 1]);
  return [1, 2, 3, 4].map(i => mitad(p[k - 1][i], p[k][i], f));
}
/** En tanto por ciento, con los decimales que hagan falta para no decir «0,0» donde sí hay. */
const densidad = v => cifra(v * 100, v < 0.002 ? 2 : v < 0.1 ? 1 : 0);
/** Centro de la nube a una hora, con la probabilidad por mn² que hay ahí y cuánto se ha alejado de la última posición. */
function centroEn(t, sim) {
  const n = nubeEn(t); if (!n) return null;
  const p = [n[0], n[1]], h = resultado.horizontes[elegido], e = plan?.escena;
  let v = null, barrido = false;
  if (e) {
    const agua = llevar(p, t, e.t0), A = nubeEn(e.t0);
    const visto = en3d ? 0 : muestra(e.r, agua, e.visto);
    barrido = visto > 0.05;
    v = muestra(e.origen, agua) / 1000 * e.origen.maximo * A[2] * A[3] / (n[2] * n[3]) * (1 - visto);
  } else if (sim && deriva?.pico) v = muestra(sim.r, p) / (Math.max(...sim.r.valores) || 1) * deriva.pico;
  else if (h.relieve && !plan) v = muestra(h.relieve, p) / 1000 * h.relieve.maximo;
  const [la, lo] = resultado.lkp, cos = Math.cos(la * Math.PI / 180), millas = Math.hypot(p[0] - la, (p[1] - lo) * cos) * 60;
  const textos = ["Centro" + (v == null ? "" : v > 1 ? " · en menos de 1 mn²" : `${barrido ? " ya barrido · queda" : " ·"} ${densidad(v)} % por mn²`)];
  if (!resultado.hasta && millas >= 0.1) textos.push(`a ${cifra(millas, 1)} mn, al ${grados((Math.atan2((p[1] - lo) * cos, p[0] - la) * 180 / Math.PI + 360) % 360)} del LKP`);
  return { lat: p[0], lon: p[1], textos };
}
/** Lleva un punto del agua de una hora a otra: se mueve con el centro de la nube y se separa de él como ella se extiende. */
function llevar([la, lo], de, a) {
  const A = nubeEn(de), B = nubeEn(a); if (!A) return [la, lo];
  return [B[0] + (la - A[0]) * B[2] / A[2], B[1] + (lo - A[1]) * B[3] / A[3]];
}
/** El mapa de probabilidad acompaña a la nube durante la búsqueda; sin despliegue, vuelve a su sitio. */
function moverImagen(t) {
  if (detalle === "fino" && visibles.has("celdas")) imagen?.setOpacity(opaco());
  const h = resultado.horizontes[elegido], r = h.relieve, h0 = Date.parse(h.instante);
  if (r && detalle === "fino") imagen?.setBounds([llevar([r.sur, r.oeste], h0, t ?? h0), llevar([r.norte, r.este], h0, t ?? h0)]);
  if (!en3d) pintarExtras(t ?? h0);
  if (r && !en3d) contornos(r, plan ? q => llevar(q, h0, t ?? h0) : undefined);
}
function dondeEn(tr, t) {
  let k = tr.findIndex(x => x[0] > t); if (k < 0) k = tr.length - 1;
  const a = tr[Math.max(k - 1, 0)], b = tr[k], f = b[0] > a[0] ? Math.max(0, Math.min(1, (t - a[0]) / (b[0] - a[0]))) : 0;
  return [mitad(a[1], b[1], f), mitad(a[2], b[2], f)];
}
/** Posición exacta, la misma con la que se pinta lo barrido, y rumbo suavizado: gira en vez de saltar, sin ir por detrás. */
function suave(u, t) {
  const tr = u.traza, n = 16;
  if (!u.rumbos) {
    let r = null;
    // Rumbos seguidos, sin saltos de 360°.
    u.rumbos = tr.slice(1).map((b, i) => {
      const a = tr[i];
      if (Math.hypot(b[1] - a[1], b[2] - a[2]) < 1e-7) return r;
      const q = hacia([a[1], a[2]], [b[1], b[2]]);
      r = r == null ? q : r + Math.atan2(Math.sin(q - r), Math.cos(q - r));
      return r;
    });
    const primero = u.rumbos.find(x => x != null) ?? 0; u.rumbos = u.rumbos.map(x => x ?? primero);
  }
  let rumbo = 0;
  for (let i = 0; i < n; i++) {
    const q = t + ((i + .5) / n * 2 - 1) * plan.suavizado; let k = tr.findIndex(x => x[0] > q); if (k < 0) k = tr.length - 1;
    rumbo += u.rumbos[Math.max(k - 1, 0)] / n;
  }
  return { aqui: dondeEn(tr, t), rumbo };
}
/** Lo que dura la película: unos 2,5 s por tramo, para seguirla con la vista. */
const duracion = () => {
  if (!plan) return 40;
  const tramos = Math.max(...plan.van.map(u => u.puntos.length / 2));
  return Math.max(40, Math.min(240, tramos * 2.5));
};
const giroRotor = t => (t - plan.t0) / (plan.t1 - plan.t0) * duracion() * 3;
function fijo() {
  capaPlan.clearLayers();
  if (!plan.propia) L.polygon(plan.zona.vertices, { color: "#b01226", weight: 2, dashArray: "8 6", fillColor: "#d6283b", fillOpacity: 0.06, interactive: false, pane: "caso" }).addTo(capaPlan);
  for (const u of plan.van) {
    L.polyline(u.ruta, { color: "#16222b", weight: 2, dashArray: "2 6", interactive: false }).addTo(capaPlan);
    L.polygon(u.vertices, { color: "#16222b", weight: 2, fill: false }).bindTooltip(nodo("span", u.nombre), { sticky: true }).addTo(capaPlan);
    L.polyline(u.puntos, { color: "#7a0d1b", weight: 1, dashArray: "4 4", interactive: false }).addTo(capaPlan);
  }
}
const mitad = (a, b, f) => a + (b - a) * f;
/** Puntos a rumbo y distancia en mn; vale para las pocas millas de una huella. */
const desde = ([la, lo], rumbo, mn) => [la + mn * Math.cos(rumbo) / 60, lo + mn * Math.sin(rumbo) / 60 / Math.cos(la * Math.PI / 180)];
const hacia = (a, b) => Math.atan2((b[1] - a[1]) * Math.cos(a[0] * Math.PI / 180), b[0] - a[0]);

mapa.on("zoomend", () => { if (plan) mover(); });      // los iconos van con el zoom
function mover() {
  if (!plan) return moverDeriva();
  const t = mitad(plan.t0, plan.t1, $("#tiempo").value / 1000);
  let pos = 0, area = 0;
  if (Math.abs(t - (plan.flujo ?? -1e12)) > 3e5) { plan.t = t; plan.flujo = t; simbolos(); }
  plan.t = t; plan.donde = [];
  moverImagen(t);
  capaMovil.clearLayers(); pintarHecho(t);
  for (const u of plan.van) {
    const tr = u.traza, { aqui, rumbo } = suave(u, t);
    const verde = [];
    for (let j = 1; j < tr.length; j++) {
      if (tr[j][3] !== "busca" || tr[j - 1][3] !== "busca" || tr[j - 1][0] >= t) continue;
      const p = [tr[j - 1][1], tr[j - 1][2]], q = tr[j][0] <= t ? [tr[j][1], tr[j][2]] : aqui, r = hacia(p, q), w = u.barrido / 2, d = Math.PI / 2, [ta, tb] = [tr[j - 1][0], Math.min(tr[j][0], t)];
      // El agua ya mirada también se va con la deriva.
      verde.push([[llevar(desde(p, r - d, w), ta, t), llevar(desde(q, r - d, w), tb, t), llevar(desde(q, r + d, w), tb, t), llevar(desde(p, r + d, w), ta, t)]]);
    }
    if (verde.length) L.polygon(verde, { color: "#0c4a27", weight: 1, fillColor: "#1c8a4c", fillOpacity: 0.8, fillRule: "nonzero", interactive: false }).addTo(capaMovil);
    const hecho = Math.max(0, Math.min(1, (t - u.t0) / (u.t1 - u.t0)));
    pos += u.pos * hecho; area += u.area * Math.min(u.cobertura, 1) * hecho;
    if (t >= u.t0 && t <= u.t1) {
      const alcance = Math.min(u.horizonte, u.visibilidad?.mn ?? plan.visibilidad ?? Infinity);
      L.circle(aqui, { radius: alcance * 1852, color: "#0f4a96", weight: 1.5, dashArray: "3 5", fill: false, interactive: false }).addTo(capaMovil);
      // Huella: la franja que barre ahora mismo, un ancho de barrido centrado en la unidad.
      const w = u.barrido / 2, largo = Math.max(w, 0.12), q = Math.PI / 2, morro = desde(aqui, rumbo, largo), cola = desde(aqui, rumbo, -largo);
      L.polygon([desde(cola, rumbo - q, w), desde(morro, rumbo - q, w), desde(morro, rumbo + q, w), desde(cola, rumbo + q, w)],
        { color: "#fff", weight: 3, fillColor: "#19c8e6", fillOpacity: 0.75, interactive: false }).addTo(capaMovil);
      const m = +(t > u.sol[1][0]), [s0, s1] = [u.sol[m], u.sol[m + 1]], g = Math.max(0, Math.min(1, (t - s0[0]) / (s1[0] - s0[0])));
      const alto = mitad(s0[1], s1[1], g), az = mitad(s0[2], s1[2], g) * Math.PI / 180;
      if (alto > 0 && alto < 30) {
        const arco = Array.from({ length: 13 }, (_, n) => desde(aqui, az + (n - 6) * Math.PI / 36, Math.min(alcance, 3)));
        L.polygon([aqui, ...arco], { color: "#8a6a00", weight: 1, fillColor: "#ffd23f", fillOpacity: 0.45, interactive: false }).addTo(capaMovil);
      }
    }
    plan.donde.push({ nombre: u.nombre, tipo: u.tipo, aerea: u.aerea, lat: aqui[0], lon: aqui[1], rumbo, barrido: u.barrido, buscando: t >= u.t0 && t <= u.t1 });
    const e = nodo("div", null, "medio"), z = mapa.getZoom(), lado = z >= 11 ? 40 : z >= 10 ? 32 : z >= 9 ? 24 : z >= 8 ? 17 : 13; e.style.setProperty("--lado", lado + "px");
    if (z > LEJOS_ICONO) e.innerHTML = plantaUnidad(u, rumbo * 180 / Math.PI, giroRotor(t) * 180 / Math.PI); else e.append(iconoPlano(u));
    e.append(nodo("span", t >= u.t0 && t <= u.t1 ? `${u.nombre} · huella ${cifra(u.barrido, 2)} mn` : u.nombre));
    L.marker(aqui, { icon: L.divIcon({ html: e, className: "", iconSize: [lado, lado] }), interactive: false, zIndexOffset: 1000 }).addTo(capaMovil);
  }
  $("#estado").textContent = `${hora(t)} UTC · barrido ${cifra(area / (plan.elegida ? plan.area : plan.zona_area) * 100, 1)} % de la zona · POS acumulada ${aCien((posDeriva(t) ?? pos))}`;
  ponerCentro(t);
  if (en3d) pintar3d();
}
/* ---------- Deriva hacia el horizonte elegido, en 3D y sin unidades ---------- */
let deriva = null;
/** Centro y anchura de la nube de un horizonte, en grados. */
function resumen(r) {
  let s = 0, a = 0, b = 0, aa = 0, bb = 0;
  for (let i = 0; i < r.filas; i++) for (let j = 0; j < r.columnas; j++) {
    const v = r.valores[i * r.columnas + j], la = r.sur + (i + .5) * (r.norte - r.sur) / r.filas, lo = r.oeste + (j + .5) * (r.este - r.oeste) / r.columnas;
    s += v; a += v * la; b += v * lo; aa += v * la * la; bb += v * lo * lo;
  }
  a /= s; b /= s;
  return { la: a, lo: b, sla: Math.sqrt(aa / s - a * a), slo: Math.sqrt(bb / s - b * b), r };
}
/** Derrota u hora incierta: los marcos vienen calculados, desde la primera hora posible. */
function prepararNacimiento() {
  const n = resultado.nacimiento, fin = Date.parse(n.marcos.at(-1).t);
  // Solo llega a las primeras horas; más allá, la vista normal del horizonte.
  if (Date.parse(resultado.horizontes[elegido].instante) > fin + 9e5) return null;
  const marcos = n.marcos.map(m => ({ t: Date.parse(m.t), valores: m.valores })), t0 = Date.parse(resultado.caso.inicio);
  return { horizonte: elegido, de: resultado, marcos, r: n, t: t0, t0, t1: Date.parse(resultado.horizontes[elegido].instante) };
}
/** El barco abre camino: por delante de él aún no ha podido ocurrir nada, así que ahí no vale el paso siguiente. */
function barcoPerdido(valores, antes, r, g) {
  const [[a, b], [c, d]] = [resultado.lkp, resultado.hasta], cos = Math.cos(a * Math.PI / 180), lat = mitad(a, c, g), lon = mitad(b, d, g);
  const rumbo = Math.atan2((d - b) * cos, c - a), [n, e] = [Math.cos(rumbo), Math.sin(rumbo) * cos];
  for (let i = 0; i < r.filas; i++) for (let j = 0; j < r.columnas; j++) {
    const la = r.sur + (i + .5) * (r.norte - r.sur) / r.filas, lo = r.oeste + (j + .5) * (r.este - r.oeste) / r.columnas, k = i * r.columnas + j;
    if ((la - lat) * n + (lo - lon) * e > 0) valores[k] = Math.min(valores[k], antes[k]);
  }
  return { nombre: "Aquí iría a esta hora", aerea: false, porPopa: true, lat, lon, rumbo, buscando: false };
}
function escenaNacimiento() {
  const { marcos, r, t } = deriva, i = marcos.findIndex(m => m.t >= t), B = marcos.at(i), A = marcos[Math.max(0, i - 1)];
  const f = B.t > A.t ? Math.min(1, Math.max(0, (t - A.t) / (B.t - A.t))) : 1, valores = A.valores.map((v, k) => mitad(v, B.valores[k], f));
  const van = [], ultima = Date.parse(resultado.caso.ultima);
  if (resultado.hasta && !resultado.travesia && t <= ultima) van.push(barcoPerdido(valores, A.valores, r, (t - deriva.t0) / (ultima - deriva.t0)));
  deriva.pico = Math.max(...valores) / 1000 * r.maximo;
  return { r: { ...r, valores }, sinZonas: true, van, giro: 0,
    nota: "La probabilidad nace a lo largo de la ruta según la hora posible, y desde ahí deriva y se extiende." };
}
function prepararDeriva() {
  if (resultado.nacimiento) return prepararNacimiento();
  const hs = resultado.horizontes.slice(0, elegido + 1);
  if (resultado.hasta || hs.some(h => !h.relieve)) return null;
  const pasos = hs.map(h => ({ ...resumen(h.relieve), t: Date.parse(h.instante) })), p = pasos[0], ini = Date.parse(resultado.caso.inicio);
  // Al empezar, la primera nube encogida al error de la última posición (la mitad cae dentro de ese radio).
  const cero = Math.max(resultado.caso.error_posicion, 0.05) / 1.177 / 60, sla = Math.min(p.sla, cero), slo = Math.min(p.slo, cero / Math.cos(p.la * Math.PI / 180));
  for (const q of pasos) q.pico = q.r.maximo;
  pasos.unshift({ ...p, la: resultado.lkp[0], lo: resultado.lkp[1], sla, slo, pico: p.pico * p.sla * p.slo / (sla * slo), t: ini, origen: p });
  const N = 96, cos = Math.cos(p.la * Math.PI / 180), fin = pasos.at(-1).t,
    nubes = [...pasos, ...resultado.pista.filter(q => (Date.parse(q[0]) - fin) * (fin - ini) <= 0).map(([, la, lo, sla, slo]) => ({ la, lo, sla, slo }))],
    lim = (k, s) => [Math.min(...nubes.map(q => q[k] - 2.6 * q[s])), Math.max(...nubes.map(q => q[k] + 2.6 * q[s]))];
  const [sur, norte] = lim("la", "sla"), [oeste, este] = lim("lo", "slo"), alto = norte - sur, ancho = (este - oeste) * cos;
  const filas = Math.max(8, Math.round(N * alto / Math.max(alto, ancho))), columnas = Math.max(8, Math.round(N * ancho / Math.max(alto, ancho)));
  let tierra = "";
  for (let i = 0; i < filas; i++) for (let j = 0; j < columnas; j++) {
    const la = sur + (i + .5) * alto / filas, lo = oeste + (j + .5) * (este - oeste) / columnas;
    tierra += +hs.some(({ relieve: r }) => {
      const a = Math.floor((la - r.sur) / (r.norte - r.sur) * r.filas), b = Math.floor((lo - r.oeste) / (r.este - r.oeste) * r.columnas);
      return a >= 0 && b >= 0 && a < r.filas && b < r.columnas && r.tierra[a * r.columnas + b] === "1";
    });
  }
  return { horizonte: elegido, de: resultado, pasos, r: { sur, norte, oeste, este, filas, columnas, tierra, maximo: 1 }, t: ini, t0: ini, t1: pasos.at(-1).t };
}
/** Densidad entre dos horizontes: cada nube se lleva al centro y la anchura intermedios y se funde con la otra. */
function escenaDeriva() {
  if (!resultado || plan) return null;
  if (!deriva || deriva.horizonte !== elegido || deriva.de !== resultado) { parar(); deriva = null; $("#tiempo").value = 1000; }
  deriva ??= prepararDeriva();
  if (!deriva) return null;
  if ($("#tiempo").value >= 1000) { deriva.pico = resultado.horizontes[elegido].relieve?.maximo; return null; }   // al final, la vista normal del horizonte
  if (deriva.marcos) return escenaNacimiento();
  const { pasos, r, t } = deriva, atras = deriva.t1 < deriva.t0 ? -1 : 1;
  const k = Math.max(1, pasos.findIndex(p => (p.t - t) * atras >= 0)), A = pasos[k - 1], B = pasos[k], f = (t - A.t) / (B.t - A.t);
  // El centro y la anchura de cada hora los da el motor; entre horizontes solo se interpola la forma.
  const [la, lo, sla, slo] = nubeEn(t) ?? ["la", "lo", "sla", "slo"].map(q => mitad(A[q], B[q], f));
  const leer = (P, x, y) => {
    const o = P.origen ?? P, q = P.r, i = (o.la + y * o.sla - q.sur) / (q.norte - q.sur) * q.filas - .5, j = (o.lo + x * o.slo - q.oeste) / (q.este - q.oeste) * q.columnas - .5;
    const a = Math.floor(i), b = Math.floor(j);
    if (a < 0 || b < 0 || a >= q.filas - 1 || b >= q.columnas - 1) return 0;
    const v = (m, n) => q.valores[m * q.columnas + n];
    return mitad(mitad(v(a, b), v(a, b + 1), j - b), mitad(v(a + 1, b), v(a + 1, b + 1), j - b), i - a);
  };
  const valores = new Float64Array(r.filas * r.columnas); let tope = 1;
  for (let i = 0; i < r.filas; i++) for (let j = 0; j < r.columnas; j++) {
    const y = (r.sur + (i + .5) * (r.norte - r.sur) / r.filas - la) / sla, x = (r.oeste + (j + .5) * (r.este - r.oeste) / r.columnas - lo) / slo;
    const v = mitad(leer(A, x, y), leer(B, x, y), f); valores[i * r.columnas + j] = v; tope = Math.max(tope, v);
  }
  // El pico sale del cálculo: sube o baja con él, comprimido para que el más bajo siga viéndose.
  const masa = P => P.pico * P.sla * P.slo, pico = deriva.pico = masa(A) ** (1 - f) * masa(B) ** f / (sla * slo), altura = (pico / Math.max(...pasos.map(q => q.pico))) ** 0.2;
  return { r: { ...r, valores: valores.map(v => v / tope * 1000 * altura), tope: altura }, sinZonas: true, rastro: rastro(t),
    nota: `La altura sigue al pico de probabilidad, comprimida. El color va del borde al máximo de esa hora.` };
}
/** Por dónde ha ido el centro de la nube desde el principio hasta esa hora. */
function rastro(t) {
  if (!visibles.has("trackline")) return null;
  const p = resultado.pista, signo = resultado.horizontes[elegido].instante < resultado.caso.inicio ? -1 : 1, puntos = (signo < 0 ? [...p].reverse() : p).filter(x => (Date.parse(x[0]) - t) * signo < 0);
  return [resultado.lkp, ...puntos.slice(1).map(x => [x[1], x[2]]), nubeEn(t)].filter(Boolean).map(x => x.slice(0, 2));
}
function moverDeriva() {
  if (!deriva) return;
  deriva.t = mitad(deriva.t0, deriva.t1, $("#tiempo").value / 1000);
  const h = (deriva.t - deriva.t0) / 36e5;
  $("#estado").textContent = `${h < 0 ? "−" : "+"}${cifra(Math.abs(h), 1)} h · ${hora(deriva.t)} UTC · deriva ${h < 0 ? "hacia atrás" : "hacia delante"}`;
  seguirHorizonte(deriva.t); en3d ? pintar3d() : dibujarDeriva();
  $("#estado").textContent += deriva?.pico > 1 ? " · concentrada en menos de 1 mn²" : deriva?.pico ? ` · pico ${densidad(deriva.pico)} % por mn²` : "";
}
/** La barra de tiempo sale con un despliegue o, sin él, para ver la deriva. */
function verReloj(sigue) {
  if (!plan && !(sigue && deriva?.horizonte === elegido && deriva.de === resultado)) { $("#tiempo").value = 1000; escenaDeriva(); }
  $("#leyenda").hidden = !plan || en3d;
  $("#reloj").hidden = !(plan || deriva);
  if (!plan && deriva) moverDeriva();
  mapa.invalidateSize();
}

/* ---------- La misma simulación en 3D ---------- */
/* Alcance lateral por el cubo inverso: p(x) = 1 − exp(−k/x²), con k = W²/4π para que el área de la campana sea W.
   En pasadas paralelas los k/x² se suman, y la media da la POD ideal del manual, erf(√π/2·C). */
/** Lo que hace falta para la simulación. La malla `c` va con el agua: es la posición de cada punto a la hora del horizonte. */
function prepararEscena() {
  const h = resultado.horizontes[plan.horizonte], r = h.relieve, N = 150, t0 = Date.parse(h.instante);
  if (!r) return null;
  const [las, los] = [0, 1].map(k => [...plan.zona.vertices, ...plan.van.filter(u => u.patron && !["PS", "CS"].includes(u.patron)).flatMap(u => u.vertices)].map(v => v[k])), aire = 0.3;
  const borde = (a, i) => { const [m, M] = [Math.min(...a), Math.max(...a)]; return i ? M + (M - m) * aire : m - (M - m) * aire; };
  const sur = borde(las, 0), norte = borde(las, 1), oeste = borde(los, 0), este = borde(los, 1);
  const cos = Math.cos((sur + norte) / 2 * Math.PI / 180), alto = (norte - sur) * 60, ancho = (este - oeste) * 60 * cos;
  const filas = Math.max(2, Math.round(N * alto / Math.max(alto, ancho))), columnas = Math.max(2, Math.round(N * ancho / Math.max(alto, ancho)));
  const total = filas * columnas, pasadas = Array(total), masa = new Float64Array(total), dentroZona = new Uint8Array(total); let tierra = "";
  const xy = ([la, lo]) => [(lo - oeste) * 60 * cos, (la - sur) * 60];
  const dentro = (x, y, vs) => { let si = false; for (let i = 0, j = vs.length - 1; i < vs.length; j = i++) if (vs[i][1] > y !== vs[j][1] > y && x < (vs[j][0] - vs[i][0]) * (y - vs[i][1]) / (vs[j][1] - vs[i][1]) + vs[i][0]) si = !si; return si; };
  const cerca = (x, y, [x0, y0, x1, y1]) => {
    const l2 = (x1 - x0) ** 2 + (y1 - y0) ** 2, f = l2 ? Math.max(0, Math.min(1, ((x - x0) * (x1 - x0) + (y - y0) * (y1 - y0)) / l2)) : 0;
    return [f, 1 / Math.max(1e-6, (x - x0 - f * (x1 - x0)) ** 2 + (y - y0 - f * (y1 - y0)) ** 2)];
  };
  const van = plan.van.map(u => {
    const b = u.traza.filter(x => x[3] === "busca"), par = (f, a, q) => [...xy(f(a)), ...xy(f(q)), a[0], q[0]];
    const recta = x => [x[1], x[2]], agua = u.patron === "OS" ? recta : x => llevar([x[1], x[2]], x[0], t0);   // lo pegado a tierra no deriva
    return { pod: u.pod, k: u.barrido ** 2 / 4 / Math.PI, suyos: [], vs: u.vertices.map(xy), plano: b.slice(1).map((q, i) => par(recta, b[i], q)),
      tramos: b.slice(1).map((q, i) => {
        // Las distancias se miden cuando pasa la unidad, no a la hora del horizonte.
        const A = nubeEn(b[i][0]), B = nubeEn(t0), e = A && u.patron !== "OS" ? A[2] * A[3] / (B[2] * B[3]) : 1;
        return [...par(agua, b[i], q), 1 / e];
      }) };
  });
  const zona = plan.zona.vertices.map(xy);
  const punto = c => [sur + (Math.floor(c / columnas) + .5) * (norte - sur) / filas, oeste + (c % columnas + .5) * (este - oeste) / columnas];
  for (let c = 0; c < total; c++) {
    const p = punto(c), [x, y] = xy(p);
    dentroZona[c] = +dentro(x, y, zona);
    masa[c] = muestra(r, p) / 1000 * r.maximo * alto * ancho / total;
    tierra += r.tierra[Math.max(0, Math.min(r.filas - 1, Math.floor((p[0] - r.sur) / (r.norte - r.sur) * r.filas))) * r.columnas + Math.max(0, Math.min(r.columnas - 1, Math.floor((p[1] - r.oeste) / (r.este - r.oeste) * r.columnas)))];
    for (const u of van) if (dentro(x, y, u.vs)) u.suyos.push([x, y]);
  }
  // Sin deriva, la media de cada unidad en su parte tiene que ser su POD: con mal tiempo es la normal, menor que la del cubo inverso.
  for (const u of van) {
    const suma = u.suyos.map(([x, y]) => u.plano.reduce((a, q) => a + cerca(x, y, q)[1], 0)), media = f => suma.reduce((a, v) => a + 1 - Math.exp(-u.k * f * v), 0) / (suma.length || 1);
    // Nunca por encima de la curva teórica: con mucha cobertura la POD roza el 100 % y la cuenta se dispararía.
    let a = 1e-3, b = 1;
    for (let n = 0; n < 30; n++) { const m = Math.sqrt(a * b); media(m) < u.pod ? a = m : b = m; }
    u.k *= a;
  }
  for (let c = 0; c < total; c++) {
    const [x, y] = xy(punto(c)), l = [];
    for (const u of van) for (const q of u.tramos) {
      const [f, d] = cerca(x, y, q), v = u.k * d * q[6];
      if (v > 2e-3) l.push([q[4] + f * (q[5] - q[4]), v]);
    }
    if (l.length) pasadas[c] = l.sort((a, b) => a[0] - b[0]);
  }
  return { r: { sur, norte, oeste, este, filas, columnas, tierra, maximo: r.maximo }, origen: r, t0, pasadas, masa, dentroZona, punto, visto: new Float64Array(total) };
}
/** Valor de una malla en un punto, entre celdas; 0 fuera. */
function muestra(r, [la, lo], valores = r.valores) {
  const i = (la - r.sur) / (r.norte - r.sur) * r.filas - .5, j = (lo - r.oeste) / (r.este - r.oeste) * r.columnas - .5, a = Math.floor(i), b = Math.floor(j);
  const v = (p, q) => p >= 0 && q >= 0 && p < r.filas && q < r.columnas ? valores[p * r.columnas + q] : 0;
  return mitad(mitad(v(a, b), v(a, b + 1), j - b), mitad(v(a + 1, b), v(a + 1, b + 1), j - b), i - a);
}
/** POS hasta una hora, contando que la zona deriva bajo las unidades. Deja en `visto` la POD de cada punto. */
function posDeriva(t) {
  const e = plan.escena ??= prepararEscena(); if (!e) return null;
  let pos = 0;
  for (let c = 0; c < e.visto.length; c++) {
    let suma = 0;
    for (const [q, v] of e.pasadas[c] ?? []) { if (q > t) break; suma += v; }
    e.visto[c] = suma ? 1 - Math.exp(-suma) : 0;
    pos += e.masa[c] * e.visto[c];
  }
  return pos;
}
/** En 3D, solo la probabilidad y su deriva; las unidades y lo barrido se ven en el mapa. */
function escena3d() {
  if (!plan?.donde || plan.horizonte !== elegido) return escenaDeriva();
  const e = plan.escena; if (!e) return null;
  // La altura se compara con la nube más apretada de la búsqueda, para que siempre quepa.
  const ancho = t => { const q = nubeEn(t); return q ? q[2] * q[3] : 1; };
  const minimo = e.minimo ??= Math.min(...Array.from({ length: 25 }, (_, i) => ancho(mitad(plan.t0, plan.t1, i / 24)))), alto = minimo / ancho(plan.t);
  const o = e.origen, valores = Float64Array.from(o.valores, (_, c) => {
    const i = Math.floor(c / o.columnas), j = c % o.columnas;
    return muestra(o, llevar([o.sur + (i + .5) * (o.norte - o.sur) / o.filas, o.oeste + (j + .5) * (o.este - o.oeste) / o.columnas], plan.t, e.t0)) * alto;
  });
  return { r: { ...o, valores }, rastro: resultado.hasta ? null : rastro(plan.t),
    nota: "Probabilidad y deriva, sin contar lo ya barrido. Las unidades se ven en el mapa." };
}

function parar() { cancelAnimationFrame(andando); andando = null; $("#marcha").textContent = "▶"; $("#marcha").setAttribute("aria-label", "Reproducir"); }
/** `sentido`: 1 hacia delante, -1 marcha atrás. */
function andar(sentido = 1) {
  cancelAnimationFrame(andando);
  const r = $("#tiempo"); if (sentido > 0 && +r.value >= 1000) r.value = 0;
  $("#marcha").textContent = sentido > 0 ? "❚❚" : "◀"; $("#marcha").setAttribute("aria-label", sentido > 0 ? "Pausar" : "Marcha atrás");
  let antes = performance.now(), v = +r.value;
  const paso = ahora => {
    if (ahora - antes > 40) { v = Math.max(0, v + sentido * (ahora - antes) / duracion() * $("#ritmo").value); antes = ahora; r.value = v; mover(); }
    if (sentido > 0 ? v >= 1000 : v <= 0) return parar();
    andando = requestAnimationFrame(paso);
  };
  r.step = "any"; andando = requestAnimationFrame(paso);
}
/* Un toque, adelante o pausa. Mantenido, marcha atrás hasta que se suelta. */
{
  const b = $("#marcha"); let espera = null, atras = false;
  const suelta = () => { clearTimeout(espera); if (atras) parar(); };
  b.addEventListener("pointerdown", e => { if (e.button) return; atras = false; b.setPointerCapture(e.pointerId); espera = setTimeout(() => { atras = true; andar(-1); }, 350); });
  b.addEventListener("pointerup", suelta); b.addEventListener("pointercancel", suelta); b.addEventListener("contextmenu", e => e.preventDefault());
  b.addEventListener("click", () => { if (atras) { atras = false; return; } andando ? parar() : andar(); });
  // Con el teclado, la flecha izquierda.
  b.addEventListener("keydown", e => { if (e.key === "ArrowLeft" && !e.repeat) andar(-1); }); b.addEventListener("keyup", e => { if (e.key === "ArrowLeft") parar(); });
  b.title = "Reproducir. Mantener pulsado: marcha atrás";
}
$("#tiempo").addEventListener("input", () => { parar(); mover(); });
