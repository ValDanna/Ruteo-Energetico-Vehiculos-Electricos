"""
interfaz_grafo.py — Punto de entrada único para el equipo de ruteo.

Esta es LA función que se conecta al grafo: recibe un arco de la malla vial
(longitud, pendiente, velocidad permitida) y un vehículo, y devuelve cuánta
energía de la batería consume ese arco. No reimplementa la física — llama
directo a `consumo_por_arco()` de `modelo.py`, que ya está validada contra el
consumo WLTP declarado del BYD Dolphin con +5.5% de error (ver
bitacora_modelo_consumo.md, paso 3) y que ya tiene corregido el bug de
`v_min_regen` (decisión 6 de la bitácora) que producía pesos de arista con
signo equivocado en tramos lentos.

No se toca `modelo.py` para nada: este archivo es una capa delgada encima.

OBJETIVO DE RUTEO (confirmado con el equipo, sept-2026): la ruta que se busca
es la de MENOR CONSUMO ENERGÉTICO TOTAL entre origen y destino — no la más
rápida ni la más corta. La duración o longitud del trayecto no es un criterio
de búsqueda: una ruta más larga o más lenta es preferible si en total gasta
menos batería. Por eso el peso de cada arista del grafo es directamente
`consumo_arco_kwh()` (o su versión en Wh, `peso_arco_grafo()`), sin combinarlo
con ningún otro criterio.

Uso típico desde el módulo del grafo (de la compañera de pendientes / del
compañero de estaciones de carga):

    from interfaz_grafo import consumo_arco_kwh

    peso_arco = consumo_arco_kwh(
        vehiculo_id="byd_dolphin_449",
        longitud_m=350,
        pendiente_pct=6.2,     # + = subida, - = bajada (viene del módulo de pendientes)
        v_kmh=35,              # velocidad de vía o velocidad real de la localidad/hora
        ciudad="bogota",
    )
    # peso_arco puede ser NEGATIVO en bajadas pronunciadas (recarga la
    # batería) — y eso es exactamente lo que este objetivo busca aprovechar:
    # una ruta más larga que baja más puede terminar gastando MENOS energía
    # neta que una más corta y plana. Pero un peso negativo rompe la garantía
    # de Dijkstra (que asume pesos >= 0), así que el algoritmo de búsqueda
    # debe usar BELLMAN-FORD, no Dijkstra.
    #
    # Bellman-Ford es seguro aquí porque en este grafo NO puede existir un
    # ciclo negativo: cualquier circuito cerrado vuelve a la misma altura (el
    # término gravitacional neto de una vuelta completa es cero), mientras
    # que la rodadura, el arrastre aerodinámico y las pérdidas de
    # tracción/regeneración siempre restan energía, nunca la regalan — así
    # que la energía total de cualquier ciclo cerrado real es siempre >= 0.
    # Ver bitácora §27.4-ter (punto 3) para la verificación de este argumento
    # contra los parámetros reales de la flota, y §27.6 para el registro de
    # esta decisión de objetivo.
    #
    # Nota de diseño: si en algún momento se necesita acotar cuánto se alarga
    # o se demora la ruta de menor consumo (para evitar un rodeo exagerado con
    # tal de aprovechar una bajada lejana), eso se maneja como un filtro
    # posterior sobre un conjunto de rutas candidatas (p. ej. k-caminos más
    # cortos en energía, descartando los que se alejen demasiado en distancia
    # o tiempo), no como parte de esta función ni del peso de arista.

Si se necesita la traza completa de un trayecto (varios arcos consecutivos, o
un perfil de velocidad segundo a segundo en vez de velocidad constante por
arco), usar `consumo_traza()` de `modelo.py` directamente — esta interfaz
solo cubre el caso "un arco, velocidad constante", que es el que alimenta los
pesos de las aristas.
"""

from dataclasses import dataclass
from typing import List, Optional, Union

from modelo import consumo_por_arco
from parametros import densidad_ciudad
from vehiculos_flota import vehiculo as _obtener_vehiculo, FLOTA
from franjas_horarias import velocidad_kmh, franja_de


def vehiculos_disponibles() -> list:
    """Ids de vehículo que acepta `consumo_arco_kwh` (para poblar un selector en el front)."""
    return sorted(FLOTA)


