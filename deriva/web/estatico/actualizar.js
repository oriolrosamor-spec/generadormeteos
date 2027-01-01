"use strict";
/* Actualizar el plan de acción: datos nuevos y unidades donde están. Se propone y se compara; hasta que alguien acepta, el plan no cambia. */
const HORA_MS = 36e5, capaPropuesta = L.layerGroup().addTo(mapa);
const ESTADOS = { base: "Sin salir", fuera: "Fuera de base", fin: "Ha terminado de buscar" };
const horaLocal = t => `${new Date(t).toLocaleString("es-ES", { timeZone: "Europe/Madrid", hour: "2-digit", minute: "2-digit" })} (${utc(t, { hour: "2-digit", minute: "2-digit" })} UTC)`;
const pct = v => `${cifra(v * 100, v < 0.1 ? 1 : 0)} %`;
/** Lo que se apunta en el plan tiene que ir también en lo que se guarda con el caso. */
function anotarPlan(k, v) { plan[k] = v; plan.crudo = JSON.stringify({ ...JSON.parse(plan.crudo), [k]: v }); guardado = false; }

function resumenVersion() {
  if (!(plan.version > 1)) return [];
  const s = nodo("section", null, "salida");
  s.append(nodo("h4", `Versión ${plan.version} · ${hora(plan.actualizado)} UTC`), plegable("cambios", [`Qué cambia respecto a la ${plan.version - 1}`], "mas", ...plan.cambios.map(t => nodo("p", t))));
  return [s];
}

/** En qué anda cada unidad a una hora: manda lo marcado en el registro de guardia; si no hay nada marcado, el horario previsto. */
function situacion(u, medio, t, mano = {}) {
  const s = plan.registro && diario.find(x => x.despliegue === plan.registro && x.unidad === u.nombre), r = s?.real ?? {}, ms = Date.parse;
  const marcado = Object.keys(r).length > 0, sale = r.salida ? ms(r.salida) : ms(u.salida), entra = r.entrada ? ms(r.entrada) : sale + u.t0 - ms(u.salida);
  const estado = mano.estado ?? (marcado ? (r.fin || r.regreso ? "fin" : r.salida ? "fuera" : "base") : t < sale ? "base" : t < u.t1 ? "fuera" : "fin");
  let deja = mano.deja ?? (r.fin ? ms(r.fin) : u.t1 > entra ? u.t1 : entra + u.t1 - u.t0);
  if (estado === "fin" && deja > t) deja = Math.max(t, entra + 6e4);
  const parte = estado === "base" ? 0 : mano.hecho ?? s?.hecho ?? (estado === "fin" ? 1 : Math.max(0, Math.min(1, (t - entra) / (deja - entra))));
  const aqui = dondeEn(u.traza, t - (entra - u.t0));
  return { estado, sale, entra, deja, hecho: parte, donde: mano.donde || aqui, restan_h: mano.restan_h ?? Math.max(0, medio.autonomia_h - Math.max(0, t - sale) / HORA_MS), marcado, apunte: s };
}
const enPalabras = x => x.estado === "base" ? "sin salir" : x.estado === "fin" ? `ha terminado, ${pct(x.hecho)} hecho` : x.hecho ? `buscando, ${pct(x.hecho)} hecho` : "de camino";

function botonActualizar() {
  const caja = nodo("div"), b = nodo("button", "Actualizar plan de acción"); b.type = "button"; b.id = "actualizar"; caja.append(b);
  b.onclick = () => {
    let filas;
    try { filas = plan.van.map(u => ({ u, medio: plan.medios?.find(m => m.nombre === u.nombre) ?? medio(flota.find(f => f.nombre === u.nombre) ?? (() => { throw Error(`${u.nombre} ya no está en la lista de unidades`); })()), mano: {} })); }
    catch (x) { return planError(x.message); }
    planError(); b.hidden = true; caja.append(panelActualizar(filas, () => { capaPropuesta.clearLayers(); caja.querySelector(".propuesta").remove(); b.hidden = false; }));
    caja.scrollIntoView({ block: "start" });
  };
  return caja;
}

