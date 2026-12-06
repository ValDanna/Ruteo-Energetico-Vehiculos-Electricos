"""
franjas_horarias.py — Velocidad estandarizada por zona Y por hora del día.

Extiende la idea de "velocidad fija por localidad" (acordada en la reunión de
equipo) agregando una segunda dimensión: la hora a la que la persona se va a
mover. No cambia la física del modelo para nada — `modelo.py` e
`interfaz_grafo.py` siguen exactamente iguales, porque `v_kmh` siempre fue un
dato que la fórmula RECIBE, no algo que calcula por dentro. Este módulo solo
decide MEJOR qué número de v_kmh entregarle, antes de llamarla.

Sigue siendo determinístico: para la misma localidad y la misma franja
horaria, la velocidad es siempre la misma constante. Eso es justo lo que el
equipo quería (evitar que la ruta cambie con cada consulta), solo que ahora
la "constante" depende de dos cosas en vez de una.

--------------------------------------------------------------------------
Franjas horarias — basadas en las bandas de congestión que la Secretaría
Distrital de Movilidad (SDM) ya reconoce oficialmente (son las mismas que usa
el Pico y Placa para vehículos particulares):

    Pico mañana : 06:00 - 08:30
    Pico tarde  : 15:00 - 19:30   (cubre el ejemplo de 5-6 p.m.)
    Valle día   : 08:30 - 15:00
    Valle noche : 19:30 - 06:00   (cruza la medianoche)

Fuente: movilidadbogota.gov.co/pico-y-placa (horario vehículos particulares).

--------------------------------------------------------------------------
ACTUALIZACIÓN (sept-2026) — respaldo por franja ya tiene datos reales:
Antes, cuando una localidad no tenía dato propio, este módulo devolvía un
número neutro fijo (30 km/h, inventado, solo para que nada se cayera).
Ahora ese respaldo se reemplaza por un promedio REAL de toda la ciudad, uno
por franja horaria (ver `VELOCIDAD_CIUDAD_POR_FRANJA` más abajo), calculado a
partir del dataset abierto "Velocidades Bitcarrier Noviembre 2022" de la
Secretaría Distrital de Movilidad (SDM). Ver sección 2 para la metodología y
las limitaciones exactas.

ACTUALIZACIÓN 2 (sept-2026) — cruce por localidad ya hecho (parcial):
Se hizo el cruce espacial punto-en-polígono que faltaba: se tomó el punto
medio de cada tramo de vía del dataset de Bitcarrier y se comprobó dentro de
cuál polígono de localidad cae (polígonos oficiales de la Secretaría
Distrital de Planeación — SDP, ver fuente completa en la sección 2 más
abajo). Esto SÍ llena `VELOCIDAD_POR_ZONA_Y_FRANJA`, pero solo de forma
parcial: la muestra descargada para este cruce es más pequeña que la usada
para el respaldo de ciudad (`VELOCIDAD_CIUDAD_POR_FRANJA`), así que varias
localidades no tienen dato para las 4 franjas.

ACTUALIZACIÓN 3 (24-sept-2026) — 4 localidades más completadas; Sumapaz
confirmado sin cobertura (no es falta de muestreo):
Al revisar por qué Candelaria, Sumapaz, Antonio Nariño, Rafael Uribe Uribe y
Usme quedaban sin dato, se encontró que el servicio de Bitcarrier tiene
1,797,888 registros en total (los 7 días de la semana de noviembre 2022, no
solo miércoles) — la muestra original solo había usado ~2,400. Se volvió a
consultar el servicio, esta vez acotado al rectángulo de cada localidad
faltante, sin restringir día ni hora (para no dejar huecos, tal como se
decidió en equipo):

  - Antonio Nariño, Rafael Uribe Uribe, Usme y Candelaria SÍ tenían datos de
    sobra (entre 14 mil y 142 mil registros en su zona) — simplemente no
    habían caído en la muestra pequeña original. Ya están llenas abajo, con
    n entre 5 y 41 tramos por franja — bien por encima del umbral de 3.
  - Sumapaz dio CERO registros en todo su rectángulo, no solo en la muestra:
    su territorio (mayormente rural/páramo, al sur de la ciudad) queda fuera
    del área que cubren los sensores Bitcarrier por completo (el `extent`
    del servicio no llega tan al sur). **Esto no es una limitación de
    muestreo — es que la fuente de datos no mide ahí.** Sumapaz sigue
    (y seguirá) usando el respaldo de ciudad; hay que decirlo así en la
    tesis, no como "pendiente de más datos".

Con esto, 19 de 20 localidades tienen dato propio (todas menos Sumapaz).

ACTUALIZACIÓN 4 (26-sept-2026) — franja "madrugada" (23:00-6:00) resuelta con
dato real propio, por localidad (ya no comparte el número de valle_noche):
Se repitió exactamente la misma metodología de punto-en-polígono (sección 2
más abajo), esta vez consultando el servicio Bitcarrier en 3 horas dentro de
la ventana de madrugada — 0h, 2h y 4h de un miércoles de noviembre 2022 (las
mismas franjas horarias representativas que se usaron para pico_manana,
valle_dia, pico_tarde y valle_noche, solo que ahora para esta franja que
nunca se había muestreado). Se usó `geometryPrecision=5` y
`resultRecordCount=150` por consulta (bajado de 500 porque con más precisión
de geometría la respuesta se truncaba antes de completarse); las 3 consultas
devolvieron en total 450 tramos de vía, de los cuales 429 traían geometría
utilizable (21 sin geometría, descartados).

Resultado del cruce (mismo umbral de 3 muestras mínimas que el resto de la
tabla):
  - 16 de 20 localidades quedaron con dato propio de madrugada: antonio_nariño,
    barrios_unidos, bosa, chapinero, ciudad_bolivar, engativa, fontibon,
    kennedy, los_martires, puente_aranda, santa_fe, suba, teusaquillo,
    tunjuelito, usaquen y usme.
  - 4 localidades NO alcanzaron el umbral y siguen (para madrugada) en el
    respaldo de ciudad: candelaria (n=0, ninguna calle de la muestra cayó ahí
    en estas 3 horas — no es lo mismo que "sin cobertura", solo que esta
    muestra puntual no la tocó), rafael_uribe_uribe (n=2, quedó justo debajo
    del umbral), san_cristobal (n=0) y sumapaz (n=0, coherente con que ya se
    había confirmado que Bitcarrier no cubre su territorio en ninguna hora).
  - El respaldo de ciudad para madrugada también se recalculó con dato real:
    35.9 km/h (promedio de los 429 tramos), reemplazando el placeholder de
    31.2 km/h que antes copiaba el valor de valle_noche. Ver el detalle
    completo (metodología, script y advertencias) en la bitácora del
    proyecto, sección "Cálculo de velocidad de madrugada por localidad".

ACTUALIZACIÓN 5 (26-sept-2026, misma sesión) — ampliada la muestra de
madrugada de 3 a 7 horas; 2 de las 4 localidades pendientes se completaron:
Emily pidió específicamente resolver candelaria, san_cristobal y
rafael_uribe_uribe (sumapaz se sabía de antemano que no se puede resolver
así, por la falta total de cobertura del sensor en su territorio). Se
repitió la misma consulta a Bitcarrier agregando las 4 horas de la ventana
23:00-6:00 que faltaban (23h, 1h, 3h, 5h) a las 3 ya usadas (0h, 2h, 4h),
para un total de 7 horas muestreadas. Resultado tras el cruce ampliado
(994 tramos con geometría utilizable en total, de las 7 horas juntas):
  - san_cristobal SÍ se completó: pasó de n=0 a n=9 (26.7 km/h) — sí tenía
    calles en la muestra, solo no habían caído en las 3 horas originales.
  - rafael_uribe_uribe SÍ se completó: pasó de n=2 a n=7 (26.8 km/h) — mismo
    caso, estaba justo debajo del umbral con la muestra chica.
  - candelaria SIGUE en n=0 incluso con las 7 horas — es la localidad más
    pequeña de Bogotá y, a diferencia de sumapaz, no hay evidencia de que el
    sensor no la cubra (sí tiene datos para las otras 4 franjas, ver más
    abajo), simplemente ninguna de las 7 horas de madrugada muestreadas tocó
    una calle dentro de su polígono. Con más horas (las 3 restantes de la
    ventana: 24h ya cubierta como 0h, y quedaría revisar si acaso faltó
    alguna) es razonable esperar que también se complete, pero por ahora
    sigue en el respaldo de ciudad para esta franja específica.
  - Todas las demás localidades que ya tenían dato ganaron muestra (por
    ejemplo usaquén pasó de n=57 a n=173) y sus promedios se recalcularon
    con el total de 7 horas — los números de abajo ya reflejan este cálculo
    ampliado, no el de 3 horas de la ACTUALIZACIÓN 4.
  - El respaldo de ciudad para madrugada se recalculó también: 35.4 km/h
    (994 tramos), prácticamente igual al valor de 3 horas (35.9), lo que da
    confianza en que el número ya era estable con la muestra más chica.
Con esto, 18 de 20 localidades tienen dato propio de madrugada (todas menos
candelaria y sumapaz).
"""