def consumo_arco_kwh(
    vehiculo_id: str,
    longitud_m: float,
    pendiente_pct: float,
    v_kmh: float,
    ciudad: str = "bogota",
    masa_extra_kg: float = 0.0,
) -> float:
    """Energía (kWh) que consume un arco del grafo a velocidad constante.

    vehiculo_id     : clave de `vehiculos_flota.FLOTA`, p.ej. "byd_dolphin_449".
                      Ver `vehiculos_disponibles()`.
    longitud_m      : largo del arco RECORRIDO, en metros -- es decir, la
                      distancia a lo largo de la pendiente (la que de verdad
                      recorren las ruedas), NO la distancia horizontal /
                      proyectada en el mapa. La fórmula de la gravedad usa
                      sen(θ) × longitud_m para obtener el desnivel exacto, y
                      esa igualdad (sen(θ) × longitud = desnivel) solo es
                      cierta si longitud_m es la distancia inclinada -- con
                      distancia horizontal el desnivel real es tan(θ) ×
                      horizontal, un valor distinto y mayor. El mismo error
                      de unidades también subestima, en la misma proporción,
                      la rodadura, la aerodinámica y los auxiliares (todos se
                      calculan aquí como potencia(v) × tiempo, y tiempo =
                      longitud_m / v -- si longitud_m viene corta, el tiempo
                      -- y por tanto TODA la energía del arco, no solo la
                      gravedad -- sale corto también, en la misma proporción).
                      Si el grafo mide distancia horizontal (lo usual en
                      datos de mapas/GIS), hay que convertirla ANTES de
                      llamar esta función:
                          longitud_m = horizontal_m * sqrt(1 + (pendiente_pct/100)**2)
                      (equivale a 1/cos(θ); es una conversión EXACTA, no una
                      aproximación, porque pendiente_pct/100 = tan(θ) por
                      construcción -- ver identidad sec²θ = 1+tan²θ). A
                      pendientes típicas de Bogotá (6-10%) la diferencia es
                      pequeña (0.2-0.5%); a partir de ~20% empieza a importar,
                      y a 50% de pendiente usar la horizontal subestima el
                      consumo total del arco en ~10.6% -- ver bitácora §27.8.
    pendiente_pct   : pendiente del arco en % (rise/run × 100). Positiva en
                      subida, negativa en bajada — así la entrega el módulo
                      de pendientes de la compañera (misma convención que
                      `pendiente_desde_elevacion` en modelo.py).
                      IMPORTANTE: esta función recibe UN solo valor de
                      pendiente y lo trata como constante en todo el arco —
                      no promedia ni acumula subidas y bajadas internas. Si
                      un arco del grafo sube y luego baja (o viceversa) antes
                      de llegar al siguiente nodo, pasar la pendiente
                      "neta" (extremo a extremo, tipo (elev_fin - elev_inicio)
                      / longitud) SUBESTIMA el consumo real, porque el
                      trabajo gravitacional de subir y bajar no se cancela a
                      nivel de batería (eta_traccion=0.88 < 1 al subir,
                      eta_regen=0.70 x frac_regen=0.85 < 1 al bajar — ver
                      parametros.py). Responsabilidad del módulo de grafo:
                      partir cada arco en el nodo donde la pendiente cambia
                      de signo, de modo que cada arco que llega aquí tenga
                      pendiente de un solo sentido (monótona).
    v_kmh           : velocidad a la que se recorre el arco (límite de vía,
                      o velocidad media si ya se tiene de datos de tráfico).
    ciudad          : "bogota" | "medellin" | "wltp" — fija la densidad del
                      aire (afecta el término aerodinámico; a 2600 m en
                      Bogotá es ~25% menor que en homologación).
    masa_extra_kg   : pasajeros/carga por encima de la masa de ensayo del
                      vehículo (0 = solo conductor, ya incluido en m_ensayo).

    Devuelve kWh. Puede ser negativo (el arco recarga la batería) — ver nota
    de Bellman-Ford / A* con potenciales en el docstring del módulo.
    """
    if longitud_m < 0:
        raise ValueError(
            f"longitud_m no puede ser negativa (se recibió {longitud_m}). "
            "Un arco de longitud negativa no representa ninguna vía real — "
            "revisar el módulo que genera la geometría del grafo."
        )
    if v_kmh < 0:
        raise ValueError(
            f"v_kmh no puede ser negativa (se recibió {v_kmh}). "
            "Usar 0 para un arco sin movimiento (consumo/tiempo nulos), "
            "nunca un valor negativo."
        )

    params = _obtener_vehiculo(vehiculo_id)
    rho = densidad_ciudad(ciudad)

    if masa_extra_kg:
        # consumo_por_arco no expone masa_extra directamente (a diferencia de
        # consumo_traza); se aplica aquí sumándola a la masa de ensayo de una
        # copia de los parámetros, sin tocar el objeto original de la flota.
        params.m_ensayo = params.m_ensayo + masa_extra_kg

    return consumo_por_arco(
        longitud_m=longitud_m,
        pendiente_pct=pendiente_pct,
        v_kmh=v_kmh,
        params=params,
        rho=rho,
    )


