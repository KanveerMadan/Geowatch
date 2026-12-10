# GeoWatch

GeoWatch is a map app for any small area: draw a box and it reports ground cover, change over time,
buildings and roads, and flood susceptibility by type. Each flood type is shown only where a frozen,
tested model exists for it, and it comes with that test's record. Everything else is marked unavailable,
with the reason.

- `web/` is the React + Vite front end, hosted on Vercel.
- `api.py` and `deploy/` are the FastAPI server, hosted on Render (`render.yaml`).
- `analysis/`, `ingestion/`, `vector/`, `susceptibility/`, `perception/` and `configs/` hold the analysis code.
  `validation/` holds only the frozen flood models and the code the app calls to score them.
- `results*/` hold the signed flood test records that the app shows.

The validation work lives in the private research repo
[geowatch-research](https://github.com/KanveerMadan/geowatch-research): the test plans, evaluators,
manifests, experiments, the paper, and the full history.

## Run locally

You need Python 3.12, Node 20 or later, and a Google Earth Engine project that is registered for
non-commercial use.

```sh
python3.12 -m venv geowatch-env && . geowatch-env/bin/activate
pip install -r deploy/requirements-api.txt pytest httpx
earthengine authenticate
echo "GEE_PROJECT_ID=<your-ee-project>" > .env
GEOWATCH_API_KEY=dev-key uvicorn deploy.asgi:app --port 8000    # http://127.0.0.1:8000/health

cd web && npm ci && npm run dev                                   # the app calls 127.0.0.1:8000
```

Tests: `python -m pytest tests/`, `node --test tests/*.mjs web/tests/*.mjs`, `cd web && npm run build`.

## Data sources and licences

GeoWatch is a **non-commercial research tool**. It runs on Google Earth Engine under Earth Engine's
non-commercial terms, and some of its inputs carry non-commercial licences (marked below). Check these
terms again before any commercial use.

| source | used for | licence | attribution / note |
|---|---|---|---|
| Google Earth Engine (platform) | all raster processing | [Earth Engine terms](https://earthengine.google.com/terms/), non-commercial | non-commercial use only |
| Copernicus Sentinel-2 (`COPERNICUS/S2_HARMONIZED`, `S2_SR_HARMONIZED`) | ground cover, imagery, change | Copernicus open licence | "Contains modified Copernicus Sentinel data" |
| Copernicus Sentinel-1 (`COPERNICUS/S1_GRD`) | water and change | Copernicus open licence | as above |
| Copernicus DEM GLO-30 (`COPERNICUS/DEM/GLO30_2024_1`) | terrain | Copernicus DEM licence (free, attribution) | "© DLR e.V. 2010-2014 and © Airbus Defence and Space GmbH 2014-2018, provided under COPERNICUS by the European Union and ESA" |
| **FABDEM** (`projects/sat-io/open-datasets/FABDEM`) | terrain | **CC BY-NC-SA 4.0** | **non-commercial; share-alike for derived products**; Hawker et al. 2022, University of Bristol / Fathom |
| **MERIT Hydro** (`MERIT/Hydro/v1_0_1`) | HAND, upstream area | **CC BY-NC 4.0** (dual-licensed with ODbL 1.0) | used under CC BY-NC 4.0; Yamazaki et al. 2019 |
| JRC Global Surface Water (`JRC/GSW1_4`) | permanent and past water | free use, attribution | EC JRC / Google |
| JRC GHSL built-up (`JRC/GHSL/P2023A/GHS_BUILT_S/2020`) | built-up share | CC BY 4.0 | EC JRC |
| Google Dynamic World (`GOOGLE/DYNAMICWORLD/V1`) | change context | CC BY 4.0 | Google / World Resources Institute |
| Google Open Buildings (v3 polygons, temporal v1) | buildings | CC BY 4.0 / ODbL (v3) | Google |
| NASA GPM IMERG V07 | rainfall | NASA open data policy | NASA |
| CHIRPS daily (`UCSB-CHG/CHIRPS/DAILY`) | rainfall | CC BY 4.0 | UCSB Climate Hazards Center |
| sat-io shoreline (`projects/sat-io/open-datasets/shoreline`) | distance to coast | per the source dataset | Sayre et al., global shoreline; licence to confirm |
| GTSM v3 sea-level series (ERA5; Copernicus CDS `sis-water-level-change-timeseries-cmip6`) | coastal floods: `data/flood/gtsm_max_2005_2024.npz` | Copernicus products licence (free, attribution) | "Contains modified Copernicus Climate Change Service information"; Muis et al. |
| Glacial Lake Outburst Flood Database v4.2 ([Zenodo 23370149](https://zenodo.org/records/23370149)) | lake scenario: `data/flood/glof_lakes_v42.json` | CC BY 4.0 | Lützow, Veh et al.; changed to one entry per position |
| HydroSHEDS 15" (`WWF/HydroSHEDS`) | waterlogging inputs; tracing dams upstream (context note) | HydroSHEDS licence (free, attribution) | Lehner et al. 2008 |
| GOODD global dam points ([figshare 9747686](https://doi.org/10.6084/m9.figshare.9747686)) | dam context note: `data/flood/goodd_dams.npz` | CC0 1.0 | Mulligan, van Soesbergen and Sáenz 2020 |
| NOAA NCEI Global Historical Tsunami Database, run-ups ([doi:10.7289/V5PN93H7](https://doi.org/10.7289/V5PN93H7)) | tsunami context note: `data/flood/tsunami_runups.npz` | unrestricted access (NOAA) | NOAA National Centers for Environmental Information |
| Natural Earth 10 m coastline | 30 m coastal flood (distance to the coast): `data/flood/ne_10m_coastline.zip` | public domain | Natural Earth |
| ERA5-Land (`ECMWF/ERA5_LAND`) | waterlogging inputs | Copernicus products licence (free, attribution) | as GTSM |
| ESA WorldCover 2020 / 2021 | waterlogging inputs | CC BY 4.0 | © ESA WorldCover project |
| SoilGrids clay | waterlogging inputs | CC BY 4.0 | ISRIC |
| OpenStreetMap (Overpass) | roads, waterways, canals; dams (context note) | ODbL 1.0 | © OpenStreetMap contributors |
| Esri World Imagery and reference labels | base map | Esri terms of use | shown on the map |
| DataMeet Mumbai BMC wards | Mumbai ward boundaries | to confirm | cite the DataMeet repository |

GRanD (Global Reservoir and Dam database) is not used: its terms allow non-commercial use only and forbid redistribution without written permission, so the dam note uses GOODD and OpenStreetMap.

Landing page imagery:

- Daylight from NASA Blue Marble Next Generation and night lights from the 2016 NASA VIIRS Black Marble,
  distributed by NASA GIBS (generally public domain in the United States).
- Land palette from NASA LP DAAC MODIS MCD12Q1 IGBP (Friedl and Sulla-Menashe), 2023.
- Relief normals and ocean mask from NOAA NCEI ETOPO 2022, 60 arc-second (public domain).
- Clouds: contains modified EUMETSAT data; Matt Eason's processing is released under CC0
  ([attribution](https://github.com/matteason/live-cloud-maps#licence--attribution)).
- Dubai pair: NASA Earth Observatory, World of Change, Terra ASTER, 11 Nov 2000 and 25 Apr 2011
  (resized, with an illustrative difference overlay).
- The ocean, atmosphere, sound, star field and scene compositions are original to GeoWatch.

Results saved on the free server live on its temporary disk. They can disappear after a restart or a
redeploy.
