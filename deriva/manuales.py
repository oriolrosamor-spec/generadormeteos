"""Registro de las tablas de los manuales: cuál se usa, dónde, y cuál no y por qué. Sin sus valores, que tienen derechos de autor.

Una prueba comprueba que no falta ninguna y que lo que se dice en uso está de verdad en el código.
Estados: «en uso»; «en los datos» (ya la traen los modelos o la tabla de OpenDrift); «consulta» (se avisa, no cambia el cálculo); «pendiente»; «no aplica».
"""
IAMSAR = "IAMSAR II (ed. 2025), apéndice N"
MANUAL = "Manual SAR, vol. II (ed. 2025)"

# (manual, tabla, qué es, estado, dónde se usa o por qué no, módulo y lo que hay que encontrar en él)
TABLAS = (
    (IAMSAR, "Figura N-1", "Corriente de arrastre del viento", "en los datos", "La llevan las corrientes de SOCIB, Copernicus y Puertos. Sumarla la contaría dos veces. Con corriente escrita a mano, tiene que ser la total", None),
    (IAMSAR, "Figura N-2", "Abatimiento de balsas y personas en el agua", "en los datos", "Tabla de Allen y Plourde de OpenDrift, la misma fuente", ("objetos", "PIW-1")),
    (IAMSAR, "Figura N-3", "Abatimiento de embarcaciones", "en los datos", "Tabla de Allen y Plourde de OpenDrift, la misma fuente", ("objetos", "SAILBOAT-1")),
    (IAMSAR, "Cuadro N-1", "Error según el medio de navegación", "en uso", "Error de la posición: GPS, radar, visual y astronómica. Los de radiofaro, LORAN, INS, VOR y TACAN se escriben a mano", ("caso", "ERROR_NAVEGACION")),
    (IAMSAR, "Cuadro N-2", "Error si no se sabe cómo navegaba", "en uso", "Opción «No se sabe» en Navegación, para embarcación y para buque. El de bimotor se escribe a mano", ("caso", "desconocida_buque")),
    (IAMSAR, "Cuadro N-3", "Error de la navegación a estima", "en uso", "15 % en embarcaciones y 5 % en buques", ("parametros", "error_estima")),
    (IAMSAR, "Cuadro N-4", "Ancho de barrido desde buque", "en uso", "Unidades de superficie, por objeto, eslora y visibilidad", ("tablas", '"buque"')),
    (IAMSAR, "Cuadro N-5", "Ancho de barrido desde helicóptero", "en uso", "Por objeto, altura y visibilidad; con chaleco a 150 m o menos, ×4", ("tablas", '"helicoptero"')),
    (IAMSAR, "Cuadro N-6", "Ancho de barrido desde avión", "en uso", "Por objeto, altura y visibilidad; con chaleco a 150 m o menos, ×4", ("tablas", '"avion"')),
    (IAMSAR, "Cuadro N-7", "Corrección por viento y mar", "en uso", "Ancho de barrido de todas las unidades", ("despliegue", "def factor_meteo")),
    (IAMSAR, "Cuadro N-8", "Corrección por velocidad de la aeronave", "en uso", "Ancho de barrido de las aeronaves", ("tablas", "def factor_velocidad")),
    (IAMSAR, "Cuadro N-9", "Ancho de barrido en tierra", "no aplica", "Búsqueda terrestre: GARBÍ solo despliega en la mar", None),
    (IAMSAR, "Cuadro N-10", "Corrección por vegetación y relieve", "no aplica", "Búsqueda terrestre", None),
    (IAMSAR, "Cuadro N-11", "Altura de vuelo recomendada", "consulta", "Aviso si la altura de la aeronave no es la recomendada para una persona en el agua o una balsa", ("despliegue", "ALTURA_RECOMENDADA")),
    (IAMSAR, "Cuadro N-12", "Distancia al horizonte", "en uso", "Aviso si el horizonte queda por debajo del barrido", ("unidades", "def horizonte_mn")),
    (IAMSAR, "Figura N-13", "Frío por viento", "consulta", "En pantalla y en los informes", ("supervivencia", "frio")),
    (IAMSAR, "Figura N-14", "Supervivencia según la temperatura del agua", "consulta", "En pantalla y en los informes. No fija el fin de la búsqueda", ("supervivencia", "N-14")),
    (MANUAL, "Tabla 4-2", "Factores de seguridad", "en uso", "Área IAMSAR, según el número de búsqueda", ("caso", "FACTORES_SEGURIDAD")),
    (MANUAL, "Tabla 4-3", "Ancho de barrido visual", "en uso", "Igual que los cuadros N-4 a N-6", ("tablas", "def barrido")),
    (MANUAL, "Tabla 4-4", "Corrección por tiempo", "en uso", "Igual que el cuadro N-7", ("despliegue", "Tabla 4-4")),
    (MANUAL, "Tabla 4-5", "Corrección por velocidad", "en uso", "Igual que el cuadro N-8", ("tablas", "def factor_velocidad")),
    (MANUAL, "Figuras 4-30 a 4-32", "Factor óptimo de búsqueda", "en uso", "Tamaño de la zona, buscando directamente el rectángulo con más POS", ("tamano", "def optima")),
    (MANUAL, "Figura 4-37", "POD según la cobertura", "en uso", "POD de cada unidad, en condiciones ideales y normales", ("despliegue", "def pod")),
    (MANUAL, "Figuras 4-38 a 4-46", "Método costero y retraso en la derrota", "no aplica", "Métodos a mano: los sustituye la simulación, con salida incierta, derrota y costa", None),
    (MANUAL, "Tabla 5-1", "Altitudes de búsqueda", "consulta", "Igual que el cuadro N-11", ("despliegue", "ALTURA_RECOMENDADA")),
    (MANUAL, "Tabla 5-2", "Ejemplo de cobertura repetida", "en uso", "Búsquedas repetidas: la POD acumulada se calcula sobre las mismas partículas", ("buscado", "def ")),
    (MANUAL, "Tabla 5-3", "Tramos del cuadrado expansivo", "en uso", "Se calculan con la geometría del patrón", ("patrones", "5.6.21")),
    (MANUAL, "Tabla 5-4", "Búsqueda por sectores", "en uso", "Se calcula con la geometría del patrón", ("patrones", "5.6.30")),
    (MANUAL, "Tabla 5-5", "Separación para buscar una radiobaliza", "pendiente", "Falta el patrón de aeronave a la escucha de una radiobaliza sin posición", None),
    (MANUAL, "Tabla 5-6", "Horizonte radar", "pendiente", "Falta la búsqueda por radar: los anchos de barrido son visuales y de día", None),
)
FALTAN = ("Los demás apéndices del IAMSAR II: a GARBÍ solo ha llegado el N", "Anchos de barrido de noche, con FLIR, con gafas de visión nocturna o con radar: no vienen en estas tablas")


