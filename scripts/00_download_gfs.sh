#!/usr/bin/env bash
# Baixa GFS 0.25° (AWS Open Data) de f000 até o último múltiplo de 3 h >= FCST_HOURS
source "$(dirname "$0")/lib.sh"
mkdir -p "$DATA_DIR"
BASE="https://noaa-gfs-bdp-pds.s3.amazonaws.com/gfs.${SY}${SM}${SD}/${SH}/atmos"
echo ">> Ciclo $START_DATE | GFS f000..f$(printf %03d "$LAST_FHR") (3-hourly)"
for f in $(seq 0 3 "$LAST_FHR"); do
  F=$(printf "%03d" "$f")
  OUT="$DATA_DIR/gfs.t${SH}z.pgrb2.0p25.f${F}"
  [ -s "$OUT" ] && { echo "ok  f$F (já existe)"; continue; }
  echo "get f$F"
  curl -fL --retry 5 --retry-delay 10 -C - -o "$OUT" "$BASE/gfs.t${SH}z.pgrb2.0p25.f${F}"
done
echo ">> Download concluído em $DATA_DIR"
