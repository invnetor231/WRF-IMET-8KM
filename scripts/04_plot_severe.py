#!/usr/bin/env python3
"""Parâmetros de tempo severo: CAPE (SB/ML/MU), CINH, SRH, shear, SCP, STP, refletividade simulada etc.
Uso: 04_plot_severe.py <dir_wrfout> <dir_saida> [--step 3] [--driver ICON] [--products sbcape mucape ...]"""
import argparse, glob, os, sys, time
import numpy as np
import matplotlib.pyplot as plt
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from wrfplot import Dataset, var, wrf_time, gattr, fmt, draw_map
import wrfdiag as D

def pal(name, n, lo=0.0, hi=1.0):
    return [matplotlib_hex(plt.get_cmap(name)(x)) for x in np.linspace(lo, hi, n)]
def matplotlib_hex(c): return "#%02x%02x%02x" % tuple(int(255 * v) for v in c[:3])

NWS = ["#04e9e7", "#019ff4", "#0300f4", "#02fd02", "#01c501", "#008e00", "#fdf802",
       "#e5bc00", "#fd9500", "#fd0000", "#d40000", "#bc0000", "#f800fd", "#9854c6"]
CAPE_L = [100, 250, 500, 750, 1000, 1500, 2000, 2500, 3000, 3500, 4000, 4500, 5000, 6000]

# chave: (título, níveis, cores, extend, over, under, unidade, tipo)  tipo: 'pos' mascara < níveis[0]; 'neg' mascara > níveis[-1]
PRODUCTS = {
 "sbcape":  ("CAPE de Superfície (SBCAPE)", CAPE_L, pal("turbo", 13, .08, .98), "max", "#4b0070", None, "J/kg", "pos"),
 "mlcape":  ("CAPE de Camada Mista 0–100 hPa (MLCAPE)", CAPE_L, pal("turbo", 13, .08, .98), "max", "#4b0070", None, "J/kg", "pos"),
 "mucape":  ("CAPE Mais Instável (MUCAPE)", CAPE_L, pal("turbo", 13, .08, .98), "max", "#4b0070", None, "J/kg", "pos"),
 "sbcin":   ("CINH de Superfície (SBCINH)", [-500, -300, -200, -150, -100, -75, -50, -25, -10], pal("BuPu_r", 8, 0, .85), "min", None, "#2a0040", "J/kg", "neg"),
 "mlcin":   ("CINH de Camada Mista (MLCINH)", [-500, -300, -200, -150, -100, -75, -50, -25, -10], pal("BuPu_r", 8, 0, .85), "min", None, "#2a0040", "J/kg", "neg"),
 "mucin":   ("CINH Mais Instável (MUCINH)", [-500, -300, -200, -150, -100, -75, -50, -25, -10], pal("BuPu_r", 8, 0, .85), "min", None, "#2a0040", "J/kg", "neg"),
 "sblcl":   ("Altura do NCL (parcela SB, acima do solo)", [250, 500, 750, 1000, 1250, 1500, 2000, 2500, 3000], pal("viridis", 8, 0, 1), "max", "#fde725", None, "m", "pos"),
 "srh01":   ("Helicidade Relativa à Tempestade 0–1 km (SRH)", [25, 50, 75, 100, 150, 200, 300, 400], pal("plasma", 7, .05, .95), "max", "#fcfdbf", None, "m²/s²", "pos"),
 "srh03":   ("Helicidade Relativa à Tempestade 0–3 km (SRH)", [50, 100, 150, 200, 300, 400, 500, 600], pal("plasma", 7, .05, .95), "max", "#fcfdbf", None, "m²/s²", "pos"),
 "bwd01":   ("Cisalhamento do vento 0–1 km", [5, 8, 10, 12, 15, 20, 25], pal("YlGnBu", 6, .2, 1), "max", "#081d58", None, "m/s", "pos"),
 "bwd06":   ("Cisalhamento do vento 0–6 km", [10, 15, 20, 25, 30, 35, 40, 50], pal("YlOrRd", 7, .1, 1), "max", "#400000", None, "m/s", "pos"),
 "scp":     ("SCP — Parâmetro de Supercélula (camada fixa)", [0.5, 1, 2, 4, 6, 8, 10, 12, 16, 20, 30], pal("nipy_spectral", 10, .35, .95), "max", "#ffffff", None, "", "pos"),
 "stp":     ("STP — Parâmetro de Tornado Significativo (camada fixa)", [0.25, 0.5, 1, 2, 3, 4, 5, 6, 8, 10], pal("nipy_spectral", 9, .35, .95), "max", "#ffffff", None, "", "pos"),
 "refl_comp": ("Refletividade Composta Simulada", list(range(5, 80, 5)), NWS, "max", "#fdfdfd", None, "dBZ", "pos"),
 "refl_1km":  ("Refletividade Simulada a 1 km AGL", list(range(5, 80, 5)), NWS, "max", "#fdfdfd", None, "dBZ", "pos"),
 "lapse75": ("Gradiente térmico 700–500 hPa", [5, 5.5, 6, 6.5, 7, 7.5, 8, 8.5, 9], pal("RdYlBu_r", 8, .1, 1), "max", "#67001f", None, "°C/km", "pos"),
 "pwat":    ("Água Precipitável", [10, 20, 30, 40, 50, 60, 70, 80], pal("GnBu", 7, .15, 1), "max", "#08306b", None, "mm", "pos"),
 "uh":      ("Helicidade de Updraft 2–5 km (máx. horário)", [25, 50, 75, 100, 150, 200, 300], pal("magma_r", 6, .1, 1), "max", "#000000", None, "m²/s²", "pos"),
}
MAXED = ["refl_comp", "mucape", "scp", "stp", "uh"]      # também gera o máximo do período

