"""
diagnostico_model3_epa2024.py — ARCHIVO NUEVO. No modifica ningún archivo existente ni ningún parámetro del proyecto.

Prueba la hipótesis de que el Tesla Model 3 falla la validación (+26,1 %) porque sus coeficientes de rodadura/aerodinámica
vienen del certificado EPA 2019-2020 (carrocería anterior) y no de la carrocería actual.

Dato nuevo: EPA, "Data on Cars Used for Testing Fuel Economy", año modelo 2024 (archivo 24-testcar-2025-05.xlsx,
epa.gov/compliance-and-fuel-economy-data). Fila «Model 3 RWD», Test Vehicle ID 3R124-649670 (y «Model 3 Long Range RWD»,
3R124-782214, con los mismos coeficientes): Target Coef A = 27,02 lbf, B = 0,2873 lbf/mph, C = 0,0122 lbf/mph²; ETW = 4250 lb.
(Certificado anterior usado hoy: Standard Range A = 36,01 lbf, C = 0,01667 lbf/mph²; Long Range A = 38,51, C = 0,01610.)

Conversión (idéntica a la de vehiculos_flota.py para el Model Y, rho_ref = 1,2 kg/m³):
    crr0 = A[N] / (ETW[kg] · g)        CdA = 2 · C[N/(m/s)²] / rho_ref
Se verifica la conversión reproduciendo los valores que ya usa el proyecto para el certificado L1Y (Model Y 2022):
    A = 25,02 lbf, C = 0,0121, ETW = 4250 lb  ->  crr0 = 0,00589, CdA = 0,4489 m²  (coinciden con vehiculos_flota.py).

Es una PRUEBA DE SENSIBILIDAD con datos medidos, no un cambio al modelo. Para adoptarlo, hay que editar tesla_model_3_rwd()
en vehiculos_flota.py (ver VALIDACION_FLOTA_HOMOGENEA.md), lo cual cambia el consumo del Model 3 en todo el proyecto.

Caveat: el archivo no indica la carrocería. Se asume que «Model 3 RWD» año modelo 2024 es el rediseño actual (Highland);
conviene confirmarlo.

Uso: python3 diagnostico_model3_epa2024.py     Salida: resultados/diagnostico_model3_epa2024.csv
"""
import dataclasses
import os
import pandas as pd

from ciclos import wltc_3b
from modelo import consumo_traza
from parametros import RHO_WLTP
from vehiculos_flota import FLOTA

LBF, MPH, G, RHO_REF, LB = 4.44822, 0.44704, 9.80665, 1.2, 0.45359237
META_MODEL3 = 11.24  # 60 kWh útiles / 534 km WLTP (ev-database.org/car/3403/Tesla-Model-3-RWD)


def convertir(A_lbf, C_lbf_mph2, etw_lb):
    m = etw_lb * LB
    return A_lbf * LBF / (m * G), 2.0 * (C_lbf_mph2 * LBF / MPH ** 2) / RHO_REF


def main():
    v = wltc_3b().v_kmh.values
    p = FLOTA["tesla_model_3_rwd"]()
    crr_chk, cda_chk = convertir(25.02, 0.0121, 4250)
    print(f"Verificación de la conversión con L1Y (Model Y 2022): crr0 {crr_chk:.5f} (proyecto 0,00589), CdA {cda_chk:.4f} (proyecto 0,4489)")
    casos = {
        "actual (certificado L13 2019-2020, SR/LR promedio)": (p.crr0, p.cd * p.area_frontal),
        "EPA MY2024 Model 3 RWD (3R124-649670)": convertir(27.02, 0.0122, 4250),
        "EPA MY2024 Model 3 Long Range AWD (3D224-649671)": convertir(30.98, 0.0141, 4250),
    }
    filas = []
    for nombre, (crr0, cda) in casos.items():
        q = dataclasses.replace(p, crr0=round(crr0, 4), area_frontal=cda / p.cd)
        est = consumo_traza(v, q, dt=1.0, rho=RHO_WLTP).consumo
        filas.append(dict(caso=nombre, crr0=round(crr0, 5), CdA_m2=round(cda, 4), modelo_kWh_100km=round(est, 2),
                          meta_kWh_100km=META_MODEL3, error_pct=round(100 * (est - META_MODEL3) / META_MODEL3, 1)))
    df = pd.DataFrame(filas)
    os.makedirs("resultados", exist_ok=True)
    df.to_csv(os.path.join("resultados", "diagnostico_model3_epa2024.csv"), index=False)
    pd.set_option("display.width", 200, "display.max_colwidth", 60)
    print(df.to_string(index=False))


if __name__ == "__main__":
    main()
