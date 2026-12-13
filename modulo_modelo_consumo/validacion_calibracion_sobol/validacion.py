"""
validacion.py — Paso 3: ¿el modelo reproduce lo que declara el fabricante?

Criterio de aceptación (declarado ANTES de correr, para que no sea justificación
a posteriori):

  A. Error relativo del consumo combinado WLTP  <= 10%
  B. El consumo crece monótonamente con la velocidad de la fase
     (Low < Medium < High < Extra-High) y la fase Low queda por debajo del
     combinado declarado.

     CORRECCIÓN DOCUMENTADA (ver bitacora_modelo_consumo.md, decisión 4):
     el criterio original exigía Low > Medium, suponiendo que el frenado urbano
     encarece el consumo. Es falso para un eléctrico: la regeneración recupera
     ~59% de la energía de frenado, así que en ciudad el consumo BAJA. Los datos
     reales publicados del Dolphin lo confirman (ciudad 137 < combinado 151 <
     autopista 189 Wh/km, zecar.com). Se corrigió el criterio, no el modelo.
  C. Autonomía estimada con la batería útil dentro del 10% de la declarada

Si A falla, el modelo no se aplica a la ciudad: primero se revisa Cd·A, Crr y
η_tracción (los tres parámetros no publicados) contra el rango de literatura.

Advertencia estructural: el WLTC es plano, así que esta validación NO dice nada
sobre el término gravitacional. Eso queda para calibracion.py con eVED.
"""

import numpy as np
import pandas as pd

from parametros import byd_dolphin_449, RHO_WLTP, densidad_ciudad
from modelo import consumo_traza
from ciclos import wltc_3b, FASES_WLTC

TOLERANCIA = 0.10


def validar(params=None, verbose: bool = True) -> dict:
    params = params or byd_dolphin_449()
    ciclo = wltc_3b()

    r = consumo_traza(ciclo.v_kmh.values, params, dt=1.0, rho=RHO_WLTP)

    obs = params.consumo_wltp
    est = r.consumo
    err = (est - obs) / obs

    # --- por fase ---
    filas = []
    for f in FASES_WLTC:
        sub = ciclo[ciclo.fase == f]
        rf = consumo_traza(sub.v_kmh.values, params, dt=1.0, rho=RHO_WLTP)
        filas.append(dict(fase=f, km=rf.distancia_km, v_media=rf.totales["v_media_kmh"],
                          consumo=rf.consumo,
                          regen_pct=rf.totales["recuperacion_pct"]))
    por_fase = pd.DataFrame(filas)

    autonomia_est = params.bateria_util / est * 100.0
    err_aut = (autonomia_est - params.autonomia_wltp) / params.autonomia_wltp

    c = por_fase.set_index("fase").consumo
    crit = {
        "A_consumo_10pct": abs(err) <= TOLERANCIA,
        "B_orden_fases": bool(c["Low"] < c["Medium"] < c["High"] < c["Extra-High"]
                              and c["Low"] < obs),
        "C_autonomia_10pct": abs(err_aut) <= TOLERANCIA,
    }

    if verbose:
        print("=" * 78)
        print("VALIDACIÓN CONTRA HOMOLOGACIÓN WLTP —", params.nombre)
        print("=" * 78)
        print(r)
        print()
        print(f"consumo declarado (fabricante/WLTP) : {obs:6.2f} kWh/100km")
        print(f"consumo estimado por el modelo      : {est:6.2f} kWh/100km")
        print(f"error relativo                      : {err*100:+6.2f} %")
        print(f"autonomía declarada                 : {params.autonomia_wltp:6.1f} km")
        print(f"autonomía estimada ({params.bateria_util} kWh útiles)  : "
              f"{autonomia_est:6.1f} km  ({err_aut*100:+.1f} %)")
        print()
        print(por_fase.to_string(index=False,
                                formatters={"km": "{:.3f}".format,
                                            "v_media": "{:.1f}".format,
                                            "consumo": "{:.2f}".format,
                                            "regen_pct": "{:.1f}".format}))
        print()
        for k, v in crit.items():
            print(f"  [{'OK  ' if v else 'FALLA'}] {k}")
        print(f"\nVEREDICTO: {'APROBADO' if all(crit.values()) else 'NO APROBADO'}")
        print("\nRecordatorio: el WLTC se corre en dinamómetro plano. Esta validación "
              "\nrespalda los términos de rodadura, arrastre e inercia, NO el término "
              "\ngravitacional, que es el que carga el peso de la tesis.")

    return dict(consumo_estimado=est, consumo_declarado=obs, error_rel=err,
                autonomia_estimada=autonomia_est, error_autonomia=err_aut,
                criterios=crit, por_fase=por_fase, resultado=r, params=params)


def sensibilidad_altitud(params=None):
    """Cuánto cambia el consumo del MISMO ciclo por la densidad del aire.

    Efecto de primer orden que suele ignorarse: en Bogotá el arrastre
    aerodinámico cae ~26% respecto a las condiciones de homologación.
    """
    params = params or byd_dolphin_449()
    ciclo = wltc_3b()
    filas = []
    for ciudad in ["wltp", "medellin", "bogota"]:
        rho = densidad_ciudad(ciudad)
        r = consumo_traza(ciclo.v_kmh.values, params, rho=rho)
        filas.append(dict(escenario=ciudad, rho=rho, consumo=r.consumo,
                          E_aero_kWh=r.totales["E_aero_kWh"]))
    df = pd.DataFrame(filas)
    df["delta_pct"] = (df.consumo / df.consumo.iloc[0] - 1) * 100
    return df


if __name__ == "__main__":
    v = validar()
    print("\n" + "=" * 78)
    print("EFECTO DE LA DENSIDAD DEL AIRE (mismo ciclo WLTC, distinta altitud)")
    print("=" * 78)
    print(sensibilidad_altitud().to_string(index=False))
