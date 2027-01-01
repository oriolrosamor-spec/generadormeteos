"""¿Conviene bajar la fuerza a la mezcla de corrientes? Boyas a la deriva de 2026: el factor se ajusta en unas fechas y se prueba en las otras."""
import os
import numpy as np
V = os.path.join(os.environ["DERIVA_VALIDACION"], "")
n, M = np.load(V + "contraste.npz"), np.load(V + "medsea.npz")["M"]
T, R, C, S = (n[k] for k in "TRCS")
ok = np.isfinite(C) & np.isfinite(S) & np.isfinite(M) & np.isfinite(R) & (T > 1.7e9)
t, r, dia = T[ok], R[ok], (T[ok] // 86400).astype(int)
fuentes = {"SOCIB": C[ok], "MEDSEA": M[ok], "mezcla": (C[ok] + S[ok] + M[ok]) / 3}
bloque = (dia - dia.min()) // 7
print(len(r), "tramos,", len(set(dia)), "días,", len(set(bloque)), "semanas")
K = np.arange(0, 1.45, .05)
for q, c in fuentes.items():
    pr = np.zeros(len(r))
    for b in set(bloque):
        f = bloque != b
        pr[bloque == b] = K[np.argmin([np.mean(abs(r[f] - k * c[f])) for k in K])]
    e0, e1 = abs(r - c), abs(r - pr * c)
    g, sem = np.random.default_rng(0), [np.flatnonzero(bloque == b) for b in set(bloque)]
    dif = [np.mean((e0 - e1)[np.concatenate([sem[i] for i in g.integers(0, len(sem), len(sem))])]) for _ in range(2000)]
    print(f"{q:8} factor {pr.min():.2f}-{pr.max():.2f} | error medio {e0.mean():.3f} -> {e1.mean():.3f} kt, mediano {np.median(e0):.3f} -> {np.median(e1):.3f} | acierta {np.mean(e0 <= .3):.1%} -> {np.mean(e1 <= .3):.1%} | mejora {e0.mean() - e1.mean():.3f} [{np.percentile(dif, 2.5):.3f} a {np.percentile(dif, 97.5):.3f}]")

def prueba(nombre, t, r, cs, pesos):
    """Pesos ajustados sin la semana que se prueba, frente a la media a partes iguales."""
    sem = ((t - t.min()) // (7 * 86400)).astype(int); pr, elegidos = np.zeros(len(r), complex), []
    for b in set(sem):
        f = sem != b
        w = min(pesos, key=lambda w: np.mean(abs(r[f] - sum(a * c[f] for a, c in zip(w, cs))))); elegidos.append(w)
        pr[~f] = sum(a * c[~f] for a, c in zip(w, cs))
    m = sum(cs) / len(cs); e0, e1 = abs(r - m), abs(r - pr); g, gr = np.random.default_rng(0), [np.flatnonzero(sem == b) for b in set(sem)]
    dif = [np.mean((e0 - e1)[np.concatenate([gr[i] for i in g.integers(0, len(gr), len(gr))])]) for _ in range(1000)]
    w = np.mean(elegidos, 0)
    print(f"{nombre:30} n={len(r):4} semanas {len(gr):2} pesos {' '.join(f'{x:.2f}' for x in w)} | error medio {e0.mean():.3f} -> {e1.mean():.3f} | acierta {np.mean(e0 <= .3):.1%} -> {np.mean(e1 <= .3):.1%} | mejora {np.mean(e0 - e1):.3f} [{np.percentile(dif, 2.5):.3f} a {np.percentile(dif, 97.5):.3f}]")


print("\nPesos libres de cada modelo")
g1 = np.arange(0, 1.01, .1); i = fuentes["SOCIB"], S[ok], fuentes["MEDSEA"]
prueba("SOCIB, SMOC y MEDSEA", t, r, i, [(a, b, c) for a in g1 for b in g1 for c in g1 if .4 <= a + b + c <= 1.2])
prueba("SMOC y MEDSEA", t, r, i[1:], [(a, b) for a in g1 for b in g1 if .4 <= a + b <= 1.2])
prueba("SOCIB y MEDSEA", t, r, (i[0], i[2]), [(a, b) for a in g1 for b in g1 if .4 <= a + b <= 1.2])
for ano in range(2014, 2027):
    q = np.isfinite(C) & np.isfinite(R) & (T.astype("datetime64[s]").astype("datetime64[Y]").astype(int) + 1970 == ano)
    if q.sum() > 50:
        prueba(f"SOCIB sola, {ano}", T[q], R[q], (C[q],), [(k,) for k in K])
