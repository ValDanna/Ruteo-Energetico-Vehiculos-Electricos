"""
capa_paradas_calibracion.py — Calibra la CAPA DE PARADAS (archivo nuevo; no modifica
ningún archivo existente del proyecto).

Idea: el modelo base (`consumo_arco_kwh`) asume velocidad constante por arco y por eso
subestima el consumo urbano. Lo que le falta es la energía de las aceleraciones y frenadas
(no solo paradas completas: en el WLTC Low+Medium las paradas completas son solo ~18% de la
energía cinética que se vuelve a ganar). Se mide con la ENERGÍA CINÉTICA POSITIVA por km:

    PKE = Σ max(½(v[t+1]² − v[t]²), 0) / distancia      [J/kg/km]

Calibración en dos partes:
  1. PKE esperado en función de la velocidad promedio del viaje (incluye paradas), desde
     viajes reales (eVED, Ann Arbor) -> capa_paradas_tabla_pke.csv
  2. Por vehículo: costo extra [Wh/km] = k_veh × PKE, donde "extra" = consumo_traza de la
     traza real MENOS consumo_traza a velocidad constante igual a la promedio.
     k_veh se ajusta (por el origen) con los viajes de eVED -> capa_paradas_coef_flota.csv

Se valida (capa_paradas_validacion.py) con fuentes que NO entraron en el ajuste: fases del WLTC.
Uso:  python3 capa_paradas_calibracion.py
"""
import _capa1  # noqa: F401  (ruta a la capa 1)
import os
import numpy as np, pandas as pd
from modelo import consumo_traza
from vehiculos_flota import FLOTA, vehiculo
from parametros import densidad_ciudad

CSV_EVED = os.environ.get("EVED_CSV", os.path.join(_capa1.CAPA1_DIR, "base_filtrada_recorridos.csv"))


def metricas_traza(v_ms, params, rho):
    """v_ms a 1 s. Devuelve vprom, pke y extra [Wh/km] (traza completa - velocidad constante)."""
    d = v_ms.sum() / 1000.0
    dur = len(v_ms)
    dke = 0.5 * np.diff(v_ms ** 2)
    pke = dke[dke > 0].sum() / d
    vp = d * 1000.0 / dur * 3.6
    ef = consumo_traza(v_ms * 3.6, params, dt=1.0, pendiente_rad=None, rho=rho).totales["E_bateria_kWh"] * 1000 / d
    vc = np.full(dur, vp)
    ec = consumo_traza(vc, params, dt=1.0, pendiente_rad=None, rho=rho).totales["E_bateria_kWh"] * 1000 / (vc.sum() / 3.6 / 1000)
    return dict(vprom=vp, pke=pke, ef=ef, ec=ec, extra=ef - ec, dist=d)


def viajes_eved(min_km=1.0, min_s=120):
    df = pd.read_csv(CSV_EVED, usecols=["archivo_semana", "veh_id", "trip", "t_s", "v_kmh"])
    out = []
    for _, g in df.groupby(["archivo_semana", "veh_id", "trip"]):
        t, v = g.t_s.values, g.v_kmh.values / 3.6
        if len(t) < 60:
            continue
        tt = np.arange(t[0], t[-1], 1.0)
        x = np.interp(tt, t, v)
        if x.sum() / 1000 < min_km or len(x) < min_s:
            continue
        out.append(x)
    return out


if __name__ == "__main__":
    rho = densidad_ciudad("bogota")
    viajes = viajes_eved()
    print(len(viajes), "viajes eVED utilizables")

    # 1) PKE vs velocidad promedio (independiente del vehículo)
    filas = []
    for x in viajes:
        d = x.sum() / 1000
        dke = 0.5 * np.diff(x ** 2)
        filas.append(dict(vprom=d * 1000 / len(x) * 3.6, pke=dke[dke > 0].sum() / d, dist=d))
    r = pd.DataFrame(filas)
    bordes = [0, 15, 20, 25, 30, 40, 50, 60, 200]
    r["bin"] = pd.cut(r.vprom, bordes)
    tabla = r.groupby("bin", observed=True).agg(
        vprom=("vprom", "median"), pke_mediana=("pke", "median"),
        pke_p25=("pke", lambda s: s.quantile(.25)), pke_p75=("pke", lambda s: s.quantile(.75)),
        n_viajes=("pke", "size"), km=("dist", "sum")).round(3)
    tabla.to_csv("capa_paradas_tabla_pke.csv")
    print(tabla)

    # 2) coeficiente por vehículo (ajuste por el origen: extra = k * pke)
    filas = []
    for vid in FLOTA:
        p = vehiculo(vid)
        m = pd.DataFrame([metricas_traza(x, p, rho) for x in viajes])
        m = m[m.vprom <= 60]
        k = (m.pke * m.extra).sum() / (m.pke ** 2).sum()
        ss_res = ((m.extra - k * m.pke) ** 2).sum()
        ss_tot = ((m.extra - m.extra.mean()) ** 2).sum()
        filas.append(dict(vehiculo=vid, k_wh_km_por_Jkgkm=round(k, 5), r2=round(1 - ss_res / ss_tot, 3), n=len(m)))
        print(filas[-1])
    pd.DataFrame(filas).to_csv("capa_paradas_coef_flota.csv", index=False)