def registro():
    return {"tablas": [dict(zip(("manual", "tabla", "que", "estado", "donde"), x)) for x in TABLAS], "faltan": FALTAN}


# ---------- Consulta ----------
# Hojas con diseño propio. Los valores de los cuadros salen del fichero privado: sin él, solo las que se calculan.
_FILA = {"persona": "Persona en el agua"} | {f"balsa{n}": f"Balsa de {n} {'persona' if n == 1 else 'personas'}" for n in (1, 4, 6, 8, 10, 15, 20, 25)}
_FILA |= {f"barco{n}": f"Embarcación de {n} m" for n in (7, 12, 24)} | {"barco5": "Embarcación de menos de 5 m", "buque": "Buque de más de 27 m", "buque46": "Buque de 27 a 46 m", "buque91": "Buque de 46 a 91 m", "buquemas": "Buque de más de 91 m"}
_FILA |= {f"motor{n}": f"Motora de {n} m" for n in (6, 10, 16, 24)} | {"motor5": "Motora de menos de 5 m", "motor8": "Motora de menos de 8 m", "vela8": "Velero de 8 m"} | {f"vela{n}": f"Velero de {n} m" for n in (5, 12, 15, 21, 25)}


def _hoja(clave, grupo, titulo, tabla, filas, columnas, valores, eje="", unidad="", nota="", variante=None, tono=True):
    return dict(clave=clave, grupo=grupo, titulo=titulo, tabla=tabla, filas=filas, columnas=columnas, valores=valores, eje=eje, unidad=unidad, nota=nota, variante=variante, tono=tono)


