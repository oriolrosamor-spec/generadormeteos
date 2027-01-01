"""El informe de métricas desde la pantalla. Se hace en otro proceso, porque tarda minutos, y uno cada vez. Solo datos públicos: ningún caso."""
import os
import signal
import subprocess
import sys
import tempfile
import threading
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

from fastapi import APIRouter
from fastapi.responses import FileResponse, JSONResponse
from pydantic import BaseModel

ruta = APIRouter()
RAIZ = Path(__file__).resolve().parents[2]
MINIMO, MAXIMO = 21, 120  # como en metricas/periodo.py, que no se puede importar sin un período
APARTADOS = {"aprendizaje": "Curva de aprendizaje", "diaria": "Precisión diaria", "corriente": "Corriente: comparación de modelos", "viento": "Viento: comparación de modelos",
             "direccion": "Dirección e intensidad", "horizonte": "Horizonte de previsión", "rumbo": "Error de rumbo e intensidad", "abanico": "Abanico de previsiones",
             "deriva": "Error de deriva por modelo"}
_cerrojo = threading.Lock()
_ahora = {"estado": "nada"}  # nada, haciendo, hecho o fallo
_proceso = None


class Pedido(BaseModel):
    desde: date
    hasta: date
    apartados: list[str]


def _ayer():
    return datetime.now(timezone.utc).date() - timedelta(days=1)


def parar():
    """Con sus ayudantes: las derivas se reparten entre varios procesos."""
    p = _proceso
    if p is None or p.poll() is not None:
        return
    if os.name == "nt":
        subprocess.run(["taskkill", "/F", "/T", "/PID", str(p.pid)], capture_output=True)
    else:
        os.killpg(p.pid, signal.SIGTERM)


def _seguir(p, turno, registro):
    """Lee por dónde va y apunta cómo acaba."""
    faltan, error = [], None
    for linea in p.stdout:
        que, _, texto = linea.strip().partition(" ")
        if que == "PASO":
            turno["paso"] = texto
        elif que == "FALTA":
            faltan.append(texto)
        elif que == "ERROR":
            error = texto
    codigo = p.wait()
    registro.close()
    if turno["estado"] == "haciendo":  # si no, lo han cancelado
        if codigo == 0:
            turno.update(estado="hecho", faltan=faltan)
        else:
            turno.update(estado="fallo", error=error or f"No se ha podido hacer el informe. El detalle está en {registro.name}")


@ruta.get("/api/metricas")
def como_va():
    hasta = _ayer()
    return {**{k: v for k, v in _ahora.items() if k != "pdf"}, "apartados": APARTADOS, "minimo": MINIMO, "maximo": MAXIMO, "hasta": hasta, "desde": hasta - timedelta(days=89)}


@ruta.put("/api/metricas")
def empezar(p: Pedido):
    global _ahora, _proceso
    dias = (p.hasta - p.desde).days + 1
    if p.hasta > _ayer():
        raise ValueError("La fecha final tiene que ser ayer o anterior.")
    if not MINIMO <= dias <= MAXIMO:
        raise ValueError(f"El período tiene que ser de {MINIMO} a {MAXIMO} días. Ahora son {dias}.")
    if not p.apartados or not set(p.apartados) <= set(APARTADOS):
        raise ValueError("Hay que elegir al menos un apartado.")
    with _cerrojo:
        if _ahora["estado"] == "haciendo":
            raise ValueError("Ya se está haciendo un informe.")
        casa = Path(tempfile.mkdtemp(prefix="garbi-metricas-"))
        pdf, registro = casa / f"GARBI_metricas_{p.desde:%Y%m%d}_{p.hasta:%Y%m%d}.pdf", open(casa / "registro.txt", "w", encoding="utf-8")
        entorno = dict(os.environ, GARBI_DESDE=p.desde.isoformat(), GARBI_HASTA=p.hasta.isoformat(), PYTHONUTF8="1", MPLBACKEND="Agg")
        _proceso = subprocess.Popen([sys.executable, "-m", "deriva.metricas", str(pdf), *p.apartados], cwd=RAIZ, env=entorno, stdout=subprocess.PIPE, stderr=registro,
                                    text=True, encoding="utf-8", start_new_session=True)
        _ahora = {"estado": "haciendo", "paso": "Preparando", "pdf": pdf}
        threading.Thread(target=_seguir, args=(_proceso, _ahora, registro), daemon=True).start()
    return {"estado": "haciendo"}


@ruta.delete("/api/metricas")
def cancelar():
    with _cerrojo:
        if _ahora["estado"] == "haciendo":
            _ahora["estado"] = "nada"
            parar()
    return {"estado": _ahora["estado"]}


@ruta.get("/api/metricas/pdf")
def pdf():
    if _ahora["estado"] != "hecho":
        return JSONResponse({"error": "No hay ningún informe hecho."}, 404)
    return FileResponse(_ahora["pdf"], media_type="application/pdf", filename=_ahora["pdf"].name)
