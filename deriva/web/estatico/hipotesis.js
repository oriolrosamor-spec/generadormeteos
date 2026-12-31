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

/* ---------- Claude, con la cuenta de quien coordina: su app lee el caso por la extensión de GARBÍ y la respuesta vuelve aquí ---------- */
const FRASE = "Lee la hipótesis que tengo en GARBÍ y propónme las más probables.";
let esperaClaude = 0;
$("#a-claude").addEventListener("click", async () => {
  const texto = $("#hipotesis").value.trim(), caja = $("#sugerido"), turno = ++esperaClaude, caso = numeroCaso; caja.hidden = false;
  if (!texto) { caja.replaceChildren(nodo("p", "Escribe antes qué ha pasado.", "duda")); $("#hipotesis").focus(); return; }
  try {
    const { id } = await pedir("claude/caso", { texto });
    let copiado = true; try { await navigator.clipboard.writeText(FRASE); } catch { copiado = false; }
    const e = nodo("p"), d = nodo("details"), a = nodo("a", "garbi.mcpb"); a.href = "api/claude/extension"; a.download = "garbi.mcpb";
    e.append(nodo("b", copiado ? "Abre Claude y pega (Cmd+V)." : "Abre Claude y escríbele:"), ` «${FRASE}»`);
    const baja = nodo("p", "Baja "); baja.append(a, " y, en la app de Claude para el ordenador: Ajustes › Extensiones › Ajustes avanzados › Instalar extensión. Se hace una sola vez y no pide clave.");
    d.append(nodo("summary", "La primera vez, instala la conexión"), baja);
    caja.replaceChildren(e, nodo("small", "La respuesta saldrá aquí. Claude lee este texto con tu cuenta: sin nombres ni teléfonos."), d);
    for (let k = 0; k < 900; k++) {
      await new Promise(r => setTimeout(r, 1500));
      if (turno !== esperaClaude || caso !== numeroCaso) return;
      const r = await fetch("api/claude/propuesta/" + id).catch(() => null); if (!r) continue;
      if (!r.ok) return;
      const { propuesta } = await r.json(); if (turno !== esperaClaude || caso !== numeroCaso) return;
      if (propuesta) return ponerPropuesta(propuesta);
    }
  } catch (x) { caja.replaceChildren(nodo("p", x.message, "duda")); }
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
