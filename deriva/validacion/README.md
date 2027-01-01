# Validación con boyas reales

El motor frente a 45 boyas de superficie (CARTHE y HEREON, siguen el agua del primer medio metro) en Baleares: 2018, 2023 y 2026.
Son 370 salidas en 57 fechas, a las 06 UTC, con el objeto «boya de deriva» y los ajustes por defecto (3000 partículas).

| | +6 h | +12 h | +24 h | +48 h |
|---|---|---|---|---|
| Boya dentro de la zona amplia (90 %), antes (error fijo de 0,3 nudos) | 78 % | 86 % | 94 % | 97 % |
| Boya dentro de la zona amplia, ahora (0,4 nudos, memoria de 8 h) | 86 % | 90 % | 91 % | 87 % |
| Boya dentro de la prioritaria (50 %), antes | 40 % | 49 % | 63 % | 68 % |
| Boya dentro de la prioritaria, ahora | 53 % | 54 % | 54 % | 50 % |
| Superficie mediana de la amplia, antes y ahora (mn²) | 36 y 51 | 142 y 168 | 567 y 468 | 2276 y 1152 |
| Boya dentro del área IAMSAR, antes (solo 1/8 de la deriva) | 2 % | 2 % | 5 % | 5 % |
| Boya dentro del área IAMSAR, ahora (mínimo 0,3 nudos por hora) | 51 % | 65 % | 73 % | 76 % |
| Error mediano del centro (mn) | 2,2 | 3,6 | 6,2 | 10,3 |
| Error si se supone que no se mueve (mn) | 2,1 | 3,3 | 5,4 | 9,9 |

![Aciertos](2_aciertos.png)
![Casos](3_casos.png)
![Modelos](4_modelos.png)

## Qué se concluye

- La zona Monte Carlo cumple lo que promete, 50 y 90 %, con pocos puntos de diferencia en los cuatro plazos: ver «Tamaño de la zona».
- El área IAMSAR con `error_deriva` = 1/8 a secas se quedaba muy pequeña. Desde esta validación, De nunca baja de `minimo_deriva_kt` por hora.
  Los 0,3 nudos eran entonces el valor por defecto del Monte Carlo: no se ajustaron a estas boyas. La fórmula `sarmap` sigue sin ese mínimo.
- El centro previsto no mejora a la última posición. Un círculo de la misma superficie puesto en ella acierta igual.
- SOCIB, SMOC y HYCOM fallan parecido (0,33 a 0,39 nudos). Promediar dos ayuda un poco. El radar HF de Ibiza falla 0,16 donde llega.

## Radar HF de Ibiza

![Radar](5_radar.png)

Error mediano del centro, en millas, con la salida dentro de la zona del radar y calculado con las clases del motor, solo con corriente:

| | +6 h | +12 h | +24 h |
|---|---|---|---|
| **2018, 2023 y 2026** (498 derivas, 21 boyas): solo WMOP | 1,5 | 2,6 | 4,4 |
| Si no se moviera | 1,4 | 2,1 | 3,6 |
| Con radar, previsión | 1,2 | 2,0 | 3,5 |
| Con radar, horas ya medidas | 0,9 | 1,7 | 2,8 |
| **2014** (187 derivas, 9 boyas): solo WMOP | 1,9 | 3,7 | 7,2 |
| Si no se moviera | 1,4 | 2,3 | 4,4 |
| Con radar, previsión | 1,0 | 1,9 | 3,7 |
| Con radar, horas ya medidas | 0,8 | 1,6 | 3,0 |

- El método se eligió entre una docena con las boyas de 2018, 2023 y 2026; las de 2014 no se usaron para elegir.
- La mejora sobre WMOP a +24 h es clara en los dos grupos (margen del 95 %, por días). Sobre no moverse, solo lo es en 2014 y con horas ya medidas.
- Con los mismos ajustes de error, las zonas también contienen más veces la boya: ver «Tamaño de la zona».

## Acierto de la corriente

Medida en el mismo sitio, en tramos de 3 h. Acierta si falla 0,3 nudos o menos; el rumbo, si se desvía menos de 45° y la boya iba a más de 0,2 nudos.

