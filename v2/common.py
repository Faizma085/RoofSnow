"""Shared configuration, exact V4 grid conventions, and safe I/O."""
from pathlib import Path
import hashlib, json, re, math, logging
import numpy as np
import pandas as pd
import rasterio as rio
from rasterio.features import geometry_mask
from rasterio.warp import reproject, Resampling, transform_geom
from pyproj import CRS, Transformer
from shapely.geometry import box, mapping

CITIES = dict((x[0],x[1:]) for x in [
 ('Harbin','Heilongjiang',126.63,45.75),('Qiqihar','Heilongjiang',123.96,47.34),
 ('Daqing','Heilongjiang',125.10,46.59),('Jiamusi','Heilongjiang',130.32,46.80),
 ('Mudanjiang','Heilongjiang',129.60,44.58),('Changchun','Jilin',125.32,43.88),
 ('Jilin','Jilin',126.55,43.84),('Siping','Jilin',124.35,43.17),
 ('Shenyang','Liaoning',123.43,41.81),('Fushun','Liaoning',123.95,41.88),
 ('Anshan','Liaoning',122.99,41.11),('Dalian','Liaoning',121.62,38.92)])
SIN = '+proj=sinu +R=6371007.181 +nadgrids=@null +units=m +no_defs'
MONTHS = (1,2,3,4,10,11,12)
PRODUCTS = ('S2_20m','Landsat_30m','ERA5_daily','MOD10A1','MYD10A1','MOD11A1','MYD11A1')
THRESHOLDS = (20,30,40,50)
SNOW_THRESHOLDS = (5,10,20)
STATIC = ('GHSL_built_surface_10m_2018','GHSL_built_surface_100m_2015','GHSL_built_surface_100m_2020','GHSL_built_surface_100m_2025','GHSL_height_2018','GHSL_characteristics_2018','WorldCover_2020','WorldCover_2021','Copernicus_DSM_30m')
LOG=logging.getLogger('naturecity')

def winter_start(d):
    d=pd.Timestamp(d);return d.year if d.month>=10 else d.year-1

def season_dates(y):
    return pd.date_range(f'{y}-10-01',f'{y+1}-04-30')

def season_months(y):
    return [f'{y}{m:02d}' for m in (10,11,12)]+[f'{y+1}{m:02d}' for m in (1,2,3,4)]

def roi_for(city):
    _,lon,lat=CITIES[city]; crs=CRS.from_epsg(32600+math.floor((lon+180)/6)+1)
    x,y=Transformer.from_crs(4326,crs,always_xy=True).transform(lon,lat)
    return box(x-12000,y-12000,x+12000,y+12000),crs

def product_crs(ds,product):
    if ds.crs is None: raise ValueError(f'Missing CRS: {ds.name}')
    if product.startswith(('MOD','MYD')):
        # Original V4 MODIS native grids have an incorrect ellipsoid in WKT.
        # Validate grid spacing and sinusoidal name before replacing metadata.
        if 'sinusoidal' not in ds.crs.to_wkt().lower() or not (450<abs(ds.transform.a)<950):
            raise ValueError(f'Unexpected MODIS grid: {ds.name}: {ds.crs}, {ds.transform}')
        return SIN
    return ds.crs

def roi_mask(ds,roi,crs,product,buffer=0):
    if product in ('S2_20m','Landsat_30m') and ds.crs==rio.crs.CRS.from_user_input(crs):
        if roi.intersection(box(*ds.bounds)).area/roi.area < .995:raise ValueError(f'Optical raster covers less than 99.5% of the expected window: {ds.name}. Check missing tiles.')
    geom=transform_geom(crs,product_crs(ds,product),mapping(roi.buffer(buffer) if buffer else roi))
    mask=geometry_mask([geom],ds.shape,ds.transform,invert=True)
    if not mask.any(): raise ValueError(f'ROI does not intersect {ds.name}; check CRS and city')
    return mask

def clean(a,nd=-9999):
    a=np.asarray(a,dtype='float32').copy()
    bad=~np.isfinite(a)|(a==-9999)
    if nd is not None: bad|=(a==nd)
    a[bad]=np.nan;return a

def groups(ds):
    result={}
    for i,name in enumerate(ds.descriptions,1):
        if name and re.match(r'^\d{8}_',name):
            d=pd.to_datetime(name[:8],format='%Y%m%d');key=name[9:]
            if key in result.setdefault(d,{}): raise ValueError(f'Duplicate band {name}: {ds.name}')
            result[d][key]=i
    if not result and not any('NO_OBSERVATIONS' in (v or '') for v in ds.descriptions):
        raise ValueError(f'No dated band descriptions: {ds.name}. Do not infer date order.')
    return dict(sorted(result.items()))

def read_selected(ds,grp,keys):
    # One file, only necessary bands; no multi-year raster stacks in RAM.
    for date,b in grp.items():
        absent=set(keys)-b.keys()
        if absent: raise ValueError(f'{ds.name} {date.date()}: missing bands {absent}')
    inds=[b[k] for b in grp.values() for k in keys]
    if not inds:return {}
    raw=ds.read(inds)
    return {d: {k:raw[j*len(keys)+i] for i,k in enumerate(keys)} for j,d in enumerate(grp)}

