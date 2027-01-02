# GARBÍ: deriva y búsqueda SAR

Con posición, hora y objeto devuelve las zonas de búsqueda a +6, +12, +24, +48 y +72 h.
Es independiente de la app de boletines.

> Herramienta de apoyo y formación, contrastada con [boyas reales](validacion/README.md) pero no con casos SAR. No sustituye
> a los procedimientos en vigor.

```bash
pip install -r deriva/requirements.txt
python -m deriva "39 10.0 N" "2 20.0 E" "2026-12-30 08:00" --objeto persona
```

El viento y la corriente se bajan solos. Para ponerlos a mano: `--viento 270/20 --corriente 090/0.3`.

La hora es UTC. El viento va **desde** y la corriente **hacia**. La corriente es la total:
si el dato ya incluye el efecto del viento, no hay que sumarlo otra vez.

## Pantalla

```bash
python -m deriva.web
```

**En otro ordenador, sin instalar nada a mano**: `python -m deriva.empaquetar GARBI.py` lo mete todo en un fichero. Allí, `python3 GARBI.py`: la primera vez
monta su propio Python y las librerías en `~/GARBI`, y en un Mac deja GARBI en el Escritorio. Ese fichero lleva las tablas de `deriva/privado`: no se publica.

La pantalla inicial es el mapa con el viento, la corriente, la ola, los radares y las boyas de ahora, y dos botones:
**EMERGENCIA** y **SIMULACIÓN**, que hacen lo mismo salvo que la segunda marca las hojas como no operativas. En el menú:

- **Archivo**: caso nuevo, abrir, guardar, GPX, SRUtxt e imprimir. Un caso se guarda en un fichero `.garbi` de tu ordenador, con su
  resultado y su despliegue: al abrirlo sale lo que se vio, aunque la previsión ya sea otra.
- **Importar**: SHP (los ficheros sueltos o un .zip), KML, KMZ y GPX. Los lee el motor en este ordenador; el SHP se pasa solo a latitud y longitud.
- **Unidades**, **Capas** e **Informes**. Las luces de las capas dicen si los datos han llegado a su hora; la calidad en la zona sale con cada caso.

  En **Capas** están también las zonas SAR de España y de Argelia, apagadas de salida: son los límites que dibuja el Manual SAR de Salvamento
  Marítimo (vol. II, 2025, págs. 376 a 449). El lado este de Argelia se ha medido sobre su mapa general y no se ha contrastado con una fuente argelina.
- **Patera** deriva como una lancha pequeña abierta (SKIFF-2): la tabla de objetos no tiene una patera, y menos cargada.

La Propuesta IA no está todavía; del AIS, solo el cruce hacia atrás con un fichero. Con un caso calculado, el viento y la corriente del mapa son los de su hora.

Se abre en http://127.0.0.1:8600, solo desde ese ordenador, y el motor no guarda los casos. El mapa base se
pide al IGN y las balizas a OpenSeaMap, así que esos servidores ven qué zona se mira, pero no el
caso. OpenSeaMap es solo de referencia, no una carta oficial. Sin internet se calcula igual, sin fondo.

- **Línea de tiempo**: se desliza de la última posición al último horizonte, con marcas en horas redondas; los puntos son las horas calculadas. El botón de
  reproducir, mantenido pulsado (o con la flecha izquierda), va marcha atrás.
- **Clic en el mapa** con zonas calculadas: probabilidad, viento, corriente y lugar más próximo de ese punto. Botón derecho o dedo pulsado: ajustes.
- **Nomenclátor de la costa** (Capas, Carta): puertos, playas, calas, cabos, islas, faros y poblaciones de toda la costa española (22.255 nombres del NGBE del
  IGN, `validacion/nomenclator.py`) y unos 900 de la argelina, con sus puertos pesqueros y sus otros nombres (GeoNames, `validacion/salidas.py`). Oculto de serie. También propone nombres al escribir la salida y la llegada.

## Viento y corriente automáticos

