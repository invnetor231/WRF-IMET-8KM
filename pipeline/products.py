"""Cálculo dos 8 produtos a partir do wrfout. Todas as funções recebem o leitor `w` e o índice de tempo `t`."""
import numpy as np

G, RD, CP, LV, EPS = 9.81, 287.04, 1004.0, 2.5e6, 0.622
FT = 0.3048

# ---- Definição dos níveis do "wind shear" (ajuste aqui se quiser outra camada) ----
SHEAR_TOP_M = 6000.0          # topo da camada (m AGL)
LOW_10M = None                # None = usa U10/V10 (10 m)
LOW_1000FT_M = 1000 * FT      # 1.000 ft = 304,8 m AGL


# ---------------- leitura / utilidades ----------------
def mass_uv(w, t):
    u, v = w.get("U", t), w.get("V", t)
    return 0.5 * (u[:, :, :-1] + u[:, :, 1:]), 0.5 * (v[:, :-1, :] + v[:, 1:, :])


def heights_agl(w, t):
    z = (w.get("PH", t) + w.get("PHB", t)) / G
    zm = 0.5 * (z[:-1] + z[1:])
    return zm - w.get("HGT", t)[None]


def interp_agl(field, zagl, h):
    nz = field.shape[0]
    k1 = np.clip(np.argmax(zagl >= h, axis=0), 1, nz - 1)[None]
    k0 = k1 - 1
    z0, z1 = np.take_along_axis(zagl, k0, 0)[0], np.take_along_axis(zagl, k1, 0)[0]
    f0, f1 = np.take_along_axis(field, k0, 0)[0], np.take_along_axis(field, k1, 0)[0]
    wgt = np.clip((h - z0) / np.maximum(z1 - z0, 1e-3), 0, 1)
    return f0 + wgt * (f1 - f0)


def es_pa(tk):
    return 611.2 * np.exp(17.67 * (tk - 273.15) / (tk - 29.65))


# ---------------- produtos ----------------
def refl(w, t):
    """Refletividade simulada (dBZ): máximo na coluna (composta) de REFL_10CM."""
    return np.nanmax(w.get("REFL_10CM", t), axis=0)


def umidade(w, t):
    """Umidade relativa a 2 m (%)."""
    q, p, tk = w.get("Q2", t), w.get("PSFC", t), w.get("T2", t)
    e = q * p / (EPS + (1 - EPS) * q)
    return np.clip(100 * e / es_pa(tk), 0, 100)


def _chuva_total(w, t):
    return w.get("RAINC", t) + w.get("RAINNC", t)


def precip_janela(w, t, horas):
    """Chuva acumulada nas últimas `horas` (ou desde o início da rodada, se ainda não houver tanto)."""
    n = max(1, int(round(horas / w.dt_h)))
    t0 = max(0, t - n)
    return np.maximum(_chuva_total(w, t) - _chuva_total(w, t0), 0)


def shear(w, t, baixo_m):
    """Cisalhamento (m/s): |V(6 km) - V(nível baixo)|. baixo_m=None -> vento de 10 m."""
    u, v = mass_uv(w, t)
    z = heights_agl(w, t)
    u6, v6 = interp_agl(u, z, SHEAR_TOP_M), interp_agl(v, z, SHEAR_TOP_M)
    if baixo_m is None:
        u0, v0 = w.get("U10", t), w.get("V10", t)
    else:
        u0, v0 = interp_agl(u, z, baixo_m), interp_agl(v, z, baixo_m)
    return np.hypot(u6 - u0, v6 - v0)


