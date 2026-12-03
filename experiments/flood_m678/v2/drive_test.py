"""Owner 2026-12-03: one small Drive export test before any batch export uses Drive. Waits until round 3 is scored.
Exports a 40 x 40 cell SRTM patch to the Drive folder m678v2_exports, reads it back through the synced Drive folder,
and compares it cell by cell with the same interactive request. Writes drive_test.json. Deletes nothing."""
import glob, importlib.util, json, os, sys, time
import numpy as np
V2 = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, os.path.dirname(V2))
sp = importlib.util.spec_from_file_location("v2ee_batch", os.path.join(V2, "ee_batch.py")); B = importlib.util.module_from_spec(sp); sp.loader.exec_module(B)
OUT, FOLDER = os.path.join(V2, "drive_test.json"), "m678v2_exports"


def main():
    if os.path.exists(OUT) and json.load(open(OUT)).get("passed"):
        return
    B.wait_for_round3()
    import labels_m678 as LM
    from affine import Affine
    import susceptibility.hydro_rasters as HR
    ee = LM.init_ee()
    t, shape, crs = Affine(30, 0, 500000, 0, -30, 5800000), (40, 40), "EPSG:32633"
    img = ee.Image("USGS/SRTMGL1_003").rename("elev").toFloat()
    name = f"drive_test_{int(time.time())}"
    task = ee.batch.Export.image.toDrive(image=img, description=name, folder=FOLDER, fileNamePrefix=name, crs=crs,
                                         crsTransform=[30, 0, t.c, 0, -30, t.f], dimensions="40x40", maxPixels=10000,
                                         fileFormat="GeoTIFF")
    task.start()
    r, t0 = {"export": name, "passed": False}, time.time()
    while time.time() - t0 < 3600 and task.status()["state"] in ("UNSUBMITTED", "READY", "RUNNING"):
        time.sleep(30)
    st = task.status(); r["state"], r["error"] = st["state"], st.get("error_message", "")
    hit, t1 = [], time.time()
    while st["state"] == "COMPLETED" and not hit and time.time() - t1 < 900:
        hit = glob.glob(os.path.expanduser(f"~/Library/CloudStorage/GoogleDrive-*/My Drive/{FOLDER}/{name}*.tif")); time.sleep(15)
    r["seen_in_synced_drive"] = bool(hit)
    if hit:
        import rasterio
        with rasterio.open(hit[0]) as d:
            a, r["grid_matches"] = d.read(1).astype(float), bool(d.transform.almost_equals(t) and d.shape == shape)
        b = HR.compute_pixels(img, t, shape, crs, "drive test")["elev"]
        r["cells_equal"] = bool(a.shape == b.shape and np.allclose(a, b, equal_nan=True)); r["passed"] = r["grid_matches"] and r["cells_equal"]
    json.dump(r, open(OUT, "w"), indent=1); print(json.dumps(r), flush=True)


if __name__ == "__main__":
    main()
