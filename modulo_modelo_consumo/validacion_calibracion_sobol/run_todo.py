"""
run_todo.py — Corre los cinco pasos del frente "modelo de consumo" y deja
resultados en resultados/ (CSV) y figuras/ (PNG).

    python run_todo.py
"""

import os
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

from parametros import byd_dolphin_449, densidad_ciudad, RHO_WLTP
from modelo import consumo_traza
from ciclos import wltc_3b, wltc_urbano, FASES_WLTC, perfil_pendiente_sintetico
import validacion as val
import calibracion as cal
import sensibilidad as sen

AQUI = os.path.dirname(os.path.abspath(__file__))
RES = os.path.join(AQUI, "resultados")
FIG = os.path.join(AQUI, "figuras")
os.makedirs(RES, exist_ok=True)
os.makedirs(FIG, exist_ok=True)

plt.rcParams.update({"figure.dpi": 130, "font.size": 9,
                     "axes.grid": True, "grid.alpha": 0.3,
                     "axes.spines.top": False, "axes.spines.right": False})


def paso_3_validacion():
    print("\n\n##### PASO 3 — VALIDACIÓN #####\n")
    v = val.validar()
    params = v["params"]
    v["por_fase"].to_csv(os.path.join(RES, "validacion_por_fase.csv"), index=False)
    alt = val.sensibilidad_altitud()
    alt.to_csv(os.path.join(RES, "efecto_altitud.csv"), index=False)
    print("\nEFECTO DE LA ALTITUD (mismo ciclo):")
    print(alt.to_string(index=False))

    ciclo = wltc_3b()
    r = v["resultado"]
    fig, ax = plt.subplots(3, 1, figsize=(9, 7), sharex=True)
    ax[0].plot(ciclo.t_s, ciclo.v_kmh, lw=0.8, color="#1f3b57")
    ax[0].set_ylabel("velocidad\n[km/h]")
    ax[0].set_title(f"WLTC clase 3b — {params.nombre}")
    ax[1].plot(r.detalle.t_s, r.detalle.P_bateria_W / 1000, lw=0.6, color="#b4432e")
    ax[1].axhline(0, color="k", lw=0.5)
    ax[1].set_ylabel("potencia de\nbatería [kW]")
    ax[2].plot(r.detalle.t_s, np.cumsum(r.detalle.P_bateria_W) / 3.6e6,
               lw=1.0, color="#2c6e49")
    ax[2].set_ylabel("energía\nacumulada [kWh]")
    ax[2].set_xlabel("tiempo [s]")
    for a in ax:
        for (i0, i1), n in zip([[0, 589], [590, 1022], [1023, 1477], [1478, 1800]],
                               FASES_WLTC):
            a.axvspan(i0, i1, alpha=0.06,
                      color=["#888", "#4a7", "#47a", "#a74"][FASES_WLTC.index(n)])
    fig.tight_layout()
    fig.savefig(os.path.join(FIG, "01_validacion_wltc.png"))
    plt.close(fig)

    # consumo por fase vs declarado
    fig, ax = plt.subplots(figsize=(6, 3.4))
    pf = v["por_fase"]
    ax.bar(pf.fase, pf.consumo, color="#4a7ba7")
    ax.axhline(params.consumo_wltp, color="#b4432e", ls="--",
               label=f"declarado WLTP combinado ({params.consumo_wltp})")
    ax.axhline(v["consumo_estimado"], color="#2c6e49", ls=":",
               label=f"modelo combinado ({v['consumo_estimado']:.2f})")
    ax.set_ylabel("consumo [kWh/100km]")
    ax.set_title("Consumo por fase del WLTC")
    ax.legend(fontsize=7)
    fig.tight_layout()
    fig.savefig(os.path.join(FIG, "02_consumo_por_fase.png"))
    plt.close(fig)
    return v


def desglose_pendiente():
    """Cómo se reparte la energía según la pendiente: el argumento de la tesis."""
    print("\n\n##### DESGLOSE POR PENDIENTE #####\n")
    params = byd_dolphin_449()
    ciclo = wltc_urbano()
    v = ciclo.v_kmh.values
    rho = densidad_ciudad("bogota")

    filas = []
    for pct in [0, 2, 4, 6, 8, 10, -6]:
        theta = np.arctan(np.full(len(v), pct) / 100.0)
        r = consumo_traza(v, params, pendiente_rad=theta, rho=rho)
        t = r.totales
        filas.append(dict(
            pendiente_pct=pct, consumo=r.consumo,
            rodadura=t["E_rodadura_kWh"], aero=t["E_aero_kWh"],
            gravedad=t["E_gravedad_pos_kWh"] + t["E_gravedad_neg_kWh"],
            inercia=t["E_inercia_pos_kWh"], regenerada=-t["E_regenerada_kWh"],
            aux=t["E_aux_kWh"], recuperacion_pct=t["recuperacion_pct"]))
    df = pd.DataFrame(filas)
    df.to_csv(os.path.join(RES, "desglose_por_pendiente.csv"), index=False)
    print(df.to_string(index=False, float_format=lambda x: f"{x:.3f}"))

    plano = df[df.pendiente_pct == 0].iloc[0]
    seis = df[df.pendiente_pct == 6].iloc[0]
    print(f"\nEn plano el consumo es {plano.consumo:.1f} kWh/100km; al 6% sube a "
          f"{seis.consumo:.1f} ({seis.consumo/plano.consumo:.1f}x).")
    print("El término gravitacional pasa de 0 a ser el dominante. Ésa es la "
          "razón por la que un ruteo por distancia u por tiempo no sirve en Bogotá.")

    fig, ax = plt.subplots(1, 2, figsize=(10, 3.8))
    d = df[df.pendiente_pct >= 0]
    abajo = np.zeros(len(d))
    for col, color in [("rodadura", "#7a9e9f"), ("aero", "#4a7ba7"),
                       ("gravedad", "#b4432e"), ("inercia", "#e2a03f"),
                       ("aux", "#999")]:
        ax[0].bar(d.pendiente_pct, d[col], bottom=abajo, label=col,
                  width=1.4, color=color)
        abajo = abajo + d[col].values
    ax[0].bar(d.pendiente_pct, d.regenerada, label="regenerada", width=1.4,
              color="#2c6e49")
    ax[0].set_xlabel("pendiente [%]")
    ax[0].set_ylabel("energía en la rueda [kWh]")
    ax[0].set_title("Reparto de la energía (ciclo urbano WLTC, Bogotá)")
    ax[0].legend(fontsize=7, ncol=2)

    ax[1].plot(d.pendiente_pct, d.consumo, "o-", color="#b4432e")
    ax[1].set_xlabel("pendiente [%]")
    ax[1].set_ylabel("consumo [kWh/100km]")
    ax[1].set_title("Consumo vs. pendiente")
    fig.tight_layout()
    fig.savefig(os.path.join(FIG, "03_desglose_pendiente.png"))
    plt.close(fig)
    return df


