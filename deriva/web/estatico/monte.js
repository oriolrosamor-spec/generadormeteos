"use strict";
/* Probabilidad como relieve sobre el mar y la costa. Lienzo 2D, sin bibliotecas. */
const RAMPA = [[255, 246, 220], [254, 220, 158], [252, 174, 97], [241, 120, 47], [207, 66, 22], [148, 26, 24], [69, 4, 18]];
/** Color de 0 (menos probable) a 1 (más), en un solo tono y sin escalones. */
function tono(v) {
  const f = Math.max(0, Math.min(1, v)) * (RAMPA.length - 1), i = Math.min(Math.floor(f), RAMPA.length - 2);
  return RAMPA[i].map((c, k) => Math.round(c + (RAMPA[i + 1][k] - c) * (f - i)));
}

/**
 * Sitio para un bloque de ancho × alto, lo más cerca posible de `ancla`, sin pisar `cajas` [x0, y0, x1, y1] ni `puntos` [x, y],
 * y sin que la línea que lo une al ancla cruce una caja. `antes` se conserva si sigue libre, para que no salte al animar. Nulo si no cabe.
 */
function hueco(ancla, ancho, alto, cajas, puntos, marco, antes) {
  const M = 7, vale = ([x, y]) => {
    const [a, b, c, d] = [x - M, y - M, x + ancho + M, y + alto + M];
    if (a < marco[0] || b < marco[1] || c > marco[2] || d > marco[3]) return false;
    if (cajas.some(q => a < q[2] && c > q[0] && b < q[3] && d > q[1]) || puntos.some(p => p[0] > a && p[0] < c && p[1] > b && p[1] < d)) return false;
    const fin = [x > ancla[0] ? x : x + ancho, y + alto / 2];
    for (let f = 0.1; f < 1; f += 0.04) {
      const p = [ancla[0] + (fin[0] - ancla[0]) * f, ancla[1] + (fin[1] - ancla[1]) * f];
      if (cajas.some(q => p[0] > q[0] && p[0] < q[2] && p[1] > q[1] && p[1] < q[3])) return false;
    }
    return true;
  };
  if (antes && vale(antes)) return antes;
  const sitios = [];
  for (let x = marco[0] + M; x < marco[2] - ancho; x += 14) for (let y = marco[1] + M; y < marco[3] - alto; y += 14)
    if (x > ancla[0] + 30 || x + ancho < ancla[0] - 30) sitios.push([x, y, Math.hypot(x + ancho / 2 - ancla[0], y + alto / 2 - ancla[1])]);
  return sitios.sort((a, b) => a[2] - b[2]).find(vale) ?? null;
}
/** Puntos cada pocos píxeles a lo largo de una línea quebrada. */
const jalonar = l => l.flatMap((b, k) => { const a = l[k - 1] ?? b, n = Math.ceil(Math.hypot(b[0] - a[0], b[1] - a[1]) / 8) || 1; return Array.from({ length: n }, (_, s) => [a[0] + (b[0] - a[0]) * (s + 1) / n, a[1] + (b[1] - a[1]) * (s + 1) / n]); });

/** Nombre, latitud, longitud y si es mar. */
const LUGARES = [["Mallorca", 39.74, 2.98], ["Ibiza", 38.98, 1.42], ["Formentera", 38.69, 1.46], ["Menorca", 39.97, 4.08], ["Cabrera", 39.14, 2.95],
  ["València", 39.47, -0.42], ["Dénia", 38.8, 0.02], ["Alacant", 38.38, -0.52], ["Barcelona", 41.42, 2.1], ["Tarragona", 41.15, 1.22],
  ["Canal de Mallorca", 39.45, 1.8, true], ["Canal de Menorca", 39.86, 3.6, true], ["Canal de Ibiza", 38.8, 0.72, true], ["Mar Balear", 40.4, 2.6, true]];
