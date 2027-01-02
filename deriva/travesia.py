"""Una embarcación que salió hacia un sitio y no llegó: de dónde, cuándo y a qué velocidad, con lo que no se sabe de cada cosa.

Sin saber dónde se paró, cualquier milla de su ruta vale igual, y cualquier salida, hora y velocidad de las dadas también. Lo que exigiría
haberse parado después de `tope` (ahora, o cuando se le echó en falta) se descarta: eso todavía no ha podido pasar. También lo de antes de `visto`, si
alguien lo vio o habló con él. Desde donde se paró, deriva. Si en línea recta hay tierra, se va por los puntos de giro de `derrota.py`.

Cómo navegaba tampoco se sabe. Con `gobierno` «incierto», a partes iguales: a rumbo fijo sin corregir lo que la empujan la corriente y el
viento, corrigiendo hacia el destino cada varias horas, o a rumbo hasta ver un faro e ir hacia él. Son supuestos, no medidas.
"""
import json
import re
from dataclasses import dataclass
from datetime import datetime, timedelta
from functools import lru_cache
from pathlib import Path

import numpy as np

from . import derrota
from .geo import a_geo

HORA = timedelta(hours=1)
PASO_S = 1800.0             # del empuje mientras navega
FIJO, A_RATOS, FAROS = range(3)
CORRIGE_H = (3, 12)         # cada cuánto se corrige a ratos: cada embarcación, lo suyo
SECCION_MN = 60             # una costa de salida larga se parte: cada trozo tiene su derrota
LARGA_MN = 1000             # de punta a punta del Mediterráneo occidental, y sobra
FARO_MN = 18                # a lo que se ve un faro alto desde una embarcación baja; de día, la costa


@lru_cache(maxsize=1)
def faros():
    """[lat, lon] de los faros de Baleares, del Nomenclátor del IGN. El de Cabrera, que no viene, va aproximado."""
    f = Path(__file__).with_name("lugares.json")
    otros = {"Cap de ses Salines", "Punta de ses Crestes"}       # tienen faro, pero vienen solo como cabos
    return np.array(sorted({(39.129, 2.922)} | {(la, lo) for _, n, la, lo in (json.loads(f.read_text(encoding="utf-8"))["lugares"] if f.exists() else [])
                            if n in otros or re.match(r"far[eo]? (?!vell|vermell)", n.lower())})).reshape(-1, 2)


def _mar(lat, lon):
    from opendrift.readers.reader_global_landmask import get_mask
    return ~np.asarray(get_mask().contains_many(lon, lat))


def _dentro(viento, t):
    """Con viento puesto a mano, la hora más próxima que tenga dato: la ruta puede durar más que la serie."""
    from .caso import a_utc
    datos = getattr(viento, "datos", None)
    return t if not datos or len(datos) < 2 else min(max(t, a_utc(datos[0][0])), a_utc(datos[-1][0]))