| | Medidas | Acierta | Acierta el rumbo |
|---|---|---|---|
| Radar de Ibiza | 460 | 78 % | 69 % |
| WMOP, en esas mismas medidas | 460 | 54 % | 40 % |
| SMOC, primavera de 2026 | 1559 | 44 % | 55 % |
| WMOP, en esas mismas medidas | 1559 | 42 % | 54 % |
| WMOP, todas | 5640 | 37 % | 50 % |

## Semáforo de la corriente

Qué anuncia que un dato va a fallar (correlación de rangos con el error; entre corchetes, margen del 95 % por fechas):

| Factor | Correlación | Se usa |
|---|---|---|
| Desvío respecto al radar | 0,56 [0,39 a 0,72] | Sí |
| Diferencia con SMOC | 0,33 [0,23 a 0,41] | Sí |
| Fuerza de la corriente prevista | 0,29 [0,20 a 0,38] | No: anuncia menos que los dos anteriores |
| Distancia a la costa | 0,12 [0,04 a 0,21] | No: poco |
| Viento | 0,09 [0,04 a 0,13] | No: poco |
| Horas de previsión, hasta 48 | 0,01 [-0,06 a 0,07] | No |

Acierto (falla 0,3 nudos o menos) según lo que se aparta, en porcentaje:

| Se aparta (kt) | menos de 0,2 | 0,2 a 0,3 | 0,3 a 0,4 | más de 0,4 |
|---|---|---|---|---|
| WMOP, por su diferencia con SMOC (2026, 99 casos) | 47 | 51 | 42 | 25 |
| WMOP, por su diferencia con HYCOM (2023, 151 casos) | 48 | 50 | 36 | 24 |
| WMOP, 24 h siguientes a su desvío del radar (2018 a 2026, 497 casos) | 71 | 55 | 45 | 34 |
| Lo mismo en 2014 (187 casos) | 86 | 75 | 51 | 24 |
| Corregido con radar, 24 h siguientes (2018 a 2026) | 75 | 71 | 66 | 45 |
| Lo mismo en 2014 | 80 | 82 | 83 | 67 |

El motor usa la media de los grupos, ponderada por casos. Para ECMWF y para SMOC con radar se aplica la misma escala sin haberla medido.
Muchos casos comparten día: son 18 fechas con SMOC, 14 con HYCOM, y 38 y 10 días con radar.

## Tamaño de la zona

![Zonas](6_zonas.png)
![Antes y ahora](7_memoria.png)

**Con radar**, sin viento, con 1000 partículas y todavía con el error fijo de 0,3 nudos, la boya cae dentro de la zona (%), con la misma superficie:

| | +6 h | +12 h | +24 h |
|---|---|---|---|
| IAMSAR, 2018 a 2026 (498 derivas): solo WMOP → con radar | 74 → 87 | 88 → 94 | 91 → 96 |
| IAMSAR, 2014 (187 derivas) | 56 → 95 | 61 → 97 | 63 → 95 |
| Amplia, 2018 a 2026 | 96 → 97 | 98 → 98 | 99 → 99 |
| Amplia, 2014 | 85 → 100 | 90 → 100 | 93 → 100 |

**Según la calidad del dato: no compensa.** Con el semáforo en rojo la zona amplia falla más (a +6 h contiene el 61-62 %, frente al
86-95 % en las demás), pero repartir la misma superficie según la calidad da lo mismo que dar a todos la misma zona: 74 y 73 % a +6 h, 86 y 84 % a +12 h,
95 y 95 % a +24 h (ajustado en 2026, probado en 2023; al revés sale igual). No está en el motor.

**Según el tiempo: sí.** La zona amplia se queda corta a +6 h y sobra desde +24 h, porque el motor suponía un error que empuja siempre
hacia el mismo lado. Uno que pierde la memoria en unas 8 h (margen del 90 %: 6 a 12) y de 0,4 nudos (0,36 a 0,50) lo corrige.
Antes de ponerlo, estimado escalando las zonas, ajustado con 2026 y probado con los otros años:

| Zona amplia | +6 h | +12 h | +24 h | +48 h |
|---|---|---|---|---|
| Error fijo | 77 %, 36 mn² | 86 %, 143 mn² | 93 %, 575 mn² | 96 %, 2320 mn² |
| Error con memoria | 85 %, 51 mn² | 89 %, 163 mn² | 91 %, 466 mn² | 86 %, 1146 mn² |

**Está en el motor** (`memoria_corriente_h`; con 0, el error fijo de antes). Repetidas las 370 derivas, sale lo que dice la primera tabla.
Los valores por defecto se eligieron con esas mismas boyas; la prueba entre años de arriba es la que dice cómo irá con otras.

