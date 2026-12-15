#!/usr/bin/env bash
# Rodada completa: download -> WPS -> WRF -> mapas (chuva + tempo severo)
d="$(dirname "$0")"; source "$d/lib.sh"
"$d/00_download.sh" && "$d/01_run_wps.sh" && "$d/02_run_wrf.sh" \
 && python3 "$d/03_plot_precip.py" "$RUN_DIR/wrf" "$RUN_DIR/maps" --driver "$DRIVER" \
 && python3 "$d/04_plot_severe.py" "$RUN_DIR/wrf" "$RUN_DIR/maps" --driver "$DRIVER"
# opcional: "$d/05_publish_maps.sh"