def parcela_sup(w, t):
    """Parcela de superfície (1º nível do modelo). Retorna CAPE (J/kg), CIN (J/kg, <=0) e LCL (m AGL).
    Aproximação simples (sem virtual-temperature fina nem LFC iterativo)."""
    th = w.get("T", t) + 300.0
    P = w.get("P", t) + w.get("PB", t)
    tk = th * (P / 1e5) ** (RD / CP)
    qv = np.maximum(w.get("QVAPOR", t), 1e-8)
    z = heights_agl(w, t)
    nz = P.shape[0]
    p0, t0, q0 = P[0], tk[0], qv[0]
    e_hpa = np.maximum(q0 * p0 / (EPS + q0) / 100.0, 1e-3)
    ln = np.log(e_hpa / 6.112)
    td = np.minimum(243.5 * ln / (17.67 - ln) + 273.15, t0 - 0.01)
    tlcl = 1.0 / (1.0 / (td - 56.0) + np.log(t0 / td) / 800.0) + 56.0
    plcl = p0 * (tlcl / t0) ** (CP / RD)
    lcl = np.maximum(125.0 * (t0 - td), 0.0)
    tp, pp = t0.copy(), p0.copy()
    cape = np.zeros_like(p0)
    cin = np.zeros_like(p0)
    lfc = np.zeros(p0.shape, bool)
    nsub = 6
    for k in range(1, nz):
        pk = P[k]
        for s_ in range(nsub):
            pa = pp + (pk - pp) * s_ / nsub
            pb = pp + (pk - pp) * (s_ + 1) / nsub
            dry = tp * (pb / pa) ** (RD / CP)
            esat = es_pa(tp)
            rs = EPS * esat / np.maximum(pa - esat, 1.0)
            dtdp = (RD * tp + LV * rs) / (pa * (CP + LV ** 2 * rs * EPS / (RD * tp ** 2)))
            tp = np.where(pa > plcl, dry, tp + dtdp * (pb - pa))
        pp = pk
        esat = es_pa(tp)
        rsp = EPS * esat / np.maximum(pk - esat, 1.0)
        qp = np.where(pk < plcl, rsp, q0)
        b = (tp * (1 + 0.61 * qp) - tk[k] * (1 + 0.61 * qv[k])) / (tk[k] * (1 + 0.61 * qv[k]))
        dz = np.maximum(z[k] - z[k - 1], 0)
        lfc |= (b > 0) & (pk < plcl)
        cape += np.where((pk < plcl) & (pk > 10000.0), G * np.maximum(b, 0) * dz, 0.0)
        cin += np.where(~lfc & (b < 0) & (pk > 70000.0), G * b * dz, 0.0)
    return cape, cin, lcl


def _wind_levels(w, t, alturas):
    """Vento (u,v) em alturas AGL (m); 0 = vento de 10 m."""
    u, v = mass_uv(w, t)
    z = heights_agl(w, t)
    us, vs = [], []
    for h in alturas:
        if h == 0:
            us.append(w.get("U10", t)); vs.append(w.get("V10", t))
        else:
            us.append(interp_agl(u, z, h)); vs.append(interp_agl(v, z, h))
    return np.array(us), np.array(vs)


def srh_0_1km(w, t):
    """Helicidade relativa à tempestade 0-1 km (m2/s2), positiva = rotação ciclônica favorável.
    Movimento da tempestade: Bunkers (ID). Hemisfério norte = 'right-mover'; sul = 'left-mover' (sinal invertido)."""
    hm = list(range(0, 6001, 500))
    um, vm = _wind_levels(w, t, hm)
    umean, vmean = um.mean(0), vm.mean(0)            # média 0-6 km (aprox.)
    sx, sy = um[-1] - um[0], vm[-1] - vm[0]          # cisalhamento 0-6 km
    mag = np.maximum(np.hypot(sx, sy), 0.1)
    dx, dy = 7.5 * sy / mag, -7.5 * sx / mag         # desvio perpendicular p/ a direita do cisalhamento
    sul = (w.get("XLAT", 0) < 0)
    cx = np.where(sul, umean - dx, umean + dx)
    cy = np.where(sul, vmean - dy, vmean + dy)
    u1, v1 = _wind_levels(w, t, [0, 100, 200, 300, 400, 500, 600, 700, 800, 900, 1000])
    srh = np.zeros_like(cx)
    for k in range(len(u1) - 1):
        srh += (u1[k + 1] - cx) * (v1[k] - cy) - (u1[k] - cx) * (v1[k + 1] - cy)
    return np.where(sul, -srh, srh)


def stp(w, t):
    """Significant Tornado Parameter (SPC, camada fixa): sbCAPE/1500 x (2000-LCL)/1000 x SRH01/150 x shear06/20 x (200+CIN)/150.
    Índice adimensional: >=1 indica ambiente favorável a tornados significativos (EF2+). Calibrado para os EUA."""
    cape, cin, lcl = parcela_sup(w, t)
    srh = srh_0_1km(w, t)
    s06 = shear(w, t, LOW_10M)
    t_cape = cape / 1500.0
    t_lcl = np.clip((2000.0 - lcl) / 1000.0, 0.0, 1.0)
    t_srh = srh / 150.0
    t_shr = np.where(s06 < 12.5, 0.0, np.minimum(s06, 30.0) / 20.0)
    t_cin = np.clip((200.0 + cin) / 150.0, 0.0, 1.0)
    return np.maximum(t_cape * t_lcl * t_srh * t_shr * t_cin, 0.0)