El viento y SMOC salen del [archivo público de Open-Meteo](https://github.com/open-meteo/open-data) (CC BY 4.0), y WMOP del
servidor de [SOCIB](https://thredds.socib.es). No hace falta cuenta:

- **Viento**: AROME de Météo-France a 2,5 km hasta donde llega (unas 48 h) y después ECMWF a 0,25°.
  No es AEMET HARMONIE, el que indica el Taskbook cerca de costa: Puertos del Estado lo publica, pero pide usuario y contraseña.
- **Corriente**: SOCIB WMOP a 2 km en Baleares (72 h desde las 00 UTC del día); donde o cuando no llega,
  SMOC de Copernicus/Mercator a 1/12°. Los dos ya incluyen el efecto del viento: no hay que añadirles
  arrastre. Se contrastan entre sí y avisa si no coinciden.
- **Boyas fijas de SOCIB** (Canal de Ibiza, Bahía de Palma, Porto Colom y Sóller cuando emite): solo viento, medido a 1 o 2 m
  y pasado a 10 m con perfil logarítmico neutro. La más próxima, a 60 mn como mucho, contrasta los modelos con las 6 h previas al
  caso y lo que lleve de él: si uno falla más que el error del viento, pierde el verde. No entra en el cálculo ni elige modelo.
  Se piden todas, no la próxima al caso. El correntímetro del Canal publica ficheros vacíos (31/12/2026).
- **Radar HF de Ibiza** (SOCIB, medido cada hora): en su zona, de 38,3 a 39,1 N y de 0,5 a 1,4 E, corrige la corriente.
  Donde y cuando hay medida, manda ella; después, su media y su giro inercial de las últimas 36 h, que pierden peso frente
  al modelo (un 63 % en 24 h). En el semáforo se puede poner en duda (corrige la mitad) o descartar. Si falla, se sigue sin él.

- **MEDSEA** (Copernicus Marine): corriente horaria de todo el Mediterráneo en malla de 4 km, con unos 9 días de previsión. Se lee sin
  usuario. Desde noviembre de 2023 es la serie de análisis y previsión; antes, el reanálisis, desde 1987. Frente a las boyas de 2026 es
  la que menos falla (ver validación), y entra en la mezcla por defecto. Si no se combina, la recomendada sigue siendo SOCIB, como dice el Taskbook.

- **Medidas de Copernicus Marine**, sin usuario: siete boyas de Puertos del Estado (Mahón, Dragonera, Tarragona, Valencia, Villajoyosa, Cabo Begur y Cabo de
  Palos) con viento, corriente o las dos cosas, y los radares del Delta del Ebro y de Cataluña. Contrastan los modelos y se ven en el panel de calidad; no entran
  en el cálculo. Los radares, solo para casos del último mes.

Lo de los últimos 6 días sale de las pasadas, con horizontes de hasta 10 días. Lo anterior sale solo del archivo, hacia delante y hacia
atrás: viento de AROME, ARPEGE y ECMWF desde finales de 2023, mayo de 2023 y enero de 2024, y de su reanálisis ERA5 desde 1940; corriente de SMOC desde
finales de 2021 y de SOCIB, por días, desde 2013. Si un día falta la pasada de SOCIB, sale de la previsión de una o dos antes; con tres seguidas entra SMOC.
En el archivo no hay previsiones, sino la mejor estimación de cada hora: un caso antiguo sale mejor de lo que habría salido aquel día.
`deriva/vigilancia.py` (y el desplegable de encima de «Calcular») dice qué ha llegado y qué va con retraso. Si la descarga falla, da error:
nunca calcula en silencio sin viento. Al servidor de datos se le pide un recuadro de varios grados, no la
posición del caso.

### Combinar, semáforo y sugerencia

- **Combinar**: por defecto se combinan las corrientes SOCIB, MEDSEA y SMOC, con el viento recomendado. Con las boyas de 2026 el centro queda
  más cerca y la zona contiene más veces la boya que con SOCIB solo (ver validación). La de ECMWF solo entra si falta alguna o si se marca
  «Fiable». Se puede combinar también el viento (AROME, ARPEGE y ECMWF; `--combinar todo`) o usar una sola fuente (`--combinar nada`). En Monte Carlo cada partícula vive siempre en una; en IAMSAR cada una da sus dátums y el área
  los encierra a todos. AROME y ARPEGE son de la misma casa: que coincidan prueba menos que si fueran independientes.
- **Semáforo**: datos para el sitio y la hora, acuerdo con las demás fuentes, antigüedad de la pasada y malla gruesa
  junto a la costa. La experiencia del usuario sube o baja la luz, cambia el peso (2, 1, 0,5 o 0) y decide cuál
  manda; se recuerda en el ordenador. En la corriente, el color es acierto medido con boyas (fallar 0,3 nudos o menos):
  60 % o más, buena; de 40 a 59 %, regular; menos, mala. Sale del desvío respecto al radar en 24 h o, sin radar, de lo que
  difieren SOCIB y SMOC: sin radar, no pasan del 50 % ni llegan a verde; MEDSEA llega al 62 %. En el viento, acertar es fallar 5 nudos
  o menos: sale de lo que difieren los modelos y de lo que falla cada uno en la boya próxima.
- **Sugerencia**: si en ese objeto manda la corriente o el viento, y cuántas millas puede mover la zona lo que
  difieren los modelos, hacia delante o hacia atrás. Es un tope: supone que la diferencia empuja siempre igual.

En el mapa, la probabilidad se ve como degradado fino (suavizado, solo para la vista) o en celdas con su
POC, con opacidad regulable. El botón 3D la levanta como relieve: sin despliegue, la barra de tiempo anima la deriva, también en el mapa
(interpolada entre horizontes; con «Salida cada» 15 minutos, cada paso está calculado). En 3D solo se ven la probabilidad y la
deriva, con las zonas rotuladas, la costa alrededor (GSHHG, la misma del motor) y curvas de nivel blancas: cada una dice
qué parte de la probabilidad encierra, y es más continua cuanto más cerca de la cima. Las unidades y lo barrido, siempre en el mapa. La POD de cada punto sale
de la ley del cubo inverso, `1 − exp(−k/x²)` con `k = W²/4π`, sumando pasadas y ajustada para que la media sea la del plan.
Es una curva teórica, no medida para cada unidad.
En una derrota o con hora incierta, la animación enseña cómo nace la probabilidad: cada partícula aparece a la hora y en
el punto de la ruta en que pudo ocurrir.

## Métodos

- **Monte Carlo** (OpenDrift, modelo Leeway): mapa de probabilidad, zona prioritaria (50 %) y amplia (90 %).
  Tiene en cuenta la costa.
- **IAMSAR**: dátums a ambos lados del viento y E = √(De² + X² + Y²), como el Manual SAR. De es 1/8 de la deriva o
  0,3 nudos por hora (`minimo_deriva_kt`), lo mayor: con 1/8 a secas, el área dejaba fuera el 95 % de las [boyas reales](validacion/README.md).
  Con `formula_error="suma"`, E = De + X, sin ese mínimo. No tiene en cuenta la costa.

## Ajustes habituales en otros métodos SAR

| Otros métodos SAR | `Ajustes` o `Caso` |
|---|---|
| Forward / Backtrack | `hacia_atras` |
| Simulation length, Output interval | `horizontes_h` («Salida cada» en pantalla) |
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

Propios: `error_viento_kt`, `memoria_viento_h`, `error_corriente_kt`, `memoria_corriente_h`, `minimo_deriva_kt`, `error_medio_mn`, `prob_trasluchada_h`,
`poc_prioritaria`, `poc_amplia`, `semilla`.

### Interpretar la hipótesis, sin IA

- **Interpretar** (`interpretar.py`, sobre `hipotesis.py`): reglas en Python que leen lo contado y rellenan el caso. Ni IA ni internet, y el texto no sale del ordenador. Claude es opcional.
- Decide el tipo: última posición, salió y no llegó (de dónde, a dónde, cuándo y a qué velocidad) o radiobaliza. Si hay última posición, manda sobre la ruta.
- Propone hasta tres supuestos si cambian la búsqueda: con el kayak o separado de él; en la balsa, en el agua o con el casco. Está puesto el primero. El orden es una regla, no una probabilidad.
- Pregunta lo que falta y se le contesta debajo («3 millas al este», «las 17:30», «sin chaleco»). Lo último dicho manda. Lo que no entiende lo pregunta: no inventa posiciones ni horas.
- Una hora de «echan en falta» no es la de la última noticia, y un objeto encontrado vacío se calcula hacia atrás.
- Entiende puertos de Francia, Italia, Argelia, Marruecos, Túnez, Portugal y España (`toponimia.py`, `costas.json`, GeoNames CC-BY 4.0) y costas enteras: «Francia», «la península», «el Estrecho». A «Mallorca» sin decir puerto, se reparte entre los principales.
- De un buque que sí llegó: la ruta se acota entre «visto por última vez» y «echado en falta». Con una sola persona a bordo de un velero se añade el supuesto de que cayó y el barco sigue solo.
- Sin velocidad, pone la habitual de ese tipo de barco y dice que es supuesta. Desde una playa, pone la última posición a media milla mar adentro y dice que es supuesta.
- Sugiere la fase de emergencia (Manual SAR II, 3.2) y lo primero que mirar. Es una sugerencia: la declara el SMC.
- Límites: solo castellano, y solo las maneras de decirlo que están en las reglas. Cada frase nueva que falle va a `tests/test_deriva_interpretar.py`, siempre inventada, nunca de un caso real.

#### Por dónde va y con qué se ve

- `derrota.py`: la ruta por mar entre dos puertos, con sus puntos de giro para no cruzar tierra. La travesía se reparte a lo largo de ella.
- **Ruta** (`derrota.py`): a 4 mn de cabos e islas. Si hay otra por fuera de un canal y es hasta un 10 % más larga, se calculan las dos, mitad y mitad, y se dibujan con su nombre.
- **Lo que falta por saber** (`contexto.py`): según el caso se pregunta por radiobaliza, personas, último contacto, balsa, AIS, chaleco, móvil o avería, de tres en tres. «No se sabe» vale y queda como duda.
  Con radiobaliza y sin señal, primero a la deriva con el barco; sin balsa, ese supuesto se quita.
- **Área no abarcable**: si la POS es menor del 5 % y lo barrido menos de la cuarta parte de la zona prioritaria, se dice antes de la propuesta, con alternativas. Los dos límites son un supuesto.
- **Zonas SAR** (`limites.py`): España, Francia, Italia, Argelia y Marruecos. El límite entre Francia e Italia es aproximado: falta la fuente oficial.
- La eslora elige la fila de las tablas del apéndice N (`objetos.se_ve`): con ella hay ancho de barrido, POD y POS para lanchas, veleros, pesqueros y balsas. Entre dos tamaños se usa el menor. Sin eslora se supone una y se dice. Kayak, tabla o flotador no están en las tablas: se usa lo más pequeño que hay (aprox.).
- Moto de agua, flotador, patín de pedales y kitesurf no están en la tabla de deriva: se usa el objeto más parecido y se avisa.

#### Casos inventados

`python -m deriva.validacion.casos 1500 1` inventa casos de doce familias con su respuesta (travesías, pateras, caídas de ferris y mercantes, averías, naufragios, playa, nadadores, buceo, balizas, hallazgos) y cuenta cuántos salen bien, cuántos se preguntan y cuántos salen mal sin decirlo. Lo peligroso es lo último.

| Frases | Enteras bien | Algo mal sin decirlo |
|---|---|---|
| Las del generador, antes de estas reglas | 38 % | 18 % |
| Las del generador, ahora | 100 % | 0 % |
| Primera tanda ciega, la primera vez | 46 % | 0 % |
| Segunda tanda ciega, la primera vez | 26 % | 0,3 % |
| Las dos tandas, tras generalizar | 100 % | 0 % |

El 100 % no es lo que pasará en una guardia: las reglas y las frases son de la misma mano. Lo que más se parece a una frase nueva son las tandas ciegas la primera vez. Hacen falta frases escritas por quien atiende las llamadas.

### Quién elige los parámetros

En pantalla, **AUTOMÁTICO** solo pide posición, hora y objeto: GARBÍ elige el resto (`deriva/parametros.py`) y dice por qué. **MANUAL** lo abre todo;
lo que se deja vacío lo sigue eligiendo GARBÍ, y lo escrito lleva una luz: verde si es lo recomendado, ámbar si es distinto y roja si se sale de lo que
aguantan los datos. Son reglas fijas, no un modelo de lenguaje:

- **Fuentes**: se combinan las corrientes; los vientos, solo si difieren de media más de 3,5 nudos.
- **Horizontes**: si han pasado menos de 120 horas, el primero es dentro de dos, cuando las primeras unidades ya están buscando, y los demás, en horas redondas (múltiplos de 6), unas 8, 14, 26 y 50 h después. Si no, los habituales.
- **Método**: en una derrota, solo Monte Carlo. **Partículas**: 5.000 siempre; con 10.000, ni en una derrota sale una zona más estable (varía un 1,3 % en vez de un 1,5 %).
- **Error de la posición**: el de la navegación o medio paso de la última cifra escrita, lo mayor («39 10 N» son 0,5 mn).
- **Corriente de SOCIB sola**, sin otro modelo ni radar: entra a la mitad de fuerza y se avisa. Frente a las boyas a la deriva [exagera](validacion/README.md).
- Los errores del viento y la corriente no cambian con la calidad del dato: ensanchar así la zona [no mejoró](validacion/README.md).

### Informe de métricas

- En Datos oceanográficos: fechas (de 21 a 120 días) y apartados. Compara lo que se previó con lo que midieron el radar de Ibiza y las boyas, y da un PDF. Va en otro proceso (`web/metricas.py`, `deriva/metricas`).
- Las medidas pasan antes por un control con los códigos, las pruebas y las fórmulas de SeaDataNet; los umbrales de viento y corriente son propios (`metricas/control.py`). No es una certificación. El control es solo del informe: el motor no lo usa todavía.
- Las previsiones de viento y de SMOC se borran a los tres meses. Lo descargado queda en `~/GARBI/metricas`.

### Unidades y despliegue

- **Los tres dátums**: izquierda y derecha, mirando a sotavento, y centro, el punto medio. Se ven con su ruta en el mapa y en 3D y se
  mueven con la barra de tiempo. Con varios modelos, abatimientos u horas posibles, cada lado es la media ponderada de sus derivas;
  el área sigue encerrando todas, no solo la media.
- **Lista de unidades** editable en pantalla; se guarda en el ordenador, en `~/GARBI/ajustes.json` (`web/ajustes.py`), junto con los ajustes de visualización. Los datos provisionales van marcados.
  Los valores iniciales de la salvamar de 21 m, la guardamar y el AW139 parten de lo publicado por Salvamento Marítimo.
- **Medios de otros organismos**: lanchas de Cruz Roja (alcance de 15 mn desde su base, editable), el Cuco de la Guardia Civil (EC135) y el CN-235 del
  801 Escuadrón. Base de las lanchas, velocidades, autonomías y alcance son provisionales y salen como «por revisar». Cada unidad se dibuja con su forma y su librea.
- **Ajustes de la respuesta** (botón derecho en el mapa): «No buscar sobre tierra», marcado de serie; «Respetar límites SAR», también de serie (donde no hay límites cargados no recorta), para buscar solo en la zona de
  España; propuesta para el MRCC vecino, que GARBÍ no envía. Si cerca no hay hueco solo de agua, se busca igual y se avisa. El tránsito no cuenta.
- **Las maneras de decirlo** (`dicho.py`): «sale del varadero de…», «tenía previsto arrumbar a la bahía de…», «ETD 0900», «last port of call…». Todo se reduce a «sale de» y «hacia» antes de aplicar las reglas. Una salida de puerto es distancia cero: solo se pregunta el puerto si no se dice. Las erratas en los nombres se corrigen y se avisa. Las frases normalizadas de la OMI (SMCP) han servido de referencia de vocabulario.
- **Distancia a la costa** (`derrota.NAVEGA`): una embarcación menor costea y se aparta poco de su ruta; un buque (o más de 24 m de eslora) va siempre a más de una milla, y mejor a más de tres, salvo junto a los puertos. Se elige sola por el objeto y se puede cambiar. Son cifras propias, pendientes de ajustar con trazas AIS. A una patera o a un pesquero no se les supone nada.
- **Dos rutas posibles**: si por un lado u otro la diferencia no pasa de 2 mn (embarcación menor) o 5 mn (buque), la mitad por cada una. Si es mayor, sin pasar del 10 %, la larga pesa menos, hasta un 20 %. En AUTOMÁTICO, una embarcación menor con viento de más de 12 kt pesa más en la ruta con tierra a barlovento (`Travesia.abrigar`), sin que la otra baje del 20 %. Cualquiera de las dos se puede quitar a mano. Los umbrales de abrigo son propios, sin ajustar con trazas.
- **Objetos a la deriva** (`objetos.DERIVANTES`): contenedores, palés, troncos, bidones, bombonas, animales, restos. Se proponen los dos sentidos: hacia dónde va y de dónde viene. Toda la tabla de abatimiento se puede elegir en español; lo que la tabla no mide usa lo más parecido y lo dice.
- **Ventana central** (`web/estatico/centro.js`): en AUTOMÁTICO, la hipótesis, el cálculo y el despliegue salen en el centro. Se quitan y se añaden unidades, se cambia el
  patrón y las cifras se rehacen. Al aceptar, pasa todo a la columna derecha. En MANUAL la sugerencia sigue en la columna.
- **Qué unidades** (`sugerir.py`): primero, la aeronave y la embarcación que antes llegan; después, las que más POS suman, si pasan del 10 %. Las que llegan con
  la búsqueda avanzada quedan de relevo, con su hora. Las de otro organismo cuentan 15 minutos más, por el aviso: cifra propia, sin medir.
- **Alistamiento** según la hora local, de 9 a 17 h y de 17 a 9 h (Manual SAR I, cap. 2): Salvamar 20 y 30 min, buques 20, helicóptero 15, avión 60. El de Cruz Roja, el Cuco y el 801 es provisional.
- **Patrones** (`patrones.py`, Manual SAR II, 5.6): paralelos (PS), barrido transversal (CS), cuadro expansivo (SS), sectores (VS), por la derrota de ida y vuelta (TSR) o
  solo de ida (TSN) y costeo (OS). En automático, cada unidad dice cuál y por qué, y por qué no los otros: la derrota, si desapareció en ruta; sectores, con la mitad de la
  probabilidad a menos de 0,6 mn del dátum; cuadro, a menos de 3 mn. Esos topes son propios. Si dan bastante menos POS que los paralelos, se descartan. La POD del cuadro, los sectores y
  la derrota se integra sobre la traza con la curva del manual. Faltan los coordinados entre buque y aeronave.
- **Costeo** (experimental): se propone si hay un 5 % o más de las partículas en la costa, varadas o resbalando por ella. La ruta va por el agua, por donde más hay. Las lanchas de
  Cruz Roja solo costean, y siempre con el aviso de confirmar si salen.
- **Sistemas a bordo**: cámara térmica, visor nocturno, foco, radar, radiogoniómetro, AIS, grúa y otros, cada uno operativo, no disponible o por confirmar. De noche se avisa según lo que lleve
  cada una. Salen en el plan de acción. No cambian la POD: no hay tabla de barrido nocturno propia.
- **Llegada**: alistamiento más tránsito. Los barcos rodean la costa por una malla de 0,01°. Es una estimación,
  no una derrota: no conoce sondas ni tráfico.
- **Teoría** (Manual SAR II, cap. 4): `W = Wu·fw·ff·fv`, `Z = V·T·W` con T = 85 % del tiempo en zona, `C = W/S`,
  `POS = POC·POD`. Con buen tiempo la POD es la de condiciones ideales; si no, la normal (`1 − e^−C`).
- **Ola**: `fw` sale de la tabla 4-4 del manual, por viento **u ola**, lo peor de los dos. La altura significante se baja sola para
  las horas de cada unidad: SAPO en Baleares (hasta 72 h), de SOCIB o, si no responde, de la copia de Puertos del Estado;
  Copernicus MEDSEA en el resto del Mediterráneo y hasta 9 días; MFWAM de Météo-France en lo demás. Si hay una boya de SOCIB a
  menos de 30 mn, se enseña lo que mide junto a lo que daba el modelo. Se puede poner a mano, y si no hay dato se avisa.
  Solo se piden recuadros de grados enteros y todas las boyas, así que nadie ve dónde es el caso. Ver [validación](validacion/README.md).
- **Visibilidad y techo**: del METAR y el TAF del aeropuerto más próximo, si está a menos de 40 mn; se dice cuál y a qué distancia. Los partes son de AEMET
  y se leen de los servidores del servicio meteorológico de EE. UU., que los redistribuyen sin clave. «10 km o más» cuenta como 5,4 mn. Sin parte para esas horas se
  suponen 5 mn y se avisa. Lo escrito a mano manda. Avisa de los ratos malos del TAF y del techo por debajo de la altura de búsqueda. Un aeropuerto no es la mar.
- **Altura de búsqueda**: las aeronaves no llevan una fija. Para persona en el agua, 150 m, y menos si el techo de nubes obliga (hasta 60 m). Para balsas, desde 300 m.
  Para lo demás, la más baja de las tablas (150, 300 o 600 m) que da al menos el 95 % del mejor ancho de barrido. Altura y ancho de barrido se cambian en el despliegue, para ese
  caso, o en los datos de la unidad, para siempre; lo escrito a mano manda. «Bajar GPX con alturas» lleva la altura en cada punto; «Bajar su SRUtxt» saca el informe con una sola unidad.
- **FMS del AW139**: el plan de acción del Helimer lleva un mímico de la última pantalla, la de antes de ACTIVATE, con cada dato junto a su tecla (`fms.py`). Solo para el cuadro expansivo; en los demás
  patrones salen los datos, y la tecla de cada dato sale «por confirmar». El rumbo es verdadero y las separaciones se redondean a décimas, con aviso. Sin comprobar en la aeronave.
- **Ancho de barrido**: para persona en el agua, por visibilidad, altura y velocidad según el apéndice N del IAMSAR II (ed. 2025), con dos cautelas: en
  superficie nunca más de 0,3 mn, porque la tabla es de buques mercantes; y por debajo de su primera casilla baja en proporción hasta cero. Si el
  manual da cero, la unidad no se despliega. Para los demás objetos hay que escribirlo. Es visual y de día. Tripulación fatigada: 10 % menos.
- **Supervivencia en el agua** (solo persona): temperatura del mar de Copernicus y, si falla, SOCIB, un modelo mundial o la boya; límite realista del
  IAMSAR II (figura N-14) y frío por viento (N-13), en pantalla, SAR Action y SAR Report. Las horas se cuentan desde la última posición: es lo más que puede
  llevar. En una derrota salen el mínimo y el máximo. Es para ropa normal, no vale con traje, y por encima de 19,7 °C la curva no da límite. **Informa y nada
  más**: no cambia zonas ni unidades, y el manual avisa de que no es un tiempo de búsqueda recomendado.
- **Tamaño de zona** (`tamano.py`): con las unidades que van, GARBÍ prueba todos los rectángulos sobre el mapa de probabilidad y se queda con el que da más POS.
  Es el factor óptimo de búsqueda del manual (con una nube circular salen los fs de las figuras N-5 y N-6), sin suponer la forma. La cobertura queda entre 0,5,
  por debajo no se recomienda, y 2. La zona elegida solo pone la hora y la orientación. Con una cobertura escrita a mano, el centro de la zona elegida, como antes.
  Planificando con una simulación y puntuando con otra, con la deriva: a 12 h, de 16,3 a 17,0 % con poco esfuerzo y de 46 a 88 % con mucho, porque antes no se salía
  de la zona. Con pocas unidades manda el esfuerzo, no el tamaño. Si solo hay método IAMSAR, sin mapa, sigue la cobertura 1.
- **Actualizar plan de acción**, antes de salir o en vuelo: baja la última previsión, recalcula la deriva, descuenta lo ya buscado sobre las mismas partículas
  (`buscado.py`) y reparte la zona nueva. A quien está fuera lo cuenta desde donde está, con la autonomía que le queda y la vuelta a base. Compara la POS de
  seguir igual con la de cambiar y aconseja; **no cambia nada hasta que alguien acepta**. La versión nueva sale en las hojas con lo que cambia, y el registro de
  guardia pasa a ella sin contar dos salidas. La situación sale del registro o, si no hay nada marcado, del horario previsto: se puede corregir.
  Cambia a todas las unidades o a ninguna, y la POD de lo buscado es la del plan, no la que hubo de verdad.
  Si parte de la probabilidad está varada en la costa, la POS sale optimista: se avisa.
- **Tablas del manual**: tienen derechos de autor y no están en el repositorio. Van en `deriva/privado/iamsar_n.json` (o donde diga `DERIVA_TABLAS`). Sin
  ellas se usan los ejemplos del Manual SAR II (0,1 mn aéreo, 0,3 mn de superficie), que no cuentan la visibilidad, y se avisa.
- **Reparto**: rectángulo central con la forma de la zona, en franjas según el esfuerzo de cada unidad. Evita el sol de cara.
- **Simulación**: rojo lo que falta, verde lo barrido, alcance visual y sector con el sol de cara. La zona y lo ya barrido
  siguen a la nube de partículas (su centro y su dispersión en latitud y longitud), así que la POS de la simulación cuenta la
  deriva durante la búsqueda. La POS del plan no: supone la zona quieta. La silueta se mueve suavizada; la traza no cambia.
- **Viento y corriente**: vectores en el mapa y sobre el relieve, a la hora de la simulación. Con varias fuentes, su media.
- **Centro**: punto verde (en 3D, con un palo discontinuo) en la media de las partículas, con la probabilidad por mn² que queda
  ahí. La última posición no se mueve. Si la nube se parte en dos, el centro puede caer entre las dos cimas.
- **SRUtxt**: misma estructura que los informes SRU de otros métodos SAR.

- **Aceptar o personalizar**: tras desplegar, la búsqueda que da más POS se acepta tal cual o se cambia en el mapa: mover, estirar, girar o poner medidas. Se ve
  al momento la POS frente a la de GARBÍ y se puede volver a ella. La aceptada sale en el Informe forward. Al actualizar el plan, la zona vuelve a ser la óptima.
- **Barcos con AIS** (solo hacia atrás): se carga un histórico (CSV, o el JSON de [AIS-catcher](https://github.com/jvde-github/AIS-catcher)) y salen los barcos que
  pasaron por donde pudo estar el objeto, a la misma hora, de más a menos. Pide entre qué horas pudo caer al agua: es lo que más ayuda. Con más de una hora sin
  señal no se supone el recorrido, se avisa. Dice a quién preguntar, no quién fue, y las embarcaciones sin AIS no salen. En simulación, un botón inventa barcos.
- **Informe backtrack** e **Informe forward**: el mismo botón, junto a «Copiar». Sale del cálculo en pantalla, sin desplegar: conclusión por horas, mapas con
  las curvas del 50, 75 y 90 % y el centro, coordenadas, viento, corriente y acierto medido con boyas. Hacia atrás separa lo pegado a la costa de lo que venía
  de mar abierto. Necesita Monte Carlo.
- **SAR Action**: cada unidad tiene su **Plan de acción (PDF)** y abajo está el completo, con la hoja general. Canales, coordinador,
  alturas e instrucciones se escriben en **Datos para las hojas**; lo vacío sale como «Por rellenar». Sale marcado como SIMULACIÓN
  mientras no se quite la marca. Viento, corriente y deriva del centro van a las horas de cada unidad. Los textos fijos (coordinador de la
  misión, partes, hallazgo, al salir) se recuerdan en el ordenador; los del caso se borran al calcular otro.
  `DERIVA_EMBLEMA` admite la ruta de una imagen para la cabecera.

El reparto no adelanta las franjas para seguir la deriva, ni tiene en cuenta la separación vertical entre aeronaves.

## Registro de guardia e informes

`informe.py` hace tres PDF: por salida, por guardia (cortes a las 08, 15 y 22 h locales) y por día (cierre a las 08 o a medianoche).

- Tras desplegar, **Registrar salidas**. Después, un toque por hito: sale, entra en zona, deja la zona, en base y parte cubierta.
- Solo suma lo confirmado. Lo previsto va en su propia tabla y lo que tiene datos incompletos se dice y no se suma.
- Lo hecho usa la misma teoría que el plan con las horas y la parte cubierta reales. Lo que cruza un relevo se reparte por tiempo.
- La POS no se suma entre búsquedas distintas. Millas y esfuerzo son estimados: todavía no hay AIS.
- El registro vive en el navegador. El motor compone el PDF y no guarda nada. Al llegar un corte se avisa; no se baja nada solo.

## SAR Report

`reporte.py` junta todas las búsquedas de un caso en un parte numerado: inicial, de seguimiento o final (Manual SAR II, 7.4 y 8.6).

- Sale del registro de guardia: situación, condiciones usadas, un mapa por búsqueda con lo cubierto en color, POS prevista y hecha,
  cronología y lo que falta. Solo cuenta lo confirmado; lo previsto y lo incompleto se avisa.
- Quien coordina escribe qué ha pasado y los próximos pasos; en el final, el análisis de la operación. Lo vacío sale «Por rellenar».
- También se copia como texto. No se envía a ningún sitio ni sustituye al SITREP de SIGO.
- Viento, corriente y ola son los del cálculo, no los observados. Las salidas registradas antes de este módulo no traen los datos del caso.

### Siguientes módulos

1. Traza para el AW139 (shapefile).
2. Trazas AIS: ruta pedida frente a la hecha, y barcos de paso que descuentan esfuerzo; POC actualizada tras cada búsqueda.
3. Gestor de capas: añadir, quitar y ordenar, también ficheros propios.

Pendiente: casos de hasta 10 días con animación cada
15 o 20 minutos, corriente de arrastre calculada con el viento de
48 h, dos lugares de siniestro en un mismo caso, wet/dry y escenario aeronáutico.

Pendiente: los patrones coordinados entre buque y aeronave, y los nocturnos con bengalas.

Tablas de los manuales: `manuales.py` las declara todas, con dónde se usa cada una o por qué no, y una prueba falla si falta alguna. Se ve en Ajustes de la respuesta, y los valores, con diseño propio, en Herramientas, «Consulta de tablas SAR»: salen del fichero privado, que no está en el repositorio. Pendientes: el patrón

Si el aviso dice dónde se perdió el contacto («al sur de Ibiza», «llegando a San Antonio», «a 10 millas al sur de…»), la búsqueda empieza ahí: lo navegado antes se dibuja con puntos y no se busca. Sin distancia, el contacto es un tramo de 30 mn de la ruta prevista, y se pide confirmar. Viento, corriente y ola se dibujan en todo el Mediterráneo occidental y, con un caso, en toda su ruta: lo que pasa en la zona SAR vecina decide lo que llega a la nuestra. POC, POD y POS nunca se enseñan como 100 %. Una embarcación nunca busca ni pasa por tierra: rodea lo que la corta o no se propone ahí; una aeronave, como mucho un 10 % de su traza.
de aeronave a la escucha de una radiobaliza (Manual SAR, 5-5) y la búsqueda por radar (5-6). Del IAMSAR II solo se tiene el apéndice N.

Prioridades acordadas: a) datos disponibles 24 h, los 365 días, hacia delante y hacia atrás; b) su calidad; c) ajustar el modelo a la
realidad; d) que la pantalla sea rápida; e) informes antes, durante y después de la búsqueda; f) datos externos (AIS) para evaluar lo
buscado; g) informe final; h) valorar funciones nuevas.

