"""
Efecto aislado de la resolucion sobre la pendiente
Que hace:
1. Degrada el mismo DTM-LiDAR 2021 de 1 m a 5, 10 y 30 m. Cada pixel nuevo es
   el promedio de los pixeles de 1 m que cubre (25, 100 o 900), con la grilla
   alineada al origen del raster original. Un pixel nuevo queda sin dato si
   menos de la mitad de sus pixeles de 1 m tiene dato. El DTM se lee por
   franjas, nunca entero.
2. Hace dos grillas mas de 30 m corridas 10 y 20 m en x y en y, para ver si el
   resultado depende de donde caen los bordes de los pixeles.
3. Registra el SHA-256 del DTM original y de cada raster generado.
4. Calcula la pendiente de los mismos tramos con cada raster usando la función
   perfiles_desde_mdt del programa principal, solo cambia el archivo del raster. Primero la corre con el DTM de 1 m y comprueba que da
   la pendiente del archivo oficial.
5. Compara cada resolucion con la de 1 m con las mismas medidas y funciones de
   aux_resolucion_srtm.py que es, RMSE, correlacion, misma clase INVIAS, pendiente
   nula y pendientes extremas, para toda la ciudad (ponderado por clase), por
   clase INVIAS y por longitud. Repite SRTM y Copernicus en la misma tabla,
   marcados como modelos globales.

Muestra: aux_resolucion_srtm.py (4.000 tramos fisicos, 1.000 por clase INVIAS, semilla 42, sin tuneles), leida de aux_resolucion_srtm_muestra.csv con
sus pesos. Las cifras quedan en la misma escala que las de SRTM y Copernicus.

Los rasteres generados se reutilizan en una segunda corrida, para hacerlos de nuevo: aux_resolucion_degradada.py --rehacer
Lee:      el DTM de 1 m, el gpkg y aux_resolucion_srtm_muestra.csv
Escribe:  resolucion_degradada/mdt_*.tif 
          resolucion_degradada_segmentos.csv (un tramo por fila)
          resolucion_degradada_resumen.csv (tabla de diferencias)

Resultado (2,8 min): RMSE frente a 1 m, toda la ciudad ponderado: 5 m 1,17 pp, 10 m 2,18 pp,
30 m 5,89 pp (grillas corridas 10 y 20 m: 6,15 y 6,47). Misma clase INVIAS: 94,2; 88,4 y 73,7 %.
SRTM 6,91 y Copernicus 8,30 pp, iguales a aux_resolucion_srtm.py. Con 1 m la pendiente es igual.
SHA-256: resumen 92443a0a..., segmentos f438be70... 
"""
import hashlib
import logging
import sys
import time

import numpy as np
import pandas as pd

from _comun import C, carpeta_salida, leer_segmentos, sha256_archivo
from aux_resolucion_srtm import CLASES, ETIQ_L, medidas, ponderado

import medellin_pendientes_dtm2021 as P

# (etiqueta, tamano del pixel en m, desfase de la grilla en m)
GRILLAS = [("5 m", 5, 0), ("10 m", 10, 0), ("30 m", 30, 0),
           ("30 m, grilla corrida 10 m", 30, 10), ("30 m, grilla corrida 20 m", 30, 20)]
FRACCION_MINIMA_CON_DATO = 0.5
FILAS_POR_LECTURA = 300          # filas de 1 m que se leen cada vez (multiplo de 5, 10 y 30)
NODATA_SALIDA = -9999.0
PIXELES_DE_PRUEBA = 5
SEMILLA = 42


def nombre_raster(tam, desfase):
    return f"mdt_{tam}m.tif" if desfase == 0 else f"mdt_{tam}m_desfase{desfase}m.tif"


def leer_franja(src, fila0, fila1, ancho_px):
    """Filas [fila0, fila1) del DTM como float32 con NaN donde no hay dato. Las filas
    fuera del raster salen como NaN; las columnas se rellenan hasta ancho_px."""
    from rasterio.windows import Window
    salida = np.full((fila1 - fila0, ancho_px), np.nan, dtype=np.float32)
    a, b = max(fila0, 0), min(fila1, src.height)
    if a < b:
        z = src.read(1, window=Window(0, a, src.width, b - a)).astype(np.float32)
        if src.nodata is not None:
            z[z == src.nodata] = np.nan
        salida[a - fila0:b - fila0, :src.width] = z
    return salida


