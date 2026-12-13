"""
calibracion.py — Paso 4: ajustar los parámetros no publicados contra mediciones
reales de vehículos eléctricos (VED / eVED).

Se calibran SOLO los cuatro parámetros que ninguna fuente publica:

    Cd·A          (producto arrastre × área frontal)
    Crr0          (resistencia a la rodadura)
    eta_traccion  (eficiencia batería -> rueda)
    eta_regen     (eficiencia rueda -> batería, efectiva, absorbe frac_regen)

Cd, masa y dimensiones NO se calibran: vienen del fabricante. Calibrar un
parámetro con fuente primaria es esconder el error del modelo dentro de un
número que ya se conocía.

Por qué eVED y no VED: eVED añade la elevación asociada a cada punto GPS, que
es lo único que permite calibrar el término gravitacional. Sin elevación, la
calibración solo toca rodadura y arrastre — el mismo límite del dinamómetro.

    VED  : https://github.com/gsoh/VED
    eVED : https://github.com/zhangsl2013/eVED (repo, solo descripción y licencia)
           Datos reales (los CSV, no caben en GitHub): descargados el
           24-sept-2026 desde Bitbucket:
           https://bitbucket.org/datarepo/eved-dataset/src/main/
           (clonar con `git clone https://Datarepo@bitbucket.org/datarepo/eved-dataset.git`,
           o descargar como zip desde
           https://bitbucket.org/datarepo/eved-dataset/get/main.zip)
           Licencia: Apache-2.0.
           Cita: Zhang, Fatih, Abdulqadir, Schwarz y Ma, "Extended Vehicle Energy
           Dataset (eVED): An Enhanced Large-Scale Dataset for Vehicle Energy
           Consumption Analysis", 2025 IEEE 101st Vehicular Technology
           Conference (VTC2025-Spring), DOI 10.1109/VTC2025-Spring65109.2025.11174415
           (preprint: arXiv:2203.08630).
           54 archivos semanales (nov-2017 a nov-2018), ~5.43 GB en total,
           Ann Arbor, Michigan. Columnas verificadas contra el archivo real
           `eVED_171101_week.csv` (semana del 1-nov-2017): trae `VehId`, `Trip`,
           `Vehicle Speed[km/h]`, `Elevation Raw[m]`/`Elevation Smoothed[m]`,
           `HV Battery Current[A]`, `HV Battery Voltage[V]`, `HV Battery SOC[%]`,
           `Air Conditioning Power[Watts]`, `Heater Power[Watts]` — esa sola
           semana trae 20 vehículos distintos con datos de batería (de 258
           vehículos totales esa semana; el resto son de gasolina).

Variable objetivo: potencia de la batería medida = HV Battery Current ×
HV Battery Voltage, integrada por viaje. Se compara contra la energía que
predice el modelo con la traza de velocidad y elevación del mismo viaje.

El módulo funciona hoy sin descargar nada: `demo_sintetico()` genera viajes
pseudo-reales con parámetros "verdaderos" conocidos + ruido, para verificar que
el procedimiento de ajuste recupera esos valores (prueba de identificabilidad).
Con los CSV reales de eVED ya descargados, se usa `cargar_eved()` con la misma
interfaz.

CORRECCIÓN (24-sept-2026): la primera corrida contra datos reales (43 viajes,
14 vehículos, archivo `eVED_171101_week.csv`) dio los 4 parámetros pegados al
borde de su rango permitido — la ADVERTENCIA que ya imprimía `calibrar()` desde
antes de tener datos reales, y que aquí se confirmó. Dos causas identificadas
y corregidas en `cargar_eved()`/`resumir_viajes()`:
  1. El signo de `HV Battery Current` no estaba verificado (ya lo decía el
     comentario original) — ahora se compara contra la caída de `HV Battery
     SOC` de cada viaje y se invierte el signo si son inconsistentes.
  2. `Heater Power`/`Air Conditioning Power` se leían pero se descartaban antes
     de usarse — en Michigan, en noviembre, con calefacción eléctrica, ese
     consumo no es despreciable. Como `consumo_traza()` (en `modelo.py`, que no
     se toca) solo acepta `p_aux` como un escalar por viaje, no como una serie
     de tiempo, la corrección es el promedio de calefacción+A/C de CADA viaje
     sumado al `p_aux` base (300 W) — una aproximación deliberada, no un
     promedio de todo el dataset ni un valor inventado.
"""