from dataclasses import dataclass
from typing import Dict, Optional

# ---------------------------------------------------------------------------
# 1. Definición de las franjas horarias
# ---------------------------------------------------------------------------

@dataclass
class Franja:
    nombre: str
    hora_inicio: float   # hora del día, 0-24, puede tener .5 para media hora
    hora_fin: float


# ACTUALIZACIÓN (25-sept-2026): rediseño de las franjas a pedido de Emily.
#   1. valle_dia se extendió de 8.5-15.0 a 8.5-16.0 (una hora más de tarde).
#   2. Lo que antes era una sola franja "valle_noche" (19.5-6.0, cruzando la
#      medianoche) se partió en dos: "valle_noche" ahora es solo 20.0-23.0, y
#      se creó "madrugada" (23.0-6.0) como franja nueva e independiente.
#   3. pico_tarde se ajustó a 16.0-20.0 (antes 15.0-19.5) para que no quede un
#      hueco de 30 min entre el fin de pico_tarde y el nuevo inicio de
#      valle_noche a las 20.0 — este ajuste NO lo pidió Emily explícitamente,
#      se hizo para que franja_de() no reviente para ninguna hora del día;
#      queda documentado aquí para que se revise si no era lo que se quería.
#
# IMPORTANTE — qué datos reales siguen sirviendo y cuál quedó sin dato propio:
#   Los 4 muestreos originales de Bitcarrier se hicieron a las 7h, 12h, 17h y
#   22h (una hora por franja vieja). Las tres primeras (7, 12, 17) siguen
#   cayendo dentro de sus franjas ya renombradas/reacomodadas (pico_manana,
#   valle_dia, pico_tarde), así que TODOS los datos de VELOCIDAD_POR_ZONA_Y_FRANJA
#   siguen siendo válidos sin tocar una fila. La hora 22 también sigue cayendo
#   dentro del nuevo valle_noche (20-23), así que esos datos también siguen
#   sirviendo — de hecho ahora describen mejor su franja, porque antes una
#   sola muestra a las 22h representaba una ventana mucho más ancha
#   (19:30-6:00) y ahora representa una más angosta y parecida a la hora real
#   de muestreo (20:00-23:00).
#   El problema es "madrugada" (23:00-6:00): NUNCA se muestreó ninguna hora
#   dentro de esa ventana específica — no hay un dato propio para ella, ni en
#   VELOCIDAD_POR_ZONA_Y_FRANJA ni en VELOCIDAD_CIUDAD_POR_FRANJA. Ver la nota
#   en VELOCIDAD_CIUDAD_POR_FRANJA más abajo sobre cómo se resolvió esto por
#   ahora (de forma provisional, no con un dato nuevo).
FRANJAS = [
    Franja("pico_manana", 6.0, 8.5),
    Franja("valle_dia", 8.5, 16.0),
    Franja("pico_tarde", 16.0, 20.0),
    Franja("valle_noche", 20.0, 23.0),
    Franja("madrugada", 23.0, 6.0),      # NUEVA — cruza la medianoche
]


