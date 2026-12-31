"use strict";
/* Probabilidad como relieve sobre el mar y la costa. Lienzo 2D, sin bibliotecas. */
const RAMPA = [[253, 227, 211], [251, 196, 164], [248, 154, 104], [244, 114, 48], [210, 87, 15], [165, 63, 8], [107, 39, 5]];
/** Color de 0 (menos probable) a 1 (más), en un solo tono y sin escalones. */
function tono(v) {
  const f = Math.max(0, Math.min(1, v)) * (RAMPA.length - 1), i = Math.min(Math.floor(f), RAMPA.length - 2);
  return RAMPA[i].map((c, k) => Math.round(c + (RAMPA[i + 1][k] - c) * (f - i)));
}

function Monte(lienzo) {
  let giro = -0.5, alza = 0.75, zoom = 1, datos = null, pendiente = false;
  const MAR = [173, 211, 240], TIERRA = [226, 219, 200], ALTURA = 0.55;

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
    const cx = caja.width / 2, cy = caja.height / 2 + ALTURA * ce * escala * 0.25;
    // x al este, y al norte, z arriba; el lado mayor mide 1.
    const punto = (x, y, z) => [cx + (x * ca - y * sa) * escala, cy - ((x * sa + y * ca) * se + z * ALTURA * ce) * escala];
    const v = (i, j) => r.valores[Math.max(0, Math.min(n - 1, i)) * m + Math.max(0, Math.min(m - 1, j))] / 1000;
    const px = j => (j - (m - 1) / 2) / lado, py = i => (i - (n - 1) / 2) / lado;

    // De lejos a cerca, para que lo próximo tape lo que hay detrás.
    const filas = [...Array(n - 1).keys()], cols = [...Array(m - 1).keys()];
    if (ca > 0) filas.reverse();
    if (sa > 0) cols.reverse();
    const malla = Array.from({ length: n }, (_, i) => Array.from({ length: m }, (_, j) => punto(px(j), py(i), v(i, j))));
    for (const i of filas) for (const j of cols) {
      const [a, b, c, d] = [v(i, j), v(i, j + 1), v(i + 1, j + 1), v(i + 1, j)], h = (a + b + c + d) / 4;
      const base = r.tierra[i * m + j] === "1" ? TIERRA : MAR, esquinas = [i * m + j, i * m + j + 1, (i + 1) * m + j, (i + 1) * m + j + 1], enZona = r.zona && esquinas.some(q => r.zona[q]);
      // En la simulación, la zona lleva un velo rojo sobre el color de la probabilidad y lo barrido va en verde.
      const pod = enZona ? Math.max(...esquinas.map(q => r.visto[q])) : 0, rojo = [214, 40, 59], verde = [28, 138, 76];
      const peso = Math.max(enZona ? 0.3 + 0.56 * pod : 0, Math.min(1, h / 0.05)), t = enZona ? tono(h).map((v, q) => { const velo = v + (rojo[q] - v) * 0.18; return velo + (verde[q] - velo) * pod; }) : tono(h);
      // Luz fija desde el noroeste: es lo que da volumen a la ladera.
      const luz = Math.max(0.72, Math.min(1.18, 1 + ((b + c - a - d) * -0.5 + (c + d - a - b) * 0.5) * lado * -0.045));
      const color = `rgb(${base.map((s, k) => Math.min(255, Math.round((s + (t[k] - s) * peso) * (peso ? 1 + (luz - 1) * peso : 1))))})`;
      g.beginPath();
      for (const p of [malla[i][j], malla[i][j + 1], malla[i + 1][j + 1], malla[i + 1][j]]) g.lineTo(...p);
      g.closePath(); g.fillStyle = g.strokeStyle = color; g.lineWidth = 0.7; g.fill(); g.stroke();
    }

    // Los bordes de las zonas van por la montaña original, no por el hueco de lo ya buscado.
    const v0 = (i, j) => (r.base ?? r.valores)[Math.max(0, Math.min(n - 1, i)) * m + Math.max(0, Math.min(m - 1, j))] / 1000;
    const suave = (i, j, v) => {
      const a = Math.floor(i), b = Math.floor(j), f = i - a, h = j - b;
      return (1 - f) * ((1 - h) * v(a, b) + h * v(a, b + 1)) + f * ((1 - h) * v(a + 1, b) + h * v(a + 1, b + 1));
    };
    const situar = (lat, lon, alto = v) => {
      const i = (lat - r.sur) / (r.norte - r.sur) * n - 0.5, j = (lon - r.oeste) / (r.este - r.oeste) * m - 0.5;
      return { dentro: i >= 0 && j >= 0 && i <= n - 1 && j <= m - 1, x: px(j), y: py(i), z: suave(i, j, alto) };
    };
    for (const z of zonas) {
      // La línea sigue la ladera; fuera de la malla no se dibuja.
      const camino = new Path2D(); let dentro = false;
      z.vertices.forEach((a, k) => {
        const b = z.vertices[(k + 1) % 4];
        for (let s = 0; s <= 60; s++) {
          const q = situar(a[0] + (b[0] - a[0]) * s / 60, a[1] + (b[1] - a[1]) * s / 60, v0);
          if (q.dentro) camino[dentro ? "lineTo" : "moveTo"](...punto(q.x, q.y, q.z + 0.006));
          dentro = q.dentro;
        }
      });
      g.strokeStyle = "#ffffffc0"; g.lineWidth = z.capa === "prioritaria" ? 6 : 4; g.stroke(camino);
      g.strokeStyle = "#16222b"; g.lineWidth = z.capa === "prioritaria" ? 3 : 1.5; g.stroke(camino);
    }

    const rotulo = (texto, x, y, lado = "center") => {
      g.font = "600 14px system-ui, sans-serif"; g.textAlign = lado;
      g.lineWidth = 4; g.strokeStyle = "#fff"; g.strokeText(texto, x, y); g.fillStyle = "#16222b"; g.fillText(texto, x, y);
    };
    const u = situar(...lkp);
    if (u.dentro) {
      const pie = punto(u.x, u.y, u.z), alto = [pie[0], pie[1] - 46];
      g.strokeStyle = "#dc3c3d"; g.lineWidth = 2.5; g.beginPath(); g.moveTo(...pie); g.lineTo(...alto); g.stroke();
      g.beginPath(); g.arc(...alto, 6, 0, 7); g.fillStyle = "#dc3c3d"; g.fill(); g.strokeStyle = "#fff"; g.lineWidth = 2; g.stroke();
      rotulo("Última posición", alto[0] - 11, alto[1] + 5, "right");
    }
    if (sim?.rastro) for (const [c, ancho] of [["#fff", 5], ["#6a4ce2", 2.5]]) {
      g.beginPath(); for (const p of sim.rastro) { const q = situar(...p); if (q.dentro) g.lineTo(...punto(q.x, q.y, q.z + 0.008)); }
      g.strokeStyle = c; g.lineWidth = ancho; g.stroke();
    }
    // Viento (oscuro) y corriente (azul), sobre el mar; los dos apuntan hacia donde empujan.
    let cerca = null;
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
      if (!q.dentro || q.z > 0.12) continue;
      soplo(w, q);
      const pie = punto(q.x, q.y, q.z); if (!cerca || pie[1] > cerca.pie[1]) cerca = { pie };
    }
    if (cerca) vectores.texto.forEach((x, k) => rotulo(x, cerca.pie[0], cerca.pie[1] + 30 + 18 * k));
    // Centro de la probabilidad: palo discontinuo, punto verde y, en lo alto, lo que empuja ahí.
    const c = vectores?.centro, q = c && situar(c.lat, c.lon);
    if (q?.dentro) {
      const alto = q.z + 0.34, pie = punto(q.x, q.y, q.z), cima = punto(q.x, q.y, alto);
      for (const [color, ancho] of [["#fff", 6], ["#0b7a3e", 3]]) { g.setLineDash([8, 7]); g.lineCap = "butt"; g.strokeStyle = color; g.lineWidth = ancho; g.beginPath(); g.moveTo(...pie); g.lineTo(...cima); g.stroke(); }
      g.setLineDash([]);
      soplo(c, { ...q, z: alto }, 1.7);
      for (const [p, radio] of [[pie, 4], [cima, 7]]) { g.beginPath(); g.arc(...p, radio, 0, 7); g.fillStyle = "#0b7a3e"; g.fill(); g.strokeStyle = "#fff"; g.lineWidth = 2; g.stroke(); }
      c.textos.forEach((x, k) => rotulo(x, cima[0] + 46, cima[1] - 8 + 18 * k, "left"));
    }
    if (sim?.van) unidades(g, sim, situar, punto, rotulo);
    const k = sim || q?.dentro ? -1 : r.valores.indexOf(1000), cima = punto(px(k % m), py(Math.floor(k / m)), 1);
    if (k >= 0) rotulo(`${(r.maximo * 100).toLocaleString("es-ES", { maximumSignificantDigits: 2 })} % por mn²`, cima[0], cima[1] - 12);

    // Norte
    const [nx, ny] = [-sa, -ca * se], l = Math.hypot(nx, ny) || 1, o = [caja.width - 46, 52];
    const punta = [o[0] + nx / l * 24, o[1] + ny / l * 24];
    g.strokeStyle = g.fillStyle = tinta; g.lineWidth = 2.5;
    g.beginPath(); g.moveTo(o[0] - nx / l * 16, o[1] - ny / l * 16); g.lineTo(...punta); g.stroke();
    g.beginPath(); g.arc(...punta, 4, 0, 7); g.fill();
    g.textAlign = "center"; g.textBaseline = "middle"; g.fillText("N", o[0] + nx / l * 38, o[1] + ny / l * 38); g.textBaseline = "alphabetic";
    g.font = "13px system-ui, sans-serif"; g.textAlign = "left"; g.fillStyle = tinta;
    g.fillText(sim?.nota ?? (sim ? "Campana: POD de una pasada según la distancia a la traza. El área de probabilidades baja según POC nueva = (1 − POD) × POC."
      : "Arrastra para girar, rueda para acercar. La altura es relativa al máximo de este horizonte."), 12, caja.height - 14, caja.width - 24);
  }

  /** Unidades sobre la ladera: sombra, huella y silueta. `situar` da el punto del relieve bajo una posición. */
  function unidades(g, sim, situar, punto, rotulo) {
    const paso = 1 / 60, coseno = Math.cos(sim.van[0]?.lat * Math.PI / 180);
    for (const u of sim.van) {
      const s = Math.sin(u.rumbo), c = Math.cos(u.rumbo);
      // (avante, estribor) en mn -> punto en el relieve
      const suelo = (a, e) => situar(u.lat + (a * c - e * s) * paso, u.lon + (a * s + e * c) * paso / coseno);
      const aqui = suelo(0, 0);
      if (!aqui.dentro) continue;
      // Solo vuela lo que vuela: los barcos van a ras de agua, no sobre la montaña.
      if (!u.aerea) aqui.z = 0;
      const traza = (puntos, relleno, linea, ancho) => {
        g.beginPath(); for (const p of puntos) g.lineTo(...p); g.closePath();
        if (relleno) { g.fillStyle = relleno; g.fill(); }
        if (linea) { g.strokeStyle = linea; g.lineWidth = ancho; g.stroke(); }
      };
      if (u.buscando) {
        // Campana de alcance lateral: su altura es la POD de una pasada a esa distancia de la traza.
        const w = u.barrido, k = w * w / 4 / Math.PI, alto = 0.2;
        const campana = a => Array.from({ length: 41 }, (_, i) => {
          const e = (i / 20 - 1) * 2 * w, q = suelo(a, e);
          return punto(q.x, q.y, aqui.z + (e ? 1 - Math.exp(-k / (e * e)) : 1) * alto);
        });
        const secciones = [-0.24, -0.16, -0.08, 0].map(campana);
        for (const c of secciones) traza(c, "#19c8e64d", "#0b7f94", 1);
        traza(secciones.at(-1), "#19c8e690", "#fff", 2);
        if (u.aerea) for (const i of [0, 40]) { g.beginPath(); g.moveTo(...punto(aqui.x, aqui.y, aqui.z + 0.36)); g.lineTo(...secciones.at(-1)[i]); g.strokeStyle = "#19c8e6"; g.lineWidth = 1.5; g.stroke(); }
      }
      // Silueta a tamaño fijo: a escala no se vería.
      const z = aqui.z + (u.aerea ? 0.36 : 0), k = u.aerea ? 0.026 : 0.02;
      // El dibujo es mucho mayor que el barco: con `porPopa`, la posición es la popa y no tapa su propia estela.
      const ver = (avante, e, h) => {
        const a = avante + (u.porPopa ? 2.4 : 0), x = aqui.x + (a * s + e * c) * k, y = aqui.y + (a * c - e * s) * k, alto = z + h * k / ALTURA, fondo = x * Math.sin(giro) + y * Math.cos(giro);
        return [...punto(x, y, alto), fondo * Math.cos(alza) - alto * ALTURA * Math.sin(alza)];
      };
      dibujarUnidad(g, u.aerea ? "heli" : "barco", ver, sim.giro);
      const alto = ver(0, 0, u.aerea ? 4.6 : 2.6);
      rotulo(u.buscando ? `${u.nombre} · huella ${u.barrido.toLocaleString("es-ES", { maximumFractionDigits: 2 })} mn` : u.nombre, alto[0], alto[1] - 8);
    }
  }

  const mover = (dx, dy) => { giro += dx; alza = Math.max(0.25, Math.min(1.5, alza + dy)); repintar(); };
  const acercar = f => { zoom = Math.max(0.6, Math.min(4, zoom * f)); repintar(); };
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
    pintar(h, lkp, visibles, sim, vectores) {
      datos = { vectores, r: sim?.r ?? h.relieve, sim, lkp, zonas: sim?.sinZonas ? [] : h.zonas.filter(z => z.capa !== "iamsar" && visibles.has(z.capa)) };
      repintar();
    },
  };
}
