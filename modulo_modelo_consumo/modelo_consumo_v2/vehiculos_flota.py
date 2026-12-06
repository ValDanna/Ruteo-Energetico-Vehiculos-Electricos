"""
vehiculos_flota.py — Parámetros de la flota de vehículos eléctricos (Colombia).

Complementa a `parametros.py` (que ya trae el BYD Dolphin 44.9 kWh) con los
9 modelos eléctricos más vendidos en Colombia durante 2026 según RUNT/Fenalco
(fuente: Autocosmos, "Top 50 vehículos eléctricos — 1er semestre 2026").
No modifica `parametros.py`, `modelo.py`, `ciclos.py` ni `validacion.py`: solo
importa la clase `ParametrosVehiculo` que ya usan y agrega más instancias, así
que todo el resto del pipeline (validación, calibración, sensibilidad) sigue
funcionando sin tocar una línea.

Regla heredada de `parametros.py`: ningún número entra sin una entrada en
`fuentes`. Los parámetros que ningún fabricante publica (Crr0, área frontal
exacta, eta_tracción, eta_regen, frac_regen) se fijan en el mismo valor de
literatura usado para el Dolphin (ver bitacora_modelo_consumo.md) — son
"PARÁMETRO A CALIBRAR", no un dato medido de cada vehículo. Es una limitación
real: mientras no se calibre por modelo, la incertidumbre entre vehículos de
un mismo segmento queda subestimada.

Convenciones aplicadas de forma pareja a los 9 vehículos nuevos (documentadas
aquí una sola vez para no repetirlas en cada Fuente):

  - área_frontal = 0.83 × ancho × alto (mismo factor que el Dolphin, decisión 5
    de la bitácora: rango típico 0.79–0.85 para hatchback/SUV compacto).
  - m_ensayo = m_vacío + 75 kg cuando NO hay dato de PBV/carga útil publicado
    (convención EU: "unladen mass" + conductor de 75 kg, sin equipaje). Es una
    simplificación de la fórmula UNECE GTR No.15 exacta que sí se pudo aplicar
    al Dolphin (que publica PBV). Vale lo mismo que con Cd·A: importa poco al
    consumo urbano frente al efecto de la masa en pendiente, así que hay que
    revisarlo si el vehículo se usa para tramos de autopista.
  - p_regen_max = 0.65 × potencia pico del motor (mismo criterio que el Dolphin).
  - eps_rot = 0.035, crr0 = 0.0090, crr1 = 0, eta_regen = 0.70, frac_regen = 0.85,
    p_aux = 300 W, v_min_regen = 5 km/h: EXACTAMENTE los mismos valores de
    literatura que el Dolphin (Ehsani et al. y neumáticos de baja resistencia
    en asfalto en buen estado). No son específicos del modelo: es el mismo
    supuesto aplicado a toda la flota hasta que haya datos para separarlos.
  - eta_tracción = 0.90 en los dos Tesla (motor PMSM + inversor de carburo de
    silicio, reportado en literatura como más eficiente que el promedio del
    segmento) y 0.88 en el resto (igual que el Dolphin).
  - Cd: se usa el valor de fabricante/prensa técnica cuando existe: si no,
    se usa un valor típico de literatura por segmento, marcado explícitamente
    como 'literatura' con el rango citado. Es el parámetro peor sostenido de
    toda la tabla — ya se demostró (decisión 5, sensibilidad §7.1) que Cd·A es
    prácticamente irrelevante a velocidad urbana (ST ≤ 0.0004), así que el
    riesgo de este supuesto es bajo en ciudad y crece en tramos de autopista.

Advertencia importante sobre el ciclo de homologación: no todos los mercados
declaran WLTP. Cuando el dato disponible es NEDC o SAE J1634 en vez de WLTP,
queda anotado en la nota del campo `consumo_wltp`/`autonomia_wltp` — NEDC
suele ser 10-20% más optimista que WLTP para el mismo vehículo, así que
comparar el modelo (corrido sobre ciclo WLTC) contra un valor NEDC declarado
no es una validación limpia; el "error" que salga en `validacion_flota.py`
para esos vehículos hay que leerlo con ese sesgo en mente, no como el mismo
tipo de prueba que se le hizo al Dolphin (que sí es WLTP-contra-WLTP).

ACTUALIZACIÓN (sept-2026): los 10 vehículos originales (Dolphin + 9) no
tenían ningún SUV grande — el más pesado era el Model Y con 1928 kg de
m_vacío. Se agregan 2 vehículos "grandes" (#10 y #11) para que la flota
tenga representación real en los tres segmentos: BYD Tang EV y Kia EV9
GT-Line AWD, ambos SUV eléctricos de 7 puestos vendidos en Colombia. Se
agrega también el dict `SEGMENTO` al final del archivo: es un criterio
PROPIO de clasificación por m_vacío (no una categoría oficial de ningún
fabricante ni de RUNT/Fenalco), solo para poder verificar de un vistazo
que la flota quedó balanceada. Los umbrales están documentados junto al
dict.

ACTUALIZACIÓN (25-sept-2026): se investigó si hay fuentes reales (no
literatura genérica) para personalizar crr0/eta_tracción/eta_regen/Cd·A por
vehículo. Resultado: SOLO para los dos Tesla, porque son los únicos de la
flota homologados en EE.UU. — sus certificados EPA/CARB (dis.epa.gov)
publican los coeficientes reales de "road load" medidos en pista (prueba de
coastdown SAE J2263), de donde se despejan crr0 y Cd·A reales. Se actualizó
`tesla_model_y_rwd()` y `tesla_model_3_rwd()` con esos valores medidos, en
vez del genérico 0.0090/fórmula de área — ver el comentario en cada función
para la fuente exacta y las limitaciones (año/trim distinto al que se vende
hoy en Colombia). Para los otros 10 vehículos (BYD, Kia, MG, Chery, Renault,
Chevrolet) no existe una fuente equivalente: ninguno se vende ni se homologa
en EE.UU., así que no hay ni va a haber un certificado similar — se
confirmó buscando en Argonne National Laboratory (base de dinamómetro D3,
16 EVs, ninguno de estos fabricantes), etiquetas de neumático europeas
(sin dato específico por modelo) y reportes técnicos de cada marca (BYD
publica "hasta 89%" de eficiencia de su e-Platform 3.0, un dato de
mercadeo, no una medición independiente — no se usó). Siguen con el
genérico de literatura, ya documentado como limitación real, no por falta
de búsqueda.
"""

from parametros import ParametrosVehiculo, Fuente

FACTOR_AREA = 0.83
DRIVER_KG = 75.0  # conductor, convención EU "unladen mass" sin PBV publicado


def _area(ancho: float, alto: float) -> float:
    return FACTOR_AREA * ancho * alto


# ---------------------------------------------------------------------------
# 1. Tesla Model Y RWD ("Juniper", refresh 2025+)
# ---------------------------------------------------------------------------

