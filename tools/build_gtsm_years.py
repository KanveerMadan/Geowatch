"""Provenance: how data/flood/gtsm_max_2005_2024.npz's yearly inputs were read from the Copernicus CDS."""
import sys,os,zipfile,time,cdsapi,numpy as np
sys.path.insert(0,os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from validation import inputs as I, guard
D=os.path.expanduser('~/.cache/geowatch/validation/gtsm20'); os.makedirs(D,exist_ok=True)
for y in range(2005,2025):
    out=f'{D}/{y}.npz'
    if os.path.exists(out): continue
    guard.wait(str(y)); t=time.time(); z=f'{D}/{y}.zip'
    cdsapi.Client(quiet=True,progress=False).retrieve(I.GTSM_SET,{"variable":["total_water_level"],"experiment":["reanalysis"],"temporal_aggregation":["daily_maximum"],"year":[str(y)],"month":[f"{m:02d}" for m in range(1,13)],"version":["v3"]},z)
    mx=None; n=0; xy=None
    with zipfile.ZipFile(z) as f:
        for k,nm in enumerate(sorted(m for m in f.namelist() if m.endswith('.nc'))):
            p=f'{D}/tmp.nc'; open(p,'wb').write(f.read(nm))
            w=I._nc(p,'waterlevel'); x=I._nc(p,'station_x_coordinate').ravel(); yy=I._nc(p,'station_y_coordinate').ravel()
            assert xy is None or (np.array_equal(xy[0],x) and np.array_equal(xy[1],yy)); xy=(x,yy)
            a=np.fmax.reduce(w,axis=0); mx=a if mx is None else np.fmax(mx,a); n+=w.shape[0]
    os.remove(z); os.remove(p)
    np.savez_compressed(out+'.tmp.npz',x=xy[0],y=xy[1],mx=mx,days=n); os.replace(out+'.tmp.npz',out)
    print(y,n,mx.shape,float(np.nanmin(mx)),float(np.nanmax(mx)),round(time.time()-t),flush=True)
print('gtsm done')
