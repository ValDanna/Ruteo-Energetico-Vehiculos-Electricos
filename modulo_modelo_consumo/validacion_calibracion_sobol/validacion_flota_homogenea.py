"""
validacion_flota_homogenea.py — ARCHIVO NUEVO. No modifica ningún archivo existente.

Re-lee la validación de la flota (validacion_flota.py) con UNA SOLA REGLA para la meta de cada
vehículo, la misma que define el campo `consumo_wltp` en parametros.py:

    meta = batería útil [kWh] / autonomía WLTP [km] × 100      (lado batería, sin pérdidas de carga)

Qué cambia respecto a la validación original (y por qué):
  - BYD Tang: la meta original (23,8) es la cifra publicada CON pérdidas de carga; las otras 11 metas
    son del lado batería. Con la regla única: 86,4 / 400 × 100 = 21,6.
  - Renault Kwid E-Tech: la meta original (8,99) sale de 298 km SAE J1634 (otro ciclo). Es el mismo
    carro que el Dacia Spring (26,8 kWh útiles), cuya autonomía WLTP es 230 km: 26,8 / 230 × 100 = 11,65.
  - Seagull, Yuan Up, iCAR 03: su dato es NEDC/CLTC, no WLTP; no se encontró autonomía WLTP de la versión
    que se vende en Colombia. Se reportan, pero se marcan NO COMPARABLES (no cuentan en el conteo WLTP).
  Los parámetros del modelo NO se tocan; solo cambia con qué se compara.

Además se calcula, para TODOS los vehículos con el mismo criterio, el "extremo favorable de literatura":
η_tracción 0,92, η_regen 0,80 y p_aux 150 W (los límites del análisis de sensibilidad, sensibilidad.py).
No es calibración: dice si el desajuste cabe dentro de la incertidumbre de los parámetros no publicados.

Fuentes de las metas nuevas:
  Tang  : https://www.evspecs.org/tech-specs/byd/tang/awd-86-kwh  (86,4 kWh útiles, 400 km WLTP, 23,8 con pérdidas)
  Spring: https://www.evspecs.org/tech-specs/dacia/spring-2021-2024/electric-45  (26,8 kWh útiles, 230 km WLTP)
  Model 3 (solo verificación de la meta existente): https://ev-database.org/car/3403/Tesla-Model-3-RWD
          (60 kWh útiles, 534 km, 112 Wh/km lado batería = 11,2 kWh/100 km, coincide con 11,24)

Uso: python3 validacion_flota_homogenea.py   (desde la raíz). Salida: resultados/validacion_flota_homogenea.csv
"""
import dataclasses
import os
import pandas as pd

from ciclos import wltc_3b
from modelo import consumo_traza
from parametros import RHO_WLTP
from validacion_flota import CICLO_DECLARADO
from vehiculos_flota import FLOTA

TOL = 0.10
FAV = dict(eta_traccion=0.92, eta_regen=0.80, p_aux=150.0)  # límites de literatura de sensibilidad.py

# Metas distintas de la original: (bateria_util kWh, autonomia WLTP km, ciclo, fuente)
OVERRIDE = {
    "byd_tang_gs": (86.4, 400.0, "WLTP", "evspecs.org/tech-specs/byd/tang/awd-86-kwh"),
    "renault_kwid_etech": (26.8, 230.0, "WLTP (Dacia Spring, misma plataforma)",
                           "evspecs.org/tech-specs/dacia/spring-2021-2024/electric-45"),
}
# Sin autonomía WLTP de la versión vendida en Colombia -> no comparables
NO_COMPARABLE = {"byd_seagull_dolphin_mini", "byd_yuan_up", "chery_icar_03"}


def clasificar(vid, err, err_fav):
    if vid in NO_COMPARABLE:
        return "NO COMPARABLE (ciclo NEDC/CLTC)"
    if abs(err) <= TOL:
        return "PASA"
    if abs(err_fav) <= TOL:
        return "NO PASA (CABE EN EL EXTREMO FAVORABLE; CAUSA NO IDENTIFICADA)"
    return "NO PASA"


def main():
    v = wltc_3b().v_kmh.values
    filas = []
    for vid, factory in FLOTA.items():
        p = factory()
        est = consumo_traza(v, p, dt=1.0, rho=RHO_WLTP).consumo
        fav = consumo_traza(v, dataclasses.replace(p, **FAV), dt=1.0, rho=RHO_WLTP).consumo
        if vid in OVERRIDE:
            bat, aut, ciclo, fuente = OVERRIDE[vid]
            meta = bat / aut * 100.0
        else:
            meta, ciclo, fuente = p.consumo_wltp, CICLO_DECLARADO.get(vid, "?"), "vehiculos_flota.py (sin cambio)"
        err, err_fav = (est - meta) / meta, (fav - meta) / meta
        filas.append(dict(
            vehiculo_id=vid, ciclo_meta=ciclo, meta_original=p.consumo_wltp, meta_homogenea=round(meta, 2),
            modelo=round(est, 2), error_original_pct=round(100 * (est - p.consumo_wltp) / p.consumo_wltp, 1),
            error_homogeneo_pct=round(100 * err, 1), modelo_extremo_favorable=round(fav, 2),
            error_extremo_favorable_pct=round(100 * err_fav, 1),
            resultado=clasificar(vid, err, err_fav), fuente_meta=fuente))
    df = pd.DataFrame(filas).sort_values("vehiculo_id").reset_index(drop=True)
    os.makedirs("resultados", exist_ok=True)
    df.to_csv(os.path.join("resultados", "validacion_flota_homogenea.csv"), index=False)
    pd.set_option("display.width", 220, "display.max_columns", None, "display.max_colwidth", 44)
    print(df.drop(columns="fuente_meta").to_string(index=False))
    comp = df[~df.vehiculo_id.isin(NO_COMPARABLE)]
    n_pasa = (comp.resultado == "PASA").sum()
    n_extremo = (comp.resultado.str.contains("CABE EN EL EXTREMO")).sum()
    print(f"\nComparables con WLTP: {len(comp)} | pasan ±10 %: {n_pasa} "
          f"| no pasan: {(comp.resultado.str.startswith('NO PASA')).sum()} "
          f"(de ellos, {n_extremo} caben en el extremo favorable, sin causa identificada) | no comparables: {len(NO_COMPARABLE)}")
    print(f"Total que pasan ±10 % (incluidos NEDC/CLTC como solo indicativo): {(df.error_homogeneo_pct.abs() <= 10).sum()} de {len(df)}")


if __name__ == "__main__":
    main()
