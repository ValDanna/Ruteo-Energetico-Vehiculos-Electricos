"""
capa_paradas.py — CAPA OPCIONAL de costo por aceleraciones/frenadas (archivo nuevo).

No modifica modelo.py, parametros.py, ciclos.py, validacion.py, interfaz_grafo.py ni
franjas_horarias.py: solo los IMPORTA. Si no se usa este módulo, el proyecto se comporta
exactamente igual que antes. Las funciones de aquí devuelven el consumo del modelo base MÁS
un término extra; el equipo del grafo puede llamarlas en lugar de `consumo_arco_kwh` /
`consumo_ruta_kwh` para comparar rutas con y sin la capa.

Término extra por arco:
    extra_kWh = k_veh [Wh/km por J/kg/km] × PKE(v_prom) [J/kg/km] × longitud_km / 1000
  - PKE(v_prom): energía cinética positiva por km esperada a esa velocidad promedio
    (tabla capa_paradas_tabla_pke.csv, de viajes reales eVED). v_prom viene de la
    localidad y franja horaria (franjas_horarias.velocidad_kmh) o se pasa directo.
  - k_veh: coeficiente por vehículo (capa_paradas_coef_flota.csv), sale de consumo_traza,
    así que ya incluye masa, eficiencia de tracción y regeneración de ESE carro.
Supuestos/limitaciones (para la tesis): PKE medido en Ann Arbor, no en Bogotá; terreno plano
en la calibración (el extra se aplica igual en subida y bajada); la dependencia con la
velocidad promedio es débil (ver tabla), por lo que la capa actúa casi como un factor por
vehículo; no hay tiempo de espera en rojo; no incluye todavía el conteo de semáforos.
"""
import _capa1  # noqa: F401  (ruta a la capa 1)
import os
import numpy as np
import pandas as pd
from interfaz_grafo import consumo_arco_kwh, ResultadoRuta, AtributosArco
from franjas_horarias import velocidad_kmh, franja_de

_DIR = os.path.dirname(os.path.abspath(__file__))
_TAB = pd.read_csv(os.path.join(_DIR, "capa_paradas_tabla_pke.csv"))
_COEF = pd.read_csv(os.path.join(_DIR, "capa_paradas_coef_flota.csv")).set_index("vehiculo")["k_wh_km_por_Jkgkm"].to_dict()


def pke_esperado(v_prom_kmh: float) -> float:
    """PKE [J/kg/km] esperado para una velocidad promedio (interpolación; constante fuera del rango)."""
    return float(np.interp(v_prom_kmh, _TAB.vprom.values, _TAB.pke_mediana.values))


def k_vehiculo(vehiculo_id: str) -> float:
    if vehiculo_id not in _COEF:
        raise KeyError(f"Vehículo sin coeficiente: {vehiculo_id}. Corre capa_paradas_calibracion.py")
    return float(_COEF[vehiculo_id])


def extra_wh_por_km(vehiculo_id: str, v_prom_kmh: float) -> float:
    return k_vehiculo(vehiculo_id) * pke_esperado(v_prom_kmh)


def extra_arco_kwh(vehiculo_id: str, longitud_m: float, v_prom_kmh: float) -> float:
    return extra_wh_por_km(vehiculo_id, v_prom_kmh) * (longitud_m / 1000.0) / 1000.0


def consumo_arco_con_paradas_kwh(vehiculo_id, longitud_m, pendiente_pct, v_kmh,
                                 ciudad="bogota", masa_extra_kg=0.0) -> float:
    """consumo_arco_kwh (base, intacto) + extra de aceleraciones/frenadas."""
    base = consumo_arco_kwh(vehiculo_id, longitud_m, pendiente_pct, v_kmh, ciudad, masa_extra_kg)
    return base + extra_arco_kwh(vehiculo_id, longitud_m, v_kmh)


def consumo_ruta_con_paradas_kwh(vehiculo_id, arcos, hora_salida_h=None, ciudad="bogota",
                                 masa_extra_kg=0.0) -> ResultadoRuta:
    """Igual que interfaz_grafo.consumo_ruta_kwh (mismo formato de `arcos`) pero con la capa.
    Devuelve ResultadoRuta; consumo_kwh de cada arco del detalle YA incluye el extra."""
    if not arcos:
        raise ValueError("La ruta no puede tener cero arcos.")
    detalle, total, t_total = [], 0.0, 0.0
    for i, a in enumerate(arcos):
        if a.get("v_kmh") is not None:
            v = a["v_kmh"]
        elif a.get("localidad") is not None:
            if hora_salida_h is None:
                raise ValueError(f"Arco {i}: usa 'localidad' pero falta hora_salida_h.")
            v = velocidad_kmh(a["localidad"], hora_salida_h)
        else:
            raise ValueError(f"Arco {i}: necesita 'v_kmh' o 'localidad'.")
        kwh = consumo_arco_con_paradas_kwh(vehiculo_id, a["longitud_m"], a["pendiente_pct"], v, ciudad, masa_extra_kg)
        t_s = a["longitud_m"] / (v / 3.6) if v > 0 else float("inf")
        fr = franja_de(hora_salida_h) if hora_salida_h is not None else None
        detalle.append(AtributosArco(tiempo_s=t_s, tiempo_min=t_s / 60, consumo_kwh=kwh, v_kmh_usada=v, franja_usada=fr))
        total += kwh
        t_total += t_s
    return ResultadoRuta(consumo_total_kwh=total, tiempo_total_min=t_total / 60, detalle=detalle)
