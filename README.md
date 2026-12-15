# WRF-IMET-8KM

WRF-ARW a **8 km**, **50 h** de previsão, condições de contorno **GFS 0,25°** (3 em 3 h, via AWS Open Data).

## Domínio (padrão)
Lambert, centro −20°, −48° (Sudeste/Centro-Sul do Brasil), 250 × 220 pontos (2000 × 1760 km), 45 níveis, `time_step = 48 s`.
Para mudar o domínio, edite `e_we`, `e_sn`, `ref_lat`, `ref_lon`, `stand_lon`, `truelat1/2` em `config/namelist.wps` **e** `e_we`/`e_sn` em `config/namelist.input.template`.

## Física
Thompson (8) · RRTMG LW/SW (4/4) · YSU (1) + MM5 sfclay (1) · Noah LSM (2) · Kain-Fritsch (1).

## Requisitos
WRF ≥ 4.x e WPS compilados, dados `WPS_GEOG`, MPI, `curl`. Espaço: ~10 GB só de GFS por rodada.

## Uso
```bash
cp config/run.conf config/run.local.conf   # ajuste WRF_DIR, WPS_DIR, GEOG_DIR, NP, START_DATE
bash scripts/run_all.sh                    # download -> WPS -> real -> wrf
# ou etapa por etapa: 00_download_gfs.sh, 01_run_wps.sh, 02_run_wrf.sh
```
`START_DATE="auto"` usa o ciclo GFS mais recente; ou fixe, p. ex. `START_DATE="2026121500"`.
50 h = `run_days=2`, `run_hours=2`; saída horária em `run/<ciclo>/wrf/wrfout_d01_*`.
Como 50 h não é múltiplo de 3, o script baixa GFS até f051.

## Manifesto para navegador (RAW)
1. Suba o conteúdo para o repositório e rode `python3 scripts/make_manifest.py` (regenere a cada commit).
2. Manifesto RAW:
   `https://raw.githubusercontent.com/invnetor231/WRF-IMET-8KM/main/manifest.json`
3. Cada item tem `raw_url`, `size` e `sha256`; o RAW aceita CORS, então qualquer página pode usar `fetch()`.
4. `index.html` lista e copia as URLs. O RAW serve HTML como texto puro, então abra o `index.html` localmente ou via GitHub Pages.

> Se o `num_metgrid_levels` do seu `met_em` não for 34, confira com `ncdump -h met_em.d01.* | grep num_metgrid_levels` e ajuste o template.
