# Ruteo energético de vehículos eléctricos según su masa y la pendiente del terreno en Bogotá y Medellín

Código del trabajo de grado del Programa de Ciencia de Datos, Departamento de Matemáticas, Universidad Externado de Colombia (2026).

El trabajo compara, en Bogotá y Medellín, la ruta de mínima distancia con la ruta de mínimo consumo energético para una flota de doce vehículos eléctricos, y la accesibilidad a las estaciones de carga, además, se usan solo fuentes de datos abiertas.

**Autores:** Jhonny Andrés Calpa Forero, Emily Dayana Duarte Arévalo y Danna Valbuena Plazas
**Tutora:** Diana Angélica Pulido López
**Cotutora:** Yessica Liceth Velásquez Castiblanco

## Qué hay en el repositorio

El trabajo está dividido en módulos. Cada módulo tiene su propia carpeta y su propio README con el detalle de cómo se ejecuta.

| Carpeta | Módulo | Qué produce |
|---|---|---|
| `modulo_terreno_pendiente` | Terreno y pendiente | Pendiente de cada segmento de las dos redes con su error, a partir de los modelos de terreno LiDAR, y error vertical medido con los vértices del IGAC |
| `modulo_modelo_consumo` | Modelo de consumo | Energía que gasta cada uno de los doce vehículos en cada tramo de la red, con su validación contra la homologación y contra eVED, la calibración y el análisis de Sobol |
| `modulo_grafo` | Grafo vial y ruteo | Grafo dirigido de cada ciudad, rutas de mínima distancia y de mínimo consumo, y batería necesaria para llegar a una estación de carga |
| `modulo_inventario_estaciones` | Estaciones de carga | Inventario de estaciones de carga a partir de OpenStreetMap y OpenChargeMap |
| `pagina_web` | Página web | Presentación interactiva de los resultados de las dos ciudades |

## Orden de ejecución

Las etapas se ejecutan en este orden. Cada una comprueba la huella SHA-256 de los archivos que recibe y se detiene si no coinciden.

1. **A2 a B4:** descarga de OpenStreetMap y OpenChargeMap, cruce de las dos fuentes e inventario de estaciones.
2. **D2:** grafo dirigido de Bogotá y de Medellín.
3. **Módulo de terreno y pendiente:** pendiente de cada segmento del grafo.
4. **D3:** unión del grafo con la pendiente.
5. **Módulo de consumo:** energía de cada tramo para los doce vehículos (carpetas `modelo_consumo/` para Bogotá y `modelo_consumo_v2/` para Medellín).
6. **D4:** ruteo y accesibilidad (`D4_grafo_ruteo.ipynb` para Bogotá y `D4_ruteo_medellin.ipynb` para Medellín).
7. **Página web:** `empaquetar_bogota.py` convierte las salidas oficiales de D4 en los archivos que lee `pagina_web/historia/bogota.html`.

## Requisitos

Python. Las librerías y sus versiones están en el archivo `requirements.txt` de cada módulo.

## Archivos oficiales

| Resultado | Archivo | SHA-256 |
|---|---|---|
| Pendiente de Bogotá | `bogota_pendientes_segmentos_mdt2020_v1_1.csv` | `445009d19b07c61d7e0e789c5ab0adf3a56a794dec8640baf54e61c4ea560c4b` |
| Pendiente de Medellín | `medellin_pendientes_segmentos_dtm2021_v3.csv` | `2aaba7230df0845116775e5100d3bc9292f67c4041a33aed1082d28d69f68e5e` |
| Ruteo de Bogotá (corrida oficial) | `bitacora_ejecucion_D4_20261213_043303_cierre_095624.json` | `219395eafb2fdb31fe96d93b51626152d40fc36410402970ee8e9cf803b3feb3` |
| Ruteo de Bogotá (versión oficial) | `D4_version_oficial.json` | `3edf4a8f0654daf94b050b5dfa224a84d4e606ed9c2323ecbadc95cc11df3a48` |
| Ruteo de Medellín (corrida oficial) | `bitacora_ejecucion_D4M_20261213_014522_cierre_024249.json` | `db36a215faede6f8e60e384d599882bc7d77e3869adfe27701d4a31041234cd5` |
| Ruteo de Medellín (versión oficial) | `D4M_version_oficial.json` | `9364dd4d494464a18e5871a8bbd68e033ae95f751e871dc9bbb24fdbb569a07f` |

## Datos y licencias

El código se publica con licencia MIT (archivo `LICENSE`). Esa licencia cubre solo el código, no los datos.

Los datos derivados conservan la licencia de su fuente, por eso los de cada ciudad se entregan por separado:

| Fuente | Licencia |
|---|---|
| MDT 2020 de Bogotá (UAECD) | CC BY-NC-SA 4.0 |
| DTM-LiDAR 2021 de Medellín (Subsecretaría de Catastro) | CC BY-SA 4.0 |
| Malla Vial de Bogotá (IDECA) | CC BY 4.0 |
| Sentido vial de Medellín (Secretaría de Movilidad) | CC BY-SA 4.0 |
| Red de Control Vertical (IGAC) | CC BY 4.0 |
| OpenStreetMap | ODbL 1.0, © colaboradores de OpenStreetMap |
| OpenChargeMap | CC BY 4.0 (los registros que OCM importa de otros proveedores conservan la licencia de su proveedor) |
| Límites municipales (IGAC) | CC BY 4.0 |
| Manzanas catastrales de Bogotá (UAECD, IDECA) | CC BY 4.0 |

La página web muestra datos derivados de las dos ciudades, por eso cita las fuentes y sus licencias en la leyenda del mapa.

### Datos de entrada

Los datos de entrada no se incluyen en el repositorio, por su tamaño y, en algunos casos, porque su licencia no permite redistribuir el original. Cada fuente se descarga de la dirección indicada en el Anexo A del documento, donde también están su versión y su fecha de descarga. Si la fuente cambió desde la descarga original, el programa se detiene y lo avisa.

El MDT 2020 de Bogotá no se puede descargar completo, el servicio solo responde consultas punto por punto. El módulo de terreno y pendiente guarda esas consultas en una caché y tiene una opción para reproducir el archivo de pendientes desde ella, sin volver a consultar el servicio.


