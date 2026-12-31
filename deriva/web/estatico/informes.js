"use strict";
/* Registro de guardia: qué ha hecho cada unidad de verdad. Vive solo en este navegador; el PDF lo compone el motor. */
const PASOS = [["salida", "Ha salido"], ["entrada", "Entra en zona"], ["fin", "Deja la zona"], ["regreso", "En base"]];
/** Un vuelo que cambia de zona son dos apuntes: ni sale de base otra vez ni ha vuelto. */
const hito = (s, k) => k === "regreso" && s.sigue ? "Pasó a otra zona" : k === "salida" && s.viene ? "Dejó la zona anterior" : HITOS[k];
const HITOS = { salida: "Salió", entrada: "Entró", fin: "Dejó la zona", regreso: "En base" };
let diario = [], bajados = {}, turnoInformes = 0;
const errorDiario = t => { $("#diario-error").textContent = t || ""; $("#diario-error").hidden = !t; };
try {
  const d = JSON.parse(localStorage.getItem("deriva-diario"));
  if (d) { diario = d.salidas; bajados = d.bajados; $("#diario-corte").value = d.corte; }
} catch { errorDiario("El registro guardado no se puede leer."); }
function guardarDiario() {
  // Si no cabe o está bloqueado, hay que saberlo: esto no se puede recalcular.
  try { localStorage.setItem("deriva-diario", JSON.stringify({ salidas: diario, bajados, corte: +$("#diario-corte").value })); errorDiario(); }
  catch { errorDiario("No se ha podido guardar en este navegador: baja los informes antes de cerrar."); }
}
const cambioDiario = () => { guardarDiario(); pintarDiario(); pintarReportes(); };

function botonRegistrar() {
  const caja = nodo("div"), l = nodo("label", "Referencia del caso"), x = nodo("input"), b = nodo("button", "Registrar salidas");
  x.maxLength = 60; x.placeholder = "Caso " + hora(resultado.caso.inicio); if (plan.registro) { b.disabled = true; b.textContent = "Registradas"; } b.type = "button"; b.id = "registrar"; l.append(x); caja.append(l, b);
  b.onclick = async () => {
    const deCaso = numeroCaso; b.disabled = true; await frioListo; if (deCaso !== numeroCaso || !plan) return;
    diario.push(...apuntesDelPlan(x.value.trim() || accion.nombre || x.placeholder));
    b.disabled = true; b.textContent = "Registradas";
    $("#diario").open = true; cambioDiario(); $("#diario").scrollIntoView({ block: "start" });
  };
  return caja;
}

/** Un apunte por unidad del plan, todavía sin horas reales. */
function apuntesDelPlan(caso) {
  const h = resultado.horizontes[plan.horizonte], id = Date.now().toString(36), iso = t => new Date(t).toISOString(), datos = datosAccion(null);
  anotarPlan("registro", id);
  return plan.van.map((u, i) => ({
    id: `${id}-${i}`, caso, despliegue: id, unidad: u.nombre, zona: `${plan.zona.nombre} ${h.etiqueta}`, objetos: resultado.objetos,
    plan: { salida: iso(u.salida), entrada: iso(u.entrada), fin: iso(u.fin), regreso: iso(u.regreso) }, real: {}, busqueda_kt: u.busqueda_kt, barrido_mn: u.barrido,
    area_mn2: u.area, cobertura: u.cobertura, poc: u.poc, pod: u.pod, ideal: u.factores[0] === 1 && u.factores[1] === 1, hecho: null, hallazgo: false, notas: "",
    avisos: u.avisos, vertices: u.vertices, puntos: u.puntos, simulacion: accion.simulacion, contexto: contextoSalida(datos, u) }));
}
const enCurso = s => !s.real.regreso || s.hecho == null;
function pintarDiario() {
  const abiertos = new Set([...document.querySelectorAll(".apunte details[open]")].map(d => d.dataset.id));
  $("#diario-vacio").hidden = !!diario.length;
  // Primero lo que está pendiente; después, lo último registrado.
  const orden = [...diario].sort((a, b) => enCurso(b) - enCurso(a) || b.plan.salida.localeCompare(a.plan.salida));
  $("#diario-salidas").replaceChildren(...orden.map(s => apunte(s, abiertos.has(s.id))));
  informes();
}
function apunte(s, abierto) {
  const caja = nodo("section", null, "apunte"), siguiente = PASOS.find(([k]) => !s.real[k]), hechos = PASOS.filter(([k]) => s.real[k]);
  caja.append(nodo("b", s.unidad), nodo("p", `${s.caso} · ${s.zona}`),
    nodo("p", hechos.length ? hechos.map(([k]) => `${hito(s, k)} ${hora(s.real[k])}`).join(" · ") + " UTC" : `Prevista: sale ${hora(s.plan.salida)}, base ${hora(s.plan.regreso)} UTC`));
  if (siguiente) {
    const b = nodo("button", `${siguiente[1]} ahora`, "principal"); b.type = "button";
    b.onclick = () => { s.real[siguiente[0]] = new Date().toISOString(); cambioDiario(); };
    caja.append(b);
  } else if (s.hecho == null) {
    const f = nodo("div", null, "fila partes");
    f.append(...[100, 75, 50, 25, 0].map(v => { const b = nodo("button", `${v} %`); b.type = "button"; b.onclick = () => { s.hecho = v / 100; cambioDiario(); }; return b; }));
    caja.append(nodo("p", "¿Qué parte de su zona cubrió?"), f);
  }
  if (s.real.regreso) {
    const b = nodo("button", "Bajar informe de la salida", bajados[s.id] ? "" : "principal"); b.type = "button";
    b.onclick = () => bajar(b, [s], null, s.id, `salida_${s.unidad}_${s.plan.salida.slice(0, 10)}`); b.style.marginTop = "6px"; caja.append(b);
  }
  const d = nodo("details"); d.dataset.id = s.id; d.open = abierto; d.append(nodo("summary", "Corregir y observaciones"));
  const campo = (texto, control, clase) => { const l = nodo("label", texto, clase); clase ? l.prepend(control) : l.append(control); d.append(l); };
  for (const [k] of PASOS) {
    const x = nodo("input"); x.type = "datetime-local"; x.value = s.real[k]?.slice(0, 16) ?? "";
    x.onchange = () => { if (x.value) s.real[k] = x.value + ":00Z"; else delete s.real[k]; cambioDiario(); };
    campo(`${hito(s, k)} (UTC)`, x);
  }
  const p = nodo("input"); p.inputMode = "decimal"; p.value = s.hecho == null ? "" : String(+(s.hecho * 100).toFixed(1)).replace(".", ",");
  p.onchange = () => {
    const v = p.value.trim() ? +p.value.replace(",", ".") : null;
    if (v != null && !(v >= 0 && v <= 100)) { errorDiario("La parte cubierta va de 0 a 100 %."); return; }
    s.hecho = v == null ? null : v / 100; cambioDiario();
  };
  campo("Parte de su zona cubierta, %", p);
  const h = nodo("input"); h.type = "checkbox"; h.checked = s.hallazgo; h.onchange = () => { s.hallazgo = h.checked; cambioDiario(); }; campo("Hubo hallazgo", h, "linea");
  const t = nodo("textarea"); t.maxLength = 1500; t.value = s.notas; t.placeholder = "Sin nombres, teléfonos ni datos médicos"; t.onchange = () => { s.notas = t.value.trim(); guardarDiario(); }; campo("Observaciones", t);
  const q = nodo("button", "Borrar del registro"); q.type = "button";
  q.onclick = () => { if (confirm(`¿Borrar la salida de ${s.unidad}? No se puede recuperar.`)) { diario = diario.filter(x => x !== s); cambioDiario(); } };
  d.append(q); caja.append(d);
  return caja;
}

