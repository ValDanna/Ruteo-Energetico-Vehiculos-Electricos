"""
modelo.py — Modelo físico de consumo (paso 1).

Modelo longitudinal "backward-facing": dada una traza de velocidad y de
pendiente, calcula segundo a segundo la fuerza que debe entregar la rueda y la
traduce a energía tomada de (o devuelta a) la batería.

    F_total = F_rodadura + F_aerodinámica + F_gravedad + F_inercia

    F_rodadura      = Crr(v) · m · g · cos(θ)
    F_aerodinámica  = ½ · ρ · Cd · A · (v + v_viento)²
    F_gravedad      = m · g · sin(θ)                 <-- el término de la tesis
    F_inercia       = m · (1 + ε_rot) · a

    P_rueda = F_total · v

    P_batería = P_rueda / η_tracción + P_aux              si P_rueda ≥ 0
    P_batería = P_rueda · frac_regen · η_regen + P_aux    si P_rueda < 0 (acotado)

Convención de signos: energía positiva = sale de la batería.
La pendiente θ entra en radianes; hay utilidades para pasar de perfil de
elevación (MDT) a pendiente.

AJUSTE (24-sept-2026): `p_aux` acepta un escalar (potencia auxiliar constante,
comportamiento de siempre) O un arreglo del mismo largo que `v_kmh` (potencia
auxiliar variable segundo a segundo — por ejemplo, calefacción/A·C real medida
en cada instante de un viaje). No cambia ninguna ecuación del modelo: solo
generaliza el tipo de dato de una entrada que antes solo aceptaba un número.
Motivo: `calibracion.py` tenía que promediar la calefacción/A·C de cada viaje
en un solo número porque esta función no aceptaba otra cosa — con esto ya
puede pasar la serie real completa.
"""

from dataclasses import dataclass
from typing import Optional, Dict, Union, Sequence
import warnings
import numpy as np
import pandas as pd

from parametros import ParametrosVehiculo, G, RHO_WLTP


# ---------------------------------------------------------------------------
# Utilidades de pendiente
# ---------------------------------------------------------------------------

def pendiente_desde_elevacion(elev_m, dist_m, suavizado: int = 5):
    """Pendiente en radianes a partir de un perfil de elevación y distancia.

    `suavizado` = ventana de media móvil. Sin suavizado, el ruido vertical del
    MDT (o del GPS) genera pendientes falsas de ±20% que dominan el término
    gravitacional. Es el mismo problema que aparece al comparar resoluciones de
    MDT (objetivo específico 3).
    """
    elev = np.asarray(elev_m, dtype=float)
    dist = np.asarray(dist_m, dtype=float)
    if suavizado and suavizado > 1:
        k = np.ones(suavizado) / suavizado
        elev = np.convolve(elev, k, mode="same")
    d_elev = np.gradient(elev)
    d_dist = np.gradient(dist)
    with np.errstate(divide="ignore", invalid="ignore"):
        tan_theta = np.where(np.abs(d_dist) > 1e-6, d_elev / d_dist, 0.0)
    tan_theta = np.clip(np.nan_to_num(tan_theta), -0.30, 0.30)  # ±30%
    return np.arctan(tan_theta)


def pendiente_desde_porcentaje(pct):
    """Convierte pendiente en % (rise/run) a radianes."""
    return np.arctan(np.asarray(pct, dtype=float) / 100.0)


# ---------------------------------------------------------------------------
# Resultado
# ---------------------------------------------------------------------------

@dataclass
class Resultado:
    detalle: pd.DataFrame          # serie de tiempo con fuerzas y potencias
    totales: Dict[str, float]      # energías en kWh y consumo en kWh/100km

    @property
    def consumo(self) -> float:
        return self.totales["consumo_kWh_100km"]

    @property
    def distancia_km(self) -> float:
        return self.totales["distancia_km"]

    def __str__(self):
        t = self.totales
        f = [
            f"distancia            {t['distancia_km']:8.3f} km",
            f"duración             {t['duracion_s']:8.0f} s",
            f"energía neta batería {t['E_bateria_kWh']:8.4f} kWh",
            f"CONSUMO              {t['consumo_kWh_100km']:8.2f} kWh/100km",
            "",
            "Desglose en la rueda (kWh):",
            f"  rodadura           {t['E_rodadura_kWh']:8.4f}",
            f"  aerodinámica       {t['E_aero_kWh']:8.4f}",
            f"  gravedad (subidas) {t['E_gravedad_pos_kWh']:8.4f}",
            f"  gravedad (bajadas) {t['E_gravedad_neg_kWh']:8.4f}",
            f"  inercia (acelerar) {t['E_inercia_pos_kWh']:8.4f}",
            "",
            f"recuperado por regeneración {t['E_regenerada_kWh']:8.4f} kWh "
            f"({t['recuperacion_pct']:.1f}% de la energía de frenado)",
            f"perdido en freno de fricción {t['E_freno_friccion_kWh']:8.4f} kWh",
            f"pérdidas del tren motriz     {t['E_perdidas_tren_kWh']:8.4f} kWh",
            f"auxiliares                   {t['E_aux_kWh']:8.4f} kWh",
        ]
        return "\n".join(f)