def align(path,ds,band=1,resampling=Resampling.nearest,src_product='',dst_product=''):
    out=np.full(ds.shape,np.nan,dtype='float32')
    if path is None:return out
    with rio.open(path) as s:
        if isinstance(band,str):
            if band not in s.descriptions: raise ValueError(f'Missing {band} in {path}')
            band=s.descriptions.index(band)+1
        reproject(clean(s.read(band),s.nodata),out,src_transform=s.transform,src_crs=product_crs(s,src_product),src_nodata=np.nan,dst_transform=ds.transform,dst_crs=product_crs(ds,dst_product),dst_nodata=np.nan,resampling=resampling)
    return out

def frac(n,d):return float(n/d) if d else np.nan

def mean(a):return float(np.mean(a)) if len(a) else np.nan

def sha256(p):
    h=hashlib.sha256()
    with open(p,'rb') as f:
        for chunk in iter(lambda:f.read(2**20),b''):h.update(chunk)
    return h.hexdigest()

def write_csv(df,path):
    path=Path(path);path.parent.mkdir(parents=True,exist_ok=True)
    tmp=path.with_name(path.name+'.tmp');df.to_csv(tmp,index=False,compression='gzip' if path.suffix=='.gz' else None);tmp.replace(path)

def write_json(data,path):
    path=Path(path);tmp=path.with_name(path.name+'.tmp');tmp.write_text(json.dumps(data,indent=2,default=str),encoding='utf-8');tmp.replace(path)

def table(path,**kw):
    try:return pd.read_csv(path,**kw)
    except (FileNotFoundError,pd.errors.EmptyDataError):return pd.DataFrame()

def classify_filename(name,city):
    # Accept Google Drive's duplicate suffix and .tif.tiff; report split tiles.
    if not name.lower().startswith(city.lower()+'_'):return None
    n=name[len(city)+1:]; n=re.sub(r' \(\d+\)(?=\.[^.]+$)','',n)
    n=re.sub(r'(?i)\.(?:tiff?|csv|geojson)(?:\.(?:tiff?|bin))?$','',n)
    n=re.sub(r' \(\d+\)$','',n)
    return n

class Catalog:
    def __init__(self,root,city,output):
        self.city=city; self.root=Path(root); self.output=Path(output);self.files={};self.rows=[];self.cache={}
        # Paths may be nested by city or GEE Drive folder; filenames identify city.
        for p in self.root.rglob('*'):
            if not p.is_file():continue
            if self.output.resolve() in p.resolve().parents:continue
            if not re.search(r'\.(?:tif|tiff|csv|geojson)(?:\.bin)?$',p.name,re.I):continue
            key=classify_filename(p.name,city)
            if key is not None:self.files.setdefault(key,[]).append(p)
        for key,paths in sorted(self.files.items()):
            for p in paths:self.rows.append({'city':city,'key':key,'path':str(p),'bytes':p.stat().st_size,'duplicates':len(paths),'mtime_ns':p.stat().st_mtime_ns})
    def get(self,key):
        if key in self.cache:return self.cache[key]
        a=sorted(self.files.get(key,[]))
        if not a:
            tiles=[k for k in self.files if re.match(re.escape(key)+r'-\d+-\d+$',k)]
            if tiles:LOG.error('Split tiles for %s/%s; mosaic them first (not silently ignored)',self.city,key)
            self.cache[key]=None;return None
        if len(a)>1:
            if len({p.stat().st_size for p in a})!=1 or len({sha256(p) for p in a})!=1:
                LOG.error('Conflicting duplicate files: %s %s; omitted until resolved',self.city,key);self.cache[key]=None;return None
            LOG.info('Identical copies: %s %s; using one',self.city,key)
        self.cache[key]=a[0];return a[0]
    def audit(self,out):
        write_csv(pd.DataFrame(self.rows,columns=['city','key','path','bytes','duplicates','mtime_ns']),out/'file_inventory.csv')
        expected=[f'{p}_{y}{m:02d}' for p in PRODUCTS for y in range(2017,2026) for m in MONTHS]
        expected += [f'{p}_{y}' for p in ('S2_summer_reference','VIIRS_monthly') for y in range(2017,2026)] + list(STATIC)
        expected += [f'ERA5_hourly_{y}{m:02d}' for y in range(2017,2026) for m in MONTHS]
        rows=[]
        for k in expected:
            n=len(self.files.get(k,[]));rows.append({'city':self.city,'key':k,'copies':n,'status':'missing' if n==0 else 'present' if n==1 else 'duplicate_review','used_for_daily_analysis':not k.startswith('ERA5_hourly')})
        write_csv(pd.DataFrame(rows),out/'expected_files.csv')
    def fingerprint(self,keys):
        rows=[]
        for key in sorted(keys):
            rows.extend((key,str(p),p.stat().st_size,p.stat().st_mtime_ns) for p in sorted(self.files.get(key,[])))
        return rows