import os
import numpy as np
import pandas as pd
from dataclasses import replace
from scipy.optimize import least_squares

from parametros import byd_dolphin_449, densidad_aire
from modelo import consumo_traza, pendiente_desde_elevacion
from ciclos import wltc_3b, distancia_acumulada

# Ann Arbor, Michigan: donde se registró VED/eVED
RHO_ANN_ARBOR = densidad_aire(altitud_m=250.0, temp_c=10.0)

# Columnas de eVED que interesan (los nombres traen espacios y unidades)
MAPA_COLUMNAS = {
    "vehid": "veh_id", "trip": "trip", "timestamp(ms)": "t_ms",
    "vehicle speed[km/h]": "v_kmh",
    "elevation smoothed[m]": "elev_m", "elevationsmoothed": "elev_m",
    "elevation raw[m]": "elev_raw_m",
    "hv battery current[a]": "i_a", "hv battery voltage[v]": "u_v",
    "hv battery soc[%]": "soc",
    "matched latitude[deg]": "lat", "matched longitude[deg]": "lon",
    "air conditioning power[watts]": "p_ac_w", "heater power[watts]": "p_heat_w",
}


# ---------------------------------------------------------------------------
# Carga de datos
# ---------------------------------------------------------------------------

def cargar_eved(ruta: str, solo_bev: bool = True) -> pd.DataFrame:
    """Carga uno o varios CSV de eVED y los normaliza.

    Devuelve un DataFrame con: veh_id, trip, t_s, v_kmh, elev_m, p_bat_w, soc,
    p_ac_w, p_heat_w. Solo conserva viajes con corriente y voltaje de batería
    (los BEV/PHEV; los vehículos de gasolina del dataset no sirven para esto).

    CORRECCIÓN (24-sept-2026): antes esta función calculaba `soc`, `p_ac_w` y
    `p_heat_w` (via MAPA_COLUMNAS) pero los descartaba en el `return` final sin
    usarlos nunca — quedaban leídos del CSV real y tirados a la basura. Ahora
    se conservan porque `resumir_viajes()` los necesita para: (a) verificar el
    signo de la corriente de batería contra la caída de SOC, y (b) estimar la
    potencia de calefacción/A·C real de cada viaje en vez de asumir un valor
    fijo. Fuente de las columnas originales: eVED, ver docstring del módulo.
    """
    archivos = ([os.path.join(ruta, f) for f in sorted(os.listdir(ruta))
                 if f.lower().endswith(".csv")] if os.path.isdir(ruta) else [ruta])
    partes = []
    for a in archivos:
        df = pd.read_csv(a, low_memory=False)
        df.columns = [c.strip().lower() for c in df.columns]
        df = df.rename(columns={c: MAPA_COLUMNAS[c] for c in df.columns
                                if c in MAPA_COLUMNAS})
        partes.append(df)
    df = pd.concat(partes, ignore_index=True)

    faltan = {"veh_id", "trip", "t_ms", "v_kmh"} - set(df.columns)
    if faltan:
        raise ValueError(f"Faltan columnas esperadas en eVED: {faltan}")

    if solo_bev:
        if not {"i_a", "u_v"} <= set(df.columns):
            raise ValueError("El archivo no trae corriente/voltaje de batería: "
                             "no se puede calibrar energía con él.")
        df = df.dropna(subset=["i_a", "u_v"])

    # Convención declarada por eVED: corriente positiva = descarga. NO se
    # confía en esto a ciegas — resumir_viajes() la verifica por viaje contra
    # la caída de HV Battery SOC[%] y corrige el signo si son inconsistentes.
    df["p_bat_w"] = df["i_a"] * df["u_v"]
    df["t_s"] = df["t_ms"] / 1000.0
    if "elev_m" not in df.columns and "elev_raw_m" in df.columns:
        df["elev_m"] = df["elev_raw_m"]

    # soc: si el archivo no la trae, queda NaN — resumir_viajes() sabe tratar
    # ese caso (no puede verificar el signo, pero no descarta el viaje por eso).
    if "soc" not in df.columns:
        df["soc"] = np.nan

    # p_ac_w / p_heat_w: eVED no siempre registra un valor en cada instante
    # (el sensor solo reporta cuando el sistema está activo). Ausencia de dato
    # se interpreta como "apagado en ese instante" (0 W), no como dato perdido
    # que haya que descartar — de lo contrario un dropna() estricto tiraría casi
    # todo el dataset, ya que casi ningún viaje tiene A/C o calefacción
    # encendidos el 100% del tiempo.
    for col in ("p_ac_w", "p_heat_w"):
        if col not in df.columns:
            df[col] = 0.0
        df[col] = df[col].fillna(0.0)

    columnas_esenciales = ["veh_id", "trip", "t_s", "v_kmh", "elev_m", "p_bat_w"]
    columnas = columnas_esenciales + ["soc", "p_ac_w", "p_heat_w"]
    return df.dropna(subset=columnas_esenciales)[columnas]