const NIVELES = [{ parte: 0.25, trazo: [] }, { parte: 0.5, trazo: [16, 5] }, { parte: 0.75, trazo: [9, 7] }, { parte: 0.9, trazo: [3, 7] }];
/** Curvas que encierran el 25, 50, 75 y 90 % de la probabilidad: líneas de [fila, columna, altura]. */
function curvas({ filas, columnas, valores }) {
  const orden = Float64Array.from(valores).sort().reverse(), total = orden.reduce((a, v) => a + v, 0); if (!total) return [];
  return NIVELES.map(({ parte }) => {
    let suma = 0, k = 0; while (k < orden.length - 1 && (suma += orden[k]) < total * parte) k++;
    const corte = orden[k] + 1e-6, v = (i, j) => valores[i * columnas + j], vecinos = new Map(), donde = new Map();
    const cruce = (i, j, a, b) => {
      const clave = `${i},${j},${a}`, p = v(i, j), q = v(i + a, j + b), f = (corte - p) / (q - p);
      donde.set(clave, [i + a * f, j + b * f, corte / 1000]); return clave;
    };
    const une = (a, b) => { for (const [x, y] of [[a, b], [b, a]]) vecinos.has(x) ? vecinos.get(x).push(y) : vecinos.set(x, [y]); };
    for (let i = 0; i < filas - 1; i++) for (let j = 0; j < columnas - 1; j++) {
      const [a, b, c, d] = [v(i, j) > corte, v(i, j + 1) > corte, v(i + 1, j + 1) > corte, v(i + 1, j) > corte], x = [];
      if (a !== b) x.push(cruce(i, j, 0, 1));
      if (b !== c) x.push(cruce(i, j + 1, 1, 0));
      if (c !== d) x.push(cruce(i + 1, j, 0, 1));
      if (d !== a) x.push(cruce(i, j, 1, 0));
      if (x.length === 2) une(...x); else if (x.length === 4) { a ? (une(x[0], x[1]), une(x[2], x[3])) : (une(x[0], x[3]), une(x[1], x[2])); }
    }
    const lineas = [];
    for (const inicio of vecinos.keys()) {
      if (!vecinos.get(inicio)?.length) continue;
      const l = [donde.get(inicio)]; let aqui = inicio;
      while (vecinos.get(aqui).length) {
        const otro = vecinos.get(aqui).pop(), w = vecinos.get(otro); w.splice(w.indexOf(aqui), 1);
        l.push(donde.get(otro)); aqui = otro;
      }
      if (l.length > 8) lineas.push(l);   // las motas sueltas solo ensucian
    }
    return { parte, lineas };
  });
}

