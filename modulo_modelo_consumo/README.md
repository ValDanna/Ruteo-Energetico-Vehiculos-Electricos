# Módulo de modelo de consumo

Energía que sale de la batería (o entra a ella) al recorrer un tramo de la red vial, para los doce vehículos eléctricos del estudio. Autora: Emily Duarte.

## Contenido

- `modelo_consumo/`: versión de Bogotá. Física del tramo (capa 1) en `modelo.py`, `parametros.py`, `vehiculos_flota.py`, `franjas_horarias.py` e `interfaz_grafo.py`; costo de arrancar y frenar (capa 2) en `capa2_paradas/`.
- `validacion_calibracion_sobol/`: código de validación contra homologación (WLTC y NEDC), calibración con eVED, análisis de Sobol y prueba del Model 3 con EPA 2024, con su README para ejecutarlo. No entra en las huellas de D4.
- `modelo_consumo_v2/`: versión de Medellín y sensibilidad de semáforos. Misma capa 1 y capa 2, con `vehiculos_flota.py` de la v2 (solo cambia metadatos de validación, ningún parámetro físico) y la subcarpeta `medellin/` (velocidades por tipo de vía y franja).

## Cómo se usa

Los cuadernos D4 del módulo del grafo (`modulo_grafo`) leen estas carpetas y **comprueban la huella SHA-256 de cada archivo**; si alguno cambió, se detienen. Por eso los archivos no se editan. Para correr D4, copia `modelo_consumo/` y `modelo_consumo_v2/` junto a `constantes_d1.py` (o apunta `RUTA_PROYECTO_TESIS` a la carpeta de trabajo). Las huellas esperadas están en `ARCHIVOS_MODELO_CONSUMO`, `ARCHIVOS_MODELO_CONSUMO_MED` y `ARCHIVOS_EVENTOS_CONSUMO` de `constantes_d1.py`, y en la Tabla A.4 de la tesis.

## De dónde salen los datos

- Fichas técnicas de los fabricantes y homologación (WLTP, NEDC, CLTC); cada parámetro de `vehiculos_flota.py` trae su fuente.
- Coeficientes de rodadura y Cd·A de los dos Tesla: certificados EPA/CARB (Model Y L1Y, docid 54289; Model 3 L13, docid 48706).
- Capa 2: energía cinética positiva por kilómetro (PKE) de viajes reales del conjunto eVED (Ann Arbor); no son datos de Bogotá ni de Medellín.
- Velocidades de Bogotá: Bitcarrier noviembre 2022 (SDM, CC BY 4.0). Velocidades de Medellín: MEData, corredores de 2018-2019 (supuesto de madrugada declarado en el código).
- Red semafórica de Bogotá (Secretaría Distrital de Movilidad, Datos Abiertos Bogotá, CC BY 4.0): `modelo_consumo_v2/capa2_paradas/datos/red_semaforica_vehicular.geojson` es la versión depurada para la sensibilidad de la capa 2 con semáforos y giros. Su huella SHA-256 está en la Tabla A.4 de la tesis.

## Límites

Validado contra consumo homologado y contra viajes casi planos; el término de pendiente no está validado con medición propia. Ver el capítulo 4 de la tesis.

Licencia del código: MIT (ver la del repositorio). Los datos conservan la licencia de su fuente.