- El área IAMSAR no lo usa: con memoria contendría la boya el 60 % de las veces a +48 h, no el 76 %. Conserva su mínimo de 0,3 nudos por hora.
- Más allá de +48 h no hay con qué comprobarlo, y a ese plazo la amplia ya contiene algo menos del 90 %.
- El error del viento no se puede ajustar aquí: una boya de superficie apenas lo nota. Sale de las boyas fijas.

## MEDSEA frente a las boyas a la deriva

1558 tramos de 3 h de abril a junio de 2026, los mismos para todos (`m1_medsea.py`). Acierta si falla 0,3 nudos o menos.

| | Error mediano (kt) | Acierto |
|---|---|---|
| SOCIB | 0,34 | 42 % |
| SMOC | 0,33 | 44 % |
| **MEDSEA** | **0,29** | **52 %** |
| Media de SOCIB y MEDSEA | 0,28 | 56 % |
| Media de los tres | 0,27 | 59 % |
| Suponer que no hay corriente | 0,34 | 43 % |
| Donde mide el radar (312 tramos): radar / MEDSEA / SOCIB | 0,16 / 0,25 / 0,30 | 79 / 62 / 51 % |

- MEDSEA gana a los otros dos en cada uno de los tres meses. Es una sola primavera, sin otoño ni invierno.
- No es una comparación del todo pareja: de MEDSEA y SMOC se usa su serie final, ya corregida con datos; de SOCIB, previsiones de 0 a 45 h.
  Falta medir cuánto pierde MEDSEA como previsión.
- El color de MEDSEA en el semáforo sale de estos mismos tramos: 62, 58, 41 y 28 % según difiera de SOCIB hasta 0,3, 0,4, 0,6 nudos o más.

### Combinar las corrientes

El motor con SOCIB solo y con la mezcla, en 50 de las 99 salidas de 2026, con 1000 partículas (`m2_combinar.py`). Boya dentro de la zona:

| | +6 h | +12 h | +24 h | +48 h |
|---|---|---|---|---|
| Del centro a la boya (mn), SOCIB / mezcla | 2,1 / 1,7 | 3,4 / 2,8 | 5,8 / 4,8 | 10,6 / 8,4 |
| Zona amplia, SOCIB / mezcla | 90 / 98 % | 88 / 98 % | 90 / 94 % | 88 / 96 % |
| Zona prioritaria, SOCIB / mezcla | 58 / 82 % | 60 / 80 % | 50 / 74 % | 54 / 66 % |
| Área IAMSAR, SOCIB / mezcla | 52 / 90 % | 66 / 96 % | 70 / 92 % | 72 / 98 % |
| Superficie de la amplia (mn²), SOCIB / mezcla | 48 / 58 | 166 / 194 | 473 / 541 | 1138 / 1388 |
| Superficie IAMSAR (mn²), SOCIB / mezcla | 16 / 32 | 63 / 122 | 251 / 441 | 1004 / 1811 |

- La amplia crece un 15-20 %; el área IAMSAR, casi el doble, porque encierra los dátums de las tres corrientes.
- Añadir ECMWF no acerca el centro ni contiene más: se queda de reserva.
- Con la mezcla, la prioritaria contiene la boya más del 50 % que promete: los errores se ajustaron con SOCIB solo y se podrían recortar.
- Vale el mismo aviso: MEDSEA y SMOC van con su serie final, no con la previsión que habría aquel día.

### HYCOM no entra

En 602 tramos de 2026 donde están los cuatro (`n5_hycom.py`, 21 días): SOCIB 45 %, SMOC 37 %, MEDSEA 49 %, HYCOM 47 %. Los tres juntos aciertan el
58,3 % y los cuatro, el 57,6 %: diferencia de -0,7 puntos (margen del 95 %, por días: -3,3 a 1,8). Añadirlo no mejora la mezcla.

## Radares del Ebro y de Cataluña, y boyas de Puertos del Estado

**Radares** (`n1_radares.py`, `n3_ebro_medsea.py`), en los tramos de las boyas a la deriva que caen dentro. Acierta si falla 0,3 nudos o menos.

