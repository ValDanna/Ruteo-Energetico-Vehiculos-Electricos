"""
parametros.py — Parámetros del vehículo y del ambiente, cada uno con su fuente.

Regla de la tesis: ningún número entra al modelo sin una entrada en `fuentes`.
Los parámetros que NO publica el fabricante se marcan con origen='estimado' o
'literatura' y son justamente los que se calibran (calibracion.py) y los que se
someten al análisis de sensibilidad (sensibilidad.py).
"""

from dataclasses import dataclass, field, asdict
from typing import Dict

G = 9.80665  # m/s^2, gravedad estándar
R_AIRE = 287.058  # J/(kg·K), constante del aire seco


@dataclass
class Fuente:
    valor: float
    unidad: str
    origen: str  # 'fabricante' | 'homologacion' | 'literatura' | 'estimado' | 'calibrado'
    referencia: str
    nota: str = ""


@dataclass
class ParametrosVehiculo:
    nombre: str

    # --- masa ---
    m_vacio: float          # kg, masa en vacío (kerb weight)
    m_ensayo: float         # kg, masa de ensayo WLTP (mro + 25 kg conductor + 15% carga útil)
    eps_rot: float          # -, factor de masa rotativa equivalente (ruedas, motor, ejes)

    # --- aerodinámica ---
    cd: float               # -, coeficiente de arrastre
    area_frontal: float     # m^2

    # --- rodadura: Crr(v) = crr0 + crr1 * v[m/s] ---
    crr0: float
    crr1: float             # s/m

    # --- cadena de tracción ---
    eta_traccion: float     # -, batería -> rueda (inversor x motor x reductor)
    eta_regen: float        # -, rueda -> batería en frenado regenerativo
    frac_regen: float       # -, fracción del frenado que el sistema envía al motor
    p_regen_max: float      # W, tope de potencia regenerativa
    v_min_regen: float      # m/s, por debajo de esto no hay regeneración (frena en fricción)

    # --- consumos auxiliares ---
    p_aux: float            # W, cargas constantes (electrónica, luces, bomba)

    # --- referencia de homologación (objetivo de la validación) ---
    bateria_util: float     # kWh
    consumo_wltp: float     # kWh/100km (lado batería, sin pérdidas de carga)
    autonomia_wltp: float   # km

    fuentes: Dict[str, Fuente] = field(default_factory=dict)

    @property
    def m_efectiva(self) -> float:
        """Masa equivalente que incluye la inercia rotativa."""
        return self.m_ensayo * (1.0 + self.eps_rot)

    def crr(self, v_ms):
        """Coeficiente de rodadura dependiente de la velocidad."""
        return self.crr0 + self.crr1 * v_ms

    def resumen(self) -> str:
        líneas = [f"Vehículo: {self.nombre}", "-" * 78]
        for k, f in self.fuentes.items():
            líneas.append(
                f"{k:<16} {f.valor:>10.5g} {f.unidad:<8} [{f.origen:<13}] {f.referencia}"
                + (f"\n{'':<16} nota: {f.nota}" if f.nota else "")
            )
        return "\n".join(líneas)

    def como_dict(self):
        d = asdict(self)
        d.pop("fuentes")
        return d


# ---------------------------------------------------------------------------
# BYD Dolphin 44.9 kWh (variante "Active"/Essential) — hatchback compacto,
# vendido en Colombia y ya anclado en el dataset de la tesis.
# ---------------------------------------------------------------------------

