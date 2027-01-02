"use strict";
/* Lo contado con palabras -> los campos. Lo interpreta GARBÍ en este equipo (interpretar.py), sin IA; la persona lo repasa y pulsa Calcular. */
let atrasPedido = false;   // con BACKTRACK puesto al preguntar
let dichos = [];   // lo contado y cada contestación
$("#sugerir").addEventListener("click", () => {
  const texto = $("#hipotesis").value.trim(), caja = $("#sugerido"); esperaClaude++; caja.hidden = false; centro.caso();
  if (!texto) { caja.replaceChildren(nodo("p", "Escribe antes qué ha pasado.", "duda")); $("#hipotesis").focus(); return; }
  atrasPedido = haciaAtras(); interpretar([texto]);
});
async function interpretar(lista) {
  const caja = $("#sugerido"), b = $("#sugerir"), caso = numeroCaso, turno = ++esperaClaude; b.disabled = true;
  try {
    const d = await pedir("hipotesis", { dichos: lista, atras: atrasPedido });
    if (caso === numeroCaso && turno === esperaClaude) { dichos = lista; ponerInterpretacion(d); }
  } catch (x) { if (turno === esperaClaude) { caja.querySelector(".fallo")?.remove(); caja.append(nodo("p", x instanceof TypeError || x instanceof SyntaxError ? "GARBÍ no contesta. ¿Sigue abierta su ventana?" : x.message, "duda fallo")); } }
  b.disabled = false;
}
function rellenar(c) {
  form.eslora.value = c.eslora ?? ""; form.a_hacia_atras.value = c.hacia_atras && !c.travesia ? "1" : "";
  if (c.travesia) rellenarTravesia(c.travesia);
  else if (c.baliza) { form.ba_tipo.value = c.baliza.tipo; form.ba_por.value = c.baliza.por; form.ba_error.value = ""; ponerTipo("baliza"); notaBaliza(); }
  else ponerTipo("punto");
  if (c.posicion) { form.posicion.value = c.posicion; leerPosicion(true); }
  else if (c.cerca) mapa.setView(c.cerca, Math.max(mapa.getZoom(), 10), { animate: false });
  form.a_navegacion.value = c.navegacion ?? "";
  if (c.hora) { form.hora.value = c.hora; form.hora_hasta.value = c.hora_hasta; notaHora(); }
  if (c.objetos) ponerObjetos(c.objetos);
  ponerSentido(haciaAtras());
  cambio();
}
const renglon = (luz, t, clase) => { const p = nodo("p", null, clase); p.append(nodo("b", LUZ[luz], "luz " + luz), " "); p.append(...[t].flat()); return p; };
/** La hipótesis que se usa, con lo entendido; lo que falta, con dónde contestarlo; y los otros supuestos, para cambiar de uno a otro. */
function ponerInterpretacion(d, cual = 0) {
  const h = d.hipotesis[cual], van = dichos.slice(1).map(t => nodo("div", t, "dicho mio"));
  if (h) {
    rellenar(h.campos);
    van.push(nodo("h4", h.titulo === "Lo que cuentas" ? "Lo que he entendido" : h.titulo), ...(h.titulo === "Lo que cuentas" ? [] : [nodo("p", h.porque)]),
      ...h.entendido.map(([que, valor, porque]) => { const p = renglon("buena", [que + ": ", nodo("b", valor)]); if (porque) p.append(nodo("small", porque)); return p; }));
  } else van.push(nodo("p", "No he sacado ningún dato del texto."));
  if (d.amplitud) van.push(renglon("regular", d.amplitud, "duda"));
  van.push(...d.preguntas.map(t => renglon("regular", t, "duda")));
  if (d.contexto.length) van.push(nodo("p", d.confirmar ? "Confirma la fecha" : d.contexto[0].clave === "sitio" ? "Elige el sitio" : "Ayudaría saber", "confirmar"), ...d.contexto.map(q => {
    const s = nodo("section", null, "pregunta"), o = nodo("div");
    o.append(...q.opciones.map(t => { const x = nodo("button", t[0].toUpperCase() + t.slice(1)); x.type = "button"; x.onclick = () => interpretar([...dichos, `${q.de}: ${t}`]); return x; }));
    const otro = nodo("button", "Escribirlo"); otro.type = "button"; otro.onclick = () => { const c = $("#contestar"); c.value = `${q.de}: `; c.focus(); }; o.append(otro);
    s.append(nodo("b", q.texto), ...(q.porque ? [nodo("small", q.porque)] : []), o); return s;
  }));
  if (h?.dudas.length) { const l = nodo("ul", null, "por-confirmar"); l.append(...h.dudas.map(t => nodo("li", t))); van.push(nodo("p", "Por confirmar", "confirmar"), l); }
  if (d.fase) {
    const c = nodo("details", null, "fase-sar"), l = nodo("ul", null, "por-confirmar"); l.append(...d.fase.primero.map(t => nodo("li", t)));
    c.append(nodo("summary", `Fase sugerida: ${d.fase.fase.toLowerCase()}`), nodo("small", `Motivo: ${d.fase.porque}. La declara el SMC.`), l); van.push(c);
  }
  const f = nodo("div", null, "contesta"), c = nodo("textarea"), b = nodo("button", "Añadir", "principal"); c.id = "contestar"; c.rows = 1; c.maxLength = 4000; b.type = "button";
  c.placeholder = d.preguntas.length ? "Contesta aquí" : "Añade o corrige algo"; c.setAttribute("aria-label", c.placeholder);
  b.onclick = () => { const x = c.value.trim(); if (x) interpretar([...dichos, x]); }; c.onkeydown = e => { if (e.key === "Enter" && !e.shiftKey && !e.isComposing) { e.preventDefault(); b.click(); } };
  c.oninput = c.onchange = e => e.stopPropagation(); f.append(c, b); van.push(f);
  const otras = d.hipotesis.map((x, i) => [x, i]).filter(([, i]) => i !== cual);
  if (otras.length) van.push(nodo("p", "También cabe", "confirmar"), ...otras.map(([x, i]) => {
    const s = nodo("section", null, "propuesta"), u = nodo("button", "Usar esta", "usar"); u.type = "button"; u.onclick = () => ponerInterpretacion(d, i);
    s.append(nodo("h4", x.titulo), nodo("p", x.porque + "."), u); return s;
  }));
  $("#sugerido").replaceChildren(...van); centro.listo(!h?.campos.hora, d.confirmar); if (d.preguntas.length) c.focus({ preventScroll: true });
}

