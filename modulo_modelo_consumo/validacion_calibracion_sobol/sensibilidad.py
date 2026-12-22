"""
sensibilidad.py — Paso 5: ¿cuánto importa no conocer los parámetros exactos?

Dos preguntas distintas, y la segunda es la que le sirve a la tesis:

  (1) ¿Cuánta varianza del CONSUMO explica cada parámetro?  -> índices de Sobol
  (2) ¿Alcanza esa incertidumbre para CAMBIAR LA RUTA elegida? -> Monte Carlo
      sobre el par de rutas candidatas

La pregunta (2) es la relevante porque un modelo de ruteo no necesita acertar
el consumo absoluto: necesita ordenar bien dos alternativas. Si la ruta corta y
empinada gana frente a la larga y plana con el 97% de las combinaciones de
parámetros plausibles, la conclusión de la tesis es robusta aunque el consumo
absoluto tenga ±15% de error. Si gana solo el 55% de las veces, no hay
conclusión que reportar: hay que reducir la incertidumbre primero.

Distribuciones: uniformes sobre el rango de literatura. Se documenta el rango,
no un valor puntual — es la forma honesta de admitir lo que no se sabe.
"""

import numpy as np
import pandas as pd
from dataclasses import replace
from SALib.sample import sobol as sobol_sample
from SALib.analyze import sobol as sobol_analyze

from parametros import byd_dolphin_449, densidad_ciudad, densidad_aire
from modelo import consumo_traza, consumo_por_arco
from ciclos import wltc_urbano, wltc_3b, perfil_pendiente_sintetico

# ---------------------------------------------------------------------------
# Espacio de incertidumbre
# ---------------------------------------------------------------------------

# Cd·A: el rango NO se escribe a mano, se deriva de sus dos fuentes para que el
# número y su justificación no se puedan desincronizar (corrección 5, bitácora).
# Cd = 0.301 viene del fabricante y se toma como fijo; lo único incierto es el
# área frontal, que BYD no publica y se estima como factor × ancho × alto.
CD_FIJO = 0.301          # fabricante (evspecs / arenaev)
ANCHO_M, ALTO_M = 1.770, 1.570                  # fabricante
FACTOR_AREA = (0.79, 0.85)                      # rango usual en hatchbacks
CDA_BOUNDS = [CD_FIJO * f * ANCHO_M * ALTO_M for f in FACTOR_AREA]  # ≈ [0.661, 0.711]

PROBLEMA = {
    "num_vars": 7,
    "names": ["CdA", "crr0", "eta_traccion", "eta_regen", "eps_rot",
              "p_aux", "masa_extra"],
    "bounds": [
        CDA_BOUNDS,        # Cd·A: Cd fijo, incertidumbre solo del área frontal
        [0.007, 0.014],    # Crr0: pavimento bueno a malla vial deteriorada
        [0.84, 0.92],      # eta_traccion
        [0.50, 0.80],      # eta_regen: el más incierto y el más importante en pendiente
        [0.03, 0.05],      # eps_rot
        [150.0, 800.0],    # p_aux [W]
        [0.0, 300.0],      # masa_extra [kg]: 1 a 4 pasajeros
    ],
    "dists": ["unif"] * 7,
}

JUSTIFICACION_RANGOS = {
    "CdA": f"Cd = {CD_FIJO} del fabricante (fijo); el área frontal se estima como "
           f"{FACTOR_AREA[0]}–{FACTOR_AREA[1]} × ancho({ANCHO_M} m) × alto({ALTO_M} m), "
           f"porque BYD no la publica. De ahí Cd·A ∈ "
           f"[{CDA_BOUNDS[0]:.3f}, {CDA_BOUNDS[1]:.3f}] m². "
           "CORRECCIÓN (bitácora, decisión 5): el código usaba [0.59, 0.79], un rango "
           "más ancho y desplazado que no se seguía de esta justificación. Se corrigió "
           "el número, no el texto, y ahora se deriva en código para que no se "
           "vuelvan a desincronizar.",
    "crr0": "0.007 en asfalto nuevo a 0.014 en pavimento deteriorado "
            "(relevante: buena parte de la malla vial de Bogotá está en regular "
            "o mal estado según los informes del IDU).",
    "eta_traccion": "Rango típico de tren PMSM + inversor + reductor en uso urbano.",
    "eta_regen": "Rango amplio a propósito: depende de la aceptación de carga de "
                 "la batería LFP, de la temperatura y de la estrategia del "
                 "fabricante. Es el parámetro que más se debe calibrar con eVED.",
    "eps_rot": "Inercia rotativa equivalente en vehículos ligeros de una marcha.",
    "p_aux": "150 W (día, sin clima) a 800 W (noche, luces, desempañador, audio).",
    "masa_extra": "0 a 300 kg = conductor solo hasta cuatro ocupantes con equipaje. "
                  "Afecta rodadura, inercia Y gravedad a la vez.",
}


