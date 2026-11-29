"""
Genera errores de altura simulados para las esquinas de la red, para propagar
la incertidumbre del modelo de terreno hasta la ruta.

Cada simulación es un campo aleatorio gaussiano de media cero, desviación
estándar sigma_z y correlación exponencial rho(d) = exp(-d / ancho), la misma
que se midió para cada ciudad. El campo se genera en una grilla regular con el
método de incrustación circulante (FFT), que reproduce exactamente esa
covarianza en la grilla, y a cada esquina se le asigna el valor de la celda
donde cae.

Salida, por ciudad: alturas_simuladas_<ciudad>.npz con
  nodo : ids de las esquinas (los de D4_alturas_esquinas.csv / D4M_...)
  dz   : matriz n_sim x esquinas, error de altura en metros (float32)
  meta : JSON con sigma_z_m, ancho_correlacion_m, modelo, semilla, n_sim,
         paso de grilla, SHA del CSV de entrada y comprobaciones.

Supuesto declarado: Todas las esquinas reciben el mismo sigma_z, también las
de altura estimada; el error propio de la estimación no se suma aquí.

Uso:
  aux_alturas_simuladas.py --ciudad bogota   --csv D4_alturas_esquinas.csv
  aux_alturas_simuladas.py --ciudad medellin --csv D4M_alturas_esquinas.csv
"""
import argparse
import hashlib
import json
import time

import numpy as np
import pandas as pd
from scipy import fft

PARAMETROS = {
    # sigma_z y ancho adoptados (ramas oficiales sigma0536_v1_1 y med_sigma054)
    "bogota": {"sigma_z_m": 0.536, "ancho_correlacion_m": 53.6, "semilla": 20261129},
    "medellin": {"sigma_z_m": 0.539, "ancho_correlacion_m": 59.2, "semilla": 20261130},
}


def sha256(ruta):
    h = hashlib.sha256()
    with open(ruta, "rb") as f:
        for bloque in iter(lambda: f.read(1 << 20), b""):
            h.update(bloque)
    return h.hexdigest()


