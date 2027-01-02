"""python -m deriva.empaquetar SALIDA.py  ->  GARBÍ entero en un solo fichero, para probarlo en otro ordenador con `python3 SALIDA.py`.

Lleva dentro las tablas de `deriva/privado` si están: ese fichero no se publica. Las versiones exactas de las librerías, en `entorno.txt`:
`uv pip compile deriva/requirements.txt --python-version 3.13`, más tzdata.
"""
import base64
import hashlib
import io
import sys
import zipfile
from pathlib import Path

AQUI = Path(__file__).parent
FUERA = {"__pycache__", "validacion"}

ARRANQUE = r'''#!/usr/bin/env python3
"""GARBI: deriva y busqueda SAR, en este ordenador.   python3 GARBI.py

La primera vez monta lo que necesita en la carpeta GARBI de tu usuario (unos minutos, con internet). Luego abre el navegador.
En un Mac deja GARBI en el Escritorio: a partir de ahi, doble clic.
Para salir, el boton Salir o Ctrl+C. Para quitarlo del todo, borra esa carpeta y el icono: no toca nada mas del ordenador.
Herramienta de apoyo y formacion, sin validar con casos reales. No sustituye a los procedimientos en vigor.
"""
import base64, glob, io, os, plistlib, shlex, shutil, socket, subprocess, sys, time, urllib.request, webbrowser, zipfile

VERSION = "@VERSION@"
CASA = os.environ.get("GARBI_CARPETA") or os.path.join(os.path.expanduser("~"), "GARBI")
WIN = os.name == "nt"
EN = lambda carpeta, que: os.path.join(CASA, carpeta, "Scripts" if WIN else "bin", que + (".exe" if WIN else ""))
ENTORNO = dict(os.environ, UV_PYTHON_INSTALL_DIR=os.path.join(CASA, "python"), UV_CACHE_DIR=os.path.join(CASA, "cache"),
               UV_PYTHON_PREFERENCE="only-managed", PYTHONUTF8="1", MPLBACKEND="Agg", PYTHONPATH="")
ENTORNO.pop("VIRTUAL_ENV", None)
if sys.platform == "darwin":
    ENTORNO["DYLD_FALLBACK_LIBRARY_PATH"] = os.path.join(CASA, "lib") + ":/usr/local/lib:/usr/lib"


def orden(*a):
    if subprocess.call(list(a), env=ENTORNO, cwd=CASA):
        sys.exit("\nNo se ha podido montar. Mira que haya internet y vuelve a lanzarlo: sigue por donde iba.\nSi se repite, copia lo que sale arriba.")


def montar():
    """Cada paso deja su marca, para no repetirlo."""
    os.makedirs(CASA, exist_ok=True)
    app, marca = os.path.join(CASA, "app"), os.path.join(CASA, "librerias.txt")
    hecha = os.path.join(app, "version.txt")
    if not os.path.exists(hecha) or open(hecha).read() != VERSION:
        shutil.rmtree(app, ignore_errors=True)
        zipfile.ZipFile(io.BytesIO(base64.b64decode(TODO))).extractall(app)
        with open(hecha, "w") as f:
            f.write(VERSION)
    with open(os.path.join(app, "deriva", "entorno.txt")) as f:
        lista = f.read()
    if os.path.exists(marca) and open(marca).read() == lista and os.path.exists(EN("entorno", "python")):
        return app
    print("Primera vez: montando GARBI en", CASA, "\nTarda unos minutos y ocupa cerca de @GB@ GB.\n", flush=True)
    if not os.path.exists(EN("montador", "uv")):
        orden(sys.executable, "-m", "venv", os.path.join(CASA, "montador"))
        orden(EN("montador", "python"), "-m", "pip", "install", "--quiet", "--disable-pip-version-check", "uv")
    uv = EN("montador", "uv")
    if not os.path.exists(EN("entorno", "python")):
        orden(uv, "venv", "--python", "3.13", os.path.join(CASA, "entorno"))
    orden(uv, "pip", "install", "--python", EN("entorno", "python"), "-r", os.path.join(app, "deriva", "entorno.txt"))
    with open(marca, "w") as f:
        f.write(lista)
    shutil.rmtree(ENTORNO["UV_CACHE_DIR"], ignore_errors=True)
    return app


def lzma():
    """En un Mac, la libreria de la mascara de tierra busca una liblzma que solo pone Homebrew. Se le da la que trae Pillow."""
    if sys.platform != "darwin":
        return
    probar = lambda: subprocess.run([EN("entorno", "python"), "-c", "import roaring_landmask"], env=ENTORNO, cwd=CASA, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    lib = os.path.join(CASA, "lib", "liblzma.5.dylib")
    if not os.path.exists(lib):
        hay = glob.glob(os.path.join(CASA, "entorno", "lib", "python3*", "site-packages", "*", ".dylibs", "liblzma.5.dylib"))
        if hay:
            os.makedirs(os.path.dirname(lib), exist_ok=True)
            shutil.copyfile(sorted(hay)[0], lib)
        sale = probar()
        if sale.returncode:
            if os.path.exists(lib):
                os.remove(lib)
            sys.exit(sale.stdout.decode("utf-8", "replace") + "\nFalta una pieza para distinguir mar y tierra, y sin ella GARBI no calcula. Copia lo que sale arriba.")


def acceso(app):
    """En un Mac, GARBI en el Escritorio, con su icono. Una vez por version: si se mueve o se borra, no vuelve a salir."""
    marca, yo = os.path.join(CASA, "acceso.txt"), os.path.join(CASA, "GARBI.py")
    if os.path.abspath(__file__) != yo:
        shutil.copyfile(os.path.abspath(__file__), yo)       # asi el fichero descargado se puede borrar
    if sys.platform != "darwin" or (os.path.exists(marca) and open(marca).read() == VERSION):
        return
    orden_ = os.path.join(CASA, "GARBI.command")
    with open(orden_, "w") as f:
        f.write("#!/bin/bash\nexec %s %s\n" % (shlex.quote(EN("entorno", "python")), shlex.quote(yo)))
    os.chmod(orden_, 0o755)
    icono = os.path.join(os.path.expanduser("~"), "Desktop", "GARBI.app")
    dentro, ficha = os.path.join(icono, "Contents"), {"CFBundleName": "GARBI", "CFBundleIdentifier": "local.garbi", "CFBundleExecutable": "GARBI", "CFBundleIconFile": "garbi",
                                                      "CFBundlePackageType": "APPL", "CFBundleShortVersionString": "1.0", "CFBundleVersion": "1"}
    try:
        if os.path.exists(icono):
            with open(os.path.join(dentro, "Info.plist"), "rb") as f:
                if plistlib.load(f).get("CFBundleIdentifier") != "local.garbi":
                    raise OSError("ya hay otro GARBI")
            shutil.rmtree(icono)
        os.makedirs(os.path.join(dentro, "MacOS"))
        os.makedirs(os.path.join(dentro, "Resources"))
        with open(os.path.join(dentro, "Info.plist"), "wb") as f:
            plistlib.dump(ficha, f)
        shutil.copyfile(os.path.join(app, "deriva", "icono", "garbi.icns"), os.path.join(dentro, "Resources", "garbi.icns"))
        lanza = os.path.join(dentro, "MacOS", "GARBI")
        with open(lanza, "w") as f:
            f.write("#!/bin/bash\nexec /usr/bin/open -a Terminal %s\n" % shlex.quote(orden_))
        os.chmod(lanza, 0o755)
        os.utime(icono)
        with open(marca, "w") as f:
            f.write(VERSION)
        print("GARBI esta en tu Escritorio: la proxima vez, doble clic.")
    except (OSError, ValueError) as e:
        print("No se ha podido poner GARBI en el Escritorio (%s). Se abre igual con: %s" % (e, shlex.quote(orden_)))


def abierto(url, espera=2):
    """Si en esa direccion ya contesta un GARBI."""
    try:
        r = urllib.request.build_opener(urllib.request.ProxyHandler({})).open(url + "/api/objetos", timeout=espera).read()
        return b'"nombres"' in r
    except (OSError, ValueError):
        return False


def navegador(url):
    if not os.environ.get("GARBI_SIN_NAVEGADOR"):
        webbrowser.open(url)


def puerto():
    for p in range(8600, 8620):
        with socket.socket() as s:
            if s.connect_ex(("127.0.0.1", p)):
                return p
    sys.exit("No hay ningun puerto libre entre el 8600 y el 8619. Cierra otros GARBI abiertos.")


def main():
    if sys.version_info < (3, 8):
        sys.exit("Hace falta Python 3.8 o mas nuevo: https://www.python.org/downloads/")
    app = montar()
    lzma()
    acceso(app)
    if abierto("http://127.0.0.1:8600", 25):      # recien abierto tarda en contestar; sin nadie, falla al momento
        print("GARBI ya estaba abierto: http://127.0.0.1:8600")
        return navegador("http://127.0.0.1:8600")
    p = puerto()
    url = "http://127.0.0.1:%d" % p
    print("Arrancando GARBI...", flush=True)
    apuntes = os.path.join(CASA, "registro.txt")
    registro = open(apuntes, "wb")          # los avisos de las librerias, aparte: casi todos son ruido
    motor = subprocess.Popen([EN("entorno", "python"), "-m", "uvicorn", "deriva.web.servidor:app", "--host", "127.0.0.1", "--port", str(p), "--log-level", "warning"],
                             cwd=app, env=ENTORNO, stderr=registro)
    try:
        for _ in range(300):
            if motor.poll() is not None:
                sys.exit(open(apuntes, encoding="utf-8", errors="replace").read()[-3000:] + "\nGARBI no ha arrancado. Copia lo que sale arriba.")
            if abierto(url):
                break
            time.sleep(1)
        else:
            sys.exit("GARBI tarda demasiado en arrancar.")
        print("\nGARBI esta en", url, "\nDeja esta ventana abierta. Para salir, el boton Salir.\nSi algo falla, manda este fichero:", apuntes, flush=True)
        navegador(url)
        motor.wait()
        print("\nGARBI cerrado. Ya puedes cerrar esta ventana.")
    except KeyboardInterrupt:
        print("\nGARBI cerrado.")
    finally:
        if motor.poll() is None:
            motor.terminate()
            try:
                motor.wait(10)
            except (subprocess.TimeoutExpired, KeyboardInterrupt):
                motor.kill()


TODO = """
@TODO@
"""

if __name__ == "__main__":
    main()
'''


def empaquetar(salida, gb="1,5"):
    cubo = io.BytesIO()
    with zipfile.ZipFile(cubo, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as z:
        for f in sorted(AQUI.rglob("*")):
            if f.is_file() and not FUERA & set(f.relative_to(AQUI).parts) and f.suffix != ".pyc":
                # Fecha fija: el mismo código da siempre la misma versión.
                ficha = zipfile.ZipInfo(str(Path("deriva") / f.relative_to(AQUI)).replace("\\", "/"), (2026, 1, 1, 0, 0, 0))
                ficha.compress_type = zipfile.ZIP_DEFLATED
                z.writestr(ficha, f.read_bytes())
    datos = cubo.getvalue()
    texto = ARRANQUE.replace("@VERSION@", hashlib.sha256(datos).hexdigest()[:12]).replace("@GB@", gb)
    Path(salida).write_text(texto.replace("@TODO@", base64.encodebytes(datos).decode().strip()), encoding="utf-8")
    return len(datos)


if __name__ == "__main__":
    print(f"{empaquetar(sys.argv[1]) / 1e6:.1f} MB dentro de {sys.argv[1]}")
