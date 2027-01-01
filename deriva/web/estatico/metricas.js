"use strict";
/* Informe de métricas: fechas, apartados y el PDF. El cálculo va en otro proceso y se pregunta por dónde va. */
{
  const d = $("#metricas"), desde = $("#metricas-desde"), hasta = $("#metricas-hasta"), hacer = $("#metricas-hacer"), paso = $("#metricas-paso"), fallo = $("#metricas-error");
  const LENTO = { deriva: "Añade varios minutos" };
  let listo = false, haciendo = false;
  const decir = (p, t) => { p.textContent = t || ""; p.hidden = !t; };
  const elegidos = () => [...d.querySelectorAll("#metricas-apartados input:checked")].map(i => i.value);
  const poner = si => { haciendo = si; hacer.textContent = si ? "Cancelar" : "Crear informe"; for (const i of d.querySelectorAll("input")) i.disabled = si; };
  async function pedir(metodo, cuerpo) {
    const r = await fetch("api/metricas", { method: metodo, headers: { "Content-Type": "application/json" }, body: cuerpo && JSON.stringify(cuerpo) }), x = await r.json();
    if (!r.ok) throw Error(x.error);
    return x;
  }
  async function seguir() {
    let x;
    try { x = await pedir("GET"); } catch { return setTimeout(seguir, 3000); }
    if (!haciendo) return;
    if (x.estado === "haciendo") { decir(paso, x.paso); return setTimeout(seguir, 1000); }
    poner(false); decir(paso);
    if (x.estado === "fallo") return decir(fallo, x.error);
    if (x.estado !== "hecho") return;
    const a = nodo("a"); a.href = "api/metricas/pdf"; a.download = ""; a.click();
    decir(paso, "Informe descargado." + (x.faltan.length ? ` Sin datos suficientes para: ${x.faltan.join(", ")}.` : ""));
  }
  async function preparar() {
    if (listo) return;
    let x;
    try { x = await pedir("GET"); } catch { return decir(fallo, "GARBÍ no responde."); }
    listo = true; decir(fallo);
    const no = ajustes.leer("garbi-metricas", ["deriva"]);
    for (const [k, t] of Object.entries(x.apartados)) {
      const l = nodo("label", null, "capa"), i = nodo("input"), s = nodo("span", t); i.type = "checkbox"; i.value = k; i.checked = !no.includes(k);
      i.onchange = () => ajustes.guardar("garbi-metricas", Object.keys(x.apartados).filter(q => !elegidos().includes(q)));
      if (LENTO[k]) s.append(nodo("small", LENTO[k]));
      l.append(i, s); $("#metricas-apartados").append(l);
    }
    desde.value = x.desde; hasta.value = hasta.max = desde.max = x.hasta;
    if (x.estado === "haciendo") { poner(true); seguir(); }
  }
  d.addEventListener("toggle", () => { if (d.open) preparar(); });
  hacer.onclick = async () => {
    decir(fallo);
    if (haciendo) { poner(false); decir(paso); return pedir("DELETE").catch(() => {}); }
    if (!desde.value || !hasta.value) return decir(fallo, "Faltan las fechas.");
    try { await pedir("PUT", { desde: desde.value, hasta: hasta.value, apartados: elegidos() }); } catch (e) { return decir(fallo, e.message); }
    poner(true); decir(paso, "Preparando"); seguir();
  };
}
