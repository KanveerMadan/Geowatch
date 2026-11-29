"""Bake ORBIT's equirectangular maps. Requires Python 3, Pillow, numpy and curl."""
import json
import subprocess
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.parse import urlencode
from xml.etree import ElementTree
import numpy as np
from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "public/landing"
CACHE = Path(tempfile.gettempdir()) / "geowatch-orbit-sources"
CACHE.mkdir(exist_ok=True)
OUT.mkdir(parents=True, exist_ok=True)
WMS = "https://gibs.earthdata.nasa.gov/wms/epsg4326/best/wms.cgi?"
COLORS = "https://gibs.earthdata.nasa.gov/colormaps/v1.3/MODIS_IGBP_Land_Cover_Type.xml"


def source(name, url):
    path = CACHE / name
    if not path.exists():
        tmp = path.with_suffix(".part")
        subprocess.run(["curl", "--fail", "--silent", "--show-error", "--location",
                        "--retry", "3", "--max-time", "120", url, "-o", str(tmp)], check=True)
        tmp.replace(path)
    return path


def globe(name, layer, size, date="", classified=False):
    canvas = Image.new("L" if classified else "RGB", (size, size // 2))
    for row in range(2):
        for col in range(4):
            width = size // 4
            west, north = -180 + col * 90, 90 - row * 90
            params = dict(SERVICE="WMS", VERSION="1.1.1", REQUEST="GetMap", LAYERS=layer,
                          SRS="EPSG:4326", BBOX=f"{west},{north-90},{west+90},{north}",
                          WIDTH=width, HEIGHT=width, FORMAT="image/png" if classified else "image/jpeg", STYLES="")
            if date:
                params["TIME"] = date
            file = source(f"{name}-{size}-{col}-{row}", WMS + urlencode(params))
            with Image.open(file) as im:
                if im.size != (width, width):
                    raise ValueError(file)
                tile = im.convert("RGB")
                if classified:
                    # An integer index texture lets the UI and shader share one editable palette.
                    rgb = np.asarray(tile, dtype=np.uint32)
                    keys = (rgb[:,:,0] << 16) | (rgb[:,:,1] << 8) | rgb[:,:,2]
                    tile = Image.fromarray(lut[keys])
                canvas.paste(tile, (col * width, row * width))
    return canvas


def save_levels(image, name, lossless=False):
    for width in (8192, 4096):
        level = image if image.width == width else image.resize((width, width // 2), Image.Resampling.NEAREST if lossless else Image.Resampling.LANCZOS)
        level.save(OUT / f"{name}-{width}.webp", quality=84, lossless=lossless, method=3)


def water_occurrence():
    """Reproject the JRC's published Web Mercator visualization into globe UVs."""
    side = 8
    atlas = np.zeros((side * 256, side * 256), dtype=np.uint8)
    def fetch_tile(pair):
        x, y = pair
        url = f"https://storage.googleapis.com/global-surface-water/tiles2021/occurrence/3/{x}/{y}.png"
        path = CACHE / f"occurrence-{x}-{y}.png"
        if not path.exists():
            result = subprocess.run(["curl", "-LsS", "--retry", "2", "--max-time", "45",
                                     "-w", "%{http_code}", "-o", str(path), url], capture_output=True, check=True)
            if result.stdout == b"404":
                Image.new("RGBA", (256,256)).save(path)
            elif result.stdout != b"200":
                path.unlink()
                raise RuntimeError(f"JRC tile returned {result.stdout!r}")
        tile = np.asarray(Image.open(path).convert("RGBA"), dtype=np.float32)
        return x, y, (tile[:,:,3] * (.32 + .68 * tile[:,:,2]/255)).astype(np.uint8)
    with ThreadPoolExecutor(max_workers=3) as executor:
        for x,y,tile in executor.map(fetch_tile, ((x,y) for y in range(side) for x in range(side))):
            atlas[y*256:(y+1)*256,x*256:(x+1)*256] = tile
    lat = np.deg2rad(90 - (np.arange(1024)+.5)*180/1024)
    row = (1 - np.arcsinh(np.tan(lat))/np.pi)*atlas.shape[0]/2
    valid = (row>=0) & (row<atlas.shape[0])
    output = np.zeros((1024,2048),dtype=np.uint8)
    output[valid] = atlas[row[valid].astype(int)]
    return Image.fromarray(output).resize((4096,2048),Image.Resampling.BILINEAR)


if __name__ == "__main__":
    day = globe("day", "BlueMarble_ShadedRelief", 8192)
    save_levels(day, "day")
    day.resize((1024, 512)).save(OUT / "day-small.webp", quality=82)
    del day
    night = globe("night", "VIIRS_Black_Marble", 4096, "2016-01-01")
    night.save(OUT / "night.webp", quality=85)
    del night
    clouds = source("clouds.jpg", "https://clouds.matteason.co.uk/images/4096x2048/clouds.jpg")
    Image.open(clouds).convert("L").save(OUT / "clouds.webp", quality=83)
    # Water, trees, built, crops, bare, other, snow, wetland. 255 is unclassified.
    groups = {1:1,2:1,3:1,4:1,5:1,6:5,7:5,8:5,9:5,10:5,11:7,12:3,13:2,14:3,15:6,16:4,17:0,255:8}
    lut = np.full(1 << 24, 8 * 28, dtype=np.uint8)
    for entry in ElementTree.parse(source("igbp.xml", COLORS)).iter("ColorMapEntry"):
        code = int(entry.get("sourceValue", "255").split(",")[-1])
        r,g,b = map(int, entry.get("rgb").split(","))
        lut[(r << 16) | (g << 8) | b] = groups[code] * 28
    cover = globe("igbp2023", "MODIS_Combined_L3_IGBP_Land_Cover_Type_Annual", 8192, "2023-01-01", True)
    save_levels(cover, "classes", True)
    water = cover.resize((4096,2048), Image.Resampling.NEAREST).point(lambda n: 255 if n == 0 else 0)
    relief = globe("relief", "ASTER_GDEM_Greyscale_Shaded_Relief", 4096).convert("L")
    # Packed terrain gradients and specular water mask.
    Image.merge("RGB", (relief, water, water)).save(OUT / "surface.webp", quality=88)
    url = "https://raw.githubusercontent.com/nvkelso/natural-earth-vector/master/geojson/ne_10m_rivers_lake_centerlines.geojson"
    rivers = json.loads(source("rivers.geojson", url).read_text())
    lines = Image.new("RGB",(4096,2048))
    draw = ImageDraw.Draw(lines)
    for feature in rivers["features"]:
        geom = feature["geometry"]
        groups = [geom["coordinates"]] if geom["type"]=="LineString" else geom["coordinates"]
        for group in groups:
            phase = 0
            for a,b in zip(group, group[1:]):
                ax,ay = (a[0]+180)*4096/360,(90-a[1])*2048/180
                bx,by = (b[0]+180)*4096/360,(90-b[1])*2048/180
                if abs(ax-bx) > 2048:
                    continue
                phase += ((ax-bx)**2+(ay-by)**2)**.5
                draw.line((ax,ay,bx,by), fill=(255,int(phase*5)%256,110),width=2 if feature["properties"].get("scalerank",9)<4 else 1)
    lines = Image.merge("RGB", (*lines.split()[:2], water_occurrence()))
    lines.save(OUT / "rivers.webp",lossless=True)