def byd_dolphin_449() -> ParametrosVehiculo:
    ancho, alto = 1.770, 1.570  # m (fabricante)
    factor_area = 0.83          # fracción de la caja envolvente ocupada por el frontal
    area = factor_area * ancho * alto

    p = ParametrosVehiculo(
        nombre="BYD Dolphin 44.9 kWh (Active / Essential)",
        m_vacio=1506.0,
        m_ensayo=1506.0 + 25.0 + 0.15 * (1700.0 - 1506.0 - 25.0),  # ≈ 1556 kg
        eps_rot=0.035,
        cd=0.301,
        area_frontal=area,
        crr0=0.0090,
        crr1=0.0,
        eta_traccion=0.88,
        eta_regen=0.70,
        frac_regen=0.85,
        p_regen_max=45_000.0,
        v_min_regen=5.0 / 3.6,
        p_aux=300.0,
        bateria_util=44.9,
        consumo_wltp=13.2,
        autonomia_wltp=340.0,
    )

    p.fuentes = {
        "m_vacio": Fuente(
            1506.0, "kg", "fabricante",
            "BYD Auto, ficha técnica DOLPHIN Essential (bydautomotive.com.au/dolphin)",
            "Coincide con el dato europeo de 3320 lb en vacío (arenaev.com)."),
        "m_ensayo": Fuente(
            p.m_ensayo, "kg", "homologacion",
            "UNECE GTR No.15 (WLTP), masa de ensayo = mro + 25 kg + 15% de la carga útil",
            "Carga útil = PBV 1700 kg − mro 1506 kg (evspecs.org)."),
        "eps_rot": Fuente(
            0.035, "-", "literatura",
            "Ehsani et al., 'Modern Electric, Hybrid Electric and Fuel Cell Vehicles'",
            "Rango típico 0.03–0.05 en vehículos ligeros de una sola marcha. PARÁMETRO A CALIBRAR."),
        "cd": Fuente(
            0.301, "-", "fabricante",
            "evspecs.org / arenaev.com, Cd = 0.301 para todas las variantes del Dolphin",
            "Descartado el valor 0.22 que circula en blogs: no aparece en fuentes primarias."),
        "area_frontal": Fuente(
            area, "m^2", "estimado",
            f"A = {factor_area} × ancho({ancho} m) × alto({alto} m), dimensiones del fabricante",
            "BYD no publica área frontal. El factor 0.79–0.85 es el rango usual en hatchbacks. "
            "PARÁMETRO A CALIBRAR: solo importa el producto Cd·A."),
        "crr0": Fuente(
            0.0090, "-", "literatura",
            "Neumáticos de baja resistencia 195/60 R16 sobre pavimento asfáltico en buen estado",
            "Rango 0.007–0.013 según estado del pavimento. PARÁMETRO A CALIBRAR "
            "(y sensible al mal estado de la malla vial en Bogotá)."),
        "crr1": Fuente(
            0.0, "s/m", "estimado",
            "Término de dependencia con la velocidad, desactivado por defecto",
            "Se activa solo si la calibración con eVED lo justifica."),
        "eta_traccion": Fuente(
            0.88, "-", "literatura",
            "Eficiencia media batería→rueda de tren motriz PMSM + inversor + reductor",
            "0.85–0.92 en ciclo urbano. PARÁMETRO A CALIBRAR."),
        "eta_regen": Fuente(
            0.70, "-", "literatura",
            "Eficiencia rueda→batería en regeneración (motor + inversor + aceptación de la batería)",
            "LFP acepta menos corriente de carga que NMC. PARÁMETRO A CALIBRAR (crítico en descensos)."),
        "frac_regen": Fuente(
            0.85, "-", "estimado",
            "Reparto entre freno regenerativo y freno de fricción en desaceleraciones suaves",
            "PARÁMETRO A CALIBRAR."),
        "p_regen_max": Fuente(
            45_000.0, "W", "estimado",
            "Tope de regeneración ≈ 65% de la potencia pico del motor (70 kW, fabricante)",
            "Define cuánta energía se pierde en bajadas largas y empinadas."),
        "p_aux": Fuente(
            300.0, "W", "literatura",
            "Cargas auxiliares constantes sin clima (electrónica, luces, bombas)",
            "Bogotá (~14 °C) y Medellín (~22 °C) casi no requieren A/C ni calefacción, "
            "por eso se modela como constante y no como carga térmica."),
        "consumo_wltp": Fuente(
            13.2, "kWh/100km", "homologacion",
            "evkx.net / evspecs.org, consumo WLTP combinado (lado batería, sin pérdidas de carga)",
            "Objetivo de la validación del paso 3. La cifra con pérdidas de carga es 15.2."),
        "autonomia_wltp": Fuente(
            340.0, "km", "homologacion",
            "evkx.net, autonomía WLTP combinada", ""),
        "bateria_util": Fuente(
            44.9, "kWh", "fabricante",
            "Capacidad neta utilizable, Blade Battery LFP", ""),
    }
    return p


# ---------------------------------------------------------------------------
# Ambiente
# ---------------------------------------------------------------------------

# Condiciones de referencia del ensayo WLTP: 20 °C y 100 kPa (UNECE GTR No.15)
RHO_WLTP = 100_000.0 / (R_AIRE * 293.15)  # ≈ 1.189 kg/m^3

CIUDADES = {
    # altitud media, temperatura media diurna
    "bogota": dict(altitud=2600.0, temp_c=14.0,
                   fuente="IDEAM / IDECA: altitud media 2600 m s.n.m., T media ~14 °C"),
    "medellin": dict(altitud=1495.0, temp_c=22.0,
                     fuente="IDEAM: altitud 1495 m s.n.m. (valle de Aburrá), T media ~22 °C"),
    "wltp": dict(altitud=0.0, temp_c=20.0,
                 fuente="UNECE GTR No.15: condiciones de referencia 20 °C, 100 kPa"),
}


def densidad_aire(altitud_m: float = 0.0, temp_c: float = 20.0) -> float:
    """Densidad del aire por atmósfera estándar (presión) + temperatura real.

    Este término es la razón por la que un modelo calibrado a nivel del mar
    sobreestima el arrastre aerodinámico en Bogotá: a 2600 m la densidad cae
    cerca de un 26%.
    """
    p = 101_325.0 * (1.0 - 2.25577e-5 * altitud_m) ** 5.25588
    return p / (R_AIRE * (temp_c + 273.15))


def densidad_ciudad(ciudad: str) -> float:
    c = CIUDADES[ciudad.lower()]
    if ciudad.lower() == "wltp":
        return RHO_WLTP
    return densidad_aire(c["altitud"], c["temp_c"])


if __name__ == "__main__":
    p = byd_dolphin_449()
    print(p.resumen())
    print("\nMasa efectiva (con inercia rotativa): %.1f kg" % p.m_efectiva)
    print("Cd·A = %.4f m^2" % (p.cd * p.area_frontal))
    for c in CIUDADES:
        print(f"rho[{c}] = {densidad_ciudad(c):.4f} kg/m^3")