| | Tramos | Radar | SOCIB | MEDSEA |
|---|---|---|---|---|
| Delta del Ebro, 2023 | 376 | 55 % | 44 % | 36 % (reanálisis) |
| Delta del Ebro, junio de 2026 | 20 | 35 % | 35 % | 55 % |
| Cataluña, junio de 2026 | 13 | 77 % | 23 % | 8 % |

Proyectado hacia delante como el de Ibiza, el del Ebro falla más que los modelos (SOCIB y MEDSEA juntos, unos 280 tramos):

| | +0 h | +6 h | +12 h | +24 h | +36 h |
|---|---|---|---|---|---|
| Modelos | 47 % | 47 % | 47 % | 47 % | 44 % |
| Radar proyectado | 39 % | 32 % | 31 % | 27 % | 22 % |
| Mitad y mitad | 47 % | 41 % | 41 % | 38 % | 36 % |

Por eso el del Ebro solo contrasta y no toca el cálculo. El de Cataluña, igual: 13 tramos no bastan para fiarse. El de Ibiza sigue corrigiendo.

**Boyas** (`n2_boyas.py`), del 1 al 24 de diciembre de 2026. Viento pasado a 10 m; acertar es fallar 5 nudos o menos. Corriente a 3 m; 0,3 o menos.

| Boya | Viento: AROME / ECMWF | Corriente: MEDSEA / SMOC |
|---|---|---|
| Mahón | 76 / 74 % | 38 / 32 % |
| Dragonera | 77 / 81 % | 41 / 52 % |
| Tarragona | 65 / 69 % | 35 / 21 % |
| Valencia | 68 / 78 % | 32 / 32 % |
| Cabo Begur | 67 / 72 % | 44 / 39 % |
| Villajoyosa | 78 / 68 % | - |
| De SOCIB: canal de Ibiza, bahía de Palma, Porto Colom | 70, 71, 64 / 77, 50, 51 % | - |

- Las de Puertos se comportan como las de SOCIB, con las que se calibró el semáforo del viento: se usan igual.
- Las estaciones de tierra no se usan. En Cabrera, Galfi, Cala Millor, Barbaria y Son Bou miden de 2 a 6 nudos menos que AROME: están abrigadas.
- La corriente de una boya es un punto a 3 m de profundidad: contrasta hasta 25 mn y no cambia el acierto de los modelos.

## Oleaje frente a las boyas

Altura significante de SOCIB SAPO frente a cuatro boyas (Sóller, Porto Colom, Canal de Ibiza y Bahía de Palma), 2025 y 2026:
511 pasadas de las 00 UTC, 30.018 parejas cada 3 h, hasta +60 h.

| | Diferencia media | Error mediano | 9 de cada 10 fallan menos de | Acierta el tramo de la tabla 4-4 |
|---|---|---|---|---|
| Todas | -0,01 m | 0,12 m | 0,46 m | 85 % |
| Primeras 24 h | 0,00 m | 0,12 m | 0,45 m | 86 % |
| De 24 a 48 h | 0,02 m | 0,13 m | 0,49 m | 84 % |

- Con más de 1 m medido acierta el tramo el 62 % de las veces y se queda corto el 25 %. Por eso avisa cuando la ola está a menos de 0,12 m del límite.
- No se corrige: subirla un 10 o un 20 % se queda corta menos veces, pero acierta menos el tramo en conjunto (83 y 80 %).
- **Por qué hacía falta**: en el 13 % de 17.650 horas de 2026 con viento y ola medidos en la misma boya, la ola ponía un factor peor que el viento.
  Ahí, mirando solo el viento, el barrido de una persona o una balsa salía 2,3 veces mayor, de media, que el que permite el manual.

Las otras olas, en las mismas boyas y horas (primeras 24 h, 9.631 parejas de 511 días):

| | Diferencia media | Error mediano | 9 de cada 10 fallan menos de | Acierta el tramo | Con más de 1 m: acierta | se queda corta |
|---|---|---|---|---|---|---|
| SAPO (SOCIB) | 0,00 m | 0,12 m | 0,45 m | 86 % | 65 % | 22 % |
| MEDSEA (Copernicus) | -0,06 m | 0,10 m | 0,35 m | 88 % | 63 % | 31 % |
| MFWAM (Météo-France) | -0,02 m | 0,13 m | 0,45 m | 85 % | 58 % | 29 % |
| Media de SAPO y MEDSEA | -0,03 m | 0,10 m | 0,35 m | 88 % | 66 % | 24 % |

