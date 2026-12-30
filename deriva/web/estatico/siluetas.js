"use strict";
/* Dibujos de las unidades: un cuerpo por secciones para el 3D y su planta para el mapa. Unidad: media eslora de cabina. */
const PIEZAS = (() => {
  // Sección: [avance, semimanga, abajo, arriba, redondez]. 1 = elipse; menos, más cuadrada.
  const rojo = [222, 58, 38], blanco = [246, 246, 242], negro = [24, 32, 42], naranja = [240, 100, 30], gris = [120, 130, 138];
  const heli = {
    cuerpos: [
      { s: [[2.25, .05, .42, .52], [2.05, .26, .22, .72], [1.6, .46, .06, 1.02], [1.05, .56, 0, 1.3], [.3, .58, 0, 1.36], [-.6, .56, .02, 1.36], [-1.15, .44, .22, 1.3], [-1.6, .26, .55, 1.2], [-2.6, .17, .72, 1.12], [-3.9, .1, .86, 1.08]],
        color: (a, f, lado) => a > 1.05 && f > .5 ? negro : a > -1 && a <= 1.05 && f > .52 && f < .8 && lado ? negro : f < .42 ? blanco : rojo },
      { s: [[.75, .1, 1.3, 1.42], [.45, .3, 1.3, 1.62], [-.5, .32, 1.3, 1.66], [-1.2, .14, 1.24, 1.42]], color: () => rojo },
    ],
    planos: [
      { p: [[-3.55, 0, 1], [-4.25, 0, 1.95], [-4.5, 0, 1.95], [-4.1, 0, .85]], c: rojo },
      { p: [[-3.3, -.75, 1], [-3.65, -.75, 1], [-3.75, .75, 1], [-3.4, .75, 1]], c: blanco },
      { p: [[-.1, .55, .1], [-1.05, .55, .1], [-1.0, .82, .14], [-.2, .82, .14]], c: rojo }, { p: [[-.1, -.55, .1], [-1.05, -.55, .1], [-1.0, -.82, .14], [-.2, -.82, .14]], c: rojo },
    ],
    rotor: { a: 0, h: 1.95, r: 3.2, palas: 5 }, cola: { a: -4.3, e: .12, h: 1.75, r: .62, palas: 4 },
  };
  const barco = {
    cuerpos: [
      { s: [[2.6, .04, .5, .85], [1.9, .45, .15, .78], [.9, .72, 0, .68], [-.8, .76, 0, .62], [-2.2, .7, .05, .6]], cuadrada: true, color: (a, f) => f < .5 ? naranja : [250, 122, 48] },
      { s: [[1.05, .4, .62, .9], [.7, .48, .62, 1.3], [-.7, .48, .6, 1.34], [-.95, .44, .6, 1.2]], cuadrada: true, color: (a, f) => f > .45 && f < .95 ? negro : blanco },
      { s: [[-.1, .06, 1.3, 1.36], [-.25, .06, 1.3, 2], [-.4, .06, 1.3, 2]], cuadrada: true, color: () => gris },
    ], planos: [],
  };
  return { heli, barco };
})();

/** `ver(avante, estribor, alto)` -> [x, y, lejanía] en pantalla. */
function dibujarUnidad(g, tipo, ver, giro) {
  const modelo = PIEZAS[tipo], caras = [], N = 16;
  const cara = (p, c, normal) => {
    const q = p.map(v => ver(...v)), n = Math.hypot(...normal) || 1, luz = .78 + .3 * (normal[2] / n) + .1 * (normal[1] / n);
    caras.push([q.reduce((s, v) => s + v[2], 0) / q.length, q, `rgb(${c.map(v => Math.max(0, Math.min(255, Math.round(v * luz)))).join()})`]);
  };
  for (const b of modelo.cuerpos) {
    const anillo = ([a, w, z0, z1]) => Array.from({ length: N }, (_, i) => {
      let c = Math.cos(i * 2 * Math.PI / N), s = Math.sin(i * 2 * Math.PI / N);
      const k = b.cuadrada ? .35 : .72; c = Math.sign(c) * Math.abs(c) ** k; s = Math.sign(s) * Math.abs(s) ** k;
      return [a, w * c, (z0 + z1) / 2 + (z1 - z0) / 2 * s];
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
  aspas(C.palas, C.r, (r, v) => ver(C.a + r * Math.cos(v * 1.3), C.e, C.h + r * Math.sin(v * 1.3)), escala * .6);
  aspas(R.palas, R.r, (r, v) => ver(R.a + r * Math.cos(v), r * Math.sin(v), R.h), escala);
}

/** Planta para el mapa, proa arriba; solo recibe números. */
function plantaUnidad(aerea, rumbo, giro) {
  const palas = Array.from({ length: 5 }, (_, i) => `<g transform="rotate(${giro + i * 72})"><path d="M0 0V-23" stroke="#16222b" stroke-width="1.8"/><path d="M0 -19.5V-23" stroke="#ffd23f" stroke-width="1.8"/></g>`).join("");
  const heli = `<circle r="23" fill="#5b687233"/><path d="M-1.6 9L-.8 27H.8L1.6 9Z" fill="#de3a26"/><path d="M-6 23H6V25.6H-6Z" fill="#f6f6f2"/><path d="M0 24V31" stroke="#de3a26" stroke-width="2.4"/><path d="M1 28.5H3.4M2.6 25.5V31.5" stroke="#16222b" stroke-width="1"/>` +
    `<path d="M0 -17C3.4 -16 4.6 -11 4.6 -6V5C4.6 9 2.4 12 0 12S-4.6 9 -4.6 5V-6C-4.6 -11 -3.4 -16 0 -17Z" fill="#de3a26"/><path d="M-6.4 0H-4.4V7H-5.6ZM6.4 0H4.4V7H5.6Z" fill="#b92c1b"/>` +
    `<path d="M0 -15.4C2.6 -14.6 3.7 -11.4 3.8 -8.4L0 -7.2L-3.8 -8.4C-3.7 -11.4 -2.6 -14.6 0 -15.4Z" fill="#18202a"/><path d="M0 -15.4V-7.4" stroke="#f6f6f2" stroke-width=".7"/><path d="M-4.6 -4H4.6V-1.6H-4.6Z" fill="#f6f6f2"/><path d="M-2.4 -3H2.4V6H-2.4Z" fill="#a82a1b"/>${palas}<circle r="1.9" fill="#16222b"/>`;
  const barco = `<path d="M0 -21C4 -16 6.4 -9 6.4 -2V17H-6.4V-2C-6.4 -9 -4 -16 0 -21Z" fill="#f0641e"/><path d="M0 -17C2.8 -13 4.4 -8 4.4 -3V14.6H-4.4V-3C-4.4 -8 -2.8 -13 0 -17Z" fill="#fa8a4c"/><path d="M-4 -6H4L4.4 6H-4.4Z" fill="#f6f6f2"/><path d="M-3.6 -5.4H3.6L3.8 -2.6H-3.8Z" fill="#18202a"/><circle cy="2" r="1.4" fill="#78828a"/>`;
  return `<svg width="64" height="64" viewBox="-34 -34 68 68"><g transform="rotate(${+rumbo})">${aerea ? heli : barco}</g></svg>`;
}
