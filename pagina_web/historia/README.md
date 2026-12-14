# Página web

Autor: Jhonny Andrés Calpa Forero

Presentación interactiva de los resultados de Bogotá y Medellín. La página es `historia/bogota.html`: explica el método por fases, muestra las cifras principales y tiene un mapa de las dos ciudades donde se puede planear un viaje con cualquiera de los doce carros.

La página no calcula resultados nuevos. Lee los archivos que `empaquetar_bogota.py` arma a partir de las salidas oficiales de D4, y al abrirse vuelve a resolver en el navegador una muestra de viajes que D4 ya había resuelto para comprobar que dan lo mismo.

## Cómo se arma

1. Correr D4 de Bogotá y de Medellín (ver `modulo_grafo`).
2. En `historia/empaquetar_bogota.py`, poner en `RAIZ` la carpeta de trabajo del grafo.
3. Desde la carpeta `historia`: `python empaquetar_bogota.py`. Escribe `datos_bogota/` y `datos_medellin/` junto a la página.
4. Servir la carpeta `historia` (por ejemplo `python -m http.server`) y abrir `bogota.html`. Abierta como archivo suelto, el navegador no deja leer los datos.

## Datos y licencias

Los archivos de `datos_bogota/` y `datos_medellin/` no están en el repositorio. Son datos derivados y conservan la licencia de su fuente: lo de Bogotá, CC BY-NC-SA 4.0 por el MDT 2020; lo de Medellín, CC BY-SA 4.0. La leyenda del mapa cita todas las fuentes. MapLibre GL JS se incluye con su licencia BSD-3-Clause.
