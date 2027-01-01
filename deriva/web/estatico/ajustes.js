"use strict";
/* Ajustes que se recuerdan de una sesión a otra. Mandan los del fichero del ordenador; el navegador guarda copia por si el fichero falla. Carga el primero. */
const ajustes = (() => {
  let hay = {};
  try { const x = new XMLHttpRequest(); x.open("GET", "api/ajustes", false); x.send(); if (x.status === 200) hay = JSON.parse(x.responseText); } catch { /* vale la copia del navegador */ }
  const turnos = {}, enviar = (clave, valor) => fetch("api/ajustes", { method: "PUT", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ clave, valor }), keepalive: true }).catch(() => {});
  const copia = (clave, valor) => { try { valor == null ? localStorage.removeItem(clave) : localStorage.setItem(clave, JSON.stringify(valor)); } catch { /* sin almacén en el navegador */ } };
  // Lo que ya tenía el navegador de versiones anteriores pasa al fichero la primera vez.
  for (const clave of ["garbi-capas", "garbi-vista", "deriva-menu", "deriva-fuentes", "deriva-unidades", "deriva-unidades-vistas", "deriva-accion", "garbi-metricas", "garbi-respuesta"]) {
    if (clave in hay) copia(clave, hay[clave]);
    else try { const v = JSON.parse(localStorage.getItem(clave)); if (v != null) { hay[clave] = v; enviar(clave, v); } } catch { /* estropeado: los de fábrica */ }
  }
  const pendientes = {}, soltar = clave => { clearTimeout(turnos[clave]); if (clave in pendientes) { enviar(clave, pendientes[clave]); delete pendientes[clave]; } };
  addEventListener("pagehide", () => Object.keys(pendientes).forEach(soltar));
  return {
    leer: (clave, otro = null) => hay[clave] ?? otro,
    guardar(clave, valor) { hay[clave] = pendientes[clave] = JSON.parse(JSON.stringify(valor ?? null)); copia(clave, valor); clearTimeout(turnos[clave]); turnos[clave] = setTimeout(() => soltar(clave), 300); },
    async todo() { const c = Object.keys(pendientes); await Promise.all(c.map(k => { const v = pendientes[k]; clearTimeout(turnos[k]); delete pendientes[k]; return enviar(k, v); })); },
  };
})();
