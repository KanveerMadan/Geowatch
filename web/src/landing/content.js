export const scenes = [
  { hash: 'earth', name: 'Earth', title: 'GeoWatch', line: 'See what the ground is made of, where water goes, and how places change.' },
  { hash: 'land', name: 'Land', title: 'Land classification', line: 'Every patch of ground, sorted into what it really is.' },
  { hash: 'water', name: 'Water', title: 'Floods', line: 'Nine kinds of flood, one water system.' },
  { hash: 'change', name: 'Change', title: 'Change detection', line: 'See what changed, where, and into what.' },
  { hash: 'start', name: 'Your area', title: 'Now see your area.', line: '' },
]

export const classes = [
  ['Water', '#317bbc', 'Waves'], ['Trees', '#348c64', 'Tree'],
  ['Built-up', '#eb745e', 'Buildings'], ['Farmland', '#e9c365', 'Grains'],
  ['Bare ground / construction', '#be8968', 'Mountains'], ['Other land (grass & shrubs)', '#a2bb74', 'Plant'],
  ['Snow / ice', '#e6f4f7', 'Snowflake'], ['Wetland', '#55bdb5', 'Drop'],
]

export const layers = ['Greenness (NDVI)', 'Building footprints']
export const floods = [
  ['River', 'A river spills over its banks.', 'Indus, Pakistan', 2022, 27.7, 68.8, 'fluvial'],
  ['Rain', 'Rain overwhelms city drainage.', 'New York City, US', 2021, 40.72, -73.9, 'pluvial / urban'],
  ['Waterlogging', 'Water lingers on low, flat land.', 'Sindh plains, Pakistan', 2022, 26.5, 67.8, 'waterlogging'],
  ['Flash flood', 'Runoff races through a catchment.', 'Valencia, Spain', 2024, 39.42, -.4, 'flash flood'],
  ['Coastal', 'Storm surge pushes seawater inland.', 'Fort Myers Beach, US', 2022, 26.45, -81.95, 'storm surge'],
  ['Glacial lake outburst', 'A mountain lake drains suddenly.', 'South Lhonak, India', 2023, 27.91, 88.20, 'GLOF'],
  ['Dam / embankment breach', 'A failed barrier releases stored water.', 'Derna, Libya', 2023, 32.76, 22.63, 'breach'],
  ['Snowmelt / ice jam', 'Thaw or blocked ice raises river levels.', 'Red River, US', 1997, 47.92, -97.04, 'snowmelt'],
  ['Compound', 'River flow, rain and surge combine.', 'Beira, Mozambique', 2019, -19.84, 34.84, 'compound'],
]

export const transitions = [
  ['Vegetation → built-up', '#fa7366'], ['Land → water', '#58bafa'],
  ['Water → land', '#f6cf60'], ['Bare → vegetation', '#80c895'],
  ['Vegetation → bare', '#bf916d'],
]
export const hotspots = [
  ['Gurugram', 28.46, 77.03, 0], ['Lagos', 6.52, 3.38, 0],
  ['Rondônia', -10.9, -62.3, 4], ['Aral Sea', 45.1, 59.1, 2],
  ['Dubai', 25.1, 55.14, 2], ['Three Gorges', 30.8, 111, 1], ['Loess Plateau', 36.8, 109.3, 3],
]
// An illustrative five-year comparison. NDVI is unitless. Buildings use footprint area.
export const example = [
  ['Water', -.12, -3.2, .04, 'High'], ['Trees', -.68, -6.3, .18, 'Medium'],
  ['Built-up', 2.35, 9.7, .32, 'High'], ['Farmland', -1.43, -8.6, .28, 'Medium'],
  ['Bare ground', -.12, -2.5, .08, 'Medium'], ['Greenness¹', -.03, -7.1, .01, 'Medium'],
  ['Buildings²', .84, 4.8, .17, 'High'],
]
export const credits = [
  ['Daylight & city lights', 'NASA Blue Marble Next Generation and VIIRS Black Marble, via GIBS. US government imagery.', 'https://www.earthdata.nasa.gov/data/tools/gibs'],
  ['Surface classes & relief', 'NASA LP DAAC, MCD12Q1 IGBP (2023) and ASTER GDEM (METI / NASA). Eight regrouped classes.', 'https://modis-land.gsfc.nasa.gov/landcover.html'],
  ['Cloud layer', 'Contains modified EUMETSAT data. Cloud composite by Matt Eason (CC0).', 'https://github.com/matteason/live-cloud-maps'],
  ['Rivers', 'Natural Earth 1:10m physical vectors. Public domain.', 'https://www.naturalearthdata.com/downloads/10m-physical-vectors/10m-rivers-lake-centerlines/'],
  ['Surface-water occurrence', 'Source: EC JRC/Google. Copernicus Global Surface Water 1984–2021. Pekel et al., Nature 540 (2016), 418–422.', 'https://global-surface-water.appspot.com/download'],
  ['Search', 'OpenStreetMap contributors and Nominatim, ODbL.', 'https://www.openstreetmap.org/copyright'],
  ['Satellite & effects', 'Original GeoWatch geometry and illustrative animations. Lighting follows UTC. Satellite motion is illustrative.', null],
]