function panelActualizar(filas, cerrar) {
  const s = nodo("section", null, "propuesta"), h = nodo("input"), l = nodo("label", "Situación a las (UTC)"), lista = nodo("div"), fallo = nodo("p", null, "fallo"), sale = nodo("div");
  const calcula = nodo("button", "Calcular propuesta", "principal"), deja = nodo("button", "Cancelar"), fila = nodo("div", null, "fila"), abiertas = new Set();
  const ahora = Date.now(), fin = Math.max(...plan.van.map(u => Date.parse(u.regreso)));
  // Con el caso en marcha, ahora mismo; si se repasa o se ensaya otro día, donde esté el reloj de la simulación.
  h.type = "datetime-local"; h.value = new Date(ahora > Date.parse(plan.aviso) && ahora < fin ? ahora : plan.t ?? plan.t0).toISOString().slice(0, 16);
  fallo.hidden = true; fallo.setAttribute("role", "alert"); calcula.type = deja.type = "button"; deja.onclick = cerrar;
  const t = () => Date.parse(h.value + "Z"), vacia = () => { sale.replaceChildren(); capaPropuesta.clearLayers(); fallo.hidden = true; fila.hidden = false; };
  const pintar = () => {
    vacia();
    lista.replaceChildren(...filas.map(f => {
      f.x = situacion(f.u, f.medio, t(), f.mano);
      const d = nodo("details", null, "pliegue mas"), c = nodo("summary"); c.append(nodo("b", f.u.nombre), `: ${enPalabras(f.x)}`); d.append(c);
      d.open = abiertas.has(f.u.nombre); d.ontoggle = () => { d.open ? abiertas.add(f.u.nombre) : abiertas.delete(f.u.nombre); };
      const campo = (texto, x) => { const e = nodo("label", texto); e.append(x); d.append(e); };
      const numero = (k, v, por, tope) => { const x = nodo("input"); x.inputMode = "decimal"; x.value = String(+(v * por).toFixed(1)).replace(".", ",");
        x.onchange = () => { const n = +x.value.trim().replace(",", "."); if (x.value.trim() && !(n >= 0 && n <= tope)) { fallo.textContent = `${f.u.nombre}: ese número no vale`; fallo.hidden = false; return; }
          f.mano[k] = x.value.trim() ? n / por : undefined; pintar(); }; return x; };
      const e = nodo("select"); e.append(...Object.entries(ESTADOS).map(([v, n]) => new Option(n, v, false, v === f.x.estado))); e.onchange = () => { f.mano = { estado: e.value }; pintar(); };
      campo("Estado", e);
      if (f.x.estado !== "base") campo("Parte de su zona ya cubierta, %", numero("hecho", f.x.hecho, 100, 100));
      if (f.x.estado === "fuera") {
        const p = nodo("input"); p.value = f.mano.donde ?? ""; p.placeholder = "la que tocaría según su traza"; p.onchange = () => { f.mano.donde = p.value.trim(); pintar(); }; campo("Dónde está ahora", p);
        campo("Autonomía que le queda, h", numero("restan_h", f.x.restan_h, 1, 500));
        const q = nodo("input"); q.type = "datetime-local"; q.value = new Date(f.x.deja).toISOString().slice(0, 16); q.onchange = () => { f.mano.deja = q.value ? Date.parse(q.value + "Z") : undefined; pintar(); }; campo("Deja de buscar (UTC)", q);
      }
      return d;
    }), nodo("p", filas.some(f => f.x.marcado) ? "Según lo marcado en el registro de guardia." : "Según el horario previsto. Si alguna va distinta, ábrela y corrígelo."));
  };
  h.onchange = pintar;
  calcula.onclick = async () => {
    const deCaso = numeroCaso, delPlan = plan, t0 = Date.now(); vacia(); calcula.disabled = true;
    const reloj = setInterval(() => { calcula.textContent = `Calculando… ${Math.round((Date.now() - t0) / 1000)} s`; }, 250);
    try {
      if (!h.value) throw Error("Falta la hora");
      const iso = v => new Date(v).toISOString(), cuando = t();
      const d = await pedir("actualizar", { caso: { ...(resultado.pedido ?? leerCaso()), experiencia }, ahora: iso(cuando), aviso: plan.aviso, zona: plan.zona.base ?? plan.zona.nombre, hechas: plan.hechas ?? [],
        ...(plan.ajustes ?? { visibilidad_mn: plan.visibilidad }),
        unidades: filas.map(({ u, medio: m, x }) => ({ ...m, entrada: null, estado: x.estado, sale: iso(x.sale), entra: iso(x.entra), deja: iso(x.deja), puntos: u.puntos, patron: u.patron ?? "PS", separacion: u.separacion, pod: u.pod, hecho: x.hecho, donde: x.donde, restan_h: x.restan_h })) });
      if (deCaso !== numeroCaso || plan !== delPlan || !s.isConnected) return;
      fila.hidden = true; sale.replaceChildren(...propuesta(d, filas, cuando, cerrar));
      sale.scrollIntoView({ block: "nearest" });
    } catch (x) { fallo.textContent = x.message; fallo.hidden = false; } finally { clearInterval(reloj); calcula.disabled = false; calcula.textContent = "Calcular propuesta"; }
  };
  l.append(h); fila.append(calcula, deja); s.append(nodo("h4", `Hacia la versión ${(plan.version ?? 1) + 1}`), l, lista, fallo, fila, sale);
  pintar();
  return s;
}

