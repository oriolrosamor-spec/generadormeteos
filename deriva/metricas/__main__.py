"""python -m deriva.metricas salida.pdf [apartado ...]: descarga lo que falte, calcula y escribe el informe."""
import sys

from .periodo import ESTE, paso


def main(salida, *apartados):
    from . import abanico, bajar, calculo
    bajar.todo()
    paso("Control de calidad y métricas")
    calculo.todo()
    abanico.todo()
    (ESTE / "modelos.pkl").unlink(missing_ok=True)
    if not apartados or "deriva" in apartados:
        from . import hycom, modelos
        try:
            hycom.todo()
            modelos.todo()
        except OSError as e:
            print("Sin error de deriva por modelo:", e, file=sys.stderr)
    paso("Componiendo el PDF")
    from . import informe
    for k in informe.hacer(salida, apartados):
        print("FALTA", informe.HOJAS[k][1], flush=True)


if __name__ == "__main__":
    try:
        main(*sys.argv[1:])
    except SystemExit as e:
        print("ERROR", e, flush=True)
        raise SystemExit(1) from e
