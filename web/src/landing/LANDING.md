# ORBIT

The root opens a five-stop orbital journey. Use the wheel, swipe vertically, press the arrow keys, Page Up, Page Down or Space, or select a scene on the rail. Start analysis flies to the final Earth. Choose a place and start analysis again to enter the explorer. Esc and Skip intro go directly to the map. Skipping makes the explorer shortcut more prominent on later visits. The ORBIT mark replays the journey.

## Routing and release

The entry module lazily loads the landing, explorer or printable report. An existing query key (`bbox`, `job`, `tab` or `report`) bypasses ORBIT, including an empty or invalid value. The explorer and report retain their own validation. The only Vercel rewrite serves `index.html` for `/app`. Scene hashes include `#earth`, `#land`, `#water`, `#change` and `#start`.

The final search calls the explorer’s Nominatim client on submission and accepts its coordinate syntax. It hands a one-kilometre box centred on the selected point to the existing bbox route. The visitor chooses whether to submit an analysis in the explorer.

## Rendering

React Three Fiber runs a perspective camera along a row of five globes. The scene index drives eased depth travel. Reversing navigation reverses the path. Paper-white typography, subdued controls and data colours keep the visible surface legible. Reduced motion cuts to the destination and suppresses streaks, pulsing and drift. The mobile layout moves controls below the planet. Hidden documents pause rendering.

The solar calculation uses UTC, fractional year, solar declination and the equation of time. Geography stays fixed to the texture. A sun-relative view reveals different longitudes throughout the day. Both Earth scenes combine daylight, city lights, a relief and water mask, offset cloud shadows, a second cloud sphere and a thin atmosphere. Only illumination and the clock are current. The imagery consists of composites.

The land shader sweeps from true colour to a categorical index map. The legend and shader share the same palette. The illustrative Delhi inset resolves the surface into streets and patches. Footprint mode adds extruded blocks to the globe’s Delhi tile. NDVI is a greenness illustration derived from class identity.

The water shader combines Natural Earth paths, a cartographic phase along each line, the EC JRC/Google occurrence map, coastal pulses and nine local effects. Event locations and times identify historical examples. Animated spread and flow are illustrative. The change surface uses a globe-space wipe, seven geographic hotspots and a two-ended year range. All summary numbers are illustrative. Building footprint comparisons end in 2023.

## Editing

- Edit scene names and text, the eight class colours and icons, extra layers, flood names and places, change hotspots, example values and credits in `content.js`.
- Keep class order aligned with the documented IGBP mapping in the texture baker. Renaming a class or changing its colour requires only a content edit.
- Edit the GLSL in `shaders.js`, the flight path and spacecraft in `OrbitCanvas.jsx`, the local city illustration in `CityPatch.jsx` and control panels in `Panels.jsx`.
- `orbit.css` owns landing layout and reduced-motion rules. Static fallback images use separate landscape and portrait crops for each stop.

## Local development and assets

From `web/`, run `npm ci` then `npm run dev`. Build with `npm run build`. Test with `node --test web/tests/*.mjs tests/test_web_logic.mjs tests/test_web_geometry.mjs` from the repository root. The geometry checks expect the project's Python environment at `geowatch-env`.

To rebake imagery, install Pillow and NumPy for Python 3 and make curl available. From `web/` run `python3 scripts/build-orbit-textures.py`. The script downloads public sources into the system temporary directory, processes the global maps in quadrants and writes compressed assets to `public/landing/`. It requires no credentials or Earth Engine jobs. The cloud snapshot changes if its cached source is removed. Capture a clean frame of each planet at desktop and phone sizes to refresh the static images. Save the shared 1200 × 630 arrival image as `orbit-og.jpg`.

Runtime additions are `three` and `@react-three/fiber`. The planet renderer loads only on the landing route. A small Earth texture and scene still provide the arrival frame, followed by an 8192-pixel desktop or 4096-pixel phone daylight map. The indexed class texture and rivers load on approach. Night, cloud and packed relief maps are 4096 pixels wide.

## Design decisions

- Built an opt-in synthesized hum and a short pitch sweep for flights. This works without streaming an audio file.
- Built a sun-relative view and a UTC readout to show when the lighting is being calculated.
- Built an original spacecraft with gridded solar cells, a lens and antenna. Its movement is illustrative. A live Sentinel tracker would require orbital elements with a freshness guarantee.
- Kept personal location opt-in through search. A time zone can span multiple countries and gives an unreliable location marker.
- Kept the flyby on all five stops. The land scan and change wipe each reveal the new layer on arrival.
- Used direct Three.js geometry and shader materials inside Fiber. The halos, shadows and water shimmer render without extra post-processing passes.
- A next improvement would be GPU timing on physical mid-range Android and iOS devices to tune texture residency and pixel ratios.

## Historical references

- Indus flooding and standing water in Sindh, 2022. [NASA Earth Observer](https://assets.science.nasa.gov/content/dam/science/esd/earth-observer/2023/EO%20Jan-Feb%202023-Digital%20508.pdf)
- New York City rainfall, 2021. [National Weather Service flash flood emergency](https://www.weather.gov/media/okx/Ida/FFW40_NYC.pdf)
- Valencia flash floods, 2024. [European Space Agency](https://www.esa.int/media/valencia-flood-disaster)
- Hurricane Ian surge, 2022. [National Hurricane Center](https://www.nhc.noaa.gov/data/tcr/AL092022_Ian.pdf)
- South Lhonak outburst, 2023. [ISRO imagery](https://www.isro.gov.in/ISRO_EN/Satellite_studies_South_Lhonak_Lake.html)
- Derna dam failures, 2023. [World Meteorological Organization](https://wmo.int/sites/default/files/2024-03/Supplement_2023%20-%20Layout_v1.pdf)
- Red River snowmelt, 1997. [National Weather Service](https://www.weather.gov/owp/oh_Dis_Svy_RedR_Apr97_Append_A)
- Cyclone Idai at Beira, 2019. [World Meteorological Organization](https://wmo.int/media/news/tropical-cyclone-idai-hits-mozambique)

## Shipped asset sizes

| Asset | Size |
| --- | ---: |
| classes-4096.webp | 260 KiB |
| classes-8192.webp | 852 KiB |
| clouds.webp | 1048 KiB |
| day-4096.webp | 566 KiB |
| day-8192.webp | 2286 KiB |
| day-small.webp | 39 KiB |
| night.webp | 319 KiB |
| orbit-og.jpg | 137 KiB |
| phone-change.webp | 14 KiB |
| phone-earth.webp | 24 KiB |
| phone-land.webp | 36 KiB |
| phone-start.webp | 24 KiB |
| phone-water.webp | 20 KiB |
| rivers.webp | 537 KiB |
| still-change.webp | 55 KiB |
| still-earth.webp | 96 KiB |
| still-land.webp | 144 KiB |
| still-start.webp | 88 KiB |
| still-water.webp | 83 KiB |
| surface.webp | 552 KiB |
