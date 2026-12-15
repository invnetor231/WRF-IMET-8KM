#!/usr/bin/env python3
"""NetCDF regrid do ICON (arquivos VAR__NIVEL__FFF.nc) -> formato intermediário do WPS (ICON:YYYY-MM-DD_HH).
Dispensa ungrib/Vtable. Uso: icon_to_wps.py <dir_nc> <dir_saida> <ciclo YYYYMMDDHH> [--prefix ICON]"""
import argparse, collections, datetime, glob, os, re, struct, sys
import numpy as np

try:
    from netCDF4 import Dataset
except ImportError:
    from scipy.io import netcdf_file
    def Dataset(p): return netcdf_file(p, mmap=False)

G, RD, MISSING = 9.80665, 287.04, -1.0e30
PLEVS_REQ = ("T", "U", "V", "RELHUM", "FI")
WRF_LAYERS = [(0, 10), (10, 40), (40, 100), (100, 200)]          # cm
SOIL_NAMES = ["000010", "010040", "040100", "100200"]

def es(T):
    tc = T - 273.15; return 611.2 * np.exp(17.67 * tc / (tc + 243.5))

class Store:
    """Índice dos NetCDF: (VAR, NIVEL, FFF) -> caminho; lê o único campo de dados de cada arquivo."""
    def __init__(self, d):
        self.idx = {}
        for f in glob.glob(os.path.join(d, "*__*__*.nc")):
            v, l, h = os.path.basename(f)[:-3].split("__")
            self.idx[(v, l, h)] = f
        self.grid = None
    def has(self, v, l, h): return (v, l, h) in self.idx
    def levels(self, v, h):
        return sorted(int(l) for (vv, l, hh) in self.idx if vv == v and hh == h and l != "sfc")
    def read(self, v, l, h):
        ds = Dataset(self.idx[(v, l, h)])
        lat = np.asarray(ds.variables["lat"][:], dtype=np.float64).ravel()
        lon = np.asarray(ds.variables["lon"][:], dtype=np.float64).ravel()
        name = next(n for n, x in ds.variables.items()
                    if n not in ("lat", "lon", "time", "lev", "height", "plev", "depth") and len(x.shape) >= 2)
        a = np.asarray(np.ma.filled(ds.variables[name][:], np.nan), dtype=np.float64)
        ds.close()
        a = np.squeeze(a)
        a[np.abs(a) > 1e20] = np.nan
        if lat[0] > lat[-1]: a = a[::-1]; lat = lat[::-1]
        if self.grid is None: self.grid = (lat, lon)
        return a

def fill_below_ground(levs, fields, ght=None):
    """Preenche NaN (abaixo do solo) copiando o nível acima; GHT por extrapolação hidrostática."""
    n = 0
    order = sorted(levs)                                   # topo -> base (hPa crescente)
    for i in range(1, len(order)):
        l, up = order[i], order[i - 1]
        for k, arr in fields.items():
            bad = np.isnan(arr[l])
            if bad.any():
                if k == "GHT":
                    Tm = np.nan_to_num(fields["TT"][l], nan=280.0)
                    arr[l][bad] = (arr[up] - RD * Tm * np.log(l / up) / G)[bad]
                else:
                    arr[l][bad] = arr[up][bad]
                n += int(bad.sum())
    return n

class Writer:
    def __init__(self, path): self.f = open(path, "wb")
    def _rec(self, b): self.f.write(struct.pack(">i", len(b))); self.f.write(b); self.f.write(struct.pack(">i", len(b)))
    def field(self, hdate, xfcst, name, units, desc, xlvl, a, lat, lon):
        ny, nx = a.shape
        a = np.where(np.isfinite(a), a, MISSING).astype(">f4")
        self._rec(struct.pack(">i", 5))
        self._rec(hdate.ljust(24).encode() + struct.pack(">f", xfcst) + b"ICON DWD".ljust(32) +
                  name.ljust(9).encode() + units.ljust(25).encode() + desc.ljust(46).encode() +
                  struct.pack(">f", xlvl) + struct.pack(">iii", nx, ny, 0))
        dlat = float(lat[1] - lat[0]); dlon = float(lon[1] - lon[0])
        self._rec(b"SWCORNER" + struct.pack(">fffff", float(lat[0]), float(lon[0]), dlat, dlon, 6367.470))
        self._rec(struct.pack(">i", 1))
        self._rec(a.tobytes())
    def close(self): self.f.close()

def overlap(a0, a1, b0, b1): return max(0.0, min(a1, b1) - max(a0, b0))

def soil_fields(S, h):
    """Retorna dict nome->array: ST* (K) e SM* (m3/m3) nas camadas do Noah, a partir de T_SO e W_SO do ICON."""
    out = {}
    td = sorted(int(l) for (v, l, hh) in S.idx if v == "T_SO" and hh == h and l != "sfc")
    wd = sorted(int(l) for (v, l, hh) in S.idx if v == "W_SO" and hh == h and l != "sfc")
    if td:
        T = [S.read("T_SO", str(d), h) for d in td]
        for nm, (a, b) in zip(SOIL_NAMES, WRF_LAYERS):
            mid = 0.5 * (a + b); r = T[-1]
            for i in range(len(td) - 1):
                if td[i] <= mid <= td[i + 1]:
                    w = (mid - td[i]) / (td[i + 1] - td[i]); r = T[i] * (1 - w) + T[i + 1] * w; break
            if mid < td[0]: r = T[0]
            out["ST" + nm] = r
    if wd:
        W = [S.read("W_SO", str(d), h) for d in wd]
        bounds = wd + [wd[-1] * 3 if wd[-1] > 0 else 100]
        for nm, (a, b) in zip(SOIL_NAMES, WRF_LAYERS):
            num = 0.0; den = 0.0
            for i, w in enumerate(W):
                th = bounds[i + 1] - bounds[i]
                ov = overlap(bounds[i], bounds[i + 1], a, b)
                if ov > 0 and th > 0:
                    num = num + (w / (1000.0 * th / 100.0)) * ov; den += ov
            out["SM" + nm] = np.clip(num / den, 0.0, 0.6) if den > 0 else np.full_like(W[0], np.nan)
    return out

