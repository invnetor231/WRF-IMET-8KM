#!/usr/bin/env bash
# Roda dentro do container: GFS -> WPS -> real -> wrf -> mapas PNG.
set -euo pipefail
REPO=${REPO:-/repo}; OUT=${OUT:-$REPO/out}; LOGS=${LOGS:-$REPO/logs}
set -a; source "$REPO/wrf/domain.env"; set +a
[ -n "${FORECAST_HOURS_OVERRIDE:-}" ] && FORECAST_HOURS=$FORECAST_HOURS_OVERRIDE
: "${GEOG_PATH:?defina GEOG_PATH}"
GFS_URL=https://noaa-gfs-bdp-pds.s3.amazonaws.com
NP=${NP:-$(nproc)}
mkdir -p "$OUT" "$LOGS"

# ---- 1. escolher a rodada do GFS mais recente e completa ----
if [ -z "${GFS_DAY:-}" ]; then
  for back in 5 11 17 23; do
    ts=$(date -u -d "-${back} hours" +%s)
    d=$(date -u -d "@$ts" +%Y%m%d); h=$(printf %02d $(( 10#$(date -u -d "@$ts" +%H) / 6 * 6 )))
    if curl -fsI "$GFS_URL/gfs.$d/$h/atmos/gfs.t${h}z.pgrb2.${GFS_RES}.f$(printf %03d "$FORECAST_HOURS")" >/dev/null; then GFS_DAY=$d; GFS_CYC=$h; break; fi
  done
fi
[ -n "${GFS_DAY:-}" ] || { echo "Nenhuma rodada GFS completa encontrada"; exit 1; }
echo ">> GFS ${GFS_DAY} ${GFS_CYC}Z"

t0=$(date -u -d "${GFS_DAY:0:4}-${GFS_DAY:4:2}-${GFS_DAY:6:2} ${GFS_CYC}:00:00" +%s)
t1=$(( t0 + FORECAST_HOURS*3600 ))
export START_DATE=$(date -u -d @$t0 +%Y-%m-%d_%H:%M:%S) END_DATE=$(date -u -d @$t1 +%Y-%m-%d_%H:%M:%S)
export SY=$(date -u -d @$t0 +%Y) SM=$(date -u -d @$t0 +%m) SD=$(date -u -d @$t0 +%d) SH=$(date -u -d @$t0 +%H)
export EY=$(date -u -d @$t1 +%Y) EM=$(date -u -d @$t1 +%m) ED=$(date -u -d @$t1 +%d) EH=$(date -u -d @$t1 +%H)
export TIME_STEP=$(( DX / 1000 * 6 )) GEOG_PATH GEOG_RES DX E_WE E_SN CENTER_LAT CENTER_LON TRUELAT1 TRUELAT2 FORECAST_HOURS

# ---- 2. baixar GFS ----
GFS_DIR=/tmp/gfs; mkdir -p $GFS_DIR
export GFS_DIR GFS_URL GFS_DAY GFS_CYC GFS_RES
dl() { f=$(printf %03d "$1"); curl -fsSL --retry 5 --retry-delay 5 -o "$GFS_DIR/gfs.t${GFS_CYC}z.pgrb2.${GFS_RES}.f$f" "$GFS_URL/gfs.$GFS_DAY/$GFS_CYC/atmos/gfs.t${GFS_CYC}z.pgrb2.${GFS_RES}.f$f"; }
export -f dl
seq 0 3 "$FORECAST_HOURS" | xargs -P 4 -I{} bash -c 'dl {}'
ls -lh $GFS_DIR | tail -3

# ---- 3. WPS ----
cd /opt/WPS
[ -e geogrid/GEOGRID.TBL ] || ln -s GEOGRID.TBL.ARW geogrid/GEOGRID.TBL
[ -e metgrid/METGRID.TBL ] || ln -s METGRID.TBL.ARW metgrid/METGRID.TBL
envsubst < "$REPO/wrf/namelist.wps.tmpl" > namelist.wps
./geogrid.exe > "$LOGS/geogrid.log" 2>&1 || { tail -40 "$LOGS/geogrid.log"; exit 1; }
./link_grib.csh $GFS_DIR/gfs.t* >/dev/null
ln -sf ungrib/Variable_Tables/Vtable.GFS Vtable
./ungrib.exe > "$LOGS/ungrib.log" 2>&1 || { tail -40 "$LOGS/ungrib.log"; exit 1; }
./metgrid.exe > "$LOGS/metgrid.log" 2>&1 || { tail -40 "$LOGS/metgrid.log"; exit 1; }
MET=$(ls met_em.d01.* | head -1)
export NUM_METGRID_LEVELS=$(ncdump -h "$MET" | grep -m1 'num_metgrid_levels = ' | sed -E 's/[^0-9]*([0-9]+).*/\1/')
export NUM_METGRID_SOIL_LEVELS=$(ncdump -h "$MET" | grep -m1 'NUM_METGRID_SOIL_LEVELS' | sed -E 's/[^0-9]*([0-9]+).*/\1/')
: "${NUM_METGRID_SOIL_LEVELS:=4}"
echo ">> metgrid levels=$NUM_METGRID_LEVELS soil=$NUM_METGRID_SOIL_LEVELS"

# ---- 4. real + wrf ----
cd /opt/WRF/run
ln -sf /opt/WPS/met_em.d01.* .
envsubst < "$REPO/wrf/namelist.input.tmpl" > namelist.input
cp namelist.input "$LOGS/"
mpirun -np "$NP" ./real.exe > "$LOGS/real.log" 2>&1 || { tail -20 rsl.error.0000; exit 1; }
[ -s wrfbdy_d01 ] || { tail -20 rsl.error.0000; echo "real.exe falhou"; exit 1; }
echo ">> rodando wrf.exe com $NP processos…"
mpirun -np "$NP" ./wrf.exe > "$LOGS/wrf.log" 2>&1 || { tail -30 rsl.error.0000; exit 1; }
tail -2 rsl.out.0000
cp rsl.error.0000 "$LOGS/" || true

# ---- 5. mapas ----
rm -rf "$OUT"/*
python3 "$REPO/pipeline/render_maps.py" --wrfout wrfout_d01_* --out "$OUT" --gif
echo ">> pronto: $OUT"