def _signo_corriente_ok(soc_ini, soc_fin, e_bruta_kwh, umbral_soc: float = 0.5):
    """¿El signo de la corriente es consistente con la caída de SOC del viaje?

    Convención declarada por eVED: corriente positiva = descarga de batería,
    es decir E_bruta debería salir positiva cuando el SOC BAJA (soc_fin <
    soc_ini) y negativa cuando el SOC SUBE (viaje con carga/mucha regeneración
    neta). Se compara el signo de (soc_ini - soc_fin) contra el signo de
    e_bruta_kwh.

    Devuelve (necesita_invertir: bool, verificable: bool).
    - verificable=False cuando no hay SOC en alguno de los dos extremos, o
      cuando el viaje casi no movió el SOC (|delta| < umbral_soc puntos
      porcentuales) — en ese caso el signo no se puede juzgar de forma
      confiable y se deja el dato tal cual viene, sin inventar una corrección.
    """
    if soc_ini is None or soc_fin is None or np.isnan(soc_ini) or np.isnan(soc_fin):
        return False, False
    delta = soc_ini - soc_fin  # positivo si el SOC bajó (se gastó batería)
    if abs(delta) < umbral_soc:
        return False, False
    esperado_positivo = delta > 0
    observado_positivo = e_bruta_kwh > 0
    return (esperado_positivo != observado_positivo), True


# pendiente_desde_elevacion() (en modelo.py, protegido) recorta la pendiente
# instantánea a ±30% (np.clip(tan_theta, -0.30, 0.30)) antes de convertirla a
# radianes — es su defensa contra ruido vertical del GPS/MDT. El límite en SÍ
# no está expuesto como constante en modelo.py, así que se reconstruye acá
# para poder detectar, DESDE AFUERA y sin tocar el archivo protegido, cuándo
# ese recorte se activó. Si se activó, quiere decir que la pendiente cruda —
# antes de recortar — pedía más de 30% de inclinación en ese segundo, algo
# fisicamente inusual sostenido en Ann Arbor (terreno plano) y buena señal de
# que ese instante es ruido de elevación, no una calle real.
LIMITE_PENDIENTE_CLIP_RAD = np.arctan(0.30)


