"use strict";
/* SAR Action: la hoja de cada unidad y la general. Lo que el motor no sabe se escribe aquí; lo vacío sale «Por rellenar». */
const CAMPOS_ACCION = [ // clave, texto, ejemplo, ¿se recuerda de un caso a otro?
  ["canal", "Canal de trabajo", ""], ["canal2", "Canal alternativo", ""], ["osc", "Coordinador en el lugar (OSC)", ""], ["coordina", "Coordina la misión", "", 1],
  ["partes", "Partes: cada cuánto y qué", "", 1], ["separacion", "Separación entre aeronaves", ""], ["mar", "Mar y visibilidad", ""],
  ["descripcion", "Descripción del objeto", "Sin nombres, teléfonos ni datos médicos"], ["hallazgo", "Si hay hallazgo", "", 1], ["al_salir", "Al dejar la zona", "", 1]];
const accion = { nombre: "", simulacion: true, campos: {}, alturas: {} };
try {
  const d = JSON.parse(localStorage.getItem("deriva-accion")) ?? {};
  for (const [k, , , fijo] of CAMPOS_ACCION) if (fijo && typeof d[k] === "string") accion.campos[k] = d[k];
} catch { /* sin almacén: se escriben otra vez */ }
/** La ola y la visibilidad del plan, para que «Mar y visibilidad» no salga vacío. */
function marDelPlan(solo) {
  const olas = plan.van.filter(u => u.ola != null && (!solo || u.nombre === solo)).map(u => u.ola);
  const peor = plan.van.filter(u => u.visibilidad?.fuente && (!solo || u.nombre === solo)).map(u => u.visibilidad).sort((a, b) => a.mn - b.mn)[0];
  const ver = `Visibilidad: ${peor ? `${cifra(peor.mn, 1)} mn, ${peor.fuente}${peor.techo_ft ? `; techo ${cifra(peor.techo_ft)} ft` : ""}` : "por rellenar"}`;
  if (!olas.length) return peor ? ver : "";
  const [a, b] = [Math.min(...olas), Math.max(...olas)].map(x => cifra(x, 1)), de = plan.ola?.fuente;
  return `Ola ${a === b ? a : `de ${a} a ${b}`} m (${de}). ${ver}`;
}
/** Un canal o un coordinador de otro caso no puede colarse en este. */
function accionNuevoCaso() {
  Object.assign(accion, { nombre: "", simulacion: modo !== "emergencia", alturas: {}, campos: Object.fromEntries(CAMPOS_ACCION.filter(([k, , , fijo]) => fijo && accion.campos[k]).map(([k]) => [k, accion.campos[k]])) });
}

