#!/usr/bin/env bash
d="$(dirname "$0")"
"$d/00_download_gfs.sh" && "$d/01_run_wps.sh" && "$d/02_run_wrf.sh"
