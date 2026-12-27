# Validación, calibración y análisis de Sobol del modelo de consumo

Código que produce los resultados de las secciones 4.1.4 y 4.2.3 de la tesis (Objetivo 2; H5 a H7). Estos archivos **no** entran en las huellas SHA-256 de D4: el ruteo solo lee `../modelo_consumo/` y `../modelo_consumo_v2/`.

## Cómo ejecutarlo

Los scripts importan `modelo.py`, `parametros.py` y `vehiculos_flota.py` de la carpeta `../modelo_consumo/` (los mismos archivos que verifica D4). Desde esta carpeta:

```
pip install numpy scipy pandas matplotlib SALib
export PYTHONPATH=../modelo_consumo        # Windows: set PYTHONPATH=..\modelo_consumo
python run_todo.py
```

Cada script escribe sus tablas en `resultados/` y `run_todo.py` crea además `figuras/`. Probado con Python 3: `run_todo.py` tarda unos 10 s.

## Qué produce cada archivo

| Archivo | Qué hace | Dónde se usa en la tesis |
|---|---|---|
| `validacion_flota_homogenea.py` | Valida contra el WLTC clase 3b, con la regla única de la meta (criterio A), los nueve vehículos con ciclo WLTP; el Yuan Up, el iCAR 03 (NEDC) y el Seagull (CLTC) salen aquí como no comparables y los dos primeros se tratan en `validacion_nedc.py` | Tabla 4.11 (vehículos con ciclo WLTP) |
| `validacion_nedc.py` | Simula el ciclo NEDC para el BYD Yuan Up y el Chery iCAR 03 | Tabla 4.11 (filas con ciclo NEDC) |
| `validacion_flota.py`, `diagnostico_flota_wltp.py` | Versiones previas de la validación de la flota y su diagnóstico | Respaldo del proceso |
| `validacion.py`, `ciclos.py` | Validación del BYD Dolphin por fase del WLTC y reconstrucción de los ciclos (`datos/wltc_class3b.csv`) | Tabla 4.11 y Figura 4.1 |
| `calibracion.py` | Calibración con eVED de cuatro parámetros (Cd·A, Crr0, eficiencia de tracción y de regeneración): 678 viajes, RMSE de 6,16 kWh/100 km, dos parámetros en el borde. No se adoptó | 4.1.4 |
| `sensibilidad.py` | Índices de Sobol (N = 512, 100 remuestreos) en tres escenarios: urbano plano, subida de 6 % (desnivel neto +470 m) y perfil que sube y baja (partido por distancia, desnivel neto cero) | Tabla 4.12 |
| `diagnostico_model3_epa2024.py` | Model 3 con los coeficientes EPA del año modelo 2024 (+26,1 % pasa a +1,9 %); es una prueba, no cambia el modelo | 4.1.4, 4.1.7 y 5.1.2 |
| `run_todo.py` | Corre calibración, sensibilidad y figuras | |
| `modelo_consumo.ipynb` | Cuaderno con todos los pasos y sus salidas | |
| `resultados/` | Salidas ya calculadas (CSV) | |

## Datos que no están aquí

- `base_filtrada_recorridos.csv` (111 MB, filtrado del eVED, licencia Apache-2.0): lo necesita `calibracion.py` para recalibrar. Se regenera desde el eVED (Zhang et al., 2025; https://bitbucket.org/datarepo/eved-dataset). Sin ese archivo, los resultados de la calibración están en `resultados/calibracion_*.csv`.
- Coeficientes EPA del año modelo 2024 (archivo `24-testcar-2025-05.xlsx`, https://www.epa.gov/compliance-and-fuel-economy-data): los valores usados están escritos en el docstring de `diagnostico_model3_epa2024.py`. El archivo no indica la carrocería; se asume que el Model 3 RWD del año modelo 2024 es el rediseño actual.

## Diferencias esperadas al repetir

Los índices de Sobol pueden diferir hasta en 0,01 respecto de `resultados/` según la versión de SALib y de NumPy; la calibración, en menos de 1e-8.
