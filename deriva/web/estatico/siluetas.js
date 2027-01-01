"use strict";
/* Dibujos de las unidades: un cuerpo por secciones para el 3D y su planta para el mapa. Unidad: media eslora de cabina. */
const PIEZAS = (() => {
  // Sección: [avance, semimanga, abajo, arriba, redondez]. 1 = elipse; menos, más cuadrada.
  const blanco = [246, 246, 242], negro = [24, 32, 42], naranja = [240, 100, 30], gris = [120, 130, 138];
  /** Más secciones entre las dadas, para que las franjas tengan dónde cortar. */
  const fino = (s, paso) => s.flatMap((a, i) => { const b = s[i + 1]; if (!b) return [a]; const n = Math.max(1, Math.ceil((a[0] - b[0]) / paso)); return Array.from({ length: n }, (_, k) => a.map((v, j) => v + (b[j] - v) * k / n)); });
  // Franjas inclinadas, como las de verdad: más a proa arriba que abajo. Devuelve si cae en una.
  const franja = (a, f, ...fs) => { const x = a - (f - .5) * .55; return fs.some(([p, q]) => x > p && x < q); };
  const heli = {
    cuerpos: [
      { s: fino([[2.25, .05, .42, .52], [2.05, .26, .22, .72], [1.6, .46, .06, 1.02], [1.05, .56, 0, 1.3], [.3, .58, 0, 1.36], [-.6, .56, .02, 1.36], [-1.15, .44, .22, 1.3], [-1.6, .26, .55, 1.2], [-2.6, .17, .72, 1.12], [-3.9, .1, .86, 1.08]], .14),
        color: (a, f, lado) => a > 1.05 && a < 1.95 && f > .5 ? negro : a > -.75 && a <= 1.05 && f > .55 && f < .82 && lado ? negro : franja(a, f, [.3, .85], [-.05, .12], [-2.95, -2.45], [-3.25, -3.1]) ? naranja : a < -1.3 && f > .85 ? negro : blanco },
      { s: [[.75, .1, 1.3, 1.42], [.45, .3, 1.3, 1.62], [-.5, .32, 1.3, 1.66], [-1.2, .14, 1.24, 1.42]], color: () => blanco },
    ],
    planos: [
      { p: [[-3.55, 0, 1], [-4.25, 0, 1.95], [-4.5, 0, 1.95], [-4.1, 0, .85]], c: blanco },
      { p: [[-3.3, -.75, 1], [-3.65, -.75, 1], [-3.75, .75, 1], [-3.4, .75, 1]], c: blanco },
      { p: [[-.1, .55, .1], [-1.05, .55, .1], [-1.0, .82, .14], [-.2, .82, .14]], c: blanco }, { p: [[-.1, -.55, .1], [-1.05, -.55, .1], [-1.0, -.82, .14], [-.2, -.82, .14]], c: blanco },
    ],
    rotor: { a: 0, h: 1.95, r: 3.2, palas: 5 }, cola: { a: -4.3, e: .12, h: 1.75, r: .62, palas: 4 },
  };
  const verde = [27, 90, 60], rojo = [200, 16, 46], amarillo = [244, 195, 29], plomo = [163, 171, 174];
  // El Cuco: EC135, corto y redondo, con patines y la cola carenada.
  const ec135 = {
    cuerpos: [
      { s: fino([[1.95, .05, .35, .5], [1.75, .32, .12, .85], [1.25, .56, 0, 1.22], [.6, .62, 0, 1.38], [-.3, .6, .04, 1.4], [-.9, .46, .25, 1.36], [-1.35, .22, .7, 1.24], [-3.1, .11, .82, 1.1]], .13),
        color: (a, f, lado) => a < -1.2 ? f > .6 ? verde : blanco : a > 1.1 && f > .42 && f < .97 ? negro : f < .24 + Math.max(0, -a) * .55 ? verde : a > -.55 && a < 1 && f > .5 && f < .84 && lado && (a < -.1 || a > .05) && (a < .48 || a > .6) ? negro : blanco },
      { s: [[.55, .1, 1.36, 1.46], [.25, .28, 1.36, 1.66], [-.5, .28, 1.36, 1.66], [-.95, .12, 1.3, 1.42]], color: () => verde },
    ],
    planos: [
      { p: [[-2.95, 0, .4], [-3.3, 0, .35], [-3.75, 0, .7], [-3.85, 0, 1.25], [-3.5, 0, 1.5], [-3.05, 0, 1.3]], c: blanco }, { p: [[-3.15, 0, .5], [-3.3, 0, .1], [-3.6, 0, .1], [-3.7, 0, .65]], c: verde },
      { p: [[-3.1, 0, 1.3], [-3.55, 0, 2.2], [-3.95, 0, 2.2], [-3.8, 0, 1.2]], c: blanco }, { p: [[-3.35, .02, 1.75], [-3.47, .02, 2], [-3.9, .02, 2], [-3.87, .02, 1.75]], c: amarillo }, { p: [[-3.35, -.02, 1.75], [-3.47, -.02, 2], [-3.9, -.02, 2], [-3.87, -.02, 1.75]], c: amarillo },
      { p: [[-2.5, -.75, 1], [-2.85, -.75, 1], [-2.85, .75, 1], [-2.5, .75, 1]], c: verde },
      ...[-1, 1].flatMap(k => [{ p: [[1.5, k * .68, -.32], [1.35, k * .74, -.42], [-1.05, k * .74, -.42], [-1.05, k * .66, -.42]], c: negro }, ...[.75, -.5].map(a => ({ p: [[a, k * .4, .08], [a - .09, k * .4, .08], [a - .09, k * .7, -.4], [a, k * .7, -.4]], c: negro }))]),
    ],
    rotor: { a: 0, h: 1.95, r: 2.8, palas: 4 },
  };
  const ala = (a0, a1, e0, e1, h, c) => [-1, 1].map(k => ({ p: [[a0, k * e0, h], [a0 - .12, k * e1, h + .05], [a1 + .12, k * e1, h + .05], [a1, k * e0, h]], c }));
  const avion = {
    cuerpos: [
      { s: fino([[3.3, .05, .5, .62], [3, .3, .25, .95], [2.4, .44, .1, 1.2], [1.2, .47, .06, 1.28], [-.8, .47, .08, 1.28], [-1.8, .34, .5, 1.24], [-3.2, .1, 1, 1.18]], .16),
        color: (a, f) => a > 2.5 && a < 3 && f > .55 ? negro : franja(a, f, [-1.35, -.8], [-1.7, -1.55]) ? naranja : blanco },
      ...[-1, 1].map(k => ({ s: [[1.5, .08, 1.06, 1.24], [1.3, .19, .96, 1.34], [.1, .17, .98, 1.34], [-.3, .05, 1.1, 1.24]], eje: k * 1.15, color: () => blanco })),
    ],
    planos: [...ala(.85, -.1, 0, 2.9, 1.36, blanco), ...ala(.75, .02, 2.9, 3.6, 1.41, naranja), ...ala(-2.55, -3.15, 0, 1.35, 1.2, blanco),
      { p: [[-2.1, 0, 1.22], [-3, 0, 2.5], [-3.5, 0, 2.5], [-3.2, 0, 1.15]], c: naranja },
      ...[-1, 1].map(k => ({ p: Array.from({ length: 12 }, (_, i) => [1.55, k * 1.15 + .55 * Math.cos(i * Math.PI / 6), 1.15 + .55 * Math.sin(i * Math.PI / 6)]), c: [150, 158, 164] }))],
  };
  // El CN-235 del 801: gris, franja amarilla con borde negro, punteras amarillas y la bandera en la deriva.
  const sar801 = {
    cuerpos: avion.cuerpos.map((c, i) => i ? { ...c, color: () => plomo } : { ...c, color: (a, f, lado) => a > 2.5 && a < 3 && f > .55 ? negro : franja(a, f, [-1.72, -1.27]) ? amarillo : franja(a, f, [-1.9, -1.1]) ? negro : lado && a > 1.9 && a < 2.4 && f > .35 && f < .55 ? amarillo : plomo }),
    planos: [...ala(.85, -.1, 0, 2.9, 1.36, plomo), ...ala(.75, .02, 2.9, 3.35, 1.4, plomo), ...ala(.66, .1, 3.35, 3.6, 1.42, amarillo), ...ala(-2.55, -3.15, 0, 1.35, 1.2, plomo),
      { p: [[-2.1, 0, 1.22], [-3, 0, 2.5], [-3.5, 0, 2.5], [-3.2, 0, 1.15]], c: plomo },
      ...[-.02, .02].flatMap(y => [[1.55, 1.7, rojo], [1.7, 1.95, amarillo], [1.95, 2.1, rojo]].map(([z0, z1, c]) => { const a = z => -2.1 - .9 * (z - 1.22) / 1.28, b = z => -3.2 - .3 * (z - 1.15) / 1.35; return { p: [[a(z0) - .12, y, z0], [a(z1) - .12, y, z1], [b(z1), y, z1], [b(z0), y, z0]], c }; })),
      ...avion.planos.slice(-2)],
  };
  const barco = {
    cuerpos: [
      { s: [[2.6, .04, .5, .85], [1.9, .45, .15, .78], [.9, .72, 0, .68], [-.8, .76, 0, .62], [-2.2, .7, .05, .6]], cuadrada: true, color: (a, f) => f < .5 ? naranja : [250, 122, 48] },
      { s: [[1.05, .4, .62, .9], [.7, .48, .62, 1.3], [-.7, .48, .6, 1.34], [-.95, .44, .6, 1.2]], cuadrada: true, color: (a, f) => f > .45 && f < .95 ? negro : blanco },
      { s: [[-.1, .06, 1.3, 1.36], [-.25, .06, 1.3, 2], [-.4, .06, 1.3, 2]], cuadrada: true, color: () => gris },
    ], planos: [],
  };
  return { helicoptero: heli, ec135, avion, sar801, barco };
})();

