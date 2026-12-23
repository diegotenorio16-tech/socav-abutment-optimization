# -*- coding: utf-8 -*-
"""
Validación: reproducción de los ejemplos numéricos de
  A1 Basha & Babu (2010a) Georisk 4(3) - Tabla 12 (ASD del ejemplo de diseño)
  A3 Basha & Babu (2010c) J. Earthquake Eng. 14(6) - Tabla 2 y Ec. 27 (Kae pseudoestático modificado)
  A2 Basha & Babu (2010b) J. Bridge Eng. 15(2) - Fig. 4b de A3 / Ec. 43 (control numérico)
Salida: tablas CSV en resultados/ y figura de Kae.
"""
import math, os
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import motor_estribo as m

OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "resultados")
os.makedirs(OUT, exist_ok=True)
R = math.pi / 180


def basha_georisk():
    H, b, a = 6.0, 0.9, 2.4; B = a + b
    gw, g, phi, dl = 24.0, 18.0, 35.0, 17.5
    phib, gb, c, V, kh = 35.0, 19.0, 10.0, 100.0, 0.10
    Ww = 0.5 * gw * H * (B + b)
    A1, x1, y1 = b * H, a + b / 2, H / 2
    A2, x2, y2 = a * H / 2, 2 * a / 3, H / 3
    xc = (A1 * x1 + A2 * x2) / (A1 + A2); yc = (A1 * y1 + A2 * y2) / (A1 + A2)
    Qhw = kh * Ww
    Kae = float(m.kae_mo(phi, dl, kh))
    Pae = 0.5 * g * H ** 2 * Kae
    # punto de aplicación: no se indica en el artículo; se prueban H/3 y Seed-Whitman
    Ka = float(m.ka_coulomb(phi, dl, 0, 90))
    Pa = 0.5 * g * H ** 2 * Ka
    h_sw = (Pa * H / 3 + (Pae - Pa) * 0.6 * H) / Pae
    MR = Ww * xc + Pae * math.sin(dl * R) * B + V * (a + b / 2)
    MO_h3 = Pae * math.cos(dl * R) * H / 3 + Qhw * yc
    MO_sw = Pae * math.cos(dl * R) * h_sw + Qhw * yc
    Sv = Ww + V + Pae * math.sin(dl * R)
    db = 2 / 3 * phib
    Nb_tan = Sv * math.tan(db * R)
    k1cB = 2 / 3 * c * B
    Fd = Pae * math.cos(dl * R) + Qhw
    xbar = (MR - MO_sw) / Sv; e = B / 2 - xbar
    Nq, Nc, Ng = [float(v) for v in m.bearing_factors(phib)]
    # Ec. 18-19: Omega con SumH = Pae cos d + Qhw ; el artículo parece omitir Qhw
    Om19 = math.degrees(math.atan(Fd / Sv)); Om_sin_Q = math.degrees(math.atan(Pae * math.cos(dl * R) / Sv))
    def qu(Om):
        Fci = (1 - Om / 90) ** 2; Fgi = (1 - Om / phib) ** 2
        return c * Nc * Fci + 0.5 * gb * (B - 2 * e) * Ng * Fgi, Fci, Fgi
    qu19, Fci19, Fgi19 = qu(Om19)
    quQ, FciQ, FgiQ = qu(Om_sin_Q)
    qmax = Sv / B * (1 + 6 * e / B)
    rows = [
        ("Ww (kN/m)", Ww, 302.40, "Ec. Ww = 0.5 gw H (B+b)"),
        ("xc (m)", xc, 2.14, ""), ("yc (m)", yc, 2.43, ""),
        ("Qhw (kN/m)", Qhw, 30.24, "kh Ww"),
        ("Kae M-O", Kae, 99.01 / (0.5 * g * H ** 2), "Ec. 6 (phi 35, delta 17.5, kh 0.1)"),
        ("Pae (kN/m)", Pae, 99.01, ""),
        ("Sum MR (kN.m/m)", MR, 1029.09, "Ec. 10"),
        ("Sum MO, h=H/3 (kN.m/m)", MO_h3, 287.09, "h no definido en el artículo"),
        ("Sum MO, h Seed-Whitman", MO_sw, 287.09, "Pa a H/3 + dPae a 0.6H"),
        ("FSot (h Seed-Whitman)", MR / MO_sw, 3.58, ""),
        ("Sum v (kN/m)", Sv, 432.17, "Ww+V+Pae sin d"),
        ("Nb tan db (kN/m)", Nb_tan, 186.42, "db = 2/3 phib"),
        ("k1 c B (kN/m)", k1cB, 198.00, "2/3*10*3.3 = 22; la tabla trae 198 (incoherente)"),
        ("Sum Fd (kN/m)", Fd, 124.66, "Pae cos d + Qhw"),
        ("FSsli con k1cB=22", (Nb_tan + k1cB) / Fd, 3.08, ""),
        ("FSsli con k1cB=198 (tabla)", (Nb_tan + 198.0) / Fd, 3.08, ""),
        ("x barra (m)", xbar, 1.72, ""), ("e (m)", e, -0.07, ""),
        ("Nc", Nc, 46.12, ""), ("Nq", Nq, 33.30, ""), ("Ngamma", Ng, 48.03, ""),
        ("Fci (Omega con Qhw, Ec.19)", Fci19, 0.75, ""), ("Fgi (Omega con Qhw)", Fgi19, 0.42, ""),
        ("Fci (Omega sin Qhw)", FciQ, 0.75, ""), ("Fgi (Omega sin Qhw)", FgiQ, 0.42, ""),
        ("qu (Omega sin Qhw) (kPa)", quQ, 975.55, ""), ("qu (Omega con Qhw) (kPa)", qu19, 975.55, ""),
        ("qmax (kPa)", qmax, 115.03, "Ec. 15b"),
        ("FSb (Omega sin Qhw)", quQ / qmax, 8.48, ""),
    ]
    df = pd.DataFrame(rows, columns=["magnitud", "calculado", "articulo", "nota"])
    df["dif_%"] = 100 * (df["calculado"] - df["articulo"]) / df["articulo"].abs()
    df.to_csv(os.path.join(OUT, "V1_Basha2010a_Georisk_Tabla12.csv"), index=False, encoding="utf-8-sig")
    return df


