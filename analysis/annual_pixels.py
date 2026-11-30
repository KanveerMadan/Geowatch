"""One authenticated pixel request for both annual composites, including true colour."""
from datetime import date
from math import cos, pi

import numpy as np

from analysis.imagery import mercator_grid

DW = "GOOGLE/DYNAMICWORLD/V1"
OB = "GOOGLE/Research/open-buildings-temporal/v1"
BANDS = ["water", "trees", "grass", "flooded_vegetation", "crops", "shrub_and_scrub",
         "built", "bare", "snow_and_ice"]


def period(year, as_of):
    if not 2016 <= year <= as_of.year:
        raise ValueError("Year outside the available range")
    if year == as_of.year:
        end = as_of.replace(day=1)
        return [end.replace(year=end.year - 1).isoformat(), end.isoformat()]
    return [date(year, 1, 1).isoformat(), date(year + 1, 1, 1).isoformat()]


def grid_for(bbox):
    box = mercator_grid(bbox)
    tr, size = box["affineTransform"], box["dimensions"]
    metres = max(size["width"] * tr["scaleX"], -size["height"] * tr["scaleY"])
    side = max(1, round(metres * cos((bbox[1] + bbox[3]) * pi / 360) / 10))
    return mercator_grid(bbox, side)


def _empty(names):
    import ee
    return ee.Image.constant([0] * len(names)).rename(names).float().selfMask()


def _with_empty(collection, names):
    import ee
    return collection.merge(ee.ImageCollection([_empty(names)]))


def _land(region, dates):
    import ee
    def prepare(img):
        return img.select(BANDS).addBands(img.select("label").eq(4).rename("crop_days")).float()
    col = ee.ImageCollection(DW).filterBounds(region).filterDate(*dates).map(prepare)
    col = _with_empty(col, BANDS + ["crop_days"])
    return col.mean().addBands(col.select("water").count().rename("dw_n"))


def _optical(region, dates, year):
    import ee
    sr = year >= 2017
    names = ["red", "green", "blue", "ndvi", "ndvi2"]
    col = ee.ImageCollection("COPERNICUS/S2_SR_HARMONIZED" if sr else "COPERNICUS/S2_HARMONIZED")
    def prepare(img):
        if sr:
            scl = img.select("SCL")
            mask = scl.gte(4).And(scl.lte(6)).Or(scl.eq(11))
        else:
            mask = img.select("QA60").bitwiseAnd(3072).eq(0)
        ndvi = img.normalizedDifference(["B8", "B4"]).rename("ndvi")
        if not sr:
            ndvi = ndvi.updateMask(ee.Image.constant(0))
        return (img.select(["B4", "B3", "B2"], names[:3]).multiply(.0001)
                .addBands(ndvi).addBands(ndvi.pow(2).rename("ndvi2")).updateMask(mask).float())
    col = _with_empty(col.filterBounds(region).filterDate(*dates).map(prepare), names)
    return col.mean().addBands(col.select("ndvi").count().rename("ndvi_n"))


def _buildings(region, year):
    import ee
    year = min(year, 2023)
    names = ["foot", "foot_lo", "foot_hi", "density", "density_lo"]
    col = ee.ImageCollection(OB).filterBounds(region).filterDate(f"{year}-01-01", f"{year + 1}-01-01")
    def aggregate(img):
        score = img.select("building_presence")
        density = img.select("building_fractional_count").divide(ee.Image.pixelArea())
        layers = ee.Image.cat(score.gte(.5), score.gte(.65), score.gte(.35), density,
                              density.multiply(score.gte(.5))).rename(names)
        return layers.float().reduceResolution(ee.Reducer.mean(), maxPixels=1024)
    # reduce each source tile in its own native projection, including at UTM seams.
    return _with_empty(col.map(aggregate), names).mosaic()


def fetch(bbox, years, as_of):
    import ee
    from ingestion.gee_client import initialize_gee
    from analysis.stages import _set_ee_deadline, EE_REQUEST_DEADLINE_S
    grid = grid_for(bbox)
    shape = grid["dimensions"]
    if max(shape.values()) > 32768 or shape["width"] * shape["height"] * 200 > 48_000_000:
        raise ValueError("Area is too large for a single 10 m comparison")
    initialize_gee()
    _set_ee_deadline(EE_REQUEST_DEADLINE_S * 1000)
    region = ee.Geometry.Rectangle(list(bbox), geodesic=False)
    images = []
    for index, year in enumerate(years):
        dates = period(year, as_of)
        annual = ee.Image.cat(_land(region, dates), _optical(region, dates, year), _buildings(region, year))
        names = BANDS + ["crop_days", "dw_n", "red", "green", "blue", "ndvi", "ndvi2", "ndvi_n",
                         "foot", "foot_lo", "foot_hi", "density", "density_lo"]
        images.append(annual.select(names, [f"y{index}_{n}" for n in names]).unmask(-9999, False))
    image = ee.Image.cat(*images, ee.Image.pixelArea().rename("m2")).float()
    arr = ee.data.computePixels({"expression": image, "fileFormat": "NUMPY_NDARRAY", "grid": grid})
    def fields(i):
        return {n: np.where(arr[f"y{i}_{n}"] == -9999, np.nan, arr[f"y{i}_{n}"]) for n in names}
    return fields(0), fields(1), arr["m2"]