/** `ver(avante, estribor, alto)` -> [x, y, lejanía] en pantalla. */
function dibujarUnidad(g, u, ver, giro) {
  const modelo = PIEZAS[perfilDe(u)] ?? PIEZAS.barco, caras = [], N = 16;
  const cara = (p, c, normal) => {
    const q = p.map(v => ver(...v)), n = Math.hypot(...normal) || 1, luz = .78 + .3 * (normal[2] / n) + .1 * (normal[1] / n);
    caras.push([q.reduce((s, v) => s + v[2], 0) / q.length, q, `rgb(${c.map(v => Math.max(0, Math.min(255, Math.round(v * luz)))).join()})`]);
  };
  for (const b of modelo.cuerpos) {
    const anillo = ([a, w, z0, z1]) => Array.from({ length: N }, (_, i) => {
      let c = Math.cos(i * 2 * Math.PI / N), s = Math.sin(i * 2 * Math.PI / N);
      const k = b.cuadrada ? .35 : .72; c = Math.sign(c) * Math.abs(c) ** k; s = Math.sign(s) * Math.abs(s) ** k;
      return [a, (b.eje ?? 0) + w * c, (z0 + z1) / 2 + (z1 - z0) / 2 * s];
    });
    const an = b.s.map(anillo);
    for (let k = 0; k < an.length - 1; k++) for (let i = 0; i < N; i++) {
      const j = (i + 1) % N, p = [an[k][i], an[k][j], an[k + 1][j], an[k + 1][i]], ang = (i + .5) * 2 * Math.PI / N;
      cara(p, b.color((an[k][0][0] + an[k + 1][0][0]) / 2, (Math.sin(ang) + 1) / 2, Math.abs(Math.cos(ang)) > .5), [0, Math.cos(ang), Math.sin(ang)]);
    }
    cara(an.at(-1), b.color(an.at(-1)[0][0], .5, false), [-1, 0, 0]);
  }
  for (const { p, c } of modelo.planos) cara(p, c, [0, .3, .7]);
  caras.sort((a, b) => b[0] - a[0]);
  for (const [, q, c] of caras) {
    g.beginPath(); for (const v of q) g.lineTo(v[0], v[1]); g.closePath();
    g.fillStyle = g.strokeStyle = c; g.lineWidth = .8; g.fill(); g.stroke();
  }
  const aspas = (n, r, punto, grueso) => {
    g.lineCap = "round";
    for (let i = 0; i < n; i++) {
      const v = giro + i * 2 * Math.PI / n, [x0, y0] = punto(0, v), [x1, y1] = punto(r, v);
      g.strokeStyle = "#16222b"; g.lineWidth = grueso; g.beginPath(); g.moveTo(x0, y0); g.lineTo(x1, y1); g.stroke();
      const [x2, y2] = punto(r * .86, v); g.strokeStyle = "#ffd23f"; g.lineWidth = grueso * .8; g.beginPath(); g.moveTo(x2, y2); g.lineTo(x1, y1); g.stroke();
    }
  };
  const { rotor: R, cola: C } = modelo;
  if (!R) return;
  g.beginPath(); for (let i = 0; i < 40; i++) g.lineTo(...ver(R.a + R.r * Math.cos(i * Math.PI / 20), R.r * Math.sin(i * Math.PI / 20), R.h).slice(0, 2)); g.closePath();
  g.fillStyle = "#7f8b9433"; g.fill();
  const eje = [ver(R.a, 0, 1.6), ver(R.a, 0, R.h)], escala = Math.max(1.6, Math.hypot(...[0, 1].map(k => ver(1, 0, 0)[k] - ver(0, 0, 0)[k])) * .14);
  g.strokeStyle = "#16222b"; g.lineWidth = escala * 1.6; g.beginPath(); g.moveTo(...eje[0].slice(0, 2)); g.lineTo(...eje[1].slice(0, 2)); g.stroke();
  if (C) aspas(C.palas, C.r, (r, v) => ver(C.a + r * Math.cos(v * 1.3), C.e, C.h + r * Math.sin(v * 1.3)), escala * .6);
  aspas(R.palas, R.r, (r, v) => ver(R.a + r * Math.cos(v), r * Math.sin(v), R.h), escala);
}