def tesla_model_y_rwd() -> ParametrosVehiculo:
    ancho, alto = 1.982, 1.624
    area_formula = _area(ancho, alto)  # fórmula genérica — se conserva solo como referencia, ver abajo
    m_vacio = 1928.0
    m_ensayo = 2003.0  # = m_vacio + 75; coincide con el "Weight Unladen (EU)" de ev-database

    # ACTUALIZACIÓN (25-sept-2026): crr0 y area_frontal ya NO son el genérico de
    # literatura — se reemplazaron por valores derivados de datos reales de
    # homologación EPA/CARB (certificado L1Y, Tesla Model Y RWD 2022, ETW=4250
    # lb=1927.8 kg — coincide casi exacto con nuestro m_vacio). El certificado
    # trae los coeficientes reales de "road load" (fuerza de resistencia medida
    # en pista con la prueba de coastdown SAE J2263) para las DOS configuraciones
    # de rueda que Tesla vende: 255/45 R19 (A=25.02 lbf, C=0.0121 lbf/mph²) y
    # 255/40 R20 (A=36.94 lbf, C=0.0176 lbf/mph²). Convertidos a SI (con
    # rho_ref=1.2 kg/m³, la densidad de referencia típica de la prueba de
    # coastdown) dan crr0=0.0059/CdA=0.449 m² (rueda 19") y crr0=0.0087/CdA=0.653
    # m² (rueda 20"). Como no sabemos cuál rueda trae el Model Y que se vende en
    # Colombia, se usa el PROMEDIO de las dos: crr0=0.0073, CdA=0.551 m². El Cd
    # de prensa (0.22) se deja fijo (es un dato de forma, no de neumático) y el
    # área frontal se recalcula como CdA/Cd = 0.551/0.22 = 2.504 m² — mismo
    # criterio que usa `calibracion.py` para separar Cd de área.
    # Fuente: EPA/CARB, "US ARB Application - L1Y - Model Y_master.xlsx"
    # (dis.epa.gov/otaqpub/display_file.jsp?docid=54289), Tesla Inc., 2022.
    # LIMITACIÓN: es el Model Y RWD 2022, no el refresh "Juniper" 2025+ que
    # estamos modelando — mismo motor/plataforma base, pero puede haber
    # diferencias de carrocería. Es la mejor evidencia real disponible, no una
    # medición del trim exacto.
    crr0_epa = (0.00589 + 0.00869) / 2       # promedio rueda 19"/20", ver arriba
    cda_epa = (0.4489 + 0.6529) / 2           # m², promedio rueda 19"/20"
    area = cda_epa / 0.22                     # se despeja del Cd de prensa (fijo)

    p = ParametrosVehiculo(
        nombre="Tesla Model Y RWD (Juniper)",
        m_vacio=m_vacio, m_ensayo=m_ensayo, eps_rot=0.035,
        cd=0.22, area_frontal=area,
        crr0=round(crr0_epa, 4), crr1=0.0,
        eta_traccion=0.90, eta_regen=0.70, frac_regen=0.85,
        p_regen_max=143_000.0, v_min_regen=5.0 / 3.6,
        p_aux=300.0,
        bateria_util=60.0, consumo_wltp=12.00, autonomia_wltp=500.0,
    )
    p.fuentes = {
        "m_vacio": Fuente(m_vacio, "kg", "fabricante",
            "evspecifications.com, ficha Tesla Model Y RWD",
            "Peso en vacío real, sin conductor."),
        "m_ensayo": Fuente(m_ensayo, "kg", "fabricante",
            "ev-database.org/car/3103/Tesla-Model-Y-RWD",
            "\"Weight Unladen (EU)\" ya incluye 75 kg de conductor por convención "
            "europea: 1928 + 75 = 2003. A diferencia del resto de la flota nueva, "
            "este dato SÍ viene de fuente, no es la aproximación +75 kg."),
        "eps_rot": Fuente(0.035, "-", "literatura",
            "Ehsani et al., mismo valor que el BYD Dolphin", "Sin dato específico de Tesla."),
        "cd": Fuente(0.22, "-", "literatura",
            "Cifra reportada por prensa técnica (carnewschina.com, zecar.com) para el "
            "refresh 'Juniper'",
            "No aparece en una ficha técnica oficial de Tesla con ese detalle; "
            "tratar con cautela, es consistente con el Cd=0.23 del Model Y anterior."),
        "area_frontal": Fuente(area, "m^2", "medido (derivado)",
            "Despejado de Cd·A real medido en la prueba de coastdown EPA/CARB "
            "(certificado L1Y, Tesla Model Y RWD 2022, promedio ruedas 19\"/20\") "
            "dividido por el Cd de prensa (0.22). dis.epa.gov, docid=54289.",
            "Antes se usaba la fórmula genérica 0.83×ancho×alto "
            f"({area_formula:.3f} m²) — este valor real queda como referencia "
            "en el código (`area_formula`) pero ya no se usa."),
        "crr0": Fuente(round(crr0_epa, 4), "-", "medido",
            "Derivado del coeficiente 'A' (fuerza a v=0) de la prueba de coastdown "
            "EPA/CARB real (certificado L1Y, Tesla Model Y RWD 2022, promedio "
            "ruedas 19\"/20\"). dis.epa.gov, docid=54289.",
            "Ya NO es 'PARÁMETRO A CALIBRAR' — es de datos reales de homologación, "
            "aunque de un año/trim distinto al Juniper 2025+ que estamos modelando. "
            "Es más bajo que el genérico (0.0090) usado para el resto de la flota, "
            "consistente con la sospecha de la Decisión 7 (bitácora) de que el "
            "genérico penalizaba de más a Tesla."),
        "eta_traccion": Fuente(0.90, "-", "literatura",
            "Reportes de Munro & Associates / Idaho National Lab sobre eficiencia del "
            "tren motriz PMSM + inversor SiC de Tesla",
            "Más alto que el 0.88 genérico: es el único ajuste de eta_tracción por marca "
            "en esta tabla, y sigue siendo PARÁMETRO A CALIBRAR."),
        "eta_regen": Fuente(0.70, "-", "literatura", "Mismo valor que el Dolphin.", "PARÁMETRO A CALIBRAR."),
        "frac_regen": Fuente(0.85, "-", "estimado", "Mismo valor que el Dolphin.", ""),
        "p_regen_max": Fuente(143_000.0, "W", "estimado",
            "65% de la potencia pico del motor (220 kW, ev-database.org)", ""),
        "p_aux": Fuente(300.0, "W", "literatura", "Mismo supuesto que el Dolphin (clima Bogotá/Medellín).", ""),
        "consumo_wltp": Fuente(12.00, "kWh/100km", "homologacion",
            "Derivado: 60.0 kWh / 500 km × 100 (ev-database.org, ciclo WLTP)",
            "Tesla también publica ~13.9 kWh/100km 'rated' con pérdidas de carga "
            "incluidas — comparable al patrón del Dolphin (13.2 batería vs 15.2 con carga)."),
        "autonomia_wltp": Fuente(500.0, "km", "homologacion", "ev-database.org, autonomía WLTP", ""),
        "bateria_util": Fuente(60.0, "kWh", "fabricante", "ev-database.org", "Capacidad nominal; no se distingue de la útil en la fuente."),
    }
    return p


