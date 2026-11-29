"""Bake ORBIT's geographic materials. Requires Pillow, NumPy, SciPy, rasterio and curl."""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import subprocess
import tempfile
import numpy as np
import rasterio
from rasterio.enums import Resampling
from PIL import Image, ImageFilter
from scipy.ndimage import gaussian_filter
from urllib.parse import urlencode
from xml.etree import ElementTree

WEB = Path(__file__).resolve().parents[1]
OUT = WEB / "public/landing"
CACHE = Path(tempfile.gettempdir()) / "geowatch-orbit-sources"
CACHE.mkdir(exist_ok=True)
DAY = OUT / "daylight"
DAY.mkdir(exist_ok=True)
WMS = "https://gibs.earthdata.nasa.gov/wms/epsg4326/best/wms.cgi?"
DEM = "https://www.ngdc.noaa.gov/mgg/global/relief/ETOPO2022/data/60s/60s_surface_elev_gtif/ETOPO_2022_v1_60s_N90W180_surface.tif"
DUBAI = "https://assets.science.nasa.gov/content/dam/science/esd/eo/woc/images/dubai/"


def fetch(name, url):
    dest = CACHE / name
    if not dest.exists():
        tmp = dest.with_suffix(".download")
        subprocess.run(["curl", "-fsSL", "--retry", "3", "--continue-at", "-", "--max-time", "1800", url, "-o", str(tmp)], check=True)
        tmp.replace(dest)
    return dest


def quadrant(layer, col, row, cols, rows, size, date="", fmt="jpeg"):
    lon, lat = -180 + col * 360 / cols, 90 - row * 180 / rows
    q = dict(SERVICE="WMS",VERSION="1.1.1",REQUEST="GetMap",LAYERS=layer,SRS="EPSG:4326",
             BBOX=f"{lon},{lat-180/rows},{lon+360/cols},{lat}",WIDTH=size,HEIGHT=size,FORMAT="image/"+fmt,STYLES="")
    if date:
        q["TIME"] = date
    return Image.open(fetch(f"{layer}-{date}-{cols}-{row}-{col}-{size}.{fmt}", WMS+urlencode(q)))


def daylight():
    def make(pair):
        x,y = pair
        dest = DAY / f"{x}-{y}.webp"
        if not dest.exists():
            quadrant("BlueMarble_NextGeneration",x,y,8,4,2048).convert("RGB").save(dest,quality=88,method=4)
    with ThreadPoolExecutor(max_workers=2) as pool:
        list(pool.map(make, ((x,y) for y in range(4) for x in range(8))))
    # Phone atlas is downsampled from the same 16k mosaic, so its albedo matches.
    phone=Image.new("RGB",(8192,4096))
    for y in range(4):
        for x in range(8):
            with Image.open(DAY/f"{x}-{y}.webp") as tile:
                phone.paste(tile.resize((1024,1024),Image.Resampling.LANCZOS),(x*1024,y*1024))
    phone.save(OUT/"day-8192.webp",quality=84)
    phone.resize((2048,1024),Image.Resampling.LANCZOS).save(OUT/"day-base.webp",quality=84)


def relief():
    with rasterio.open(fetch("etopo60.tif", DEM)) as ds:
        heights=ds.read(1,out_shape=(2048,4096),resampling=Resampling.average).astype("float32")
    lat=np.deg2rad(90-(np.arange(2048)+.5)*180/2048)
    metres=40075000/4096
    dx=(np.roll(heights,-1,axis=1)-np.roll(heights,1,axis=1))/(2*metres*np.maximum(.15,np.cos(lat[:,None])))
    dy=-np.gradient(heights,axis=0)/metres
    # Tangent slopes, east and north. A multiplier retains detail after 8-bit quantization.
    water=np.asarray(Image.open(CACHE/"surface-water-mask.png").resize((4096,2048),Image.Resampling.BILINEAR),dtype="float32")/255
    marine=water*(.56+.44*(1-np.exp(-np.maximum(-heights,0)/650)))
    packed=np.stack([np.clip(.5+dx*3,0,1),np.clip(.5+dy*3,0,1),marine],axis=-1)
    Image.fromarray((packed*255).astype("uint8")).save(OUT/"topography.webp",quality=94,method=4)