- **La ola de Puertos del Estado es la misma de SAPO**: idéntica en las 46 pasadas comunes. Sirve de copia, no de segunda opinión.
- MEDSEA acierta más el tramo que MFWAM (+3,5 puntos; 95 %: 2,6 a 4,5), así que va antes.
- MEDSEA y MFWAM salen de su archivo, que guarda lo último calculado para cada hora, y SAPO de su previsión: la ventaja de 2 puntos de MEDSEA sobre
  SAPO no es de igual a igual. Por eso, y porque con mar se queda corta más veces, SAPO sigue de principal en Baleares y no se promedian.

## Visibilidad

La de UKMO (10 km) frente a los METAR de siete aeropuertos, del 23 al 31 de diciembre de 2026, 2.800 parejas cada media hora (`v1_visibilidad.py`):

- Medida por debajo de 5 km, 21 veces: el modelo la daba en 1. El modelo la dio 84 veces: acertó en 1. Por debajo de 10 km, 16 de 65 y 16 de 132.
- Por eso GARBÍ no usa ningún modelo para la visibilidad, solo METAR y TAF. Son pocos días, en tierra y casi todos despejados. El acierto del TAF no se ha medido.

## Temperatura del mar

Frente a seis boyas de Puertos del Estado (sensor a 3 m), a mediodía, diez días de febrero, mayo, agosto y octubre de 2026 (`t1_agua.py`):

- En las mismas 204 mediciones, SOCIB falla 0,39 °C de media y Copernicus 0,42. Copernicus cubre todo el Mediterráneo y no tiene sesgo: va primero.
- El peor día, los dos fallan 3,7 °C. Por eso se enseña al lado la boya si está a menos de 40 mn, y se avisa si difieren más de 1,5 °C.
- Peor en mayo (0,55) que en febrero (0,22 a 0,25), que es cuando más importa. Con 15 °C, medio grado son poco más de 1 h en la curva.

## Viento frente a las boyas fijas

Medido pasado a 10 m. **Archivo**: de julio de 2025 a diciembre de 2026, la pasada más próxima a cada hora. **Previsiones**: las pasadas de las 00 y
las 12 UTC del 28 de septiembre al 31 de diciembre de 2026, con su antelación. Error = diferencia vectorial (fuerza y dirección), en nudos.

| Error mediano, archivo | Horas | AROME | ARPEGE | ECMWF |
|---|---|---|---|---|
| Canal de Ibiza | 11.358 | 3,7 | 3,8 | 3,8 |
| Bahía de Palma | 12.812 | 3,5 | 4,2 | 5,3 |
| Porto Colom (desde noviembre de 2025) | 3.874 | 4,4 | 4,6 | 5,1 |
| Sóller (también 2024; pegada a la sierra, fuera de los ajustes) | 8.941 | 5,2 | 5,5 | 6,5 |

| Error mediano, previsiones | 0-6 h | 12-24 h | 36-48 h | 48-72 h | 96-120 h |
|---|---|---|---|---|---|
| AROME | 3,7 | 4,1 | 4,7 | | |
| ARPEGE | 4,0 | 4,3 | 4,7 | 5,0 | 6,3 |
| ECMWF | 4,7 | 4,7 | 5,0 | 5,2 | 6,1 |

- AROME es el mejor, como ya lo ordena el motor. Con 20 nudos o más clava la fuerza media; por debajo da 1 o 2 nudos de menos.
- ECMWF se queda corto (la boya mide de 1,3 a 1,7 veces más). No se corrige: subirlo mejora dos boyas y empeora la tercera.
- **Sensores malos que SOCIB marca como buenos**: Bahía de Palma, cientos de nudos de julio a octubre de 2024; Porto Colom, la mitad del viento o
  menos hasta octubre de 2025. Aquí no cuentan. El motor descarta una boya que dé más de 50 m/s; la que mide de menos no se puede detectar así.

**El error dura poco.** Lo que mueve al objeto es el viento medio, y su error baja con las horas: 3,4 nudos a 6 h, 2,3 a 24 h y 2,1 a 48 h (media de
los tres modelos). El motor suponía 3 nudos siempre iguales. Ahora, 3,5 nudos con memoria de 8 h (`error_viento_kt`, `memoria_viento_h`).
Ajustado con las previsiones y probado con el archivo de julio de 2025 a septiembre de 2026, debe contener el 50 %:

