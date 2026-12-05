#!/usr/bin/env python3
"""Gera um wrfout SINTÉTICO (pequeno) para testar os mapas sem rodar o WRF. Uso: python3 make_test_wrfout.py teste.nc"""
import sys, numpy as np
from scipy.io import netcdf_file

out = sys.argv[1] if len(sys.argv) > 1 else "wrfout_d01_teste.nc"
NT, NZ, NY, NX = 27, 30, 40, 50
f = netcdf_file(out, "w")
f.DX = 8000.0
for n, s in dict(Time=None, bottom_top=NZ, bottom_top_stag=NZ + 1, south_north=NY, south_north_stag=NY + 1,
                 west_east=NX, west_east_stag=NX + 1, DateStrLen=19).items():
    f.createDimension(n, s)
def var(name, dims, arr, typ="f"):
    v = f.createVariable(name, typ, dims); v[:] = arr; return v

times = np.array([list(f"2026-12-05_{(12 + h) % 24:02d}:00:00".replace("2026-12-05", "2026-12-05" if 12 + h < 24 else "2026-12-06" if 12 + h < 48 else "2026-12-07")) for h in range(NT)], dtype="S1")
var("Times", ("Time", "DateStrLen"), times, "c")
lat = np.linspace(-26, -18, NY)[:, None] * np.ones((1, NX)); lon = np.ones((NY, 1)) * np.linspace(-55, -45, NX)[None]
var("XLAT", ("Time", "south_north", "west_east"), np.repeat(lat[None], NT, 0)); var("XLONG", ("Time", "south_north", "west_east"), np.repeat(lon[None], NT, 0))
p_int = np.linspace(101000, 9000, NZ + 1); p = 0.5 * (p_int[1:] + p_int[:-1])
z_int = 44330 * (1 - (p_int / 101325) ** 0.1903)
tk = np.maximum(303 - 6.5 * (44330 * (1 - (p / 101325) ** 0.1903)) / 1000, 217)
theta = tk * (1e5 / p) ** 0.2857
zc = 44330 * (1 - (p / 101325) ** 0.1903)
yy, xx = np.mgrid[0:NY, 0:NX]
blob = lambda t: np.exp(-(((xx - 10 - t) / 9.0) ** 2 + ((yy - 20) / 8.0) ** 2))
def tile(a): return np.broadcast_to(a[:, None, None], (NZ, NY, NX))
for nm, arr, dims in [
    ("PHB", np.broadcast_to((9.81 * z_int)[:, None, None], (NZ + 1, NY, NX)), ("Time", "bottom_top_stag", "south_north", "west_east")),
    ("PH", np.zeros((NZ + 1, NY, NX)), ("Time", "bottom_top_stag", "south_north", "west_east")),
    ("HGT", np.zeros((NY, NX)), ("Time", "south_north", "west_east")),
    ("PB", tile(p), ("Time", "bottom_top", "south_north", "west_east")),
    ("P", np.zeros((NZ, NY, NX)), ("Time", "bottom_top", "south_north", "west_east")),
    ("T", tile(theta - 300), ("Time", "bottom_top", "south_north", "west_east")),
]:
    var(nm, dims, np.repeat(np.asarray(arr)[None], NT, 0).astype("f4"))
qv = 0.017 * np.exp(-zc / 2200)
var("QVAPOR", ("Time", "bottom_top", "south_north", "west_east"), np.repeat((tile(qv) * (0.8 + 0.4 * blob(0)))[None], NT, 0).astype("f4"))
uz = 4 + 20 * np.clip(zc / 6000, 0, 1.3); vz = 2 + 8 * np.clip(zc / 6000, 0, 1.3) - 14 * np.sin(np.pi * np.clip(zc / 1500, 0, 1))
var("U", ("Time", "bottom_top", "south_north", "west_east_stag"), np.repeat(np.broadcast_to(uz[:, None, None], (NZ, NY, NX + 1))[None], NT, 0).astype("f4"))
var("V", ("Time", "bottom_top", "south_north_stag", "west_east"), np.repeat(np.broadcast_to(vz[:, None, None], (NZ, NY + 1, NX))[None], NT, 0).astype("f4"))
var("U10", ("Time", "south_north", "west_east"), np.full((NT, NY, NX), 4.0, "f4")); var("V10", ("Time", "south_north", "west_east"), np.full((NT, NY, NX), 2.0, "f4"))
var("T2", ("Time", "south_north", "west_east"), np.full((NT, NY, NX), 302.0, "f4")); var("Q2", ("Time", "south_north", "west_east"), np.full((NT, NY, NX), 0.016, "f4"))
var("PSFC", ("Time", "south_north", "west_east"), np.full((NT, NY, NX), 100500.0, "f4"))
var("RAINC", ("Time", "south_north", "west_east"), np.zeros((NT, NY, NX), "f4"))
var("RAINNC", ("Time", "south_north", "west_east"), np.stack([(t * 1.5 * blob(t)) for t in range(NT)]).astype("f4"))
var("REFL_10CM", ("Time", "bottom_top", "south_north", "west_east"),
    np.stack([np.stack([(62 * blob(t) * np.exp(-((k - 4) / 6.0) ** 2) - 5) for k in range(NZ)]) for t in range(NT)]).astype("f4"))
f.close(); print("criado", out)