/** Planta para el mapa, proa arriba; solo recibe números. */
function plantaUnidad(u, rumbo, giro) {
  const { tipo } = u, { cuerpo, franja } = libreaDe(u);
  const palas = Array.from({ length: franja === LIBREAS.guardia.franja ? 4 : 5 }, (_, i, n = franja === LIBREAS.guardia.franja ? 4 : 5) => `<g transform="rotate(${giro + i * 360 / n})"><path d="M0 0V-23" stroke="#16222b" stroke-width="1.8"/><path d="M0 -19.5V-23" stroke="#ffd23f" stroke-width="1.8"/></g>`).join("");
  const linea = `stroke="#16222b" stroke-width=".7" stroke-linejoin="round"`, heli = `<circle r="23" fill="#5b687233"/><path d="M-2 9L-.9 27H.9L2 9Z" fill="${cuerpo}" ${linea}/><path d="M-1.700 14.500L1.700 13V17L-1.500 18.500ZM-1.300 20.500L1.300 19.500V21L-1.200 22Z" fill="${franja}"/><path d="M-6 23H6V25.6H-6Z" fill="${cuerpo}" ${linea}/><path d="M-1 24H1V31.500H-1Z" fill="${cuerpo}" ${linea}/><path d="M1 28.5H3.4M2.6 25.5V31.5" stroke="#16222b" stroke-width="1"/>` +
    `<path d="M-6.4 0H-4.4V7H-5.6ZM6.4 0H4.4V7H5.6Z" fill="${cuerpo}" ${linea}/><path d="M0 -17C3.4 -16 4.6 -11 4.6 -6V5C4.6 9 2.4 12 0 12S-4.6 9 -4.6 5V-6C-4.6 -11 -3.4 -16 0 -17Z" fill="${cuerpo}" ${linea}/>` +
    `<path d="M0 -15.4C2.6 -14.6 3.7 -11.4 3.8 -8.4L0 -7.2L-3.8 -8.4C-3.7 -11.4 -2.6 -14.6 0 -15.4Z" fill="#18202a"/><path d="M-4.300 -6.500H4.300V-2H-4.300ZM-4.300 -.5H4.300V1H-4.300Z" fill="${franja}"/>${palas}<circle r="1.9" fill="#16222b"/>`;
  const cuco = `<circle r="21" fill="#5b687233"/><path d="M-5.400 -12V11M5.400 -12V11" stroke="#16222b" stroke-width="1"/><path d="M-1.800 9L-.9 24H.9L1.800 9Z" fill="${franja}" ${linea}/><path d="M-6 19H6V21.500H-6Z" fill="${franja}" ${linea}/><path d="M-1.300 23H1.300V31H-1.300Z" fill="${cuerpo}" ${linea}/><path d="M-1.300 28.500H1.300V31H-1.300Z" fill="${franja}"/>` +
    `<path d="M0 -16C3.800 -15 5 -11 5 -6V3C5 8 2.600 11 0 11S-5 8 -5 3V-6C-5 -11 -3.800 -15 0 -16Z" fill="${cuerpo}" ${linea}/><path d="M0 -15C3 -14 4.100 -11 4.200 -7.800L0 -6.500L-4.200 -7.800C-4.100 -11 -3 -14 0 -15Z" fill="#18202a"/><path d="M-3 -2H3V5L4.300 5.500C3.700 8.700 1.800 10.300 0 10.300S-3.700 8.700 -4.300 5.500L-3 5Z" fill="${franja}"/>${palas}<circle r="1.9" fill="#16222b"/>`;
  const barco = `<path d="M0 -21C4 -16 6.4 -9 6.4 -2V17H-6.4V-2C-6.4 -9 -4 -16 0 -21Z" fill="#f0641e"/><path d="M0 -17C2.8 -13 4.4 -8 4.4 -3V14.6H-4.4V-3C-4.4 -8 -2.8 -13 0 -17Z" fill="#fa8a4c"/><path d="M-4 -6H4L4.4 6H-4.4Z" fill="#f6f6f2"/><path d="M-3.6 -5.4H3.6L3.8 -2.6H-3.8Z" fill="#18202a"/><circle cy="2" r="1.4" fill="#78828a"/>`;
  return `<svg width="64" height="64" viewBox="-34 -34 68 68"><g transform="rotate(${+rumbo})">${perfilDe(u) === "ec135" ? cuco : tipo === "helicoptero" ? heli : PLANTAS[perfilDe(u)]?.({ cuerpo, franja }) ?? barco}</g></svg>`;
}