| | +6 h | +12 h | +24 h | +48 h |
|---|---|---|---|---|
| Error fijo de 3 nudos (archivo) | 46 % | 60 % | 68 % | 78 % |
| 3,5 nudos y 8 h, previsiones | 45 % | 52 % | 51 % | 45 % |
| 3,5 nudos y 8 h, archivo | 49 % | 56 % | 55 % | 49 % |

En la zona pesa poco: con 15 nudos, a una persona no le cambia; la balsa pasa de 3.119 a 2.583 mn² a +72 h. Manda el error de la corriente.

### Semáforo del viento

Acierta si falla 5 nudos o menos, que en una persona o una balsa mueven menos que los 0,3 nudos con que se juzga la corriente.
Correlación de rangos con el error de las 24 o 48 h siguientes (2.466 casos, 94 fechas): diferencia con el modelo más distinto, 0,58 a 0,61;
viento previsto, 0,20 a 0,44; fallo en la boya en las 6 h anteriores, 0,26 a 0,30. Se usan la primera y la última. Acierto en %:

| Difiere del más distinto (kt) | menos de 3 | 3 a 4 | 4 a 5 | 5 a 7 | más de 7 |
|---|---|---|---|---|---|
| Previsiones, 24 h | 78 | 63 | 51 | 41 | 26 |
| Archivo, meses que no se usaron | 79 | 66 | 54 | 43 | 32 |
| La boya fallaba menos de 3 kt | 83 | 70 | 60 | 47 | 32 |
| De 3 a 5 kt | 77 | 64 | 54 | 43 | 26 |
| Más de 5 kt | 68 | 58 | 47 | 37 | 26 |

El fallo en la boya está medido en la propia boya: cuanto más lejos quede del caso, menos dice.

## Hacia atrás

Se parte de donde acabó la boya y se pregunta dónde estaba (`k6_atras_mezcla.py`): 63 derivas de 10 boyas en 23 fechas de abril a junio de 2026, con SOCIB,
MEDSEA y SMOC combinados, como en la app.

| Hace | Fallo del centro | Si se supone que no se movió | Zona amplia: acierto y superficie | Prioritaria | IAMSAR |
|---|---|---|---|---|---|
| 6 h | 1,3 mn | 2,3 mn | 100 %, 58 mn² | 83 % | 95 % |
| 12 h | 2,5 mn | 3,4 mn | 98 %, 194 mn² | 81 % | 94 % |
| 24 h | 4,6 mn | 6,6 mn | 97 %, 574 mn² | 81 % | 94 % |
| 48 h | 8,7 mn | 11,1 mn | 95 %, 1418 mn² | 71 % | 94 % |
| 72 h | 13,6 mn | 18,3 mn | 95 %, 2462 mn² | 55 % | 97 % |
| 120 h | 19,4 mn | 28,4 mn | 91 %, 4841 mn² | 56 % | 100 % |

- Falla lo mismo que hacia delante con esas boyas: 4,9 mn a +24 h y 8,1 mn a +48 h.
- El centro gana a suponer que no se movió en 7 de cada 10, pero a 24, 48 y 72 h el margen del 95 % de esa ventaja aún incluye el cero.
- Con SOCIB solo y más derivas (`k3_atras.py`, 343 de 41 boyas, 2018, 2023 y 2026), el centro no gana: 5,7 frente a 5,3 mn a 24 h. La zona amplia
  acierta el 91 % a 24 h, el 86 % a 48 h y el 83 % a 120 h.
- MEDSEA y SMOC van con su serie final. Hacia atrás es lo normal si el caso es de hace días; si es de hoy, serán algo peores.
- Junto a la costa, la nube puede quedarse pegada a tierra. No es un fallo: dice que pudo salir de ahí. La app avisa.

### ¿Encuentra el cruce con AIS al barco bueno?

Un barco inventado pasa por donde estaba de verdad la boya hace unas horas, escondido entre 20 o 60 barcos también inventados en 120 × 120 mn
(`k7_ais.py`): 44 derivas de 10 boyas en 6 fechas, con tres tráficos cada una. Veces que el bueno sale entre los cinco primeros:

| Hace | 60 barcos, sin saber cuándo cayó | 60 barcos, sabiéndolo con un margen del 25 % | 20 barcos, sabiéndolo |
|---|---|---|---|
| 6 h | 98 % | 98 % | 98 % |
| 12 h | 95 % | 99 % | 98 % |
| 24 h | 79 % | 99 % | 99 % |
| 48 h | 49 % | 95 % | 100 % |
| 72 h | 49 % | 82 % | 99 % |
| 96 h | 22 % | 62 % | 95 % |
| 120 h | 9 % | 48 % | 89 % |

- Acotar la hora vale más que nada. Sin ella, a partir de dos días la lista ayuda poco: por eso la app la pide.
- Las boyas y el mar son reales; el tráfico, no. El de verdad va por rutas y se amontona: puede salir peor. Son solo 6 fechas, de las 23 posibles.
- Se supone que el barco bueno lleva AIS y no lo apagó.

## Métricas por semanas y aprendizaje

Octubre a diciembre de 2026, primeras 24 h de cada pasada tal como salió. Corriente frente al radar de Ibiza (45 puntos, 22.586 tramos de 3 h, aciertos a
0,3 nudos); viento frente a las boyas de SOCIB (4.863 horas, aciertos a 5 nudos). Fallo mediano del desplazamiento en 24 h, en millas.

| | Acierto | Millas | Días de precisión alta / media / baja / nula |
|---|---|---|---|
| Suponer que no hay corriente | 41 % | 7,1 | - |
| SOCIB | 47 % | 6,6 | 2 / 42 / 45 / 11 % |
| SMOC | 31 % | 8,4 | 0 / 4 / 53 / 43 % |
| Mezcla a partes iguales | 46 % | 6,7 | 2 / 34 / 59 / 5 % |
| Mezcla que aprende de los 30 días anteriores | 51 % | 6,2 | 1 / 52 / 47 / 0 % |
| Viento: AROME / ARPEGE / ECMWF / media | 64 / 61 / 55 / 64 % | - | - |

- Aprender ahorra 0,48 millas de media a la mezcla en las primeras 24 h (margen del 95 %, por semanas: 0,17 a 0,79). Se probaron diez variantes y todas mejoraron.
- Lo que aprende, sobre todo, es a dar menos fuerza a la corriente: los pesos suman menos de uno. **No está en el motor.**
- Solo está medido en el canal de Ibiza y sin MEDSEA, cuyas previsiones antiguas no se conservan. Desde que se guarden (`l1_bajar.py hoy`, `garbi-previsiones.yml`) se podrá medir la mezcla de la app.

## Fuerza de la corriente y boya próxima

**La corriente de SOCIB, sola, exagera** (`x1_fuerza.py`, tramos de boyas a la deriva; el factor se ajusta sin la semana que se prueba):

| | Tramos y semanas | Factor | Error medio (kt) | Acierta | Mejora, con su 95 % (kt) |
|---|---|---|---|---|---|
| SOCIB, 2018 | 214, 4 | 0,35 | 0,45 → 0,35 | 25 → 46 % | 0,105 [0,060 a 0,207] |
| SOCIB, 2023 | 3865, 17 | 0,45 | 0,43 → 0,37 | 35 → 44 % | 0,060 [0,029 a 0,087] |
| SOCIB, 2026 | 1561, 11 | 0,50 | 0,38 → 0,33 | 42 → 51 % | 0,046 [0,024 a 0,074] |
| MEDSEA, 2026 | 1558, 11 | 0,68 | 0,33 → 0,31 | 52 → 54 % | 0,013 [-0,003 a 0,026] |
| Mezcla de las tres, 2026 | 1558, 11 | 0,85 | 0,30 → 0,30 | 59 → 59 % | 0,002 [-0,004 a 0,007] |

En el motor (`x3_fuerza_motor.py`), SOCIB a toda su fuerza → a la mitad:

| | Derivas | Centro a +24 h (mn) | Centro a +48 h (mn) | Amplia a +24 h | Prioritaria a +24 h | IAMSAR a +24 h |
|---|---|---|---|---|---|---|
| 2023 | 55 | 6,1 → 4,8 | 11,7 → 9,1 | 93 → 96 % | 65 → 73 % | 80 → 85 % |
| 2026 | 24 | 5,0 → 4,1 | 8,6 → 8,9 | 92 → 92 % | 54 → 67 % | 67 → 83 % |

