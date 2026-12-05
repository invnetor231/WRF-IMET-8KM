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


def sbcape(w, t):
    """CAPE aproximado (J/kg) de uma parcela de superfície (1º nível do modelo), sem CIN/LFC."""
    th = w.get("T", t) + 300.0
    P = w.get("P", t) + w.get("PB", t)
    tk = th * (P / 1e5) ** (RD / CP)
    qv = np.maximum(w.get("QVAPOR", t), 1e-8)
    z = heights_agl(w, t)
    nz = P.shape[0]
    p0, t0, q0 = P[0], tk[0], qv[0]
    e_hpa = np.maximum(q0 * p0 / (EPS + q0) / 100.0, 1e-3)
    ln = np.log(e_hpa / 6.112)
    td = 243.5 * ln / (17.67 - ln) + 273.15
    td = np.minimum(td, t0 - 0.01)
    tlcl = 1.0 / (1.0 / (td - 56.0) + np.log(t0 / td) / 800.0) + 56.0
    plcl = p0 * (tlcl / t0) ** (CP / RD)
    tp, pp = t0.copy(), p0.copy()
    cape = np.zeros_like(p0)
    nsub = 6
    for k in range(1, nz):
        pk = P[k]
        for s in range(nsub):
            pa = pp + (pk - pp) * s / nsub
            pb = pp + (pk - pp) * (s + 1) / nsub
            dry = tp * (pb / pa) ** (RD / CP)
            esat = es_pa(tp)
            rs = EPS * esat / np.maximum(pa - esat, 1.0)
            dtdp = (RD * tp + LV * rs) / (pa * (CP + LV ** 2 * rs * EPS / (RD * tp ** 2)))
            moist = tp + dtdp * (pb - pa)
            tp = np.where(pa > plcl, dry, moist)
        pp = pk
        esat = es_pa(tp)
        rsp = EPS * esat / np.maximum(pk - esat, 1.0)
        qp = np.where(pk < plcl, rsp, q0)
        tvp = tp * (1 + 0.61 * qp)
        tve = tk[k] * (1 + 0.61 * qv[k])
        b = (tvp - tve) / tve
        dz = np.maximum(z[k] - z[k - 1], 0)
        cape += np.where((pk < plcl) & (pk > 10000.0), G * np.maximum(b, 0) * dz, 0.0)
    return cape


def spc(w, t):
    """Risco convectivo ESTILO SPC (experimental): categorias 1..6 = TSTM, MRGL, SLGT, ENH, MDT, HIGH.
    Baseado em CAPE (superfície) x cisalhamento 0-6 km. NÃO é o outlook oficial do SPC."""
    cape = sbcape(w, t)
    s06 = shear(w, t, LOW_10M)
    idx = cape * s06
    ok = (cape >= 500) & (s06 >= 10)
    cat = np.zeros(cape.shape, np.float32)
    cat[cape >= 100] = 1
    for val, lim in ((2, 5000), (3, 10000), (4, 20000), (5, 35000), (6, 50000)):
        cat[ok & (idx >= lim)] = val
    return cat