def _params_desde_x(x, base=None):
    base = base or byd_dolphin_449()
    cda, crr0, eta_t, eta_r, eps, paux, m_extra = x
    p = replace(base, area_frontal=cda / base.cd, crr0=crr0,
                eta_traccion=eta_t, eta_regen=eta_r, eps_rot=eps, p_aux=paux)
    return p, m_extra


# ---------------------------------------------------------------------------
# (1) Índices de Sobol sobre el consumo
# ---------------------------------------------------------------------------

ESCENARIOS = {
    "urbano_plano": dict(pendiente_pct=0.0, patron="constante",
                         desc="ciclo urbano WLTC (Low+Medium), sin pendiente"),
    "subida_6pct": dict(pendiente_pct=6.0, patron="constante",
                        desc="mismo ciclo subiendo al 6% sostenido (ladera de los cerros)"),
    "ida_vuelta_6pct": dict(pendiente_pct=6.0, patron="ida_vuelta",
                            desc="sube 6% la mitad de la distancia y baja 6% la otra mitad (desnivel neto cero; aísla la regeneración)"),
}


def sobol_escenario(escenario: str, N: int = 512, ciudad: str = "bogota",
                    verbose: bool = True):
    cfg = ESCENARIOS[escenario]
    ciclo = wltc_urbano()
    v = ciclo.v_kmh.values
    pend_pct = perfil_pendiente_sintetico(len(v), cfg["pendiente_pct"], cfg["patron"], v_kmh=v)
    theta = np.arctan(pend_pct / 100.0)
    rho = densidad_ciudad(ciudad)

    X = sobol_sample.sample(PROBLEMA, N, calc_second_order=False)
    Y = np.empty(len(X))
    for i, x in enumerate(X):
        p, m_extra = _params_desde_x(x)
        Y[i] = consumo_traza(v, p, pendiente_rad=theta, rho=rho,
                             masa_extra_kg=m_extra).consumo

    Si = sobol_analyze.analyze(PROBLEMA, Y, calc_second_order=False,
                               print_to_console=False)
    tabla = pd.DataFrame({
        "parametro": PROBLEMA["names"],
        "S1": Si["S1"], "S1_conf": Si["S1_conf"],
        "ST": Si["ST"], "ST_conf": Si["ST_conf"],
    }).sort_values("ST", ascending=False)

    resumen = dict(escenario=escenario, desc=cfg["desc"], ciudad=ciudad,
                   n_evaluaciones=len(X),
                   media=float(Y.mean()), std=float(Y.std()),
                   p5=float(np.percentile(Y, 5)), p95=float(np.percentile(Y, 95)))
    resumen["rango_relativo_pct"] = (resumen["p95"] - resumen["p5"]) / resumen["media"] * 100

    if verbose:
        print("=" * 78)
        print(f"SOBOL — {escenario}: {cfg['desc']}")
        print("=" * 78)
        print(f"consumo medio {resumen['media']:.2f} kWh/100km   "
              f"IC90 [{resumen['p5']:.2f}, {resumen['p95']:.2f}]   "
              f"amplitud {resumen['rango_relativo_pct']:.1f}% de la media")
        print(tabla.to_string(index=False, float_format=lambda v: f"{v:.3f}"))
        print("\nLectura: S1 = efecto propio del parámetro; ST = efecto propio + "
              "\ninteracciones. ST >> S1 significa que ese parámetro solo importa "
              "\nen combinación con otros.")
    return dict(tabla=tabla, resumen=resumen, Y=Y, X=X)


# ---------------------------------------------------------------------------
# (2) Robustez de la decisión de ruteo
# ---------------------------------------------------------------------------