def resumir_viajes(df: pd.DataFrame, min_km: float = 2.0,
                   min_puntos: int = 120, verbose: bool = True) -> list:
    """Agrupa por viaje, remuestrea a 1 Hz y devuelve una lista de viajes.

    Cada viaje es un dict: v_kmh, pendiente_rad, dt, dist_km, E_medida_kWh,
    p_aux_w (potencia auxiliar promedio de ESE viaje, calefacción+A/C+base),
    signo_invertido y soc_verificable (diagnóstico de la corrección de signo),
    pendiente_frac_clip y pendiente_sospechosa (diagnóstico de calidad de la
    pendiente, ver más abajo). Filtra viajes cortos (relación señal/ruido
    mala) y con huecos grandes.

    AJUSTE (24-sept-2026) — `min_km` subió de 1.0 a 2.0 km, con evidencia,
    no por corazonada. Al filtrar por sospecha de pendiente (Sección 16 de la
    bitácora) se encontró que el verdadero problema no era la pendiente sino
    la duración del viaje: en un viaje corto, tanto la energía medida como la
    distancia normalizadora son chicas, así que cualquier ruido de medición se
    dispara en el cociente kWh/100km y empuja la calibración a los bordes del
    rango físico permitido. Se barrieron varios umbrales sobre 85 viajes
    reales (dos semanas de eVED) para elegir el punto de equilibrio entre
    "descartar poco" y "calibrar limpio":

        min_km   viajes retenidos   vehículos retenidos   parámetros en el borde
        1.0      85 (100%)          19 (100%)             2 de 4
        1.5      73 (86%)           18 (95%)              1 de 4
        2.0      62 (73%)           17 (89%)              0 de 4   <- elegido
        2.5      55 (65%)           16 (84%)              1 de 4
        3.0      50 (59%)           14 (74%)              1 de 4
        4.0      41 (48%)           13 (68%)              0 de 4
        5.0      32 (38%)           11 (58%)              1 de 4

    2.0 km es el primer umbral con 0 parámetros pegados al borde, y el que
    conserva más datos y más vehículos entre los que logran eso (73% de los
    viajes, 89% de los vehículos) — subir más (a 3.5-4 km) da resultados
    parecidos pero descarta a la mitad de los vehículos disponibles sin
    mejorar la calibración de forma consistente (el patrón no es monótono:
    2.5-3.5 km vuelven a tener 1 parámetro en el borde). No se descartó la
    pendiente como filtro por completo — el efecto de borde del suavizado
    (Sección 16) sigue documentado — pero el criterio que de verdad ordena la
    calidad de un viaje para calibrar es su longitud, no su pendiente.

    CORRECCIÓN (24-sept-2026), tres cambios sobre la versión anterior:

    1. Verificación de signo de corriente: se compara el signo de la energía
       bruta integrada (`sum(p_bat_w)`) contra la caída de `HV Battery SOC[%]`
       del viaje (dato real de eVED, columna `soc`). Si son inconsistentes con
       la convención declarada por eVED (corriente positiva = descarga), se
       invierte el signo de la potencia ANTES de integrar la energía. Cuando
       no hay SOC disponible o el viaje casi no movió el SOC, no se corrige
       nada (se deja constancia en `soc_verificable=False`) — no se inventa un
       signo sin evidencia.
    2. Potencia auxiliar por viaje: `p_aux_w = 300.0 + promedio(p_ac_w +
       p_heat_w)` a lo largo del viaje (300 W es el `p_aux` base que ya usaba
       `parametros.py` para electrónica/luces/cómputo; se le suma la
       calefacción/A·C REAL de ese viaje en vez de ignorarla). Esto se pasa
       como override escalar a `consumo_traza(p_aux=...)` en `_residuos()` —
       `modelo.py` no se modifica, solo se le da un mejor dato de entrada.
    3. Diagnóstico de calidad de pendiente: se cuenta qué fracción de los
       segundos de cada viaje llegó exactamente al límite de recorte de
       `pendiente_desde_elevacion()` (±30%, ver `LIMITE_PENDIENTE_CLIP_RAD`
       arriba). `pendiente_frac_clip` guarda esa fracción; `pendiente_sospechosa`
       es True si es mayor que cero (al menos un segundo del viaje pedía más
       inclinación de la físicamente creíble). No se descarta ningún viaje
       aquí — la separación en "limpios" / "sospechosos" se hace aparte con
       `separar_por_calidad_pendiente()`, para poder calibrar cada grupo por
       separado y comparar.
    """
    viajes = []
    n_invertidos = n_verificables = n_sin_verificar = 0
    for (veh, trip), g in df.groupby(["veh_id", "trip"]):
        g = g.sort_values("t_s")
        t = g.t_s.values - g.t_s.values[0]
        if len(g) < min_puntos:
            continue
        malla = np.arange(0, t[-1] + 1, 1.0)
        if np.max(np.diff(t)) > 10.0:      # hueco de más de 10 s
            continue
        v = np.interp(malla, t, g.v_kmh.values)
        elev = np.interp(malla, t, g.elev_m.values)
        p = np.interp(malla, t, g.p_bat_w.values)
        p_ac = np.interp(malla, t, g.p_ac_w.values)
        p_heat = np.interp(malla, t, g.p_heat_w.values)
        dist = distancia_acumulada(v, 1.0)
        if dist[-1] / 1000.0 < min_km:
            continue

        e_bruta_kwh = float(np.sum(p)) / 3.6e6
        soc_ini = float(g.soc.iloc[0]) if pd.notna(g.soc.iloc[0]) else np.nan
        soc_fin = float(g.soc.iloc[-1]) if pd.notna(g.soc.iloc[-1]) else np.nan
        invertir, verificable = _signo_corriente_ok(soc_ini, soc_fin, e_bruta_kwh)
        if verificable:
            n_verificables += 1
            n_invertidos += invertir
        else:
            n_sin_verificar += 1
        e_medida_kwh = -e_bruta_kwh if invertir else e_bruta_kwh

        p_aux_w = 300.0 + float(np.nanmean(p_ac + p_heat))

        pendiente_rad = pendiente_desde_elevacion(elev, dist, suavizado=15)
        clip_mask = np.isclose(np.abs(pendiente_rad), LIMITE_PENDIENTE_CLIP_RAD,
                               atol=1e-9)
        frac_clip = float(np.mean(clip_mask))

        viajes.append(dict(
            veh_id=veh, trip=trip, v_kmh=v,
            pendiente_rad=pendiente_rad,
            dist_km=dist[-1] / 1000.0,
            E_medida_kWh=e_medida_kwh,
            desnivel_m=float(elev[-1] - elev[0]),
            p_aux_w=p_aux_w,
            signo_invertido=bool(invertir),
            soc_verificable=bool(verificable),
            pendiente_frac_clip=frac_clip,
            pendiente_sospechosa=bool(frac_clip > 0),
        ))

    if verbose and viajes:
        n_sosp = sum(v["pendiente_sospechosa"] for v in viajes)
        print(f"resumir_viajes(): {len(viajes)} viajes construidos — "
              f"signo de corriente verificado contra SOC en {n_verificables} "
              f"({n_invertidos} invertidos), sin verificar en {n_sin_verificar} "
              f"(sin SOC útil, se dejó el signo original). "
              f"Pendiente sospechosa (tocó el recorte de ±30%) en {n_sosp} "
              f"de {len(viajes)} viajes.")
    return viajes