def paso_4_calibracion():
    print("\n\n##### PASO 4 — CALIBRACIÓN (prueba de identificabilidad) #####\n")
    out = cal.demo_sintetico(n_viajes=25)
    for etiqueta, o in out.items():
        nombre = etiqueta.replace(" ", "_").replace("=", "")
        o["tabla"].to_csv(os.path.join(RES, f"calibracion_{nombre}.csv"), index=False)
    return out


def paso_5_sensibilidad():
    print("\n\n##### PASO 5 — SENSIBILIDAD #####\n")
    tablas = {}
    for esc in sen.ESCENARIOS:
        out = sen.sobol_escenario(esc, N=512)
        out["tabla"].to_csv(os.path.join(RES, f"sobol_{esc}.csv"), index=False)
        tablas[esc] = out
        print()

    ref, tor = sen.tornado_oat()
    tor.to_csv(os.path.join(RES, "tornado_subida6pct.csv"), index=False)
    print("=" * 78)
    print(f"TORNADO (un parámetro a la vez) — referencia {ref:.2f} kWh/100km")
    print("=" * 78)
    print(tor.to_string(index=False, float_format=lambda v: f"{v:.2f}"))

    # figura Sobol
    fig, ax = plt.subplots(1, len(tablas), figsize=(11, 3.4), sharey=True)
    for a, (esc, out) in zip(np.atleast_1d(ax), tablas.items()):
        t = out["tabla"].sort_values("ST")
        a.barh(t.parametro, t.ST, color="#4a7ba7")
        a.set_title(f"{esc}\n({out['resumen']['media']:.1f} kWh/100km, "
                    f"±{out['resumen']['rango_relativo_pct']:.0f}%)", fontsize=8)
        a.set_xlabel("índice total ST")
    fig.suptitle("Sobol: qué parámetro explica la incertidumbre del consumo",
                 fontsize=10)
    fig.tight_layout()
    fig.savefig(os.path.join(FIG, "04_sobol.png"))
    plt.close(fig)

    # figura tornado
    fig, a = plt.subplots(figsize=(6, 3.2))
    t = tor.sort_values("amplitud_pct")
    a.barh(t.parametro, t.amplitud_pct, color="#b4432e")
    a.set_xlabel("cambio en el consumo al mover el parámetro de extremo a extremo [%]")
    a.set_title("Tornado — escenario de subida al 6%")
    fig.tight_layout()
    fig.savefig(os.path.join(FIG, "05_tornado.png"))
    plt.close(fig)

    # robustez de ruteo
    print()
    rob = {}
    fig, axs = plt.subplots(1, len(sen.PARES_DE_RUTAS), figsize=(10, 3.6))
    for a, par in zip(np.atleast_1d(axs), sen.PARES_DE_RUTAS):
        out = sen.robustez_ruteo(n=12_000, par=par)
        print()
        rob[par] = out
        d = (out["E_larga"] - out["E_corta"]) * 1000
        a.hist(d, bins=60, color="#4a7ba7")
        a.axvline(0, color="#b4432e", lw=1.5)
        a.set_xlabel("energía(ruta B) − energía(ruta A)  [Wh]")
        a.set_title(f"{par}\nP(A mejor) = {out['resumen']['p_gana_corta']*100:.0f}%",
                    fontsize=8)
        pd.DataFrame([out["resumen"]]).to_csv(
            os.path.join(RES, f"robustez_{par}.csv"), index=False)
        out["influencia"].to_csv(
            os.path.join(RES, f"robustez_influencia_{par}.csv"), index=False)
    fig.suptitle("¿La incertidumbre de los parámetros cambia la ruta elegida?",
                 fontsize=10)
    fig.tight_layout()
    fig.savefig(os.path.join(FIG, "06_robustez_rutas.png"))
    plt.close(fig)
    return tablas, tor, rob


if __name__ == "__main__":
    p = byd_dolphin_449()
    print("##### PASOS 1 y 2 — MODELO Y PARÁMETROS #####\n")
    print(p.resumen())
    pd.DataFrame([{**{"parametro": k}, **v.__dict__} for k, v in p.fuentes.items()]) \
        .to_csv(os.path.join(RES, "parametros_con_fuente.csv"), index=False)

    paso_3_validacion()
    desglose_pendiente()
    paso_4_calibracion()
    paso_5_sensibilidad()

    print("\n\nListo. CSV en resultados/, figuras en figuras/")
