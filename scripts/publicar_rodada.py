#!/usr/bin/env python3
"""Publica uma rodada do WRF-IMET 8 km no formato que o CLOUDGOD lê.

Coloque este arquivo em scripts/ do repositório WRF-IMET-8KM.

  python3 scripts/publicar_rodada.py --teste    # converte e confere, NÃO envia nada
  python3 scripts/publicar_rodada.py            # converte e publica

Opções:
  --wrfout PASTA   pasta com os wrfout_d01_* (padrão: o ciclo mais recente em run/*/wrf)
  --parcial        aceita publicar uma rodada com menos horas que FCST_HOURS

O que ele faz:
  1. lê os wrfout e grava um frames/AAAAMMDD_HHMMSS.npz por hora;
  2. envia os quadros para uma branch própria (rodada-AAAAMMDDHH), sem histórico,
     para a main não engordar dezenas de MB a cada rodada;
  3. só depois que os quadros subiram, atualiza o manifest.json da main apontando
     para eles. Se algo falhar antes disso, o CLOUDGOD continua na rodada anterior;
  4. apaga as branches de rodadas antigas (mantém as duas mais recentes).

Precisa de: git com permissão de push no repositório, numpy e netCDF4.
"""
import argparse
import datetime as dt
import glob
import hashlib
import json
import os
import re
import subprocess
import sys
import tempfile

try:
    import numpy as np
except ImportError:
    sys.exit("ERRO: falta o numpy.  pip install numpy netCDF4")

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
try:
    import wrfdiag as D
except ImportError:
    sys.exit("ERRO: não achei o wrfdiag.py. Coloque este script na pasta scripts/ do WRF-IMET-8KM.")

DEFAULT_SLUG = "invnetor231/WRF-IMET-8KM"
BRANCH_PREFIX = "rodada-"


def die(msg):
    sys.exit("ERRO: " + msg)


# ---------------------------------------------------------------- leitura do wrfout
def open_nc(path):
    with open(path, "rb") as f:
        classic = f.read(3) == b"CDF"
    try:
        from netCDF4 import Dataset
        ds = Dataset(path)
        ds.set_auto_mask(False)
        return ds
    except ImportError:
        if classic:
            try:
                from scipy.io import netcdf_file
                return netcdf_file(path, "r", mmap=False)
            except ImportError:
                pass
        die("falta o netCDF4 para ler o wrfout.  pip install netCDF4")


def times_in(ds):
    out = []
    for row in np.asarray(ds.variables["Times"][:]):
        s = b"".join(c if isinstance(c, bytes) else str(c).encode() for c in row.tolist())
        out.append(dt.datetime.strptime(s.decode().strip(), "%Y-%m-%d_%H:%M:%S"))
    return out


def index_run(folder):
    """{horário: (arquivo, índice de tempo)}, só horas cheias."""
    files = sorted(glob.glob(os.path.join(folder, "wrfout_d01_*")))
    if not files:
        die("nenhum wrfout_d01_* em " + folder)
    idx = {}
    for p in files:
        try:
            ds = open_nc(p)
            ts = times_in(ds)
            ds.close()
        except Exception as e:
            die(f"não consegui ler {os.path.basename(p)} (arquivo incompleto?): {e}")
        for i, t in enumerate(ts):
            if t.minute == 0 and t.second == 0:
                idx[t] = (p, i)
    if not idx:
        die("os wrfout não têm nenhum horário de hora cheia")
    return dict(sorted(idx.items()))


def fields_at(ds, i, rain0):
    has = lambda k: k in ds.variables
    g = lambda k: np.asarray(ds.variables[k][i], dtype=np.float64)

    qv = np.maximum(g("QVAPOR"), 0.0)
    p = g("P") + g("PB")
    theta = g("T") + 300.0
    # No WRF 4 o T do wrfout já é theta seco (o úmido vai em THM). Só converte se não houver THM.
    if int(getattr(ds, "USE_THETA_M", 0)) == 1 and not has("THM"):
        theta = theta / (1.0 + 1.61 * qv)
    T = theta * (p / 1e5) ** D.KAPPA
    ph = (g("PH") + g("PHB")) / D.G
    zagl = 0.5 * (ph[:-1] + ph[1:]) - g("HGT")[None]
    u, v = g("U"), g("V")
    u = 0.5 * (u[..., :-1] + u[..., 1:])
    v = 0.5 * (v[:, :-1] + v[:, 1:])
    psfc, t2, q2, u10, v10 = g("PSFC"), g("T2"), np.maximum(g("Q2"), 1e-6), g("U10"), g("V10")

    out = {}
    if has("REFL_10CM"):
        refl = g("REFL_10CM")
        out["refl_comp"] = refl.max(axis=0)
        out["refl_1km"] = D.interp_z(zagl, refl, 1000.0)

    rain = g("RAINC") + g("RAINNC") + (g("RAINSH") if has("RAINSH") else 0.0)
    if rain0 is None:
        rain0 = rain.copy()
    out["precip_acum"] = np.maximum(rain - rain0, 0.0)

    td2 = D.dewpoint(psfc, q2)
    out["t2_c"] = t2 - 273.15
    out["td2_c"] = td2 - 273.15
    out["rh2_pct"] = np.clip(100.0 * D.es(td2) / D.es(t2), 0, 100)
    out["psfc_hpa"] = psfc / 100.0
    out["wind10_ms"] = np.hypot(u10, v10)
    if has("SINALPHA") and has("COSALPHA"):  # vento da grade -> vento geográfico
        s, c = g("SINALPHA"), g("COSALPHA")
        ue, vn = u10 * c - v10 * s, v10 * c + u10 * s
    else:
        ue, vn = u10, v10
    out["wind10_dir_deg"] = np.degrees(np.arctan2(-ue, -vn)) % 360.0
    if has("CLDFRA"):
        out["cloud_fraction"] = g("CLDFRA").max(axis=0)

    with np.errstate(all="ignore"):
        sev = D.severe_fields(p, T, qv, zagl, u, v, psfc, t2, q2, u10, v10, g("XLAT"))
    for k in ("sbcape", "mlcape", "mucape", "sbcin", "mlcin", "mucin", "sblcl",
              "srh01", "srh03", "bwd01", "bwd06", "scp", "stp", "lapse75", "pwat"):
        out[k] = sev[k]
    return out, rain0


