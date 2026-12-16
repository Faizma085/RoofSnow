"""CMAB eligibility, conservative full-pixel roof masks, annual summer diagnostics and static covariates."""
from common import *
import geopandas as gpd
from shapely import normalize,to_wkb
from rasterio.features import rasterize
from rasterio.enums import MergeAlg
from scipy.ndimage import uniform_filter

def load_roofs(cmab_root,city,roi,crs,out,year_column=None,height_column=None):
    p=Path(cmab_root)/city/f'CMAB_{city}.gpkg'
    if not p.exists():
        matches=list(Path(cmab_root).rglob(f'CMAB_{city}.gpkg')) if Path(cmab_root).exists() else []
        if len(matches)==1:p=matches[0]
        else:
            LOG.warning('%s: no unique CMAB GeoPackage; contextual analysis only',city);return None
    g=gpd.read_file(p)
    if g.crs is None:raise ValueError(f'No CRS: {p}')
    g=g.to_crs(crs); g['source_row']=np.arange(len(g));g['area_m2']=g.geometry.area
    good=g.geometry.notna()&~g.geometry.is_empty&g.geometry.is_valid&g.geometry.geom_type.isin(['Polygon','MultiPolygon'])
    inside=g.geometry.covered_by(roi.buffer(.05))
    edge=g['nc_edge'].fillna(1).ne(0) if 'nc_edge' in g else ~inside
    duplicate=np.zeros(len(g),bool);ix=np.flatnonzero(good.to_numpy());duplicate[ix]=pd.Series(to_wkb(normalize(g.geometry.array[ix]))).duplicated(keep=False).to_numpy()
    valid=good&inside&~edge&~duplicate&(g.area_m2>0)
    g['eligible_geometry']=valid;g['exact_duplicate_geometry']=duplicate;g['edge_or_outside']=edge|~inside
    write_csv(pd.DataFrame(g.drop(columns='geometry')),out/'CMAB_geometry_audit.csv.gz')
    audit={'source':str(p),'input_buildings':len(g),'valid_inside_nonduplicate':int(valid.sum()),'edge_or_outside':int((edge|~inside).sum()),'duplicate_members_excluded':int(duplicate.sum()),'invalid_geometry':int((~good).sum())}
    g=g.loc[valid].copy().reset_index(drop=True)
    # IDs persist within input file; no accidental duplicate polygon IDs.
    g['roof_id']=g['nc_id'].astype(str) if 'nc_id' in g else city+'_'+g.source_row.astype(str)
    if g.roof_id.duplicated().any():raise ValueError('CMAB nc_id values not unique')
    g['label']=np.arange(1,len(g)+1,dtype='int32');cent=g.geometry.centroid;g['x_m']=cent.x;g['y_m']=cent.y
    g['block_id']=city+'_'+((g.x_m-roi.bounds[0])//2000).astype(int).astype(str)+'_'+((g.y_m-roi.bounds[1])//2000).astype(int).astype(str)
    if year_column:
        if year_column not in g:raise ValueError(f'{city}: specified construction year column {year_column} missing')
        year=pd.to_numeric(g[year_column],errors='coerce');g['construction_year']=year.where(year.between(1800,2026)&(year%1==0))
    else:g['construction_year']=np.nan
    if height_column:
        if height_column not in g:raise ValueError(f'{city}: specified height column {height_column} missing')
        h=pd.to_numeric(g[height_column],errors='coerce');g['cmab_height_m']=h.where(h.between(0.1,1000))
    else:g['cmab_height_m']=np.nan
    audit['construction_year_known']=int(g.construction_year.notna().sum());audit['columns']=list(g.columns);write_json(audit,out/'CMAB_audit.json')
    return g

def sample_raster(p,g,band=1,product='',transform_filter=None):
    if p is None or g.empty:return np.full(len(g),np.nan)
    with rio.open(p) as ds:
        if isinstance(band,str):
            if band not in ds.descriptions:return np.full(len(g),np.nan)
            band=ds.descriptions.index(band)+1
        a=clean(ds.read(band),ds.nodata)
        if transform_filter:a=transform_filter(a,ds)
        tr=Transformer.from_crs(g.crs,product_crs(ds,product),always_xy=True);x,y=tr.transform(g.x_m.to_numpy(),g.y_m.to_numpy())
        col,row=(~ds.transform)*(x,y);col=np.floor(col).astype(int);row=np.floor(row).astype(int);ok=(row>=0)&(row<ds.height)&(col>=0)&(col<ds.width)
        v=np.full(len(g),np.nan);v[ok]=a[row[ok],col[ok]];return v

def add_covariates(g,cat,out):
    if g is None:return
    gh=cat.get('GHSL_built_surface_100m_2020')
    def built(a,ds):
        a=a/10000.;return np.where((a>=0)&(a<=1),a,np.nan)
    g['built_frac_100m']=sample_raster(gh,g,'built_surface',transform_filter=built)
    for w in (5,11,25):
        def filt(a,ds,w=w):
            a=built(a,ds);mask=np.isfinite(a);n=uniform_filter(mask.astype(float),w,mode='constant',cval=0);v=uniform_filter(np.nan_to_num(a),w,mode='constant',cval=0);return np.divide(v,n,out=np.full_like(v,np.nan),where=n>=.8)
        g[f'built_frac_{w*100}m']=sample_raster(gh,g,'built_surface',transform_filter=filt)
    g['GHSL_height_m']=sample_raster(cat.get('GHSL_height_2018'),g)
    g['DSM_m']=sample_raster(cat.get('Copernicus_DSM_30m'),g)
    # Nightlights are a neighbourhood-level activity proxy; use May–Sep only.
    for year in range(2017,2026):
        p=cat.get(f'VIIRS_monthly_{year}');col=f'VIIRS_summer_{year}'
        g[col]=np.nan
        if p is None:continue
        with rio.open(p) as ds:
            tr=Transformer.from_crs(g.crs,ds.crs,always_xy=True);x,y=tr.transform(g.x_m.to_numpy(),g.y_m.to_numpy());c,r=(~ds.transform)*(x,y);c=np.floor(c).astype(int);r=np.floor(r).astype(int);ok=(r>=0)&(r<ds.height)&(c>=0)&(c<ds.width)
            a=[]
            for d,b in groups(ds).items():
                if 5<=d.month<=9:
                    v=clean(ds.read(b['avg_rad']),ds.nodata);q=clean(ds.read(b['cf_cvg']),ds.nodata);v[q<=0]=np.nan;z=np.full(len(g),np.nan);z[ok]=v[r[ok],c[ok]];a.append(z)
            if a:
                a=np.asarray(a);n=np.isfinite(a).sum(axis=0);g[col]=np.divide(np.nansum(a,axis=0),n,out=np.full(len(g),np.nan),where=n>=3)
    write_csv(pd.DataFrame(g.drop(columns='geometry')),out/'roof_attributes.csv.gz')

def roof_grid(g,ds,minimum=4,edge_margin=1.):
    if g is None:return None,None
    if not ds.crs.is_projected or ds.crs!=rio.crs.CRS.from_user_input(g.crs):raise ValueError(f'Roof grid CRS mismatch: {ds.name}')
    a,b,c,d,e,f=tuple(ds.transform)[:6]
    if b!=0 or d!=0 or abs(abs(a)-abs(e))>1e-6:raise ValueError('Expected square, north-up optical pixels')
    if g.empty:return np.zeros(ds.shape,np.int32),np.zeros(1,np.int32)
    # Erode by half diagonal + 1 m co-registration margin. Pixel centres inside
    # the eroded polygon imply the entire pixel footprint lies within original polygon.
    # Filter by necessary area; compute only candidates.
    cands=g[g.area_m2>=minimum*abs(a*e)].copy()
    cands['geometry']=cands.geometry.buffer(-math.hypot(a,e)/2-edge_margin)
    cands=cands[~cands.geometry.is_empty & cands.geometry.notna()]
    if cands.empty:return np.zeros(ds.shape,np.int32),np.zeros(len(g)+1,np.int32)
    shapes=list(zip(cands.geometry,cands.label.astype(int)))
    ids=rasterize(shapes,out_shape=ds.shape,transform=ds.transform,fill=0,dtype='int32',all_touched=False)
    counts=rasterize([(geom,1) for geom,_ in shapes],out_shape=ds.shape,transform=ds.transform,fill=0,dtype='int32',merge_alg=MergeAlg.add,all_touched=False)
    ids[counts!=1]=0
    # Also discard interior pixels which intersect another original building polygon.
    # Conservative any-overlap count for candidate pixels; all_touched can remove
    # shared boundary pixels (desired). No effect on isolated full interior pixels.
    full=rasterize([(geom,1) for geom in g.geometry],out_shape=ds.shape,transform=ds.transform,fill=0,dtype='int32',merge_alg=MergeAlg.add,all_touched=True)
    ids[full!=1]=0
    n=np.bincount(ids.ravel(),minlength=len(g)+1);eligible=n>=minimum;eligible[0]=False;ids[~eligible[ids]]=0;n=np.bincount(ids.ravel(),minlength=len(g)+1);n[0]=0
    return ids,n

def summer_reference(cat,year,ds):
    p=cat.get(f'S2_summer_reference_{year}')
    if p is None:return None,None,None
    green=align(p,ds,'green_x10000')/10000;swir=align(p,ds,'swir1_x10000')/10000;n=align(p,ds,'n_clear')
    ok=(n>=3)&(green>=0)&(swir>=0)&((green+swir)>.02)
    nd=np.divide(green-swir,green+swir,out=np.full_like(green,np.nan),where=ok)
    return green,nd,ok

def raster_save(path,ds,a,nodata=-9999):
    profile={'driver':'GTiff','height':ds.height,'width':ds.width,'count':1,'dtype':'float32','crs':ds.crs,'transform':ds.transform,'nodata':nodata,'compress':'deflate','tiled':True,'blockxsize':256,'blockysize':256}
    with rio.open(path,'w',**profile) as dst:dst.write(np.where(np.isfinite(a),a,nodata).astype('float32'),1)