/** Millas y rumbo de un punto a otro. */
const separan = (a, b) => [Math.hypot(b[0] - a[0], (b[1] - a[1]) * Math.cos(a[0] * Math.PI / 180)) * 60, (hacia(a, b) * 180 / Math.PI + 360) % 360];

function loQueCambia(d, filas, cuando) {
  const nuevo = d.resultado, z = Date.parse(nuevo.horizontes[d.horizonte].instante), general = [], [a, b] = [nubeEn(z), nubeEn(z, nuevo)];
  const otras = ["Viento", "Corriente"].filter(n => nuevo.fuentes[n] !== resultado.fuentes[n]);
  general.push(...(otras.length ? otras.map(n => `${n} con datos nuevos: ${nuevo.fuentes[n]}`) : ["Viento y corriente: no hay pasada nueva de los modelos"]));
  if (a && b) { const [mn, r] = separan(a, b); general.push(mn >= 0.1 ? `El centro de la probabilidad, a las ${horaLocal(z)}, queda ${cifra(mn, 1)} mn al ${grados(r)} de donde se esperaba` : "El centro de la probabilidad no se mueve"); }
  if (plan.propia) general.push("La zona personalizada no se mantiene: la nueva es la que da más POS. Después se puede volver a personalizar");
  if (d.hecho > 0) general.push(`Ya se ha buscado sin éxito una POS del ${pct(d.hecho)}: la zona nueva lo descuenta`);
  for (const u of d.plan.unidades) {
    const f = filas.find(x => x.u.nombre === u.nombre); u.cambios = [];
    if (u.error) { general.push(`${u.nombre}, fuera de esta versión: ${u.error}`); continue; }
    const [mn, r] = separan(f.u.puntos[0], u.puntos[0]);
    if (u.en_curso) u.cambios.push(`A las ${horaLocal(cuando)} deja su zona${f.x.hecho ? `, con el ${pct(f.x.hecho)} hecho,` : ""} y va a la nueva`);
    u.cambios.push(`Entra a las ${horaLocal(u.entrada)}${u.en_curso ? "" : `; antes, a las ${horaLocal(f.u.entrada)}`}`);
    if (mn >= 0.1) u.cambios.push(`El punto de entrada queda ${cifra(mn, 1)} mn al ${grados(r)} del anterior`);
    u.cambios.push(`Tramos cada ${cifra(u.separacion, u.separacion < 0.1 ? 3 : 2)} mn; antes, cada ${cifra(f.u.separacion, f.u.separacion < 0.1 ? 3 : 2)}`);
    general.push(`${u.nombre}: entra a las ${horaLocal(u.entrada)}`);
  }
  return general;
}