def peso_arco_grafo(
    vehiculo_id: str,
    longitud_m: float,
    pendiente_pct: float,
    v_kmh: float,
    ciudad: str = "bogota",
    unidad: str = "wh",
) -> float:
    """Igual que `consumo_arco_kwh`, pero en Wh (útil si el grafo pesa las
    aristas como enteros para evitar problemas de precisión de punto flotante
    en el algoritmo de caminos mínimos). `unidad` = "wh" | "kwh".
    """
    kwh = consumo_arco_kwh(vehiculo_id, longitud_m, pendiente_pct, v_kmh, ciudad)
    return kwh * 1000.0 if unidad == "wh" else kwh


@dataclass
class AtributosArco:
    """Los números de un arco para el grafo de ruteo. `consumo_kwh` es el
    criterio de búsqueda (el peso de la arista); `tiempo_s`/`tiempo_min` NO
    se usan para decidir la ruta — se calculan y se entregan solo para poder
    INFORMARLE al usuario cuánto dura la ruta finalmente elegida, ya que el
    objetivo de ruteo es minimizar energía sin importar la duración."""
    tiempo_s: float
    tiempo_min: float
    consumo_kwh: float
    v_kmh_usada: float
    franja_usada: str


def atributos_arco(
    vehiculo_id: str,
    longitud_m: float,
    pendiente_pct: float,
    localidad: str,
    hora_salida_h: float,
    ciudad: str = "bogota",
    masa_extra_kg: float = 0.0,
) -> AtributosArco:
    """Consumo de un arco usando la velocidad estándar de SU localidad a la
    hora de salida del viaje, más el tiempo resultante (informativo).

    Por qué hace falta la velocidad si el objetivo es solo energía: v_kmh
    afecta directamente el consumo (términos de rodadura y aerodinámica), así
    que sigue siendo una entrada necesaria de la física — lo que cambia es
    que el tiempo que resulta de esa velocidad ya no se usa para decidir la
    ruta, solo para reportarla.

    Uso esperado: el algoritmo de búsqueda llama esta función una vez por
    cada arco candidato, usa `consumo_kwh` como peso de arista (con
    Bellman-Ford, ver docstring del módulo) para armar y comparar rutas
    completas, y al final le muestra al usuario la de menor consumo total,
    junto con el tiempo estimado de esa ruta (no de la más rápida).

    localidad     : localidad/barrio de ESTE arco puntual (la entrega el
                    módulo de mapas de la compañera de pendientes; arcos
                    distintos de la misma ruta pueden tener localidades
                    distintas — así se tiene en cuenta un viaje que cruza
                    varias localidades).
    hora_salida_h : hora de salida de TODO el viaje (0-24), fija una sola vez
                    al iniciar la consulta. Se usa esa misma hora — y por lo
                    tanto la misma franja horaria — para todos los arcos de
                    todas las rutas candidatas, en vez de recalcular la franja
                    arco por arco según el tiempo acumulado de viaje. Es una
                    simplificación deliberada: mantiene el resultado
                    determinístico y evita resolver un problema de "ruteo
                    dependiente del tiempo" mucho más complejo. Razonable
                    para trayectos urbanos que duran bastante menos que el
                    ancho de una franja (varias horas) — documentado como
                    simplificación conocida, igual que las otras decisiones
                    de modelado de la bitácora.
    """
    v = velocidad_kmh(localidad, hora_salida_h)
    kwh = consumo_arco_kwh(vehiculo_id, longitud_m, pendiente_pct, v, ciudad, masa_extra_kg)
    tiempo_s = longitud_m / (v / 3.6) if v > 0 else float("inf")
    return AtributosArco(
        tiempo_s=tiempo_s,
        tiempo_min=tiempo_s / 60.0,
        consumo_kwh=kwh,
        v_kmh_usada=v,
        franja_usada=franja_de(hora_salida_h),
    )