def basha_psm():
    phi_peak, phi_res = 50.0, 35.0
    # 1) plano crítico de la 2da superficie: phi_peak, delta = phi_peak/2, f*kh = 0.42 (A3 p.879)
    K2, a_cri, tT = m.kae_psm_max(0.42, phi_peak, phi_peak / 2, f=1.0, H_lambda=0.3)
    # control Ec.43 vs integración numérica
    q43 = m.qh_cgd_norm(52.0, 0.45, 0.2, 1.0, 0.3); qnum = m.qh_cgd_norm_num(52.0, 0.45, 0.2, 1.0, 0.3)
    q43b = m.qh_cgd_norm(52.0, 0.45, 0.2, 1.6, 0.3); qnumb = m.qh_cgd_norm_num(52.0, 0.45, 0.2, 1.6, 0.3)
    khs = np.round(np.arange(0.1, 1.01, 0.1), 2)
    tab_mo = [0.31, 0.38, 0.47, 0.60, 0.77, 1.05, 1.95, np.nan, np.nan, np.nan]
    tab_jra = [0.30, 0.38, 0.46, 0.54, 0.62, 0.70, 0.79, 0.87, 0.95, 1.03]
    tab = {1.0: [0.30, 0.36, 0.43, 0.50, 0.57, 0.63, 0.70, 0.77, 0.84, 0.90],
           1.2: [0.31, 0.38, 0.45, 0.53, 0.60, 0.68, 0.75, 0.82, 0.90, 0.97],
           1.4: [0.32, 0.40, 0.48, 0.56, 0.64, 0.72, 0.80, 0.88, 0.96, 1.04],
           1.6: [0.32, 0.41, 0.50, 0.59, 0.67, 0.76, 0.85, 0.93, 1.02, 1.11],
           1.8: [0.33, 0.43, 0.52, 0.61, 0.71, 0.80, 0.90, 0.99, 1.08, 1.18],
           2.0: [0.34, 0.44, 0.54, 0.64, 0.74, 0.84, 0.94, 1.05, 1.15, 1.25]}
    # plano crítico por cada f: condición f*kh = 0.42 (A3 p.879), phi_peak, delta = phi_peak/2
    planos = {f: m.kae_psm_max(0.42 / f, phi_peak, phi_peak / 2, f, 0.3)[1:] for f in tab}
    rows = []
    for i, kh in enumerate(khs):
        r = dict(kh=kh)
        mo = float(m.kae_mo(phi_res, phi_res / 2, kh)) if math.degrees(math.atan(kh)) < phi_res else np.nan
        r.update(MO_calc=mo, MO_art=tab_mo[i], JRA_calc=0.22 + 0.81 * kh, JRA_art=tab_jra[i])
        for f, vals in tab.items():
            ac, tc = planos[f]
            r[f"PSM_f{f}_calc"] = float(m.kae_psm(ac, tc, kh, phi_res, phi_res / 2, f, 0.3))
            r[f"PSM_f{f}_52_045"] = float(m.kae_psm(52.0, 0.45, kh, phi_res, phi_res / 2, f, 0.3))
            r[f"PSM_f{f}_art"] = vals[i]
        r["Ec27_0.22+0.68kh"] = 0.22 + 0.68 * kh
        rows.append(r)
    df = pd.DataFrame(rows)
    df.to_csv(os.path.join(OUT, "V2_Basha2010c_Tabla2_Kae.csv"), index=False, encoding="utf-8-sig")
    # Fig. 4b: kh = 0.2, f = 1, H/lambda 0.2-0.5 (articulo 0.373 -> 0.34)
    fig4b = []
    for hl in (0.2, 0.3, 0.4, 0.5):
        Kc, ac, tc = m.kae_psm_max(0.42, phi_peak, phi_peak / 2, 1.0, hl)
        fig4b.append(dict(H_lambda=hl, alpha_cri=ac, tT=tc,
                          Kae=float(m.kae_psm(ac, tc, 0.2, phi_res, phi_res / 2, 1.0, hl))))
    f4 = pd.DataFrame(fig4b); f4.to_csv(os.path.join(OUT, "V3_Basha2010c_Fig4b.csv"), index=False)
    # figura
    fig, ax = plt.subplots(figsize=(6.4, 4.4))
    ax.plot(df.kh, df.MO_calc, "s-", label="M-O (calculado)")
    ax.plot(df.kh, df.MO_art, "s", mfc="none", ms=9, label="M-O (Tabla 2)")
    ax.plot(df.kh, df["PSM_f1.0_calc"], "o-", label="Pseudoestático modificado f=1 (calculado)")
    ax.plot(df.kh, df["PSM_f1.0_art"], "o", mfc="none", ms=9, label="Pseudoestático mod. f=1 (Tabla 2)")
    ax.plot(df.kh, df["PSM_f2.0_calc"], "^-", label="f=2 (calculado)")
    ax.plot(df.kh, df["PSM_f2.0_art"], "^", mfc="none", ms=9, label="f=2 (Tabla 2)")
    ax.set_xlabel("kh"); ax.set_ylabel("Kae"); ax.set_ylim(0, 2); ax.grid(alpha=.3); ax.legend(fontsize=7)
    ax.set_title("Validación: Basha & Sivakumar Babu (2010c), Tabla 2")
    fig.tight_layout(); fig.savefig(os.path.join(OUT, "fig_V2_validacion_Kae.png"), dpi=160); plt.close(fig)
    return df, dict(alpha_cri=a_cri, tT=tT, Kae_042=K2, q43=q43, qnum=qnum, q43_f16=q43b, qnum_f16=qnumb), f4


if __name__ == "__main__":
    pd.set_option("display.width", 200)
    d1 = basha_georisk(); print(d1.round(3).to_string())
    d2, info, f4 = basha_psm()
    print(info); print(f4.round(3))
    print(d2.round(3).to_string())