def convert(idx, outdir):
    os.makedirs(os.path.join(outdir, "frames"), exist_ok=True)
    grid, rain0, made = None, None, []
    ds, open_path = None, None
    for n, (t, (path, i)) in enumerate(idx.items(), 1):
        if path != open_path:
            if ds is not None:
                ds.close()
            ds, open_path = open_nc(path), path
        if grid is None:
            grid = {"lat": np.asarray(ds.variables["XLAT"][i], dtype=np.float32),
                    "lon": np.asarray(ds.variables["XLONG"][i], dtype=np.float32)}
        f, rain0 = fields_at(ds, i, rain0)
        arrays = dict(grid)
        for k, a in f.items():
            if a.shape != grid["lat"].shape:
                die(f"{k} saiu com formato {a.shape}, a grade é {grid['lat'].shape}")
            if not np.isfinite(a).any():
                die(f"{k} veio todo NaN em {t:%d/%m %Hz}. A rodada pode ter estourado; confira o rsl.error.0000")
            arrays[k] = a.astype(np.float32 if k == "psfc_hpa" else np.float16)
        rel = f"frames/{t:%Y%m%d_%H%M%S}.npz"
        np.savez_compressed(os.path.join(outdir, rel), **arrays)
        made.append(rel)
        print(f"  [{n:2d}/{len(idx)}] {t:%d/%m %Hz}  {os.path.getsize(os.path.join(outdir, rel)) / 1e6:5.2f} MB", flush=True)
    ds.close()
    return made, sorted(k for k in arrays if k not in ("lat", "lon"))


# ---------------------------------------------------------------- git
def git(cwd, *args, check=True):
    r = subprocess.run(["git", *args], cwd=cwd, text=True, capture_output=True)
    if check and r.returncode:
        die(f"git {' '.join(args)}\n{r.stderr.strip()}")
    return r.stdout.strip() if r.returncode == 0 else None


def identity():
    ident = []
    if not git(ROOT, "config", "user.name", check=False):
        ident += ["-c", "user.name=WRF-IMET"]
    if not git(ROOT, "config", "user.email", check=False):
        ident += ["-c", "user.email=wrf-imet@users.noreply.github.com"]
    return ident


def slug_of(url):
    m = re.search(r"github\.com[:/]+([^/]+/[^/]+?)(?:\.git)?/?$", url)
    return m.group(1) if m else DEFAULT_SLUG


