"""
validacion_flota.py — Corre la MISMA validación del paso 3 (validacion.py,
función `validar()`, sin tocarla) sobre los 10 vehículos de `vehiculos_flota`,
y arma una tabla resumen en vez de 10 reportes largos por separado.

IMPORTANTE — léase antes de confiar en los números que salgan:
Para 5 de los 9 vehículos nuevos, el dato "declarado" contra el que se compara
NO es WLTP sino NEDC o SAE J1634 (queda marcado en la nota de cada fuente en
`vehiculos_flota.py`). El modelo siempre corre el ciclo WLTC real (eso no
cambia), pero comparar su resultado contra un número NEDC no es la misma
prueba que el paso 3 le hizo al Dolphin: NEDC declara consumos más bajos que
WLTP para el mismo vehículo (típicamente 10-20% más optimista), así que un
error "alto" en esos 5 vehículos puede venir del propio ciclo de comparación,
no de un problema del modelo. La columna `ciclo_declarado` de la tabla de
salida existe justamente para no perder esa distinción de vista.

Requiere estar en la misma carpeta que el resto del proyecto (`modelo.py`,
`parametros.py`, `ciclos.py`, `validacion.py`, y el `vehiculos_flota.py`
nuevo), con las mismas dependencias (`pip install numpy scipy pandas
matplotlib SALib wltp`).
"""

import pandas as pd

from validacion import validar
from vehiculos_flota import FLOTA

# Vehículos cuyo dato declarado NO es WLTP (ver nota en su Fuente en
# vehiculos_flota.py). Se listan aquí, en un solo lugar, para que la tabla de
# salida los marque sin tener que ir a leer cada docstring.
CICLO_DECLARADO = {
    "byd_dolphin_449": "WLTP",
    "tesla_model_y_rwd": "WLTP",
    "byd_yuan_up": "NEDC",
    "tesla_model_3_rwd": "WLTP",
    "chery_icar_03": "NEDC",
    "byd_seagull_dolphin_mini": "NEDC",
    "chevrolet_spark_euv": "WLTP",
    "renault_kwid_etech": "SAE J1634",
    "kia_ev5_light": "WLTP",
    "mg4_electric_urban": "WLTP",
    "byd_tang_gs": "WLTP",
    "kia_ev9_gtline": "WLTP",
}


def validar_flota(verbose_individual: bool = False) -> pd.DataFrame:
    filas = []
    for id_v, factory in FLOTA.items():
        params = factory()
        r = validar(params=params, verbose=verbose_individual)
        filas.append({
            "vehiculo_id": id_v,
            "nombre": params.nombre,
            "ciclo_declarado": CICLO_DECLARADO.get(id_v, "?"),
            "consumo_declarado_kWh_100km": r["consumo_declarado"],
            "consumo_modelo_kWh_100km": r["consumo_estimado"],
            "error_pct": r["error_rel"] * 100.0,
            "autonomia_declarada_km": params.autonomia_wltp,
            "autonomia_modelo_km": r["autonomia_estimada"],
            "error_autonomia_pct": r["error_autonomia"] * 100.0,
            "criterio_A_10pct": r["criterios"]["A_consumo_10pct"],
            "criterio_B_orden_fases": r["criterios"]["B_orden_fases"],
            "criterio_C_autonomia_10pct": r["criterios"]["C_autonomia_10pct"],
        })
    df = pd.DataFrame(filas)
    return df.sort_values("vehiculo_id").reset_index(drop=True)


if __name__ == "__main__":
    tabla = validar_flota(verbose_individual=False)
    with pd.option_context("display.width", 160, "display.max_columns", None):
        print(tabla.to_string(index=False, formatters={
            "consumo_declarado_kWh_100km": "{:.2f}".format,
            "consumo_modelo_kWh_100km": "{:.2f}".format,
            "error_pct": "{:+.1f}".format,
            "autonomia_declarada_km": "{:.0f}".format,
            "autonomia_modelo_km": "{:.1f}".format,
            "error_autonomia_pct": "{:+.1f}".format,
        }))
    print()
    print("Filas con ciclo_declarado distinto de WLTP: el error no es comparable "
          "1:1 con el del Dolphin (ver docstring de este archivo).")
    n_wltp = (tabla.ciclo_declarado == "WLTP").sum()
    n_ok_wltp = ((tabla.ciclo_declarado == "WLTP") & tabla.criterio_A_10pct).sum()
    print(f"\nDe los {n_wltp} vehículos con dato WLTP real, {n_ok_wltp} pasan el "
          f"criterio A (error <= 10%).")

    tabla.to_csv("resultados_validacion_flota.csv", index=False)
    print("\nGuardado: resultados_validacion_flota.csv")
