"""
validacion_nedc.py — ARCHIVO NUEVO. No modifica ningún archivo existente.

Para los vehículos cuya autonomía declarada es NEDC, compara el modelo corriendo el MISMO ciclo
(NEDC) en vez del WLTC. Antes se simulaba WLTC y se comparaba contra una cifra NEDC, que son
pruebas distintas (por eso salían errores de +25 %).

El NEDC se reconstruye por segmentos lineales desde su definición (4 × ECE-15 de 195 s + EUDC de
400 s, 1180 s). Comprobación contra las cifras publicadas (Wikipedia, "New European Driving Cycle"):
distancia total 10.932 m (reconstruido ≈ 10.859 m, −0,7 %), ECE-15 3.976 m en 4 ciclos
(reconstruido 4.037 m, +1,5 %), EUDC 6.956 m (reconstruido 6.822 m, −1,9 %). La diferencia viene de que las
aceleraciones oficiales no son exactamente lineales (cambios de marcha). Es una reconstrucción, no el
archivo oficial; la incertidumbre del ciclo es del orden de 1-2 % en distancia.

Alcance (honesto):
  - Yuan Up (380 km, bydauto.com.co) y Chery iCAR 03 (410 km, chery.com.co): la ficha colombiana declara NEDC -> se simulan.
  - BYD Seagull: los 405 km son CLTC (carnewschina / evkx.net, 38 kWh, 9,14-9,6 kWh/100 km), NO NEDC. El CLTC-P no
    está reconstruido aquí (requiere el archivo oficial GB/T 38146.1), así que NO se puede simular: queda como limitación.
  - Las pruebas R101 de eléctricos se hacen con A/C y luces apagados; el modelo usa p_aux = 300 W (mismo supuesto de la
    validación WLTP). Como sensibilidad se reporta p_aux = 0.

Uso: python3 validacion_nedc.py   Salida: resultados/validacion_nedc.csv
"""
import dataclasses
import os
import numpy as np
import pandas as pd

from modelo import consumo_traza
from parametros import RHO_WLTP
from vehiculos_flota import FLOTA

ECE = [(0, 11, 0, 0), (11, 15, 0, 15), (15, 23, 15, 15), (23, 25, 15, 10), (25, 28, 10, 0), (28, 49, 0, 0),
       (49, 54, 0, 15), (54, 56, 15, 15), (56, 61, 15, 32), (61, 85, 32, 32), (85, 93, 32, 10), (93, 96, 10, 0),
       (96, 117, 0, 0), (117, 122, 0, 15), (122, 124, 15, 15), (124, 133, 15, 35), (133, 135, 35, 35),
       (135, 143, 35, 50), (143, 155, 50, 50), (155, 163, 50, 35), (163, 176, 35, 35), (176, 188, 35, 0), (188, 195, 0, 0)]
EUDC = [(0, 20, 0, 0), (20, 61, 0, 70), (61, 111, 70, 70), (111, 119, 70, 50), (119, 188, 50, 50), (188, 201, 50, 70),
        (201, 251, 70, 70), (251, 286, 70, 100), (286, 316, 100, 100), (316, 336, 100, 120), (336, 346, 120, 120),
        (346, 380, 120, 0), (380, 400, 0, 0)]
TOL = 0.10
FAV = dict(eta_traccion=0.92, eta_regen=0.80, p_aux=150.0)
SIMULABLES = {"byd_yuan_up": "bydauto.com.co (380 km NEDC)", "chery_icar_03": "chery.com.co (410 km NEDC)"}
NO_SIMULABLES = {"byd_seagull_dolphin_mini": "405 km es CLTC (carnewschina.com, evkx.net), ciclo no reconstruido"}


def _seg(seg):
    return np.concatenate([np.linspace(v0, v1, b - a, endpoint=False) for a, b, v0, v1 in seg])


def nedc_kmh():
    return np.concatenate([np.tile(_seg(ECE), 4), _seg(EUDC)])


def main():
    v = nedc_kmh()
    print(f"NEDC reconstruido: {len(v)} s, {v.sum() / 3600 * 1000:.0f} m (oficial 10.932 m), vmax {v.max():.0f} km/h")
    filas = []
    for vid, fuente in SIMULABLES.items():
        p = FLOTA[vid]()
        meta = p.bateria_util / p.autonomia_wltp * 100.0
        est = consumo_traza(v, p, dt=1.0, rho=RHO_WLTP).consumo
        est0 = consumo_traza(v, dataclasses.replace(p, p_aux=0.0), dt=1.0, rho=RHO_WLTP).consumo
        fav = consumo_traza(v, dataclasses.replace(p, **FAV), dt=1.0, rho=RHO_WLTP).consumo
        err, err0, errf = (est - meta) / meta, (est0 - meta) / meta, (fav - meta) / meta
        res = "PASA" if abs(err) <= TOL else ("EXPLICABLE POR INCERTIDUMBRE" if abs(errf) <= TOL or abs(err0) <= TOL else "NO PASA")
        filas.append(dict(vehiculo_id=vid, meta_nedc=round(meta, 2), modelo_nedc=round(est, 2),
                          error_nedc_pct=round(100 * err, 1), error_p_aux0_pct=round(100 * err0, 1),
                          error_extremo_favorable_pct=round(100 * errf, 1), resultado=res, fuente_meta=fuente))
    for vid, motivo in NO_SIMULABLES.items():
        filas.append(dict(vehiculo_id=vid, resultado="NO SIMULABLE", fuente_meta=motivo))
    df = pd.DataFrame(filas)
    os.makedirs("resultados", exist_ok=True)
    df.to_csv(os.path.join("resultados", "validacion_nedc.csv"), index=False)
    pd.set_option("display.width", 200, "display.max_columns", None, "display.max_colwidth", 60)
    print(df.to_string(index=False))


if __name__ == "__main__":
    main()