def coverage():
    # MODIS categories in metadata order: evergreen through salt water.
    group=[1,1,1,1,1,5,5,5,5,5,7,3,2,3,6,4,0,8,8]
    entries=ElementTree.parse(fetch("igbp.xml","https://gibs.earthdata.nasa.gov/colormaps/v1.3/MODIS_IGBP_Land_Cover_Type.xml"))
    lookup=np.full(1<<24,8,dtype="uint8")
    for i,entry in enumerate(entries.iter("ColorMapEntry")):
        r,g,b=map(int,entry.get("rgb").split(",")); lookup[(r<<16)|(g<<8)|b]=group[i]
    data=np.zeros((1024,2048),dtype="uint8")
    for y in range(2):
        for x in range(4):
            im=quadrant("MODIS_Combined_L3_IGBP_Land_Cover_Type_Annual",x,y,4,2,512,"2023-01-01","png")
            rgb=np.asarray(im.convert("RGB"),dtype=np.uint32)
            data[y*512:(y+1)*512,x*512:(x+1)*512]=lookup[(rgb[:,:,0]<<16)|(rgb[:,:,1]<<8)|rgb[:,:,2]]
    Image.fromarray(np.uint8(data==0)*255).save(CACHE/"surface-water-mask.png")
    weights=[]
    for i in range(9):
        # Preserve coherent cities and wetlands while smoothing fragmented farmland.
        sigma = 1.05 if i in (0,2,7) else 2.8
        strength = 1.7 if i in (2,7) else 1
        weights.append(gaussian_filter(np.float32(data==i),sigma=sigma,mode=("nearest","wrap"))*strength)
    w=np.stack(weights,axis=-1); ids=np.argsort(w,axis=-1)[:,:,-2:]
    mix=np.take_along_axis(w,ids,axis=-1)
    packed=np.dstack((ids[:,:,1]*28, ids[:,:,0]*28,255*mix[:,:,0]/np.maximum(.0001,mix.sum(axis=-1))))
    Image.fromarray(packed.astype("uint8")).save(OUT/"biomes.webp",lossless=True)


def dubai():
    for label,date in [("before","20001111"),("after","20110425")]:
        im=Image.open(fetch(f"dubai-{date}.jpg",DUBAI+f"dubai_ast_{date}_cyl.jpg")).convert("RGB")
        im.thumbnail((2048,2048),Image.Resampling.LANCZOS)
        im.save(OUT/f"dubai-{label}.webp",quality=91)


def ocean():
    """Periodic deep-water slope and crest field from a directional Phillips spectrum."""
    n=512
    rng=np.random.default_rng(101)
    k=2*np.pi*np.fft.fftfreq(n,d=180/n)
    kx,ky=np.meshgrid(k,k)
    k2=kx*kx+ky*ky
    safe=np.maximum(k2,1e-9)
    wind=(.92*kx+.39*ky)/np.sqrt(safe)
    spectrum=np.exp(-1/(safe*22**2))*(.18+.82*wind**4)*np.exp(-safe*.24**2)/safe**2
    spectrum[0,0]=0
    height=np.fft.fft2(rng.normal(size=(n,n)))*np.sqrt(spectrum)
    sx=np.fft.ifft2(1j*kx*height).real
    sy=np.fft.ifft2(1j*ky*height).real
    crest=np.fft.ifft2(k2*height).real
    texture=np.dstack((.5+sx/(7*sx.std()),.5+sy/(7*sy.std()),.5+crest/(7*crest.std())))
    Image.fromarray(np.uint8(np.clip(texture,0,1)*255)).save(OUT/"ocean-normal.webp",quality=94)


def atmosphere_sources():
    night=Image.new("RGB",(4096,2048))
    for y in range(2):
        for x in range(4):
            night.paste(quadrant("VIIRS_Black_Marble",x,y,4,2,1024,"2016-01-01"),(x*1024,y*1024))
    night.save(OUT/"night.webp",quality=85)
    cloud=Image.open(fetch("clouds.jpg","https://clouds.matteason.co.uk/images/4096x2048/clouds.jpg")).convert("L")
    cloud.save(OUT/"clouds.webp",quality=83)


if __name__ == "__main__":
    dubai()
    daylight()
    coverage()
    relief()
    ocean()
    atmosphere_sources()