function propuesta(d, filas, cuando, cerrar) {
  const cambios = loQueCambia(d, filas, cuando), van = d.plan.unidades.filter(u => !u.error), t = nodo("table", null, "versus"), cab = nodo("tr"), fila = nodo("tr"), botones = nodo("div", null, "fila");
  for (const [n, v] of [["POS si sigue igual", d.seguir], ["POS si se actualiza", d.nuevo]]) { cab.append(nodo("th", n)); fila.append(nodo("td", pct(v))); }
  t.append(cab, fila);
  const conviene = d.consejo === "actualizar" && van.length;
  const dice = !van.length ? "Ninguna unidad puede ir a la zona nueva: seguid con el plan." : conviene ? "Conviene actualizar." : d.consejo === "seguir" ? "Mejor seguir con el plan: cambiar ahora hace perder probabilidad." : "Casi da igual: puedes seguir con el plan.";
  capaPropuesta.clearLayers();
  for (const u of van) L.polygon(u.vertices, { color: "#0f4a96", weight: 2.5, dashArray: "3 6", fill: false }).bindTooltip(nodo("span", `${u.nombre}, propuesta`), { sticky: true }).addTo(capaPropuesta);
  if (van.length) mapa.fitBounds(L.latLngBounds([...van, ...plan.van].flatMap(u => u.vertices)), { padding: [40, 40], maxZoom: 13, animate: false });
  const si = nodo("button", `Aceptar la versión ${(plan.version ?? 1) + 1}`, conviene ? "principal" : ""), no = nodo("button", `Seguir con la ${plan.version ?? 1}`, conviene ? "" : "principal");
  si.type = no.type = "button"; no.onclick = cerrar; si.disabled = !van.length;
  si.onclick = async () => { si.disabled = true; try { await aceptar(d, filas, cuando, cambios); } catch (x) { planError(x.message); } };
  botones.append(...(conviene ? [si, no] : [no, si]));
  const costa = d.resultado.horizontes[d.horizonte].varadas;
  return [t, nodo("p", dice, conviene ? "ojo" : ""), ...(costa > 0.05 ? [nodo("p", `⚠ El ${pct(costa)} de la probabilidad está ya en la costa y la POS lo cuenta como si se viera desde el mar: es optimista. Buscad también por tierra.`, "ojo")] : []), botones, plegable("propuesta", ["Qué cambia"], "mas", ...cambios.map(x => nodo("p", x)),
    nodo("p", "La POS es la probabilidad de encontrarlo en lo que queda, contando la deriva durante la búsqueda. En el mapa, la zona propuesta en azul."),
    ...(plan.registro ? [nodo("p", "Al aceptar, el registro de guardia pasa a la versión nueva.")] : []))];
}