# ---------------------------------------------------------------------------
# 2. BYD Yuan Up
# ---------------------------------------------------------------------------

def byd_yuan_up() -> ParametrosVehiculo:
    ancho, alto = 1.83, 1.67
    area = _area(ancho, alto)
    m_vacio = 1550.0
    m_ensayo = m_vacio + DRIVER_KG

    p = ParametrosVehiculo(
        nombre="BYD Yuan Up",
        m_vacio=m_vacio, m_ensayo=m_ensayo, eps_rot=0.035,
        cd=0.30, area_frontal=area,
        crr0=0.0090, crr1=0.0,
        eta_traccion=0.88, eta_regen=0.70, frac_regen=0.85,
        p_regen_max=84_500.0, v_min_regen=5.0 / 3.6,
        p_aux=300.0,
        bateria_util=45.1, consumo_wltp=11.87, autonomia_wltp=380.0,
    )
    p.fuentes = {
        "m_vacio": Fuente(m_vacio, "kg", "fabricante", "motor.com.co, lanzamiento BYD Yuan Up Colombia", ""),
        "m_ensayo": Fuente(m_ensayo, "kg", "estimado",
            f"m_vacío + {DRIVER_KG:.0f} kg (sin dato de PBV publicado)", "Ver convención general del módulo."),
        "eps_rot": Fuente(0.035, "-", "literatura", "Mismo valor que el Dolphin.", ""),
        "cd": Fuente(0.30, "-", "literatura",
            "Rango típico 0.29–0.33 para SUV eléctrico compacto (sin publicar por BYD)",
            "PARÁMETRO A CALIBRAR — no hay ficha con Cd para este modelo."),
        "area_frontal": Fuente(area, "m^2", "estimado",
            f"A = {FACTOR_AREA} × 1.83 m × 1.67 m (bydauto.com.co)", ""),
        "crr0": Fuente(0.0090, "-", "literatura", "Mismo valor que el Dolphin.", "PARÁMETRO A CALIBRAR."),
        "eta_traccion": Fuente(0.88, "-", "literatura", "Mismo valor que el Dolphin.", "PARÁMETRO A CALIBRAR."),
        "eta_regen": Fuente(0.70, "-", "literatura", "Mismo valor que el Dolphin.", "PARÁMETRO A CALIBRAR."),
        "frac_regen": Fuente(0.85, "-", "estimado", "Mismo valor que el Dolphin.", ""),
        "p_regen_max": Fuente(84_500.0, "W", "estimado", "65% de 130 kW (auto-data.net)", ""),
        "p_aux": Fuente(300.0, "W", "literatura", "Mismo supuesto que el Dolphin.", ""),
        "consumo_wltp": Fuente(11.87, "kWh/100km", "homologacion",
            "Derivado: 45.1 kWh / 380 km × 100",
            "OJO: 380 km es autonomía NEDC (bydauto.com.co), NO WLTP — no hay dato WLTP "
            "publicado para Colombia. NEDC suele ser 10-20% más optimista que WLTP; "
            "el error de validación de este vehículo no es comparable 1:1 con el del Dolphin."),
        "autonomia_wltp": Fuente(380.0, "km", "homologacion", "bydauto.com.co", "Es NEDC, no WLTP (ver nota anterior)."),
        "bateria_util": Fuente(45.1, "kWh", "fabricante", "auto-data.net", ""),
    }
    return p


# ---------------------------------------------------------------------------
# 3. Tesla Model 3 RWD ("Highland" refresh)
# ---------------------------------------------------------------------------

def tesla_model_3_rwd() -> ParametrosVehiculo:
    ancho, alto = 1.850, 1.440
    area_formula = _area(ancho, alto)  # fórmula genérica — se conserva solo como referencia, ver abajo
    m_vacio = 1772.0
    m_ensayo = 1847.0  # = m_vacio + 75; mismo patrón que el Model Y

    # ACTUALIZACIÓN (25-sept-2026): mismo criterio que el Model Y — crr0 y
    # area_frontal se reemplazan por valores derivados de datos reales de
    # homologación EPA/CARB (certificado L13, Tesla Model 3 RWD 2019-2020,
    # variantes Standard Range y Long Range con rueda base 18"). Nuestro
    # m_ensayo (1847 kg) queda justo entre el ETW de Standard Range (1757.7 kg)
    # y el de Long Range (1927.8 kg), así que se promedian los dos:
    # Standard Range 18": A=36.01 lbf, C=0.01667 lbf/mph² -> crr0=0.00929, CdA=0.618 m²
    # Long Range 18":     A=38.51 lbf, C=0.01610 lbf/mph² -> crr0=0.00906, CdA=0.597 m²
    # (conversión con rho_ref=1.2 kg/m³, la densidad de referencia de la prueba
    # de coastdown SAE J2263). El Cd de prensa (0.219) se deja fijo y el área
    # frontal se recalcula como CdA/Cd.
    # Fuente: EPA/CARB, "US EPA_ARB Application - Model 3 - L13_SR, MR, LR.xlsx"
    # (dis.epa.gov/otaqpub/display_file.jsp?docid=48706), Tesla Inc., 2019.
    # LIMITACIÓN, más marcada que en el Model Y: es la carrocería 2019-2020
    # (pre-"Highland"), y Tesla declaró mejoras aerodinámicas explícitas en el
    # refresh "Highland" — el Cd de prensa (0.219) ya es del Highland, pero el
    # CdA/crr0 de este certificado NO lo es. Es la mejor evidencia real
    # disponible, pero probablemente sobreestima el Cd·A real del Highland.
    # A diferencia del Model Y, acá crr0 real (0.009-0.010) sale IGUAL o
    # incluso más alto que el genérico (0.0090) — no confirma para este
    # vehículo la sospecha de la Decisión 7 de que el genérico penaliza de más
    # a Tesla; ese patrón solo se sostuvo con datos reales para el Model Y.
    crr0_epa = (0.00929 + 0.00906) / 2       # promedio Standard Range / Long Range, 18"
    cda_epa = (0.6184 + 0.5973) / 2           # m², promedio SR/LR, 18"
    area = cda_epa / 0.219                    # se despeja del Cd de prensa (fijo)

    p = ParametrosVehiculo(
        nombre="Tesla Model 3 RWD (Highland)",
        m_vacio=m_vacio, m_ensayo=m_ensayo, eps_rot=0.035,
        cd=0.219, area_frontal=area,
        crr0=round(crr0_epa, 4), crr1=0.0,
        eta_traccion=0.90, eta_regen=0.70, frac_regen=0.85,
        p_regen_max=135_200.0, v_min_regen=5.0 / 3.6,
        p_aux=300.0,
        bateria_util=60.0, consumo_wltp=11.24, autonomia_wltp=534.0,
    )
    p.fuentes = {
        "m_vacio": Fuente(m_vacio, "kg", "fabricante", "evspecifications.com", "Peso en vacío real, sin conductor."),
        "m_ensayo": Fuente(m_ensayo, "kg", "fabricante", "ev-database.org/car/3403/Tesla-Model-3-RWD",
            "\"Weight Unladen (EU)\" ya incluye 75 kg de conductor: 1772 + 75 = 1847."),
        "eps_rot": Fuente(0.035, "-", "literatura", "Mismo valor que el Dolphin.", ""),
        "cd": Fuente(0.219, "-", "fabricante",
            "Cifra ampliamente reportada por Tesla y prensa técnica (evspecs.org) para el refresh 'Highland'", ""),
        "area_frontal": Fuente(area, "m^2", "medido (derivado)",
            "Despejado de Cd·A real medido en coastdown EPA/CARB (certificado L13, "
            "Tesla Model 3 RWD 2019-2020, promedio Standard/Long Range rueda 18\") "
            "dividido por el Cd de prensa (0.219). dis.epa.gov, docid=48706.",
            "Antes se usaba la fórmula genérica 0.83×ancho×alto "
            f"({area_formula:.3f} m²) — carrocería 2019-2020, no la 'Highland'; "
            "probablemente sobreestima el Cd·A real del refresh actual (ver nota "
            "en el comentario del código)."),
        "crr0": Fuente(round(crr0_epa, 4), "-", "medido",
            "Derivado del coeficiente 'A' de coastdown EPA/CARB real (certificado "
            "L13, Tesla Model 3 RWD 2019-2020, promedio Standard/Long Range rueda "
            "18\"). dis.epa.gov, docid=48706.",
            "A diferencia del Model Y, este valor sale IGUAL o más alto que el "
            "genérico (0.0090) — con datos reales, la hipótesis de la Decisión 7 "
            "(bitácora) no se sostiene igual de limpio para este vehículo."),
        "eta_traccion": Fuente(0.90, "-", "literatura", "Mismo criterio que el Model Y (PMSM + inversor SiC).", "PARÁMETRO A CALIBRAR."),
        "eta_regen": Fuente(0.70, "-", "literatura", "Mismo valor que el Dolphin.", "PARÁMETRO A CALIBRAR."),
        "frac_regen": Fuente(0.85, "-", "estimado", "Mismo valor que el Dolphin.", ""),
        "p_regen_max": Fuente(135_200.0, "W", "estimado", "65% de 208 kW (ev-database.org)", ""),
        "p_aux": Fuente(300.0, "W", "literatura", "Mismo supuesto que el Dolphin.", ""),
        "consumo_wltp": Fuente(11.24, "kWh/100km", "homologacion", "Derivado: 60.0 kWh / 534 km × 100 (ev-database.org, WLTP)", ""),
        "autonomia_wltp": Fuente(534.0, "km", "homologacion", "ev-database.org, autonomía WLTP", ""),
        "bateria_util": Fuente(60.0, "kWh", "fabricante", "ev-database.org", ""),
    }
    return p