def franja_de(hora: float) -> str:
    """Dado un momento del día (0-24, ej. 17.5 = 5:30 p.m.), devuelve el
    nombre de la franja horaria a la que pertenece."""
    hora = hora % 24.0
    for f in FRANJAS:
        if f.hora_inicio <= f.hora_fin:
            if f.hora_inicio <= hora < f.hora_fin:
                return f.nombre
        else:  # franja que cruza la medianoche (valle_noche)
            if hora >= f.hora_inicio or hora < f.hora_fin:
                return f.nombre
    raise ValueError(f"No se pudo ubicar la hora {hora} en ninguna franja")


# ---------------------------------------------------------------------------
# 2. Tabla de velocidades por zona y franja — PRIMERA VERSIÓN CON DATOS REALES
# ---------------------------------------------------------------------------
# Estructura: { "nombre_localidad": { "nombre_franja": velocidad_kmh } }
#
# FUENTES (regla del proyecto: "ningún número entra sin fuente"):
#   1) Velocidad por calle y hora:
#      Dataset "Velocidades Bitcarrier Noviembre 2022", Secretaría Distrital
#      de Movilidad (SDM), licencia CC BY 4.0, ArcGIS FeatureServer:
#      https://services2.arcgis.com/NEwhEo9GGSHXcRXV/arcgis/rest/services/
#      Velocidades_Bitcarrier_Noviembre_2022/FeatureServer
#      (mismo dataset que alimenta VELOCIDAD_CIUDAD_POR_FRANJA, sección 2bis).
#   2) Polígonos de las localidades para el cruce espacial:
#      Dataset "Localidad. Bogotá D.C", Secretaría Distrital de Planeación
#      (SDP), licencia CC BY 4.0, actualizado 2022-08-05:
#      https://datosabiertos.bogota.gov.co/dataset/localidad-bogota-d-c
#      (servicio ArcGIS: serviciosgis.catastrobogota.gov.co/.../localidad/MapServer)
#
# METODOLOGÍA del cruce (punto-en-polígono):
#   - Para 4 horas representativas (una por franja: 7h, 12h, 17h, 22h de un
#     miércoles de noviembre 2022) se descargó la geometría (forma real de la
#     calle) de cada tramo de vía junto con su VEL_PROMEDIO.
#   - Se tomó el punto medio de cada tramo y se verificó dentro de cuál
#     polígono de localidad cae (los polígonos de la SDP se simplificaron
#     ligeramente para poder descargarlos, así que hay un margen de error
#     pequeño para calles justo en el borde entre dos localidades).
#   - Se promediaron los VEL_PROMEDIO de todos los tramos asignados a cada
#     par (localidad, franja).
#
# LIMITACIÓN IMPORTANTE — tamaño de muestra:
#   Esta muestra es MÁS PEQUEÑA que la usada para el respaldo de ciudad
#   (~70-100 tramos por hora, solo 4-7 horas por franja, en vez de 24). Por
#   eso:
#   - Solo se incluyen aquí las celdas (localidad, franja) con 3 o más
#     tramos de muestra; con menos de 3 el número es demasiado ruidoso y se
#     prefiere usar el respaldo de ciudad (ver `velocidad_kmh()`).
#   - Candelaria y Sumapaz no tienen ningún dato para pico_manana/valle_dia/
#     pico_tarde/valle_noche (ninguna calle de la muestra cayó en sus
#     polígonos en esas horas) y también usan el respaldo de ciudad ahí.
#   - Rafael Uribe Uribe sí tuvo calles asignadas para esas 4 franjas, pero
#     con menos de 3 muestras, así que tampoco entra todavía a esa parte de
#     la tabla.
#   - Para "madrugada" específicamente (7 horas: 23h,0h,1h,2h,3h,4h,5h — ver
#     ACTUALIZACIÓN 4 y 5 en el docstring del archivo) el patrón de huecos es
#     distinto: San Cristóbal y Rafael Uribe Uribe ya se completaron al
#     ampliar de 3 a 7 horas muestreadas; solo Candelaria y Sumapaz quedan en
#     0 muestras y usan respaldo de ciudad solo para madrugada, aunque sí
#     tengan dato propio en otras franjas (excepto Sumapaz, que no tiene
#     ninguna fila propia en absoluto).
#   Es un punto de partida real y sourced, no el resultado final: con más
#   horas muestreadas (las otras horas del día sin cubrir todavía) esta tabla
#   se puede completar y hacer más robusta sin cambiar la estructura ni el
#   código.

