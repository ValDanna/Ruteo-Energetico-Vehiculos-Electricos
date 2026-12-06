"""
franjas_medellin.py — Velocidad estandar para MEDELLIN por tipo de via y franja horaria (archivo NUEVO).

Equivalente de franjas_horarias.py (Bogota), que NO se toca ni se importa. Misma idea: la velocidad es una
constante determinista por (tipo de via, franja), y el modelo de consumo la recibe como v_kmh.

Fuente de los datos medidos: MEData / datos.gov.co, "Velocidad y tiempo de viaje GT" (id 7t5n-3b3w), Alcaldia
de Medellin - Observatorio de Movilidad (SIMM; Google Traffic), CC BY-SA 4.0. Dias habiles 2018-2019
(2020 se descarta por pandemia). 14 corredores principales; horas 6-20.
  - SUPUESTO 1 (sin fuente propia): madrugada = valle_dia x 1,72 (razon madrugada/valle_dia de Bogota,
    Bitcarrier nov-2022), con tope en el percentil 95 medido por tipo de via. Rango de sensibilidad 1,26-2,20.
  - SUPUESTO 2: calles que no son corredores principales usan la velocidad de las vias interrumpidas.
  - valle_noche (20-23 h) solo tiene medida la hora 20.
Tabla completa y origen de cada numero: velocidad_medellin_por_tipo_via_franjas_modelo.csv
"""
import os
from dataclasses import dataclass
import pandas as pd

_DIR = os.path.dirname(os.path.abspath(__file__))


@dataclass(frozen=True)
class Franja:
    nombre: str
    hora_inicio: float
    hora_fin: float


# Mismos limites que Bogota (franjas_horarias.py). Cada hora medida (6..20, etiqueta = inicio de hora) se asigno a la
# franja que contiene ese instante: 6-7 pico_manana, 8-15 valle_dia, 16-19 pico_tarde, 20 valle_noche.
FRANJAS = [
    Franja("pico_manana", 6.0, 8.5),
    Franja("valle_dia", 8.5, 16.0),
    Franja("pico_tarde", 16.0, 20.0),
    Franja("valle_noche", 20.0, 23.0),
    Franja("madrugada", 23.0, 6.0),
]

TIPOS_VIA = ("continuo", "interrumpido")

# Clasificacion del grafo (columna `highway`, igual que Bogota) -> tipo de via del modelo de Medellin.
# PROVISIONAL: los datos solo permiten distinguir continuo/interrumpido por CORREDOR; hasta tener el nombre del
# corredor o una marca `via_continua` en el grafo de Medellin, todo se trata como interrumpido (conservador).
MAPEO_CLASE = {"arterial": "interrumpido", "intermedia": "interrumpido", "local": "interrumpido",
               "rural": "interrumpido", "sin_definir": "interrumpido"}

# Sensibilidad: multiplicador de la velocidad en calles locales (1.0 = igual que interrumpidas). SUPUESTO.
FACTOR_LOCAL = 1.0

_T = pd.read_csv(os.path.join(_DIR, "velocidad_medellin_por_tipo_via_franjas_modelo.csv"))
_T["tipo_via"] = _T.tipo_via.str.lower()
VELOCIDAD_POR_TIPO_Y_FRANJA = {t: dict(zip(g.franja, g.velocidad_kmh)) for t, g in _T.groupby("tipo_via")}
_RANGO_MADRUGADA = {t: (float(g[g.franja == "madrugada"].minimo_kmh.iloc[0]),
                        float(g[g.franja == "madrugada"].maximo_kmh.iloc[0])) for t, g in _T.groupby("tipo_via")}


def franja_de(hora: float) -> str:
    hora = hora % 24.0
    for f in FRANJAS:
        if f.hora_inicio <= f.hora_fin:
            if f.hora_inicio <= hora < f.hora_fin:
                return f.nombre
        elif hora >= f.hora_inicio or hora < f.hora_fin:
            return f.nombre
    raise ValueError(f"Hora fuera de rango: {hora}")


def tipo_via_de(clase_o_tipo: str) -> str:
    """Acepta 'continuo'/'interrumpido' o una clase del grafo (arterial, intermedia, local, rural, sin_definir)."""
    c = str(clase_o_tipo).strip().lower()
    if c in TIPOS_VIA:
        return c
    if c in MAPEO_CLASE:
        return MAPEO_CLASE[c]
    raise KeyError(f"Tipo/clase de via desconocido: {clase_o_tipo!r}")


def velocidad_kmh(tipo_via: str, hora: float, madrugada: str = "central") -> float:
    """Velocidad estandar (km/h) para un tipo de via a una hora (0-24).
    madrugada: 'central' (razon 1,72 de Bogota) | 'baja' (1,26) | 'alta' (2,20): solo afecta la franja madrugada."""
    t = tipo_via_de(tipo_via)
    f = franja_de(hora)
    v = VELOCIDAD_POR_TIPO_Y_FRANJA[t][f]
    if f == "madrugada" and madrugada in ("baja", "alta"):
        v = _RANGO_MADRUGADA[t][0 if madrugada == "baja" else 1]
    if str(tipo_via).strip().lower() == "local":
        v *= FACTOR_LOCAL
    return float(v)