Disponibilidad en 2026, según los archivos (dice si el dato existe, no si llegó a su hora): corriente de SOCIB, 362 de 365 días (faltan el
4 de junio, el 20 de julio y el 22 de diciembre); fichero del radar de Ibiza, prácticamente todas las horas (sin mirar cuánta zona cubre cada una);
viento en boya, 99 % de las horas en Bahía de Palma, 84 % en Canal de Ibiza, 38 % en Sóller y 30 % en Porto Colom. De 188 pasadas
de viento desde el 28 de septiembre faltan una de AROME, una de ECMWF y ninguna de ARPEGE. La corriente de SOCIB
llega a las 7,9 h de su día (el 90 % antes de 9,9); en el catálogo no hay ficheros nuevos del 25 de marzo al 9 de abril, o se rehicieron después. SMOC
estuvo 4 días sin pasada en octubre. El radar mide el 61 % de las horas. En la zona del CCS Palma, AROME cubre el 97 % del mar, SOCIB el 99 %,
SAPO el 45 %, el radar el 3 % y las boyas, a 60 mn, el 56 %; los demás modelos, todo. Ver `validacion/d1_puntualidad.py`, `d2_cobertura.py` y `d3_informe.py`.

Fuentes por añadir: de Puertos del Estado se abren sin clave las corrientes costeras de Palma, Ibiza y Mahón (300-600 m, 72 h, desde 2022);
su viento HARMONIE pide usuario. De Copernicus Marine quedan los derivadores.

## Valores por revisar

`error_corriente_kt` (0,4 kt), `memoria_corriente_h` (8 h) y `minimo_deriva_kt` (0,3 kt) salen de comparar con boyas de
Baleares, hasta +48 h, y `error_viento_kt` (3,5 kt) y `memoria_viento_h` (8 h), con las boyas fijas: ver [validación](validacion/README.md).
`error_estima` (15 %) es el de una embarcación en el cuadro N-3 del IAMSAR II; en un buque o una aeronave grande es el 5 %. Los de `navegacion` son los de los cuadros N-1 y, si no se sabe cómo navegaba, N-2.

El abatimiento sale de la tabla de OpenDrift. Para «persona» da menos que el ejemplo del Manual SAR
(0,22 frente a 0,29 nudos con 20 de viento); `abatimientos` permite poner el valor oficial.

## Pruebas

```bash
python -m unittest tests.test_deriva_casos
python -m unittest tests.test_deriva tests.test_deriva_datos tests.test_deriva_plan
pip install httpx && python -m unittest tests.test_deriva_web
```