VELOCIDAD_POR_ZONA_Y_FRANJA: Dict[str, Dict[str, float]] = {
    "barrios_unidos": {"pico_manana": 24.5, "valle_dia": 19.1, "pico_tarde": 20.1, "madrugada": 40.1},  # n=4,3,9 | madrugada n=54 (7 horas: 23,0-5)
    "bosa": {"pico_tarde": 23.7, "madrugada": 37.6},  # n=4 | madrugada n=14
    "chapinero": {"pico_manana": 23.7, "valle_dia": 19.4, "pico_tarde": 17.7, "valle_noche": 31.1, "madrugada": 32.0},  # n=11,5,5,3 | madrugada n=109
    "ciudad_bolivar": {"pico_tarde": 30.3, "madrugada": 43.8},  # n=4 | madrugada n=18
    "engativa": {"pico_manana": 17.3, "valle_dia": 23.3, "pico_tarde": 12.9, "valle_noche": 32.7, "madrugada": 39.4},  # n=5,8,5,9 | madrugada n=78
    "fontibon": {"pico_tarde": 18.7, "madrugada": 37.5},  # n=5 | madrugada n=19
    "kennedy": {"valle_dia": 15.6, "pico_tarde": 20.9, "valle_noche": 20.7, "madrugada": 35.3},  # n=4,6,13 | madrugada n=66
    "los_martires": {"pico_manana": 21.3, "pico_tarde": 38.9, "madrugada": 35.3},  # n=5,3 | madrugada n=39
    "puente_aranda": {"pico_manana": 24.4, "pico_tarde": 14.9, "valle_noche": 30.0, "madrugada": 39.1},  # n=6,11,6 | madrugada n=58
    "san_cristobal": {"pico_manana": 16.0, "madrugada": 26.7},  # n=4 | madrugada n=9 (recién completado, ver ACTUALIZACIÓN 5)
    "santa_fe": {"valle_dia": 20.1, "valle_noche": 22.0, "madrugada": 27.6},  # n=6,9 | madrugada n=63
    "suba": {"pico_manana": 20.1, "valle_dia": 30.9, "pico_tarde": 16.3, "valle_noche": 29.8, "madrugada": 40.0},  # n=10,4,9,14 | madrugada n=119
    "teusaquillo": {"pico_manana": 16.3, "valle_dia": 15.3, "pico_tarde": 14.2, "valle_noche": 28.9, "madrugada": 33.7},  # n=4,12,5,12 | madrugada n=121
    "tunjuelito": {"pico_tarde": 20.7, "madrugada": 40.5},  # n=3 | madrugada n=19
    "usaquen": {"pico_manana": 20.8, "valle_dia": 20.8, "valle_noche": 23.0, "madrugada": 33.4},  # n=13,21,3 | madrugada n=173
    # --- agregadas 24-sept-2026 (ver ACTUALIZACIÓN 3): mismo dataset
    # Bitcarrier, esta vez consultado por rectángulo de localidad y sin
    # restringir día/hora (los 7 días de noviembre 2022, no solo miércoles).
    "candelaria": {"pico_manana": 13.1, "valle_dia": 11.8, "pico_tarde": 15.5, "valle_noche": 32.5},  # n=14,27,20,41 | madrugada: sin dato en ninguna de las 7 horas muestreadas (23,0-5; n=0), usa respaldo de ciudad
    "antonio_nariño": {"pico_manana": 24.5, "valle_dia": 18.8, "pico_tarde": 22.2, "valle_noche": 26.6, "madrugada": 32.4},  # n=8,13,13,25 | madrugada n=19
    "rafael_uribe_uribe": {"pico_manana": 14.5, "valle_dia": 16.5, "pico_tarde": 13.2, "valle_noche": 26.3, "madrugada": 26.8},  # n=6,9,5,22 | madrugada n=7 (recién completado, ver ACTUALIZACIÓN 5)
    "usme": {"pico_manana": 27.3, "valle_dia": 27.2, "pico_tarde": 19.9, "valle_noche": 35.4, "madrugada": 34.4},  # n=12,24,17,30 | madrugada n=9
    # sumapaz: CONFIRMADO sin ningún registro Bitcarrier en todo su territorio
    # (0 de 0 en consulta por rectángulo completo, 24-sept-2026) — no es falta
    # de muestreo, los sensores no cubren esa zona. Sigue en respaldo de ciudad
    # (también para madrugada: 0 de 0 en las 7 horas muestreadas, coherente).
}


