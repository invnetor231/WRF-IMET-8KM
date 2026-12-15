#!/usr/bin/env bash
# Funções comuns. Use: source scripts/lib.sh
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
# shellcheck disable=SC1091
source "$ROOT/config/run.conf"
[ -f "$ROOT/config/run.local.conf" ] && source "$ROOT/config/run.local.conf"

case "${DRIVER:=ICON}" in ICON|GFS) ;; *) echo "DRIVER inválido: $DRIVER (use ICON ou GFS)" >&2; exit 1;; esac
FG_NAME="$DRIVER"

if [ "$START_DATE" = "auto" ]; then
  _now=$(date -u -d "5 hours ago" +%Y%m%d%H)           # GFS leva ~4-5 h para publicar
  _cyc=$(printf "%02d" $(( 10#${_now:8:2} / 6 * 6 )))
  START_DATE="${_now:0:8}${_cyc}"
fi

_start="${START_DATE:0:4}-${START_DATE:4:2}-${START_DATE:6:2} ${START_DATE:8:2}:00:00 UTC"
_end=$(date -u -d "$_start +${FCST_HOURS} hours" +%Y%m%d%H)

SY=${START_DATE:0:4}; SM=${START_DATE:4:2}; SD=${START_DATE:6:2}; SH=${START_DATE:8:2}
EY=${_end:0:4};       EM=${_end:4:2};       ED=${_end:6:2};       EH=${_end:8:2}
START_WPS="${SY}-${SM}-${SD}_${SH}:00:00"
END_WPS="${EY}-${EM}-${ED}_${EH}:00:00"
RUN_DAYS=$(( FCST_HOURS / 24 ))
RUN_HOURS=$(( FCST_HOURS % 24 ))
LAST_FHR=$(( (FCST_HOURS + 2) / 3 * 3 ))               # arredonda p/ cima ao múltiplo de 3 h (50 h -> f051)

DATA_DIR="$ROOT/data/${DRIVER,,}/$START_DATE"
RUN_DIR="$ROOT/run/$START_DATE"

render() {  # render <template> <saida>
  sed -e "s|@START_WPS@|$START_WPS|g" -e "s|@END_WPS@|$END_WPS|g" \
      -e "s|@GEOG_DIR@|$GEOG_DIR|g" -e "s|@FG_NAME@|$FG_NAME|g" \
      -e "s|@NUM_METGRID_LEVELS@|${NUM_METGRID_LEVELS:-34}|g" \
      -e "s|@RUN_DAYS@|$RUN_DAYS|g" -e "s|@RUN_HOURS@|$RUN_HOURS|g" \
      -e "s|@SY@|$SY|g" -e "s|@SM@|$SM|g" -e "s|@SD@|$SD|g" -e "s|@SH@|$SH|g" \
      -e "s|@EY@|$EY|g" -e "s|@EM@|$EM|g" -e "s|@ED@|$ED|g" -e "s|@EH@|$EH|g" \
      "$1" > "$2"
}
