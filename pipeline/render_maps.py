#!/usr/bin/env python3
"""wrfout_d01_* -> PNGs (8 produtos x horas) + GIFs + manifest.json
Uso: python3 render_maps.py --wrfout /caminho/wrfout_d01_... --out out [--gif] [--init 2026-12-05T12:00:00Z]"""
import argparse, datetime as dt, glob, json, os, sys
import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.colors import BoundaryNorm, LinearSegmentedColormap, ListedColormap

sys.path.insert(0, os.path.dirname(__file__))
import products as P

try:
    import cartopy.crs as ccrs
    import cartopy.feature as cfeature
    HAVE_CARTOPY = True
except Exception:
    HAVE_CARTOPY = False


# ---------------- leitor ----------------
class WRF:
    def __init__(self, path):
        try:
            from netCDF4 import Dataset
            self.ds = Dataset(path)
        except ImportError:
            from scipy.io import netcdf_file
            self.ds = netcdf_file(path, "r", mmap=True)
        self.v = self.ds.variables
        raw = np.ma.getdata(self.v["Times"][:])
        self.times = [dt.datetime.strptime(b"".join(bytes(c) for c in row).decode(), "%Y-%m-%d_%H:%M:%S") for row in raw]
        self.dt_h = (self.times[1] - self.times[0]).total_seconds() / 3600 if len(self.times) > 1 else 1.0

    def get(self, name, t=None):
        a = self.v[name][0 if t is None else t]
        a = np.ma.filled(a, np.nan) if hasattr(a, "filled") else a
        return np.array(a, dtype=np.float32)


# ---------------- estilos ----------------
def sample(colors, n):
    return list(LinearSegmentedColormap.from_list("c", colors)(np.linspace(0, 1, n)))

PRECIP = ["#bfe9ff", "#4fc3f7", "#1e88e5", "#2e7d32", "#fdd835", "#fb8c00", "#e53935", "#8e24aa", "#4a148c"]
REFL_COLORS = ["#04e9e7", "#019ff4", "#0300f4", "#02fd02", "#01c501", "#008e00", "#fdf802",
               "#e5bc00", "#fd9500", "#fd0000", "#d40000", "#bc0000", "#f800fd", "#9854c6"]
SPC_COLORS = ["#c1e9c1", "#66c57d", "#f6f67b", "#e6a13c", "#e64b4b", "#ff66ff"]
SPC_LABELS = ["TSTM", "MRGL", "SLGT", "ENH", "MDT", "HIGH"]

def lv(lst):
    return dict(levels=lst, colors=sample(PRECIP, len(lst) - 1))

PRODUCTS = [
    dict(id="spc", nome="SPC", un="Risco convectivo (estilo SPC, experimental)", fn=P.spc,
         levels=[0.5, 1.5, 2.5, 3.5, 4.5, 5.5, 6.5], colors=SPC_COLORS, ticklabels=SPC_LABELS, mask_below=0.5),
    dict(id="refl", nome="Refletividade simulada", un="dBZ", fn=P.refl,
         levels=list(range(5, 80, 5)), colors=REFL_COLORS),
    dict(id="umid", nome="Umidade", un="Umidade relativa a 2 m (%)", fn=P.umidade,
         levels=list(range(0, 101, 10)), colors=sample(["#8c510a", "#d8b365", "#f6e8c3", "#c7eae5", "#5ab4ac", "#01665e"], 10)),
    dict(id="prec1h", nome="Precipitação", un="Chuva na última hora (mm)", fn=lambda w, t: P.precip_janela(w, t, 1),
         **lv([0.1, 0.5, 1, 2, 4, 6, 8, 10, 15, 20, 30, 50])),
    dict(id="prec3h", nome="Precipitação 3H", un="Chuva acumulada em 3 h (mm)", fn=lambda w, t: P.precip_janela(w, t, 3),
         **lv([0.5, 1, 2.5, 5, 10, 15, 20, 30, 40, 60, 80, 100])),
    dict(id="prec24h", nome="Precipitação 24H", un="Chuva acumulada em 24 h (mm)", fn=lambda w, t: P.precip_janela(w, t, 24),
         **lv([1, 5, 10, 20, 30, 50, 75, 100, 150, 200, 300])),
    dict(id="shear10m", nome="Wind shear (10 m)", un="|V(6 km) − V(10 m)|  (m/s)", fn=lambda w, t: P.shear(w, t, P.LOW_10M),
         levels=list(range(0, 44, 4)), colors=sample(["#1b2a49", "#2563eb", "#22d3ee", "#4ade80", "#facc15", "#f97316", "#dc2626", "#a21caf"], 10)),
    dict(id="shear1000ft", nome="Wind shear (1.000 ft)", un="|V(6 km) − V(1.000 ft)|  (m/s)", fn=lambda w, t: P.shear(w, t, P.LOW_1000FT_M),
         levels=list(range(0, 44, 4)), colors=sample(["#1b2a49", "#2563eb", "#22d3ee", "#4ade80", "#facc15", "#f97316", "#dc2626", "#a21caf"], 10)),
]