# ---------------------------------------------------------------------------
# 4. Chery iCAR 03
# ---------------------------------------------------------------------------

def chery_icar_03() -> ParametrosVehiculo:
    ancho, alto = 1.930, 1.741
    area = _area(ancho, alto)
    m_vacio = 1827.0
    m_ensayo = m_vacio + DRIVER_KG

    p = ParametrosVehiculo(
        nombre="Chery iCAR 03 (2WD)",
        m_vacio=m_vacio, m_ensayo=m_ensayo, eps_rot=0.035,
        cd=0.30, area_frontal=area,
        crr0=0.0090, crr1=0.0,
        eta_traccion=0.88, eta_regen=0.70, frac_regen=0.85,
        p_regen_max=87_750.0, v_min_regen=5.0 / 3.6,
        p_aux=300.0,
        bateria_util=65.69, consumo_wltp=16.02, autonomia_wltp=410.0,
    )
    p.fuentes = {
        "m_vacio": Fuente(m_vacio, "kg", "fabricante", "chery.com.co, ficha técnica oficial iCAR 03 EV (PDF)", ""),
        "m_ensayo": Fuente(m_ensayo, "kg", "estimado", f"m_vacío + {DRIVER_KG:.0f} kg (sin PBV publicado)", ""),
        "eps_rot": Fuente(0.035, "-", "literatura", "Mismo valor que el Dolphin.", ""),
        "cd": Fuente(0.30, "-", "literatura", "Rango típico 0.29–0.33 para SUV eléctrico compacto", "PARÁMETRO A CALIBRAR — Chery no publica Cd."),
        "area_frontal": Fuente(area, "m^2", "estimado", f"A = {FACTOR_AREA} × 1.930 m × 1.741 m (ficha oficial)", ""),
        "crr0": Fuente(0.0090, "-", "literatura", "Mismo valor que el Dolphin.", "PARÁMETRO A CALIBRAR."),
        "eta_traccion": Fuente(0.88, "-", "literatura", "Mismo valor que el Dolphin.", "PARÁMETRO A CALIBRAR."),
        "eta_regen": Fuente(0.70, "-", "literatura", "Mismo valor que el Dolphin.", "PARÁMETRO A CALIBRAR."),
        "frac_regen": Fuente(0.85, "-", "estimado", "Mismo valor que el Dolphin.", ""),
        "p_regen_max": Fuente(87_750.0, "W", "estimado", "65% de 135 kW (ficha oficial)", ""),
        "p_aux": Fuente(300.0, "W", "literatura", "Mismo supuesto que el Dolphin.", ""),
        "consumo_wltp": Fuente(16.02, "kWh/100km", "homologacion", "Derivado: 65.69 kWh / 410 km × 100",
            "OJO: 410 km es NEDC (ficha oficial CO), no WLTP. Mismo sesgo optimista que el Yuan Up."),
        "autonomia_wltp": Fuente(410.0, "km", "homologacion", "chery.com.co, ficha oficial", "Es NEDC, no WLTP."),
        "bateria_util": Fuente(65.69, "kWh", "fabricante", "chery.com.co, ficha oficial", ""),
    }
    return p


# ---------------------------------------------------------------------------
# 5. BYD Seagull (comercializado en Colombia/LatAm como "BYD Dolphin Mini")
# ---------------------------------------------------------------------------

