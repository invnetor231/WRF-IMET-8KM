#!/usr/bin/env bash
# Copia os mapas da rodada para maps/latest/ (entram no manifesto RAW) e regenera o manifest.json
source "$(dirname "$0")/lib.sh"
SRC="$RUN_DIR/maps"; DST="$ROOT/maps/latest"
[ -d "$SRC" ] || { echo "sem mapas em $SRC (rode 03_plot_precip.py e 04_plot_severe.py)"; exit 1; }
rm -rf "$DST"; mkdir -p "$DST"; cp "$SRC"/*.png "$DST"/
echo "{\"cycle\":\"$START_DATE\",\"driver\":\"$DRIVER\",\"forecast_hours\":$FCST_HOURS}" > "$DST/run.json"
python3 "$ROOT/scripts/make_manifest.py"
echo ">> Faça: git add maps manifest.json && git commit -m \"rodada $START_DATE\" && git push"
