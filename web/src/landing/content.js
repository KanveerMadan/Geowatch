export const scenes = [
  {hash:'earth',name:'Earth',eyebrow:'Earth observation',title:'GeoWatch',line:'See what the ground is made of, where water goes, and how places change.'},
  {hash:'land',name:'Land',eyebrow:'Surface composition',title:'Land classification',line:'Every patch of ground, sorted into what it really is.'},
  {hash:'water',name:'Water',eyebrow:'Ocean dynamics',title:'Floods',line:'Nine kinds of flood, one water system.'},
  {hash:'change',name:'Change',eyebrow:'The Dubai coast',title:'Change detection',line:'Watch Palm Jumeirah emerge from the Gulf.'},
  {hash:'start',name:'Explorer',title:'',line:''},
]
export const classes=[
  ['Water','#225b88'],['Trees','#377650'],['Built-up','#e38873'],['Farmland','#d6ba68'],
  ['Bare ground / construction','#c7956a'],['Other land (grass & shrubs)','#99aa76'],
  ['Snow / ice','#e1edf0'],['Wetland','#4fada1'],
]
export const floods=[
  ['River','A widening current spills outward.'],['Rain','Overlapping ripples gather under a squall.'],
  ['Waterlogging','Shallow pools spread and linger.'],['Flash flood','A narrow torrent accelerates.'],
  ['Coastal surge','A long wave front pushes ahead.'],['Glacial lake outburst','A sudden release sends a pulse downstream.'],
  ['Dam / embankment breach','Stored water fans through a gap.'],['Snowmelt / ice jam','Ice fragments thaw into dark water.'],
  ['Compound','Two flows meet and amplify.'],
]
export const transitions=[['Water → land','#f1c582'],['Coastal development','#b2dcd5']]
export const credits=[
  ['Earth in daylight','NASA Blue Marble Next Generation, via GIBS. US government imagery.','https://science.nasa.gov/earth/earth-observatory/blue-marble-next-generation/'],
  ['Earth at night','NASA VIIRS Black Marble. US government imagery.','https://science.nasa.gov/earth/earth-observatory/earth-at-night/'],
  ['Terrain','NOAA NCEI ETOPO Global Relief Model. Elevation gradients and bathymetry drive lighting. Public domain.','https://www.ncei.noaa.gov/products/etopo-global-relief-model'],
  ['Clouds','Contains modified EUMETSAT data. Cloud composite by Matt Eason (CC0).','https://github.com/matteason/live-cloud-maps'],
  ['Land cover','NASA LP DAAC MODIS combined IGBP, 2023. Classes generalized for a planetary view.','https://modis-land.gsfc.nasa.gov/landcover.html'],
  ['Dubai image pair','NASA Earth Observatory / Terra ASTER, November 2000 and April 2011. Same coastal scene, before and after Palm Jumeirah.','https://science.nasa.gov/earth/earth-observatory/world-of-change/dubai/all-images/'],
  ['Ocean world','GeoWatch procedural ocean. The surface disturbances illustrate flood mechanisms.'],
]
