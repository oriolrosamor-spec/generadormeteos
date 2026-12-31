"use strict";
/* Aceptar la búsqueda que propone GARBÍ o hacer una personalizada: la zona se mueve, se estira y se gira en el mapa, y se ve lo que se gana o se pierde. */
const capaZona = L.layerGroup().addTo(mapa), LADO_MINIMO = 0.5;
let editor = null;

const cosenoEn = la => Math.cos(la * Math.PI / 180);
/** Ejes de la zona en millas: a lo largo y a lo ancho, (este, norte). */
const ejesDe = z => { const e = z.eje * Math.PI / 180; return [[Math.sin(e), Math.cos(e)], [Math.cos(e), -Math.sin(e)]]; };
const mover_mn = ([la, lo], x, y) => [la + y / 60, lo + x / 60 / cosenoEn(la)];
/** Punto de la zona a `l` y `a` (de -0,5 a 0,5) de sus dos lados. */
function puntoZona(z, l, a) {
  const [u, v] = ejesDe(z), p = l * z.largo, q = a * z.ancho;
  return mover_mn([z.lat, z.lon], u[0] * p + v[0] * q, u[1] * p + v[1] * q);
}
const esquinas = z => [[.5, -.5], [.5, .5], [-.5, .5], [-.5, -.5]].map(([l, a]) => puntoZona(z, l, a));
/** Como la quiere el motor: el largo es el lado mayor y el eje va de 0 a 180. */
const ordenada = z => { const gira = z.ancho > z.largo, eje = ((z.eje + (gira ? 90 : 0)) % 180 + 180) % 180;
  return { lat: z.lat, lon: z.lon, largo: gira ? z.ancho : z.largo, ancho: gira ? z.largo : z.ancho, eje }; };

/** erf con error menor de 2e-7: la misma ley de detección que el motor. */
function erf(x) {
  const t = 1 / (1 + 0.5 * x);
  return 1 - t * Math.exp(-x * x - 1.26551223 + t * (1.00002368 + t * (0.37409196 + t * (0.09678418 + t * (-0.18628806 + t * (0.27886807 + t * (-1.13520398 + t * (1.48851587 + t * (-0.82215223 + t * 0.17087277)))))))));
}
/** Lo que daría una zona con el esfuerzo de estas unidades. El viaje cambia un poco al moverla: al calcular se afina. */
function estimar(z) {
  const r = resultado.horizontes[plan.horizonte].relieve, n = 48, area = z.largo * z.ancho; let suma = 0;
  for (let i = 0; i < n; i++) for (let j = 0; j < n; j++) suma += muestra(r, puntoZona(z, (i + .5) / n - .5, (j + .5) / n - .5));
  const esfuerzo = plan.van.reduce((s, u) => s + u.esfuerzo, 0), ideal = plan.van.every(u => u.factores[0] === 1 && u.factores[1] === 1);
  const c = esfuerzo / area, poc = Math.min(1, suma / n / n / 1000 * r.maximo * area), pod = ideal ? erf(Math.sqrt(Math.PI) / 2 * c) : 1 - Math.exp(-c);
  return { area, cobertura: c, poc, pod, pos: poc * pod };
}

function terminarEditor() {
  if (!editor) return;
  editor = null; capaZona.clearLayers();
  for (const c of [capaPlan, capaMovil]) if (!mapa.hasLayer(c)) c.addTo(mapa);
}

