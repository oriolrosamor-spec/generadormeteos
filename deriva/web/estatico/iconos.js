"use strict";
/* Un perfil por tipo de unidad, para el mapa, con las formas de las de Salvamento Marítimo: AW139, CN-235, salvamar de 21 m, guardamar de 32 m
   y remolcador de 40 m. Proa a la derecha. En el naranja de GARBÍ, sin marco. */
const PERFILES = {
  helicoptero: `<path d="M59.500 18.500C59.500 15.400 54 12.600 49 11.600L44 10.800C42 8.400 38 7.600 33 7.600C29 7.600 26 8.700 24.500 10.400L9 12.400L4.600 4.400H1.600L4 13.500L3.600 15.200L22 18.800C25 22 28.500 23.600 33 23.600H50C55.800 23.600 59.500 21.600 59.500 18.500Z"/><path d="M6.500 15.500H14V17H6.500Z"/>
    <path d="M48.700 13.300L52.500 14.500C54.600 15.400 56 16.400 56.500 17.600H48.700ZM41.200 13.300H46.800V17.600H41.200ZM34 13.300H39.400V17.600H34ZM28.600 13.500H32.200V17.400H28.600Z" fill="var(--hueco-icono)"/>
    <path d="M36 7.800V4.200M9 4.600Q36 2 63 4.600M30 23.400V25M51.500 23.400V25" fill="none" stroke="currentColor" stroke-width="1.700" stroke-linecap="round"/><circle cx="3.400" cy="5" r="3.900" fill="none" stroke="currentColor" stroke-width="1"/><circle cx="30" cy="26.300" r="2"/><circle cx="51.500" cy="26.300" r="1.700"/>`,
  avion: `<path d="M62.500 17.600C62 14.800 59 13.200 55.500 12.500L50.500 10.300H31L15 11L8.500 1H2.800L5.600 11.400L3 12.400L25 21.400C27 22.400 30 22.800 33 22.800H55C60 22.800 62.700 20.800 62.500 17.600Z"/><path d="M.8 10.800H11.500L13 12.800H.8Z"/>
    <path d="M52 12.400L55.200 13.700C56.800 14.300 58 15 58.600 15.900H52Z" fill="var(--hueco-icono)"/><path d="M46.500 15.600A.9.9 0 1 0 46.500 17.400A.9.9 0 1 0 46.500 15.600ZM27 15.600A.9.9 0 1 0 27 17.400A.9.9 0 1 0 27 15.600ZM22.500 15.100A.9.9 0 1 0 22.500 16.900A.9.9 0 1 0 22.500 15.100Z" fill="var(--hueco-icono)"/>
    <path d="M28.500 8.300H43.500L44.500 10.300H28.500Z"/><path d="M29.500 11.300H42.500C44.300 11.300 45 12.300 45 13.300S44.300 15.300 42.500 15.300H33Z" stroke="var(--hueco-icono)" stroke-width=".9"/><path d="M46 6.800V19.800" stroke="currentColor" stroke-width="1.400" stroke-linecap="round"/><path d="M29 22.500H39L37.500 25H30.500Z"/><circle cx="32" cy="26" r="1.700"/><circle cx="36.300" cy="26" r="1.700"/><circle cx="54" cy="25.600" r="1.500"/>`,
  salvamar: `<path d="M2 20.500H40C48 20.200 55 19 62.500 16.400C60.500 22.500 56 27.200 50 27.800H6C3.800 27.800 2.400 24.800 2 20.500Z"/><path d="M3.200 22.900H43C50 22.600 55 21.500 59.300 20" fill="none" stroke="var(--hueco-icono)" stroke-width="1"/>
    <path d="M17 19.700V13H21.800L23 9.200H37L42.600 15L45.500 19.700Z"/><path d="M24.900 10.800H29.600V14.200H24.100ZM31.100 10.800H36.300L39.600 14.200H31.100Z" fill="var(--hueco-icono)"/>
    <path d="M26.300 9.200L27.900 2H29.500L31.100 9.200Z"/><path d="M24.400 5H33M28.700 2V.6M4.200 20V16.400H15.400M9.800 20V16.400M47 18.400V15.600L56 14.300V17" fill="none" stroke="currentColor" stroke-width="1.100" stroke-linecap="round"/>`,
  guardamar: `<path d="M1.200 19H34L40 17.400C49 17 57 15.700 63.300 13.600C61.300 21 57 27.700 51 28.300H5.500C3 28.300 1.600 23.800 1.200 19Z"/><path d="M2.600 22H42C50 21.700 55.500 20.500 60 18.900" fill="none" stroke="var(--hueco-icono)" stroke-width="1"/>
    <path d="M12.500 18.500V14.200H20.500L22 8.600H38L42.800 13.300L47 16.700L40 17.200L34 18.500Z"/><path d="M24.300 10.100H37.300L40 12.900H23.500ZM16 15.500H38V16.500H16Z" fill="var(--hueco-icono)"/>
    <path d="M27.600 8.600L29.300 .8H31L32.900 8.600Z"/><path d="M25.600 4H35M27 6.300H33.700M8.500 19V12.400L2.600 10.200M49.500 16V12.800L58.500 11.300V14.300" fill="none" stroke="currentColor" stroke-width="1.200" stroke-linecap="round"/>`,
  remolcador: `<path d="M1.200 21.200H30L33 17H44L50 14.200C55 14.100 59.500 13.500 63 12.600C62 20 59 27 53 28.800H6C3 28.800 1.500 25.300 1.200 21.200Z"/><path d="M2.400 24H43C51 23.500 56.500 21.600 61 18.900" fill="none" stroke="var(--hueco-icono)" stroke-width="1.100"/>
    <path d="M31 16.600V11.600H35V7.300H37.200L38 4.300H49.200L51 8.300V13.800L44 16.600Z"/><path d="M39.200 5.700H48.300L49.300 7.900H38.700ZM37.200 10.600H49V11.800H37.200ZM34 13.600H46V14.700H34Z" fill="var(--hueco-icono)"/><path d="M25.200 20.700V12.200H29.200V20.700Z"/>
    <path d="M42.300 4.300V.6M39.600 2.300H45M12 21V13.800L20.500 10.400M3.500 20.800V17.800H9" fill="none" stroke="currentColor" stroke-width="1.300" stroke-linecap="round"/><circle cx="18.500" cy="18.800" r="2.200"/>`,
};
function iconoUnidad(tipo) {
  const e = nodo("span", null, "icono-unidad"); e.setAttribute("aria-hidden", "true");
  e.innerHTML = `<svg viewBox="0 0 64 30" fill="currentColor">${PERFILES[tipo] ?? PERFILES.salvamar}</svg>`;
  return e;
}
