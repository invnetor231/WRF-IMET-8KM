#!/usr/bin/env bash
source "$(dirname "$0")/lib.sh"
W="$RUN_DIR/wps"; mkdir -p "$W"; cd "$W"
render "$ROOT/config/namelist.wps" namelist.wps

for x in geogrid ungrib metgrid; do ln -sf "$WPS_DIR/$x.exe" .; done
mkdir -p geogrid metgrid
ln -sf "$WPS_DIR/geogrid/GEOGRID.TBL.ARW" geogrid/GEOGRID.TBL
ln -sf "$WPS_DIR/metgrid/METGRID.TBL.ARW" metgrid/METGRID.TBL
ln -sf "$WPS_DIR/ungrib/Variable_Tables/Vtable.GFS" Vtable

echo ">> geogrid";  ./geogrid.exe > geogrid.log 2>&1; grep -q "Successful completion" geogrid.log
echo ">> ungrib";   "$WPS_DIR/link_grib.csh" "$DATA_DIR"/gfs.t*z.pgrb2.0p25.f*
                    ./ungrib.exe > ungrib.log 2>&1;  grep -q "Successful completion" ungrib.log
echo ">> metgrid";  ./metgrid.exe > metgrid.log 2>&1; grep -q "Successful completion" metgrid.log
echo ">> WPS OK: $(ls met_em.d01.* | wc -l) arquivos met_em"
