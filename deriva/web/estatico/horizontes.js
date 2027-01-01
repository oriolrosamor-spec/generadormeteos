"use strict";
/* La línea de tiempo de arriba: se desliza de la última posición al último horizonte. Marcas en horas redondas; los puntos son las horas calculadas, las que tienen zona. */
const lineaT = { largo: 1, barra: null };
const horasDe = x => Math.abs(Date.parse(x.instante) - Date.parse(resultado.caso.inicio)) / 36e5;
function pintarHorizontes() {
  const caja = $("#pestanas"), hs = resultado.horizontes, signo = hs.at(-1).etiqueta[0] === "-" ? "−" : "+", r = nodo("input"), conFoco = document.activeElement === lineaT.barra && lineaT.barra; lineaT.largo = horasDe(hs.at(-1));
  if (conFoco && lineaT.arrastra) { marcasT(); return; }   // no se cambia el tirador mientras se lleva cogido
  r.type = "range"; r.min = 0; r.max = lineaT.largo; r.step = "any"; r.value = horasDe(hs[elegido]); r.setAttribute("aria-label", "Hora desde la última posición conocida");
  r.addEventListener("pointerdown", () => { lineaT.arrastra = true; });
  r.addEventListener("input", () => irAHora(+r.value)); r.addEventListener("change", () => { lineaT.arrastra = false; soltarHora(+r.value); });
  r.addEventListener("keydown", e => {   // con las flechas, de horizonte en horizonte
    const d = { ArrowLeft: -1, ArrowDown: -1, ArrowRight: 1, ArrowUp: 1 }[e.key]; if (!d) return;
    e.preventDefault(); const k = Math.max(0, Math.min(hs.length - 1, elegido + d)); if (k !== elegido) irAHorizonte(k, true);
  });
  lineaT.barra = r; caja.replaceChildren(r); marcasT(); if (conFoco) r.focus();
  lineaT.signo = signo;
}
function marcasT() {
  const caja = $("#pestanas"), hs = resultado.horizontes, W = caja.clientWidth, x = h => h / lineaT.largo * W, signo = hs.at(-1).etiqueta[0] === "-" ? "−" : "+"; if (!W) return;
  for (const e of [...caja.children]) if (e !== lineaT.barra) e.remove();
  const puestos = [], cabe = (c, w) => puestos.every(([a, b]) => c + w / 2 + 4 < a || c - w / 2 - 4 > b), ocupa = (c, w) => puestos.push([c - w / 2, c + w / 2]);
  // Primero el elegido, el último y el primero; los demás, si caben. Un punto siempre queda.
  const orden = [...new Set([elegido, hs.length - 1, 0, ...hs.keys()])];
  for (const i of orden) {
    const h = horasDe(hs[i]), b = nodo("button", `${signo}${cifra(h, h % 1 > .05 && h % 1 < .95 ? 1 : 0)} h`); b.type = "button"; b.setAttribute("aria-pressed", i === elegido); b.style.left = x(h) + "px";
    b.title = `${hs[i].etiqueta} · ${hora(hs[i].instante)} UTC`; b.append(nodo("span", utc(hs[i].instante, { weekday: "short", hour: "2-digit", minute: "2-digit" }))); b.onclick = () => irAHorizonte(i, true); caja.append(b);
    let w = b.offsetWidth; if (!cabe(x(h), w)) { b.classList.add("corto"); w = b.offsetWidth; }   // sin sitio para el día, solo las horas
    if (cabe(x(h), w)) ocupa(x(h), w); else { b.classList.add("mudo"); b.setAttribute("aria-label", b.title); }
  }
  if (cabe(0, 26)) { const e = nodo("span", "LKP", "marca"); e.style.left = "0"; caja.append(e); ocupa(0, 26); }
  // Marcas redondas: cada 6 h en un caso corto, y más separadas cuanto más largo.
  const paso = [1, 2, 3, 6, 12, 24, 48].find(p => lineaT.largo / p <= 12) ?? 48;
  for (let h = paso; h < lineaT.largo; h += paso) {
    const t = nodo("i", null, "punto"); t.style.left = x(h) + "px"; caja.append(t);
    if (hs.some(q => Math.abs(horasDe(q) - h) < .05) || !cabe(x(h), 30)) continue;
    const e = nodo("span", `${h} h`, "marca"); e.style.left = x(h) + "px"; caja.append(e); ocupa(x(h), 30);
  }
}
function irAHorizonte(i, encuadrar) { elegido = i; mostrar(encuadrar); if (lineaT.barra) lineaT.barra.value = horasDe(resultado.horizontes[i]); }
const pegado = h => { const i = resultado.horizontes.findIndex(x => Math.abs(horasDe(x) - h) <= lineaT.largo * .012); return i; };
/** Entre dos horizontes se ve la deriva de camino; encima de uno, su zona. Con unidades desplegadas solo se mueve al soltar. */
function irAHora(h) {
  parar(); if (plan) return;
  const hs = resultado.horizontes, cerca = pegado(h), k = cerca >= 0 ? cerca : Math.max(0, hs.findIndex(x => horasDe(x) >= h));
  if (k !== elegido) { elegido = k; mostrar(false); }
  if (!deriva) return;
  if (cerca >= 0) { $("#tiempo").value = 1000; return moverDeriva(); }
  const t = Date.parse(resultado.caso.inicio) + h * 36e5 * (hs.at(-1).instante < resultado.caso.inicio ? -1 : 1);
  $("#tiempo").step = "any"; $("#tiempo").value = Math.max(0, Math.min(999.9, (t - deriva.t0) / (deriva.t1 - deriva.t0) * 1000)); moverDeriva();
}
function soltarHora(h) {
  const hs = resultado.horizontes;
  if (plan || !deriva) { const k = hs.reduce((a, x, i) => Math.abs(horasDe(x) - h) < Math.abs(horasDe(hs[a]) - h) ? i : a, 0); return k === elegido ? void (lineaT.barra.value = horasDe(hs[k])) : irAHorizonte(k, true); }
  if (pegado(h) >= 0) lineaT.barra.value = horasDe(hs[elegido]); marcasT();
}
/** La barra de abajo mueve también la de arriba. */
function seguirHorizonte(t) { if (lineaT.barra && !lineaT.arrastra) lineaT.barra.value = Math.abs(t - Date.parse(resultado.caso.inicio)) / 36e5; }
new ResizeObserver(() => { if (resultado && lineaT.barra?.isConnected) marcasT(); }).observe($("#pestanas"));