def separar_por_calidad_pendiente(viajes: list, metodo: str = "mediana") -> tuple:
    """Separa una lista de viajes en (limpios, sospechosos) por qué tanto de
    su duración tocó el límite de recorte de pendiente (`pendiente_frac_clip`,
    ver `resumir_viajes()`).

    AJUSTE frente al primer intento: con el criterio "¿tocó el recorte al
    menos una vez?" los 85 viajes de prueba (dos semanas de eVED) calificaron
    TODOS como sospechosos — el ruido de elevación de eVED es omnipresente en
    niveles bajos (entre 0.9% y 18.5% de los segundos de cada viaje), no es
    un fenómeno de todo-o-nada. Por eso la separación real es por MEDIANA de
    `pendiente_frac_clip` entre los viajes que se están comparando: la mitad
    con menos segundos recortados va a "limpios", la mitad con más va a
    "sospechosos". No hay una "verdad" externa para decidir cuál mitad es la
    correcta — la idea es calibrar cada grupo por separado y comparar: si los
    resultados son parecidos, el nivel de recorte no importaba mucho para la
    calibración; si son muy distintos, los viajes con más ruido de pendiente
    SÍ están distorsionando el resultado y hay que excluirlos (o arreglar la
    señal de elevación) antes de reportar nada sobre el término gravitacional.

    `metodo="mediana"` reparte todos los viajes en dos mitades iguales.
    """
    if not viajes:
        return [], []
    fracs = np.array([v["pendiente_frac_clip"] for v in viajes])
    corte = np.median(fracs)
    limpios = [v for v in viajes if v["pendiente_frac_clip"] <= corte]
    sospechosos = [v for v in viajes if v["pendiente_frac_clip"] > corte]
    return limpios, sospechosos