function asa(clase, titulo, donde, alMover) {
  const m = L.marker(donde, { draggable: true, keyboard: false, title: titulo, zIndexOffset: 2000, icon: L.divIcon({ html: nodo("i"), className: "asa " + clase, iconSize: [36, 36] }) });
  m.on("drag", () => { const p = m.getLatLng(); alMover([p.lat, p.lng]); }).addTo(capaZona);
  return m;
}
/** Solo sin despliegue 3D y con mapa de probabilidad: hace falta ver lo que se toca. */
function personalizar(caja) {
  parar(); if (en3d) ver3d(false);
  const o = plan.propia ? plan.zona : plan.entera;
  const z = { lat: o.lat, lon: o.lon, largo: o.largo, ancho: o.ancho, eje: o.eje }, asas = {};
  editor = { z };
  mapa.removeLayer(capaPlan); mapa.removeLayer(capaMovil);
  const garbi = plan.optima ?? plan.entera;
  L.polygon(garbi.vertices, { color: "#16222b", weight: 1.5, dashArray: "5 5", fill: false, interactive: false }).addTo(capaZona);
  const dibujo = L.polygon(esquinas(z), { color: "#0f4a96", weight: 3, fill: false, interactive: false }).addTo(capaZona);
  const s = nodo("section", null, "propuesta"), t = nodo("table", null, "versus"), dice = nodo("p"), fallo = nodo("p", null, "fallo"), medidas = {};
  s.id = "editor-zona"; dice.setAttribute("aria-live", "polite"); fallo.hidden = true; fallo.setAttribute("role", "alert");
  const cambio = () => {
    dibujo.setLatLngs(esquinas(z));
    [[.5, -.5], [.5, .5], [-.5, .5], [-.5, -.5]].forEach(([l, a], i) => asas["e" + i].setLatLng(puntoZona(z, l, a)));
    asas.centro.setLatLng([z.lat, z.lon]); asas.giro.setLatLng(puntoZona(z, .5 + .18 * Math.max(z.ancho / z.largo, .6), 0));
    const e = estimar(z), mejor = plan.optimaPos ?? plan.pos, cab = nodo("tr"), fila = nodo("tr");
    for (const [n, v] of [["POS de tu zona", `${cifra(e.pos * 100, 1)} %`], ["POS de la de GARBÍ", `${cifra(mejor * 100, 1)} %`]]) { cab.append(nodo("th", n)); fila.append(nodo("td", v)); }
    t.replaceChildren(cab, fila);
    dice.textContent = `${cifra(e.area, 1)} mn² · POC ${cifra(e.poc * 100, 1)} % · cobertura ${cifra(e.cobertura, 1)}. `
      + (e.cobertura < 0.5 ? "Demasiado grande para estas unidades: el manual pide 0,5 o más." : e.cobertura > 2 ? "Pequeña: sobra esfuerzo, puedes abarcar más." : "");
    const m = ordenada(z);
    for (const [k, v] of [["largo", cifra(m.largo, 1)], ["ancho", cifra(m.ancho, 1)], ["eje", cifra(m.eje)]]) if (document.activeElement !== medidas[k]) medidas[k].value = v;
  };
  for (const [i, [l, a]] of [[.5, -.5], [.5, .5], [-.5, .5], [-.5, -.5]].entries()) asas["e" + i] = asa("esquina", "Estirar", puntoZona(z, l, a), p => {
    // La esquina contraria no se mueve.
    const fija = puntoZona(z, -l, -a), [u, v] = ejesDe(z), x = (p[1] - fija[1]) * 60 * cosenoEn(fija[0]), y = (p[0] - fija[0]) * 60;
    z.largo = Math.max(LADO_MINIMO, (x * u[0] + y * u[1]) * Math.sign(l)); z.ancho = Math.max(LADO_MINIMO, (x * v[0] + y * v[1]) * Math.sign(a));
    const p2 = z.largo * l, q2 = z.ancho * a; [z.lat, z.lon] = mover_mn(fija, u[0] * p2 + v[0] * q2, u[1] * p2 + v[1] * q2);
    cambio();
  });
  asas.centro = asa("centro", "Mover", [z.lat, z.lon], p => { [z.lat, z.lon] = p; cambio(); });
  asas.giro = asa("giro", "Girar", [z.lat, z.lon], p => { z.eje = (hacia([z.lat, z.lon], p) * 180 / Math.PI + 360) % 360; cambio(); });
  const aMano = plegable("medidas de la zona", ["Poner medidas a mano"], "mas"), numeros = nodo("div", null, "dos");
  for (const [k, n, min, max] of [["largo", "Largo, mn", LADO_MINIMO, 200], ["ancho", "Ancho, mn", LADO_MINIMO, 200], ["eje", "Eje, grados", 0, 360]]) {
    const l = nodo("label", n), x = medidas[k] = nodo("input"); x.inputMode = "decimal";
    x.onchange = () => {
      const v = +x.value.trim().replace(/\./g, "").replace(",", "."), bien = x.value.trim() && v >= min && v <= max;
      fallo.hidden = bien; if (!bien) { fallo.textContent = `${n}: de ${cifra(min, min % 1 ? 1 : 0)} a ${max}`; return; }
      Object.assign(z, ordenada(z), { [k]: v }); cambio();
    };
    l.append(x); numeros.append(l);
  }
  aMano.append(numeros);
  const calcula = nodo("button", "Calcular con mi zona", "principal"), deja = nodo("button", "Cancelar"), fila = nodo("div", null, "fila");
  calcula.type = deja.type = "button";
  deja.onclick = () => { terminarEditor(); caja.replaceWith(decision()); mover(); };
  calcula.onclick = async () => {
    calcula.disabled = true; fallo.hidden = true;
    try { await desplegarPropia(ordenada(z)); } catch (x) { fallo.textContent = x.message; fallo.hidden = false; } finally { calcula.disabled = false; }
  };
  fila.append(calcula, deja);
  s.append(nodo("h4", "Búsqueda personalizada"), nodo("p", "En el mapa, tira de las esquinas para estirarla, del centro para moverla y del punto de fuera para girarla. A trazos, la de GARBÍ."), t, dice, aMano, fallo, fila);
  caja.replaceChildren(s); cambio();
  mapa.fitBounds(L.latLngBounds([...esquinas(z), ...garbi.vertices]), { padding: [60, 60], animate: false });
}