# Dos rutas entre el MISMO origen y destino (mismo desnivel neto: +120 m).
# Es el dilema central del ruteo energético: ¿conviene la ruta corta y empinada
# o la larga con pendientes suaves?
RUTA_CORTA_EMPINADA = [
    # (longitud_m, pendiente_%, v_kmh)
    (1200, 2.0, 35), (900, 9.0, 22), (700, 11.0, 18),
    (900, -4.0, 30), (1300, 1.8, 40),
]
RUTA_LARGA_SUAVE = [
    (2000, 1.0, 45), (1800, 3.0, 40), (1600, 2.5, 40),
    (1500, 3.0, 38), (1400, 0.8, 45),
]
# Segundo par: la ruta corta tiene un MORRO (sube, baja y vuelve a subir).
# Aquí la energía del descenso solo se recupera parcialmente, así que el atajo
# deja de ser obviamente mejor. Es el caso donde la incertidumbre sí decide.
RUTA_CON_MORRO = [
    (1000, 2.0, 35), (1200, 10.0, 20), (1200, -8.0, 32),
    (1000, 9.0, 22), (1000, 3.6, 35),
]
RUTA_RODEO_SUAVE = [(1640, 170 / 8200 * 100, 40)] * 5   # 8.2 km de pendiente uniforme

PARES_DE_RUTAS = {
    "atajo_vs_rodeo": (("corta y empinada", RUTA_CORTA_EMPINADA),
                       ("larga y suave", RUTA_LARGA_SUAVE)),
    "morro_vs_rodeo": (("corta con morro", RUTA_CON_MORRO),
                       ("rodeo suave", RUTA_RODEO_SUAVE)),
}

# Control obligatorio: en cada par, ambas rutas deben tener el MISMO desnivel
# neto, o no son alternativas del mismo par origen-destino y la comparación no
# dice nada.
for _n, ((_, _a), (_, _b)) in PARES_DE_RUTAS.items():
    _da = sum(L * p / 100 for L, p, _ in _a)
    _db = sum(L * p / 100 for L, p, _ in _b)
    assert abs(_da - _db) < 5.0, f"{_n}: desniveles distintos ({_da:.0f} vs {_db:.0f} m)"


def _desnivel(ruta):
    return sum(L * p / 100.0 for L, p, _ in ruta)


def _consumo_ruta(ruta, params, rho, masa_extra=0.0):
    p = replace(params, m_ensayo=params.m_ensayo + masa_extra)
    return sum(consumo_por_arco(L, pct, v, p, rho=rho) for L, pct, v in ruta)


