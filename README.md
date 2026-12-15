# WRF-IMET-8KM

WRF-ARW a **8 km**, **50 h** de previsão, forçado por **ICON global (DWD)** — ou GFS 0,25° (`DRIVER="GFS"`).
Gera mapas de chuva acumulada e de **tempo severo** (CAPE, CINH, SRH, SCP, STP, refletividade simulada…).

## Domínio (padrão)
Lambert, centro −28,5°, −51,5° (Sul do Brasil), 210 × 180 pontos (1680 × 1440 km), 45 níveis, `time_step = 48 s`.
Cobre a janela dos mapas: 58°W–45°W e 23,5°S–33,5°S. Para mudar: `config/namelist.wps`,
`e_we`/`e_sn` em `config/namelist.input.template` e `EXTENT` em `scripts/wrfplot.py`.

## Física
Thompson (8) · RRTMG (4/4) · YSU (1) + MM5 sfclay (1) · Noah (2) · Kain-Fritsch (1) · `do_radar_ref = 1` (REFL_10CM) · `nwp_diagnostics = 1` (UH máx.).

## Requisitos
WRF ≥ 4.x e WPS compilados, `WPS_GEOG`, MPI, `curl`.
ICON: **CDO** (`cdo`), `bunzip2`, `tar`. Mapas: `pip install numpy matplotlib netCDF4 cartopy`.
Espaço: ~10 GB por rodada com GFS; ICON é bem menor (recortado e em NetCDF).

## Uso
```bash
cp config/run.conf config/run.local.conf   # ajuste WRF_DIR, WPS_DIR, GEOG_DIR, NP, DRIVER
bash scripts/run_all.sh                    # download -> WPS -> real -> wrf -> mapas
```
Etapas: `00_download.sh` · `01_run_wps.sh` · `02_run_wrf.sh` · `03_plot_precip.py` · `04_plot_severe.py` · `05_publish_maps.sh`.
`START_DATE="auto"` usa o ciclo mais recente. 50 h = `run_days=2`, `run_hours=2`; como 50 h não é múltiplo de 3, baixa-se até f051.

### Como o ICON entra
1. `icon_list_jobs.py` lista no opendata do DWD os campos do ciclo (T, U, V, RELHUM, FI em 27 níveis de pressão; T_2M, TD_2M, U/V_10M, PS, PMSL; T_SO, W_SO; HSURF, FR_LAND; opcionais T_G, W_SNOW, FR_ICE).
2. `icon_fetch_one.sh` baixa cada `.grib2.bz2`, e o CDO regrida a grade icosaédrica para lat-lon 0,25° (pesos oficiais do DWD) recortando `ICON_BBOX`.
3. `icon_to_wps.py` escreve direto o **formato intermediário do WPS** (`ICON:YYYY-MM-DD_HH`) — não usa ungrib nem Vtable. Preenche níveis abaixo do solo (hidrostático) e converte o solo do ICON (T_SO/W_SO) para as 4 camadas do Noah (0–10, 10–40, 40–100, 100–200 cm).
4. `metgrid` roda com `fg_name='ICON'`; `num_metgrid_levels` é lido do `met_em` automaticamente (27 níveis + 1 = 28).

O opendata do DWD guarda só as rodadas mais recentes (~1 dia): para ciclos antigos use GFS.

## Mapas de tempo severo (`04_plot_severe.py`)
Arquivos `maps/<produto>_fHHH.png` a cada 3 h (`--step`) e `<produto>_max_fHHH.png` (máximo do período).

| Produto | Descrição |
|---|---|
| `sbcape` `mlcape` `mucape` | CAPE de superfície, camada mista (100 hPa) e mais instável (300 hPa) |
| `sbcin` `mlcin` `mucin` | CINH das mesmas parcelas |
| `sblcl` | altura do NCL (m AGL) |
| `srh01` `srh03` | helicidade relativa à tempestade 0–1 e 0–3 km |
| `bwd01` `bwd06` | cisalhamento 0–1 e 0–6 km |
| `scp` `stp` | Supercell Composite e Significant Tornado (camada fixa) |
| `refl_comp` `refl_1km` | refletividade simulada composta e a 1 km AGL (escala NWS) |
| `lapse75` `pwat` | gradiente 700–500 hPa; água precipitável |
| `uh` | helicidade de updraft 2–5 km (se `UP_HELI_MAX` existir no wrfout) |

Métodos (`scripts/wrfdiag.py`): parcela com ascensão pseudo-adiabática (Bolton 1980, RK4), temperatura virtual, sem carga de água,
integração em coordenada de pressão (validada contra integração independente: diferença < 1 % com 45 níveis).
SCP = (MUCAPE/1000)·(SRH03/50)·(BWD06/20)·(−40/MUCIN) e STP = (SBCAPE/1500)·((2000−SBLCL)/1000)·(SRH01/150)·(BWD06/20)·((200+SBCIN)/150),
com os limites usuais de cada termo — **versões de camada fixa**, não "effective layer".
**Hemisfério Sul:** movimento de tempestade de Bunkers *left-mover* e sinal da SRH invertido, para que valores positivos indiquem rotação ciclônica.

## Manifesto para navegador (RAW)
1. Após uma rodada: `bash scripts/05_publish_maps.sh` (copia os PNG para `maps/latest/` e roda `make_manifest.py`), depois `git add maps manifest.json && git commit && git push`.
2. Manifesto: `https://raw.githubusercontent.com/invnetor231/WRF-IMET-8KM/main/manifest.json` — cada item tem `raw_url`, `size`, `sha256`; o RAW aceita CORS.
3. `index.html` lê o manifesto e mostra os mapas com seletor de produto e controle de hora. O RAW serve HTML como texto puro: abra o `index.html` localmente ou via GitHub Pages.
