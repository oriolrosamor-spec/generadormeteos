"use strict";
/* Ventana central de AUTOMÁTICO: lo contado a Claude o a GARBÍ, el cálculo y el despliegue propuesto, sin moverse de sitio. Al aceptar, todo pasa a la columna derecha. */
const centro = (() => {
  const v = $("#centro"), medios = $("#centro-medios"), hipotesis = $("#centro-hipotesis"), pie = $("#centro-pie"), vuelve = $("#centro-volver");
  const POS_MINIMA = .05, BARRIDO_MINIMO = .25;     // por debajo de las dos, el esfuerzo apenas cuenta
  let propuesta = null, turno = 0, reloj = null;
  const abrir = () => { v.hidden = false; vuelve.hidden = true; };
  const cerrar = () => { v.hidden = vuelve.hidden = true; clearInterval(reloj); };
  const recoger = () => { v.hidden = true; vuelve.hidden = false; vuelve.textContent = propuesta && plan ? `Propuesta · POS ${aCien(plan.pos)}` : $("#centro-titulo").textContent; };
  const paso = (titulo, cual) => { $("#centro-titulo").textContent = titulo; hipotesis.hidden = cual !== hipotesis; medios.hidden = cual !== medios; v.querySelector("#centro-cuerpo").scrollTop = 0; };
  $("#centro-mapa").onclick = recoger; $("#centro-cerrar").onclick = cerrar; vuelve.onclick = abrir;
  v.addEventListener("keydown", e => { if (e.key === "Escape") recoger(); });

  /** Empieza la conversación o la sugerencia. */
  function caso() {
    abrir(); paso("Hipótesis", hipotesis); $("#centro-dicho").textContent = $("#hipotesis").value.trim();
    pie.replaceChildren();
  }
  /** Ya hay campos rellenos: qué se va a calcular, y el botón. */
  function listo(sinHora = false, sinFecha = false) {
    const falta = [], t = esTravesia(), objetos = [...document.querySelectorAll('#objetos [aria-pressed="true"]')].map(b => b.textContent.trim());
    if (!t && !form.posicion.value.trim()) falta.push("la posición"); if (!t && !form.hora.value) falta.push("la hora"); if (!objetos.length) falta.push("el objeto");
    if (t && !form.tr_origen.value.trim()) falta.push("de dónde salió"); if (t && !form.tr_destino.value.trim()) falta.push("a dónde iba"); if (t && !form.tr_salida.value) falta.push("a qué hora salió");
    const dato = [t ? `de ${form.tr_origen.value || "?"} a ${form.tr_destino.value || "?"}` : form.posicion.value.trim(), (t ? form.tr_salida : form.hora).value && hora((t ? form.tr_salida : form.hora).value + "Z") + " UTC", objetos.join(" o ")].filter(Boolean).join(" · ");
    const b = unBoton(haciaAtras() ? "Calcular de dónde vino" : "Calcular zonas y medios", calcular, "principal"); b.disabled = !!falta.length || !!sinFecha;
    pie.replaceChildren(nodo("p", falta.length ? `Falta ${falta.join(", ")}: en la columna izquierda.` : sinFecha ? "Falta confirmar la fecha." : dato, falta.length || sinFecha ? "ojo" : ""), ...(sinHora && form.hora.value && !t ? [nodo("p", `El texto no dice la hora. Se usaría la de la columna izquierda: ${hora(form.hora.value + "Z")} UTC.`, "ojo")] : []), b);
  }
  function calcular() {
    if (manual) elige("ia");
    form.requestSubmit();
  }
  /** Mientras se calcula, aquí también se ve. */
  form.addEventListener("submit", () => {
    if (manual) return;
    propuesta = null; turno++;
    const p = nodo("p", "Calculando…"), t0 = Date.now(); clearInterval(reloj);
    abrir(); paso("Cálculo de zonas", medios); medios.replaceChildren(p); pie.replaceChildren();
    let vio = false;
    reloj = setInterval(() => {
      vio ||= calculando; p.textContent = `Viento, corriente y deriva… ${Math.round((Date.now() - t0) / 1000)} s`;
      if (calculando || !vio && Date.now() - t0 < 1500) return;
      clearInterval(reloj);
      if (!$("#error").hidden) { p.textContent = $("#error").textContent; p.className = "ojo"; pie.replaceChildren(unBoton("Revisar los datos", cerrar)); }
    }, 200);
  });
  /** El paso en que va el despliegue, o el fallo. */
  function dice(...x) { clearInterval(reloj); propuesta = null; abrir(); paso("Medios", medios); medios.replaceChildren(...x); pie.replaceChildren(unBoton("Ver el mapa", recoger)); }

  /** La zona es mucho mayor que lo que barren los medios propuestos. Se dice antes de la propuesta; el cálculo sigue ahí, como referencia. */
  function noAbarcable() {
    const hechas = plan?.unidades.filter(u => u.esfuerzo) ?? [], esfuerzo = hechas.reduce((s, u) => s + u.esfuerzo, 0), zona = resultado.horizontes[elegido].zonas[0].area;
    if (!hechas.length || plan.pos >= POS_MINIMA || esfuerzo >= zona * BARRIDO_MINIMO) return null;
    const s = nodo("section", null, "no-abarcable"), l = nodo("ul");
    l.append(...["Acotar la zona: último contacto, AIS, antena del móvil, avistamientos", "Llamada general a buques y aeronaves en ruta", "Coordinación con los servicios SAR de las zonas afectadas", "Medios de búsqueda reservados para un indicio nuevo"].map(t => nodo("li", t)));
    s.append(nodo("h4", "Área no abarcable con los medios disponibles"), nodo("p", `Zona prioritaria de ${cifra(zona, 0)} mn². El despliegue barre el ${cifra(esfuerzo / zona * 100, 1)} %, con una probabilidad de éxito del ${aCien(plan.pos)}. Rendimiento de búsqueda muy bajo; cálculo como referencia.`), nodo("p", "Alternativas", "confirmar"), l);
    return s;
  }
  function ponerMedios(d) { propuesta = d; turno++; if (d) pintar(); }
  function pintar() {
    clearInterval(reloj); abrir(); paso("Despliegue propuesto", medios);
    const d = propuesta, h = resultado.horizontes[elegido], sin = d.falta_barrido, fuera = new Map([...(d.costeo ?? []).map(u => [u.nombre, u.porque]), ...d.fuera.map(u => [u.nombre, u.por])]);
    const van = flota.filter(u => u.va && u.operativa), suya = n => plan?.unidades.find(u => u.nombre === n), puesta = d.elegidas.map(u => u.nombre);
    van.sort((a, b) => (suya(a.nombre)?.entrada ?? "").localeCompare(suya(b.nombre)?.entrada ?? ""));
    const cabeza = nodo("div", null, "cifras");
    if (plan && !sin) for (const [n, x] of [["POC", plan.poc], ["POS", plan.pos]]) { const c = nodo("div"); c.append(nodo("b", `${aCien(x)}`), nodo("span", n)); cabeza.append(c); }
    if (plan && !sin) { const c = nodo("div"); c.append(nodo("b", `${cifra(plan.area, 1)} mn²`), nodo("span", "Superficie")); cabeza.append(c); }
    const filas = van.map(u => fila(u, suya(u.nombre), d.elegidas.find(x => x.nombre === u.nombre)));
    const costeo = (d.costeo ?? []).filter(u => !van.some(x => x.nombre === u.nombre)).map(u => {
      const s = nodo("section", null, "medio-propuesto espera"), l = nodo("div"); l.append(nodo("b", u.nombre), nodo("small", `Costeo · en zona ${corta(u.entrada)} UTC si sale al aviso`));
      s.append(l, unBoton("Sale: añadir", () => cambiar(u.nombre, true)), nodo("p", `${u.porque}. ⚠ ${u.confirmar || "Por confirmar"}.`)); return s;
    });
    const mas = nodo("select"); mas.setAttribute("aria-label", "Añadir otra unidad");
    mas.append(new Option("Añadir otra unidad…", ""), ...flota.filter(u => u.operativa && !u.va).map(u => new Option(`${u.nombre}${fuera.has(u.nombre) ? ` · ${fuera.get(u.nombre)}` : ""}`, u.nombre)));
    mas.onchange = () => { if (mas.value) cambiar(mas.value, true); };
    const noche = plan?.van.some(u => u.avisos.some(a => a.startsWith("Parte de la búsqueda en horario nocturno")));
    const otroLado = soloSar() && h.relieve ? 1 - repartoProb(h.relieve).espana : 0;
    medios.replaceChildren(nodo("p", sin ? SIN_BARRIDO : `${h.zonas[0].nombre} ${h.etiqueta} · búsqueda de ${corta(d.desde)} a ${corta(d.hasta)} UTC${soloSar() ? " · solo zona SAR de España" : ""}`),
      ...(otroLado >= 0.02 ? [nodo("p", `El ${cifra(otroLado * 100)} % de la probabilidad está fuera de la zona SAR de España: aquí no se busca.${respuesta.vecina ? " Propuesta para el MRCC vecino, en la columna derecha." : ""}`, "ojo")] : []),
      ...[sin ? null : noAbarcable()].filter(Boolean), cabeza, ...filas, ...costeo, mas, ...(noche ? [nodo("p", DE_NOCHE, "ojo")] : []));
    const distinta = van.length !== puesta.length || van.some(u => !puesta.includes(u.nombre) || u.patron && u.patron !== "auto" || u.altura_caso || u.barrido_caso);
    const acepta = unBoton(sin ? "Usar estas unidades" : "Aceptar", aceptar, "principal"); acepta.disabled = !van.length || !sin && !plan?.van.length;
    pie.replaceChildren(acepta, unBoton("Ver el mapa", recoger), ...(distinta && !sin ? [unBoton("Volver a la propuesta", volver)] : []));
  }
  /** Una unidad: cuándo sale y entra, cómo busca y por qué. */
  function fila(u, p, d) {
    const s = nodo("section", null, "medio-propuesto"), l = nodo("div"), q = unBoton("Quitar", () => cambiar(u.nombre, false));
    const horas = p?.entrada ? `sale ${corta(p.salida)} · en zona ${corta(p.entrada)}${p.fin ? ` a ${corta(p.fin)}` : ""} UTC` : d?.entrada ? `sale ${corta(d.salida)} · en zona ${corta(d.entrada)} UTC` : "";
    l.append(nodo("b", u.nombre), nodo("small", [horas, p?.pos != null && `POS ${aCien(p.pos)}`, u.organismo && `hay que pedirla: ${u.organismo}`].filter(Boolean).join(" · ")));
    s.append(l, q);
    if (p?.error) s.append(nodo("p", "⚠ " + p.error, "ojo"));
    if (!propuesta.falta_barrido) { const e = nodo("label", "Patrón "); e.append(elegirPatron(u, rehacer, p?.patron_nombre)); s.append(e, elegirMedidas(u, p, rehacer)); }
    if (p?.porque) s.append(nodo("p", p.porque + "."));
    if (p?.descartados?.length) { const x = nodo("details", null, "pliegue porque"); x.append(nodo("summary", "Por qué no otro patrón"), ...porqueNo(p)); s.append(x); }
    const ojo = p?.avisos?.find(a => a.startsWith("Comparte zona")); if (ojo) s.append(nodo("p", "⚠ " + ojo, "ojo"));
    if (u.confirmar) s.append(nodo("p", "⚠ " + u.confirmar));
    return s;
  }
  function cambiar(nombre, va) { const u = flota.find(x => x.nombre === nombre); u.va = va; u.tocada = true; pintarFlota(); rehacer(); }
  function volver() { const si = new Set(propuesta.elegidas.map(u => u.nombre)); for (const u of flota) { u.va = u.operativa && si.has(u.nombre); delete u.patron; delete u.altura_caso; delete u.barrido_caso; } pintarFlota(); rehacer(); }
  /** Con otra unidad u otro patrón, las cifras se vuelven a calcular. */
  async function rehacer() {
    const mio = ++turno, d = propuesta; if (d.falta_barrido || !flota.some(u => u.va && u.operativa)) { if (!d.falta_barrido) quitarPlan(); return pintar(); }
    medios.classList.add("rehaciendo"); for (const x of v.querySelectorAll("#centro-medios :is(button, select, input), #centro-pie .principal")) x.disabled = true;
    const bien = await $("#desplegar").onclick();
    medios.classList.remove("rehaciendo"); if (mio !== turno || propuesta !== d) return;
    pintar(); if (!bien) medios.prepend(nodo("p", $("#plan-error").textContent || "No se ha podido calcular.", "ojo"));
  }
  function aceptar() {
    const sin = propuesta.falta_barrido; cerrar(); $("#plan").open = true; $("#unidades-sugeridas").hidden = true;
    derechaCerrada = false; acomodar();
    if (sin) { planError("Para calcular el despliegue falta el ancho de barrido de cada unidad, en sus datos."); return $("#plan").scrollIntoView({ block: "start" }); }
    anotarPlan("aceptada", new Date().toISOString()); pintarPlan(); $("#plan-resultado").scrollIntoView({ block: "start" });
  }
  return { abrir, cerrar, caso, listo, dice, medios: ponerMedios };
})();
