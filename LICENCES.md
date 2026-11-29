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
| OpenStreetMap (Overpass) | roads, waterways | ODbL 1.0 | © OpenStreetMap contributors |
| Esri World Imagery / reference labels (base map) | base map | Esri terms of use | attribution shown on the map |
| DataMeet Mumbai BMC wards | ward boundaries (Mumbai) | **to confirm** | cite the DataMeet repository |

Saved results live on the free server's temporary disk and can disappear after a restart or redeploy.

## ORBIT landing imagery

- The globe uses NASA Blue Marble Next Generation with shaded relief and the 2016 VIIRS Black Marble via [NASA GIBS](https://www.earthdata.nasa.gov/data/tools/gibs). NASA imagery is generally public domain in the United States. The landing page uses the images under [NASA media usage guidance](https://www.nasa.gov/nasa-brand-center/images-and-media/).
- The eight surface classes regroup 2023 IGBP categories from the NASA LP DAAC MODIS MCD12Q1 product (Friedl and Sulla-Menashe). The relief channel derives from ASTER GDEM, a product of METI and NASA. Both are distributed via GIBS under Earthdata open data terms. [MODIS land cover](https://modis-land.gsfc.nasa.gov/landcover.html)
- Contains modified EUMETSAT data. The bundled cloud snapshot is from Matt Eason’s CC0 processing and distribution of EUMETSAT cloud imagery. [Attribution and licence](https://github.com/matteason/live-cloud-maps#licence--attribution)
- The river centerlines are public-domain Natural Earth data. [Natural Earth](https://www.naturalearthdata.com/about/terms-of-use/)
- Source: EC JRC/Google. The water glow uses the Global Surface Water occurrence visualization for 1984–2021, supplied under the Copernicus Programme. Jean-François Pekel, Andrew Cottam, Noel Gorelick and Alan S. Belward, “High-resolution mapping of global surface water and its long-term changes,” Nature 540, 418–422 (2016). [Data and licence](https://global-surface-water.appspot.com/download) · [DOI](https://doi.org/10.1038/nature20584)
- The Delhi patch, spacecraft, orbit rings, beacons, change examples, generated sound and rendering code are original GeoWatch material. The scene stills and sharing image include the credited source imagery. Place search uses the existing OpenStreetMap Nominatim integration.
