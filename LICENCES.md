# Data sources and licences (the public GeoWatch app)

GeoWatch is a **non-commercial research tool**. It runs on Google Earth Engine under Earth Engine's non-commercial terms, and some inputs carry non-commercial licences (marked below). Any commercial use needs these terms re-checked first.

| source | used for | licence | note |
|---|---|---|---|
| Google Earth Engine (platform) | all raster processing | [Earth Engine terms](https://earthengine.google.com/terms/), non-commercial project | non-commercial use only |
| Copernicus Sentinel-2 (`COPERNICUS/S2_HARMONIZED`, `S2_SR_HARMONIZED`) | ground cover, imagery, change | Copernicus open licence | attribution: "Contains modified Copernicus Sentinel data" |
| Copernicus Sentinel-1 (`COPERNICUS/S1_GRD`) | water and change | Copernicus open licence | attribution as above |
| Copernicus DEM GLO-30 (`COPERNICUS/DEM/GLO30_2024_1`) | terrain | Copernicus DEM licence (free, attribution) | "© DLR e.V. 2010-2014 and © Airbus Defence and Space GmbH 2014-2018, provided under COPERNICUS by the European Union and ESA" |
| **FABDEM** (`projects/sat-io/open-datasets/FABDEM`) | terrain | **CC BY-NC-SA 4.0** | **non-commercial; share-alike for derived products**; attribution: Hawker et al. 2022, University of Bristol / Fathom |
| **MERIT Hydro** (`MERIT/Hydro/v1_0_1`) | HAND, upstream area | dual **CC BY-NC 4.0** or ODbL 1.0 | used here under CC BY-NC 4.0 (non-commercial); attribution: Yamazaki et al. 2019 |
| JRC Global Surface Water (`JRC/GSW1_4`) | permanent / historic water | free use, attribution | EC JRC / Google |
| JRC GHSL built-up (`JRC/GHSL/P2023A/GHS_BUILT_S/2020`) | built-up share | CC BY 4.0 | EC JRC |
| Google Dynamic World (`GOOGLE/DYNAMICWORLD/V1`) | change context | CC BY 4.0 | Google / World Resources Institute |
| Google Open Buildings (v3 polygons, temporal v1) | buildings | CC BY 4.0 / ODbL (v3) | Google |
| NASA GPM IMERG V07 | rainfall | NASA open data policy | NASA |
| CHIRPS daily (`UCSB-CHG/CHIRPS/DAILY`) | rainfall | CC BY 4.0 | UCSB Climate Hazards Center |
| sat-io shoreline (`projects/sat-io/open-datasets/shoreline`) | distance to coast | per the source dataset (Sayre et al., global shoreline) | to confirm |
| Global sea-level time series (GTSM v3, ERA5 reanalysis; Copernicus CDS `sis-water-level-change-timeseries-cmip6`) | coastal floods: `data/flood/gtsm_max_2005_2024.npz`, the 2005–2024 maximum at each output point | Copernicus products licence (free, attribution) | "Contains modified Copernicus Climate Change Service information"; Muis et al. |
| Glacial Lake Outburst Flood Database v4.2 ([Zenodo 23370149](https://zenodo.org/records/23370149)) | lake scenario: `data/flood/glof_lakes_v42.json` (positions, volumes, areas) | CC BY 4.0 | Lützow, Veh et al.; changed: one entry per position |
| HydroSHEDS 15" (`WWF/HydroSHEDS`) | waterlogging inputs | HydroSHEDS licence (free, attribution) | Lehner et al. 2008 |
| ERA5-Land (`ECMWF/ERA5_LAND`) | waterlogging inputs | Copernicus products licence (free, attribution) | as GTSM |
| ESA WorldCover 2020 / 2021 | waterlogging inputs | CC BY 4.0 | © ESA WorldCover project |
| SoilGrids clay | waterlogging inputs | CC BY 4.0 | ISRIC |
| OpenStreetMap (Overpass) | roads, waterways, canals | ODbL 1.0 | © OpenStreetMap contributors |
| Esri World Imagery / reference labels (base map) | base map | Esri terms of use | attribution shown on the map |
| DataMeet Mumbai BMC wards | ward boundaries (Mumbai) | **to confirm** | cite the DataMeet repository |

Saved results live on the free server's temporary disk and can disappear after a restart or redeploy.

## ORBIT landing imagery

- Daylight comes from NASA Blue Marble Next Generation and night lights from the 2016 NASA VIIRS Black Marble, distributed by NASA GIBS. NASA imagery is generally public domain in the United States. [NASA media guidance](https://www.nasa.gov/nasa-brand-center/images-and-media/) · [Blue Marble](https://science.nasa.gov/earth/earth-observatory/blue-marble-next-generation/)
- The land palette is derived from the NASA LP DAAC MODIS MCD12Q1 IGBP classification (Friedl and Sulla-Menashe), 2023. [MODIS land cover](https://modis-land.gsfc.nasa.gov/landcover.html)
- The relief normals and ocean mask derive from the NOAA National Centers for Environmental Information ETOPO 2022 60 arc-second global surface elevation grid. NOAA federal data are public domain. [ETOPO Global Relief Model](https://www.ncei.noaa.gov/products/etopo-global-relief-model)
- Contains modified EUMETSAT data. Matt Eason's cloud processing and distribution are released under CC0. [Cloud data attribution](https://github.com/matteason/live-cloud-maps#licence--attribution)
- The Dubai pair comes from NASA Earth Observatory's World of Change series, using Terra ASTER observations on November 11, 2000 and April 25, 2011. The landing uses resized imagery and an illustrative difference overlay. [Dubai images and credits](https://science.nasa.gov/earth/earth-observatory/world-of-change/dubai/all-images/)
- GeoWatch generated the original ocean, atmosphere, sound, star field and scene compositions. The social sharing image and offline scene stills incorporate the imagery credited above.