@dataclass
class ResultadoRuta:
    """Resultado de evaluar una ruta COMPLETA (varios arcos encadenados)."""
    consumo_total_kwh: float   # el criterio de ruteo: comparar esto entre rutas candidatas
    tiempo_total_min: float    # informativo únicamente, no se usa para decidir
    detalle: List[AtributosArco]  # un AtributosArco por arco, en el mismo orden de la ruta


def consumo_ruta_kwh(
    vehiculo_id: str,
    arcos: List[dict],
    hora_salida_h: Optional[float] = None,
    ciudad: str = "bogota",
    masa_extra_kg: float = 0.0,
) -> ResultadoRuta:
    """Consumo energético TOTAL de una ruta completa ya armada por el
    algoritmo de búsqueda del grafo — este es el número que se usa para
    comparar rutas candidatas entre sí y elegir la de menor consumo (el
    objetivo de ruteo del proyecto, ver docstring del módulo). No hace
    ninguna búsqueda de camino: solo SUMA el consumo de los arcos que ya
    le pasan, en el orden en que se los pasan.

    vehiculo_id   : igual que en `consumo_arco_kwh`.
    arcos         : la ruta, en orden, como una lista de dicts. Cada dict
                    necesita:
                      - "longitud_m"    (obligatorio; distancia INCLINADA /
                        recorrida, no horizontal -- ver la advertencia
                        completa en `consumo_arco_kwh`)
                      - "pendiente_pct" (obligatorio; recordar que cada
                        arco debe tener pendiente de un solo sentido —
                        ver advertencia de monotonía en `consumo_arco_kwh`)
                    y, para la velocidad, UNA de estas dos claves:
                      - "v_kmh"     : si el grafo ya trae/decide la
                        velocidad de ese arco (límite de vía u otra fuente
                        propia), o
                      - "localidad" : para usar la velocidad real de
                        Bitcarrier de esa localidad a la hora
                        `hora_salida_h` (en ese caso `hora_salida_h` es
                        obligatorio).
                    Ejemplo de un arco válido de cada tipo:
                        {"longitud_m": 350, "pendiente_pct": 6.2, "v_kmh": 35}
                        {"longitud_m": 350, "pendiente_pct": 6.2, "localidad": "chapinero"}
    hora_salida_h : hora de salida del viaje completo (0-24), una sola vez
                    para toda la ruta. Solo hace falta si algún arco usa
                    "localidad" en vez de "v_kmh" (ver `atributos_arco`
                    para el porqué de la simplificación de una sola hora).
    ciudad, masa_extra_kg : igual que en `consumo_arco_kwh`, aplican a
                    todos los arcos de la ruta por igual.

    Devuelve un `ResultadoRuta`. `consumo_total_kwh` puede dar un número
    pequeño o incluso negativo si la ruta tiene mucha bajada neta — es
    correcto y es exactamente el caso que exige Bellman-Ford (ver docstring
    del módulo), no un error de esta función.
    """
    if not arcos:
        raise ValueError("La ruta no puede tener cero arcos.")

    detalle: List[AtributosArco] = []
    consumo_total_kwh = 0.0
    tiempo_total_s = 0.0

    for i, arco in enumerate(arcos):
        longitud_m = arco["longitud_m"]
        pendiente_pct = arco["pendiente_pct"]
        v_kmh = arco.get("v_kmh")
        localidad = arco.get("localidad")

        if v_kmh is not None:
            v_usada = v_kmh
            kwh = consumo_arco_kwh(vehiculo_id, longitud_m, pendiente_pct, v_usada, ciudad, masa_extra_kg)
            franja = "-"
        elif localidad is not None:
            if hora_salida_h is None:
                raise ValueError(
                    f"El arco #{i} de la ruta usa 'localidad' pero no se pasó "
                    "hora_salida_h a consumo_ruta_kwh() -- hace falta para saber "
                    "qué franja horaria (y por tanto qué velocidad) usar."
                )
            a = atributos_arco(vehiculo_id, longitud_m, pendiente_pct, localidad,
                                hora_salida_h, ciudad, masa_extra_kg)
            v_usada, kwh, franja = a.v_kmh_usada, a.consumo_kwh, a.franja_usada
        else:
            raise ValueError(
                f"El arco #{i} de la ruta no trae 'v_kmh' ni 'localidad' -- hace "
                "falta uno de los dos para saber a qué velocidad se recorre."
            )

        tiempo_s = longitud_m / (v_usada / 3.6) if v_usada > 0 else float("inf")
        detalle.append(AtributosArco(
            tiempo_s=tiempo_s, tiempo_min=tiempo_s / 60.0, consumo_kwh=kwh,
            v_kmh_usada=v_usada, franja_usada=franja,
        ))
        consumo_total_kwh += kwh
        tiempo_total_s += tiempo_s

    return ResultadoRuta(
        consumo_total_kwh=consumo_total_kwh,
        tiempo_total_min=tiempo_total_s / 60.0,
        detalle=detalle,
    )