def espectro(nx, ny, paso, ancho):
    """Raíz de los autovalores de la covarianza exponencial incrustada en un toro."""
    dx = np.minimum(np.arange(nx), nx - np.arange(nx)) * paso
    dy = np.minimum(np.arange(ny), ny - np.arange(ny)) * paso
    d = np.sqrt(dy[:, None] ** 2 + dx[None, :] ** 2)
    cov = np.exp(-d / ancho)                     # correlación (varianza 1)
    lam = fft.rfft2(cov, workers=-1).real        # autovalores (reales: cov simétrica)
    negativos = float((lam < 0).sum())
    minimo_rel = float(lam.min() / lam.max())
    lam = np.clip(lam, 0, None)
    return np.sqrt(lam).astype(np.float32), negativos, minimo_rel


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--ciudad", required=True, choices=list(PARAMETROS))
    ap.add_argument("--csv", required=True)
    ap.add_argument("--n_sim", type=int, default=100)
    ap.add_argument("--paso", type=float, default=5.0, help="tamaño de celda de la grilla, m")
    ap.add_argument("--margen", type=float, default=1000.0, help="relleno alrededor de la red, m")
    ap.add_argument("--salida", default=None)
    a = ap.parse_args()

    p = PARAMETROS[a.ciudad]
    sigma, ancho, semilla = p["sigma_z_m"], p["ancho_correlacion_m"], p["semilla"]
    t0 = time.time()

    esq = pd.read_csv(a.csv)
    nodo = np.array(esq["nodo"].astype(str).tolist(), dtype=str)   # texto fijo, se lee sin pickle
    x, y = esq["x"].to_numpy(), esq["y"].to_numpy()
    print(f"{a.ciudad}: {len(nodo):,} esquinas")

    # Grilla que cubre la red con margen (el margen evita que el campo se
    # "cierre" sobre sí mismo en los bordes del toro)
    x0, y0 = x.min() - a.margen, y.min() - a.margen
    nx = int(np.ceil((x.max() + a.margen - x0) / a.paso)) + 1
    ny = int(np.ceil((y.max() + a.margen - y0) / a.paso)) + 1
    nx, ny = fft.next_fast_len(nx, real=True), fft.next_fast_len(ny, real=True)
    ix = np.floor((x - x0) / a.paso).astype(np.int64)
    iy = np.floor((y - y0) / a.paso).astype(np.int64)
    print(f"grilla {ny} x {nx} celdas de {a.paso} m")

    raiz, negativos, minimo_rel = espectro(nx, ny, a.paso, ancho)
    print(f"autovalores negativos recortados: {negativos:.0f} (mínimo relativo {minimo_rel:.2e})")

    rng = np.random.default_rng(semilla)
    dz = np.empty((a.n_sim, len(nodo)), dtype=np.float32)
    for k in range(a.n_sim):
        w = rng.standard_normal((ny, nx), dtype=np.float32)
        campo = fft.irfft2(fft.rfft2(w, workers=-1) * raiz, s=(ny, nx), workers=-1)
        dz[k] = sigma * campo[iy, ix]
        if (k + 1) % 10 == 0:
            print(f"  simulación {k + 1}/{a.n_sim}  ({time.time() - t0:.0f} s)")

    # Comprobaciones: desviación estándar y correlación por distancia
    de_global = float(dz.std())
    rng_c = np.random.default_rng(1)
    # correlación entre pares de esquinas vecinas, frente a la teórica
    from scipy.spatial import cKDTree
    arbol = cKDTree(np.c_[x, y])
    pares = arbol.query_pairs(r=150, output_type="ndarray")
    pares = pares[rng_c.choice(len(pares), size=min(20000, len(pares)), replace=False)]
    dp = np.hypot(x[pares[:, 0]] - x[pares[:, 1]], y[pares[:, 0]] - y[pares[:, 1]])
    a_ = dz[:, pares[:, 0]] - dz[:, pares[:, 0]].mean(0)
    b_ = dz[:, pares[:, 1]] - dz[:, pares[:, 1]].mean(0)
    r_par = (a_ * b_).mean(0) / (a_.std(0) * b_.std(0))
    vecinos = {}
    for lo, hi in [(0, 25), (25, 50), (50, 75), (75, 100), (100, 150)]:
        m = (dp >= lo) & (dp < hi)
        if m.any():
            dm = float(dp[m].mean())
            vecinos[f"{lo}-{hi} m"] = {"pares": int(m.sum()), "distancia_media_m": round(dm, 1),
                                       "rho_medida": round(float(r_par[m].mean()), 3),
                                       "rho_teorica": round(float(np.exp(-dp[m] / ancho).mean()), 3)}

    meta = {
        "ciudad": a.ciudad,
        "sigma_z_m": sigma,
        "ancho_correlacion_m": ancho,
        "modelo": "gaussiano, media 0, covarianza sigma_z^2 * exp(-d / ancho); "
                  "incrustación circulante (FFT) en grilla regular; valor de la celda de cada esquina",
        "semilla": semilla,
        "n_sim": a.n_sim,
        "paso_grilla_m": a.paso,
        "margen_m": a.margen,
        "grilla_celdas": [ny, nx],
        "crs": "EPSG:9377",
        "csv_esquinas": a.csv.split("/")[-1],
        "csv_esquinas_sha256": sha256(a.csv),
        "supuesto": "todas las esquinas reciben el mismo sigma_z, también las de altura estimada",
        "comprobaciones": {
            "desviacion_estandar_m": round(de_global, 4),
            "autovalores_negativos_recortados": negativos,
            "autovalor_minimo_relativo": minimo_rel,
            "correlacion_esquinas_vecinas": vecinos,
        },
    }
    salida = a.salida or f"alturas_simuladas_{a.ciudad}.npz"
    np.savez_compressed(salida, nodo=nodo, dz=dz, meta=np.array(json.dumps(meta, ensure_ascii=False)))
    print(json.dumps(meta["comprobaciones"], ensure_ascii=False, indent=1))
    print(f"{salida}  sha256 {sha256(salida)}  ({time.time() - t0:.0f} s)")


if __name__ == "__main__":
    main()