def convert_time(S, h, cycle, outdir, prefix, fr_land, hsurf):
    t = cycle + datetime.timedelta(hours=int(h))
    hdate = t.strftime("%Y-%m-%d_%H:%M:%S"); xf = float(int(h))
    plev = None
    for v in PLEVS_REQ:
        L = set(S.levels(v, h)); plev = L if plev is None else plev & L
    plev = sorted(plev)
    if not plev: raise SystemExit(f"f{h}: sem níveis de pressão em comum (T,U,V,RELHUM,FI)")
    F = {"TT": {}, "UU": {}, "VV": {}, "RH": {}, "GHT": {}}
    for l in plev:
        F["TT"][l] = S.read("T", str(l), h); F["UU"][l] = S.read("U", str(l), h)
        F["VV"][l] = S.read("V", str(l), h); F["RH"][l] = np.clip(S.read("RELHUM", str(l), h), 0, 100)
        F["GHT"][l] = S.read("FI", str(l), h) / G
    nfill = fill_below_ground(plev, F)
    lat, lon = S.grid
    path = os.path.join(outdir, f"{prefix}:{t.strftime('%Y-%m-%d_%H')}")
    w = Writer(path)
    meta = {"TT": ("K", "Temperature"), "UU": ("m s-1", "U"), "VV": ("m s-1", "V"),
            "RH": ("%", "Relative Humidity"), "GHT": ("m", "Height")}
    for l in plev:
        for k in ("TT", "UU", "VV", "RH", "GHT"):
            w.field(hdate, xf, k, meta[k][0], meta[k][1], l * 100.0, F[k][l], lat, lon)
    sfc = 200100.0
    rd = lambda v: S.read(v, "sfc", h)
    t2, td2 = rd("T_2M"), rd("TD_2M")
    w.field(hdate, xf, "TT", "K", "2m Temperature", sfc, t2, lat, lon)
    w.field(hdate, xf, "RH", "%", "2m Relative Humidity", sfc, np.clip(100 * es(td2) / es(t2), 0, 100), lat, lon)
    w.field(hdate, xf, "UU", "m s-1", "10m U", sfc, rd("U_10M"), lat, lon)
    w.field(hdate, xf, "VV", "m s-1", "10m V", sfc, rd("V_10M"), lat, lon)
    w.field(hdate, xf, "PSFC", "Pa", "Surface Pressure", sfc, rd("PS"), lat, lon)
    w.field(hdate, xf, "PMSL", "Pa", "Sea-level Pressure", 201300.0, rd("PMSL"), lat, lon)
    skin = rd("T_G") if S.has("T_G", "sfc", h) else (S.read("T_SO", "0", h) if S.has("T_SO", "0", h) else t2)
    w.field(hdate, xf, "SKINTEMP", "K", "Skin temperature", sfc, skin, lat, lon)
    w.field(hdate, xf, "SOILHGT", "m", "Terrain height", sfc, hsurf, lat, lon)
    w.field(hdate, xf, "LANDSEA", "proprtn", "Land/Sea flag (1=land)", sfc, (fr_land > 0.5).astype(float), lat, lon)
    for k, a in soil_fields(S, h).items():
        w.field(hdate, xf, k, "K" if k.startswith("ST") else "m3 m-3", k, sfc, a, lat, lon)
    if S.has("W_SNOW", "sfc", h):
        w.field(hdate, xf, "SNOW", "kg m-2", "Water equiv. snow depth", sfc, np.nan_to_num(rd("W_SNOW"), nan=0.0), lat, lon)
    if S.has("FR_ICE", "sfc", h):
        w.field(hdate, xf, "SEAICE", "proprtn", "Sea-ice fraction", sfc, np.nan_to_num(rd("FR_ICE"), nan=0.0), lat, lon)
    w.close()
    return path, len(plev), nfill

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("nc_dir"); ap.add_argument("out_dir"); ap.add_argument("cycle")
    ap.add_argument("--prefix", default="ICON")
    a = ap.parse_args()
    cycle = datetime.datetime.strptime(a.cycle, "%Y%m%d%H")
    S = Store(a.nc_dir); os.makedirs(a.out_dir, exist_ok=True)
    hours = sorted({h for (v, l, h) in S.idx if v == "T" and h != "inv"})
    if not hours: sys.exit("nenhum campo T em " + a.nc_dir)
    fr_land = S.read("FR_LAND", "sfc", "inv"); hsurf = S.read("HSURF", "sfc", "inv")
    for h in hours:
        path, nl, nf = convert_time(S, h, cycle, a.out_dir, a.prefix, fr_land, hsurf)
        print(f"f{h}: {os.path.basename(path)} | {nl} níveis de pressão | {nf} pontos abaixo do solo preenchidos")
    print(f"num_metgrid_levels esperado em met_em: {nl + 1}")

if __name__ == "__main__":
    main()
