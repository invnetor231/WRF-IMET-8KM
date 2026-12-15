"""Diagnósticos de tempo severo a partir de saídas do WRF (numpy puro, vetorizado).
CAPE/CINH: parcelas SB (superfície), ML (camada mista 100 hPa) e MU (mais instável, 300 hPa),
ascensão pseudo-adiabática (Bolton 1980 + RK4) com temperatura virtual, sem carga de água.
SRH/shear/SCP/STP em camadas fixas. Hemisfério Sul: Bunkers 'left-mover' e SRH com sinal invertido."""
import numpy as np

RD, CP, G, EPS, LV = 287.04, 1004.5, 9.80665, 0.622, 2.501e6
KAPPA = RD / CP

def es(T):
    tc = T - 273.15
    return 611.2 * np.exp(17.67 * tc / (tc + 243.5))

def rs(p, T):
    e = np.minimum(es(T), 0.99 * p)
    return EPS * e / (p - e)

def tv(T, w):
    return T * (1 + w / EPS) / (1 + w)

def dewpoint(p, w):
    e = np.maximum(p * w / (EPS + w), 1e-3)
    ln = np.log(e / 611.2)
    return 243.5 * ln / (17.67 - ln) + 273.15

def t_lcl(T, Td):
    Td = np.minimum(Td, T - 1e-3)
    return 1.0 / (1.0 / (Td - 56.0) + np.log(T / Td) / 800.0) + 56.0

def theta_e(p, T, w):
    Tl = t_lcl(T, dewpoint(p, w))
    th = T * (1e5 / p) ** (0.2854 * (1 - 0.28 * w))
    return th * np.exp((3376.0 / Tl - 2.54) * w * (1 + 0.81 * w))

def _dTdp(p, T):
    r = rs(p, T)
    return (RD * T + LV * r) / (p * (CP + LV * LV * r * EPS / (RD * T * T)))

def _seg(b1, b2, d):
    """∫ max(b,0) dlnp e ∫ min(b,0) dlnp para b linear entre b1 e b2 numa camada de espessura d (em lnp)."""
    with np.errstate(divide="ignore", invalid="ignore"):
        pos = np.where((b1 >= 0) & (b2 >= 0), (b1 + b2) / 2,
              np.where((b1 <= 0) & (b2 <= 0), 0.0,
              np.where(b1 > 0, b1 * b1 / (2 * (b1 - b2)), b2 * b2 / (2 * (b2 - b1)))))
        neg = np.where((b1 <= 0) & (b2 <= 0), (b1 + b2) / 2,
              np.where((b1 >= 0) & (b2 >= 0), 0.0,
              np.where(b1 < 0, -(b1 * b1) / (2 * (b2 - b1)), -(b2 * b2) / (2 * (b1 - b2)))))
    return pos * d, neg * d

