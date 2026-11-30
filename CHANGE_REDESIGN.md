# Change over time

Open the Change tab after analysing an area. The headline and table compare the same ground in two years. Select a row to highlight gains and losses for that category, or select a map view to see all changes again. Hover on desktop or tap on a phone to inspect a 10 m cell. Advanced details opens the original monitoring tools. The area report and CSV use the selected pair.

## Reading the numbers

| Measure | Source and method |
| --- | --- |
| Water, trees, built-up, farmland, bare ground, other land, snow and wetland | Average the nine Dynamic World class scores across all usable scenes. Combine grass and shrub scores into other land. Assign one class per observed cell. Where bare or other land wins, count farmland when crops won at least a quarter of clear visits. This lets an off-season field retain evidence of cultivation. |
| Greenness | Mean of clear Sentinel-2 surface-reflectance NDVI observations per cell, then area-weighted mean across shared cells. Snow is retained. Cloud, shadow and invalid SCL classes are excluded. Surface reflectance begins in 2017, with partial coverage in the early years. |
| Building count | Sum Open Buildings Temporal fractional counts. Convert native counts to density before weighted averaging to the 10 m grid, then multiply by each cell’s ground area. Counts are model estimates. |
| Footprint area | Fraction of native building-presence pixels scoring at least 0.50, aggregated to 10 m and multiplied by ground area. The survey is annual through 2023 and has regional coverage. Both endpoints after 2023 reference one survey. |
| Before, after and swipe images | Cloud-masked mean RGB from the same annual windows in a fixed reflectance stretch. For 2016, use top-of-atmosphere imagery and QA60. Authenticated Earth Engine pixels supply both PNGs in the annual response. The seasonal swipe under Advanced retains its own authenticated imagery endpoint. |

Earlier years use January through December. For the analysis year, the window ends at the start of the analysis month and reaches back twelve months. The stored analysis date anchors the window and the report. For example, an analysis run in November 2026 compares November 2025 through October 2026 against calendar 2021 by default.

Only cells observed in both years contribute to land totals. The shares sum to 100% of that observed area before display rounding. Snow and wetland disappear only when both measured totals are zero. Missing footprints and missing NDVI are shown as unavailable. A building survey can measure zero within its coverage.

### Ranges and confidence

Land-cover ± is the absolute difference between the assigned-class area and the area obtained by weighting each cell by its average class probability. It measures sensitivity to the classification method. Greenness uses the area-weighted mean of each cell’s temporal standard error (clear-scene standard deviation divided by the square root of the observation count). Repeated satellite observations can be correlated. Footprint area uses the larger deviation at presence-score thresholds 0.35 and 0.65. Count sensitivity is the difference between the full fractional count and the count restricted to pixels scoring at least 0.50. These are descriptive sensitivity ranges, without a calibrated confidence-interval interpretation.

The change range adds the two endpoint ranges. Only a difference larger than this combined range gets a numeric change or a headline claim. The table and CSV retain both endpoint estimates. Relative change uses the magnitude of the earlier estimate as its denominator.

Below six median clear observations in either year, land cover and NDVI receive Low confidence with the year identified. Coverage below 80% also lowers confidence. Seasonal categories start at Medium. Strong disagreement between hard and probability-weighted area estimates downgrades normally High categories. Building confidence follows the common survey coverage. Clicking a confidence level reveals the reason.

### The maps

A land transition needs a new winning class, at least three observations per year and a leading-score margin of at least 0.08 in both years. High cell confidence requires eight observations and a 0.20 margin. For seasonal crop overrides, the margin is the crop observation share above 0.25, capped at 0.19. Ranked transitions use the ground area of cells meeting the same rule as the map. Purple captures clear transitions outside the six named colour families.

Greenness shows cell differences exceeding both temporal errors combined. Greater colour intensity indicates a larger difference. Building outlines trace connected changed **10 m cells**. A gain moves from under 25% footprint at the permissive threshold to at least 50% footprint at the strict threshold. A loss uses the reverse rule. These are approximate changes in occupied ground. The source’s effective resolution is 4 m and positions can shift between surveys.

### Runtime and cache

One authenticated Earth Engine pixel request returns both years of probabilities, crop frequency, observation counts, greenness moments, RGB, building estimates and ground area. The browser draws and inspects cells locally. The result store caches a successful pair atomically by bbox, model version, comparison version, years and resolved windows. Reopening a cached pair consumes no Earth Engine quota. Cold custom pairs use the imagery route’s existing access controls and the analysis worker pool. Admission limits apply only on a miss.

A Dwarka box at 77.03000–77.05042° E and 28.57100–28.58902° N covered 3.990 km². The cold 2021–2026 acquisition produced 200 × 201 cells in **35.27 s wall time** with **241.2 MiB peak process RSS** on the development Mac, including Python startup, Earth Engine initialization and writing the benchmark array. Median clear Dynamic World counts were 43 and 49. Hosted whole-job timing and process high-water memory are recorded separately during release verification.

### Production verification

The production deployment at commit `34c8fdb` was verified on 30 November 2026 with the same 3.990 km² Dwarka box. The complete GeoWatch analysis took **787.5 s** and reported **263.3 MiB** peak application-process RSS. Its cached default 2021–2026 annual comparison returned in **0.44 s**. A new 2017–2025 pair took **34.63 s**, returning ten rows and five ranked transitions. Chrome checks covered desktop and 390 px phone layouts, the table, category selection, every map view, cell inspection, slider imagery, Advanced details, the year picker and the area report. The phone and desktop captures are stored beside this document in `docs/change-redesign/`.

Sources include [Dynamic World](https://developers.google.com/earth-engine/datasets/catalog/GOOGLE_DYNAMICWORLD_V1), [Sentinel-2 surface reflectance](https://developers.google.com/earth-engine/datasets/catalog/COPERNICUS_S2_SR_HARMONIZED), [Sentinel-2 top-of-atmosphere reflectance](https://developers.google.com/earth-engine/datasets/catalog/COPERNICUS_S2_HARMONIZED), and [Google Open Buildings 2.5D Temporal](https://sites.research.google/gr/open-buildings/temporal/).