def load_fields(path, want_uh=True):
    ds = Dataset(path)
    t = wrf_time(ds)
    lon, lat = var(ds, "XLONG"), var(ds, "XLAT")
    pres = var(ds, "P") + var(ds, "PB")
    qv = var(ds, "QVAPOR")
    th = var(ds, "T") + 300.0
    if int(gattr(ds, "USE_THETA_M", 0)) == 1:
        th = th / (1.0 + 1.61 * qv)                       # theta_m -> theta
    T = th * (pres / 1e5) ** D.KAPPA
    ph = (var(ds, "PH") + var(ds, "PHB")) / D.G
    zagl = 0.5 * (ph[:-1] + ph[1:]) - var(ds, "HGT")[None]
    u = var(ds, "U"); v = var(ds, "V")
    u = 0.5 * (u[..., :-1] + u[..., 1:]); v = 0.5 * (v[:, :-1] + v[:, 1:])
    f = D.severe_fields(pres, T, qv, zagl, u, v, var(ds, "PSFC"), var(ds, "T2"), var(ds, "Q2"),
                        var(ds, "U10"), var(ds, "V10"), lat)
    if "REFL_10CM" in ds.variables:
        refl = var(ds, "REFL_10CM")
        f["refl_comp"] = np.nanmax(refl, axis=0)
        f["refl_1km"] = D.interp_z(zagl, refl, 1000.0)
    else:
        print("aviso: REFL_10CM ausente (do_radar_ref=1?)", file=sys.stderr)
    if want_uh and "UP_HELI_MAX" in ds.variables:
        f["uh"] = var(ds, "UP_HELI_MAX")
    ds.close()
    return t, lon, lat, f

def plot(key, lon, lat, data, t0, tv, hour, driver, out, tag=None):
    title, levels, colors, extend, over, under, unit, kind = PRODUCTS[key]
    m = np.ma.masked_invalid(data)
    m = np.ma.masked_less(m, levels[0]) if kind == "pos" else np.ma.masked_greater(m, levels[-1])
    drv = f" ({driver})" if driver else ""
    right = (f"Máximo: {fmt(t0)} a {fmt(tv)}" if tag == "max" else f"Válido: {fmt(tv)} (+{hour} h)")
    draw_map(lon, lat, m, levels, colors, out, f"WRF 8km{drv} — IMET\n{title}" + (" — MÁXIMO DO PERÍODO" if tag == "max" else ""),
             f"Rodada: {fmt(t0)}", right, over=over, under=under, extend=extend, unit=unit)

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("wrfout_dir"); ap.add_argument("out_dir")
    ap.add_argument("--step", type=int, default=3, help="intervalo em horas entre mapas")
    ap.add_argument("--driver", default="")
    ap.add_argument("--products", nargs="+", default=list(PRODUCTS))
    a = ap.parse_args()
    files = sorted(glob.glob(os.path.join(a.wrfout_dir, "wrfout_d01_*")))
    if not files: sys.exit("sem wrfout em " + a.wrfout_dir)
    os.makedirs(a.out_dir, exist_ok=True)
    ds0 = Dataset(files[0]); t0 = wrf_time(ds0); ds0.close()
    hours = {}
    for f in files:
        ds = Dataset(f); t = wrf_time(ds); ds.close()
        hours[int(round((t - t0).total_seconds() / 3600))] = f
    last = max(hours)
    sel = sorted({h for h in hours if h % a.step == 0} | {last})
    peak, tv = {}, None
    for h in sel:
        t1 = time.time()
        tv, lon, lat, fld = load_fields(hours[h])
        for k in a.products:
            if k not in fld: continue
            plot(k, lon, lat, fld[k], t0, tv, h, a.driver, os.path.join(a.out_dir, f"{k}_f{h:03d}.png"))
            if k in MAXED and h > 0:
                peak[k] = np.fmax(peak[k], fld[k]) if k in peak else np.array(fld[k])
        print(f"f{h:03d} ok ({time.time() - t1:.1f} s)", flush=True)
    for k, arr in peak.items():
        plot(k, lon, lat, arr, t0, tv, last, a.driver, os.path.join(a.out_dir, f"{k}_max_f{last:03d}.png"), tag="max")
    print("mapas severos em", a.out_dir)

if __name__ == "__main__":
    main()