def parcel(p, T, w, p0, T0, w0, nsub=8):
    """p,T,w: perfil ambiente (n,ny,nx), p decrescente. Parcela: p0,T0,w0 (ny,nx).
    Retorna cape, cin (J/kg; cin<=0) e altura do NCL acima da base da parcela (m)."""
    Tl = t_lcl(T0, dewpoint(p0, w0))
    pl = p0 * (Tl / T0) ** (1.0 / KAPPA)
    zlcl = np.maximum((T0 - Tl) * CP / G, 0.0)
    n = p.shape[0]
    Tm, pm = Tl.copy(), pl.copy()
    b = np.zeros_like(T)
    for k in range(n):
        pk = p[k]
        dry = pk >= pl
        Tp = np.where(dry, T0 * (pk / p0) ** KAPPA, Tm)
        mo = ~dry
        if mo.any():
            h = (np.where(mo, pk, pm) - pm) / nsub
            for _ in range(nsub):
                k1 = _dTdp(pm, Tm)
                k2 = _dTdp(pm + h / 2, Tm + h / 2 * k1)
                k3 = _dTdp(pm + h / 2, Tm + h / 2 * k2)
                k4 = _dTdp(pm + h, Tm + h * k3)
                Tm = Tm + h / 6 * (k1 + 2 * k2 + 2 * k3 + k4)
                pm = pm + h
            Tp = np.where(dry, Tp, Tm)
        wp = np.where(dry, w0, rs(pk, Tp))
        b[k] = tv(Tp, wp) - tv(T[k], w[k])
    cape = np.zeros_like(p0); cin = np.zeros_like(p0); cum = np.zeros_like(p0)
    for j in range(n - 1):
        valid = p[j] <= p0 * (1 + 1e-9)
        d = np.log(p[j] / p[j + 1])
        pos, neg = _seg(b[j], b[j + 1], d)
        above = p[j + 1] < pl
        before = cum > 0
        reach = valid & above & (before | (pos > 0))
        cape += np.where(reach, pos, 0.0)
        cin += np.where(valid & ~before, neg, 0.0)
        cum += np.where(reach, pos, 0.0)
    cape *= RD; cin *= RD
    cin = np.where(cape > 0, cin, 0.0)
    return cape, cin, zlcl

def start_parcels(p, T, w, psfc, T2, q2):
    """Retorna dict {'sb','ml','mu'} -> (p0,T0,w0). Perfil já inclui o nível de superfície no índice 0."""
    out = {"sb": (psfc, T2, q2)}
    th = T * (1e5 / p) ** KAPPA
    # --- ML: média ponderada por pressão nos 100 hPa mais baixos
    ptop = psfc - 10000.0
    sw = np.zeros_like(psfc); sth = np.zeros_like(psfc); sq = np.zeros_like(psfc)
    for j in range(p.shape[0] - 1):
        hi, lo = p[j], np.maximum(p[j + 1], ptop)
        ok = lo < hi
        f = np.where(ok, (hi - lo) / (p[j] - p[j + 1]), 0.0)
        th_lo = th[j] + (th[j + 1] - th[j]) * f
        q_lo = w[j] + (w[j + 1] - w[j]) * f
        wt = np.where(ok, hi - lo, 0.0)
        sw += wt; sth += wt * 0.5 * (th[j] + th_lo); sq += wt * 0.5 * (w[j] + q_lo)
    thm, wm = sth / sw, sq / sw
    out["ml"] = (psfc, thm * (psfc / 1e5) ** KAPPA, wm)
    # --- MU: maior theta-e nos 300 hPa mais baixos
    te = theta_e(p, T, w)
    te = np.where(p >= psfc - 30000.0, te, -np.inf)
    idx = np.argmax(te, axis=0)[None]
    pick = lambda a: np.take_along_axis(a, idx, axis=0)[0]
    out["mu"] = (pick(p), pick(T), pick(w))
    return out

def interp_z(zc, f, zt):
    """Interpola f(n,ny,nx) para a altura zt (escalar), zc crescente (n,ny,nx), com limite nas pontas."""
    n = zc.shape[0]
    idx = np.clip((zc < zt).sum(axis=0), 1, n - 1)[None]
    z0 = np.take_along_axis(zc, idx - 1, 0)[0]; z1 = np.take_along_axis(zc, idx, 0)[0]
    f0 = np.take_along_axis(f, idx - 1, 0)[0];  f1 = np.take_along_axis(f, idx, 0)[0]
    a = np.clip((zt - z0) / np.maximum(z1 - z0, 1e-6), 0.0, 1.0)
    return f0 + a * (f1 - f0)