/** Qué tablas de los manuales se usan, dónde, y cuáles no. */
$("#tablas").addEventListener("toggle", async e => {
  const c = $("#tablas-cuerpo"); if (!e.target.open || c.childElementCount) return;
  const d = await fetch("api/tablas").then(r => r.json()).catch(() => null); if (!d) return;
  const grupos = ["pendiente", "consulta", "en uso", "en los datos", "no aplica"].map(k => [k, d.tablas.filter(t => t.estado === k)]).filter(([, t]) => t.length);
  c.replaceChildren(...(d.cargadas ? [] : [nodo("p", "⚠ El fichero con los valores del apéndice N no está: el ancho de barrido sale de los ejemplos del Manual SAR.", "ojo")]),
    ...grupos.flatMap(([k, t]) => [nodo("h4", `${k[0].toUpperCase() + k.slice(1)} · ${t.length}`), ...t.map(x => { const p = nodo("p"); p.append(nodo("b", `${x.tabla}. ${x.que}`), nodo("small", `${x.donde}. ${x.manual}`)); return p; })]),
    nodo("h4", "No disponible"), ...d.faltan.map(x => nodo("p", x + ".")));
});

/* ---------- Claude, sin salir de aquí: GARBÍ llama al programa de Claude de este ordenador, donde cada cual entra con su cuenta ---------- */
let esperaClaude = 0;
const espera = ms => new Promise(r => setTimeout(r, ms));
let charla = null, borrador = "";   // [{ de, texto, respuesta }]; la hipótesis escrita es el primer turno
$("#a-claude").addEventListener("click", () => {
  const texto = $("#hipotesis").value.trim(), caja = $("#sugerido"); caja.hidden = false; centro.caso();
  if (!texto) { esperaClaude++; caja.replaceChildren(nodo("p", "Escribe antes qué ha pasado.", "duda")); $("#hipotesis").focus(); return; }
  charla = []; borrador = ""; atrasPedido = haciaAtras(); decir(texto);
});
async function decir(texto) {
  const caja = $("#sugerido"), b = $("#a-claude"), turno = ++esperaClaude, caso = numeroCaso, mia = charla, sigue = () => turno === esperaClaude && caso === numeroCaso;
  const turnos = [...mia, { de: "persona", texto }], dice = nodo("p", "Llamando a Claude…"), t0 = Date.now(); pintarCharla(turnos, dice);
  let reloj;
  try {
    if (!mia.length) {
      const estado = () => fetch("api/claude/estado").then(r => r.json());
      let e = await estado(); if (!sigue()) return;
      if (!e.instalado) {   // con el programa puesto se pregunta sin más: si falta entrar, lo dice Claude al contestar
        const lista = nodo("button", "Preparar Claude", "principal"); lista.type = "button";
        caja.replaceChildren(nodo("p", "La primera vez hay que instalar el programa de Claude y entrar con tu cuenta Pro. Se hace una sola vez."), lista,
          nodo("small", "Se abre una ventana de Terminal con el instalador oficial de Anthropic y luego tu navegador para entrar. GARBÍ no ve tu contraseña."));
        await new Promise(r => { lista.onclick = r; }); if (!sigue()) return;
        await pedir("claude/preparar", { preparar: true });
        const ya = nodo("button", "Ya he entrado"); let listo = false; ya.type = "button"; ya.onclick = () => { listo = true; ya.disabled = true; };
        caja.replaceChildren(nodo("p", "Sigue los pasos de la ventana que se ha abierto. En cuanto entres, Claude contesta aquí."), ya);
        while (!listo && !(e = await estado()).dentro) { for (let i = 0; i < 10 && !listo; i++) await espera(300); if (!sigue()) return; }
        pintarCharla(turnos, dice);
      }
    }
    b.disabled = true;
    reloj = setInterval(() => { dice.textContent = `Claude está pensando… ${Math.round((Date.now() - t0) / 1000)} s`; }, 500);
    const d = await pedir("claude/hipotesis", { turnos: turnos.map(({ de, texto }, i) => ({ de, texto: !i && atrasPedido ? texto + "\n(Elegido BACKTRACK: se pregunta de dónde vino.)" : texto })) });
    if (!sigue()) return;
    const suyo = [d.mensaje, ...d.preguntas.map(x => "Pregunta: " + x), ...d.hipotesis.map(h => `Hipótesis: ${h.titulo}. ${h.porque}`)].filter(Boolean).join("\n") || "(sin respuesta)";
    charla = [...turnos, { de: "claude", texto: suyo.slice(0, 8000), respuesta: d }]; borrador = ""; pintarCharla(charla);
  } catch (x) {
    if (!sigue()) return;
    borrador = mia.length ? texto : "";
    const pie = nodo("p", x instanceof TypeError ? "GARBÍ no contesta. ¿Sigue abierta su ventana?" : x.message, "duda");
    if (/^Hay que volver a entrar/.test(x.message)) {
      const b2 = nodo("button", "Entrar en Claude"); b2.type = "button"; pie.append(nodo("br"), b2);
      b2.onclick = () => pedir("claude/preparar", { preparar: true }).then(() => { pie.textContent = "Entra en la ventana que se ha abierto. Cuando diga «Listo», vuelve a preguntar."; }, e => { pie.textContent = e.message; });
    }
    pintarCharla(mia, pie);
  } finally { clearInterval(reloj); if (sigue()) b.disabled = false; }
}
/** La conversación, las hipótesis de la última respuesta y dónde contestar. `pie`: lo que se espera, o el fallo. */
function pintarCharla(turnos, pie) {
  const caja = $("#sugerido"), ultima = turnos.at(-1)?.respuesta, van = [];
  turnos.forEach((t, i) => {
    if (!i) return;   // el primero ya se lee en la casilla de arriba
    const p = nodo("div", t.respuesta ? t.respuesta.mensaje : t.texto, "dicho " + (t.respuesta ? "suyo" : "mio"));
    if (t.respuesta?.preguntas.length) { const l = nodo("ol"); l.append(...t.respuesta.preguntas.map(x => nodo("li", x))); p.append(l); }
    van.push(p);
  });
  if (ultima) van.push(...ultima.hipotesis.map(tarjetaClaude));
  if (pie) van.push(pie);
  if (turnos.length && (ultima || borrador)) {
    const f = nodo("div", null, "contesta"), c = nodo("textarea"), b = nodo("button", "Enviar", "principal"); c.id = "a-claude-texto"; c.maxLength = 4000; c.rows = 2; c.value = borrador; b.type = "button";
    c.placeholder = ultima?.preguntas.length ? "Contesta, o di que no se sabe" : "Añade o corrige algo"; c.setAttribute("aria-label", "Contestar a Claude");
    const enviar = () => { const x = c.value.trim(); if (x) decir(x); };
    b.onclick = enviar; c.onkeydown = e => { if (e.key === "Enter" && !e.shiftKey && !e.isComposing) { e.preventDefault(); enviar(); } };
    c.oninput = e => { e.stopPropagation(); borrador = c.value; }; c.onchange = e => e.stopPropagation();   // hablar no cambia el caso: lo cambia «Usar esta»
    f.append(c, b); van.push(f, nodo("small", "Son ideas, no datos: repásalas. La deriva la calcula GARBÍ."));
  }
  caja.replaceChildren(...van);
}
function tarjetaClaude({ titulo, porque, dudas, campos: c }) {
  const falta = nodo("ul", null, "por-confirmar"); falta.append(...dudas.map(t => nodo("li", t)));
  const s = nodo("section", null, "propuesta"), b = nodo("button", "Usar esta"), r = c.travesia; b.type = "button"; b.className = "usar";
  const horas = (x, y) => hora(x + "Z") + (y ? ` a ${hora(y + "Z")}` : "") + " UTC";
  const dato = [...(r ? [`de ${r.origen.join("-") || "?"} a ${r.destino.join("-") || "?"}`, r.salida.length ? "salió " + horas(...r.salida) : "sin hora", ...(r.nudos.length ? [r.nudos.join(" a ") + " kt"] : [])]
    : [c.posicion ?? "sin posición", c.hora ? horas(c.hora, c.hora_hasta) : "sin hora"]), c.objetos?.join(" o ") ?? "sin objeto", ...(c.hacia_atras ? ["hacia atrás"] : [])];
  b.onclick = () => { rellenar(c); for (const x of document.querySelectorAll("#sugerido .usar")) x.textContent = x === b ? "✓ En uso" : "Usar esta"; centro.listo(); };
  s.append(nodo("h4", titulo), nodo("p", dato.join(" · ")), nodo("p", porque), ...(dudas.length ? [nodo("p", "Por confirmar", "confirmar"), falta] : []), b);
  return s;
}