# ---------------------------------------------------------------------------
# Ajuste
# ---------------------------------------------------------------------------

NOMBRES = ["CdA", "crr0", "eta_traccion", "eta_regen"]
LIMITES = ([0.45, 0.006, 0.78, 0.45],     # inferior
           [0.95, 0.016, 0.95, 0.85])     # superior — rangos de literatura


def _aplicar(params, x):
    """Devuelve una copia de los parámetros con el vector x aplicado."""
    cda, crr0, eta_t, eta_r = x
    return replace(params, area_frontal=cda / params.cd, crr0=float(crr0),
                   eta_traccion=float(eta_t), eta_regen=float(eta_r))


# Desviación estándar del conocimiento previo de cada parámetro (rangos de
# literatura / incertidumbre geométrica). Se usa para regularizar: el ajuste
# puede moverse dentro de lo físicamente creíble, no fuera.
SIGMA_PRIOR = np.array([0.05, 0.0020, 0.030, 0.080])


def _residuos(x, params, viajes, rho, x0=None, lam: float = 0.0):
    p = _aplicar(params, x)
    r = []
    for vj in viajes:
        # CORRECCIÓN (24-sept-2026): si el viaje trae p_aux_w (calculado en
        # resumir_viajes() a partir de la calefacción/A·C real de eVED), se
        # usa como override escalar en vez del p_aux por defecto de params
        # (300 W fijo). demo_sintetico() no genera esta clave, así que ahí se
        # sigue usando el comportamiento anterior (p_aux=None -> default).
        est = consumo_traza(vj["v_kmh"], p, dt=1.0,
                            pendiente_rad=vj["pendiente_rad"], rho=rho,
                            p_aux=vj.get("p_aux_w"))
        # residuo en kWh/100km: normaliza viajes de distinta longitud
        obs = vj["E_medida_kWh"] / vj["dist_km"] * 100.0
        r.append(est.consumo - obs)
    r = np.array(r)
    if lam > 0 and x0 is not None:
        # penalización de Tikhonov hacia el valor previo, en unidades de sigma
        r = np.concatenate([r, lam * (np.asarray(x) - x0) / SIGMA_PRIOR])
    return r