# ---------------------------------------------------------------------------
# 2bis. Respaldo REAL por franja (promedio de toda la ciudad, sin distinguir
#       localidad) — reemplaza el antiguo valor fijo de 30 km/h.
# ---------------------------------------------------------------------------
#
# FUENTE (regla del proyecto: "ningún número entra sin fuente"):
#   Dataset  : "Velocidades Bitcarrier Noviembre 2022"
#   Dueño    : Secretaría Distrital de Movilidad de Bogotá (SDM)
#   Licencia : CC BY 4.0
#   Acceso   : ArcGIS FeatureServer público —
#     https://services2.arcgis.com/NEwhEo9GGSHXcRXV/arcgis/rest/services/
#     Velocidades_Bitcarrier_Noviembre_2022/FeatureServer
#   Qué mide : velocidad promedio (VEL_PROMEDIO, km/h) por tramo de vía,
#              agregada por cuarto de hora, medida por sensores Bitcarrier
#              (detección de dispositivos WiFi/Bluetooth) que operaba la SDM.
#
# METODOLOGÍA de este cálculo (deliberadamente simple, documentada para poder
# mejorarla después):
#   - Se tomó un día representativo: todos los "Miércoles" de noviembre 2022
#     (día típico entre semana, ni pico de fin de semana ni festivo).
#   - Para cada una de las 24 horas del día se pidieron ~100 registros de
#     VEL_PROMEDIO (la API tiene un límite de transferencia por consulta;
#     el campo `exceededTransferLimit=true` confirma que hay más registros
#     de los que se descargaron, o sea que esto es una MUESTRA, no el
#     universo completo de esa hora).
#   - Se promediaron esos ~100 valores por hora, y luego se promediaron las
#     horas dentro de cada franja (ponderando por cantidad de muestras).
#   - Es un promedio de TODA LA CIUDAD (todos los tramos de vía mezclados),
#     NO por localidad. Por eso sigue siendo solo un respaldo general y no
#     reemplaza la tabla `VELOCIDAD_POR_ZONA_Y_FRANJA`.
#
# LIMITACIONES a tener presentes (para la sustentación):
#   - Los datos son de noviembre 2022 (~4 años antes de esta versión), porque
#     es el último mes que la SDM publicó con este sensor antes de migrar a
#     un convenio de datos con Waze en 2022 (no público para terceros).
#   - Un solo día de la semana, no un promedio de varias semanas.
#   - Muestra parcial por hora (~100 de un total mayor no descargado), no el
#     dataset completo (~2 millones de registros en total).
#
# Cálculo reproducible: los 24 promedios por hora y el detalle de la consulta
# están en la bitácora del proyecto (ver conversación de set-2026).
# ACTUALIZACIÓN (25-sept-2026): al partir "valle_noche" en dos franjas
# (valle_noche 20-23 y madrugada 23-6, ver sección 1), este diccionario quedó
# con un problema real que hubo que dejar explícito: el número 31.2 km/h de
# "valle_noche" NUNCA fue calculado para 20-23 específicamente — se calculó
# para TODA la ventana vieja (19:30 a 6:00 de la madrugada, ~1000 muestras),
# que en ese momento correspondía a la SUMA de las dos franjas nuevas, no a
# una sola. "valle_noche" se dejó así (sigue siendo el valor heredado de la
# ventana vieja) porque es la franja con menos urgencia de recalcular — el
# problema real estaba en "madrugada", que se resuelve a continuación.
#
# ACTUALIZACIÓN 2 (26-sept-2026) — "madrugada" ya tiene su propio dato real,
# separado de "valle_noche" (ver ACTUALIZACIÓN 4 en el docstring del
# archivo para la metodología completa): se consultó Bitcarrier en 0h, 2h y
# 4h de un miércoles de noviembre 2022 (429 tramos con geometría utilizable
# en total) y se promediaron todos los VEL_PROMEDIO obtenidos, sin distinguir
# localidad (ese cruce por localidad SÍ se hizo y quedó en
# VELOCIDAD_POR_ZONA_Y_FRANJA más arriba; este número de aquí es solo el
# respaldo cuando una localidad no tiene fila propia para madrugada). El
# placeholder de 31.2 km/h (heredado de valle_noche) queda reemplazado por
# 35.9 km/h, que sí es un promedio calculado específicamente para la ventana
# 23:00-6:00.
VELOCIDAD_CIUDAD_POR_FRANJA: Dict[str, float] = {
    "pico_manana": 22.2,   # horas 6-8, n=297 muestras
    "valle_dia": 20.6,     # horas 9-14, n=597 muestras
    "pico_tarde": 17.9,    # horas 15-19, n=500 muestras
    "valle_noche": 31.2,   # heredado del cálculo viejo 19:30-6:00 (n=1000, incluye lo que hoy es "madrugada"); no recalculado todavía de forma independiente
    "madrugada": 35.4,     # REAL: promedio propio de las 7 horas de la ventana (23,0,1,2,3,4,5), n=994 tramos (26-sept-2026) — ver ACTUALIZACIÓN 4 y 5 en el docstring
}


