# Validación con boyas reales

El motor frente a 45 boyas de superficie (CARTHE y HEREON, siguen el agua del primer medio metro) en Baleares: 2018, 2023 y 2026.
Son 370 salidas en 57 fechas, a las 06 UTC, con el objeto «boya de deriva» y los ajustes por defecto (3000 partículas).

| | +6 h | +12 h | +24 h | +48 h |
|---|---|---|---|---|
| Boya dentro de la zona amplia (90 %) | 78 % | 86 % | 94 % | 97 % |
| Boya dentro de la prioritaria (50 %) | 40 % | 49 % | 63 % | 68 % |
| Boya dentro del área IAMSAR, antes (solo 1/8 de la deriva) | 2 % | 2 % | 5 % | 5 % |
| Boya dentro del área IAMSAR, ahora (mínimo 0,3 nudos por hora) | 51 % | 65 % | 73 % | 76 % |
| Error mediano del centro (mn) | 2,2 | 3,6 | 6,2 | 10,1 |
| Error si se supone que no se mueve (mn) | 2,1 | 3,3 | 5,4 | 9,9 |

![Aciertos](2_aciertos.png)
![Casos](3_casos.png)
![Modelos](4_modelos.png)

## Qué se concluye

- La zona Monte Carlo está bien calibrada en conjunto: algo pequeña a +6 h y grande a +48 h.
- El área IAMSAR con `error_deriva` = 1/8 a secas se quedaba muy pequeña. Desde esta validación, De nunca baja de `error_corriente_kt` por hora.
  Los 0,3 nudos ya eran el valor por defecto del Monte Carlo: no se ajustaron a estas boyas. La fórmula `sarmap` sigue sin ese mínimo.
- El centro previsto no mejora a la última posición. Un círculo de la misma superficie puesto en ella acierta igual.
- SOCIB, SMOC y HYCOM fallan parecido (0,33 a 0,39 nudos). Promediar dos ayuda un poco. El radar HF de Ibiza falla 0,16 donde llega.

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
`resultados.csv` guarda cada salida.

Datos: boyas, corriente WMOP y radar de [SOCIB](https://thredds.socib.es); ERA5 y SMOC de Copernicus, por el archivo de Open-Meteo; HYCOM de hycom.org.
