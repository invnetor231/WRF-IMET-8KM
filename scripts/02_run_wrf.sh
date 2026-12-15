#!/usr/bin/env bash
source "$(dirname "$0")/lib.sh"
W="$RUN_DIR/wrf"; mkdir -p "$W"; cd "$W"
# tabelas e executáveis do WRF
for f in "$WRF_DIR"/run/*; do
  case "$(basename "$f")" in namelist.input) ;; *) ln -sf "$f" . ;; esac
done
ln -sf "$RUN_DIR"/wps/met_em.d01.* .
render "$ROOT/config/namelist.input.template" namelist.input

echo ">> real.exe";  mpirun -np "$NP" ./real.exe
grep -q "SUCCESS COMPLETE REAL_EM" rsl.error.0000 || { echo "real.exe falhou (veja rsl.error.0000)"; exit 1; }
echo ">> wrf.exe (${FCST_HOURS} h)"; mpirun -np "$NP" ./wrf.exe
grep -q "SUCCESS COMPLETE WRF" rsl.error.0000 || { echo "wrf.exe falhou (veja rsl.error.0000)"; exit 1; }
echo ">> Concluído: $(ls wrfout_d01_* | wc -l) arquivos wrfout em $W"
