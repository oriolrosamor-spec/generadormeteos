"""El motor con SOCIB sola, a toda su fuerza y a la mitad, en las salidas de correr.py. Uso: x3_fuerza_motor.py parte de."""
import sys, pickle, warnings
warnings.filterwarnings("ignore")
sys.path.insert(0, str(__import__("pathlib").Path(__file__).resolve().parent))
from campos import *
from correr import campo
from dataclasses import replace
from datetime import timedelta, timezone
from deriva.caso import Ajustes, Caso
from deriva.motor import calcular
from deriva.unidades import distancia


def uno(c):
    n, t, ps = c
    d = t.replace(hour=0); w, co = campo(d, "v"), campo(d, "c"); o = []
    if not co.cubre(t + timedelta(hours=49)) or not w.cubre(t + timedelta(hours=49)):
        return o
    for k in (1, .5):
        r = calcular(Caso(*map(float, ps[0]), t.replace(tzinfo=timezone.utc), ("boya de deriva",), w, replace(co, u=co.u * k, v=co.v * k), ajustes=Ajustes(horizontes_h=(6, 12, 24, 48), particulas=1000)))
        for h, p in zip(r.horizontes, ps[1:]):
            p = tuple(map(float, p)); a, b = np.array([p[0]]), np.array([p[1]]); z = next(iter(h.iamsar.values()))["zona"]
            o.append((k, h.horas, t, distancia((p, (h.amplia.lat, h.amplia.lon))), *(bool(x.contiene(a, b)[0]) for x in (h.amplia, h.prioritaria, z)), *(x.area_mn2 for x in (h.amplia, h.prioritaria, z))))
    return o


if __name__ == "__main__":
    if len(sys.argv) > 1:
        i, de = map(int, sys.argv[1:]); cs = [c for c in casos() if all(os.path.exists(V + f"{q}_{c[1]:%Y%m%d}.npz") for q in "cv")][i::de]
        pickle.dump([x for c in cs for x in uno(c)], open(V + f"fuerza_{i}.pkl", "wb"))
    else:
        R = [x for f in sorted(__import__("glob").glob(V + "fuerza_*.pkl")) for x in pickle.load(open(f, "rb"))]
        for y in (2018, 2023, 2026):
            for h in (6, 12, 24, 48):
                for k in (1, .5):
                    x = np.array([q[3:] for q in R if q[0] == k and q[1] == h and q[2].year == y], float)
                    print(f"{y} +{h:2} h ×{k:<3} n={len(x):3} centro {np.median(x[:, 0]):5.1f} (medio {x[:, 0].mean():5.1f}, 9 de 10 {np.percentile(x[:, 0], 90):5.1f}) | amplia {x[:, 1].mean():.0%} {np.median(x[:, 4]):5.0f} mn² | prioritaria {x[:, 2].mean():.0%} {np.median(x[:, 5]):4.0f} | IAMSAR {x[:, 3].mean():.0%} {np.median(x[:, 6]):5.0f}")
