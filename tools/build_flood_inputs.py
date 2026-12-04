"""Provenance: builds data/flood/gtsm_max_2005_2024.npz and glof_lakes_v42.json. usage: build_flood_inputs.py OUT_DIR"""
import os,sys,json,zipfile,hashlib,numpy as np, xml.etree.ElementTree as ET
OUT=sys.argv[1]
D=os.path.expanduser('~/.cache/geowatch/validation/gtsm20')
mx=None; days=0; xy=None
for y in range(2005,2025):
    z=np.load(f'{D}/{y}.npz'); assert xy is None or np.array_equal(xy[0],z['x']); xy=(z['x'],z['y']); days+=int(z['days'])
    a=z['mx']; a=np.where((a>-10)&(a<20),a,np.nan); mx=a if mx is None else np.where(np.isfinite(mx)&np.isfinite(a),np.fmax(mx,a),np.nan)
print(days,len(mx),np.isfinite(mx).sum())
np.savez_compressed(f'{OUT}/gtsm_max_2005_2024.npz',lon=xy[0].astype(np.float32),lat=xy[1].astype(np.float32),level_m=mx.astype(np.float32),years=np.array([2005,2024]))
p=os.path.expanduser('~/.cache/geowatch/flood_m678/archives/glof.ods')
raw=open(p,'rb').read(); r=ET.fromstring(zipfile.ZipFile(p).read('content.xml'))
T='{urn:oasis:names:tc:opendocument:xmlns:table:1.0}'
def cells(rw):
    o=[]
    for c in rw:
        if c.tag.endswith('table-cell'): o+=[''.join(c.itertext()).strip()]*min(int(c.get(T+'number-columns-repeated','1')),60)
    return o
def num(s):
    try: return float(s.replace(' ','').replace(',','.')) if s else None
    except ValueError: return None
L={}; bad=0
for s in r.iter(T+'table'):
    rows=[cells(x) for x in s.iter(T+'table-row')]
    if not rows: continue
    h=rows[0]
    if 'Longitude' not in h: continue
    ix={k:h.index(k) for k in ('Lake','Glacier','Country','Lake_type','Longitude','Latitude','Mean_Flood_Volume_V0','Lake_area_before')}
    for x in rows[3:]:
        x=x+['']*(60-len(x)); g={k:x[i] for k,i in ix.items()}
        lo,la=num(g['Longitude']),num(g['Latitude'])
        if lo is None or la is None or not(-180<=lo<=180 and -90<=la<=90): bad+=1; continue
        if lo==0 and la==0: bad+=1; continue
        key=(round(lo,3),round(la,3))
        e=L.setdefault(key,{'name':g['Lake'] or g['Glacier'] or 'unnamed','country':g['Country'],'dam':g['Lake_type'],'lon':lo,'lat':la,'v0_m3':None,'area_m2':None,'records':0})
        e['records']+=1
        v=num(g['Mean_Flood_Volume_V0']); a=num(g['Lake_area_before'])
        if v and v>0: e['v0_m3']=max(e['v0_m3'] or 0,v*1e6)
        if a and a>0: e['area_m2']=max(e['area_m2'] or 0,a)
ls=sorted(L.values(),key=lambda e:(e['lon'],e['lat']))
print(len(ls),bad,sum(e['v0_m3'] is not None for e in ls),sum(e['v0_m3'] is None and e['area_m2'] is not None for e in ls))
vs=[e['v0_m3'] for e in ls if e['v0_m3']]; print(np.percentile(vs,[0,50,99,100])); ar=[e['area_m2'] for e in ls if e['area_m2']]; print(np.percentile(ar,[0,50,99,100]))
print([e for e in ls if abs(e['lon']-77.613)<.02 and abs(e['lat']-33.617)<.02])
json.dump({'source':'Glacier lake outburst flood database v4.2 (Lützow, Veh et al.), Zenodo','source_sha256':hashlib.sha256(raw).hexdigest(),
 'rule':'one entry per distinct published lake position (0.001 degrees); largest published mean flood volume V0, else largest published lake area before an outburst','lakes':ls},open(f'{OUT}/glof_lakes_v42.json','w'),indent=None,ensure_ascii=False,separators=(',',':'))