def consulta():
    """Las hojas que se pueden consultar: [{clave, grupo, titulo, tabla, filas, columnas, valores, eje, unidad, nota, variante, tono}]."""
    from . import tablas
    from .caso import FACTORES_SEGURIDAD
    from .despliegue import factor_meteo, pod
    from .unidades import horizonte_mn
    d, hojas = tablas.leer(), []
    nombre = lambda k: _FILA.get(k, k)
    de = lambda t: t.values() and [list(v) for k, v in t.items() if k != "kt"]
    barre, pos = "Ancho de barrido", "Error de posición"
    if d:
        mn = lambda v: [f"{x:g} mn" for x in v]
        visual = "Búsqueda visual y de día. Antes de usarlo: corrección por viento y mar, por velocidad si es aeronave, y por fatiga."
        for clave, t in (("helicoptero", "Cuadro N-5"), ("avion", "Cuadro N-6")):
            for m, x in d[clave].items():
                hojas.append(_hoja(f"{clave}{m}", barre, f"Ancho de barrido desde {'helicóptero' if clave == 'helicoptero' else 'avión'}", t, list(map(nombre, x)), mn(d["visibilidad_mn"]["aerea"]), de(x), "Visibilidad", "mn",
                                   visual + (" Persona con chaleco, a esta altura: multiplicar por 4." if m == "150" else ""), f"{m} m"))
        hojas.append(_hoja("buque", barre, "Ancho de barrido desde buque", "Cuadro N-4", list(map(nombre, d["buque"])), mn(d["visibilidad_mn"]["buque"]), de(d["buque"]), "Visibilidad", "mn",
                           visual + " Es para buques mercantes: desde una salvamar, con los ojos más bajos, se ve menos."))
        for clave, v in (("helicoptero", "Helicóptero"), ("avion", "Avión")):
            x = d["velocidad"][clave]
            hojas.append(_hoja("v" + clave, "Correcciones", "Por velocidad de la aeronave", "Cuadro N-8", [nombre(k) for k in x if k != "kt"], [f"{k} kt" for k in x["kt"]], de(x), "Velocidad de búsqueda", "", "Factor por el que se multiplica el ancho de barrido.", v))
    hojas.append(_hoja("mar", "Correcciones", "Por viento y mar", "Cuadro N-7", ["Hasta 15 kt y 1 m", "15 a 25 kt o 1 a 1,5 m", "Más de 25 kt o 1,5 m"], ["Persona, balsa o menos de 10 m", "Otros objetos"],
                       [[factor_meteo(v, p) for p in (True, False)] for v in (10, 20, 30)], "", "", "Manda lo peor de los dos, viento u ola. Factor por el que se multiplica el ancho de barrido."))
    if m := d and d.get("mas"):
        n = m["navegacion"]
        hojas.append(_hoja("navegacion", pos, "Según el medio de navegación", "Cuadro N-1", n["filas"], n["columnas"], n["valores"], nota="La visual y la astronómica, al alza según las circunstancias.", tono=False))
        for clave, titulo, t, nota in (("desconocida", "Si no se sabe cómo navegaba", "Cuadro N-2", ""), ("estima", "Navegación a estima", "Cuadro N-3", "Se suma al error de la última situación.")):
            hojas.append(_hoja(clave, pos, titulo, t, m[clave]["filas"], m[clave]["columnas"], m[clave]["valores"], nota=nota, tono=False))
        hojas.append(_hoja("alturas", "Vuelo", "Altura de búsqueda recomendada", "Cuadro N-11", m["alturas"]["filas"], m["alturas"]["columnas"], m["alturas"]["valores"], tono=False))
    pies = (200, 500, 1000, 1500, 2000, 3000, 5000, 10000)
    hojas.append(_hoja("horizonte", "Vuelo", "Distancia al horizonte", "Cuadro N-12", [f"{p:,} ft · {p * 0.3048:.0f} m".replace(",", ".") for p in pies], ["Horizonte"], [[round(horizonte_mn(p * 0.3048), 0)] for p in pies], "", "mn", "Calculada con la fórmula."))
    hojas.append(_hoja("seguridad", "Zona y detección", "Factor de seguridad del área", "Manual SAR, tabla 4-2", [f"Búsqueda {i}.ª" for i in range(1, 6)], ["fs"], [[v] for v in FACTORES_SEGURIDAD], nota="Radio del área: error total por fs."))
    c = (0.25, 0.5, 0.75, 1, 1.25, 1.5, 2)
    hojas.append(_hoja("pod", "Zona y detección", "POD según la cobertura", "Manual SAR, figura 4-37", [f"C = {x:g}".replace(".", ",") for x in c], ["Ideal", "Normal"], [[round(100 * pod(x, i)) for i in (True, False)] for x in c], "Condiciones", "%",
                       "Cobertura: ancho de barrido entre separación de trayectorias. Calculada con la fórmula."))
    if d and d.get("supervivencia"):
        x = d["supervivencia"]
        hojas.append(_hoja("supervivencia", "Supervivencia", "En el agua, con ropa normal", "Figura N-14", [f"{t:g} °C".replace(".", ",") for t in x["agua_c"]], ["Límite realista"], [[v] for v in x["horas"]], "", "h", "No es un tiempo de búsqueda recomendado. No vale con traje."))
    if d and d.get("frio"):
        x = d["frio"]
        hojas.append(_hoja("frio", "Supervivencia", "Frío por viento", "Figura N-13", [f"{v:g} kt" for v in x["viento_kt"]], [f"{t:g} °C" for t in x["aire_c"]], [[("Bajo", "Medio", "Alto")[v] for v in f] for f in x["peligro"]], "Temperatura del aire", "", "Peligro de congelación para quien va seco y abrigado."))
    if m:
        for k, v in m["tierra"]["valores"].items():
            hojas.append(_hoja("tierra" + k, "En tierra", "Ancho de barrido en tierra", "Cuadro N-9", m["tierra"]["alturas"], m["tierra"]["columnas"], v, "Visibilidad", "mn", "Solo consulta: GARBÍ no planifica búsquedas en tierra.", k))
        t = m["terreno"]
        hojas.append(_hoja("terreno", "En tierra", "Corrección por vegetación y relieve", "Cuadro N-10", t["filas"], t["columnas"], t["valores"], nota="Solo consulta. Factor por el que se multiplica el ancho de barrido en tierra."))
    return hojas
