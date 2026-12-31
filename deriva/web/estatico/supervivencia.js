"use strict";
/* Supervivencia en el agua: se pide aparte, para no retrasar las zonas, y se guarda con el caso en `resultado.frio`. */
let frioListo = Promise.resolve(), turnoFrio = 0, curvaAbierta = false;

function pedirFrio(agua = null) {
  const r = resultado, turno = ++turnoFrio, caja = $("#supervivencia");
  if (!r.objetos.some(o => /^(persona|PIW-)/i.test(o)) || r.horizontes.every(h => h.instante < r.caso.ultima)) { r.frio = null; caja.hidden = true; return; }
  if (!r.frio) { caja.hidden = false; caja.querySelector("summary").textContent = "Supervivencia en el agua: mirando…"; $("#supervivencia-cuerpo").replaceChildren(); }
  const horas = r.horizontes.map(h => ({ instante: h.instante, lat: h.zonas[0].lat, lon: h.zonas[0].lon, viento_kt: h.viento[1] }));
  frioListo = pedir("supervivencia", { objetos: r.objetos, lkp: r.lkp, inicio: r.caso.inicio, ultima: r.caso.ultima, horas, agua_c: agua })
    .catch(x => ({ aplica: true, agua_c: null, puntos: [], avisos: [x.message] }))
    .then(d => { if (turno === turnoFrio && resultado === r) { r.frio = d; pintarFrio(); } });
}

/** Lo que queda hasta el límite: la barra se vacía según pasan las horas. */
function barraMargen(p) {
  const [a, b] = p.margen, pct = v => Math.max(0, Math.min(100, v / p.limite_h * 100)), caja = nodo("div", null, "margen-frio" + (b <= 0 ? " fin" : a <= p.limite_h / 3 ? " poco" : ""));
  caja.setAttribute("role", "img"); caja.setAttribute("aria-label", p.margen_texto);
  const quiza = nodo("i"), seguro = nodo("b"); quiza.style.width = pct(b) + "%"; seguro.style.width = pct(a) + "%"; caja.append(quiza, seguro);
  return caja;
}

/** La curva, con el caso a la hora elegida. */
function curvaFrio(curva, p) {
  const [an, al, izq, aba] = [300, 170, 26, 32], x = t => izq + Math.min(Math.max(t, 0), 20) / 20 * (an - izq - 10), y = h => al - aba - Math.min(h, 40) / 40 * (al - aba - 8);
  const linea = curva[0].map((t, i) => `${x(t).toFixed(1)},${y(curva[1][i]).toFixed(1)}`).join(" "), [a, b] = p.horas, px = x(p.agua_c), lado = px < 110;
  const caja = nodo("div", null, "curva-frio");
  caja.innerHTML = `<svg viewBox="0 0 ${an} ${al}" role="img" aria-label="Curva de supervivencia: ${cifra(p.agua_c, 1)} grados, ${cifra(b)} horas; límite, ${cifra(p.limite_h)} horas">
    ${[0, 10, 20, 30, 40].map(h => `<line x1="${izq}" x2="${an - 10}" y1="${y(h)}" y2="${y(h)}" class="reja"/><text x="${izq - 5}" y="${y(h) + 4}" text-anchor="end">${h}</text>`).join("")}
    ${[0, 5, 10, 15, 20].map(t => `<text x="${x(t)}" y="${al - aba + 13}" text-anchor="middle">${t}</text>`).join("")}
    <text x="0" y="${al - 4}">Horas en el agua</text><text x="${an - 10}" y="${al - 4}" text-anchor="end">Agua, °C</text>
    <polyline points="${linea}" class="tope"/><text x="${x(9.5)}" y="${y(17)}" text-anchor="end" class="fuerte">Límite realista</text>
    <line x1="${px}" x2="${px}" y1="${y(0)}" y2="${y(p.limite_h)}" class="hilo"/>
    ${b - a > 0.5 ? `<rect x="${px - 3}" width="6" y="${y(b)}" height="${y(a) - y(b)}" class="margen"/>` : ""}
    <circle cx="${px}" cy="${y(b)}" r="5.5" class="caso"/><text x="${px + (lado ? 10 : -10)}" y="${y(b) + (b > 36 ? 14 : 4)}" text-anchor="${lado ? "start" : "end"}" class="fuerte">Caso</text></svg>`;
  return caja;
}