def byd_seagull_dolphin_mini() -> ParametrosVehiculo:
    ancho, alto = 1.715, 1.540
    area = _area(ancho, alto)
    m_vacio = 1175.0
    m_ensayo = m_vacio + DRIVER_KG

    p = ParametrosVehiculo(
        nombre="BYD Seagull / Dolphin Mini",
        m_vacio=m_vacio, m_ensayo=m_ensayo, eps_rot=0.035,
        cd=0.32, area_frontal=area,
        crr0=0.0090, crr1=0.0,
        eta_traccion=0.88, eta_regen=0.70, frac_regen=0.85,
        p_regen_max=35_750.0, v_min_regen=5.0 / 3.6,
        p_aux=300.0,
        bateria_util=38.0, consumo_wltp=9.38, autonomia_wltp=405.0,
    )
    p.fuentes = {
        "m_vacio": Fuente(m_vacio, "kg", "estimado",
            "evkx.net, especificación base global del Seagull/Dolphin Mini",
            "BAJA CONFIANZA: no es la ficha específica de la versión que se vende en Colombia."),
        "m_ensayo": Fuente(m_ensayo, "kg", "estimado", f"m_vacío + {DRIVER_KG:.0f} kg (sin PBV publicado)", ""),
        "eps_rot": Fuente(0.035, "-", "literatura", "Mismo valor que el Dolphin.", ""),
        "cd": Fuente(0.32, "-", "literatura",
            "Rango típico 0.30–0.34 para city car/hatchback pequeño de carrocería más 'cuadrada' que el Dolphin estándar",
            "PARÁMETRO A CALIBRAR — sin dato de fabricante."),
        "area_frontal": Fuente(area, "m^2", "estimado", f"A = {FACTOR_AREA} × 1.715 m × 1.540 m (elcarrocolombiano.com)", ""),
        "crr0": Fuente(0.0090, "-", "literatura", "Mismo valor que el Dolphin.", "PARÁMETRO A CALIBRAR."),
        "eta_traccion": Fuente(0.88, "-", "literatura", "Mismo valor que el Dolphin.", "PARÁMETRO A CALIBRAR."),
        "eta_regen": Fuente(0.70, "-", "literatura", "Mismo valor que el Dolphin.", "PARÁMETRO A CALIBRAR."),
        "frac_regen": Fuente(0.85, "-", "estimado", "Mismo valor que el Dolphin.", ""),
        "p_regen_max": Fuente(35_750.0, "W", "estimado", "65% de 55 kW (evkx.net)", ""),
        "p_aux": Fuente(300.0, "W", "literatura", "Mismo supuesto que el Dolphin.", ""),
        "consumo_wltp": Fuente(9.38, "kWh/100km", "homologacion", "Derivado: 38 kWh / 405 km × 100",
            "OJO: 405 km es NEDC de la versión china, sin ficha propia para Colombia — "
            "este es el vehículo con menos respaldo de fuente de toda la tabla."),
        "autonomia_wltp": Fuente(405.0, "km", "homologacion", "elcarrocolombiano.com", "Es NEDC, no WLTP."),
        "bateria_util": Fuente(38.0, "kWh", "fabricante", "evkx.net", ""),
    }
    return p


# ---------------------------------------------------------------------------
# 6. Chevrolet Spark EUV (eléctrico)
# ---------------------------------------------------------------------------

def chevrolet_spark_euv() -> ParametrosVehiculo:
    ancho, alto = 1.76, 1.72
    area = _area(ancho, alto)
    m_vacio = 1325.0
    m_ensayo = m_vacio + DRIVER_KG

    p = ParametrosVehiculo(
        nombre="Chevrolet Spark EUV (eléctrico)",
        m_vacio=m_vacio, m_ensayo=m_ensayo, eps_rot=0.035,
        cd=0.31, area_frontal=area,
        crr0=0.0090, crr1=0.0,
        eta_traccion=0.88, eta_regen=0.70, frac_regen=0.85,
        p_regen_max=48_750.0, v_min_regen=5.0 / 3.6,
        p_aux=300.0,
        bateria_util=41.9, consumo_wltp=14.06, autonomia_wltp=298.0,
    )
    p.fuentes = {
        "m_vacio": Fuente(m_vacio, "kg", "fabricante", "chevrolet.com.co, ficha técnica oficial Spark EUV (PDF, sept. 2025)", ""),
        "m_ensayo": Fuente(m_ensayo, "kg", "estimado", f"m_vacío + {DRIVER_KG:.0f} kg (sin PBV publicado)", ""),
        "eps_rot": Fuente(0.035, "-", "literatura", "Mismo valor que el Dolphin.", ""),
        "cd": Fuente(0.31, "-", "literatura", "Rango típico 0.30–0.33 para crossover subcompacto", "PARÁMETRO A CALIBRAR — GM no publica Cd para esta versión."),
        "area_frontal": Fuente(area, "m^2", "estimado", f"A = {FACTOR_AREA} × 1.76 m × 1.72 m (ficha oficial)", ""),
        "crr0": Fuente(0.0090, "-", "literatura", "Mismo valor que el Dolphin.", "PARÁMETRO A CALIBRAR."),
        "eta_traccion": Fuente(0.88, "-", "literatura", "Mismo valor que el Dolphin.", "PARÁMETRO A CALIBRAR."),
        "eta_regen": Fuente(0.70, "-", "literatura", "Mismo valor que el Dolphin.", "PARÁMETRO A CALIBRAR."),
        "frac_regen": Fuente(0.85, "-", "estimado", "Mismo valor que el Dolphin.", ""),
        "p_regen_max": Fuente(48_750.0, "W", "estimado", "65% de 75 kW (ficha oficial)", ""),
        "p_aux": Fuente(300.0, "W", "literatura", "Mismo supuesto que el Dolphin.", ""),
        "consumo_wltp": Fuente(14.06, "kWh/100km", "homologacion", "Derivado: 41.9 kWh / 298 km × 100",
            "Este SÍ es WLTP declarado directamente por Chevrolet Colombia — comparable 1:1 con el Dolphin."),
        "autonomia_wltp": Fuente(298.0, "km", "homologacion", "chevrolet.com.co, ficha oficial, WLTP", ""),
        "bateria_util": Fuente(41.9, "kWh", "fabricante", "chevrolet.com.co, ficha oficial (química LFP)", ""),
    }
    return p


# ---------------------------------------------------------------------------
# 7. Renault Kwid E-Tech
# ---------------------------------------------------------------------------