async function bajarPdf(que, datos, nombre) {
  const r = await fetch("api/" + que, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(datos) })
    .catch(() => { throw Error("No hay conexión con el motor. ¿Sigue abierto?"); });
  if (!r.ok) throw Error((await r.json().catch(() => ({}))).error || "No se ha podido hacer el PDF.");
  const a = nodo("a"), url = URL.createObjectURL(await r.blob());
  a.href = url; a.download = nombre.normalize("NFD").replace(/[\u0300-\u036f]/g, "").replace(/[^\w-]+/g, "_").replace(/_+/g, "_") + ".pdf"; a.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}
async function bajar(b, salidas, ventana, clave, nombre) {
  b.disabled = true;
  try {
    await bajarPdf("informe", { salidas, ventana, corte: +$("#diario-corte").value }, nombre);
    bajados[clave] = true; cambioDiario();
  } catch (x) { errorDiario(x.message); } finally { b.disabled = false; }
}

/** Guardias y días con actividad. Los cerrados sin bajar se destacan, también si la pantalla estaba apagada en el relevo. */
async function informes() {
  const turno = ++turnoInformes; $("#diario-informes").hidden = !diario.length;
  const resumen = $("#diario > summary");
  if (!diario.length) { resumen.textContent = "Registro de guardia e informes"; return; }
  let lista;
  try { lista = await pedir("cierres", { salidas: diario, corte: +$("#diario-corte").value }); } catch (x) { if (turno === turnoInformes) errorDiario(x.message); return; }
  if (turno !== turnoInformes) return;
  const local = iso => new Date(iso).toLocaleString("es-ES", { timeZone: "Europe/Madrid", day: "2-digit", month: "2-digit", hour: "2-digit", minute: "2-digit" });
  $("#diario-lista").replaceChildren(...lista.map(v => {
    const nuevo = v.cerrada && !bajados[v.clave], f = nodo("div", null, "informe" + (nuevo ? " nuevo" : "")), t = nodo("div"), b = nodo("button", v.cerrada ? "Bajar PDF" : "Provisional");
    t.append(nodo("b", v.tipo === "dia" ? "Día completo" : `Guardia de ${v.nombre.toLowerCase()}`), nodo("small", `${local(v.inicio)} a ${local(v.fin)}, hora local`));
    b.type = "button"; b.onclick = () => bajar(b, diario, v.clave, v.cerrada ? v.clave : "provisional", `${v.tipo}_${v.nombre}_${local(v.inicio).slice(0, 5)}`);
    f.append(t, b); return f;
  }));
  const listos = lista.filter(v => v.cerrada && !bajados[v.clave]).length;
  resumen.textContent = "Registro de guardia e informes" + (listos ? ` · ${listos} ${listos > 1 ? "informes listos" : "informe listo"}` : "");
}
$("#diario-corte").onchange = cambioDiario;
// El relevo llega solo: a las 08, 15 y 22 el informe aparece como listo.
setInterval(() => { if (diario.length) informes(); }, 60000);
pintarDiario();