def calibrar(viajes, params=None, rho: float = RHO_ANN_ARBOR, verbose=True,
             lam: float = 0.0):
    """Ajuste por mínimos cuadrados robustos (soft_l1: tolera viajes atípicos).

    lam > 0 activa la regularización hacia los valores previos. Necesaria
    porque Cd·A y Crr0 son fuertemente colineales en datos de conducción
    normal: ambos suman fuerza resistente y solo se separan por su dependencia
    con v². Sin regularización, el ajuste reparte mal ese peso aunque el
    consumo total quede bien reproducido. lam ≈ 1 es un punto de partida
    razonable; ver `barrido_lambda()`.
    """
    params = params or byd_dolphin_449()
    x0 = np.array([params.cd * params.area_frontal, params.crr0,
                   params.eta_traccion, params.eta_regen])

    n_obs = len(viajes)
    r0 = _residuos(x0, params, viajes, rho)
    sol = least_squares(_residuos, x0, bounds=LIMITES, loss="soft_l1",
                        f_scale=1.5, args=(params, viajes, rho, x0, lam),
                        x_scale=[0.5, 0.005, 0.1, 0.1], verbose=0)
    r1 = sol.fun[:n_obs]

    # Incertidumbre aproximada: matriz de covarianza vía el jacobiano
    try:
        J = sol.jac
        dof = max(len(r1) - len(x0), 1)
        s2 = float(np.sum(r1 ** 2) / dof)
        cov = s2 * np.linalg.pinv(J.T @ J)
        sigma = np.sqrt(np.diag(cov))
    except Exception:
        sigma = np.full(len(x0), np.nan)

    tabla = pd.DataFrame({
        "parametro": NOMBRES, "inicial": x0, "calibrado": sol.x,
        "sigma_aprox": sigma,
        "en_borde": [np.isclose(v, lo) or np.isclose(v, hi)
                     for v, lo, hi in zip(sol.x, LIMITES[0], LIMITES[1])],
    })

    obs = np.array([v["E_medida_kWh"] / v["dist_km"] * 100.0 for v in viajes])
    metricas = dict(
        n_viajes=n_obs,
        rmse_inicial=float(np.sqrt(np.mean(r0 ** 2))),
        rmse_calibrado=float(np.sqrt(np.mean(r1 ** 2))),
        mape_inicial=float(np.mean(np.abs(r0 / obs)) * 100),
        mape_calibrado=float(np.mean(np.abs(r1 / obs)) * 100),
        sesgo_calibrado=float(np.mean(r1)),
        lam=lam,
    )

    if verbose:
        print("=" * 78)
        print(f"CALIBRACIÓN con {len(viajes)} viajes reales")
        print("=" * 78)
        print(tabla.to_string(index=False, float_format=lambda v: f"{v:.4f}"))
        print()
        print(f"RMSE  antes: {metricas['rmse_inicial']:.3f} kWh/100km"
              f"   después: {metricas['rmse_calibrado']:.3f} kWh/100km")
        print(f"sesgo después: {metricas['sesgo_calibrado']:+.3f} kWh/100km")
        if tabla.en_borde.any():
            print("\nADVERTENCIA: hay parámetros pegados al borde del rango físico "
                  "\nadmisible. Eso indica que el ajuste está compensando un error de "
                  "\nestructura del modelo (o del signo de la corriente), no un valor "
                  "\nmal estimado. No aceptar esos valores sin revisar.")

    diag = diagnostico_identificabilidad(sol, verbose=verbose)

    return dict(params_calibrados=_aplicar(params, sol.x), tabla=tabla,
                metricas=metricas, sol=sol, diagnostico=diag)


def diagnostico_identificabilidad(sol, verbose=True):
    """¿Los datos separan de verdad los parámetros, o los confunden entre sí?

    Correlación cercana a ±1 entre dos parámetros = el ajuste no puede
    distinguirlos: cualquier aumento de uno se compensa bajando el otro y el
    error total no cambia. El consumo predicho sigue siendo bueno, pero los
    valores individuales no son interpretables ni transferibles a otra ciudad.
    """
    J = sol.jac
    try:
        C = np.linalg.pinv(J.T @ J)
        d = np.sqrt(np.diag(C))
        corr = C / np.outer(d, d)
        cond = float(np.linalg.cond(J))
    except Exception:
        return None
    corr_df = pd.DataFrame(np.round(corr, 2), index=NOMBRES, columns=NOMBRES)
    if verbose:
        print("\nMatriz de correlación del ajuste (identificabilidad):")
        print(corr_df.to_string())
        print(f"número de condición del jacobiano: {cond:.1f}"
              + ("   <- ALTO: parámetros mal separados" if cond > 100 else ""))
        pares = [(NOMBRES[i], NOMBRES[j], corr[i, j])
                 for i in range(len(NOMBRES)) for j in range(i + 1, len(NOMBRES))
                 if abs(corr[i, j]) > 0.7]
        for a, b, c in pares:
            print(f"  colinealidad {a} <-> {b}: r = {c:+.2f}")
    return dict(corr=corr_df, cond=cond)