def renault_kwid_etech() -> ParametrosVehiculo:
    ancho, alto = 1.77, 1.50
    area = _area(ancho, alto)
    m_vacio = 977.0
    m_ensayo = m_vacio + DRIVER_KG

    p = ParametrosVehiculo(
        nombre="Renault Kwid E-Tech",
        m_vacio=m_vacio, m_ensayo=m_ensayo, eps_rot=0.035,
        cd=0.33, area_frontal=area,
        crr0=0.0090, crr1=0.0,
        eta_traccion=0.88, eta_regen=0.70, frac_regen=0.85,
        p_regen_max=31_200.0, v_min_regen=5.0 / 3.6,
        p_aux=300.0,
        bateria_util=26.8, consumo_wltp=11.65, autonomia_wltp=230.0,
    )
    p.fuentes = {
        "m_vacio": Fuente(m_vacio, "kg", "fabricante", "caribemotor.com.co / renault.com.co, peso en orden de marcha",
            "\"Orden de marcha\" no es exactamente 'masa en vacío' UNECE, pero es la única cifra publicada."),
        "m_ensayo": Fuente(m_ensayo, "kg", "estimado", f"m_vacío + {DRIVER_KG:.0f} kg (sin PBV publicado)", ""),
        "eps_rot": Fuente(0.035, "-", "literatura", "Mismo valor que el Dolphin.", ""),
        "cd": Fuente(0.33, "-", "literatura",
            "Estimado alto por carrocería tipo city car poco aerodinámica (el Kwid a gasolina reporta Cd~0.36 en algunos mercados)",
            "PARÁMETRO A CALIBRAR — el de menor confianza de todo Cd en la tabla junto con el Seagull."),
        "area_frontal": Fuente(area, "m^2", "estimado", f"A = {FACTOR_AREA} × 1.77 m × 1.50 m (renault.com.co)", ""),
        "crr0": Fuente(0.0090, "-", "literatura", "Mismo valor que el Dolphin.", "PARÁMETRO A CALIBRAR."),
        "eta_traccion": Fuente(0.88, "-", "literatura", "Mismo valor que el Dolphin.", "PARÁMETRO A CALIBRAR."),
        "eta_regen": Fuente(0.70, "-", "literatura", "Mismo valor que el Dolphin.", "PARÁMETRO A CALIBRAR."),
        "frac_regen": Fuente(0.85, "-", "estimado", "Mismo valor que el Dolphin.", ""),
        "p_regen_max": Fuente(31_200.0, "W", "estimado", "65% de 48 kW (renault.com.co)", ""),
        "p_aux": Fuente(300.0, "W", "literatura", "Mismo supuesto que el Dolphin.", ""),
        "consumo_wltp": Fuente(11.65, "kWh/100km", "homologacion",
            "Derivado: 26,8 kWh / 230 km WLTP × 100 (Dacia Spring, misma plataforma y 26,8 kWh "
            "útiles: evspecs.org/tech-specs/dacia/spring-2021-2024/electric-45)",
            "El 298 km anterior (renault.com.co / elcarrocolombiano.com) era SAE J1634, otro ciclo. "
            "Ojo: el Kwid del modelo (977 kg en vacío) no es el mismo trim que el Spring (1.045 kg). "
            "Prueba real de prensa (Chicamocha, Santander): ~190 km reales contra 298 km "
            "homologados SAE J1634; la brecha real-vs-homologado de ESTE vehículo ya se midió en "
            "campo y es grande, más allá del tipo de ciclo."),
        "autonomia_wltp": Fuente(230.0, "km", "homologacion",
            "evspecs.org, Dacia Spring 2021-2024 Electric 45, autonomía WLTP (misma plataforma)",
            "Antes 298 km SAE J1634 (renault.com.co / elcarrocolombiano.com)."),
        "bateria_util": Fuente(26.8, "kWh", "fabricante", "caribemotor.com.co", ""),
    }
    return p


# ---------------------------------------------------------------------------
# 8. Kia EV5 (versión "Light", batería estándar)
# ---------------------------------------------------------------------------

def kia_ev5_light() -> ParametrosVehiculo:
    ancho, alto = 1.875, 1.715
    area = _area(ancho, alto)
    m_vacio = 1879.0
    m_ensayo = m_vacio + DRIVER_KG

    p = ParametrosVehiculo(
        nombre="Kia EV5 Light",
        m_vacio=m_vacio, m_ensayo=m_ensayo, eps_rot=0.035,
        cd=0.28, area_frontal=area,
        crr0=0.0090, crr1=0.0,
        eta_traccion=0.88, eta_regen=0.70, frac_regen=0.85,
        p_regen_max=104_000.0, v_min_regen=5.0 / 3.6,
        p_aux=300.0,
        bateria_util=64.2, consumo_wltp=16.05, autonomia_wltp=400.0,
    )
    p.fuentes = {
        "m_vacio": Fuente(m_vacio, "kg", "estimado",
            "elcarrocolombiano.com (fuente secundaria; la ficha técnica oficial de Kia CO no publica peso)",
            "BAJA CONFIANZA por ausencia de dato en la fuente primaria."),
        "m_ensayo": Fuente(m_ensayo, "kg", "estimado", f"m_vacío + {DRIVER_KG:.0f} kg (sin PBV publicado)", ""),
        "eps_rot": Fuente(0.035, "-", "literatura", "Mismo valor que el Dolphin.", ""),
        "cd": Fuente(0.28, "-", "literatura", "Fuente secundaria (ev-database/evspecifications); no está en la ficha oficial de Kia CO",
            "PARÁMETRO A CALIBRAR."),
        "area_frontal": Fuente(area, "m^2", "estimado", f"A = {FACTOR_AREA} × 1.875 m × 1.715 m (ficha técnica oficial Kia CO, PDF)", ""),
        "crr0": Fuente(0.0090, "-", "literatura", "Mismo valor que el Dolphin.", "PARÁMETRO A CALIBRAR."),
        "eta_traccion": Fuente(0.88, "-", "literatura", "Mismo valor que el Dolphin.", "PARÁMETRO A CALIBRAR."),
        "eta_regen": Fuente(0.70, "-", "literatura", "Mismo valor que el Dolphin.", "PARÁMETRO A CALIBRAR."),
        "frac_regen": Fuente(0.85, "-", "estimado", "Mismo valor que el Dolphin.", ""),
        "p_regen_max": Fuente(104_000.0, "W", "estimado", "65% de 160 kW (ficha oficial Kia CO)", ""),
        "p_aux": Fuente(300.0, "W", "literatura", "Mismo supuesto que el Dolphin.", ""),
        "consumo_wltp": Fuente(16.05, "kWh/100km", "homologacion", "Derivado: 64.2 kWh / 400 km × 100",
            "WLTP declarado directamente en la ficha oficial de Kia Colombia — comparable 1:1 con el Dolphin. "
            "Existe también la versión 'Wind' (batería 88.1 kWh, 555 km WLTP, mismo motor de 160 kW): "
            "se puede agregar como fila adicional con el mismo criterio si el equipo la necesita."),
        "autonomia_wltp": Fuente(400.0, "km", "homologacion", "cdn.kia.com.co, ficha técnica oficial, WLTP", ""),
        "bateria_util": Fuente(64.2, "kWh", "fabricante", "cdn.kia.com.co, ficha técnica oficial", ""),
    }
    return p


# ---------------------------------------------------------------------------
# 9. MG4 Electric Urban
# ---------------------------------------------------------------------------

