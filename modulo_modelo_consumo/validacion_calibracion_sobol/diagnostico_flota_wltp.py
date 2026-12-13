"""
diagnostico_flota_wltp.py — ARCHIVO NUEVO. No modifica ningún archivo existente.

Diagnóstico de los tres vehículos con dato WLTP que NO pasan el criterio A (±10 %):
BYD Tang, Tesla Model 3 y Tesla Model Y, con el Dolphin como referencia que sí pasa.

Para cada uno entrega:
  1. Error y consumo por fase del WLTC (mismo cálculo de validacion.validar).
  2. Descomposición de la energía en el WLTC (kWh/100 km): rodadura, aerodinámica,
     inercia neta, pérdidas del tren motriz, auxiliares, regeneración.
  3. "Valor necesario": qué tendría que valer UN solo parámetro (el resto fijo) para que
     el error sea 0, y si cae dentro del rango de literatura usado en sensibilidad.py.

ADVERTENCIA: el punto 3 es diagnóstico, NO calibración. Ajustar un parámetro hasta que
el vehículo "pase" contra el mismo consumo declarado sería circular. Sirve solo para
juzgar si el desajuste es plausible por parámetros o apunta a otro problema (fuente del
dato declarado, carrocería distinta, etc.).

Uso: python3 diagnostico_flota_wltp.py   (desde la raíz del proyecto)
Salida: resultados/diagnostico_flota_wltp.csv
"""
import dataclasses
import os
import numpy as np
import pandas as pd
from scipy.optimize import brentq

from ciclos import wltc_3b, FASES_WLTC
from modelo import consumo_traza
from parametros import RHO_WLTP
from vehiculos_flota import FLOTA

VEH = ["byd_dolphin_449", "byd_tang_gs", "tesla_model_3_rwd", "tesla_model_y_rwd"]
# Rangos de literatura de sensibilidad.py (PROBLEMA["bounds"]); Cd·A se trata aparte.
RANGO = {"crr0": (0.007, 0.014), "eta_traccion": (0.84, 0.92), "p_aux": (150.0, 800.0)}


def consumo(p, v):
    return consumo_traza(v, p, dt=1.0, rho=RHO_WLTP)


def necesario(p, v, objetivo, campo, lo, hi):
    f = lambda x: consumo(dataclasses.replace(p, **{campo: x}), v).consumo - objetivo
    try:
        return brentq(f, lo, hi)
    except ValueError:
        return float("nan")


def main():
    ciclo = wltc_3b()
    v = ciclo.v_kmh.values
    filas = []
    for vid in VEH:
        p = FLOTA[vid]()
        r = consumo(p, v)
        t = r.totales
        km = t["distancia_km"]
        k = 100.0 / km
        fila = dict(
            vehiculo=vid, declarado=p.consumo_wltp, modelo=r.consumo,
            error_pct=100 * (r.consumo - p.consumo_wltp) / p.consumo_wltp,
            m_ensayo=p.m_ensayo, cd=p.cd, area=p.area_frontal, cda=p.cd * p.area_frontal,
            crr0=p.crr0, eta_traccion=p.eta_traccion, p_aux=p.p_aux,
        )
        for fase in FASES_WLTC:
            fila[f"fase_{fase}"] = consumo(p, ciclo[ciclo.fase == fase].v_kmh.values).consumo
        fila.update(
            rodadura=t["E_rodadura_kWh"] * k, aero=t["E_aero_kWh"] * k,
            inercia_pos=t["E_inercia_pos_kWh"] * k, perdidas_tren=t["E_perdidas_tren_kWh"] * k,
            auxiliares=t["E_aux_kWh"] * k, regenerada=t["E_regenerada_kWh"] * k,
        )
        for campo, (lo, hi) in RANGO.items():
            x = necesario(p, v, p.consumo_wltp, campo, lo / 3, hi * 3 if campo != "eta_traccion" else 0.999)
            fila[f"{campo}_necesario"] = x
            fila[f"{campo}_en_rango"] = (lo <= x <= hi) if np.isfinite(x) else False
        # Cd·A necesario, vía área frontal (el Cd es dato de forma, se deja fijo)
        a = necesario(p, v, p.consumo_wltp, "area_frontal", 0.5, 6.0)
        fila["cda_necesario"] = a * p.cd if np.isfinite(a) else float("nan")
        filas.append(fila)

    df = pd.DataFrame(filas)
    os.makedirs("resultados", exist_ok=True)
    df.to_csv(os.path.join("resultados", "diagnostico_flota_wltp.csv"), index=False)
    pd.set_option("display.width", 200, "display.max_columns", None)
    print(df[["vehiculo", "declarado", "modelo", "error_pct"] + [f"fase_{f}" for f in FASES_WLTC]].round(2).to_string(index=False))
    print("\nDescomposición (kWh/100 km en el WLTC):")
    print(df[["vehiculo", "rodadura", "aero", "inercia_pos", "perdidas_tren", "auxiliares", "regenerada"]].round(2).to_string(index=False))
    print("\nParámetros actuales vs valor necesario para error 0 (un parámetro a la vez):")
    print(df[["vehiculo", "crr0", "crr0_necesario", "crr0_en_rango", "eta_traccion", "eta_traccion_necesario",
              "eta_traccion_en_rango", "p_aux", "p_aux_necesario", "p_aux_en_rango", "cda", "cda_necesario"]].round(4).to_string(index=False))


if __name__ == "__main__":
    main()