/* Las demás, desde arriba y a proporción entre ellas: CN-235, salvamar de 21 m, guardamar de 32 m, remolcador de 40 m y lancha de 8 m. */
const PLANTAS = {
  avion: c => `<path d="M-31 -5L-11 -8H11L31 -5V-1.4L11 1.6H-11L-31 -1.4Z" fill="${c.cuerpo}" stroke="#16222b" stroke-width=".8"/><path d="M-31 -5L-25 -5.900V-.4L-31 -1.400ZM31 -5L25 -5.900V-.4L31 -1.400Z" fill="${c.franja}"/>` +
    `<path d="M-12 20.800L0 18.500L12 20.800V23.600L0 25L-12 23.600Z" fill="${c.franja}" stroke="#16222b" stroke-width=".7"/><path d="M0 -25C2.700 -23.500 3.600 -20 3.600 -16V8L1.300 26.500H-1.300L-3.600 8V-16C-3.600 -20 -2.700 -23.500 0 -25Z" fill="${c.cuerpo}" stroke="#16222b" stroke-width=".8"/>` +
    `<path d="M-3.600 3H3.600V8L3.100 12H-3.100L-3.600 8Z" fill="${c.franja}"/><path d="M-2.700 -20.200C-1.500 -21.600 1.500 -21.600 2.700 -20.200L3.200 -17.800H-3.200Z" fill="#18202a"/><path d="M-.5 15H.5V28H-.5Z" fill="${c.franja}" stroke="#16222b" stroke-width=".4"/>` +
    `<path d="M-11 -13.500H-7.600L-7.200 0H-11.400ZM11 -13.500H7.600L7.200 0H11.400Z" fill="#d9dcdc" stroke="#16222b" stroke-width=".7"/><path d="M-15 -14H-3.600M15 -14H3.600" stroke="#16222b" stroke-width="1.300" stroke-linecap="round" opacity=".75"/>`,
  sar801: c => `<path d="M-31 -5L-11 -8H11L31 -5V-1.4L11 1.6H-11L-31 -1.4Z" fill="${c.cuerpo}" stroke="#16222b" stroke-width=".8"/><path d="M-31 -5L-28.500 -5.400V-.9L-31 -1.400ZM31 -5L28.500 -5.400V-.9L31 -1.400Z" fill="${c.franja}"/>` +
    `<path d="M-12 20.800L0 18.500L12 20.800V23.600L0 25L-12 23.600Z" fill="${c.cuerpo}" stroke="#16222b" stroke-width=".7"/><path d="M0 -25C2.700 -23.500 3.600 -20 3.600 -16V8L1.300 26.500H-1.300L-3.600 8V-16C-3.600 -20 -2.700 -23.500 0 -25Z" fill="${c.cuerpo}" stroke="#16222b" stroke-width=".8"/>` +
    `<path d="M-3 11H3L2.500 16.500H-2.500Z" fill="#16222b"/><path d="M-2.900 12H2.900L2.600 15.500H-2.600Z" fill="${c.franja}"/><path d="M-2.700 -20.200C-1.500 -21.600 1.500 -21.600 2.700 -20.200L3.200 -17.800H-3.200Z" fill="#18202a"/><path d="M-.5 15H.5V28H-.5Z" fill="${c.cuerpo}" stroke="#16222b" stroke-width=".4"/>` +
    `<path d="M-11 -13.500H-7.600L-7.200 0H-11.400ZM11 -13.500H7.600L7.200 0H11.400Z" fill="#d9dcdc" stroke="#16222b" stroke-width=".7"/><path d="M-15 -14H-3.600M15 -14H3.600" stroke="#16222b" stroke-width="1.300" stroke-linecap="round" opacity=".75"/>`,
  salvamar: () => `<path d="M0 -22C3.800 -17.500 6 -11.500 6 -5V19.500H-6V-5C-6 -11.500 -3.800 -17.500 0 -22Z" fill="#f0641e" stroke="#2b343b" stroke-width="1.800"/><path d="M0 -17.500C2.600 -14 4 -10 4 -5.500H-4C-4 -10 -2.600 -14 0 -17.500Z" fill="#fa8a4c"/>` +
    `<path d="M-4.300 -4.500L-3.200 -7H3.200L4.300 -4.500V8H-4.300Z" fill="#f9924f"/><path d="M-3.800 -4.300L-2.900 -6.300H2.900L3.800 -4.300Z" fill="#18202a"/><path d="M-4.300 -3.300H-3.300V3H-4.300ZM4.300 -3.300H3.300V3H4.300Z" fill="#18202a"/><path d="M-3.600 1.500H3.600" stroke="#16222b" stroke-width="1.200"/><circle cy="4.300" r="1.300" fill="#7a868e"/><path d="M-4 10H4V17H-4Z" fill="#c9510f"/><path d="M-4.500 19.500H4.500V21.800H-4.500Z" fill="#7a868e"/>`,
  guardamar: () => `<path d="M0 -28C4 -23 6.600 -15.500 6.600 -7.500V24.500H-6.600V-7.500C-6.600 -15.500 -4 -23 0 -28Z" fill="#f0641e" stroke="#2b343b" stroke-width="1.200"/><path d="M0 -23C2.800 -18.500 4.700 -14 4.800 -9H-4.800C-4.700 -14 -2.800 -18.500 0 -23Z" fill="#fa8a4c"/>` +
    `<path d="M-5.200 -5.500L-3.800 -9.200H3.800L5.200 -5.500V10.500H-5.200Z" fill="#f9924f"/><path d="M-4.700 -5.400L-3.500 -8.300H3.500L4.700 -5.400Z" fill="#18202a"/><path d="M-5.200 -4.300H-4V1.500H-5.200ZM5.200 -4.300H4V1.500H5.200Z" fill="#18202a"/><path d="M-4.600 2.500H4.600M-3 5H3" stroke="#16222b" stroke-width="1.100"/><circle cy="2.500" r="1.400" fill="#7a868e"/>` +
    `<path d="M-2.200 13.500C-2.200 12 2.200 12 2.200 13.500V21.500H-2.200Z" fill="#2b343b"/><path d="M-1 14.500H1V20.500H-1Z" fill="#9aa4aa"/><path d="M4.600 13V20.500" stroke="#f6c33b" stroke-width="1.400"/>`,
  remolcador: () => `<path d="M0 -30C5.500 -26 8.800 -19 8.800 -11V25C8.800 26.500 7.800 27.500 6.300 27.500H-6.300C-7.800 27.500 -8.800 26.500 -8.800 25V-11C-8.800 -19 -5.500 -26 0 -30Z" fill="#f0641e" stroke="#2b343b" stroke-width="1.400"/><path d="M0 -25.500C3.800 -22.500 6.200 -18 6.400 -13.500H-6.400C-6.200 -18 -3.800 -22.500 0 -25.500Z" fill="#fa8a4c"/>` +
    `<path d="M-7 -9L-5.500 -13.500H5.500L7 -9V2.500H-7Z" fill="#f9924f"/><path d="M-6.300 -8.800L-5 -12.400H5L6.300 -8.800Z" fill="#18202a"/><path d="M-7 -7.500H-5.600V-1.500H-7ZM7 -7.500H5.600V-1.500H7Z" fill="#18202a"/><path d="M-3.800 -3.500H3.800" stroke="#16222b" stroke-width="1.200"/><circle cy="-3.500" r="1.500" fill="#7a868e"/>` +
    `<path d="M-6.200 4H-3.200V8.500H-6.200ZM6.200 4H3.200V8.500H6.200Z" fill="#2b343b"/><path d="M-6.800 10.500H6.800V25.500H-6.800Z" fill="#a8764a"/><path d="M-3 11.500H3V15H-3Z" fill="#2b343b"/><path d="M0 15V25.500" stroke="#2b343b" stroke-width=".9"/>`,
  lancha: () => `<path d="M0 -17C3.500 -13.500 5.500 -9 5.500 -4V14H-5.500V-4C-5.500 -9 -3.500 -13.500 0 -17Z" fill="#f0641e" stroke="#2b343b" stroke-width="1"/><path d="M0 -12C2 -9.500 3 -7 3 -4V13H-3V-4C-3 -7 -2 -9.500 0 -12Z" fill="#f6f6f2"/><path d="M-2 -3L-1.500 -5H1.500L2 -3V2H-2Z" fill="#18202a"/><path d="M-3.500 8H3.500" stroke="#7a868e" stroke-width="1.400"/><path d="M-3.500 14H-.6V18H-3.500ZM3.500 14H.6V18H3.500Z" fill="#18202a"/>`,
};