function pintarFrio() {
  const f = resultado?.frio, caja = $("#supervivencia"), cuerpo = $("#supervivencia-cuerpo"), titulo = caja.querySelector("summary");
  caja.hidden = !f?.aplica; if (caja.hidden) return;
  const h = resultado.horizontes[elegido], p = f.puntos.find(q => Date.parse(q.instante) === Date.parse(h.instante));
  const parrafo = (t, clase) => nodo("p", t, clase), partes = [];
  const horas = v => `${cifra(v, v % 1 > 0.05 && v % 1 < 0.95 ? 1 : 0)} h`;
  if (!p) titulo.textContent = "Supervivencia: falta la temperatura del agua";
  else {
    titulo.textContent = `Supervivencia: ${p.limite ? `${p.fuera === "calida" ? "más de " : p.fuera === "fria" ? "menos de " : "límite "}${cifra(p.limite_h ?? 0)} h` : "agua"} · ${cifra(p.agua_c, 1)} °C`;
    if (p.margen_texto) titulo.textContent = `Supervivencia a las ${h.etiqueta}: ${p.margen_texto[0].toLowerCase()}${p.margen_texto.slice(1).split(";")[0]}`.replace(/(\d+) h/g, "$1\u00a0h");
    if (p.limite_h == null) titulo.textContent = `Supervivencia: agua a ${cifra(p.agua_c, 1)} °C`;
    const [a, b] = p.horas;
    if (p.margen) partes.push(barraMargen(p), parrafo(`${p.margen_texto}. Límite realista con el agua a ${cifra(p.agua_c, 1)} °C: ${cifra(p.limite_h)} h.`, "queda"));
    else partes.push(parrafo(`A las ${h.etiqueta} llevaría en el agua ${b - a > 0.5 ? `entre ${horas(a)} y ${horas(b)}` : `hasta ${horas(b)}`}.`));
    if (p.hasta) partes.push(parrafo(`La curva llega hasta el ${utc(p.hasta, { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" })} UTC, con ropa normal${b - a > 0.5 ? " y contando desde la última noticia" : ""}.`));
    if (p.pasado === "si" || p.pasado === "puede") partes.push(parrafo(p.pasado === "si" ? "A esa hora ya se pasa del límite de la curva." : "A esa hora puede haberse pasado del límite, según cuándo cayera.", "pasa"));
    if (p.fuera === "calida") partes.push(parrafo("El agua está más templada que la curva del manual: no da un límite."));
    partes.push(parrafo(`Agua: ${cifra(p.agua_c, 1)} °C, ${f.fuente}`)); if (f.boya) partes.push(parrafo(f.boya));
    if (p.aire_c != null) partes.push(parrafo(`Aire ${cifra(p.aire_c, 1)} °C y viento ${cifra(p.viento_kt)} kt${p.sensacion_c != null ? ` · sensación ${cifra(p.sensacion_c)} °C` : ""}${p.peligro ? `. Frío por viento: ${p.peligro.toLowerCase()}, seco y abrigado` : ""}`));
    if (p.limite_h != null) partes.push(parrafo("Es un tope: muchas personas aguantan menos y algunas más. No es un tiempo de búsqueda recomendado ni motivo por sí solo para dejar de buscar.", "nota-frio"));
  }
  if (p && f.curva) { const d = nodo("details"), t = nodo("summary", "Ver la curva"); d.open = curvaAbierta; d.ontoggle = () => { curvaAbierta = d.open; }; d.append(t, curvaFrio(f.curva, p)); partes.push(d); }
  partes.push(...f.avisos.map(t => parrafo(t, "pasa")));
  const l = nodo("label", "Temperatura del agua, en °C"), x = nodo("input"); x.inputMode = "decimal"; x.id = "agua-c"; x.placeholder = "automática"; x.value = f.a_mano ? cifra(f.agua_c, 1) : ""; l.append(x);
  x.onchange = () => {
    const t = x.value.trim().replace(",", "."), v = t === "" ? null : Number(t);
    if (v !== null && !(v >= -2 && v <= 40)) { x.setCustomValidity("Entre -2 y 40 °C"); x.reportValidity(); return; }
    x.setCustomValidity(""); guardado = false; pedirFrio(v);
  };
  cuerpo.replaceChildren(...partes, l);
}

/** Lo que va a los informes, a la hora de un horizonte. */
function frioDe(i) {
  const f = resultado.frio, p = f?.aplica && f.normal && f.puntos.find(q => Date.parse(q.instante) === Date.parse(resultado.horizontes[i].instante));
  return p ? { agua_c: p.agua_c, fuente: f.fuente, horas: p.horas, hora: p.instante, aire_c: p.aire_c, viento_kt: p.viento_kt, boya: f.boya } : null;
}
