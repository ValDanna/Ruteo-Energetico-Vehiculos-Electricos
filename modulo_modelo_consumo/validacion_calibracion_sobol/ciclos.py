"""
ciclos.py — Ciclos de conducción.

El WLTC clase 3b (1801 s, 23.266 km) viene del paquete `wltp` (implementación
del reglamento UNECE GTR No.15) y queda cacheado en datos/wltc_class3b.csv
para que el resultado sea reproducible sin dependencias.

Nota metodológica clave: TODOS los ciclos de homologación se corren en
dinamómetro plano. Sirven para validar rodadura, aerodinámica e inercia, pero
NO validan el término gravitacional. Ése hay que validarlo con datos reales
(eVED, o la prueba del Kwid E-Tech en Santander).
"""

import os
import numpy as np
import pandas as pd

AQUI = os.path.dirname(os.path.abspath(__file__))
CSV_WLTC = os.path.join(AQUI, "datos", "wltc_class3b.csv")

FASES_WLTC = ["Low", "Medium", "High", "Extra-High"]


def wltc_3b() -> pd.DataFrame:
    """Traza oficial WLTC clase 3b: columnas t_s, v_kmh, fase (1 Hz)."""
    if os.path.exists(CSV_WLTC):
        return pd.read_csv(CSV_WLTC)
    from wltp.cycles import class3           # respaldo si falta el CSV
    d = class3.class_data_b()
    v = np.array(d["cycle"], dtype=float)
    fase = np.empty(len(v), dtype=object)
    for (a, b), n in zip(d["parts"], FASES_WLTC):
        fase[a:b + 1] = n
    df = pd.DataFrame({"t_s": np.arange(len(v)), "v_kmh": v, "fase": fase})
    os.makedirs(os.path.dirname(CSV_WLTC), exist_ok=True)
    df.to_csv(CSV_WLTC, index=False)
    return df


def wltc_urbano() -> pd.DataFrame:
    """Fases Low + Medium: el subconjunto representativo de tráfico urbano."""
    df = wltc_3b()
    return df[df.fase.isin(["Low", "Medium"])].reset_index(drop=True)


def perfil_pendiente_sintetico(n: int, pendiente_pct: float,
                               patron: str = "constante",
                               v_kmh=None) -> np.ndarray:
    """Perfil de pendiente en % para pruebas controladas.

    'constante'  : misma pendiente todo el trayecto
    'ida_vuelta' : primera mitad de la DISTANCIA subiendo, segunda bajando.
                   Se parte por distancia acumulada (no por tiempo), de modo
                   que el ascenso y el descenso son iguales y el perfil cierra
                   en la misma altura; así se aísla cuánta energía devuelve la
                   regeneración. Requiere `v_kmh` (velocidad de cada segundo).
    'sierra'     : alternancia cada 100 s, tipo topografía de ladera
    """
    if patron == "constante":
        return np.full(n, pendiente_pct)
    if patron == "ida_vuelta":
        if v_kmh is None:
            raise ValueError("'ida_vuelta' parte el perfil por distancia: "
                             "pase v_kmh")
        dist = np.cumsum(np.asarray(v_kmh, dtype=float) / 3.6)
        p = np.full(n, pendiente_pct)
        p[dist > dist[-1] / 2.0] = -pendiente_pct
        return p
    if patron == "sierra":
        t = np.arange(n)
        return pendiente_pct * np.sign(np.sin(2 * np.pi * t / 200.0))
    raise ValueError(patron)


def perfil_ladera_bogota(n: int, elev_inicial: float = 2600.0,
                         desnivel_m: float = 200.0) -> np.ndarray:
    """Pendiente de un ascenso continuo a los cerros orientales.

    Un desnivel de 200 m sobre un recorrido urbano típico corresponde, por
    ejemplo, a subir de la carrera 7 hacia la circunvalar en Chapinero.
    Se reparte de forma uniforme en el tiempo (aproximación; el perfil real
    saldrá del MDT de IDECA).
    """
    return np.full(n, np.nan)  # marcador: usar pendiente_desde_elevacion


def elevacion_ladera(dist_m: np.ndarray, desnivel_m: float = 200.0,
                     elev_inicial: float = 2600.0) -> np.ndarray:
    """Perfil de elevación lineal que gana `desnivel_m` a lo largo del trayecto."""
    d = np.asarray(dist_m, dtype=float)
    if d.max() <= 0:
        return np.full_like(d, elev_inicial)
    return elev_inicial + desnivel_m * (d / d.max())


def distancia_acumulada(v_kmh, dt: float = 1.0) -> np.ndarray:
    """Distancia recorrida acumulada [m] a partir de la velocidad."""
    v = np.asarray(v_kmh, dtype=float) / 3.6
    return np.cumsum(v * dt)


if __name__ == "__main__":
    df = wltc_3b()
    print(df.head())
    print("puntos:", len(df), " distancia:", df.v_kmh.sum() / 3600, "km")
    print(df.groupby("fase").agg(
        n=("v_kmh", "size"), v_media=("v_kmh", "mean"), v_max=("v_kmh", "max"),
        km=("v_kmh", lambda s: s.sum() / 3600)).loc[FASES_WLTC])
