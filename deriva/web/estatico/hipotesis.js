"use strict";
/* Lo contado con palabras -> los campos. Lo lee GARBÍ en este equipo; la persona lo repasa y pulsa Calcular. */
$("#sugerir").addEventListener("click", async () => {
  const texto = $("#hipotesis").value.trim(), caja = $("#sugerido"), b = $("#sugerir"), caso = numeroCaso; caja.hidden = false;
  if (!texto) { caja.replaceChildren(nodo("p", "Escribe antes qué ha pasado.", "duda")); $("#hipotesis").focus(); return; }
  b.disabled = true;
  try {
    const r = await fetch("api/hipotesis", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ texto }) }), d = await r.json();
    if (!r.ok) throw Error(d.error);
    if (caso === numeroCaso) ponerSugerencia(d);
  } catch (x) { caja.replaceChildren(nodo("p", x instanceof TypeError || x instanceof SyntaxError ? "GARBÍ no contesta. ¿Sigue abierta su ventana?" : x.message, "duda")); }
  b.disabled = false;
});
function rellenar(c) {
  if (c.posicion) { form.posicion.value = c.posicion; leerPosicion(true); }
  else if (c.cerca) mapa.setView(c.cerca, Math.max(mapa.getZoom(), 10), { animate: false });
  form.a_navegacion.value = c.navegacion ?? "";
  if (c.hora) { form.hora.value = c.hora; form.hora_hasta.value = c.hora_hasta; notaHora(); }
  if (c.objetos) ponerObjetos(c.objetos);
  form.a_hacia_atras.value = c.hacia_atras ? "1" : "";
  cambio();
}
function ponerSugerencia({ campos: c, entendido, falta }) {
  esperaClaude++; rellenar(c);
  $("#sugerido").replaceChildren(...entendido.map(([que, valor, porque]) => {
    const p = nodo("p"); p.append(nodo("b", LUZ.buena, "luz buena"), ` ${que}: `, nodo("b", valor)); if (porque) p.append(nodo("small", porque)); return p;
  }), ...falta.map(t => { const p = nodo("p", null, "duda"); p.append(nodo("b", LUZ.regular, "luz regular"), " " + t); return p; }),
  nodo("small", "Repásalo antes de calcular. Lo que falta no se ha tocado."));
}

/* ---------- Claude, sin salir de aquí: GARBÍ llama al programa de Claude de este ordenador, donde cada cual entra con su cuenta ---------- */
let esperaClaude = 0;
const espera = ms => new Promise(r => setTimeout(r, ms));
$("#a-claude").addEventListener("click", async () => {
  const texto = $("#hipotesis").value.trim(), caja = $("#sugerido"), b = $("#a-claude"), turno = ++esperaClaude, caso = numeroCaso, sigue = () => turno === esperaClaude && caso === numeroCaso; caja.hidden = false;
  if (!texto) { caja.replaceChildren(nodo("p", "Escribe antes qué ha pasado.", "duda")); $("#hipotesis").focus(); return; }
  const dice = nodo("p", "Llamando a Claude…"), t0 = Date.now(); caja.replaceChildren(dice);
  let reloj;
  try {
    const estado = () => fetch("api/claude/estado").then(r => r.json());
    let e = await estado(); if (!sigue()) return;
    if (!e.dentro) {
      const lista = nodo("button", "Preparar Claude", "principal"); lista.type = "button";
      caja.replaceChildren(nodo("p", e.instalado ? "Falta entrar con tu cuenta de Claude. Se hace una sola vez." : "La primera vez hay que instalar el programa de Claude y entrar con tu cuenta Pro. Se hace una sola vez."), lista,
        nodo("small", "Se abre una ventana de Terminal con el instalador oficial de Anthropic y luego tu navegador para entrar. GARBÍ no ve tu contraseña."));
      await new Promise(r => { lista.onclick = r; }); if (!sigue()) return;
      await pedir("claude/preparar", { preparar: true });
      caja.replaceChildren(nodo("p", "Sigue los pasos de la ventana que se ha abierto. En cuanto entres, Claude contesta aquí."));
      while (!(e = await estado()).dentro) { await espera(3000); if (!sigue()) return; }
      caja.replaceChildren(dice);
    }
    b.disabled = true;
    reloj = setInterval(() => { dice.textContent = `Claude está pensando… ${Math.round((Date.now() - t0) / 1000)} s`; }, 500);
    const d = await pedir("claude/hipotesis", { texto });
    if (sigue()) ponerPropuesta(d.hipotesis);
  } catch (x) { if (sigue()) caja.replaceChildren(nodo("p", x instanceof TypeError ? "GARBÍ no contesta. ¿Sigue abierta su ventana?" : x.message, "duda")); }
  finally { clearInterval(reloj); b.disabled = false; }
});
function ponerPropuesta(lista) {
  $("#sugerido").replaceChildren(nodo("h4", "Hipótesis de Claude"), ...lista.map(({ titulo, porque, dudas, campos: c }) => {
    const s = nodo("section", null, "propuesta"), b = nodo("button", "Usar esta"); b.type = "button";
    const dato = [c.posicion ?? "sin posición", c.hora ? hora(c.hora + "Z") + (c.hora_hasta ? ` a ${hora(c.hora_hasta + "Z")}` : "") + " UTC" : "sin hora", c.objetos?.join(" o ") ?? "sin objeto", ...(c.hacia_atras ? ["hacia atrás"] : [])];
    b.onclick = () => { rellenar(c); for (const x of document.querySelectorAll("#sugerido button")) x.textContent = x === b ? "✓ En uso" : "Usar esta"; };
    s.append(nodo("h4", titulo), nodo("p", dato.join(" · ")), nodo("p", porque), ...dudas.map(t => nodo("p", "¿? " + t, "duda")), b);
    return s;
  }), nodo("small", "Son ideas, no datos: repásalas. La deriva la calcula GARBÍ."));
}