def publish(outdir, frames, idx, url):
    ident = identity()
    cycle = next(iter(idx)).strftime("%Y%m%d%H")
    branch = BRANCH_PREFIX + cycle

    print(f"\nEnviando os quadros para a branch {branch} ...")
    git(outdir, "init", "-q")
    git(outdir, "add", "frames")
    git(outdir, *ident, "-c", "commit.gpgsign=false", "commit", "-q", "-m", f"WRF-IMET 8 km, rodada {cycle}")
    sha = git(outdir, "rev-parse", "HEAD")
    git(outdir, "push", "-q", "--force", url, f"HEAD:refs/heads/{branch}")

    print("Atualizando o manifest.json da main ...")
    with tempfile.TemporaryDirectory(prefix="wrf-imet-main-") as tmp:
        git(tmp, "clone", "-q", "--depth", "1", "--branch", "main", url, "main")
        main = os.path.join(tmp, "main")
        mpath = os.path.join(main, "manifest.json")
        man = {}
        if os.path.exists(mpath):
            with open(mpath, encoding="utf-8") as f:
                man = json.load(f)
        keep = [x for x in man.get("files", []) if not re.match(r"(frames|maps/latest)/", x["path"])]
        base = f"https://raw.githubusercontent.com/{slug_of(url)}/{sha}/"
        new = []
        for rel in frames:
            with open(os.path.join(outdir, rel), "rb") as f:
                data = f.read()
            new.append({"path": rel, "raw_url": base + rel, "size": len(data),
                        "sha256": hashlib.sha256(data).hexdigest()})
        man.update({
            "cycle": cycle,
            "forecast_hours": int((max(idx) - min(idx)).total_seconds() // 3600),
            "data_commit": sha,
            "generated_utc": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "files": keep + new,
        })
        with open(mpath, "w", encoding="utf-8") as f:
            json.dump(man, f, indent=2, ensure_ascii=False)
        git(main, "add", "manifest.json")
        git(main, *ident, "-c", "commit.gpgsign=false", "commit", "-q", "-m", f"Publica rodada {cycle}")
        git(main, "push", "-q", "origin", "HEAD:main")

    # limpeza: falhar aqui não desfaz a publicação
    refs = git(ROOT, "ls-remote", "--heads", url, f"refs/heads/{BRANCH_PREFIX}*", check=False) or ""
    names = sorted(r.split("refs/heads/")[1] for r in refs.splitlines())
    names = [b for b in names if re.fullmatch(BRANCH_PREFIX + r"\d{10}", b)]
    recent = set(names[-2:]) | {branch}
    for old in names:
        if old not in recent:
            if git(outdir, "push", "-q", url, "--delete", f"refs/heads/{old}", check=False) is None:
                print(f"  aviso: não consegui apagar a branch antiga {old}")
            else:
                print(f"  branch antiga apagada: {old}")

    print(f"\nPUBLICADO: rodada {cycle}, {len(frames)} horas.")
    print("O raw do GitHub guarda cache por até ~5 min. Depois disso, no CLOUDGOD:")
    print("Modelos > RODADA: IMET 8 km > GERAR MAPA")


# ---------------------------------------------------------------- principal
def expected_hours():
    h = 50
    for name in ("run.conf", "run.local.conf"):
        p = os.path.join(ROOT, "config", name)
        if os.path.exists(p):
            with open(p, encoding="utf-8") as f:
                for m in re.finditer(r"^\s*FCST_HOURS=[\"']?(\d+)", f.read(), re.M):
                    h = int(m.group(1))
    return h


def latest_run():
    runs = [d for d in glob.glob(os.path.join(ROOT, "run", "*", "wrf"))
            if re.fullmatch(r"\d{10}", os.path.basename(os.path.dirname(d)))
            and glob.glob(os.path.join(d, "wrfout_d01_*"))]
    if not runs:
        die(f"não achei nenhum wrfout em {ROOT}/run/*/wrf\n"
            "      Rode o modelo antes (bash scripts/run_all.sh) ou indique a pasta com --wrfout")
    return max(runs, key=lambda d: os.path.basename(os.path.dirname(d)))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--wrfout")
    ap.add_argument("--teste", action="store_true")
    ap.add_argument("--parcial", action="store_true")
    a = ap.parse_args()

    folder = os.path.abspath(a.wrfout) if a.wrfout else latest_run()
    idx = index_run(folder)
    first, last = min(idx), max(idx)
    span = int((last - first).total_seconds() // 3600)
    print(f"Rodada: {folder}\n{len(idx)} horários, de {first:%d/%m/%Y %Hz} a {last:%d/%m/%Y %Hz} (+{span} h)")

    want = expected_hours()
    problems = []
    if len(idx) != span + 1:
        gaps = [f"+{h}" for h in range(span + 1) if first + dt.timedelta(hours=h) not in idx]
        problems.append("faltam horas no meio: " + ", ".join(gaps[:12]))
    if span < want:
        problems.append(f"a rodada vai até +{span} h, mas o esperado é +{want} h (o WRF terminou?)")
    if problems and not (a.parcial or a.teste):
        die("; ".join(problems) + "\n      Nada foi publicado. Para publicar assim mesmo, use --parcial")
    for x in problems:
        print("aviso: " + x)

    url = None
    if not a.teste:  # confere o git antes de gastar tempo convertendo
        url = git(ROOT, "remote", "get-url", "origin", check=False)
        if not url:
            die("esta pasta não é um clone do repositório (sem remote 'origin').\n"
                "      git clone https://github.com/" + DEFAULT_SLUG + ".git e rode de dentro dele")
        if not git(ROOT, "ls-remote", "--heads", url, "refs/heads/main", check=False):
            die("não consegui acessar a main em " + url)

    with tempfile.TemporaryDirectory(prefix="wrf-imet-pub-") as outdir:
        print("Convertendo ...")
        frames, keys = convert(idx, outdir)
        total = sum(os.path.getsize(os.path.join(outdir, x)) for x in frames) / 1e6
        print(f"\n{len(frames)} quadros, {total:.1f} MB, {len(keys)} produtos:\n  " + ", ".join(keys))
        if "refl_comp" not in keys:
            print("\naviso: o wrfout não tem REFL_10CM, então a rodada vai SEM refletividade.\n"
                  "       Para ter, ponha  do_radar_ref = 1,  em &physics no\n"
                  "       config/namelist.input.template e rode o WRF de novo.")
        if a.teste:
            print("\nTeste OK. Nada foi enviado.")
        else:
            publish(outdir, frames, idx, url)


if __name__ == "__main__":
    main()
