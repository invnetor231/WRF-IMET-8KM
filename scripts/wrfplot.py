"""Utilitários comuns de leitura e plot (estilo METSUL) para as saídas do WRF."""
import datetime, os, sys
import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.colors import ListedColormap, BoundaryNorm

try:
    from netCDF4 import Dataset
except ImportError:                       # fallback (somente NetCDF3)
    from scipy.io import netcdf_file
    def Dataset(p): return netcdf_file(p, mmap=False)
try:
    import cartopy.crs as ccrs, cartopy.feature as cfeature
    HAVE_CARTOPY = True
except ImportError:
    HAVE_CARTOPY = False

EXTENT = (-58.0, -45.0, -33.5, -23.5)     # lon_min, lon_max, lat_min, lat_max

def gattr(ds, name, default=None):
    try: return ds.getncattr(name)
    except Exception: return getattr(ds, name, default)

def var(ds, name, t=0):
    return np.asarray(np.ma.filled(ds.variables[name][t], np.nan), dtype=np.float64)

def wrf_time(ds):
    arr = np.asarray(np.ma.filled(ds.variables["Times"][0]))
    t = arr.item() if arr.ndim == 0 else "".join(c.decode() if isinstance(c, bytes) else str(c) for c in arr.tolist())
    if isinstance(t, bytes): t = t.decode()
    return datetime.datetime.strptime(t.strip(), "%Y-%m-%d_%H:%M:%S")

def fmt(d): return d.strftime("%d/%m/%Y %Hz")

def draw_map(lon, lat, data, levels, colors, out, title, left, right,
             over=None, under=None, extend="max", unit=""):
    """data: array (ou MaskedArray). len(colors) == len(levels)-1."""
    cmap = ListedColormap(colors)
    if over: cmap = cmap.with_extremes(over=over)
    if under: cmap = cmap.with_extremes(under=under, **({"over": over} if over else {}))
    norm = BoundaryNorm(levels, cmap.N)
    fig = plt.figure(figsize=(7.2, 5.6), dpi=120)
    if HAVE_CARTOPY:
        ax = fig.add_axes([0.07, 0.17, 0.86, 0.68], projection=ccrs.PlateCarree())
        ax.set_extent(EXTENT, crs=ccrs.PlateCarree()); kw = dict(transform=ccrs.PlateCarree())
    else:
        ax = fig.add_axes([0.07, 0.17, 0.86, 0.68])
        ax.set_xlim(EXTENT[0], EXTENT[1]); ax.set_ylim(EXTENT[2], EXTENT[3]); ax.set_aspect("equal"); kw = {}
    m = data if np.ma.isMaskedArray(data) else np.ma.masked_invalid(data)
    cs = ax.contourf(lon, lat, m, levels=levels, cmap=cmap, norm=norm, extend=extend, **kw)
    if HAVE_CARTOPY:
        try:
            ax.add_feature(cfeature.NaturalEarthFeature("cultural", "admin_0_boundary_lines_land", "10m"),
                           edgecolor="k", facecolor="none", linewidth=0.6)
            ax.add_feature(cfeature.NaturalEarthFeature("cultural", "admin_1_states_provinces_lines", "10m"),
                           edgecolor="k", facecolor="none", linewidth=0.4)
            ax.coastlines("10m", linewidth=0.6)
        except Exception as e:
            print("aviso: divisas indisponíveis:", e, file=sys.stderr)
    xs = range(int(EXTENT[0]), int(EXTENT[1]) + 1); ys = np.arange(EXTENT[2], EXTENT[3] + 0.1, 1.0)
    ax.set_xticks(list(xs)); ax.set_yticks(ys)
    ax.set_xticklabels([f"{abs(x)}W" for x in xs], fontsize=6)
    ax.set_yticklabels([f"{abs(y):.1f}S" for y in ys], fontsize=6)
    ax.set_title(title, fontsize=9, pad=6)
    fig.text(0.01, 0.965, left, fontsize=8, ha="left", va="top")
    fig.text(0.99, 0.965, right, fontsize=8, ha="right", va="top")
    cax = fig.add_axes([0.04, 0.05, 0.92, 0.035])
    cb = fig.colorbar(cs, cax=cax, orientation="horizontal", ticks=levels, spacing="uniform")
    cb.ax.set_xticklabels([f"{l:g}" for l in levels], fontsize=5.5)
    if unit: fig.text(0.985, 0.012, unit, fontsize=6.5, ha="right")
    fig.savefig(out); plt.close(fig)
