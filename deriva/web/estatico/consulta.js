"use strict";
/* Consulta de las tablas del IAMSAR y del Manual SAR, con diseño propio. Se toca una fila y una columna, y sale el valor en grande. No cambia el caso. */
{
  const v = $("#consulta"), cuerpo = $("#consulta-cuerpo"); let hojas = null, cual = null, fila = 0, columna = 0;
  const texto = x => x == null ? "—" : typeof x === "number" ? cifra(x, Number.isInteger(x) ? 0 : 1) : x;
  const abrir = async () => {
    v.hidden = false;
    if (!hojas) { hojas = await fetch("api/tablas/consulta").then(r => r.json()).catch(() => null); if (!hojas) { cuerpo.replaceChildren(nodo("p", "GARBÍ no contesta. ¿Sigue abierta su ventana?")); return; } }
    poner(cual ?? hojas[0]); $("#consulta-cual").focus();
  };
  const poner = h => { if (h !== cual) { const misma = cual && h.titulo === cual.titulo; cual = h; if (!misma) fila = 0; columna = Math.min(misma ? columna : h.eje === "Visibilidad" ? h.columnas.indexOf("10 mn") : 0, h.columnas.length - 1); } pintar(); };
  function pintar() {
    const h = cual, unidad = typeof h.valores[fila][columna] === "number" && h.unidad ? " " + h.unidad : "";
    const elige = nodo("select"); elige.id = "consulta-cual"; elige.setAttribute("aria-label", "Tabla");
    for (const g of new Set(hojas.map(x => x.grupo))) {
      const o = nodo("optgroup"); o.label = g; const puestas = new Set();
      for (const x of hojas.filter(x => x.grupo === g)) if (!puestas.has(x.titulo)) { puestas.add(x.titulo); o.append(new Option(x.titulo, x.titulo, false, x.titulo === h.titulo)); }
      elige.append(o);
    }
    elige.onchange = () => { poner(hojas.find(x => x.titulo === elige.value)); $("#consulta-cual").focus(); };
    const hermanas = hojas.filter(x => x.titulo === h.titulo), variantes = nodo("div", null, "variantes");
    if (hermanas.length > 1) variantes.append(...hermanas.map(x => { const b = nodo("button", x.variante); b.type = "button"; b.setAttribute("aria-pressed", x === h); b.onclick = () => poner(x); return b; }));
    const grande = nodo("div", null, "lectura"); grande.append(nodo("b", texto(h.valores[fila][columna]) + unidad), nodo("span", [h.filas[fila], h.columnas.length > 1 && (h.eje ? `${h.eje.toLowerCase()} ${h.columnas[columna]}` : h.columnas[columna]), h.variante].filter(Boolean).join(" · ")));
    grande.setAttribute("role", "status");
    const t = nodo("table"), arriba = nodo("tr"), todos = h.valores.flat().filter(x => typeof x === "number"), tope = Math.max(...todos);
    arriba.append(nodo("th", h.eje), ...h.columnas.map((c, j) => { const x = nodo("th", c); x.scope = "col"; if (j === columna) x.className = "va"; return x; })); const cab = nodo("thead"); cab.append(arriba);
    const b = nodo("tbody");
    h.valores.forEach((vs, i) => {
      const r = nodo("tr"), n = nodo("th", h.filas[i]); n.scope = "row"; if (i === fila) n.className = "va";
      r.append(n, ...vs.map((x, j) => {
        const c = nodo("td"), q = nodo("button", texto(x)); q.type = "button"; q.setAttribute("aria-pressed", i === fila && j === columna); q.setAttribute("aria-label", `${h.filas[i]}, ${h.columnas[j]}: ${texto(x)}`);
        q.onclick = () => { fila = i; columna = j; const y = cuerpo.querySelector(".hoja").scrollTop; pintar(); cuerpo.querySelector(".hoja").scrollTop = y; cuerpo.querySelector("td [aria-pressed=true]").focus({ preventScroll: true }); };
        if (h.tono && typeof x === "number" && tope > 0) c.style.setProperty("--tono", `${Math.round(x / tope * 26)}%`);
        if (i === fila || j === columna) c.className = "va"; c.append(q); return c;
      })); b.append(r);
    });
    t.append(cab, b); const hoja = nodo("div", null, "hoja"); hoja.append(t);
    cuerpo.replaceChildren(elige, ...(variantes.childElementCount ? [variantes] : []), grande, hoja, nodo("p", `${h.nota} Valores: ${/^Manual/.test(h.tabla) ? h.tabla : "IAMSAR II (2025), " + h.tabla.toLowerCase().replace("n-", "N-")}.`.trim(), "de-donde"));
  }
  $("#consultar").onclick = abrir; const cerrar = () => { v.hidden = true; $("#consultar").focus(); }; $("#consulta-cerrar").onclick = cerrar;
  v.addEventListener("keydown", e => { if (e.key === "Escape") cerrar(); });
}
