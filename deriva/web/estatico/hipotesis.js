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
function ponerSugerencia({ campos: c, entendido, falta }) {
  if (c.posicion) { form.posicion.value = c.posicion; leerPosicion(true); }
  else if (c.cerca) mapa.setView(c.cerca, Math.max(mapa.getZoom(), 10), { animate: false });
  form.a_navegacion.value = c.navegacion ?? "";
  if (c.hora) { form.hora.value = c.hora; form.hora_hasta.value = c.hora_hasta; notaHora(); }
  if (c.objetos) ponerObjetos(c.objetos);
  form.a_hacia_atras.value = c.hacia_atras ? "1" : "";
  cambio();
  $("#sugerido").replaceChildren(...entendido.map(([que, valor, porque]) => {
    const p = nodo("p"); p.append(nodo("b", LUZ.buena, "luz buena"), ` ${que}: `, nodo("b", valor)); if (porque) p.append(nodo("small", porque)); return p;
  }), ...falta.map(t => { const p = nodo("p", null, "duda"); p.append(nodo("b", LUZ.regular, "luz regular"), " " + t); return p; }),
  nodo("small", "Repásalo antes de calcular. Lo que falta no se ha tocado."));
}