function Monte(lienzo) {
  let giro = -0.12, alza = 0.62, zoom = 0.7, datos = null, pendiente = false, costa = [], sitioDatums = null;
  // Hasta dónde se ve alrededor del caso, en lados de su recuadro, y cuánto encoge lo lejano.
  const LEJOS = 3, FUGA = 0.17;
  const MAR = [173, 211, 240], TIERRA = [226, 219, 200], ALTURA = 0.28;

  function repintar() {
    if (pendiente || !datos) return;
    pendiente = true;
    requestAnimationFrame(() => { pendiente = false; if (!lienzo.hidden) trazar(); });
  }

  function trazar() {
    const { r, lkp, zonas, sim, vectores } = datos, n = r.filas, m = r.columnas, lado = Math.max(n, m);
    const caja = lienzo.getBoundingClientRect(), dpr = devicePixelRatio || 1;
    lienzo.width = caja.width * dpr; lienzo.height = caja.height * dpr;
    const g = lienzo.getContext("2d"); g.scale(dpr, dpr); g.lineJoin = "round";
    const tinta = getComputedStyle(document.body).color;
    const [ca, sa, ce, se] = [Math.cos(giro), Math.sin(giro), Math.cos(alza), Math.sin(alza)];
    const escala = Math.min(caja.width / 1.42, (caja.height - 90) / (1.2 * se + ALTURA * ce * 0.7)) * zoom;
    const cx = caja.width * 0.56, cy = caja.height * 0.56 + ALTURA * ce * escala * 0.25;
    // x al este, y al norte, z arriba; el lado mayor mide 1.
    const punto = (x, y, z) => {
      const f = escala / (1 + FUGA * ((x * sa + y * ca) * ce - z * ALTURA * se));
      return [cx + (x * ca - y * sa) * f, cy - ((x * sa + y * ca) * se + z * ALTURA * ce) * f];
    };
    const v = (i, j) => r.valores[Math.max(0, Math.min(n - 1, i)) * m + Math.max(0, Math.min(m - 1, j))] / 1000;
    const px = j => (j - (m - 1) / 2) / lado, py = i => (i - (n - 1) / 2) / lado;

    const plano = (lat, lon) => [px((lon - r.oeste) / (r.este - r.oeste) * m - 0.5), py((lat - r.sur) / (r.norte - r.sur) * n - 0.5)];
    // Lo que ningún nombre de dátum puede tapar.
    const cajas = [[0, 0, 110, 190], [caja.width - 90, 0, caja.width, 110], [0, caja.height - 34, caja.width, caja.height]], ocupado = [], tope = r.tope ?? 1;
    alrededor(g, plano, punto, cajas);

    // De lejos a cerca, para que lo próximo tape lo que hay detrás.
    const filas = [...Array(n - 1).keys()], cols = [...Array(m - 1).keys()];
    if (ca > 0) filas.reverse();
    if (sa > 0) cols.reverse();
    const malla = Array.from({ length: n }, (_, i) => Array.from({ length: m }, (_, j) => punto(px(j), py(i), v(i, j))));
    for (const i of filas) for (const j of cols) {
      const [a, b, c, d] = [v(i, j), v(i, j + 1), v(i + 1, j + 1), v(i + 1, j)], h = (a + b + c + d) / 4;
      if (h < 0.004) continue;   // ahí ya están el mar y la costa
      const base = r.tierra[i * m + j] === "1" ? TIERRA : MAR;
      const peso = Math.min(1, h / 0.05), t = tono(h / tope);
      // Luz fija desde el noroeste: es lo que da volumen a la ladera.
      const luz = Math.max(0.72, Math.min(1.18, 1 + ((b + c - a - d) * -0.5 + (c + d - a - b) * 0.5) * lado * -0.045));
      const color = `rgb(${base.map((s, k) => Math.min(255, Math.round((s + (t[k] - s) * peso) * (peso ? 1 + (luz - 1) * peso : 1))))})`;
      g.beginPath();
      for (const p of [malla[i][j], malla[i][j + 1], malla[i + 1][j + 1], malla[i + 1][j]]) g.lineTo(...p);
      g.closePath(); g.fillStyle = g.strokeStyle = color; g.lineWidth = 0.7; g.fill(); g.stroke();
    }

    const v0 = (i, j) => r.valores[Math.max(0, Math.min(n - 1, i)) * m + Math.max(0, Math.min(m - 1, j))] / 1000;
    const suave = (i, j, v) => {
      const a = Math.floor(i), b = Math.floor(j), f = i - a, h = j - b;
      return (1 - f) * ((1 - h) * v(a, b) + h * v(a, b + 1)) + f * ((1 - h) * v(a + 1, b) + h * v(a + 1, b + 1));
    };
    const situar = (lat, lon, alto = v) => {
      const i = (lat - r.sur) / (r.norte - r.sur) * n - 0.5, j = (lon - r.oeste) / (r.este - r.oeste) * m - 0.5;
      return { dentro: i >= 0 && j >= 0 && i <= n - 1 && j <= m - 1, x: px(j), y: py(i), z: suave(i, j, alto) };
    };
    // ¿Lo tapa el relieve? Se camina hacia quien mira y se compara la altura de la vista con la de la ladera.
    const seVe = (x, y, z) => {
      for (let s = 0.02; s < 0.9; s += 0.02) {
        const alto = z + 0.015 + s * se / ce / ALTURA; if (alto > 1) return true;
        if (suave((y - s * ca) * lado + (n - 1) / 2, (x - s * sa) * lado + (m - 1) / 2, v0) > alto) return false;
      }
      return true;
    };
    const carteles = [], fuera = [];
    // Curvas de nivel: cuanto más probable lo de dentro, más continuo el trazo. El % es la probabilidad que encierra cada una.
    for (const { parte, lineas } of curvas(r)) {
      const camino = new Path2D(), sitios = [];
      for (const l of lineas) {
        let antes = false;
        for (const [i, j, z] of l) {
          const x = px(j), y = py(i), se_ve = seVe(x, y, z), p = punto(x, y, z + 0.004);
          if (se_ve) { camino[antes ? "lineTo" : "moveTo"](...p); sitios.push(p); ocupado.push(p); }
          antes = se_ve;
        }
      }
      const { trazo } = NIVELES.find(q => q.parte === parte);
      g.lineCap = "butt"; g.setLineDash(trazo); g.strokeStyle = "#5a1e0866"; g.lineWidth = 1.7; g.stroke(camino); g.strokeStyle = "#ffffffd0"; g.lineWidth = 0.9; g.stroke(camino); g.setLineDash([]);
      const sitio = sitios.filter(([x, y]) => carteles.every(c => Math.abs(c.x - x) > 60 || Math.abs(c.y - y) > 26)).sort((a, b) => b[1] - a[1])[0];
      if (sitio) carteles.push({ texto: `${parte * 100} %`, color: "#fff", tinta: "#16222b", x: sitio[0], y: sitio[1] });
    }
    for (const z of zonas) {
      // La línea sigue la ladera; fuera de la malla no se dibuja.
      const camino = new Path2D(), sitios = []; let dentro = false;
      z.vertices.forEach((a, k) => {
        const b = z.vertices[(k + 1) % 4];
        for (let s = 0; s <= 60; s++) {
          const q = situar(a[0] + (b[0] - a[0]) * s / 60, a[1] + (b[1] - a[1]) * s / 60, v0);
          const p = punto(q.x, q.y, q.z + 0.006);
          if (q.dentro && !seVe(q.x, q.y, q.z)) q.dentro = false;
          if (q.dentro) { camino[dentro ? "lineTo" : "moveTo"](...p); ocupado.push(p); if (s % 10 === 0) sitios.push(p); }
          dentro = q.dentro;
        }
      });
      const [color, ancho, trazo] = { prioritaria: ["#16222b", 2, []], amplia: ["#16222b", 1.1, []] }[z.capa] ?? ["#6a4ce2", 1.5, [8, 5]];
      g.lineCap = "butt"; g.strokeStyle = "#ffffffd0"; g.lineWidth = ancho + 1.6; g.stroke(camino);
      g.setLineDash(trazo); g.strokeStyle = color; g.lineWidth = ancho; g.stroke(camino); g.setLineDash([]);
      const texto = `${z.capa === "iamsar" ? "IAMSAR" : z.nombre} · ${Math.round(z.poc * 100)} %`;
      const sitio = sitios.filter(p => p[0] > 20 && p[1] < caja.height - 40).sort((a, b) => (a[0] - a[1] * 0.4) - (b[0] - b[1] * 0.4))[0];
      if (sitio) fuera.push({ texto, color, p: sitio });
    }

    const rotulo = (texto, x, y, lado = "center") => {
      g.font = "600 14px system-ui, sans-serif"; g.textAlign = lado;
      g.lineWidth = 4; g.strokeStyle = "#fff"; g.strokeText(texto, x, y); g.fillStyle = "#16222b"; g.fillText(texto, x, y);
      const w = g.measureText(texto).width, a = x - { left: 0, center: w / 2, right: w }[lado]; cajas.push([a, y - 14, a + w, y + 5]);
    };
    // Los nombres van fuera del relieve, en columna, unidos por una línea a lo que nombran.
    const columna = (lista, x, y0) => lista.sort((a, b) => a.p[1] - b.p[1]).forEach((d, k) => {
      const y = y0 + k * 30, hasta = x < d.p[0] ? x + 60 : x - 60;
      for (const [c, ancho] of [["#fff", 4], [d.color, 1.5]]) { g.strokeStyle = c; g.lineWidth = ancho; g.beginPath(); g.moveTo(...d.p); g.lineTo(hasta, y); g.stroke(); }
      carteles.push({ texto: d.texto, color: d.color, x, y });
    });
    const u = situar(...lkp);
    if (fuera.length) columna(fuera, Math.max(85, Math.min(...fuera.map(d => d.p[0])) - 120), Math.max(fuera.reduce((a, d) => a + d.p[1], 0) / fuera.length, u.dentro ? punto(u.x, u.y, u.z)[1] : 0) + 10);
    if (u.dentro) {
      const pie = punto(u.x, u.y, u.z), alto = [pie[0], pie[1] - 46];
      g.strokeStyle = "#dc3c3d"; g.lineWidth = 2.5; g.beginPath(); g.moveTo(...pie); g.lineTo(...alto); g.stroke();
      g.beginPath(); g.arc(...alto, 6, 0, 7); g.fillStyle = "#dc3c3d"; g.fill(); g.strokeStyle = "#fff"; g.lineWidth = 2; g.stroke();
      rotulo("LKP", alto[0] - 11, alto[1] + 5, "right");
    }
    if (sim?.rastro) for (const [c, ancho] of [["#fff", 5], ["#0b7a3e", 2.5]]) {
      g.beginPath(); for (const p of sim.rastro) { const q = situar(...p); if (q.dentro) g.lineTo(...punto(q.x, q.y, q.z + 0.008)); }
      g.strokeStyle = c; g.lineWidth = ancho; g.stroke();
    }
    // Los tres dátums: la ruta sobre la ladera y el nombre, al final, donde haya sitio.
    const ds = (vectores?.datums ?? []).map(d => ({ ...d, q: situar(d.lat, d.lon) })).filter(d => d.q.dentro).map(d => ({ ...d, p: punto(d.q.x, d.q.y, d.q.z + 0.008) }));
    for (const d of ds) {
      const camino = new Path2D(); let antes = false;
      for (const x of d.ruta) {
        const q = situar(...x), si = q.dentro && seVe(q.x, q.y, q.z);
        if (si) camino[antes ? "lineTo" : "moveTo"](...punto(q.x, q.y, q.z + 0.008));
        antes = si;
      }
      for (const [c, ancho] of [["#fff", 3], ["#6a4ce2", 1.5]]) { g.strokeStyle = c; g.lineWidth = ancho; g.stroke(camino); }
    }
    for (const d of ds) { g.beginPath(); g.arc(...d.p, 5, 0, 7); g.fillStyle = "#6a4ce2"; g.fill(); g.strokeStyle = "#fff"; g.lineWidth = 2; g.stroke(); }
    // Viento (oscuro) y corriente (azul), sobre el mar; los dos apuntan hacia donde empujan.
    let cerca = null;
    const enTierra = (la, lo) => r.tierra[Math.floor((la - r.sur) / (r.norte - r.sur) * n) * m + Math.floor((lo - r.oeste) / (r.este - r.oeste) * m)] === "1";
    const soplo = (w, q, talla = 1) => {
      const tender = (w, largo, color, aparte) => {
        const l = Math.hypot(...w), sale = talla > 1 ? largo : 0; if (l < 0.05) return;
        const [ex, ey] = [w[0] / l, w[1] / l], p = (a, b) => { const [x, y] = [q.x + ex * (a + sale) - ey * b + aparte, q.y + ey * (a + sale) + ex * b]; return punto(x, y, q.z + 0.006); };
        const punta = () => { g.beginPath(); for (const c of [p(largo, 0), p(largo * .45, largo * .3), p(largo * .45, -largo * .3)]) g.lineTo(...c); g.closePath(); };
        for (const [c, a] of [["#ffffffd0", 5.5], [color, 2.8]]) {
          g.strokeStyle = g.fillStyle = c; g.lineWidth = a; g.lineCap = "round";
          g.beginPath(); for (const f of [-1, -.5, 0, .5]) g.lineTo(...p(largo * f, 0)); g.stroke(); punta(); if (a > 5) { g.lineWidth = 3; g.stroke(); } else g.fill();
        }
      };
      if (w.viento) tender(w.viento, (0.022 + Math.min(Math.hypot(...w.viento), 40) / 40 * 0.035) * talla, "#16222b", talla > 1 ? 0 : -0.02);
      if (w.corriente) tender(w.corriente, (0.018 + Math.min(Math.hypot(...w.corriente), 2) / 2 * 0.045) * talla, "#0f5fc4", talla > 1 ? 0 : 0.03);
    };
    for (const w of vectores ?? []) {
      const q = situar(w.lat, w.lon);
      // En la ladera parecerían trepar: ahí hablan las del centro.
      if (!q.dentro || q.z > 0.02 || enTierra(w.lat, w.lon)) continue;
      const pie = punto(q.x, q.y, q.z), bandera = u.dentro && punto(u.x, u.y, u.z);
      if (bandera && pie[0] > bandera[0] - 75 && pie[0] < bandera[0] + 30 && Math.abs(pie[1] - bandera[1] + 40) < 40) continue;   // no pisa «LKP»
      soplo(w, q); cajas.push([pie[0] - 32, pie[1] - 20, pie[0] + 32, pie[1] + 20]);
      if (!cerca || pie[1] > cerca.pie[1]) cerca = { pie };
    }
    if (cerca) vectores.texto.forEach((x, k) => rotulo(x, cerca.pie[0], cerca.pie[1] + 30 + 18 * k));
    // Centro de la probabilidad: palo discontinuo, punto verde y, en lo alto, lo que empuja ahí.
    const c = vectores?.centro, q = c && situar(c.lat, c.lon);
    if (q?.dentro) {
      const alto = q.z + 0.5, pie = punto(q.x, q.y, q.z), cima = punto(q.x, q.y, alto);
      for (const [color, ancho] of [["#fff", 6], ["#0b7a3e", 3]]) { g.setLineDash([8, 7]); g.lineCap = "butt"; g.strokeStyle = color; g.lineWidth = ancho; g.beginPath(); g.moveTo(...pie); g.lineTo(...cima); g.stroke(); }
      g.setLineDash([]);
      soplo(c, { ...q, z: alto }, 1.7); cajas.push([cima[0] - 45, cima[1] - 40, cima[0] + 45, cima[1] + 40]);
      for (const [p, radio] of [[pie, 4], [cima, 7]]) { g.beginPath(); g.arc(...p, radio, 0, 7); g.fillStyle = "#0b7a3e"; g.fill(); g.strokeStyle = "#fff"; g.lineWidth = 2; g.stroke(); }
      c.textos.forEach((x, k) => rotulo(x, cima[0] + 46, cima[1] - 8 + 18 * k, "left"));
    }
    if (sim?.van) unidades(g, sim, situar, punto, rotulo);
    const k = sim || q?.dentro ? -1 : r.valores.indexOf(1000), cima = punto(px(k % m), py(Math.floor(k / m)), 1);
    if (k >= 0) rotulo(`${(r.maximo * 100).toLocaleString("es-ES", { maximumSignificantDigits: 2 })} % por mn²`, cima[0], cima[1] - 12);

    for (const c of carteles) {
      if (c.tinta) {   // el % de cada curva: letra pequeña, sin recuadro
        g.font = "600 12px system-ui, sans-serif"; g.textAlign = "center"; g.lineWidth = 3; g.strokeStyle = "#ffffffd0"; g.strokeText(c.texto, c.x, c.y + 4); g.fillStyle = c.tinta; g.fillText(c.texto, c.x, c.y + 4);
        cajas.push([c.x - 18, c.y - 9, c.x + 18, c.y + 9]); continue;
      }
      g.font = "700 14px system-ui, sans-serif"; const w = g.measureText(c.texto).width + 18; cajas.push([c.x - w / 2, c.y - 12, c.x + w / 2, c.y + 12]);
      g.beginPath(); g.roundRect(c.x - w / 2, c.y - 12, w, 24, 6); g.fillStyle = c.color; g.fill(); g.strokeStyle = "#fff"; g.lineWidth = 1.5; g.stroke();
      g.textAlign = "center"; g.fillStyle = "#fff"; g.fillText(c.texto, c.x, c.y + 5);
    }

    if (ds.length) {
      g.font = "600 14px system-ui, sans-serif";
      const orden = ds.sort((a, b) => a.p[1] - b.p[1]), alto = 21, ancho = Math.max(...ds.map(d => g.measureText(d.nombre).width)), medio = orden[Math.floor(ds.length / 2)].p;
      for (const d of ds) ocupado.push(...jalonar(d.ruta.map(x => situar(...x)).filter(q => q.dentro).map(q => punto(q.x, q.y, q.z))));
      if (u.dentro) ocupado.push(...jalonar([punto(u.x, u.y, u.z), punto(u.x, u.y, u.z + 0.3)]));
      if (q?.dentro) ocupado.push(...jalonar([punto(q.x, q.y, q.z), punto(q.x, q.y, q.z + 0.5)]));
      const color = malla.flatMap((l, i) => i % 3 ? [] : l.filter((_, j) => j % 3 === 0 && v(i, j) > 0.04 * tope));
      const buscar = p => hueco(medio, ancho, alto * ds.length, cajas, p, [0, 0, caja.width, caja.height], sitioDatums);
      // Mejor fuera del color; si no cabe, al menos sin pisar líneas ni letras. Sin sitio, no se escriben.
      const s = sitioDatums = buscar([...ocupado, ...color]) ?? buscar(ocupado);
      if (s) {
        const derecha = s[0] > medio[0], x = derecha ? s[0] : s[0] + ancho;
        orden.forEach((d, k) => {
          const y = s[1] + alto * (k + 0.5);
          for (const [c, a] of [["#ffffffc0", 2.4], ["#6a4ce2", 1]]) { g.strokeStyle = c; g.lineWidth = a; g.beginPath(); g.moveTo(...d.p); g.lineTo(x + (derecha ? -5 : 5), y); g.stroke(); }
          g.textAlign = derecha ? "left" : "right"; g.lineWidth = 3.5; g.strokeStyle = "#fff"; g.strokeText(d.nombre, x, y + 5); g.fillStyle = "#4b32b8"; g.fillText(d.nombre, x, y + 5);
        });
      }
    }

    // Norte
    const [nx, ny] = [-sa, -ca * se], l = Math.hypot(nx, ny) || 1, o = [caja.width - 46, 52];
    const punta = [o[0] + nx / l * 24, o[1] + ny / l * 24];
    g.strokeStyle = g.fillStyle = tinta; g.lineWidth = 2.5;
    g.beginPath(); g.moveTo(o[0] - nx / l * 16, o[1] - ny / l * 16); g.lineTo(...punta); g.stroke();
    g.beginPath(); g.arc(...punta, 4, 0, 7); g.fill();
    g.textAlign = "center"; g.textBaseline = "middle"; g.fillText("N", o[0] + nx / l * 38, o[1] + ny / l * 38); g.textBaseline = "alphabetic";
    g.font = "13px system-ui, sans-serif"; g.textAlign = "left"; g.fillStyle = tinta;
    g.fillText(sim?.nota ?? ("Arrastra para girar, rueda para acercar. La altura es relativa al máximo de este horizonte."), 12, caja.height - 14, caja.width - 24);
  }

  /** Mar, costa plana, cuadrícula de medio grado y nombres: dice dónde está el caso. */
  function alrededor(g, plano, punto, cajas) {
    const relleno = (puntos, color, borde) => {
      g.beginPath(); for (const [x, y] of puntos) g.lineTo(...punto(x, y, 0)); g.closePath(); g.fillStyle = color; g.fill();
      if (borde) { g.strokeStyle = borde; g.lineWidth = 1; g.stroke(); }
    };
    const orilla = Array.from({ length: 73 }, (_, k) => [LEJOS * Math.cos(k * Math.PI / 36), LEJOS * Math.sin(k * Math.PI / 36)]);
    relleno(orilla, `rgb(${MAR})`);
    g.save(); g.beginPath(); for (const [x, y] of orilla) g.lineTo(...punto(x, y, 0)); g.clip();
    g.strokeStyle = "#ffffff80"; g.lineWidth = 1;
    // Fuera de ±LEJOS no se proyecta nada: detrás de quien mira, la perspectiva se daría la vuelta.
    const recta = (a, b) => { const l = recortar([plano(...a), plano(...b)], false); if (l.length > 1) { g.beginPath(); for (const [x, y] of l) g.lineTo(...punto(x, y, 0)); g.stroke(); } };
    for (let q = 36; q <= 43.5; q += 0.5) recta([q, -2], [q, 7]);
    for (let q = -2; q <= 7; q += 0.5) recta([36, q], [43.5, q]);
    for (const anillo of costa) { const l = recortar(anillo.map(p => plano(...p)), true); if (l.length > 2) relleno(l, `rgb(${TIERRA})`, "#8b8468"); }
    g.restore();
    for (const [texto, lat, lon, mar] of LUGARES) {
      const [x, y] = plano(lat, lon); if (Math.hypot(x, y) > LEJOS * 0.95) continue;
      g.font = mar ? "italic 14px system-ui, sans-serif" : "600 14px system-ui, sans-serif"; g.textAlign = "center";
      g.lineWidth = 3; g.strokeStyle = mar ? `rgb(${MAR})` : `rgb(${TIERRA})`; g.fillStyle = mar ? "#1d4f86" : "#4a4430";
      const p = punto(x, y, 0), w = g.measureText(texto).width / 2; cajas.push([p[0] - w, p[1] - 14, p[0] + w, p[1] + 5]); g.strokeText(texto, ...p); g.fillText(texto, ...p);
    }
  }
  /** Recorta una línea o un anillo al cuadrado de ±LEJOS. */
  function recortar(puntos, cerrado) {
    for (const [eje, signo] of [[0, 1], [0, -1], [1, 1], [1, -1]]) {
      const dentro = p => p[eje] * signo <= LEJOS, sale = [];
      for (let k = cerrado ? 0 : 1; k < puntos.length; k++) {
        const a = puntos[(k || puntos.length) - 1], b = puntos[k], f = (signo * LEJOS - a[eje]) / (b[eje] - a[eje]);
        if (!cerrado && k === 1 && dentro(a)) sale.push(a);
        if (dentro(a) !== dentro(b)) sale.push([a[0] + (b[0] - a[0]) * f, a[1] + (b[1] - a[1]) * f]);
        if (dentro(b)) sale.push(b);
      }
      puntos = sale; if (!puntos.length) break;
    }
    return puntos;
  }

  /** El barco perdido mientras abre camino. Las unidades de búsqueda solo se ven en el mapa: en 3D confunden. `situar` da el punto del relieve bajo una posición. */
  function unidades(g, sim, situar, punto, rotulo) {
    const paso = 1 / 60, coseno = Math.cos(sim.van[0]?.lat * Math.PI / 180);
    for (const u of sim.van) {
      const s = Math.sin(u.rumbo), c = Math.cos(u.rumbo);
      // (avante, estribor) en mn -> punto en el relieve
      const suelo = (a, e) => situar(u.lat + (a * c - e * s) * paso, u.lon + (a * s + e * c) * paso / coseno);
      const aqui = suelo(0, 0);
      if (!aqui.dentro) continue;
      // Solo vuela lo que vuela: los barcos van a ras de agua, no sobre el relieve.
      if (!u.aerea) aqui.z = 0;
      // Silueta a tamaño fijo: a escala no se vería.
      const z = aqui.z + (u.aerea ? 0.36 : 0), k = u.aerea ? 0.026 : 0.02;
      // El dibujo es mucho mayor que el barco: con `porPopa`, la posición es la popa y no tapa su propia estela.
      const ver = (avante, e, h) => {
        const a = avante + (u.porPopa ? 2.4 : 0), x = aqui.x + (a * s + e * c) * k, y = aqui.y + (a * c - e * s) * k, alto = z + h * k / ALTURA, fondo = x * Math.sin(giro) + y * Math.cos(giro);
        return [...punto(x, y, alto), fondo * Math.cos(alza) - alto * ALTURA * Math.sin(alza)];
      };
      dibujarUnidad(g, u.aerea ? "heli" : "barco", ver, sim.giro);
      const alto = ver(0, 0, u.aerea ? 4.6 : 2.6);
      rotulo(u.nombre, alto[0], alto[1] - 8);
    }
  }

  const mover = (dx, dy) => { giro += dx; alza = Math.max(0.25, Math.min(1.5, alza + dy)); repintar(); };
  const acercar = f => { zoom = Math.max(0.3, Math.min(4, zoom * f)); repintar(); };
  const dedos = new Map();
  lienzo.addEventListener("pointerdown", e => { lienzo.setPointerCapture(e.pointerId); dedos.set(e.pointerId, e); });
  lienzo.addEventListener("pointermove", e => {
    const antes = dedos.get(e.pointerId); if (!antes) return;
    if (dedos.size === 2) {
      const otro = [...dedos.values()].find(d => d.pointerId !== e.pointerId), d = p => Math.hypot(p.clientX - otro.clientX, p.clientY - otro.clientY);
      acercar(d(e) / (d(antes) || 1));
    } else mover((e.clientX - antes.clientX) * 0.008, (e.clientY - antes.clientY) * 0.006);
    dedos.set(e.pointerId, e);
  });
  for (const t of ["pointerup", "pointercancel"]) lienzo.addEventListener(t, e => dedos.delete(e.pointerId));
  lienzo.addEventListener("wheel", e => { e.preventDefault(); acercar(Math.exp(-e.deltaY * 0.0012)); }, { passive: false });
  lienzo.addEventListener("keydown", e => {
    const t = { ArrowLeft: [-0.12, 0], ArrowRight: [0.12, 0], ArrowUp: [0, 0.08], ArrowDown: [0, -0.08] }[e.key];
    if (t) { mover(...t); e.preventDefault(); }
    if (e.key === "+") acercar(1.15);
    if (e.key === "-") acercar(1 / 1.15);
  });
  new ResizeObserver(repintar).observe(lienzo);
  return {
    acercar,
    ponerCosta(anillos) { costa = anillos; repintar(); },
    pintar(h, lkp, visibles, sim, vectores) {
      datos = { vectores, r: sim?.r ?? h.relieve, sim, lkp, zonas: sim?.sinZonas ? [] : h.zonas.filter(z => visibles.has(z.capa)) };
      repintar();
    },
  };
}