async function aceptar(d, filas, cuando, cambios) {
  const viejo = plan, frio = resultado.frio, pedido = resultado.pedido ?? leerCaso(), deCaso = numeroCaso, actualizado = new Date(cuando).toISOString();
  capaPropuesta.clearLayers(); quitarPlan();
  resultado = d.resultado; elegido = d.horizonte; resultado.pedido = pedido;
  // Lo buscado va con el resultado: aunque se vuelva a desplegar a mano, no se pierde.
  resultado.actualizado = { version: (viejo.version ?? 1) + 1, actualizado, hechas: d.hechas, cambios };
  mostrar(false); const zona = [...$("#plan-zona").options].find(o => o.text === d.zona.nombre); if (zona) $("#plan-zona").value = zona.value;
  // A quien ya estaba fuera se le cuenta desde ahora solo la autonomía que le queda.
  const medios = filas.filter(f => f.x.estado !== "fin").map(({ medio: m, x }) => x.estado === "fuera" ? { ...m, autonomia_h: x.restan_h } : m);
  plan = { ...d.plan, horizonte: elegido, zona: d.zona, visibilidad: viejo.visibilidad, aviso: viejo.aviso, medios, ajustes: viejo.ajustes ?? { visibilidad_mn: viejo.visibilidad }, ...resultado.actualizado, aceptada: actualizado };
  plan.crudo = JSON.stringify(plan); plan.van = plan.unidades.filter(u => !u.error); guardado = false;
  pintarPlan(); pedirFrio(frio?.a_mano ? frio.agua_c : null);
  $("#plan-resultado").scrollIntoView({ block: "start" });
  if (!viejo.registro) return;
  await frioListo; if (deCaso !== numeroCaso || plan?.actualizado !== actualizado) return;
  relevarRegistro(viejo.registro, filas, cuando); pintarPlan();
}

/** Quien no había empezado a buscar cambia de plan; quien buscaba cierra esa zona y abre otra, sin pasar por base. */
function relevarRegistro(antes, filas, cuando) {
  const iso = t => new Date(t).toISOString(), previos = diario.filter(s => s.despliegue === antes), nuevos = apuntesDelPlan(previos[0]?.caso ?? (accion.nombre || "Caso " + hora(resultado.caso.inicio)));
  for (const n of nuevos) {
    const x = filas.find(f => f.u.nombre === n.unidad).x, s = previos.find(p => p.unidad === n.unidad);
    if (x.estado === "fuera" && x.hecho && s) {
      if (!s.real.salida || !s.real.entrada) s.notas = [s.notas, "Horas de salida o entrada según el plan, sin marcar"].filter(Boolean).join(". ");
      s.real = { salida: s.real.salida ?? iso(x.sale), entrada: s.real.entrada ?? iso(x.entra), fin: iso(cuando), regreso: iso(cuando) };
      s.hecho = x.hecho; s.sigue = true; n.viene = true; n.real = { salida: iso(cuando) };
    } else if (s) {
      if (s.real.salida) n.real = { salida: s.real.salida };
      n.notas = s.notas; if (s.viene) n.viene = true; diario = diario.filter(y => y !== s);
    }
  }
  diario.push(...nuevos); cambioDiario();
}

/** Lo barrido en versiones anteriores sigue en verde, más claro, y se va con la deriva. */
function pintarHecho(t) {
  for (const h of plan.hechas ?? []) {
    const p = h.puntos, acum = [0], ms = Date.parse; for (let i = 1; i < p.length; i++) acum.push(acum[i - 1] + separan(p[i - 1], p[i])[0]);
    const [a, b] = [h.de * acum.at(-1), h.a * acum.at(-1)], cuando = c => ms(h.desde) + (ms(h.hasta) - ms(h.desde)) * (c - a) / (b - a), trozos = [];
    for (let i = 0; i < p.length - 1; i += 2) {
      const [x, y] = [Math.max(acum[i], a), Math.min(acum[i + 1], b)]; if (y <= x) continue;
      const en = c => { const f = (c - acum[i]) / (acum[i + 1] - acum[i]); return [mitad(p[i][0], p[i + 1][0], f), mitad(p[i][1], p[i + 1][1], f)]; }, r = hacia(p[i], p[i + 1]), w = h.ancho_mn / 2, q = Math.PI / 2;
      trozos.push([[llevar(desde(en(x), r - q, w), cuando(x), t), llevar(desde(en(y), r - q, w), cuando(y), t), llevar(desde(en(y), r + q, w), cuando(y), t), llevar(desde(en(x), r + q, w), cuando(x), t)]]);
    }
    if (trozos.length) L.polygon(trozos, { stroke: false, fillColor: "#1c8a4c", fillOpacity: 0.35, fillRule: "nonzero", interactive: false }).addTo(capaMovil);
  }
}