def mg4_electric_urban() -> ParametrosVehiculo:
    ancho, alto = 1.842, 1.549
    area = _area(ancho, alto)
    m_vacio = 1415.0
    m_ensayo = m_vacio + DRIVER_KG

    p = ParametrosVehiculo(
        nombre="MG4 Electric Urban",
        m_vacio=m_vacio, m_ensayo=m_ensayo, eps_rot=0.035,
        cd=0.28, area_frontal=area,
        crr0=0.0090, crr1=0.0,
        eta_traccion=0.88, eta_regen=0.70, frac_regen=0.85,
        p_regen_max=78_000.0, v_min_regen=5.0 / 3.6,
        p_aux=300.0,
        bateria_util=42.8, consumo_wltp=13.17, autonomia_wltp=325.0,
    )
    p.fuentes = {
        "m_vacio": Fuente(m_vacio, "kg", "fabricante", "mgcolombia.com, ficha técnica oficial MG4 EV Urban (PDF, jul. 2026)", ""),
        "m_ensayo": Fuente(m_ensayo, "kg", "estimado", f"m_vacío + {DRIVER_KG:.0f} kg (sin PBV publicado)", ""),
        "eps_rot": Fuente(0.035, "-", "literatura", "Mismo valor que el Dolphin.", ""),
        "cd": Fuente(0.28, "-", "literatura", "Cifra citada para el MG4 en general en prensa técnica; no confirmada para este trim específico",
            "PARÁMETRO A CALIBRAR."),
        "area_frontal": Fuente(area, "m^2", "estimado", f"A = {FACTOR_AREA} × 1.842 m × 1.549 m (ficha oficial, ancho sin espejos)", ""),
        "crr0": Fuente(0.0090, "-", "literatura", "Mismo valor que el Dolphin.", "PARÁMETRO A CALIBRAR."),
        "eta_traccion": Fuente(0.88, "-", "literatura", "Mismo valor que el Dolphin.", "PARÁMETRO A CALIBRAR."),
        "eta_regen": Fuente(0.70, "-", "literatura", "Mismo valor que el Dolphin.", "PARÁMETRO A CALIBRAR."),
        "frac_regen": Fuente(0.85, "-", "estimado", "Mismo valor que el Dolphin.", ""),
        "p_regen_max": Fuente(78_000.0, "W", "estimado", "65% de 120 kW (ficha oficial)", ""),
        "p_aux": Fuente(300.0, "W", "literatura", "Mismo supuesto que el Dolphin.", ""),
        "consumo_wltp": Fuente(13.17, "kWh/100km", "homologacion", "Derivado: 42.8 kWh / 325 km × 100",
            "WLTP declarado directamente en la ficha oficial de MG Colombia — comparable 1:1 con el Dolphin."),
        "autonomia_wltp": Fuente(325.0, "km", "homologacion", "mgcolombia.com, ficha técnica oficial, WLTP", ""),
        "bateria_util": Fuente(42.8, "kWh", "fabricante", "mgcolombia.com, ficha técnica oficial (química LFP)", ""),
    }
    return p


# ---------------------------------------------------------------------------
# 10. BYD Tang EV (SUV grande, 7 puestos)
# ---------------------------------------------------------------------------
# OJO de trazabilidad: la ficha de Colombia (bydauto.com.co / autoberlin.co,
# trim "GS") publica precio, autonomía (530 km WLTC) y aceleración, pero NO
# publica masa, dimensiones ni Cd — y su batería no coincide con ninguna de
# las versiones documentadas en fuentes técnicas (86.4 kWh aquí abajo daría
# ~363 km a este consumo, no 530 km), así que probablemente el trim GS lleva
# un paquete de batería mayor sin ficha pública. Ante esa falta de dato, se
# modela con la versión "Tang" 2023-2024 estándar homologada en Europa
# (km77.com), que sí trae ficha técnica completa y consistente (masa,
# dimensiones, Cd, potencia, batería y consumo/autonomía WLTP oficiales).
# Es una aproximación documentada, no el trim exacto que se vende en
# Colombia — mismo tipo de limitación que ya existe para el Seagull.

def byd_tang_gs() -> ParametrosVehiculo:
    ancho, alto = 1.950, 1.725
    area = _area(ancho, alto)
    m_vacio = 2489.0
    m_ensayo = m_vacio + DRIVER_KG

    p = ParametrosVehiculo(
        nombre="BYD Tang EV (SUV grande, 7 puestos)",
        m_vacio=m_vacio, m_ensayo=m_ensayo, eps_rot=0.035,
        cd=0.34, area_frontal=area,
        crr0=0.0090, crr1=0.0,
        eta_traccion=0.88, eta_regen=0.70, frac_regen=0.85,
        p_regen_max=247_000.0, v_min_regen=5.0 / 3.6,
        p_aux=300.0,
        bateria_util=86.4, consumo_wltp=21.6, autonomia_wltp=400.0,
    )
    p.fuentes = {
        "m_vacio": Fuente(2489.0, "kg", "fabricante",
            "km77.com, ficha técnica BYD Tang (2023-2024) estándar",
            "Es la versión europea homologada, NO el trim 'GS' que se vende en "
            "Colombia (que no publica masa). Ver nota de trazabilidad arriba."),
        "m_ensayo": Fuente(m_ensayo, "kg", "estimado",
            f"m_vacío + {DRIVER_KG:.0f} kg (sin PBV publicado)", ""),
        "eps_rot": Fuente(0.035, "-", "literatura", "Mismo valor que el Dolphin.", ""),
        "cd": Fuente(0.34, "-", "fabricante", "km77.com, 'Coeficiente Cx' de ficha técnica", ""),
        "area_frontal": Fuente(area, "m^2", "estimado",
            f"A = {FACTOR_AREA} × 1.950 m × 1.725 m (km77.com)", ""),
        "crr0": Fuente(0.0090, "-", "literatura", "Mismo valor que el Dolphin.", "PARÁMETRO A CALIBRAR."),
        "eta_traccion": Fuente(0.88, "-", "literatura", "Mismo valor que el Dolphin.", "PARÁMETRO A CALIBRAR."),
        "eta_regen": Fuente(0.70, "-", "literatura", "Mismo valor que el Dolphin.", "PARÁMETRO A CALIBRAR."),
        "frac_regen": Fuente(0.85, "-", "estimado", "Mismo valor que el Dolphin.", ""),
        "p_regen_max": Fuente(247_000.0, "W", "estimado",
            "65% de 380 kW / 517 CV (dos motores: 180 kW delantero + 200 kW trasero, km77.com)", ""),
        "p_aux": Fuente(300.0, "W", "literatura", "Mismo supuesto que el Dolphin.", ""),
        "consumo_wltp": Fuente(21.6, "kWh/100km", "homologacion",
            "Derivado: 86,4 kWh útiles / 400 km WLTP × 100 (evspecs.org/tech-specs/byd/tang/awd-86-kwh)",
            "El 23,8 publicado (km77.com, 'Combinado batería cargada') incluye pérdidas de carga "
            "y no es comparable con las otras 11 metas, que son lado batería. El trim colombiano "
            "'GS' declara 530 km WLTC con una batería no documentada, así que la comparación con "
            "la ficha de Colombia no es limpia."),
        "autonomia_wltp": Fuente(400.0, "km", "homologacion", "km77.com, autonomía WLTP", ""),
        "bateria_util": Fuente(86.4, "kWh", "fabricante", "km77.com, batería LFP (BYD Blade), capacidad nominal", ""),
    }
    return p


# ---------------------------------------------------------------------------
# 11. Kia EV9 GT-Line AWD (SUV grande, 7 puestos) — única versión que se
#     vende en Colombia
# ---------------------------------------------------------------------------