@dataclass(frozen=True)
class Travesia:
    """Horas en UTC sin zona. Un sitio exacto son dos puntos iguales; una hora exacta, dos horas iguales."""
    origen: tuple            # ((lat, lon), (lat, lon), …): la costa de donde pudo salir, de punta a punta
    destino: tuple           # uno o varios tramos: cada embarcación iba a uno, todos igual de probables
    salida: tuple            # (primera, última) hora posible
    nudos: tuple             # (mínima, máxima)
    tope: datetime
    gobierno: str = "incierto"   # «incierto», «rumbo» (fijo, sin corregir) o «gps» (se ciñe a su ruta)
    desvio: float = 0.15     # error probable del rumbo, en fracción de lo navegado: el de la estima en el Manual SAR para embarcaciones menores
    visto: datetime | None = None    # antes de esta hora seguía navegando (o a bordo)
    navega: str = ""         # «cabotaje» (embarcación menor, cerca de la costa), «altura» (buque, a más de una milla) o sin suponer nada
    abrigo: bool = False     # en automático, con viento fuerte pesa más la ruta más abrigada
    sin: tuple = ()          # nombres de las rutas que se han descartado a mano
    previa: tuple = ()       # ((lat, lon), …): lo navegado hasta el último contacto. Solo para dibujar viento y corriente

    def __post_init__(self):
        if not self.destino:
            raise ValueError("Travesía: falta el destino")
        if self.gobierno not in ("incierto", "rumbo", "gps"):
            raise ValueError("Travesía: gobierno no válido")
        if self.navega not in ("", *derrota.NAVEGA):
            raise ValueError("Travesía: distancia a la costa no válida")
        if self.salida[1] < self.salida[0]:
            raise ValueError("Travesía: la última hora de salida es anterior a la primera")
        if self.salida[0] >= self.tope:
            raise ValueError("Travesía: la hora de salida todavía no ha llegado")
        if not 0.5 <= self.nudos[0] <= self.nudos[1] <= 60:
            raise ValueError("Travesía: la velocidad va de 0,5 a 60 nudos, de menor a mayor")
        if not 0 <= self.desvio <= 0.5:
            raise ValueError("Travesía: el desvío va del 0 al 50 %")
        if self.visto and self.visto >= self.tope:
            raise ValueError("Travesía: la última vez que se le vio tiene que ser anterior a cuando se le echó en falta")
        derecho = np.array([self.millas(*a, *b) for a in self.origen for d in self.destino for b in d])
        if derecho.min() < 1:
            raise ValueError("Travesía: la salida y el destino son el mismo sitio")
        if derecho.max() > LARGA_MN:
            raise ValueError(f"Travesía: más de {LARGA_MN} millas entre la salida y el destino; revisa las posiciones")
        largos = np.array([self.millas(*a, *b) for a, b in zip(self.origen, self.origen[1:])])
        trozos = [max(int(np.ceil(x / SECCION_MN)), 1) for x in largos]
        secciones = [(k, (i + 0.5) / n) for k, n in enumerate(trozos) for i in range(n)]
        object.__setattr__(self, "_costa", (np.r_[0, np.cumsum(largos)], np.cumsum([0, *trozos]), np.array(trozos)))
        punto = lambda k, f: tuple(round(x + f * (y - x), 4) for x, y in zip(self.origen[k], self.origen[k + 1]))
        # {sección: {destino: puntos de giro}}
        rutas = [[derrota.rutas(punto(k, f), tuple(round(x, 4) for x in self.medio(d)), self.navega) for d in self.destino] for k, f in secciones]
        if self.sin:
            rutas = [[[x for x in r if x[0] not in self.sin] or r for r in fila] for fila in rutas]
        object.__setattr__(self, "parte", np.array([[derrota.parte_otra(punto(k, f), self.medio(d), r, self.navega) if len(r) > 1 else 0 for d, r in zip(self.destino, fila)] for (k, f), fila in zip(secciones, rutas)]))
        object.__setattr__(self, "parte_base", self.parte); object.__setattr__(self, "abrigada", "")
        object.__setattr__(self, "giros", [[r[0][1] for r in fila] for fila in rutas])
        # La otra ruta casi igual de corta, si la hay: va por ella la mitad o menos, según lo que alargue
        object.__setattr__(self, "otras", [[r[1][1] if len(r) > 1 else None for r in fila] for fila in rutas])
        object.__setattr__(self, "pasos", list(dict.fromkeys(n for fila in rutas for r in fila if len(r) > 1 for n, _ in r)))
        millas = np.array([self._largo(a, g, b) for a, k in ((self.origen[0], 0), (self.origen[-1], -1)) for d, g in zip(self.destino, self.giros[k]) for b in d])
        object.__setattr__(self, "_millas", (float(millas.min()), float(millas.max())))

    @staticmethod
    def millas(lat, lon, lat2, lon2):
        return 60 * np.hypot(lat2 - lat, (lon2 - lon) * np.cos(np.radians((lat + lat2) / 2)))

    @staticmethod
    def medio(tramo):
        if len(tramo) == 2:
            return tuple((a + b) / 2 for a, b in zip(*tramo))
        p = np.array(tramo)
        s = np.r_[0, np.cumsum([Travesia.millas(*a, *b) for a, b in zip(p, p[1:])])]
        return tuple(float(np.interp(s[-1] / 2, s, x)) for x in p.T)

    def _largo(self, a, giros, b):
        p = (a, *giros, b)
        return float(sum(self.millas(*x, *y) for x, y in zip(p, p[1:])))

    def _salidas(self, u):
        """(lat, lon, sección) de la costa de salida a la fracción `u` de su largo."""
        if len(self.origen) == 2:
            lat, lon = (a + u * (b - a) for a, b in zip(*self.origen))
            return lat, lon, np.minimum((u * self._costa[2][0]).astype(int), self._costa[2][0] - 1)
        s, antes, trozos = self._costa
        d = u * s[-1]
        k = np.clip(np.searchsorted(s, d, "right") - 1, 0, len(trozos) - 1)
        f, p = (d - s[k]) / np.maximum(s[k + 1] - s[k], 1e-9), np.array(self.origen)
        lat, lon = (p[k] + f[:, None] * (p[k + 1] - p[k])).T
        return lat, lon, antes[k] + np.minimum((f * trozos[k]).astype(int), trozos[k] - 1)

    def _puntos(self, seccion, cual, la, lo, la2, lo2, otra):
        """(lats, lons, millas acumuladas) de la derrota de cada una, [punto, embarcación]: salida, giros y destino. Las más cortas repiten el destino."""
        n = 2 + max((len(g) for fila in (*self.giros, *self.otras) for g in fila if g is not None), default=0)
        lat, lon = np.tile(la2, (n, 1)), np.tile(lo2, (n, 1))
        lat[0], lon[0] = la, lo
        for s in np.unique(seccion) if n > 2 else ():
            for j in range(len(self.destino)):
                suyas, hay = (seccion == s) & (cual == j), self.otras[s][j] is not None
                for giros, k in ((self.giros[s][j], np.flatnonzero(suyas & ~otra if hay else suyas)), (self.otras[s][j] or (), np.flatnonzero(suyas & otra))):
                    for i, g in enumerate(giros, 1):
                        lat[i, k], lon[i, k] = g
        return lat, lon, np.concatenate([np.zeros((1, lat.shape[1])), np.cumsum(self.millas(lat[:-1], lon[:-1], lat[1:], lon[1:]), 0)])

    @property
    def llegada(self):
        """(primera, última) hora a la que habría llegado."""
        return self.salida[0] + self._millas[0] / self.nudos[1] * HORA, self.salida[1] + self._millas[1] / self.nudos[0] * HORA

    @property
    def fin(self):
        """La última hora a la que pudo pararse."""
        return min(self.tope, self.llegada[1])

    def _navegar(self, lat, lon, puntos, nudos, sale, para, empuje, modo=None, cada=None, error=None, marcas=None):
        """(lat, lon, llegó) al pararse: rumbo y velocidad por el agua más el empuje de cada sitio y hora. `error`: el suyo, en fracción de su velocidad."""
        modo, error = np.zeros(len(lat), int) if modo is None else modo, np.zeros((2, len(lat))) if error is None else error
        def hacia(k, la, lo):
            y, x = 60 * (la - lat[k]), 60 * (lo - lon[k]) * np.cos(np.radians((la + lat[k]) / 2))
            d = np.maximum(np.hypot(x, y), 1e-6)
            return nudos[k] * x / d, nudos[k] * y / d, d
        todas = np.arange(len(lat))
        plat, plon, millas = puntos
        tramo, todos = np.ones(len(lat), int), np.arange(len(lat))      # a qué punto va cada una
        meta = np.array([plat[tramo, todos], plon[tramo, todos]])
        vira = len(plat) > 2
        ve, vn, _ = hacia(todas, *meta)
        llego, pensado, luces = np.zeros(len(lat), bool), sale.copy(), faros()
        if len(luces):      # los de cerca de donde sale no son los que busca
            luces = luces[self.millas(*luces.T, *self.medio(self.origen)) > 2 * FARO_MN]
        t = PASO_S * np.floor(sale.min() / PASO_S)
        while t < para.max():
            dt = (np.minimum(para, t + PASO_S) - np.maximum(sale, t)).clip(0) / 3600
            k = np.flatnonzero((dt > 0) & ~llego)
            if vira and len(k):     # lo navegado por corredera dice que toca virar
                hecho = nudos * (t - sale) / 3600
                for _ in range(len(plat) - 2):
                    g = k[(tramo[k] < len(plat) - 1) & (hecho[k] >= millas[tramo[k], k] - 1e-6)]
                    g = g[millas[np.minimum(tramo[g] + 1, len(plat) - 1), g] > millas[tramo[g], g]]
                    if not len(g):
                        break
                    i0 = tramo[g]
                    tramo[g] += 1
                    meta[:, g] = plat[tramo[g], g], plon[tramo[g], g]
                    ve[g], vn[g], _ = hacia(g, *meta[:, g])
                    fijo = g[modo[g] == FIJO]       # sin corregir, el rumbo que llevaba pensado
                    if len(fijo):
                        i0 = i0[modo[g] == FIJO]
                        y, x = 60 * (plat[i0 + 1, fijo] - plat[i0, fijo]), 60 * (plon[i0 + 1, fijo] - plon[i0, fijo]) * np.cos(np.radians(plat[i0, fijo]))
                        d = np.maximum(np.hypot(x, y), 1e-6)
                        ve[fijo], vn[fijo] = nudos[fijo] * x / d, nudos[fijo] * y / d
            if len(k):
                toca = k[(modo[k] == A_RATOS) & (t - pensado[k] >= cada[k])] if cada is not None else k[:0]
                if len(toca):
                    ve[toca], vn[toca], d = hacia(toca, *meta[:, toca])
                    pensado[toca] = t
                va_e, va_n = ve[k] + error[0, k] * nudos[k], vn[k] + error[1, k] * nudos[k]
                q = np.flatnonzero(modo[k] == FAROS)
                if len(q) and len(luces):
                    lejos = self.millas(lat[k[q], None], lon[k[q], None], *luces.T)
                    j = lejos.argmin(1)
                    ve_luz = lejos[np.arange(len(q)), j] < FARO_MN
                    q, j = q[ve_luz], j[ve_luz]
                    if vira:        # quien bordea una isla ve el faro, sabe dónde está y sigue
                        va_e[q], va_n[q], _ = hacia(k[q], *meta[:, k[q]])
                        ve[k[q]], vn[k[q]], q = va_e[q], va_n[q], q[:0]
                        d = np.zeros(0)
                    else:
                        va_e[q], va_n[q], d = hacia(k[q], *luces[j].T)
                    llego[k[q[d < nudos[k[q]] * PASO_S / 3600 + 0.5]]] = True       # quien llega al faro no se ha perdido
                e, n = empuje(self.salida[0] + timedelta(seconds=float(t + PASO_S / 2)), lat[k], lon[k])
                lat[k], lon[k] = a_geo((va_e + e) * dt[k], (va_n + n) * dt[k], lat[k], lon[k])
                if marcas is not None:
                    marcas.append((float(lat[0]), float(lon[0])))
            t += PASO_S
        return lat, lon, llego

    def traza(self, empuje):
        """Por cada destino, por dónde habría ido sin corregir, saliendo a media zona y a media hora, a la velocidad media: ([(lat, lon)], a dónde creía llegar)."""
        return [self._traza(empuje, self.medio(d), g) for d, g in zip(self.destino, self.giros[len(self.giros) // 2])]

    def _traza(self, empuje, b, giros):
        a = self.medio(self.origen)
        v, sale = sum(self.nudos) / 2, (self.salida[1] - self.salida[0]).total_seconds() / 2
        tope = (self.tope - self.salida[0]).total_seconds()
        if sale >= tope:
            return [a], a
        millas = self._largo(a, giros, b)
        para = min(sale + millas / v * 3600, tope)
        marcas, f = [a], (para - sale) / 3600 * v / millas
        uno = lambda x: np.array([float(x)])
        p = np.array([a, *giros, b])
        s = np.r_[0, np.cumsum([self.millas(*x, *y) for x, y in zip(p, p[1:])])]
        self._navegar(uno(a[0]), uno(a[1]), (*p.T[:, :, None], s[:, None]), uno(v), uno(sale), uno(para), empuje, marcas=marcas)
        # Hasta la costa: nadie sigue a rumbo por encima de una isla.
        puerto = [min(self.millas(*q, *a), self.millas(*q, *b)) < derrota.LIBRE_MN for q in marcas]
        toca = np.flatnonzero(derrota._tierra(*map(np.array, zip(*marcas))) & ~np.array(puerto))
        marcas = marcas[:int(toca[0])] if len(toca) else marcas
        return marcas, tuple(x + f * (y - x) for x, y in zip(a, b)) if not giros else tuple(float(np.interp(f * s[-1], s, x)) for x in p.T)

    VIENTO_KT = (12, 24)     # por debajo, una embarcación menor no elige por abrigo; por encima, lo busca siempre que puede. Valores propios, de partida
    SOCAIRE_MN = 8           # con tierra a barlovento más cerca que esto, la mar no llega a levantarse

    def expuesta(self, giros, b, viento):
        """(0 a 1, nudos): qué parte de esa ruta va con viento duro y sin tierra a barlovento, a la hora en que se pasaría por cada punto."""
        from .caso import flujo                     # caso.py importa este módulo
        camino, v = (self.medio(self.origen), *giros, b), sum(self.nudos) / 2
        trozos = [max(int(self.millas(*x, *y) / 3), 1) for x, y in zip(camino, camino[1:])]
        lat, lon = (np.concatenate([np.linspace(x[i], y[i], k, endpoint=False) for x, y, k in zip(camino, camino[1:], trozos)]) for i in (0, 1))
        pesa = np.concatenate([np.full(k, self.millas(*x, *y) / k) for x, y, k in zip(camino, camino[1:], trozos)])       # un tramo corto no cuenta como uno largo
        millas = np.r_[0, np.cumsum(self.millas(lat[:-1], lon[:-1], lat[1:], lon[1:]))]
        sale, u, w = self.salida[0] + (self.salida[1] - self.salida[0]) / 2, np.zeros(len(lat)), np.zeros(len(lat))
        for h in np.unique((millas / v).astype(int)):
            k = np.flatnonzero((millas / v).astype(int) == h)
            a, b_ = flujo(viento, [_dentro(viento, sale + timedelta(hours=float(h)))], desde=True)(0, lat[k], lon[k])
            u[k], w[k] = np.broadcast_to(a, k.shape), np.broadcast_to(b_, k.shape)
        fuerza = np.hypot(u, w)
        d = np.arange(1, self.SOCAIRE_MN + .5)[:, None]
        la, lo = a_geo(-u / np.maximum(fuerza, .1) * d, -w / np.maximum(fuerza, .1) * d, lat, lon)
        abierto = ~derrota._tierra(la.ravel(), lo.ravel()).reshape(la.shape).any(0)
        return float(np.average(np.clip((fuerza - self.VIENTO_KT[0]) / (self.VIENTO_KT[1] - self.VIENTO_KT[0]), 0, 1) * abierto, weights=pesa)), float(np.average(fuerza, weights=pesa))

    def abrigar(self, viento):
        """Con dos rutas posibles y viento, una embarcación menor tiende a la más abrigada: se le da más peso, sin quitar la otra (hasta cuatro de cada cinco)."""
        if not self.abrigo or self.navega != "cabotaje" or not self.pasos:
            return
        parte, dicho = self.parte_base.copy(), ""
        for s in range(len(parte)):
            for j, d in enumerate(self.destino):
                if self.otras[s][j] is None:
                    continue
                try:
                    (una, kt), (otra, _) = (self.expuesta(g, self.medio(d), viento) for g in (self.giros[s][j], self.otras[s][j]))
                except ValueError:          # sin viento para esas horas
                    return
                if abs(una - otra) < 0.1:
                    continue
                parte[s][j] = np.clip(parte[s][j] + 0.6 * (una - otra), 0.2, 0.8)
                if not dicho and len(self.pasos) == 2:
                    dicho = f"más peso a la ruta {self.pasos[int(una > otra)]}, más al abrigo del viento previsto ({kt:.0f} kt de media)"
        object.__setattr__(self, "parte", parte.round(2)); object.__setattr__(self, "abrigada", dicho)

    def _reparto(self):
        p = float(self.parte[0][0])
        if len(self.pasos) != 2 or p == 0.5 or not p:
            return ("a partes iguales: " if (self.parte[self.parte > 0] == 0.5).all() else "con menos peso la más larga: ") + " o ".join(self.pasos[:4])
        return f"{self.pasos[0]} ({100 * (1 - p):.0f} %) o {self.pasos[1]} ({100 * p:.0f} %)" + ("; " + self.abrigada if self.abrigada else "; con menos peso la más larga")

    def _junto_a_costa(self, lat, lon, ref):
        """(lat, lon, vale) con la distancia a la costa que lleva cada clase. `ref`: dónde tocaba estar en la ruta a esa hora.

        La embarcación menor que costea ve dónde está: se aparta de su ruta, como mucho, lo que la ruta dista de la costa (1,5 mn de mínimo). En mar abierto, lo suyo.
        El buque no baja de una milla, salvo al entrar y salir."""
        if not self.navega or not len(lat):
            return lat, lon, np.ones(len(lat), bool)
        if self.navega == "cabotaje":
            x, y = (lon - ref[1]) * np.cos(np.radians(ref[0])), lat - ref[0]
            f = np.minimum(1, np.maximum(derrota.a_costa(*ref), 1.5) / np.maximum(60 * np.hypot(x, y), 1e-6))
            return ref[0] + f * y, ref[1] + f * (lon - ref[1]), np.ones(len(lat), bool)
        puerto = np.min([self.millas(lat, lon, *p) for p in (*self.origen, *(q for d in self.destino for q in d))], axis=0) < derrota.LIBRE_MN
        return lat, lon, puerto | (derrota.a_costa(lat, lon) >= derrota.MINIMO_MN["altura"])

    @staticmethod
    def _en_ruta(puntos, millas):
        """(lat, lon) de la ruta a esas millas de la salida."""
        m = len(millas)
        k, todas = np.clip((puntos[2] <= millas).sum(0) - 1, 0, len(puntos[0]) - 2), np.arange(m)
        g = (millas - puntos[2][k, todas]) / np.maximum(puntos[2][k + 1, todas] - puntos[2][k, todas], 1e-9)
        return tuple(p[k, todas] + g * (p[k + 1, todas] - p[k, todas]) for p in puntos[:2])

    def sortear(self, n, rng, empuje=None):
        """(lat, lon, segundos desde la primera salida) de `n` paradas posibles, por orden de hora. `empuje(t, lat, lon)`: (este, norte) en nudos."""
        hechas, faltan = [], n
        for _ in range(60):
            m = max(4 * faltan, 2000)
            u, w, f, s, k = rng.random((5, m))
            la, lo, seccion = self._salidas(u)
            cual = rng.integers(0, len(self.destino), m)
            d = np.array(self.destino)[cual]
            la2, lo2 = (d[:, 0] + w[:, None] * (d[:, 1] - d[:, 0])).T
            puntos = self._puntos(seccion, cual, la, lo, la2, lo2, rng.random(m) < self.parte[seccion, cual] if self.pasos else np.zeros(m, bool))
            millas = f * puntos[2][-1]
            sale, nudos = s * (self.salida[1] - self.salida[0]).total_seconds(), self.nudos[0] + k * (self.nudos[1] - self.nudos[0])
            t = sale + millas / nudos * 3600
            if self.gobierno != "gps" and empuje:
                j = t <= (self.tope - self.salida[0]).total_seconds()        # lo demás no ha pasado aún: no hace falta seguirlo
                la, lo, la2, lo2, millas, sale, nudos, t = (x[j] for x in (la, lo, la2, lo2, millas, sale, nudos, t))
                puntos = tuple(x[:, j] for x in puntos)
                if not len(t):
                    continue
                modo = rng.integers(0, 3, len(t)) if self.gobierno == "incierto" else np.full(len(t), FIJO)
                lat, lon, llego = self._navegar(la.copy(), lo.copy(), puntos, nudos, sale, t, empuje, modo, rng.uniform(*CORRIGE_H, len(t)) * 3600,
                                                rng.normal(0, self.desvio / np.sqrt(2 * np.log(2)), (2, len(t))))
                ref = self._en_ruta(puntos, millas)
                lat, lon, t, *ref = (x[~llego] for x in (lat, lon, t, *ref))
            elif len(puntos[0]) == 2:
                lat, lon = la + f * (la2 - la), lo + f * (lo2 - lo)
            else:
                lat, lon = self._en_ruta(puntos, millas)
            if self.gobierno == "gps" or not empuje:
                ref = lat, lon
            if self.desvio and not (self.gobierno != "gps" and empuje):
                # Una fracción de lo navegado, como una estima. 1,1774: de error probable a sigma.
                dlat, dlon = a_geo(*(rng.normal(0, self.desvio / np.sqrt(2 * np.log(2)), (2, m)) * millas), lat, 0.0)
                lat, lon = dlat, lon + dlon
            lat, lon, vale = self._junto_a_costa(lat, lon, ref)
            vale &= (t <= (self.tope - self.salida[0]).total_seconds()) & _mar(lat, lon)
            if self.visto:
                vale &= t >= (self.visto - self.salida[0]).total_seconds()
            hechas.append(np.stack([lat, lon, t])[:, vale][:, :faltan])
            faltan -= hechas[-1].shape[1]
            if not faltan:
                x = np.concatenate(hechas, 1)
                return x[:, np.argsort(x[2], kind="stable")]
        raise ValueError("Travesía: la ruta no pasa por el mar o acaba de salir; revisa la salida y el destino")

    def texto(self):
        """Lo que se supone, en una frase."""
        rango = lambda a, b, u: f"{a:.3g} {u}" if a == b else f"{a:.3g} a {b:.3g} {u}"
        a, b = self.llegada
        return (f"Travesía {f'hacia {len(self.destino)} destinos posibles, a partes iguales, ' if len(self.destino) > 1 else ''}de {rango(*(round(m) for m in self._millas), 'mn')} a {rango(*self.nudos, 'kt')}".replace(".", ",")
                + f". Llegada estimada: {f'entre el {a:%d/%m %H:%M} y el {b:%d/%m %H:%M}' if a != b else f'el {a:%d/%m %H:%M}'} UTC"
                + f". Punto de parada desconocido: igual probabilidad en toda la derrota navegada {f'entre el {self.visto:%d/%m %H:%M} y' if self.visto else 'antes d'}el {self.fin:%d/%m %H:%M} UTC, con deriva desde ese punto"
                + (f". Ruta desconocida; {self._reparto()}" if self.pasos else "")
                + {"": "", "cabotaje": ". Embarcación menor, en navegación costera: bordea a la vista de la costa", "altura": ". Buque: a más de una milla de la costa, salvo al entrar y salir de puerto"}[self.navega]
                + {"rumbo": ". Gobierno a rumbo fijo, con abatimiento y deriva durante la navegación", "gps": ". Gobierno con GPS, ceñido a la ruta",
                   "incierto": ". Modo de gobierno desconocido; hipótesis a partes iguales: rumbo sin corrección, corrección cada varias horas o rumbo hasta avistar un faro"}[self.gobierno]
                + (f". Desvío de la ruta, {self.desvio * 100:.0f} % de lo navegado" if self.desvio else ""))