# ---------------------------------------------------------------------------
# Núcleo del modelo
# ---------------------------------------------------------------------------

def consumo_traza(
    v_kmh,
    params: ParametrosVehiculo,
    dt: float = 1.0,
    pendiente_rad=None,
    rho: float = RHO_WLTP,
    v_viento_ms: float = 0.0,
    masa_extra_kg: float = 0.0,
    p_aux: Optional[Union[float, Sequence[float]]] = None,
    incluir_aux_parado: bool = True,
) -> Resultado:
    """Calcula el consumo de una traza de velocidad.

    v_kmh          : velocidad en km/h, muestreada uniformemente cada `dt` s
    pendiente_rad  : pendiente en radianes (escalar o del mismo largo que v)
    rho            : densidad del aire (usar parametros.densidad_ciudad)
    masa_extra_kg  : pasajeros/carga adicionales sobre la masa de ensayo
    p_aux          : potencia auxiliar en W. Acepta un escalar (constante
                     durante todo el viaje, p. ej. el valor por defecto de
                     `params.p_aux`) o un arreglo del mismo largo que `v_kmh`
                     (potencia auxiliar medida/estimada segundo a segundo,
                     p. ej. calefacción + A/C reales de un viaje). Si no se
                     pasa nada, usa `params.p_aux` como escalar.
    """
    v = np.asarray(v_kmh, dtype=float) / 3.6           # m/s
    n = len(v)
    theta = np.zeros(n) if pendiente_rad is None else np.broadcast_to(
        np.asarray(pendiente_rad, dtype=float), (n,)).astype(float)

    m = params.m_ensayo + masa_extra_kg
    m_ef = m * (1.0 + params.eps_rot)
    p_aux = params.p_aux if p_aux is None else p_aux

    # aceleración por diferencias centradas (consistente con el muestreo)
    a = np.gradient(v, dt)

    # --- fuerzas [N] ---
    f_rod = np.where(v > 1e-3, params.crr(v) * m * G * np.cos(theta), 0.0)
    f_aero = 0.5 * rho * params.cd * params.area_frontal * (v + v_viento_ms) ** 2
    f_aero = np.where(v > 1e-3, f_aero, 0.0)
    f_grav = m * G * np.sin(theta)
    f_grav = np.where(v > 1e-3, f_grav, 0.0)   # parado no hay trabajo gravitacional
    f_iner = m_ef * a

    f_total = f_rod + f_aero + f_grav + f_iner

    # --- potencias en la rueda [W] ---
    p_rueda = f_total * v
    p_rod, p_aero, p_grav, p_iner = (f_rod * v, f_aero * v, f_grav * v, f_iner * v)

    # --- traducción a la batería ---
    traccion = p_rueda > 0
    p_bat = np.zeros(n)
    p_bat[traccion] = p_rueda[traccion] / params.eta_traccion

    # frenado: parte va al motor (limitado), el resto al freno de fricción
    p_freno = np.where(~traccion, -p_rueda, 0.0)            # W, positivo
    puede_regen = (~traccion) & (v >= params.v_min_regen)
    p_al_motor = np.where(puede_regen, np.minimum(p_freno * params.frac_regen,
                                                  params.p_regen_max), 0.0)
    p_recuperada = p_al_motor * params.eta_regen
    p_friccion = p_freno - p_al_motor
    p_bat -= p_recuperada

    # auxiliares: p_aux escalar (constante) o arreglo (serie de tiempo, mismo
    # largo que v_kmh) — ver docstring.
    p_aux_arr = np.asarray(p_aux, dtype=float)
    if p_aux_arr.ndim == 0:
        aux = np.full(n, float(p_aux_arr))
    else:
        if p_aux_arr.shape[0] != n:
            raise ValueError(
                f"p_aux como arreglo debe tener el mismo largo que v_kmh "
                f"({n}); se recibió largo {p_aux_arr.shape[0]}.")
        aux = p_aux_arr
    if not incluir_aux_parado:
        aux = np.where(v > 1e-3, aux, 0.0)
    p_bat += aux

    # --- integración ---
    j2kwh = dt / 3.6e6
    dist_m = float(np.sum(v) * dt)
    e_bat = float(np.sum(p_bat)) * j2kwh

    e_freno_total = float(np.sum(p_freno)) * j2kwh
    e_regen = float(np.sum(p_recuperada)) * j2kwh
    e_traccion_rueda = float(np.sum(np.where(traccion, p_rueda, 0.0))) * j2kwh

    totales = {
        "distancia_km": dist_m / 1000.0,
        "duracion_s": n * dt,
        "v_media_kmh": np.mean(v) * 3.6,
        "v_max_kmh": np.max(v) * 3.6,
        "E_bateria_kWh": e_bat,
        "consumo_kWh_100km": e_bat / (dist_m / 1000.0) * 100.0 if dist_m > 0 else np.nan,
        "E_rodadura_kWh": float(np.sum(p_rod)) * j2kwh,
        "E_aero_kWh": float(np.sum(p_aero)) * j2kwh,
        "E_gravedad_pos_kWh": float(np.sum(np.maximum(p_grav, 0))) * j2kwh,
        "E_gravedad_neg_kWh": float(np.sum(np.minimum(p_grav, 0))) * j2kwh,
        "E_inercia_pos_kWh": float(np.sum(np.maximum(p_iner, 0))) * j2kwh,
        "E_traccion_rueda_kWh": e_traccion_rueda,
        "E_freno_total_kWh": e_freno_total,
        "E_regenerada_kWh": e_regen,
        "E_freno_friccion_kWh": float(np.sum(p_friccion)) * j2kwh,
        "E_perdidas_tren_kWh": e_traccion_rueda * (1 / params.eta_traccion - 1),
        "E_aux_kWh": float(np.sum(aux)) * j2kwh,
        "recuperacion_pct": 100.0 * e_regen / e_freno_total if e_freno_total > 0 else 0.0,
    }

    detalle = pd.DataFrame({
        "t_s": np.arange(n) * dt,
        "v_ms": v,
        "a_ms2": a,
        "pendiente_pct": np.tan(theta) * 100.0,
        "F_rodadura_N": f_rod,
        "F_aero_N": f_aero,
        "F_gravedad_N": f_grav,
        "F_inercia_N": f_iner,
        "P_rueda_W": p_rueda,
        "P_regen_W": p_recuperada,
        "P_bateria_W": p_bat,
    })
    return Resultado(detalle=detalle, totales=totales)