def wind_params(zagl, u, v, u10, v10, lat):
    """zagl,u,v: (n,ny,nx) níveis de massa. Retorna srh01, srh03 (m2/s2), bwd01, bwd06 (m/s)."""
    zc = np.concatenate([np.full((1,) + u10.shape, 10.0), np.maximum(zagl, 10.5)], 0)
    uu = np.concatenate([u10[None], u], 0); vv = np.concatenate([v10[None], v], 0)
    zt = np.arange(0.0, 6001.0, 250.0)
    U = np.stack([interp_z(zc, uu, z) for z in zt]); V = np.stack([interp_z(zc, vv, z) for z in zt])
    mean = lambda A, a, b: A[(zt >= a) & (zt <= b)].mean(0)
    um, vm = mean(U, 0, 6000), mean(V, 0, 6000)
    su = mean(U, 5500, 6000) - mean(U, 0, 500); sv = mean(V, 5500, 6000) - mean(V, 0, 500)
    mag = np.maximum(np.hypot(su, sv), 1e-3)
    side = np.where(lat < 0, -1.0, 1.0)                    # SH: left-mover (rotação ciclônica = horária)
    cx = um + side * 7.5 * sv / mag; cy = vm - side * 7.5 * su / mag
    def srh(top):
        m = zt <= top
        Um, Vm = U[m] - cx, V[m] - cy
        return side * ((Um[1:] * Vm[:-1] - Um[:-1] * Vm[1:]).sum(0))
    bwd = lambda top: np.hypot(interp_z(zc, uu, top) - U[0], interp_z(zc, vv, top) - V[0])
    return srh(1000.0), srh(3000.0), bwd(1000.0), bwd(6000.0)

def scp(mucape, mucin, srh03, bwd6):
    shear = np.where(bwd6 < 10, 0.0, np.minimum(bwd6 / 20.0, 1.0))
    cinterm = np.where(mucin > -40, 1.0, -40.0 / np.minimum(mucin, -1e-3))
    return np.maximum(mucape / 1000.0 * srh03 / 50.0 * shear * cinterm, 0.0)

def stp(sbcape, sblcl, sbcin, srh01, bwd6):
    lcl = np.clip((2000.0 - sblcl) / 1000.0, 0.0, 1.0)
    shear = np.where(bwd6 < 12.5, 0.0, np.minimum(bwd6 / 20.0, 1.5))
    cinterm = np.clip((200.0 + sbcin) / 150.0, 0.0, 1.0)
    return np.maximum(sbcape / 1500.0 * lcl * srh01 / 150.0 * shear * cinterm, 0.0)

def severe_fields(p, T, w, zagl, u, v, psfc, T2, q2, u10, v10, lat):
    """p,T,w,zagl,u,v: níveis de massa (nz,ny,nx); p em Pa, T em K, w em kg/kg. Retorna dict de campos 2D."""
    P = np.concatenate([psfc[None], p], 0); TT = np.concatenate([T2[None], T], 0)
    W = np.concatenate([q2[None], w], 0)
    st = start_parcels(P, TT, W, psfc, T2, q2)
    out = {}
    for key, (p0, T0, w0) in st.items():
        cape, cin, zl = parcel(P, TT, W, p0, T0, w0)
        out[key + "cape"], out[key + "cin"], out[key + "lcl"] = cape, cin, zl
    srh01, srh03, bwd01, bwd06 = wind_params(zagl, u, v, u10, v10, lat)
    out.update(srh01=srh01, srh03=srh03, bwd01=bwd01, bwd06=bwd06)
    out["scp"] = scp(out["mucape"], out["mucin"], srh03, bwd06)
    out["stp"] = stp(out["sbcape"], out["sblcl"], out["sbcin"], srh01, bwd06)
    lnp = -np.log(p)
    def at_p(f, pt): return interp_z(lnp, f, -np.log(pt))
    zc = zagl + 0.0
    out["lapse75"] = (at_p(T, 70000.0) - at_p(T, 50000.0)) / np.maximum(at_p(zc, 50000.0) - at_p(zc, 70000.0), 1.0) * 1000.0
    q = W / (1 + W)
    out["pwat"] = (0.5 * (q[:-1] + q[1:]) * (P[:-1] - P[1:])).sum(0) / G
    return out
