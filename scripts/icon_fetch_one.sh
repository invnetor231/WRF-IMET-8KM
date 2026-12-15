#!/usr/bin/env bash
# Baixa 1 arquivo ICON (.grib2.bz2), descompacta e faz regrid p/ lat-lon 0.25° (CDO) recortando a região.
# uso: icon_fetch_one.sh <url> <VAR> <NIVEL|sfc> <FFF|inv>   (env: GRIB_DIR NC_DIR GRID WGT BBOX)
set -euo pipefail
url=$1; var=$2; lvl=$3; fff=$4
out="$NC_DIR/${var}__${lvl}__${fff}.nc"
[ -s "$out" ] && exit 0
tmp="$(mktemp -p "$GRIB_DIR" XXXXXX)"; trap 'rm -f "$tmp" "$tmp.nc"' EXIT
curl -fsS --retry 5 --retry-delay 5 "$url" | bunzip2 > "$tmp"
cdo -s -f nc sellonlatbox,"$BBOX" -remap,"$GRID","$WGT" "$tmp" "$tmp.nc"
mv "$tmp.nc" "$out"
echo "ok $var $lvl $fff"
