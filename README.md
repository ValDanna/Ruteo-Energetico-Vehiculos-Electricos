# Ruteo energético de vehículos eléctricos según su masa y la pendiente del terreno en Bogotá y Medellín

Código del trabajo de grado del Programa de Ciencia de Datos, Departamento de Matemáticas, Universidad Externado de Colombia (2026).

El trabajo compara, en Bogotá y Medellín, la ruta de mínima distancia con la ruta de mínimo consumo energético para una flota de doce vehículos eléctricos, y la accesibilidad a las estaciones de carga, además, se usan solo fuentes de datos abiertas.

**Autores:** Jhonny Andrés Calpa Forero, Emily Dayana Duarte Arévalo y Danna Valbuena Plazas
**Tutora:** Diana Angélica Pulido López
**Cotutora:** Yessica Liceth Velásquez Castiblanco

## Qué hay en el repositorio

El trabajo está dividido. Cada uno tiene su propia carpeta y su propio README con el detalle de cómo se ejecuta.

| Carpeta | Módulo | Qué produce |
|---|---|---|
| `modulo_terreno_pendiente` | Terreno y pendiente | Pendiente de cada segmento de las dos redes con su error, a partir de los modelos de terreno LiDAR, y error vertical medido con los vértices del IGAC |
| `modulo_grafo` | Grafo vial y ruteo | Grafo dirigido de cada ciudad, rutas de mínima distancia y de mínimo consumo|
| `modulo_inventario_estaciones` | Estaciones de carga | Inventario de estaciones de carga, y accesibilidad |

## Orden de ejecución

Las etapas se ejecutan en este orden. Cada una comprueba la huella SHA-256 de los archivos que recibe y se detiene si no coinciden.

1. **A2 a B4:** descarga de OpenStreetMap y OpenChargeMap, cruce de las dos fuentes e inventario de estaciones.
2. **D2:** grafo dirigido de Bogotá y de Medellín.
3. **Módulo de terreno y pendiente:** pendiente de cada segmento del grafo.
4. **D3:** unión del grafo con la pendiente.
5. **D4:** ruteo y accesibilidad (`D4_grafo_ruteo.ipynb` para Bogotá y `D4_ruteo_medellin.ipynb` para Medellín).

## Requisitos

Python. Las librerías y sus versiones están en el archivo `requirements.txt` de cada módulo.

## Archivos oficiales

| Resultado | Archivo | SHA-256 (inicio) |
|---|---|---|
| Pendiente de Bogotá | `bogota_pendientes_segmentos_mdt2020_v1_1.csv` | `445009d19b07…` |
| Pendiente de Medellín | `medellin_pendientes_segmentos_dtm2021_v3.csv` | `2aaba7230df0…` |
| Ruteo de Bogotá | `bitacora_ejecucion_D4_20261119_130812_cierre_192643.json` | `043c671e0d3f…` |
| Ruteo de Medellín | `bitacora_ejecucion_D4M_20261120_092658_cierre_102743.json` | `59bfabe40322…` |

## Datos y licencias

El código se publica con licencia MIT license . Esa licencia cubre solo el código, no los datos.

Los datos derivados conservan la licencia de su fuente, por eso los de cada ciudad se entregan por separado:

| Fuente | Licencia |
|---|---|
| MDT 2020 de Bogotá (UAECD) | CC BY-NC-SA 4.0 |
| DTM-LiDAR 2021 de Medellín (Subsecretaría de Catastro) | CC BY-SA 4.0 |
| Malla Vial de Bogotá (IDECA) | CC BY 4.0 |
| Sentido vial de Medellín (Secretaría de Movilidad) | CC BY-SA 4.0 |
| Red de Control Vertical (IGAC) | CC BY 4.0 |
| OpenStreetMap | ODbL 1.0, © colaboradores de OpenStreetMap |
| OpenChargeMap | |

### Datos de entrada

Los datos de entrada no se incluyen en el repositorio, por su tamaño y, en algunos casos, porque su licencia no permite redistribuir el original. Cada fuente se descarga de la dirección indicada en el Anexo A del documento, donde también están su versión y su fecha de descarga, si la fuente cambió desde la descarga original, el programa se detiene y lo avisa.

El MDT 2020 de Bogotá no se puede descargar completo, el servicio solo responde consultas punto por punto. El módulo de terreno y pendiente guarda esas consultas en una caché y tiene una opción para reproducir el archivo de pendientes desde ella, sin volver a consultar el servicio.


