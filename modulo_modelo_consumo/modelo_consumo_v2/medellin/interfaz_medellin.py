"""
interfaz_medellin.py — Consumo de un arco / ruta en MEDELLIN (archivo NUEVO). No modifica la capa 1 ni Bogota.

Igual que interfaz_grafo.consumo_arco_kwh / consumo_ruta_kwh pero:
  * ciudad = "medellin" (densidad del aire a 1.495 m, 22 C; definida en parametros.py);
  * la velocidad sale de franjas_medellin (por tipo de via y franja), no de localidades;
  * capa 2 (frenar/arrancar) opcional, la misma de ../capa2_paradas (PKE de Ann Arbor).
Cada arco: {"longitud_m", "pendiente_pct", y "v_kmh" o "tipo_via" (continuo|interrumpido|clase del grafo)}.
longitud_m = distancia INCLINADA (si el grafo trae horizontal: L = L_h * sqrt(1 + (pend/100)**2)).
"""
import os, sys
_AQUI = os.path.dirname(os.path.abspath(__file__))
_RAIZ = os.path.abspath(os.path.join(_AQUI, ".."))
for _p in (_RAIZ, os.path.join(_RAIZ, "capa2_paradas"), _AQUI):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from interfaz_grafo import consumo_arco_kwh, ResultadoRuta, AtributosArco
import franjas_medellin as fm

CIUDAD = "medellin"


def _extra_capa2(vehiculo_id, longitud_m, v_kmh):
    from capa_paradas import extra_arco_kwh
    return extra_arco_kwh(vehiculo_id, longitud_m, v_kmh)


def consumo_arco_medellin_kwh(vehiculo_id, longitud_m, pendiente_pct, v_kmh, con_capa2=True, masa_extra_kg=0.0):
    kwh = consumo_arco_kwh(vehiculo_id, longitud_m, pendiente_pct, v_kmh, CIUDAD, masa_extra_kg)
    return kwh + (_extra_capa2(vehiculo_id, longitud_m, v_kmh) if con_capa2 else 0.0)


def consumo_ruta_medellin_kwh(vehiculo_id, arcos, hora_salida_h, con_capa2=True, masa_extra_kg=0.0,
                              madrugada="central") -> ResultadoRuta:
    if not arcos:
        raise ValueError("La ruta no puede tener cero arcos.")
    detalle, total, t_total = [], 0.0, 0.0
    fr = fm.franja_de(hora_salida_h)
    for i, a in enumerate(arcos):
        if a.get("v_kmh") is not None:
            v = a["v_kmh"]
        elif a.get("tipo_via") is not None:
            v = fm.velocidad_kmh(a["tipo_via"], hora_salida_h, madrugada)
        else:
            raise ValueError(f"Arco {i}: necesita 'v_kmh' o 'tipo_via'.")
        kwh = consumo_arco_medellin_kwh(vehiculo_id, a["longitud_m"], a["pendiente_pct"], v, con_capa2, masa_extra_kg)
        t_s = a["longitud_m"] / (v / 3.6) if v > 0 else float("inf")
        detalle.append(AtributosArco(tiempo_s=t_s, tiempo_min=t_s / 60, consumo_kwh=kwh, v_kmh_usada=v, franja_usada=fr))
        total += kwh
        t_total += t_s
    return ResultadoRuta(consumo_total_kwh=total, tiempo_total_min=t_total / 60, detalle=detalle)
