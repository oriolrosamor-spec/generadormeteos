"use strict";
/* Un perfil por tipo de unidad, para el mapa, sacado de las de Salvamento Marítimo: AW139, CN-235, el Cuco y el CN-235 del 801, salvamar de 21 m, guardamar de 32 m y remolcador
   de 40 m; y las lanchas de 8 m que lleva Cruz Roja. Proa a la derecha. Sin marco: naranja de GARBÍ los barcos; blancos con franjas, los medios aéreos. */
const NEGRO = "#1b222b", BORDE = `stroke="#4b565f" stroke-width=".9" stroke-linejoin="round"`;
const LIBREAS = { sasemar: { cuerpo: "#fff", franja: "#ee6a1f" }, guardia: { cuerpo: "#fff", franja: "#1b5a3c", perfil: "ec135" }, aire: { cuerpo: "#a3abae", franja: "#f4c31d", perfil: "sar801" } };
/** De quién es, por el nombre: la Guardia Civil y el Ejército del Aire no van de naranja, y el Cuco es un EC135. */
const libreaDe = u => LIBREAS[/guardia civil|\bcuco\b/i.test(u.nombre) ? "guardia" : /\b80[123]\b|escuadr[oó]n|ej[eé]rcito/i.test(u.nombre) ? "aire" : "sasemar"];
const perfilDe = u => { const p = libreaDe(u).perfil; return p === "ec135" && u.tipo === "helicoptero" || p === "sar801" && u.tipo === "avion" ? p : u.tipo; };
/** Casco con las franjas de la amura, la defensa y el indicativo del costado: LS, GS o BS. */
const casco = (d, franjas, cinta, letras, x, y) => `<path d="${d}"/><path d="${franjas}" fill="#fff"/><path d="${cinta}" fill="none" stroke="${NEGRO}" stroke-width="1.7" stroke-linecap="round"/><text x="${x}" y="${y}" font-family="Arial, Helvetica, sans-serif" font-weight="700" font-size="6.800" letter-spacing=".4" fill="#fff">${letras}</text>`;
const PERFILES = {
  helicoptero: c => `<path d="M30 23V25.300M51 23V25.300" stroke="${NEGRO}" stroke-width="1.500"/><circle cx="30" cy="26.300" r="1.900" fill="${NEGRO}"/><circle cx="51" cy="26.300" r="1.600" fill="${NEGRO}"/>
    <path d="M61 18.800C61 16.400 55.500 13 50.500 11.700L45 10.600C42.500 8 38 7.200 33 7.200C29 7.200 26 8.500 24.500 10.400L9.500 12.300L4.800 3.600H1.800L4 13.400L3.400 15.400L21.500 19.600C25 22.600 28.500 23.800 33 23.800H50C56 23.800 61 21.800 61 18.800Z" fill="${c.cuerpo}" ${BORDE}/>
    <path d="M47.600 11.300L42.900 9.100L33.600 23.600H40.300ZM40.700 8.100L38.300 7.600L28.600 23H31.400ZM17.600 11.500L13.600 12L11 17L15 17.900ZM12 12.300L10.700 12.400L8.500 16.400L9.700 16.700Z" fill="${c.franja}"/>
    <path d="M50 12.600L53.600 13.800C56 14.900 57.600 16 58.600 17.400H50ZM42.800 13.100H48.300V17.600H42.800ZM35 13.100H41V17.600H35ZM28.800 13.300H33.300V17.600H28.800ZM22.500 10.700L26.300 9V12.200H22.300Z" fill="${NEGRO}"/>
    <path d="M36 7.400V4.200M9 4.400Q36 1.800 63 4.400" fill="none" stroke="${NEGRO}" stroke-width="1.600" stroke-linecap="round"/><path d="M3.400 4.600V-.6M3.400 4.600L8 6.600M3.400 4.600L-1 7.200" stroke="${NEGRO}" stroke-width="1"/>`,
  ec135: c => `<path d="M22 27.400H53.500C56 27.400 57.500 26.600 58.500 25M30.500 23L28.500 27M47 23L49 27" fill="none" stroke="${NEGRO}" stroke-width="1.500" stroke-linecap="round"/>
    <path d="M59.500 18.500C59.500 15.500 56 11 51.500 8.800C48 7.400 43 7 38 7H31C28 7.600 26 9.400 24.500 11.600L11.300 12.600L8.300 1.200H3L4 11.300C2 13.300 1.900 17.300 4.200 19.500C7 21 10.500 19.500 11.300 16.700L22.500 16.200C25 20.800 28 23.500 32.500 23.700H49C55.500 23.700 59.500 22 59.500 18.500Z" fill="${c.cuerpo}" ${BORDE}/>
    <path d="M29.800 7.500L31.500 4.700H39.500L42 7ZM31 7C28 7.600 26 9.400 24.500 11.600L11.300 12.600L11.700 14.100L24.300 13.800C26.500 18.300 30 21 35 21.300H50L59.300 20C57.700 22.700 54 23.700 49 23.700H32.500C28 23.500 25 20.800 22.500 16.200L21.500 14L27.500 9.800ZM3 1.200H8.300L8.700 2.700H3.150ZM4.200 19.500C6 20.600 9 20.300 10.400 18.600L8.300 24.500H5Z" fill="${c.franja}"/>
    <path d="M3.300 4H9.050L9.300 5H3.400ZM3.600 7H9.850L10.100 8H3.700Z" fill="#c8102e"/><path d="M3.400 5H9.300L9.850 7H3.600Z" fill="#f4c31d"/><circle cx="6.800" cy="15.500" r="3" fill="#d5dbde" stroke="#4b565f" stroke-width=".8"/>
    <path d="M47.500 9.500L51.500 10.300C55 12 57.700 14.800 58.500 17.500L56.500 18.600H51L47.500 15.500ZM40 10H46V16.800H41.500ZM33.300 10.200H38.600V16.800H33.300ZM28.300 11.600L31.600 10.700V15H28.800Z" fill="${NEGRO}"/>
    <path d="M36 4.700V2.800M12 3.800Q36 .8 61 4" fill="none" stroke="${NEGRO}" stroke-width="1.500" stroke-linecap="round"/>`,
  avion: c => `<path d="M62.500 17.600C62 14.800 59 13.200 55.500 12.500L50.500 10.300H31L15 11L8.500 1H2.800L5.600 11.400L3 12.400L25 21.400C27 22.400 30 22.800 33 22.800H55C60 22.800 62.700 20.800 62.500 17.600Z" fill="${c.cuerpo}" ${BORDE}/>
    <path d="M28.500 10.400L24.500 10.600L18.500 18.700L23 20.600ZM22.800 10.700L21.300 10.800L15.600 17.500L17 18.100ZM9.500 2.600L8.400 1.300H3.400L4.500 5.300H11.300ZM12.400 7L11.900 6.300H4.800L5.200 7.700H12.900Z" fill="${c.franja}"/>
    <path d="M.8 10.700H11.800L13.300 12.900H.8Z" fill="${c.cuerpo}" ${BORDE}/><path d="M52 12.400L55.200 13.700C56.800 14.300 58 15 58.600 15.900H52Z" fill="${NEGRO}"/><path d="M48.500 15.200h1.700v2h-1.700ZM30 16.200h1.700v2H30ZM25.500 15.700h1.700v2h-1.700Z" fill="${NEGRO}"/>
    <path d="M28.500 8.100H43.500L44.500 10.300H28.500Z" fill="${c.cuerpo}" ${BORDE}/><path d="M30.500 10.800H42.500C44.300 10.800 45.300 11.900 45.300 13.100S44.300 15.300 42.500 15.300H33.500Z" fill="${c.cuerpo}" ${BORDE}/><path d="M46.300 6.300V19.900" stroke="${NEGRO}" stroke-width="1.400" stroke-linecap="round"/>
    <path d="M29 22.600H39L37.500 25H30.500Z" fill="${c.cuerpo}" ${BORDE}/><g fill="${NEGRO}"><circle cx="32" cy="26" r="1.700"/><circle cx="36.300" cy="26" r="1.700"/><circle cx="54" cy="24.800" r="1.500"/></g>`,
  sar801: c => `<path d="M62.500 17.600C62 14.800 59 13.200 55.500 12.500L50.500 10.300H31L15 11L8.500 1H2.800L5.600 11.400L3 12.400L25 21.400C27 22.400 30 22.800 33 22.800H55C60 22.800 62.700 20.800 62.500 17.600Z" fill="${c.cuerpo}" ${BORDE}/>
    <path d="M25.500 10.500L20.500 10.700L14.300 16.900L19 18.900Z" fill="${NEGRO}"/><path d="M24.600 10.600L21.400 10.700L15.200 17.300L18.200 18.500Z" fill="${c.franja}"/><path d="M4.100 4.300H10.700L11.300 5.400H4.400ZM5 7.900H12.700L13.200 9H5.300Z" fill="#c8102e"/><path d="M4.400 5.400H11.300L12.700 7.900H5Z" fill="#f4c31d"/>
    <path d="M.8 10.700H11.800L13.300 12.900H.8Z" fill="${c.cuerpo}" ${BORDE}/><path d="M52 12.400L55.200 13.700C56.800 14.300 58 15 58.600 15.900H52Z" fill="${NEGRO}"/><path d="M48.500 15.200h1.700v2h-1.700ZM30 16.200h1.700v2H30ZM25.500 15.700h1.700v2h-1.700Z" fill="${NEGRO}"/>
    <path d="M28.500 8.100H43.500L44.500 10.300H28.500Z" fill="${c.cuerpo}" ${BORDE}/><path d="M34.500 8.100H38.500L39 10.300H34.500Z" fill="${c.franja}"/><path d="M30.500 10.800H42.500C44.300 10.800 45.300 11.900 45.300 13.100S44.300 15.300 42.500 15.300H33.500Z" fill="${c.cuerpo}" ${BORDE}/><path d="M46.300 6.300V19.900" stroke="${NEGRO}" stroke-width="1.400" stroke-linecap="round"/>
    <path d="M29 22.600H39L37.500 25H30.500Z" fill="${c.cuerpo}" ${BORDE}/><g fill="${NEGRO}"><circle cx="32" cy="26" r="1.700"/><circle cx="36.300" cy="26" r="1.700"/><circle cx="54" cy="24.800" r="1.500"/></g><text x="47.700" y="21.400" font-family="Arial, sans-serif" font-weight="700" font-size="5" fill="${c.franja}" stroke="${NEGRO}" stroke-width=".25">SAR</text>`,
  salvamar: () => casco("M1.500 20.500H38C47 20 55 18.700 63 16.700C60.500 22.500 56.500 27.300 51 28H5C3 28 1.800 24.800 1.500 20.500Z", "M55.500 20.700L58.800 19.700L53.300 27.300L49.500 28ZM53.700 21L54.700 20.800L48.200 28H47Z", "M1.700 20.700H38C47 20.300 55 18.900 62.500 16.900", "LS", 19, 27.2) +
    `<path d="M20 19.700V11.600L21.500 8.600H33L38.600 13.600L49 16.300L50.500 18.300L40 19.600Z"/><path d="M23.400 10.100H26.200V13.400H23.400ZM27.300 10.100H30.100V13.400H27.300ZM31.200 10.100H32.500L36.500 13.700H31.200ZM40 16.300H42.500V17.300H40Z" fill="${NEGRO}"/>
    <path d="M22 8.600L24.700 8.300L23.700 -1M23.600 2.500L30.500 8.300M21.500 2.300H26M21.800 4.600H25.700M3 19.700V16.300H18.500M8 19.600V16.300M13.300 19.600V16.300M52 17.600V14.800L60.500 13.300V16.300" fill="none" stroke="currentColor" stroke-width="1" stroke-linecap="round"/><path d="M29.500 8.300V4.300" stroke="${NEGRO}" stroke-width=".7"/>`,
  guardamar: () => casco("M1.200 19.500H34L42 17.600C50 17 57 15.700 63.300 13.600C61.300 21 57 27.700 51 28.300H5.500C3 28.300 1.600 23.800 1.200 19.500Z", "M55 18.600L58.700 17.400L52.800 27.400L48.500 28.300ZM53 19L54 18.700L47 28.300H45.700Z", "M1.400 19.700H35C47 19.300 56 17.200 62.700 14.400", "GS", 20, 27.2) +
    `<path d="M12.500 18.600V14.200H20.500L22 8.600H38L42.800 13.300L49 16.200L42 17.400L34 18.600Z"/><path d="M24.300 10.100H37.300L40 12.900H23.500ZM16 15.500H21V16.600H16ZM23.500 15.500H28.500V16.600H23.500ZM31 15.500H36V16.600H31Z" fill="${NEGRO}"/>
    <path d="M27.600 8.600L29.300 .8H31L32.900 8.600Z"/><path d="M25.600 4H35M27 6.300H33.700M8.500 19V12.400L2.600 10.200M49.500 16V12.800L58.500 11.300V14.300" fill="none" stroke="currentColor" stroke-width="1.100" stroke-linecap="round"/>`,
  remolcador: () => casco("M1 22.300H21L24 20H36L50 15.800C55 15.500 59.500 14.900 63 14C62 20.500 59.500 27 54.500 28.800H5C2.500 28.800 1.300 26 1 22.300Z", "M52.700 19.700L56.500 18.700L50.500 28.600H45.500ZM50.700 20.200L51.700 20L43.800 28.600H42.500Z", "M1.200 22.500H21.500L24.500 20.600H37C48 19.300 56 17.600 62.300 15.500", "BS", 23, 28) +
    `<path d="M27.500 19.700V14.200H33V7.500H35.600V4.600H38.500V7.300H47.500L49 10.300V12.200H51V15.300L37 19.700Z"/><path d="M39.500 8.400H46.700L47.800 10.800H39.500ZM34.500 9.500H37.500V12H34.500ZM29.500 15.600H32V16.800H29.500ZM34 15.600H36.500V16.800H34Z" fill="${NEGRO}"/>
    <path d="M37 5V-3.500M34.800 -.8H39.300M35.500 1.700H42" fill="none" stroke="${NEGRO}" stroke-width="1.100" stroke-linecap="round"/><path d="M19 21V15.300L23 11.300L25.500 16" fill="none" stroke="${NEGRO}" stroke-width="1.400" stroke-linejoin="round"/><path d="M2.500 21.800V18.700H17.500M7.500 21.800V18.700M12.500 21.800V18.700" fill="none" stroke="currentColor" stroke-width="1.100"/>`,
  lancha: () => `<path d="M6 20.500H46C51 20.300 55 18.700 58.500 16.500C57.500 22 53 26.500 47 27H10C7.500 27 6.300 24 6 20.500Z" fill="#fff" ${BORDE}/><path d="M6.500 18.300H45C50.500 18.100 55 16.400 59 14.200C60 17.500 54 21.700 46 22H7C4.500 22 4.300 18.500 6.500 18.300Z"/>
    <path d="M24 18.300V11.300H32.500L37 18.300Z" fill="#fff" ${BORDE}/><path d="M30.500 11.300L32.500 7.500L37.500 14L36 15.500Z" fill="${NEGRO}"/><path d="M11.500 18V7.300H17V18M9.800 7.300H19M14.300 7.300V2.500" fill="none" stroke="#7a868e" stroke-width="1.400"/><path d="M2.500 15H7.500V20L5.500 26.500H3.800L4.300 20H2.500Z" fill="${NEGRO}"/>`,
};
function iconoUnidad(u) {
  const e = nodo("span", null, "icono-unidad"); e.setAttribute("aria-hidden", "true");
  e.innerHTML = `<svg viewBox="0 0 64 30" fill="currentColor">${(PERFILES[perfilDe(u)] ?? PERFILES.salvamar)(libreaDe(u))}</svg>`;
  return e;
}
/* De lejos, planos y de un solo color: casco, helicóptero o avión. */
const LEJOS_ICONO = 9;
const PLANOS = {
  barco: '<path d="M1 7.500H15L12.800 11H3.500ZM5 3.500H8.500L10.500 6.700H5Z"/>',
  helicoptero: '<path d="M6.500 4.500H10C12.500 4.500 14 6.300 14 8.300H7.500L5.500 6.800 1.500 6.300 .8 4H2L3 5.200 6 5.400Z"/><path d="M3.500 2.600H14M8.800 2.600V4.500M6.500 10H13" fill="none" stroke="currentColor" stroke-width="1.100"/>',
  avion: '<path d="M15 6C15 5.400 14 5.200 13 5.200H9.700L6.800 .8H5.400L6.800 5.200H3.300L2 3.700H1L1.700 6 1 8.300H2L3.300 6.800H6.800L5.400 11.200H6.800L9.700 6.800H13C14 6.800 15 6.600 15 6Z"/>' };
const COLOR_PLANO = { guardia: "#1b5a3c", aire: "#4b565f" };
const claseDe = u => u.tipo === "helicoptero" || u.tipo === "avion" ? u.tipo : "barco", duenoDe = u => libreaDe(u) === LIBREAS.guardia ? "guardia" : libreaDe(u) === LIBREAS.aire ? "aire" : "sasemar";
const planoDe = u => `${claseDe(u)} ${duenoDe(u)}`;
function iconoPlano(u, cuantas = 1) {
  const e = nodo("span", null, "icono-plano"); e.setAttribute("aria-hidden", "true"); e.style.color = COLOR_PLANO[duenoDe(u)] ?? "#dd6412";
  e.innerHTML = `<svg viewBox="0 0 16 12" fill="currentColor">${PLANOS[claseDe(u)]}</svg>`; if (cuantas > 1) e.append(nodo("b", cuantas));
  return e;
}