def robustez_ruteo(n: int = 20_000, ciudad: str = "bogota", semilla: int = 11,
                   par: str = "atajo_vs_rodeo", verbose: bool = True):
    """¿Con qué frecuencia la ruta corta sigue siendo la mejor?"""
    rng = np.random.default_rng(semilla)
    base = byd_dolphin_449()
    rho = densidad_ciudad(ciudad)
    (nom_a, ruta_a), (nom_b, ruta_b) = PARES_DE_RUTAS[par]

    lo = np.array([b[0] for b in PROBLEMA["bounds"]])
    hi = np.array([b[1] for b in PROBLEMA["bounds"]])
    X = rng.uniform(lo, hi, size=(n, len(lo)))

    e_corta = np.empty(n)
    e_larga = np.empty(n)
    for i, x in enumerate(X):
        p, m_extra = _params_desde_x(x, base)
        e_corta[i] = _consumo_ruta(ruta_a, p, rho, m_extra)
        e_larga[i] = _consumo_ruta(ruta_b, p, rho, m_extra)

    gana_corta = e_corta < e_larga
    dif = e_larga - e_corta

    km_c = sum(L for L, _, _ in ruta_a) / 1000
    km_l = sum(L for L, _, _ in ruta_b) / 1000

    res = dict(
        par=par, nombre_a=nom_a, nombre_b=nom_b,
        p_gana_corta=float(gana_corta.mean()),
        km_corta=km_c, km_larga=km_l,
        desnivel_corta=_desnivel(ruta_a),
        desnivel_larga=_desnivel(ruta_b),
        E_corta_media=float(e_corta.mean()), E_larga_media=float(e_larga.mean()),
    )
    # Ahorro de elegir la MEJOR de las dos en cada muestra, respecto a la peor:
    # es lo que gana el ruteo energético frente a elegir la ruta equivocada.
    mejor, peor = np.minimum(e_corta, e_larga), np.maximum(e_corta, e_larga)
    ahorro = (peor - mejor) / peor * 100
    res.update(ahorro_medio_pct=float(ahorro.mean()),
               ahorro_p5_pct=float(np.percentile(ahorro, 5)),
               ahorro_p95_pct=float(np.percentile(ahorro, 95)))

    # ¿Qué parámetro decide cuando la decisión se voltea? Correlación de rango
    # entre cada parámetro y la diferencia de consumo entre rutas.
    from scipy.stats import spearmanr
    corr = [spearmanr(X[:, j], dif).statistic for j in range(X.shape[1])]
    influencia = pd.DataFrame({"parametro": PROBLEMA["names"],
                               "rho_spearman_vs_diferencia": corr}) \
        .assign(abs_=lambda d: d.rho_spearman_vs_diferencia.abs()) \
        .sort_values("abs_", ascending=False).drop(columns="abs_")

    if verbose:
        print("=" * 78)
        print(f"ROBUSTEZ DE LA DECISIÓN DE RUTEO — {par} ({ciudad}, {n:,} muestras)")
        print("=" * 78)
        print(f"{nom_a:<18}: {km_c:.1f} km, desnivel neto "
              f"{res['desnivel_corta']:+.0f} m, consumo medio "
              f"{res['E_corta_media']*1000:.0f} Wh")
        print(f"{nom_b:<18}: {km_l:.1f} km, desnivel neto "
              f"{res['desnivel_larga']:+.0f} m, consumo medio "
              f"{res['E_larga_media']*1000:.0f} Wh")
        print()
        print(f"P({nom_a} consume menos) = {res['p_gana_corta']*100:.1f} %")
        print(f"ahorro de elegir la mejor vs. la peor = {res['ahorro_medio_pct']:.1f} % "
              f"(IC90: {res['ahorro_p5_pct']:.1f}% a {res['ahorro_p95_pct']:.1f}%)")
        print()
        print("Qué parámetro decide (correlación de Spearman con la diferencia):")
        print(influencia.to_string(index=False, float_format=lambda v: f"{v:+.3f}"))
        p = res["p_gana_corta"]
        if p > 0.95 or p < 0.05:
            print("\nCONCLUSIÓN ROBUSTA: la incertidumbre de los parámetros no "
                  "\ncambia el orden de las rutas. Se puede reportar la conclusión.")
        else:
            print("\nCONCLUSIÓN FRÁGIL: la incertidumbre alcanza a voltear la "
                  "\ndecisión. Hay que calibrar antes de concluir; prioridad al "
                  "\nparámetro de arriba en la tabla.")
    return dict(resumen=res, influencia=influencia,
                E_corta=e_corta, E_larga=e_larga, X=X)


def tornado_oat(ciudad: str = "bogota", escenario: str = "subida_6pct"):
    """Efecto de mover un parámetro a la vez a sus extremos (gráfico tornado).

    Complementa a Sobol: es menos riguroso pero se lee de inmediato y sirve
    para el documento escrito.
    """
    base = byd_dolphin_449()
    cfg = ESCENARIOS[escenario]
    ciclo = wltc_urbano()
    v = ciclo.v_kmh.values
    theta = np.arctan(perfil_pendiente_sintetico(
        len(v), cfg["pendiente_pct"], cfg["patron"], v_kmh=v) / 100.0)
    rho = densidad_ciudad(ciudad)

    x_ref = np.array([np.mean(b) for b in PROBLEMA["bounds"]])
    p, m = _params_desde_x(x_ref, base)
    ref = consumo_traza(v, p, pendiente_rad=theta, rho=rho, masa_extra_kg=m).consumo

    filas = []
    for j, nombre in enumerate(PROBLEMA["names"]):
        vals = []
        for extremo in PROBLEMA["bounds"][j]:
            x = x_ref.copy()
            x[j] = extremo
            p, m = _params_desde_x(x, base)
            vals.append(consumo_traza(v, p, pendiente_rad=theta, rho=rho,
                                      masa_extra_kg=m).consumo)
        filas.append(dict(parametro=nombre, bajo=vals[0], alto=vals[1],
                          amplitud_pct=abs(vals[1] - vals[0]) / ref * 100))
    return ref, pd.DataFrame(filas).sort_values("amplitud_pct", ascending=False)


if __name__ == "__main__":
    for esc in ESCENARIOS:
        sobol_escenario(esc, N=256)
        print()
    ref, t = tornado_oat()
    print("=" * 78)
    print(f"TORNADO (un parámetro a la vez) — referencia {ref:.2f} kWh/100km")
    print("=" * 78)
    print(t.to_string(index=False, float_format=lambda v: f"{v:.2f}"))
    print()
    for par in PARES_DE_RUTAS:
        robustez_ruteo(n=5000, par=par)
        print()
