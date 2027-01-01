"""¿Corrige la boya el viento previsto? Lo que falló el modelo en las últimas 6 h se resta, perdiendo fuerza con las horas. En la misma boya y en otra próxima."""
import sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np
from w2_base import KS, base, pares
TRAMOS = ((1, 3), (4, 6), (7, 12), (13, 24), (25, 48))
B, P = base(), pares()
med = {b: dict(zip(B[b][0].tolist(), B[b][1])) for b in B}
print("Previsiones de las 00 y las 12; caso 6 h después de la pasada. Error medio en nudos, sin corregir -> corregido")
for donde in B:
    for boya in B:
        p, q = ({(int(x[1].real), int(x[0].real)): x for x in P[z]} for z in (donde, boya))
        filas = []
        for h0 in sorted({k[0] for k in p}):
            previas = [(med[boya][h0 + h], q[h0, h][3]) for h in range(1, 7) if h0 + h in med[boya] and (h0, h) in q and np.isfinite(q[h0, h][3])]
            if len(previas) < 3:
                continue
            fallo = np.mean([a - m for a, m in previas])
            filas += [(h0, h - 6, p[h0, h][2], p[h0, h][3], fallo) for h in range(7, 49) if (h0, h) in p and np.isfinite(p[h0, h][3])]
        if not filas:
            continue
        x = np.array(filas); d, r, m, f = x[:, 1].real, x[:, 2], x[:, 3], x[:, 4]; sem = (x[:, 0].real // 168).astype(int)
        mejor, pr = [], np.zeros(len(x), complex)
        for s in set(sem):
            a = sem != s
            t, g = min(((t, g) for t in (3, 6, 12, 24, 48) for g in (0, .25, .5, .75, 1)), key=lambda v: np.mean(abs(r[a] - m[a] - v[1] * np.exp(-d[a] / v[0]) * f[a])))
            mejor.append((t, g)); pr[sem == s] = (m + g * np.exp(-d / t) * f)[sem == s]
        t, g = max(set(mejor), key=mejor.count)
        print(f"{donde:13} con {boya:13} n={len(x):5} memoria {t:2} h peso {g:.2f} | " + " | ".join(f"{a}-{b} h {abs(r - m)[(d >= a) & (d <= b)].mean():.2f}->{abs(r - pr)[(d >= a) & (d <= b)].mean():.2f}" for a, b in TRAMOS if ((d >= a) & (d <= b)).any()))