- **En el motor**: si no hay otra corriente ni radar, la de SOCIB entra a la mitad y se avisa. Si el operador ha descartado las demás, entra como viene.
- **La mezcla se queda como está**: ni bajarle la fuerza ni dar a cada modelo su peso mejora de forma que se distinga de la casualidad. Combinar ya hace ese trabajo.
- Es un promedio: en un chorro fuerte de verdad, la mitad se quedará corta. En 2018 son solo 5 derivas en el motor; apuntan a lo mismo.

**Corregir el viento con la boya próxima no compensa** (`x2_viento_boya.py`, AROME, previsiones de octubre a diciembre de 2026). Restarle lo que ha fallado en las 6 h anteriores
ahorra, en la propia boya, de 0,1 a 0,8 nudos las 3 primeras horas y casi nada después. En otra boya, unas décimas o nada. La boya sigue contrastando, sin tocar el cálculo.

## Límites

- La corriente es la previsión de SOCIB de ese día, pero el viento es ERA5, un reanálisis: mejor que el que habría de guardia.
- SMOC y HYCOM salen de su archivo, no de la previsión de ese día: juegan con ventaja. HYCOM solo se probó en 15 fechas.
- Muchas boyas se soltaron juntas, así que no son 370 pruebas independientes. Casi todas están al oeste de Mallorca y alrededor de Ibiza.
- No valida el abatimiento de una persona, una balsa ni un barco: estas boyas casi no lo tienen.
- Se descartan los puntos que SOCIB marca como malos, los saltos de GPS y los tramos a bordo de un barco (más de 3,5 nudos) o en tierra.

## Repetirlo

`DERIVA_VALIDACION` es una carpeta vacía para los datos. En este orden, con `python`:
`a1_lista.py`, `a2_meta.py`, `a3_boyas.py`, `a4_limpiar.py`, `campos.py`, `correr.py`, `tabla.py`. `figura2y3.py` compara con `res_antes.pkl`, una copia del `res.pkl` de antes del cambio.
Para comparar modelos: `forz.py`, `hycom.py`, `contraste.py`. Figuras: `figura1.py`, `figura2y3.py a`, `figura2y3.py b`, `figura4.py`.
Radar: `r1_boyas_antiguas.py`, `r2_bajar.py`, `r3_ensayo.py`, `r4_motor.py`, `figura5.py`.
Viento en las boyas fijas: `w1_archivo.py`, `w3_calibra.py`, `w4_memoria.py`, `w5_semaforo.py`, `w6_prueba.py`, `w7_objetos.py`.
Hacia atrás: `k1_dias.py`, `k2_viento.py`, `k3_atras.py`, `k4_tabla.py`, `k5_radar.py` (después de los del radar), `figura8.py`; con la mezcla, `k6_atras_mezcla.py` (`bajar`, `0 2` y `tabla`); el cruce con AIS, `k7_ais.py` (`0 1` y `tabla`).
Semáforo: `s1_factores.py`, `s2_modelos.py`, `s3_radar.py`.
Tamaño de la zona: `q1_calidad.py`, `q2_radar.py`, `q3_estrategias.py`, `q4_memoria.py`, `q5_resumen.py`, `figura6.py`, `figura7.py`.
Disponibilidad: `d1_puntualidad.py`, `d2_cobertura.py`, `d3_informe.py`; todo en gráficas, `d4_visual.py`.
Oleaje: `o1_boyas.py`, `o2_sapo.py`, `o3_oleaje.py`, `o4_viento_u_ola.py`, `o5_otras_olas.py`.
Métricas por semanas: ya no están aquí, sino en `deriva/metricas` y en la pantalla (Datos oceanográficos, Informe de métricas). A mano: `GARBI_DESDE=2026-10-01 GARBI_HASTA=2026-12-31 python -m deriva.metricas salida.pdf`; lo descargado queda en `GARBI_METRICAS` o en `~/GARBI/metricas`. SARMAP y SAROPS son aproximaciones a su método con este motor, no resultados de esos programas.
Fuerza de la corriente y corrección con boya: `x1_fuerza.py`, `x2_viento_boya.py`, `x3_fuerza_motor.py` (`0 12`, `1 12`, `2 12` y sin nada, la tabla).
`resultados.csv` guarda cada salida.

Datos: boyas, corriente WMOP y radar de [SOCIB](https://thredds.socib.es); ERA5 y SMOC de Copernicus, por el archivo de Open-Meteo; HYCOM de hycom.org.
