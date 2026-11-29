# ORBIT

GeoWatch serves the journey at `/` and the explorer at `/app`. Existing `bbox`, `job`, `tab` and `report` links bypass the journey. An arrival, three observational scenes and the real explorer share one navigation rail. Deep links use `#earth`, `#land`, `#water`, `#change` and `#start`.

## Camera and controls

Wheel or touch displacement accumulates as a continuous path coordinate. A time-based damper moves one perspective camera along a Catmull–Rom spline. Stopping a gesture between planets leaves the camera there. Reversing follows the same path. Rail links and keyboard navigation drive that same coordinate. Esc and Skip intro open the explorer immediately. Reduced motion removes decorative drift, streaks and bloom modulation during idle views and permits manual wipe control. A static set of portrait and landscape images supports devices without WebGL.

## What the planets show

- **Earth.** The eye begins at a sun-relative longitude computed from UTC, solar declination and the equation of time. A moving observer reveals the revolving globe while the solar terminator stays geographically correct. NOAA ETOPO slopes light mountains, a MODIS water mask and depth-dependent roughness control the ocean reflection, and VIIRS lights illuminate the night side. A separate cloud shell samples a drifting density field at multiple depths, with local illumination and a displaced ground shadow.
- **Atmosphere.** Seven samples through the curved atmosphere integrate altitude-dependent Rayleigh and Mie density. Four sunward samples estimate transmittance at each step, including twilight and the planet's shadow. Where floating-point colour buffers are available, the renderer applies a restrained luminance bloom and an ACES display transform to a half-float HDR target.
- **Land.** The 2023 MODIS IGBP map is regrouped into eight classes. Weighted spatial filtering generalizes small fragments while retaining coherent wetlands and city regions. The two dominant classes and their blend weight are baked per texel. The same geographic lighting, atmosphere and relief shade the palette. Selecting a class increases its radiance and dims the others.
- **Water.** This ocean world uses a periodic wave-normal map baked from a directional Phillips spectrum, sampled at two moving scales, a roughness-dependent microfacet reflection, subsurface tint and crest foam. Each flood control rotates a distinct local disturbance into view. The phenomena are illustrative. The ocean shader samples no geographic imagery.
- **Change.** The sweep starts on the whole Earth. A continuous geographic zoom on the curved surface narrows to Palm Jumeirah and the nearby coast. The two aligned NASA Earth Observatory ASTER scenes are from November 2000 and April 2011. The water-to-land tint uses image differences and dark-water pixels. Coastal development is an illustrative difference overlay. The automatic wipe can also be moved directly.
- **Explorer.** The terminal Earth faces the explorer's initial center in Africa. Its projected radius follows MapLibre's zoom, latitude and perspective. The existing app mounts underneath, requests its own Esri tiles and takes over at `/app`. A bounded wait keeps the controls accessible if a tile service is unavailable. Browser Back returns to the journey.

## Editing and rebuilding

Edit scene copy, class colour, flood names and descriptions, change legend and credits in `content.js`. Edit optical and water materials in `shaders.js`, camera framing and tile residency in `OrbitCanvas.jsx`, and the page controls in `Landing.jsx`. The interface uses Geist and the explorer's existing design dependencies. Three.js and React Three Fiber are loaded on the landing route.

From `web/`, install with `npm ci`, run `npm run dev`, and build with `npm run build`. Run the Node suites from the repository root with `node --test web/tests/*.mjs tests/test_web_logic.mjs tests/test_web_geometry.mjs`. The geometry suite expects the project Python environment at `geowatch-env`.

To regenerate the geographic assets, install Pillow, NumPy, SciPy and rasterio and run `python3 scripts/build-orbit-textures.py` from `web/`. The script uses public NASA and NOAA downloads and curl. Cached source files stay in the system temporary directory. ETOPO's global source GeoTIFF is approximately 466 MB. The script resamples the elevation raster before calculating slopes. No Earth Engine quota or credentials are required.

The desktop daylight mosaic is 16384 × 8192 across 32 independently compressed tiles. At most twelve nearby high-resolution surface tiles are resident per close Earth. A small global texture preserves coverage while they load. The phone atlas is 8192 × 4096 on capable GPUs. The night, topography and cloud textures are 4096 × 2048. Refresh the rendered static images and the Open Graph image when changing the composition or materials.

## Design choices

The camera supplies the satellite viewpoint. The spacecraft model, map inset, flood beacons, numerical example table and separate final search page have been retired. An optional synthesized hum stays off until requested. Personal location is never inferred. Historical source imagery, cloud data and global products are credited in the interface and in the repository licence file.