# ---------------- plot ----------------
def make_png(path, lon, lat, data, spec, titulo, sub):
    fig = plt.figure(figsize=(7.2, 7.6), dpi=120, facecolor="#0b1220")
    if HAVE_CARTOPY:
        ax = fig.add_axes([0.04, 0.17, 0.92, 0.70], projection=ccrs.PlateCarree())
        kw = dict(transform=ccrs.PlateCarree())
    else:
        ax = fig.add_axes([0.08, 0.17, 0.88, 0.70])
        ax.set_aspect(1 / np.cos(np.deg2rad(float(np.mean(lat)))))
        kw = {}
    ax.set_facecolor("#0f1a2e")
    cmap = ListedColormap(spec["colors"])
    cmap.set_over(spec["colors"][-1])
    cmap.set_under((0, 0, 0, 0))
    norm = BoundaryNorm(spec["levels"], cmap.N)
    d = np.where(np.isfinite(data), data, np.nan)
    if "mask_below" in spec:
        d = np.where(d < spec["mask_below"], np.nan, d)
    mesh = ax.pcolormesh(lon, lat, d, cmap=cmap, norm=norm, shading="auto", rasterized=True, **kw)
    ax.set_extent([lon.min(), lon.max(), lat.min(), lat.max()], **({"crs": ccrs.PlateCarree()} if HAVE_CARTOPY else {})) if HAVE_CARTOPY else (ax.set_xlim(lon.min(), lon.max()), ax.set_ylim(lat.min(), lat.max()))
    if HAVE_CARTOPY:
        try:
            ax.add_feature(cfeature.COASTLINE.with_scale("50m"), edgecolor="#e8eefc", linewidth=0.6)
            ax.add_feature(cfeature.BORDERS.with_scale("50m"), edgecolor="#e8eefc", linewidth=0.5)
            ax.add_feature(cfeature.NaturalEarthFeature("cultural", "admin_1_states_provinces_lines", "50m", facecolor="none"),
                           edgecolor="#9fb3d9", linewidth=0.35)
        except Exception as e:  # sem rede para baixar o Natural Earth
            print("aviso: sem contornos:", e)
        gl = ax.gridlines(draw_labels=True, linewidth=0.3, color="#4b5d80", alpha=0.7)
        gl.top_labels = gl.right_labels = False
        gl.xlabel_style = gl.ylabel_style = dict(color="#8ea0c4", size=7)
    else:
        ax.grid(color="#4b5d80", linewidth=0.3)
        ax.tick_params(colors="#8ea0c4", labelsize=7)
    cax = fig.add_axes([0.10, 0.10, 0.80, 0.025])
    cb = fig.colorbar(mesh, cax=cax, orientation="horizontal", extend="max" if "ticklabels" not in spec else "neither")
    cb.ax.tick_params(colors="#e8eefc", labelsize=7)
    cb.outline.set_edgecolor("#4b5d80")
    if "ticklabels" in spec:
        cb.set_ticks(range(1, len(spec["ticklabels"]) + 1)); cb.set_ticklabels(spec["ticklabels"])
    else:
        step = max(1, len(spec["levels"]) // 10)
        cb.set_ticks(spec["levels"][::step])
    cb.set_label(spec["un"], color="#e8eefc", size=8)
    fig.text(0.04, 0.955, titulo, color="#ffffff", size=13, weight="bold", va="center")
    fig.text(0.04, 0.915, sub, color="#8ea0c4", size=8, va="center")
    fig.text(0.96, 0.03, "WRF-IMET 8 km · GFS 0.25°", color="#5f7299", size=6.5, ha="right")
    fig.savefig(path, facecolor=fig.get_facecolor())
    plt.close(fig)


def make_gif(folder, nframes, out, width=560):
    from PIL import Image
    frames = []
    for i in range(nframes):
        im = Image.open(os.path.join(folder, f"{i:03d}.png")).convert("RGB")
        im = im.resize((width, int(im.height * width / im.width)))
        frames.append(im.quantize(colors=128))
    frames[0].save(out, save_all=True, append_images=frames[1:], duration=500, loop=0, optimize=True)


# ---------------- main ----------------
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--wrfout", required=True, help="arquivo wrfout ou pasta com wrfout_d01_*")
    ap.add_argument("--out", required=True)
    ap.add_argument("--gif", action="store_true")
    ap.add_argument("--only", help="ids separados por vírgula (teste rápido)")
    ap.add_argument("--max-frames", type=int, default=0)
    a = ap.parse_args()

    path = a.wrfout
    if os.path.isdir(path):
        path = sorted(glob.glob(os.path.join(path, "wrfout_d01_*")))[0]
    w = WRF(path)
    lon, lat = w.get("XLONG", 0), w.get("XLAT", 0)
    n = len(w.times) if not a.max_frames else min(a.max_frames, len(w.times))
    init = w.times[0]
    specs = [s for s in PRODUCTS if not a.only or s["id"] in a.only.split(",")]
    for s in specs:
        os.makedirs(os.path.join(a.out, s["id"]), exist_ok=True)

    for t in range(n):
        valid = w.times[t]
        fh = int(round((valid - init).total_seconds() / 3600))
        brt = valid - dt.timedelta(hours=3)
        sub = f"Init {init:%d/%m %H}Z · +{fh:03d} h · Válido {valid:%d/%m %H:%M} UTC ({brt:%H:%M} BRT)"
        for s in specs:
            data = s["fn"](w, t)
            make_png(os.path.join(a.out, s["id"], f"{t:03d}.png"), lon, lat, data, s, f"{s['nome']} — WRF 8 km", sub)
        print(f"frame {t + 1}/{n} ok", flush=True)

    if a.gif:
        for s in specs:
            make_gif(os.path.join(a.out, s["id"]), n, os.path.join(a.out, s["id"], "anim.gif"))

    dx_km = float(w.ds.DX) / 1000 if hasattr(w.ds, "DX") else 8
    manifest = dict(
        gerado=dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        init=init.strftime("%Y-%m-%dT%H:%M:%SZ"), dx_km=round(dx_km, 1),
        frames=[dict(i=t, fh=int(round((w.times[t] - init).total_seconds() / 3600)),
                     valid=w.times[t].strftime("%Y-%m-%dT%H:%M:%SZ")) for t in range(n)],
        produtos=[dict(id=s["id"], nome=s["nome"], un=s["un"]) for s in specs],
    )
    with open(os.path.join(a.out, "manifest.json"), "w") as f:
        json.dump(manifest, f, ensure_ascii=False)
    print("manifest.json escrito")

if __name__ == "__main__":
    main()
