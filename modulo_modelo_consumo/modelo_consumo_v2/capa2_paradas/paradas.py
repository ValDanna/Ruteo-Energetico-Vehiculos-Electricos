"""
paradas.py — Costo energético de una parada (frenar v->0 y volver a v), por vehículo.

NO modifica modelo.py ni parametros.py: solo llama a consumo_traza().
Definición: E_parada(veh, v) = energía de batería de la traza [frenar v->0, acelerar 0->v]
menos la energía de cubrir la MISMA distancia a velocidad constante v (Wh).
Supuestos (estimados, sin fuente primaria): frenado 1.5 m/s2, arranque 1.0 m/s2, terreno plano,
sin tiempo detenido (sin espera en rojo). Ver bitácora §27.9-27.10.
"""
import _capa1  # noqa: F401  (ruta a la capa 1)
import numpy as np
from modelo import consumo_traza
from vehiculos_flota import FLOTA, vehiculo
from parametros import densidad_ciudad

DEC, ACC, DT = 1.5, 1.0, 0.1
VELOCIDADES = [10, 15, 20, 25, 30, 40, 50, 60]


def e_parada_wh(id_vehiculo, v_kmh, ciudad="bogota", dec=DEC, acc=ACC, dt=DT):
    p = vehiculo(id_vehiculo)
    rho = densidad_ciudad(ciudad)
    v = v_kmh / 3.6
    vd = np.linspace(v, 0, int(round(v / dec / dt)) + 1)[:-1]
    va = np.linspace(0, v, int(round(v / acc / dt)) + 1)[1:]
    ve = np.concatenate([vd, [0.0], va])
    dist = ve.sum() * dt
    e_ev = consumo_traza(ve * 3.6, p, dt=dt, pendiente_rad=None, rho=rho).totales["E_bateria_kWh"]
    vc = np.full(int(round(dist / v / dt)), float(v_kmh))
    e_c = consumo_traza(vc, p, dt=dt, pendiente_rad=None, rho=rho).totales["E_bateria_kWh"]
    return (e_ev - e_c) * 1000.0


def tabla(ciudad="bogota"):
    return {i: {v: e_parada_wh(i, v, ciudad) for v in VELOCIDADES} for i in FLOTA}


if __name__ == "__main__":
    t = tabla()
    print("id," + ",".join(f"{v}kmh" for v in VELOCIDADES))
    for i, row in t.items():
        print(i + "," + ",".join(f"{row[v]:.2f}" for v in VELOCIDADES))
