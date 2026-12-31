"use strict";
/* SAR Report: un parte por caso, numerado. Lo hecho sale del registro de guardia; aquí se escribe lo que solo sabe quien coordina. */
const ESTADOS_CASO = { curso: "En curso", hallado: "Localizado", suspendido: "Suspendido", cerrado: "Cerrado sin localizar" };
const CAMPOS_REPORTE = { // clave: [texto, ejemplo, ¿solo en el final?]
  resumen: ["Qué ha pasado", "Dos o tres frases. Sin nombres, teléfonos ni datos médicos"], planes: ["Próximos pasos", "Relevos, siguiente zona, próxima revisión"],
  hipotesis: ["¿Se cumplió la hipótesis?", "", 1], comunicaciones: ["¿Funcionaron las comunicaciones?", "", 1], positivo: ["Salió bien", "", 1], mejorar: ["A mejorar", "Sin buscar culpables", 1] };
let reportes = {};
try { reportes = JSON.parse(localStorage.getItem("deriva-reportes")) ?? {}; } catch { errorDiario("Los datos guardados de los SAR Report no se pueden leer."); }
function guardarReportes() {
  try { localStorage.setItem("deriva-reportes", JSON.stringify(reportes)); }
  catch { errorDiario("No se ha podido guardar en este navegador: baja el SAR Report antes de cerrar."); }
}
/** Lo que se sabía del caso al registrar la salida; después la pantalla puede estar en otro caso. */
function contextoSalida(datos, u) {
  const { lkp, hasta, inicio, ultima, aviso, instante, zona } = datos, d = datos.unidades.find(x => x.nombre === u.nombre);
  return { tipo: u.tipo, lkp, hasta, inicio, ultima, aviso, instante, zona, tiempo: d.tiempo, ola: u.ola ?? null, frio: datos.frio };
}

function pintarReportes() {
  const caja = $("#diario-reportes"), casos = [...new Set(diario.map(s => s.caso))], abiertos = new Set([...caja.querySelectorAll("details[open]")].map(d => d.dataset.caso));
  // Al borrar todas las salidas de un caso se va también lo escrito para él.
  const sobran = Object.keys(reportes).filter(k => !casos.includes(k)); for (const k of sobran) delete reportes[k]; if (sobran.length) guardarReportes();
  caja.replaceChildren(...casos.map(c => tarjetaReporte(c, abiertos.has(c))));
}
function tarjetaReporte(caso, abierto) {
  const salidas = diario.filter(s => s.caso === caso), r = reportes[caso] ??= { numero: 1, estado: "curso", campos: {}, simulacion: salidas[0].simulacion ?? true, emitido: false };
  const caja = nodo("section", null, "apunte reporte"), final = r.estado !== "curso", fallo = nodo("p", null, "fallo"), d = nodo("details");
  const cambio = () => { guardarReportes(); pintarReportes(); }, boton = (t, f, clase) => { const b = nodo("button", t, clase); b.type = "button"; b.onclick = () => f(b); return b; };
  fallo.hidden = true; fallo.setAttribute("role", "alert");
  const lanzar = async (b, hacer) => {
    b.disabled = true; fallo.hidden = true;
    try { await hacer(); } catch (x) { fallo.textContent = x.message; fallo.hidden = false; } finally { b.disabled = false; }
  };
  const cuerpo = formato => ({ salidas, numero: r.numero, estado: r.estado, campos: r.campos, simulacion: r.simulacion, formato });
  caja.append(nodo("b", caso), nodo("p", `Parte n.º ${r.numero} · ${final ? "final" : r.numero === 1 ? "inicial" : "de seguimiento"}`));
  const e = nodo("select"), l = nodo("label", "Estado del caso"); e.append(...Object.entries(ESTADOS_CASO).map(([v, t]) => new Option(t, v, false, v === r.estado)));
  e.onchange = () => { r.estado = e.value; cambio(); }; l.append(e); caja.append(l);
  caja.append(boton("SAR Report (PDF)", b => lanzar(b, async () => {
    await bajarPdf("reporte", cuerpo("pdf"), `${r.simulacion ? "SIMULACION_" : ""}SAR_Report_${r.numero}_${caso}`); r.emitido = true; cambio();
  }), "principal"));
  const fila = nodo("div", null, "fila");
  fila.append(boton("Copiar como texto", b => lanzar(b, async () => {
    const { texto } = await pedir("reporte", cuerpo("texto"));
    try { await navigator.clipboard.writeText(texto); } catch { throw Error("El navegador no deja copiar. Baja el PDF."); }
    b.textContent = "Copiado"; r.emitido = true; guardarReportes();
  })));
  if (r.emitido) fila.append(boton(`Empezar parte n.º ${r.numero + 1}`, () => { r.numero++; r.emitido = false; cambio(); }));
  const resumen = nodo("summary"), contar = () => {
    const faltan = Object.entries(CAMPOS_REPORTE).filter(([k, [, , fin]]) => !r.campos[k] && (final ? k !== "planes" : !fin)).length;
    resumen.textContent = "Lo que escribes tú" + (faltan ? ` · ${faltan} por rellenar` : "");
  };
  d.dataset.caso = caso; d.open = abierto; d.append(resumen);
  for (const [k, [texto, pista, fin]] of Object.entries(CAMPOS_REPORTE)) {
    if (final ? k === "planes" : fin) continue;
    const t = nodo("textarea"), et = nodo("label", texto); t.maxLength = 1200; t.value = r.campos[k] ?? ""; t.placeholder = pista;
    t.oninput = () => { r.campos[k] = t.value.trim(); contar(); guardarReportes(); }; et.append(t); d.append(et);
  }
  const m = nodo("input"), lm = nodo("label", "Simulación, no operativo", "linea"); m.type = "checkbox"; m.checked = r.simulacion; m.onchange = () => { r.simulacion = m.checked; guardarReportes(); }; lm.prepend(m);
  contar(); caja.append(fila, fallo, lm, d);
  return caja;
}
pintarReportes();
