"""Monte Carlo con el modelo Leeway de OpenDrift."""
import logging
from datetime import timedelta

import numpy as np

from .buscado import Nube
from .caso import Conjunto, combinaciones, flujo
from .geo import KT, a_geo
from .objetos import abatimiento_kt, propiedades

# Radio que contiene el 50 % de una normal circular: 1,1774 sigmas (Manual SAR II, 4.6).
SIGMAS_ERROR_PROBABLE = np.sqrt(2 * np.log(2))


def _cuantas(caso):
    """{objeto: partículas de cada variante}"""
    a = caso.ajustes
    return {obj: a.particulas // len(propiedades(obj, a.abatimientos)) for obj in caso.objetos}


def reparto(caso):
    """{objeto: índice de `combinaciones(caso)` en que vive cada partícula}, en proporción a los pesos."""
    rng, pesos = np.random.default_rng([caso.ajustes.semilla, 1]), np.cumsum([p for _, p, _ in combinaciones(caso)])
    salida = {}
    for obj, n in _cuantas(caso).items():
        trozos = [np.searchsorted(pesos, (rng.permutation(n) + 0.5) / n).clip(max=len(pesos) - 1)
                  for _ in propiedades(obj, caso.ajustes.abatimientos)]
        salida[obj] = np.concatenate(trozos)
    return salida


def _modelo(caso, rng, total):
    from opendrift.models.leeway import Leeway
    a = caso.ajustes
    sigmas = {"wind": a.error_viento_kt * KT / SIGMAS_ERROR_PROBABLE,
              "sea_water_velocity": a.error_corriente_kt * KT / SIGMAS_ERROR_PROBABLE}
    memorias = {"wind": a.memoria_viento_h, "sea_water_velocity": a.memoria_corriente_h}
    errores = {nombre: rng.normal(0, s, (2, total)).astype("float32") for nombre, s in sigmas.items()}

    ini, fin = sorted((caso.t0, caso.instante(a.horizontes_h[-1])))
    combos, cual = combinaciones(caso), np.concatenate(list(reparto(caso).values()))
    varios = [(n, desde, [getattr(c, f) for *_, c in combos])
              for n, f, desde in (("wind", "viento", True), ("sea_water_velocity", "corriente", False))
              if isinstance(getattr(caso, f), Conjunto)]

    class LeewayConError(Leeway):
        """Cada partícula vive en un viento y una corriente con su propio error.

        Un error nuevo en cada paso se promediaría y dejaría zonas demasiado pequeñas; uno fijo, demasiado
        grandes a partir de un día. Cada uno se renueva poco a poco (proceso de Ornstein-Uhlenbeck).
        """
        def update(self):
            ids = np.asarray(self.elements.ID).astype(int)
            t = min(max(self.time, ini), fin)
            for nombre, desde, fuentes in varios:
                # Cada modelo una vez, con todas las partículas que viven en él.
                for f in {id(f): f for f in fuentes}.values():
                    suyas = np.isin(cual[ids], [i for i, g in enumerate(fuentes) if g is f])
                    if suyas.any():
                        u, v = flujo(f, [t], desde)(0, self.elements.lat[suyas], self.elements.lon[suyas])
                        self.environment[f"x_{nombre}"][suyas] = u * KT
                        self.environment[f"y_{nombre}"][suyas] = v * KT
            for nombre, (ex, ey) in errores.items():
                self.environment[f"x_{nombre}"] += ex[ids]
                self.environment[f"y_{nombre}"] += ey[ids]
            for nombre, memoria in memorias.items():
                if memoria and sigmas[nombre]:
                    queda = np.exp(-abs(self.time_step.total_seconds()) / 3600 / memoria)
                    nuevo = rng.normal(0, sigmas[nombre], (2, total))
                    errores[nombre] = (queda * errores[nombre] + np.sqrt(1 - queda ** 2) * nuevo).astype("float32")
            super().update()

    return LeewayConError(loglevel=logging.ERROR)


def calcular(caso, nacer=None, pista=None, nube=None, pasadas=()):
    """Posiciones de las partículas: {horizonte: {objeto: (lat, lon, varada)}}.

    Si la hora es incierta o hay derrota, añade a `nacer` los marcos de `_nacer`.
    En `pista` deja [(instante, lat, lon, dispersión en lat, en lon)] de toda la nube, cada hora.
    En `nube` deja la `Nube` con cada partícula a cada hora. `pasadas`: lo ya buscado, que pesa en la pista.
    """
    a = caso.ajustes
    rng = np.random.default_rng(a.semilla)
    variantes = [(obj, p) for obj in caso.objetos for p in propiedades(obj, a.abatimientos)]
    por_variante = _cuantas(caso)
    total = sum(por_variante[obj] for obj, _ in variantes)

    # OpenDrift usa el generador global de NumPy: se fija para que el caso sea
    # repetible y se devuelve después a como estaba.
    estado = np.random.get_state()
    np.random.seed(a.semilla)
    try:
        o = _modelo(caso, rng, total)
        o.add_reader(_lector(caso))
        if not a.costa:
            o.set_config("environment:constant:land_binary_mask", 0)
        # Hacia atrás no se puede «varar»: el objeto estaba a flote antes de llegar.
        desliza = a.costa_deslizante or a.hacia_atras
        o.set_config("general:coastline_action", "previous" if desliza else "stranding")

        grupos, inicio = {}, 0
        combos, cual = combinaciones(caso), np.concatenate(list(reparto(caso).values()))
        for tipo, (obj, props) in enumerate(variantes, start=len(o.leewayprop) + 1):
            n = por_variante[obj]
            o.leewayprop[tipo] = props
            # Hora uniforme en el intervalo y, en una derrota, posición según la hora.
            f = np.sort(rng.random(n)) if caso.t1 > caso.t0 else np.zeros(n)
            lat = caso.lat + f * ((caso.lat_hasta - caso.lat) if caso.es_derrota else 0)
            lon = caso.lon + f * ((caso.lon_hasta - caso.lon) if caso.es_derrota else 0)
            segundos = f * (caso.t1 - caso.t0).total_seconds()
            if caso.travesia:
                # Cada una navega y deriva en la misma combinación de modelos.
                suya, lat, lon, segundos = cual[inicio:inicio + n], *np.empty((3, n))
                for c in np.unique(suya):
                    k = np.flatnonzero(suya == c)
                    lat[k], lon[k], segundos[k] = caso.travesia.sortear(len(k), rng, empuje(combos[c][2], props))
            ex, ey = rng.normal(0, a.x_mn / SIGMAS_ERROR_PROBABLE, (2, n))
            dlat, dlon = a_geo(ex, ey, caso.lat, 0.0)
            hora = [caso.t0 + timedelta(seconds=float(s)) for s in segundos]
            o.seed_elements(lon=lon + dlon, lat=lat + dlat - caso.lat, number=n, radius=0, object_type=tipo,
                            time=hora if caso.t1 > caso.t0 else caso.t0,
                            jibe_probability=a.prob_trasluchada_h)
            grupos.setdefault(obj, []).append(np.arange(inicio, inicio + n))
            inicio += n

        signo = -1 if a.hacia_atras else 1
        fin = caso.instante(a.horizontes_h[-1])
        horas = int(np.ceil(abs(fin - caso.t0) / timedelta(hours=1)))
        o.run(duration=timedelta(hours=horas), time_step=signo * a.paso_min * 60, time_step_output=_salida_s(caso),
              export_variables=["lon", "lat", "status"])
    finally:
        np.random.set_state(estado)
    return _extraer(o, caso, grupos, [] if nacer is None else nacer, [] if pista is None else pista, [] if nube is None else nube, pasadas)


def empuje(caso, props):
    """(t, lat, lon) -> (este, norte) en nudos de lo que mueve a una embarcación que navega: la corriente y su abatimiento a sotavento.

    El abatimiento es el de la tabla, medido a la deriva y sin motor: navegando será algo menor."""
    def en(t, lat, lon):
        (u, v), (x, y) = (flujo(f, [t], desde)(0, lat, lon) for f, desde in ((caso.viento, True), (caso.corriente, False)))
        w = np.hypot(u, v)
        a = abatimiento_kt(props, w, "R")[0] / np.maximum(w, 1e-9)
        return x + u * a, y + v * a
    return en


def traza(caso):
    """`Travesia.traza` en la combinación de modelos que más pesa y con el primer objeto."""
    _, _, c = max(combinaciones(caso), key=lambda x: x[1])
    return caso.travesia.traza(empuje(c, propiedades(caso.objetos[0], caso.ajustes.abatimientos)[0]))


def _salida_s(caso):
    """Cada hora; si se sueltan a lo largo del tiempo, cada cuarto de hora más o menos, para verlas nacer."""
    paso = caso.ajustes.paso_min * 60
    return 3600 if caso.t1 == caso.t0 or 3600 % paso else max(1, 900 // paso) * paso


def _lector(caso):
    """Viento y corriente del caso, en el punto y el instante que pida OpenDrift."""
    from opendrift.readers.basereader.continuous import ContinuousReader
    ini, fin = sorted((caso.t0, caso.instante(caso.ajustes.horizontes_h[-1])))
    # Con varios modelos aquí basta el primero: `LeewayConError` pone a cada partícula el suyo.
    uno = lambda f: f.miembros[0] if isinstance(f, Conjunto) else f
    fuentes = {"wind": (uno(caso.viento), True), "sea_water_velocity": (uno(caso.corriente), False)}
    for fuente, desde in fuentes.values():
        flujo(fuente, [ini, fin], desde)  # falla ya si una serie no cubre el caso

    class Lector(ContinuousReader):
        def __init__(self):
            self.variables = [f"{eje}_{n}" for n in fuentes for eje in "xy"]
            self.proj4 = "+proj=latlong"
            self.xmin, self.xmax, self.ymin, self.ymax = -180, 180, -90, 90
            self.start_time = self.end_time = self.time_step = None
            self.name = "caso"
            super().__init__()

        def get_variables(self, pedidas, time=None, x=None, y=None, z=None):
            # OpenDrift avanza por horas enteras: en el margen se mantiene el extremo.
            t = min(max(time, ini), fin)
            salida = {"time": time, "x": x, "y": y, "z": z}
            for nombre, (fuente, desde) in fuentes.items():
                if f"x_{nombre}" in pedidas or f"y_{nombre}" in pedidas:
                    u, v = flujo(fuente, [t], desde)(0, y, x)
                    salida[f"x_{nombre}"] = u * KT * np.ones(np.shape(x))
                    salida[f"y_{nombre}"] = v * KT * np.ones(np.shape(x))
            return salida

    return Lector()


def _arrastrar(m):
    """Repite el último valor válido de cada fila: una partícula varada sigue donde quedó."""
    ultimo = np.maximum.accumulate(np.where(np.isnan(m), 0, np.arange(m.shape[1])), axis=1)
    return np.take_along_axis(m, ultimo, axis=1)


def en_la_costa(lat, lon, mn=0.25):
    """Cuáles tienen tierra a menos de `mn`. Hacia atrás nada se queda varado: se queda pegado a la costa."""
    from opendrift.readers.reader_global_landmask import get_mask
    cerca = np.zeros(len(lat), bool)
    for x, y in (mn * np.array([np.sin(r), np.cos(r)]) for r in np.arange(8) * np.pi / 4):
        la, lo = a_geo(x, y, lat, lon)
        cerca |= np.asarray(get_mask().contains_many(lo, la))
    return cerca


def _nacer(caso, s, lat, lon, marcos=36, lotes=14):
    """[(instante, lat, lon, lote)] desde la primera hora posible: en cada marco, solo las partículas ya soltadas."""
    nace = np.argmax(~np.isnan(lat), axis=1)
    lote = (nace / max(nace.max(), 1) * (lotes - 1)).astype(int)
    cerca = [h for h in caso.ajustes.horizontes_h if h <= 6] or [caso.ajustes.horizontes_h[0]]
    fin = (caso.instante(cerca[-1]) - caso.t0) / timedelta(hours=1)
    salida = []
    for j in np.unique(np.linspace(0, min(np.searchsorted(s, fin), len(s) - 1), marcos).astype(int)):
        ya = nace <= j
        if ya.any():
            salida.append((caso.t0 + timedelta(hours=float(s[j])), lat[ya, j], lon[ya, j], lote[ya]))
    return salida


def _extraer(o, caso, grupos, nacer, pista, nube, pasadas):
    r = o.result.transpose("trajectory", "time")
    t = (r.time.values.astype("datetime64[s]") - np.datetime64(caso.t0, "s")).astype(float) / 3600
    s = np.abs(t)
    lat, lon, estado = (_arrastrar(r[v].values.astype(float)) for v in ("lat", "lon", "status"))
    signo = -1 if caso.ajustes.hacia_atras else 1
    nube.append(Nube(caso.t0, s, lat, lon, {obj: np.concatenate(ids) for obj, ids in grupos.items()}))
    pesos = nube[-1].pesos(pasadas) if pasadas else np.ones(len(lat))
    media = lambda v, w: float(np.average(v, weights=w))
    for j in range(len(s)):
        ya = ~np.isnan(lat[:, j])
        if ya.sum() > 1:
            la, lo = media(lat[ya, j], pesos[ya]), media(lon[ya, j], pesos[ya])
            pista.append((caso.t0 + signo * timedelta(hours=float(s[j])), la, lo,
                          media((lat[ya, j] - la) ** 2, pesos[ya]) ** 0.5, media((lon[ya, j] - lo) ** 2, pesos[ya]) ** 0.5))
    if caso.t1 > caso.t0:
        nacer += _nacer(caso, s, lat, lon)
    nombres = list(o.status_categories)
    if "missing_data" in nombres and (estado == nombres.index("missing_data")).any():
        raise RuntimeError("OpenDrift se quedó sin datos de viento o corriente en parte del cálculo")
    varada = estado == nombres.index("stranded") if "stranded" in nombres else np.zeros(estado.shape, bool)
    salida = {}
    for h in caso.ajustes.horizontes_h:
        s0 = abs(caso.instante(h) - caso.t0) / timedelta(hours=1)
        j = min(int(np.searchsorted(s, s0)), len(s) - 1)
        i = max(j - 1, 0)
        f = 1.0 if s[j] == s[i] else (s0 - s[i]) / (s[j] - s[i])
        salida[h] = {}
        for obj, ids in grupos.items():
            k = np.concatenate(ids)
            # Una partícula recién sembrada aún no tiene posición en la salida anterior.
            la0 = np.where(np.isnan(lat[k, i]), lat[k, j], lat[k, i])
            lo0 = np.where(np.isnan(lon[k, i]), lon[k, j], lon[k, i])
            salida[h][obj] = (la0 + f * (lat[k, j] - la0), lo0 + f * (lon[k, j] - lo0), varada[k, j if f > 0.5 else i])
    return salida
