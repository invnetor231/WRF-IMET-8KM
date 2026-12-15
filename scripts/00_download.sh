#!/usr/bin/env bash
# Escolhe o downloader conforme DRIVER (config/run.conf)
d="$(dirname "$0")"; source "$d/lib.sh"
exec "$d/00_download_${DRIVER,,}.sh"
