"use strict";
/* Un dibujo por tipo de unidad, para el mapa. Proa a la derecha; el avión, desde arriba. En el naranja de GARBÍ, sin marco. */
const PERFILES = {
  helicoptero: `<path d="M3 4.2h24M15 4.2v3" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round"/><path d="M11.5 7h8c4.3 0 7.5 3.3 7.5 6.4 0 1.7-1.5 2.6-3.5 2.6H15c-2.2 0-3.6-1.4-4.5-3.4L2.5 10.5 1.2 6.5h2.3l1.7 2.3 5.3.4z"/><path d="M20.5 8.7v3.8h5c-.6-1.9-2.4-3.6-5-3.8z" fill="var(--hueco-icono)"/><path d="M12 19h13M15 16v3M22 16v3" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round"/>`,
  avion: `<path d="M3 9.2h8.2L9.5.8h3.2l5.8 8.400h7.5c2.5 0 4.5.5 4.5 1.3s-2 1.3-4.5 1.3h-7.5l-5.8 8.400H9.5l1.7-8.400H5.5L3.3 14.8H1.5l1-4.3-1-4.3h1.8L5.5 9.2z"/>`,
  salvamar: `<path d="M1.5 13.5h20l9-1.5c-1.5 3.8-4 6.5-7.5 6.5H4c-1.5 0-2.5-2-2.5-5z"/><path d="M8 12.5V8h8.5l4 4.5z"/><path d="M10 9.5h2.5v2H10zM14 9.5h1.9l1.8 2H14z" fill="var(--hueco-icono)"/><path d="M10.5 8V3.5M8.3 5h4.4" fill="none" stroke="currentColor" stroke-width="1.4" stroke-linecap="round"/>`,
  guardamar: `<path d="M.8 13.8h22l8.4-2.3c-1.2 4-3.2 7-6.2 7H3c-1.3 0-2.2-1.8-2.2-4.7z"/><path d="M6 13V9.8h4V6.5h8l1.5 3.3h2.5L23.5 13z"/><path d="M11.5 7.9h5.6l.6 1.4h-6.2zM7.5 11h13v1h-13z" fill="var(--hueco-icono)"/><path d="M13.5 6.5V1.5M11 3.3h5M12 5h3" fill="none" stroke="currentColor" stroke-width="1.3" stroke-linecap="round"/>`,
  remolcador: `<path d="M.8 14.5h15l2-2.5h13.4c-.6 3.7-2 7-4.2 7H4c-2 0-3.2-1.7-3.2-4.5z"/><path d="M17.5 11.5v-7h7.5l1.5 3.5v3.5z"/><path d="M19 5.8h5.2l.7 1.7H19zM19 9h6v1h-6z" fill="var(--hueco-icono)"/><path d="M13.5 13.7V7.5h2.7v5z"/><path d="M21 4.5V1.3M4.5 14V9.5M4.5 9.8l5 3.7" fill="none" stroke="currentColor" stroke-width="1.3" stroke-linecap="round"/>`,
};
function iconoUnidad(tipo) {
  const e = nodo("span", null, "icono-unidad"); e.setAttribute("aria-hidden", "true");
  e.innerHTML = `<svg viewBox="0 0 32 21" fill="currentColor">${PERFILES[tipo] ?? PERFILES.salvamar}</svg>`;
  return e;
}
