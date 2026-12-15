#!/usr/bin/env python3
"""Precipitação acumulada (estilo METSUL). Uso: 03_plot_precip.py <dir_wrfout> <dir_saida> [--hours 12 24 48 50] [--driver ICON]"""
import argparse, glob, os, sys
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from wrfplot import Dataset, var, wrf_time, fmt, draw_map

LEVELS = [0.1, 0.25, 0.5, 1, 2.5, 5, 10, 15, 20, 25, 30, 35, 40, 45, 50,
          75, 100, 150, 200, 250, 300, 400, 500]
COLORS = ["#e6e6e6", "#c8c8c8", "#a0a0a0", "#b4c8ff", "#7f9bff", "#3f5fe6",
          "#00b4ff", "#00e0e0", "#00d68f", "#00c000", "#66e000", "#c8f000",
          "#ffff00", "#ffc800", "#ff8000", "#ff2000", "#d00000", "#d2a070",
          "#8b5a2b", "#5a3010", "#ffb0e0", "#e000e0"]

def read(path):
    ds = Dataset(path)
    out = (wrf_time(ds), var(ds, "XLONG"), var(ds, "XLAT"), var(ds, "RAINC") + var(ds, "RAINNC"))
    ds.close(); return out

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("wrfout_dir"); ap.add_argument("out_dir")
    ap.add_argument("--hours", type=int, nargs="+", default=[12, 24, 48, 50])
    ap.add_argument("--driver", default="")
    a = ap.parse_args()
    files = sorted(glob.glob(os.path.join(a.wrfout_dir, "wrfout_d01_*")))
    if len(files) < 2: sys.exit("wrfout insuficientes em " + a.wrfout_dir)
    os.makedirs(a.out_dir, exist_ok=True)
    t0, lon, lat, r0 = read(files[0]); by = {0: (t0, r0)}
    for f in files[1:]:
        t, _, _, r = read(f); by[int(round((t - t0).total_seconds() / 3600))] = (t, r)
    drv = f" ({a.driver})" if a.driver else ""
    for h in a.hours:
        if h not in by: print(f"pulando {h} h (sem arquivo)", file=sys.stderr); continue
        t1, r1 = by[h]; out = os.path.join(a.out_dir, f"precip_acum_{h:03d}h.png")
        draw_map(lon, lat, np.ma.masked_less(r1 - r0, LEVELS[0]), LEVELS, COLORS, out,
                 f"WRF 8km{drv} — IMET\nPrecipitação Acumulada — {h} horas",
                 f"Rodada: {fmt(t0)}", f"Previsão: {fmt(t0)} a {fmt(t1)}", over="#800080")
        print("ok", out)

if __name__ == "__main__":
    main()