def kia_ev9_gtline() -> ParametrosVehiculo:
    ancho, alto = 1.98, 1.78
    area = _area(ancho, alto)
    m_vacio = 2654.0
    m_ensayo = m_vacio + DRIVER_KG

    p = ParametrosVehiculo(
        nombre="Kia EV9 GT-Line AWD",
        m_vacio=m_vacio, m_ensayo=m_ensayo, eps_rot=0.035,
        cd=0.28, area_frontal=area,
        crr0=0.0090, crr1=0.0,
        eta_traccion=0.88, eta_regen=0.70, frac_regen=0.85,
        p_regen_max=183_950.0, v_min_regen=5.0 / 3.6,
        p_aux=300.0,
        bateria_util=96.0, consumo_wltp=18.75, autonomia_wltp=512.0,
    )
    p.fuentes = {
        "m_vacio": Fuente(2654.0, "kg", "estimado",
            "ev-database.org, Kia EV9 99.8 kWh AWD GT-Line, peso en vacío (mercado EU)",
            "No es la ficha de Kia Colombia (que no publica masa); mismo tipo de limitación "
            "que el EV5 Light. El rango reportado entre fuentes es 2405-2664 kg según trim/año."),
        "m_ensayo": Fuente(m_ensayo, "kg", "estimado",
            f"m_vacío + {DRIVER_KG:.0f} kg (sin PBV publicado)", ""),
        "eps_rot": Fuente(0.035, "-", "literatura", "Mismo valor que el Dolphin.", ""),
        "cd": Fuente(0.28, "-", "fabricante", "Cifra oficial de Kia ampliamente reportada (ev-database.org)", ""),
        "area_frontal": Fuente(area, "m^2", "estimado",
            f"A = {FACTOR_AREA} × 1.98 m × 1.78 m (elcarrocolombiano.com, ficha Colombia)", ""),
        "crr0": Fuente(0.0090, "-", "literatura", "Mismo valor que el Dolphin.", "PARÁMETRO A CALIBRAR."),
        "eta_traccion": Fuente(0.88, "-", "literatura", "Mismo valor que el Dolphin.", "PARÁMETRO A CALIBRAR."),
        "eta_regen": Fuente(0.70, "-", "literatura", "Mismo valor que el Dolphin.", "PARÁMETRO A CALIBRAR."),
        "frac_regen": Fuente(0.85, "-", "estimado", "Mismo valor que el Dolphin.", ""),
        "p_regen_max": Fuente(183_950.0, "W", "estimado",
            "65% de 283 kW / 378 hp (dos motores PMSM, AWD, elcarrocolombiano.com)", ""),
        "p_aux": Fuente(300.0, "W", "literatura", "Mismo supuesto que el Dolphin.", ""),
        "consumo_wltp": Fuente(18.75, "kWh/100km", "homologacion",
            "Derivado: 96.0 kWh / 512 km × 100 (elcarrocolombiano.com, ficha Colombia, WLTP)",
            "La nota de prensa redondea el consumo mixto a '~20 kWh/100km'; se usa aquí el "
            "valor derivado exacto de la batería y autonomía WLTP oficiales, no el redondeo."),
        "autonomia_wltp": Fuente(512.0, "km", "homologacion",
            "elcarrocolombiano.com, ficha Colombia (única versión vendida: GT-Line 283 kW AWD 96 kWh), WLTP", ""),
        "bateria_util": Fuente(96.0, "kWh", "fabricante",
            "elcarrocolombiano.com: 99.8 kWh bruta / 96 kWh neta (útil)", ""),
    }
    return p


# ---------------------------------------------------------------------------
# Registro de la flota
# ---------------------------------------------------------------------------
# Incluye el Dolphin (de parametros.py, sin cambios) más los 9 nuevos.
# Las claves son el id que va a usar el grafo para identificar el vehículo.

def _flota():
    from parametros import byd_dolphin_449
    return {
        "byd_dolphin_449": byd_dolphin_449,
        "tesla_model_y_rwd": tesla_model_y_rwd,
        "byd_yuan_up": byd_yuan_up,
        "tesla_model_3_rwd": tesla_model_3_rwd,
        "chery_icar_03": chery_icar_03,
        "byd_seagull_dolphin_mini": byd_seagull_dolphin_mini,
        "chevrolet_spark_euv": chevrolet_spark_euv,
        "renault_kwid_etech": renault_kwid_etech,
        "kia_ev5_light": kia_ev5_light,
        "mg4_electric_urban": mg4_electric_urban,
        "byd_tang_gs": byd_tang_gs,
        "kia_ev9_gtline": kia_ev9_gtline,
    }


FLOTA = _flota()  # dict[str, callable[[], ParametrosVehiculo]]


def vehiculo(id_vehiculo: str) -> ParametrosVehiculo:
    """Devuelve una instancia fresca de ParametrosVehiculo por id de la flota."""
    try:
        return FLOTA[id_vehiculo]()
    except KeyError:
        disponibles = ", ".join(sorted(FLOTA))
        raise KeyError(f"'{id_vehiculo}' no está en la flota. Disponibles: {disponibles}")


# ---------------------------------------------------------------------------
# Clasificación por segmento (pequeño / mediano / grande)
# ---------------------------------------------------------------------------
# Criterio PROPIO por m_vacío, NO una categoría oficial de ningún fabricante
# ni de RUNT/Fenalco — sirve solo para verificar de un vistazo que la flota
# está balanceada, no entra al modelo de consumo. Umbrales elegidos a partir
# de la distribución real de la flota (hay un salto claro: 1175-1550 kg de
# "pequeño", 1772-1928 kg de "mediano", 2489-2654 kg de "grande", sin ningún
# vehículo entre 1928 y 2489 kg):
#   pequeño: m_vacío < 1600 kg
#   mediano: 1600 kg <= m_vacío < 2200 kg
#   grande:  m_vacío >= 2200 kg

def _segmento(m_vacio: float) -> str:
    if m_vacio < 1600.0:
        return "pequeño"
    if m_vacio < 2200.0:
        return "mediano"
    return "grande"


def segmentos_flota() -> dict:
    """id_vehiculo -> (segmento, m_vacio) para toda la FLOTA, calculado en vivo."""
    return {
        id_v: (_segmento(factory().m_vacio), factory().m_vacio)
        for id_v, factory in FLOTA.items()
    }


if __name__ == "__main__":
    for id_v, factory in FLOTA.items():
        p = factory()
        print(f"{id_v:28s} {p.nombre:38s} Cd·A={p.cd*p.area_frontal:5.3f} m²  "
              f"m_ensayo={p.m_ensayo:7.1f} kg  consumo_wltp={p.consumo_wltp:5.2f} kWh/100km  "
              f"segmento={_segmento(p.m_vacio)}")

    print()
    conteo = {"pequeño": 0, "mediano": 0, "grande": 0}
    for id_v, (seg, _) in segmentos_flota().items():
        conteo[seg] += 1
    print(f"Balance de flota: {conteo['pequeño']} pequeños, {conteo['mediano']} medianos, "
          f"{conteo['grande']} grandes (total {len(FLOTA)}).")