def velocidad_kmh(
    zona: str,
    hora: float,
    tabla: Optional[Dict[str, Dict[str, float]]] = None,
    velocidad_respaldo: Optional[float] = None,
) -> float:
    """Busca la velocidad estándar (km/h) de una zona a una hora dada.

    zona              : nombre de la localidad/barrio, tal como está en `tabla`.
    hora              : momento del día, 0-24 (ej. 17.5 = 5:30 p.m.).
    tabla             : de dónde leer los datos; por defecto usa
                        VELOCIDAD_POR_ZONA_Y_FRANJA (ya tiene 15 de 20
                        localidades, parcial — ver sección 2 más arriba).
    velocidad_respaldo: qué devolver si la zona/franja no tiene dato propio
                        cargado. Si se deja en None (recomendado), se usa el
                        promedio REAL de la ciudad para esa franja
                        (`VELOCIDAD_CIUDAD_POR_FRANJA`, fuente: Bitcarrier
                        Noviembre 2022 — ver arriba). Solo pásale un número
                        aquí si quieres forzar otro valor a propósito (por
                        ejemplo, en una prueba).

    Devuelve: velocidad en km/h, lista para pasarle directo a
    `interfaz_grafo.consumo_arco_kwh(..., v_kmh=..., ...)`.
    """
    tabla = tabla if tabla is not None else VELOCIDAD_POR_ZONA_Y_FRANJA
    f = franja_de(hora)
    respaldo = velocidad_respaldo if velocidad_respaldo is not None else VELOCIDAD_CIUDAD_POR_FRANJA[f]
    return tabla.get(zona, {}).get(f, respaldo)