function datosAccion(solo) {
  const h = resultado.horizontes[plan.horizonte], z = plan.zona, iso = t => new Date(t).toISOString(), fin = Date.parse(resultado.pista.at(-1)?.[0]);
  const unidades = plan.van.map(u => {
    const la = u.vertices.reduce((s, v) => s + v[0], 0) / u.vertices.length, lo = u.vertices.reduce((s, v) => s + v[1], 0) / u.vertices.length;
    const tiempo = [u.t0, (u.t0 + u.t1) / 2, u.t1].flatMap(t => {
      const f = flujoEn(la, lo, t); if (!f) return [];
      return [{ hora: iso(t), viento_desde: (aRumbo(f.viento) + 180) % 360, viento_kt: Math.hypot(...f.viento),
        ...(f.corriente && { corriente_hacia: aRumbo(f.corriente), corriente_kt: Math.hypot(...f.corriente) }) }];
    });
    // Más allá de lo calculado la nube no se mueve: mejor callar que decir que no deriva.
    const a = nubeEn(u.t0), b = nubeEn(u.t1), y = a && (b[0] - a[0]) * 60, x = a && (b[1] - a[1]) * 60 * Math.cos(a[0] * Math.PI / 180);
    const { nombre, tipo, base, altura_m, puntos, vertices, busqueda_kt, separacion, barrido, cobertura, area, poc, pod, pos, avisos } = u;
    return { nombre, tipo, base, altura_m, puntos, vertices, busqueda_kt, separacion, barrido, cobertura, area, poc, pod, pos, avisos, tiempo, sol: u.sol[1].slice(1),
      en_curso: !!u.en_curso, cambios: u.cambios ?? [], horas: { salida: iso(u.salida), entrada: iso(u.entrada), fin: iso(u.fin), regreso: iso(u.regreso) }, deriva: a && u.t1 <= fin ? [Math.hypot(x, y), aRumbo([x, y])] : null };
  });
  return { caso: accion.nombre.trim() || "Caso " + hora(resultado.caso.inicio), objetos: resultado.objetos, lkp: resultado.lkp, hasta: resultado.hasta, inicio: resultado.caso.inicio,
    ultima: resultado.caso.ultima, aviso: plan.aviso, instante: h.instante, zona: { nombre: `${z.nombre} ${h.etiqueta}`, vertices: z.vertices, largo: z.largo, ancho: z.ancho, eje: z.eje, area: plan.zona_area },
    unidades, poc: Math.min(plan.poc, 1), pos: Math.min(plan.pos, 1), campos: { ...accion.campos, mar: accion.campos.mar || marDelPlan(solo), alturas: accion.alturas }, simulacion: accion.simulacion, solo, frio: frioDe(plan.horizonte),
    version: plan.version ?? 1, actualizado: plan.actualizado ?? null, cambios: plan.cambios ?? [] };
}

function botonAccion(texto, u) {
  const b = nodo("button", texto, "accion" + (u ? "" : " principal")); b.type = "button";
  b.onclick = async () => {
    const fallo = t => { const f = $(".hojas .fallo"); f.textContent = t || ""; f.hidden = !t; if (t) f.scrollIntoView({ block: "center" }); };
    b.disabled = true; fallo();
    try { await frioListo; await bajarPdf("accion", datosAccion(u?.nombre ?? null), `${accion.simulacion ? "SIMULACION_" : ""}${u ? "Plan_accion_" + u.nombre : "SAR_Action"}_${plan.van[0].salida.slice(0, 10)}${plan.version > 1 ? "_v" + plan.version : ""}`); }
    catch (x) { fallo(x.message); } finally { b.disabled = false; }
  };
  return b;
}

function hojasAccion() {
  const caja = nodo("div", null, "hojas"), marca = nodo("input"), l = nodo("label", "Simulación, no operativo", "linea"), d = nodo("details"), s = nodo("summary"), f = nodo("p", null, "fallo");
  const aereas = plan.van.filter(u => u.aerea);
  const contar = () => {
    const faltan = CAMPOS_ACCION.filter(([k]) => !accion.campos[k]).length + aereas.filter(u => !accion.alturas[u.nombre]).length;
    s.textContent = "Datos para las hojas" + (faltan ? ` · ${faltan} por rellenar` : "");
  };
  const campo = (texto, valor, pista, poner, largo = 300) => {
    const e = nodo("label", texto), x = nodo("input"); x.value = valor ?? ""; x.placeholder = pista; x.maxLength = largo;
    x.oninput = () => { poner(x.value.trim()); contar(); }; e.append(x); d.append(e);
  };
  marca.type = "checkbox"; marca.checked = accion.simulacion; marca.onchange = () => { accion.simulacion = marca.checked; }; l.prepend(marca);
  f.hidden = true; f.setAttribute("role", "alert"); d.append(s);
  campo("Nombre del caso", accion.nombre, "Caso " + hora(resultado.caso.inicio), v => { accion.nombre = v; }, 60);
  for (const u of aereas) campo(`Altura de búsqueda de ${u.nombre}`, accion.alturas[u.nombre], `el cálculo usa ${cifra(u.altura_m)} m`, v => { accion.alturas[u.nombre] = v; }, 60);
  for (const [k, texto, pista, fijo] of CAMPOS_ACCION) campo(texto, accion.campos[k], k === "mar" ? marDelPlan() : pista, v => {
    accion.campos[k] = v;
    if (fijo) try { localStorage.setItem("deriva-accion", JSON.stringify(Object.fromEntries(CAMPOS_ACCION.filter(c => c[3]).map(([c]) => [c, accion.campos[c] ?? ""])))); } catch { /* solo esta sesión */ }
  });
  contar(); caja.append(botonAccion("SAR Action completo (PDF)"), l, f, d);
  return caja;
}