if __name__ == "__main__":
    # Ejemplo rápido: mismo arco, tres vehículos distintos, para ver cómo
    # cambia el peso de la arista según el vehículo seleccionado en la app.
    ejemplos = ["byd_dolphin_449", "renault_kwid_etech", "tesla_model_y_rwd"]
    print(f"{'vehiculo':28s} {'arco 300m, +8%, 30km/h':>26s} {'arco 300m, -8%, 30km/h':>26s}")
    for vid in ejemplos:
        subida = consumo_arco_kwh(vid, 300, 8.0, 30, ciudad="bogota")
        bajada = consumo_arco_kwh(vid, 300, -8.0, 30, ciudad="bogota")
        print(f"{vid:28s} {subida*1000:22.1f} Wh {bajada*1000:22.1f} Wh")

    # Ejemplo de una ruta completa que cruza varias localidades, saliendo a
    # las 5:30 p.m. (hora pico tarde), usando consumo_ruta_kwh() -- así es
    # como el equipo del grafo evalúa UNA ruta candidata de una sola llamada.
    print("\nRuta de ejemplo (salida 17:30, hora pico tarde), vía consumo_ruta_kwh():")
    ruta = [
        {"longitud_m": 400, "pendiente_pct": 3.0, "localidad": "chapinero"},
        {"longitud_m": 250, "pendiente_pct": -1.5, "localidad": "chapinero"},
        {"longitud_m": 600, "pendiente_pct": 5.0, "localidad": "usaquen"},
        {"longitud_m": 300, "pendiente_pct": 0.0, "localidad": "usaquen"},
    ]
    r = consumo_ruta_kwh("byd_dolphin_449", ruta, hora_salida_h=17.5)
    for arco, a in zip(ruta, r.detalle):
        print(f"  {arco['localidad']:10s} {arco['longitud_m']:4d} m  pend {arco['pendiente_pct']:+.1f}%  "
              f"-> {a.v_kmh_usada:5.1f} km/h ({a.franja_usada})  "
              f"{a.tiempo_min:5.2f} min  {a.consumo_kwh*1000:6.1f} Wh")
    print(f"  TOTAL RUTA: {r.consumo_total_kwh*1000:.1f} Wh  (criterio de ruteo)  "
          f"| {r.tiempo_total_min:.2f} min  (informativo, no se optimiza)")

    # Ejemplo de por qué el objetivo es energía y no distancia/tiempo: dos
    # variantes del mismo trayecto, una que evita una bajada y otra que la
    # aprovecha -- la de menor consumo no es la más corta ni la más rápida.
    print("\nDos variantes del mismo trayecto (mismo origen/destino aprox.):")
    variante_plana = [{"longitud_m": 600, "pendiente_pct": 1.0, "localidad": "chapinero"}]
    variante_con_bajada = [
        {"longitud_m": 350, "pendiente_pct": 2.0, "localidad": "chapinero"},
        {"longitud_m": 500, "pendiente_pct": -6.0, "localidad": "chapinero"},
    ]
    for nombre, arcos in [("plana, más corta", variante_plana),
                          ("con rodeo por una bajada", variante_con_bajada)]:
        r = consumo_ruta_kwh("byd_dolphin_449", arcos, hora_salida_h=17.5)
        dist_total = sum(a["longitud_m"] for a in arcos)
        print(f"  {nombre:26s} {dist_total:4d} m  {r.tiempo_total_min:5.2f} min  "
              f"{r.consumo_total_kwh*1000:7.1f} Wh")
