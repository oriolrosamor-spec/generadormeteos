# Motor de deriva SAR

Con posición, hora y objeto devuelve las zonas de búsqueda a +6, +12, +24, +48 y +72 h.
Es independiente de la app de boletines.

> Herramienta de apoyo y formación, sin validar con casos reales. No sustituye a SARMAP
> ni a los procedimientos en vigor.

```bash
pip install -r deriva/requirements.txt
python -m deriva "39 10.0 N" "2 20.0 E" "2026-12-30 08:00" --objeto persona --viento 270/20 --corriente 090/0.3
```

La hora es UTC. El viento va **desde** y la corriente **hacia**. La corriente es la total:
si el dato ya incluye el efecto del viento, no hay que sumarlo otra vez.

## Pantalla

```bash
python -m deriva.web
```

Se abre en http://127.0.0.1:8600, solo desde ese ordenador, y no guarda los casos. El mapa base se
pide al IGN y las balizas a OpenSeaMap, así que esos servidores ven qué zona se mira, pero no el
caso. OpenSeaMap es solo de referencia, no una carta oficial. Sin internet se calcula igual, sin fondo.

## Métodos

- **Monte Carlo** (OpenDrift, modelo Leeway): mapa de probabilidad, zona prioritaria (50 %) y amplia (90 %).
  Tiene en cuenta la costa.
- **IAMSAR**: dátums a ambos lados del viento y E = √(De² + X² + Y²), como el Manual SAR.
  Con `formula_error="sarmap"`, E = De + X. No tiene en cuenta la costa.

## Ajustes de SARMAP

| SARMAP | `Ajustes` o `Caso` |
|---|---|
| Forward / Backtrack | `hacia_atras` |
| Simulation length, Output interval | `horizontes_h` |
| Navigational method, Error | `navegacion`, `error_posicion_mn` |
| Dead reckoning distance, error | `estima_mn`, `error_estima` |
| Track line LKP | `lat_hasta`, `lon_hasta`, `hora_hasta` |
| Water objects (hasta 9) | `objetos` |
| Leeway speed factor (1 o 2), divergence | `abatimientos` |
| Computational method | `metodos` |
| Manual winds / currents, No winds / currents | `viento`, `corriente` (`Serie` o `None`) |
| Model time step, Number of particles | `paso_min`, `particulas` |
| Slippery shorelines | `costa_deslizante` |
| Safety factor, Drift error | `num_busqueda` o `factor_seguridad`, `error_deriva` |

Propios: `error_viento_kt`, `error_corriente_kt`, `error_medio_mn`, `prob_trasluchada_h`,
`poc_prioritaria`, `poc_amplia`, `semilla`.

Pendientes: viento y corriente automáticos (EDS), corriente de arrastre calculada con el viento de
48 h, dos lugares de siniestro en un mismo caso, wet/dry y escenario aeronáutico.

## Valores por revisar

Son supuestos, no cifras de un manual: `error_viento_kt` (3 kt), `error_corriente_kt` (0,3 kt) y
`error_estima` (15 %). Los errores de `navegacion` hay que contrastarlos con el cuadro N-1 del IAMSAR.

El abatimiento sale de la tabla de OpenDrift. Para «persona» da menos que el ejemplo del Manual SAR
(0,22 frente a 0,29 nudos con 20 de viento); `abatimientos` permite poner el valor oficial.

## Pruebas

```bash
python -m unittest tests.test_deriva
pip install httpx && python -m unittest tests.test_deriva_web
```