# ---------------------------------------------------------------------------
# 3. Ejemplo de cómo se conecta con lo que ya existe (no requiere cambiar nada)
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    from interfaz_grafo import consumo_arco_kwh

    # "chapinero" ya tiene fila propia en VELOCIDAD_POR_ZONA_Y_FRANJA (con las
    # 4 franjas), así que estos ejemplos usan el dato real de esa localidad,
    # no el respaldo de ciudad. Compara con "sumapaz", que no tiene fila
    # propia y sí cae en el respaldo (VELOCIDAD_CIUDAD_POR_FRANJA).
    zona = "chapinero"
    for hora_ejemplo in [7.0, 12.0, 17.5, 22.0]:
        v = velocidad_kmh(zona, hora_ejemplo)
        f = franja_de(hora_ejemplo)
        consumo = consumo_arco_kwh(
            vehiculo_id="byd_dolphin_449",
            longitud_m=500,
            pendiente_pct=4.0,
            v_kmh=v,               # <- aquí es el único punto de contacto
            ciudad="bogota",
        )
        print(f"{hora_ejemplo:5.1f} h ({f:12s}) -> v={v:5.1f} km/h "
              f"-> consumo del arco: {consumo*1000:6.1f} Wh")

    print()
    print("Comparación con una localidad SIN fila propia (usa respaldo de ciudad):")
    zona = "sumapaz"
    for hora_ejemplo in [7.0, 12.0, 17.5, 22.0]:
        v = velocidad_kmh(zona, hora_ejemplo)
        f = franja_de(hora_ejemplo)
        print(f"{hora_ejemplo:5.1f} h ({f:12s}) -> v={v:5.1f} km/h (respaldo de ciudad)")
