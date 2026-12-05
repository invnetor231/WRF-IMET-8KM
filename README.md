# WRF IMET 8 km — site no Render + modelo no GitHub Actions

Tudo pode ser feito pelo celular (app do GitHub + painel do Render).

## Como funciona

```
GitHub Actions (2x/dia)          GitHub (branch "maps")           Render (Static Site)
GFS → WPS → WRF 8 km → PNG/GIF → manifest.json + imagens  ─────→  web/index.html (visualizador)
```

**Por que o WRF não roda no Render:** o WRF precisa de várias CPUs e dezenas de minutos/horas por rodada; as instâncias do Render (e o build) não aguentam. O Render só hospeda o visualizador; o cálculo roda no GitHub Actions (repositório público = grátis, 4 CPUs, limite de 6 h por execução).

## Produtos (id → o que é)

| Produto | Definição usada |
|---|---|
| SPC (tornado significativo) | **STP** (Significant Tornado Parameter, SPC, camada fixa): CAPE/1500 × (2000−LCL)/1000 × SRH 0–1 km/150 × shear 0–6 km/20 × (200+CIN)/150. É um **índice** (≥1 = ambiente favorável a tornado EF2+), não uma probabilidade em %. No hemisfério sul o cálculo usa o movimento "left-mover" e inverte o sinal da helicidade, para valores positivos = rotação ciclônica. |
| Refletividade simulada | `REFL_10CM` (Thompson), máximo na coluna, dBZ |
| Umidade | UR a 2 m (%), a partir de T2, Q2 e PSFC |
| Precipitação | chuva na última hora (mm) |
| Precipitação 3H / 24H | acumulado das últimas 3 h / 24 h (antes disso, desde o início da rodada) |
| Wind shear (10 m) | \|V(6 km) − V(10 m)\| em m/s |
| Wind shear (1.000 ft) | \|V(6 km) − V(1.000 ft ≈ 305 m AGL)\| em m/s |

CAPE, CIN e LCL vêm de uma parcela de superfície com cálculo simplificado, e o STP foi calibrado para os EUA; use como guia, não como previsão de tornado. Camadas e unidades do shear ficam em `pipeline/products.py` (constantes no topo).

## Passo a passo (celular)

1. **Descompacte o ZIP** no app Arquivos.
2. No GitHub (`invnetor231/WRF-IMET-8KM`) → **Add file → Upload files** e envie as pastas `web`, `pipeline`, `wrf` e os arquivos `render.yaml`, `README.md`.
3. Pastas que começam com ponto costumam ficar ocultas no celular. Por isso crie o workflow à mão: **Add file → Create new file**, nome `.github/workflows/wrf.yml`, cole o conteúdo de `workflow-wrf.yml` e faça o commit.
4. **Settings → Actions → General → Workflow permissions → Read and write permissions** → Save.
5. **Actions → "WRF 8km" → Run workflow** (deixe 24 h no teste).
   - A 1ª execução compila o WRF (≈1 h) e baixa o WPS_GEOG; as seguintes usam cache.
   - Se falhar, abra o job → baixe o artefato **logs** (ou leia o fim do log do passo "Rodar WRF").
6. Quando terminar, existirá a branch **`maps`** com as imagens.
7. **Render → New → Static Site** → escolha o repositório, Branch `main`, **Publish Directory = `web`**, Build Command vazio → Create. (Ou **New → Blueprint** usando o `render.yaml`.)
8. Abra a URL do Render: o visualizador mostra os produtos, slider de horas, play e botão GIF.

### Usar no seu site (cloudgod-gif-foto)
- Em `web/config.json`, `data_base` aponta para `https://raw.githubusercontent.com/invnetor231/WRF-IMET-8KM/maps`. Se mudar o repositório, mude aqui.
- Para embutir no site atual: `<iframe src="URL-DO-STATIC-SITE" style="width:100%;height:100vh;border:0"></iframe>`
- Ou use as imagens direto: `…/maps/refl/012.png`, `…/maps/refl/anim.gif`, `…/maps/manifest.json`.

## Ajustes (edite pelo celular)

- **Domínio, resolução, horas:** `wrf/domain.env` (padrão: 8 km, 250×250 pontos centrados em −22°, −50°, 24 h).
- **Horários:** `cron` no workflow (06:30 e 18:30 UTC pegam o GFS 00Z e 12Z).
- **Teste dos mapas sem WRF:** `python3 pipeline/make_test_wrfout.py t.nc && python3 pipeline/render_maps.py --wrfout t.nc --out out --gif`

## Pontos de atenção (leia)

- **O que foi testado:** o visualizador e a geração dos 8 mapas/GIFs/manifest (com dados sintéticos). **Não foi possível compilar nem rodar o WRF aqui**; Dockerfile, `run_wrf.sh` e o workflow seguem o procedimento padrão do WRF/WPS, mas a primeira execução pode pedir um ajuste (os logs dizem onde).
- **WPS_GEOG:** o padrão usa o pacote *low res*, com `geog_data_res='lowres'`. Se o `geogrid` reclamar, troque `GEOG_RES` em `wrf/domain.env` (por exemplo `default`) ou use outro pacote de dados estáticos.
- **Tempo de execução:** se a rodada passar de 6 h, reduza `E_WE/E_SN` ou `FORECAST_HOURS`. O log `wrf.log` mostra o tempo por passo.
- **Limite do cache do Actions:** 10 GB por repositório (imagem + WPS_GEOG cabem, mas com pouca folga).
- O GFS vem do bucket público da NOAA na AWS (`noaa-gfs-bdp-pds`).
- Rodar o WRF de verdade e com mais folga (domínio maior, mais horas) pede uma máquina própria ou VPS; os mesmos scripts funcionam lá (`docker build -t wrf-imet wrf` e `docker run` como no workflow).