def consumo_por_arco(
    longitud_m: float,
    pendiente_pct: float,
    v_kmh: float,
    params: ParametrosVehiculo,
    rho: float = RHO_WLTP,
) -> float:
    """Consumo en kWh de un arco de la red vial a velocidad constante.

    Ésta es la función que después alimenta el peso de las aristas del grafo
    en el ruteo energético: régimen estacionario (a = 0), así que el término
    de inercia desaparece y el gravitacional queda expuesto. Puede devolver
    valores NEGATIVOS en descensos pronunciados (arco que recarga la batería),
    lo cual rompe Dijkstra y obliga a usar Bellman-Ford / A* con potenciales.

    ADVERTENCIA (arcos largos y empinados): al asumir velocidad constante,
    esta función apaga el término de inercia por completo (a=0). Para un
    arco corto de ciudad eso es una aproximación razonable. Pero para un
    arco largo Y de pendiente fuerte (p. ej. una vía de montaña con curvas
    cerradas, no un tramo urbano típico), la velocidad real casi nunca es
    constante — el vehículo frena y acelera en cada curva — y ese costo de
    inercia que aquí se ignora puede ser significativo. Se probó esto en una
    ruta real de montaña (bitácora, §22-25): el consumo subestimado llegó a
    ser 25-40% menor que el observado, y ni degradando mucho la eficiencia
    de regeneración se cerraba del todo la brecha sin además meter curvas y
    frenados reales. Por eso esta función avisa (no bloquea) cuando el arco
    recibido tiene ese perfil de riesgo, para que quien construya el grafo
    sepa que ahí el número puede venir optimista.
    """
    if longitud_m > 1000.0 and abs(pendiente_pct) > 4.0:
        warnings.warn(
            f"consumo_por_arco(): arco largo y empinado (longitud={longitud_m:.0f} m, "
            f"pendiente={pendiente_pct:.1f}%) con velocidad constante asumida. El término "
            "de inercia (frenados/aceleraciones en curva) queda apagado por este supuesto "
            "y el consumo real puede ser mayor al estimado — ver bitácora §22-25.",
            stacklevel=2,
        )
    v = v_kmh / 3.6
    theta = np.arctan(pendiente_pct / 100.0)
    m = params.m_ensayo
    f = (params.crr(v) * m * G * np.cos(theta)
         + 0.5 * rho * params.cd * params.area_frontal * v ** 2
         + m * G * np.sin(theta))
    p_rueda = f * v
    if p_rueda >= 0:
        p_bat = p_rueda / params.eta_traccion
    elif v >= params.v_min_regen:
        p_al_motor = min(-p_rueda * params.frac_regen, params.p_regen_max)
        p_bat = -p_al_motor * params.eta_regen
    else:
        # Por debajo de v_min_regen el vehículo frena solo con fricción: no
        # entra energía a la batería. Sin esta rama, consumo_por_arco()
        # regeneraba donde consumo_traza() no lo hace, y las dos funciones
        # dejaban de ser comparables en arcos lentos (intersecciones, tráfico,
        # tramos residenciales). Corrección 6 de la bitácora; la equivalencia
        # entre ambas queda verificada en el cuaderno.
        p_bat = 0.0
    p_bat += params.p_aux
    t = longitud_m / v if v > 0 else 0.0
    return p_bat * t / 3.6e6  # kWh