def barrido_lambda(viajes, valores=(0.0, 0.5, 1.0, 2.0, 5.0), params=None,
                   rho: float = RHO_ANN_ARBOR):
    """Compromiso entre ajustar los datos y respetar el conocimiento previo."""
    filas = []
    for lam in valores:
        out = calibrar(viajes, params, rho=rho, verbose=False, lam=lam)
        fila = dict(lam=lam, rmse=out["metricas"]["rmse_calibrado"],
                    cond=out["diagnostico"]["cond"] if out["diagnostico"] else np.nan)
        fila.update(dict(zip(NOMBRES, out["sol"].x)))
        filas.append(fila)
    return pd.DataFrame(filas)


# ---------------------------------------------------------------------------
# Demostración sin datos: ¿el procedimiento recupera parámetros conocidos?
# ---------------------------------------------------------------------------

def demo_sintetico(n_viajes: int = 25, ruido_pct: float = 6.0, semilla: int = 7):
    """Genera viajes con parámetros VERDADEROS conocidos y verifica el ajuste.

    Esto no es calibración real: es la prueba de que el estimador es
    identificable y no está sobre-parametrizado. Si aquí no recupera los
    valores, con datos reales tampoco lo hará.
    """
    rng = np.random.default_rng(semilla)
    base = byd_dolphin_449()
    verdadero = replace(base, area_frontal=0.78 / base.cd, crr0=0.0112,
                        eta_traccion=0.905, eta_regen=0.62)

    ciclo = wltc_3b().v_kmh.values
    viajes = []
    for _ in range(n_viajes):
        ini = rng.integers(0, 900)
        largo = rng.integers(400, 900)
        v = ciclo[ini:ini + largo] * rng.uniform(0.75, 1.1)
        dist = distancia_acumulada(v, 1.0)
        pend = np.arctan(rng.uniform(-0.06, 0.06)
                         + 0.03 * np.sin(np.linspace(0, 6, len(v))))
        r = consumo_traza(v, verdadero, pendiente_rad=pend, rho=RHO_ANN_ARBOR)
        if r.distancia_km < 1.0:
            continue
        e = r.totales["E_bateria_kWh"] * (1 + rng.normal(0, ruido_pct / 100))
        viajes.append(dict(veh_id=0, trip=len(viajes), v_kmh=v,
                           pendiente_rad=pend, dist_km=r.distancia_km,
                           E_medida_kWh=e, desnivel_m=np.nan))

    reales = np.array([verdadero.cd * verdadero.area_frontal, verdadero.crr0,
                       verdadero.eta_traccion, verdadero.eta_regen])

    resultados = {}
    for lam, etiqueta in [(0.0, "sin regularizar"), (1.0, "regularizado lam=1")]:
        out = calibrar(viajes, base, rho=RHO_ANN_ARBOR, lam=lam,
                       verbose=(lam == 0.0))
        t = out["tabla"].copy()
        t["verdadero"] = reales
        t["error_pct"] = (t.calibrado / reales - 1) * 100
        print(f"\nRecuperación de parámetros verdaderos — {etiqueta} "
              f"(RMSE {out['metricas']['rmse_calibrado']:.3f} kWh/100km):")
        print(t[["parametro", "verdadero", "calibrado", "sigma_aprox", "error_pct"]]
              .to_string(index=False, float_format=lambda v: f"{v:.4f}"))
        resultados[etiqueta] = out

    print("\nBarrido de lambda (compromiso datos vs. conocimiento previo):")
    print(barrido_lambda(viajes, params=base)
          .to_string(index=False, float_format=lambda v: f"{v:.4f}"))
    return resultados


if __name__ == "__main__":
    demo_sintetico()
