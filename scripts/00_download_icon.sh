#!/usr/bin/env bash
# ICON global (DWD opendata, grade icosaédrica) -> regrid 0.25° com CDO -> NetCDF por campo/nível/hora
source "$(dirname "$0")/lib.sh"
for c in curl cdo bunzip2 python3 tar; do command -v $c >/dev/null || { echo "falta '$c' no PATH"; exit 1; }; done
BASE="https://opendata.dwd.de/weather/nwp/icon/grib/${SH}"
export GRIB_DIR="$DATA_DIR/grib" NC_DIR="$DATA_DIR/nc" BBOX="$ICON_BBOX"
W="$ROOT/data/icon/weights"; mkdir -p "$GRIB_DIR" "$NC_DIR" "$W"

if [ -z "$(find "$W" -name 'weights_icogl2world_025.nc' 2>/dev/null)" ]; then
  echo ">> baixando pesos de regrid do DWD"
  curl -fsSL "https://opendata.dwd.de/weather/lib/cdo/ICON_GLOBAL2WORLD_025_EASY.tar.bz2" | tar xj -C "$W"
fi
export GRID="$(find "$W" -name 'target_grid_world_025.txt' | head -1)"
export WGT="$(find "$W" -name 'weights_icogl2world_025.nc' | head -1)"
[ -n "$GRID" ] && [ -n "$WGT" ] || { echo "pesos/grade CDO não encontrados em $W"; exit 1; }

echo ">> ICON ciclo $START_DATE | f000..f$(printf %03d "$LAST_FHR") (3 em 3 h)"
python3 "$ROOT/scripts/icon_list_jobs.py" "$START_DATE" "$LAST_FHR" "$BASE" > "$DATA_DIR/jobs.tsv"
echo ">> $(wc -l < "$DATA_DIR/jobs.tsv") arquivos"
tr '\t' '\n' < "$DATA_DIR/jobs.tsv" | xargs -n 4 -P "$DL_JOBS" "$ROOT/scripts/icon_fetch_one.sh" | tail -n 3
echo ">> NetCDF regrid: $(ls "$NC_DIR" | wc -l) arquivos em $NC_DIR"
