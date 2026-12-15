#!/usr/bin/env python3
"""Gera manifest.json com URLs RAW (raw.githubusercontent.com), tamanho e SHA-256.
Uso: python3 scripts/make_manifest.py [--repo usuario/repo] [--branch main]"""
import argparse, hashlib, json, os, datetime

ap = argparse.ArgumentParser()
ap.add_argument("--repo", default="invnetor231/WRF-IMET-8KM")
ap.add_argument("--branch", default="main")
a = ap.parse_args()

root = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
base = f"https://raw.githubusercontent.com/{a.repo}/{a.branch}/"
skip_dirs = {".git", "data", "run", "__pycache__"}
skip_files = {"manifest.json"}

files = []
for d, dirs, names in os.walk(root):
    dirs[:] = sorted(x for x in dirs if x not in skip_dirs)
    for n in sorted(names):
        if n in skip_files:
            continue
        p = os.path.join(d, n)
        rel = os.path.relpath(p, root).replace(os.sep, "/")
        data = open(p, "rb").read()
        files.append({"path": rel, "raw_url": base + rel, "size": len(data),
                      "sha256": hashlib.sha256(data).hexdigest()})

manifest = {
    "name": "WRF-IMET-8KM", "version": "1.0.0", "repo": a.repo, "branch": a.branch,
    "raw_base": base, "manifest_url": base + "manifest.json",
    "model": "WRF-ARW", "resolution_km": 8, "forecast_hours": 50,
    "boundary_source": "GFS 0.25 deg (3-hourly)",
    "generated_utc": datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
    "files": files,
}
with open(os.path.join(root, "manifest.json"), "w", encoding="utf-8") as f:
    json.dump(manifest, f, indent=2, ensure_ascii=False)
print(f"manifest.json: {len(files)} arquivos")