async function desplegarPropia(z) {
  const deCaso = resultado, delPlan = plan, h = resultado.horizontes[plan.horizonte];
  const d = await pedir("desplegar", { zona: z, fija: true, unidades: plan.medios, instante: h.instante, aviso: plan.aviso, viento_kt: h.viento[1], ...plan.ajustes,
    objetos: resultado.objetos, relieve: h.relieve, caso: resultado.caso });
  if (deCaso !== resultado || delPlan !== plan) return;
  if (!d.unidades.some(u => !u.error)) throw Error("Ninguna unidad puede buscar ahí: " + d.unidades[0].error);
  const mejor = delPlan.propia ? { optima: delPlan.optima, optimaPos: delPlan.optimaPos, deGarbi: delPlan.deGarbi } : { optima: delPlan.entera, optimaPos: delPlan.pos, deGarbi: delPlan.crudo };
  const base = delPlan.zona.base ?? delPlan.zona.nombre;
  quitarPlan();
  plan = { ...d, horizonte: elegido, zona: { ...d.entera, nombre: "Personalizada", base }, propia: true, ...mejor, visibilidad: delPlan.visibilidad, aviso: delPlan.aviso, medios: delPlan.medios, ajustes: delPlan.ajustes, ...resultado.actualizado };
  estrenarPlan();
}
function estrenarPlan() {
  plan.crudo ??= JSON.stringify(plan); plan.van = plan.unidades.filter(u => !u.error); guardado = false;
  pintarPlan(); $("#plan-resultado").scrollIntoView({ block: "nearest" });
}
function volverGarbi() {
  const crudo = plan.deGarbi; quitarPlan();
  plan = JSON.parse(crudo); delete plan.aceptada; plan.crudo = JSON.stringify(plan); estrenarPlan();
}

/** Lo primero tras desplegar: aceptar o personalizar. Lo aceptado sale en el informe forward. */
function decision() {
  const caja = nodo("div"), s = nodo("section", null, "propuesta"), fila = nodo("div", null, "fila"), h = resultado.horizontes[plan.horizonte];
  caja.id = "decision"; caja.append(s);
  const boton = (texto, clase, hacer) => { const b = nodo("button", texto, clase); b.type = "button"; b.onclick = hacer; fila.append(b); };
  const pos = v => `${cifra(v * 100, 1)} %`, tuya = plan.propia, suya = plan.elegida ? "GARBÍ" : "tus ajustes";
  if (plan.aceptada) {
    s.append(nodo("h4", "✓ Búsqueda aceptada"), nodo("p", `${tuya ? "Zona personalizada" : `Zona de ${suya}`} · POS ${pos(plan.pos)} · ${hora(plan.aceptada)} UTC`));
    if (plan.registro) s.append(nodo("p", "Ya está en el registro de guardia: para cambiarla, usa «Actualizar plan de acción»."));
    else { boton("Cambiar", "", () => { anotarPlan("aceptada", null); caja.replaceWith(decision()); }); s.append(fila); }
    return caja;
  }
  if (tuya) {
    const t = nodo("table", null, "versus"), cab = nodo("tr"), f = nodo("tr"), pierde = plan.optimaPos - plan.pos;
    for (const [n, v] of [["POS de tu zona", plan.pos], ["POS de la de GARBÍ", plan.optimaPos]]) { cab.append(nodo("th", n)); f.append(nodo("td", pos(v))); }
    t.append(cab, f);
    s.append(nodo("h4", "Búsqueda personalizada"), t, nodo("p", pierde > 0.002 ? `Con tu zona se pierden ${cifra(pierde * 100, 1)} puntos. Puede compensar si sabes algo que el cálculo no sabe.` : pierde < -0.002 ? `Con tu zona se ganan ${cifra(-pierde * 100, 1)} puntos.` : "Dan prácticamente lo mismo."));
  } else s.append(nodo("h4", `Búsqueda propuesta por ${suya}`), nodo("p", `${cifra(plan.area, 1)} mn² · POS ${pos(plan.pos)}${plan.elegida ? ". Con estas unidades no se puede sacar mucho más" : ""}`));
  boton("Aceptar", "principal", () => { anotarPlan("aceptada", new Date().toISOString()); caja.replaceWith(decision()); });
  // El motor contaría a quien ya está en la mar como si saliera de base.
  const fuera = plan.van.some(u => u.en_curso);
  if (fuera) s.append(nodo("p", "Hay unidades ya en la mar: de momento, la zona solo se puede personalizar antes de salir."));
  if (h.relieve && plan.entera && !fuera) boton(tuya ? "Ajustar" : "Personalizar", "", () => personalizar(caja));
  if (tuya) boton("Volver a la de GARBÍ", "", volverGarbi);
  s.append(fila);
  return caja;
}
