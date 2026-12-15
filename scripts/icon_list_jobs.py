#!/usr/bin/env python3
"""Lista os arquivos ICON global (DWD opendata) necessários para uma rodada.
Uso: icon_list_jobs.py <ciclo YYYYMMDDHH> <ultima_hora_prev> <url_base_HH>
Saída (stdout): url<TAB>VAR<TAB>NIVEL|sfc<TAB>FFF|inv"""
import re, sys, urllib.request

cycle, last, base = sys.argv[1], int(sys.argv[2]), sys.argv[3].rstrip("/")
hours = {f"{h:03d}" for h in range(0, last + 1, 3)}
PL   = ["t", "u", "v", "relhum", "fi"]                       # níveis de pressão
SL   = ["t_2m", "td_2m", "u_10m", "v_10m", "ps", "pmsl"]     # superfície (obrigatórios)
SLO  = ["t_g", "w_snow", "fr_ice"]                           # superfície (opcionais)
SOIL = ["t_so", "w_so"]                                      # solo
INV  = ["hsurf", "fr_land"]                                  # invariantes
OPTIONAL = set(SLO)
pat = re.compile(r"icon_global_icosahedral_([a-z-]+)_(\d{10})(?:_(\d{3}))?(?:_(\d+))?_([A-Za-z0-9_]+)\.grib2\.bz2")

def listing(var):
    with urllib.request.urlopen(f"{base}/{var}/", timeout=60) as r:
        html = r.read().decode("utf-8", "replace")
    return sorted(set(m.group(0) for m in pat.finditer(html)))

jobs, missing = [], []
for var in PL + SL + SLO + SOIL + INV:
    try:
        names = listing(var)
    except Exception as e:
        names = []; print(f"aviso: não consegui listar {var}: {e}", file=sys.stderr)
    found = set()
    inv_candidates = []
    for n in names:
        m = pat.fullmatch(n)
        typ, ymdh, fff, lvl, v = m.groups()
        if v.lower() != var: continue
        if typ == "time-invariant":
            inv_candidates.append((ymdh == cycle, ymdh, n)); continue
        if ymdh != cycle or fff not in hours: continue
        jobs.append((f"{base}/{var}/{n}", v.upper(), lvl if lvl is not None else "sfc", fff)); found.add(fff)
    if inv_candidates:
        inv_candidates.sort(); n = inv_candidates[-1][2]
        jobs.append((f"{base}/{var}/{n}", var.upper(), "sfc", "inv"))
    elif var in INV:
        missing.append(var)
    else:
        gap = sorted(hours - found)
        if gap and var in OPTIONAL:
            print(f"aviso: {var} indisponível/incompleto (opcional) — será ignorado", file=sys.stderr)
            jobs = [j for j in jobs if j[1] != var.upper()]
        elif gap:
            missing.append(f"{var} (faltam f{gap})")
if missing:
    print("ERRO: arquivos obrigatórios ausentes: " + ", ".join(map(str, missing)), file=sys.stderr)
    print("Dica: o ciclo pode ainda não estar completo ou já ter saído do opendata do DWD.", file=sys.stderr)
    sys.exit(2)
for j in jobs: print("\t".join(j))