/* Informe backtrack o forward: sale del resultado en pantalla, sin repetir el cálculo y sin necesidad de desplegar. */
const esAtras = () => resultado.horizontes[0].etiqueta.startsWith("-");
function pintarInformeDeriva() {
  const b = $("#informe-deriva");
  b.hidden = !resultado.horizontes.some(h => h.relieve); b.textContent = esAtras() ? "Informe backtrack" : "Informe forward";
  $("#informe-deriva-error").hidden = true;
}
function datosDeriva() {
  const r = resultado, atras = esAtras();
  return { caso: accion.nombre.trim() || "Caso " + hora(r.caso.inicio), objetos: r.objetos, atras, lkp: r.lkp, hasta: r.hasta, viaje: r.travesia?.viaje ?? null, inicio: r.caso.inicio, ultima: r.caso.ultima,
    fuentes: r.fuentes, avisos: r.avisos, simulacion: accion.simulacion,
    ais: atras && r.ais?.lista ? { ventana: r.ais.ventana, total: r.ais.total, inventado: r.ais.inventado, avisos: r.ais.avisos ?? [],
      barcos: r.ais.lista.slice(0, 8).map(b => ({ id: b.id, nombre: b.nombre, tipo: b.tipo, instante: haceAis(b.hace_h), hace_h: b.hace_h, lat: b.lat, lon: b.lon, nivel: b.nivel, relativa: b.relativa, hueco: b.huecos.length > 0 })) } : null,
    busqueda: !atras && plan?.aceptada ? { horas: r.horizontes[plan.horizonte].horas, aceptada: plan.aceptada, propia: !!plan.propia, elegida: !!plan.elegida, vertices: plan.entera?.vertices ?? plan.zona.vertices, area: plan.area,
      poc: Math.min(plan.poc, 1), pos: Math.min(plan.pos, 1), optima: plan.propia ? plan.optimaPos : null,
      unidades: plan.van.map(u => ({ nombre: u.nombre, entrada: u.entrada, fin: u.fin, area: u.area, poc: Math.min(u.poc, 1), pod: u.pod, pos: Math.min(u.pos, 1) })) } : null,
    horizontes: r.horizontes.map(h => {
      const zona = c => h.zonas.find(z => z.capa === c) ?? null, todoCosta = atras && !h.mar && h.varadas > 0;
      return { horas: h.horas, instante: h.instante, costa: Math.min(h.varadas, 1), viento: h.viento, corriente: h.corriente, puntos: h.en_costa,
        ...(h.mar ?? (todoCosta ? {} : { prioritaria: zona("prioritaria"), amplia: zona("amplia"), relieve: h.relieve })) };
    }) };
}
$("#informe-deriva").onclick = async e => {
  const b = e.currentTarget, f = $("#informe-deriva-error"); b.disabled = true; f.hidden = true;
  try { const d = datosDeriva(); await bajarPdf("deriva", d, `${d.simulacion ? "SIMULACION_" : ""}${d.atras ? "Backtrack" : "Forward"}_${d.ultima.slice(0, 10)}`); }
  catch (x) { f.textContent = x.message; f.hidden = false; } finally { b.disabled = false; }
};