def promediar_bloques(z, f):
    """Promedio de bloques f x f; NaN si menos de la fraccion minima tiene dato."""
    filas, cols = z.shape[0] // f, z.shape[1] // f
    b = z.reshape(filas, f, cols, f)
    validos = np.sum(~np.isnan(b), axis=(1, 3))
    suma = np.nansum(b, axis=(1, 3), dtype=np.float64)
    with np.errstate(invalid="ignore", divide="ignore"):
        media = suma / validos
    media[validos < FRACCION_MINIMA_CON_DATO * f * f] = np.nan
    return media.astype(np.float32)


def degradar(src, tam_m, desfase_m, ruta):
    """Escribe el raster de tam_m metros. La grilla empieza en el origen del DTM
    corrido desfase_m metros, los bordes se completan con NaN."""
    import rasterio
    from affine import Affine

    res = abs(src.transform.a)
    f = int(round(tam_m / res))
    corrimiento = int(round(desfase_m / res))
    if abs(f * res - tam_m) > 1e-6 or abs(corrimiento * res - desfase_m) > 1e-6:
        raise SystemExit(f"El pixel del DTM ({res} m) no divide {tam_m} m o {desfase_m} m")
    relleno = (f - corrimiento) % f        # pixeles de 1 m que se agregan arriba y a la izquierda
    ancho_out = int(np.ceil((src.width + relleno) / f))
    alto_out = int(np.ceil((src.height + relleno) / f))
    transform = src.transform * Affine.translation(-relleno, -relleno) * Affine.scale(f, f)
    perfil = {"driver": "GTiff", "dtype": "float32", "count": 1, "width": ancho_out, "height": alto_out,
              "transform": transform, "nodata": NODATA_SALIDA, "compress": "deflate", "tiled": True,
              "blockxsize": 256, "blockysize": 256, "crs": src.crs}
    tmp = ruta.with_name(ruta.name + ".part")
    try:
        dst = rasterio.open(tmp, "w", **perfil)
    except Exception:
        perfil["crs"] = None     # el CRS del DTM es un LOCAL_CS; el programa principal no lo usa
        dst = rasterio.open(tmp, "w", **perfil)
    filas_out = max(1, FILAS_POR_LECTURA // f)
    from rasterio.windows import Window
    with dst:
        for r0 in range(0, alto_out, filas_out):
            n = min(filas_out, alto_out - r0)
            fila0 = r0 * f - relleno
            z = leer_franja(src, fila0, fila0 + n * f, ancho_out * f - relleno)
            z = np.concatenate([np.full((z.shape[0], relleno), np.nan, np.float32), z], axis=1)
            media = promediar_bloques(z, f)
            dst.write(np.where(np.isnan(media), NODATA_SALIDA, media).astype(np.float32), 1,
                      window=Window(0, r0, ancho_out, n))
    tmp.replace(ruta)
    return f, relleno


def comprobar_promedio(src, ruta, f, relleno):
    """Toma pixeles al azar del raster nuevo y comprueba que son el promedio de
    sus pixeles de 1 m. Devuelve la diferencia maxima."""
    import rasterio
    rng = np.random.default_rng(SEMILLA)
    peor = 0.0
    with rasterio.open(ruta) as r:
        intentos = 0
        hechos = 0
        while hechos < PIXELES_DE_PRUEBA and intentos < 1000:
            intentos += 1
            fi, co = int(rng.integers(1, r.height - 1)), int(rng.integers(1, r.width - 1))
            v = r.read(1, window=((fi, fi + 1), (co, co + 1)))[0, 0]
            if v == NODATA_SALIDA:
                continue
            fila0, col0 = fi * f - relleno, co * f - relleno
            bloque = leer_franja(src, fila0, fila0 + f, src.width + f)[:, max(col0, 0):col0 + f]
            if col0 < 0:
                bloque = np.concatenate([np.full((f, -col0), np.nan, np.float32), bloque], axis=1)
            esperado = float(np.nanmean(bloque.astype(np.float64)))
            peor = max(peor, abs(float(v) - esperado))
            hechos += 1
    return peor, hechos


def perfiles_con(gdf, ruta, sha):
    """Corre la funcion del programa principal cambiando solo el raster."""
    original = (C.ARCHIVO_MDT, C.SHA256_MDT)
    C.ARCHIVO_MDT, C.SHA256_MDT = ruta, sha
    try:
        perfiles, _ = P.perfiles_desde_mdt(gdf)
    except P.ErrorDeEtapa as exc:
        raise SystemExit(f"El programa principal se detuvo con {ruta.name}: {exc}")
    finally:
        C.ARCHIVO_MDT, C.SHA256_MDT = original
    return perfiles.set_index("segmento_id")


def main():
    import rasterio

    rehacer = "--rehacer" in sys.argv
    P.log.setLevel(logging.INFO)
    if not P.log.handlers:
        P.log.addHandler(logging.StreamHandler(sys.stdout))
    inicio = time.time()
    salida = carpeta_salida()
    carpeta_rasteres = salida / "resolucion_degradada"
    carpeta_rasteres.mkdir(parents=True, exist_ok=True)

    ruta_muestra = salida / "aux_resolucion_srtm_muestra.csv"
    if not ruta_muestra.exists():
        raise SystemExit(f"No esta {ruta_muestra}. Corra antes auxiliares/aux_resolucion_srtm.py.")
    m = pd.read_csv(ruta_muestra, encoding="utf-8-sig", float_precision="round_trip")
    print(f"Muestra de aux_resolucion_srtm.py: {len(m):,} tramos")
    print(m.groupby("clasificacion_invias")["segmento_id"].size().reindex(CLASES).to_string())

    # 1. DTM original
    if not C.ARCHIVO_MDT.exists():
        raise SystemExit(f"No esta el DTM en {C.ARCHIVO_MDT}. Ver LEEME.txt, paso 3.")
    print("\nCalculando el SHA-256 del DTM de 1 m...")
    sha_1m = sha256_archivo(C.ARCHIVO_MDT)
    if sha_1m != C.SHA256_MDT:
        raise SystemExit(f"El DTM no es el registrado: {sha_1m} (esperado {C.SHA256_MDT})")
    print(f"  {sha_1m} (coincide con el registrado)")

    # 2. Rasteres degradados
    rasteres = [("1 m", C.ARCHIVO_MDT, sha_1m, 1, 0)]
    with rasterio.open(C.ARCHIVO_MDT) as src:
        print(f"  DTM {src.width:,} x {src.height:,} pixeles de {src.res[0]} m")
        for etiqueta, tam, desfase in GRILLAS:
            ruta = carpeta_rasteres / nombre_raster(tam, desfase)
            f = int(round(tam / abs(src.transform.a)))
            relleno = (f - int(round(desfase / abs(src.transform.a)))) % f
            if rehacer or not ruta.exists():
                t0 = time.time()
                print(f"\nGenerando {ruta.name} ({etiqueta})...")
                f, relleno = degradar(src, tam, desfase, ruta)
                print(f"  listo en {time.time() - t0:.0f} s")
            else:
                print(f"\n{ruta.name} ya existe: se reutiliza (use --rehacer para generarlo de nuevo)")
            peor, n = comprobar_promedio(src, ruta, f, relleno)
            print(f"  comprobacion: {n} pixeles al azar, diferencia maxima con el promedio de sus pixeles de 1 m: {peor:.1e} m")
            sha = sha256_archivo(ruta)
            print(f"  SHA-256: {sha}")
            rasteres.append((etiqueta, ruta, sha, tam, desfase))

    # 3. Pendiente de los mismos tramos con cada raster
    g = leer_segmentos()
    g = g[g["segmento_id"].isin(set(m["segmento_id"]))].copy()
    g = g.set_index("segmento_id").loc[m["segmento_id"]].reset_index()
    resultados = {}
    for etiqueta, ruta, sha, _, _ in rasteres:
        print(f"\nPendientes con {etiqueta}")
        resultados[etiqueta] = perfiles_con(g, ruta, sha)

    uno = resultados["1 m"].loc[m["segmento_id"]]
    dif = (uno["pendiente_neta_pct"].to_numpy() - m["pendiente_neta_pct"].to_numpy())
    dif_max = float(np.nanmax(np.abs(dif)))
    print(f"\nCon 1 m, diferencia maxima frente a la pendiente del archivo oficial: {dif_max:.1e} pp")
    if not dif_max < 1e-9:
        print("  [AVISO] la pendiente de 1 m no coincide con la oficial: revise el programa principal y la muestra")

    # 4. Tabla por tramo: la referencia es la pendiente recalculada con 1 m
    d = m[["segmento_id", "nombre", "longitud_m", "clasificacion_invias", "peso", "banda_longitud",
           "pendiente_srtm_pct", "pendiente_cop30_pct", "z_srtm_ini", "z_srtm_fin", "z_cop30_ini", "z_cop30_fin"]].copy()
    d["pendiente_neta_pct"] = uno["pendiente_neta_pct"].to_numpy()
    d["z_inicio_m"], d["z_fin_m"] = uno["z_inicio_m"].to_numpy(), uno["z_fin_m"].to_numpy()
    d["pendiente_acumulada_pct"] = uno["pendiente_acumulada_pct"].to_numpy()
    claves = {}
    for etiqueta, _, _, tam, desfase in rasteres[1:]:
        k = f"{tam}m" if desfase == 0 else f"{tam}m_desfase{desfase}"
        claves[etiqueta] = k
        r = resultados[etiqueta].loc[m["segmento_id"]]
        d[f"z_ini_{k}"], d[f"z_fin_{k}"] = r["z_inicio_m"].to_numpy(), r["z_fin_m"].to_numpy()
        d[f"pendiente_{k}_pct"] = r["pendiente_neta_pct"].to_numpy()
        d[f"acumulada_{k}_pct"] = r["pendiente_acumulada_pct"].to_numpy()

    # 5. Resumen con las medidas de aux_resolucion_srtm.py, sobre los tramos con dato en 1 m
    sin_1m = int(d["pendiente_neta_pct"].isna().sum())
    if sin_1m:
        print(f"  [AVISO] {sin_1m} tramos sin dato con 1 m quedan fuera de la comparacion")
    d_ok = d[d["pendiente_neta_pct"].notna()]
    shas = {e: s for e, _, s, _, _ in rasteres}
    fuentes = [(e, f"pendiente_{k}_pct", f"z_ini_{k}", f"z_fin_{k}", "misma fuente degradada") for e, k in claves.items()]
    fuentes += [("SRTM 30 m", "pendiente_srtm_pct", "z_srtm_ini", "z_srtm_fin", "modelo global"),
                ("Copernicus GLO-30", "pendiente_cop30_pct", "z_cop30_ini", "z_cop30_fin", "modelo global")]
    filas = []
    for fuente, col, zi, zf, tipo in fuentes:
        dz = pd.concat([d_ok[zi] - d_ok["z_inicio_m"], d_ok[zf] - d_ok["z_fin_m"]])
        wz = pd.concat([d_ok["peso"], d_ok["peso"]])
        ok = dz.notna()
        base = {"fuente": fuente, "tipo": tipo, "sha256_raster": shas.get(fuente, "")}
        filas.append({**base, "grupo": "toda la ciudad (ponderado)",
                      "dif_elevacion_media_m": ponderado(dz[ok].to_numpy(), wz[ok].to_numpy()),
                      "dif_elevacion_rmse_m": np.sqrt(ponderado(dz[ok].to_numpy() ** 2, wz[ok].to_numpy())),
                      "sin_dato": int(d_ok[col].isna().sum()), **medidas(d_ok, col, "peso")})
        for clase in CLASES:
            filas.append({**base, "grupo": f"clase {clase}", **medidas(d_ok[d_ok["clasificacion_invias"] == clase], col)})
        for banda in ETIQ_L:
            filas.append({**base, "grupo": f"longitud {banda} (ponderado)",
                          **medidas(d_ok[d_ok["banda_longitud"] == banda], col, "peso")})
    resumen = pd.DataFrame(filas)
    referencia = {"fuente": "1 m (referencia)", "tipo": "DTM-LiDAR 2021", "sha256_raster": sha_1m,
                  "grupo": "toda la ciudad (ponderado)",
                  "tramos": len(d_ok),
                  "extremas_pct": 100 * ponderado((d_ok["pendiente_neta_pct"].abs() > C.UMBRAL_PENDIENTE_EXTREMA_PCT).astype(float).to_numpy(), d_ok["peso"].to_numpy()),
                  "nula_exacta_pct": 100 * ponderado((d_ok["pendiente_neta_pct"] == 0).astype(float).to_numpy(), d_ok["peso"].to_numpy())}
    resumen = pd.concat([pd.DataFrame([referencia]), resumen], ignore_index=True)

    rutas = [salida / "resolucion_degradada_segmentos.csv", salida / "resolucion_degradada_resumen.csv"]
    for tabla, ruta in zip([d, resumen], rutas):
        contenido = tabla.to_csv(index=False, lineterminator="\n").encode("utf-8-sig")
        ruta.write_bytes(contenido)
        print(f"\nEscrito {ruta.name}  SHA-256 {hashlib.sha256(contenido).hexdigest()}")

    pd.set_option("display.width", 220)
    pd.set_option("display.max_columns", 20)
    cols = ["fuente", "grupo", "tramos", "rmse_pp", "correlacion", "misma_clase_pct", "nula_exacta_pct", "extremas_pct"]
    print("\nToda la ciudad (ponderado)")
    print(resumen[resumen["grupo"] == "toda la ciudad (ponderado)"][cols + ["sin_dato"]].round(2).to_string(index=False))
    print("\nPor clase INVIAS")
    print(resumen[resumen["grupo"].str.startswith("clase")][cols].round(2).to_string(index=False))
    print(f"\nTiempo total: {(time.time() - inicio) / 60:.1f} min")


if __name__ == "__main__":
    main()
