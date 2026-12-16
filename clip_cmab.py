"""Repository adaptation of the study's provincial CMAB clipping code.
Use original provincial shapefiles, preserve the original source paths/FIDs and
24 km UTM squares. Preserve the same sorted inputs to reproduce nc_id numbering.
"""
from pathlib import Path
import argparse, math
import pandas as pd
import geopandas as gpd
import pyogrio
from pyproj import CRS, Transformer
from shapely.geometry import box
from shapely import make_valid, normalize, to_wkb
from shapely.ops import unary_union
CITIES=[('Harbin','Heilongjiang',126.63,45.75),('Qiqihar','Heilongjiang',123.96,47.34),('Daqing','Heilongjiang',125.10,46.59),('Jiamusi','Heilongjiang',130.32,46.80),('Mudanjiang','Heilongjiang',129.60,44.58),('Changchun','Jilin',125.32,43.88),('Jilin','Jilin',126.55,43.84),('Siping','Jilin',124.35,43.17),('Shenyang','Liaoning',123.43,41.81),('Fushun','Liaoning',123.95,41.88),('Anshan','Liaoning',122.99,41.11),('Dalian','Liaoning',121.62,38.92)]
def polygon_only(g):
    if g is None or g.is_empty:return None
    if g.geom_type in ('Polygon','MultiPolygon'):return g
    if g.geom_type=='GeometryCollection':
        parts=[polygon_only(x) for x in g.geoms];parts=[x for x in parts if x is not None and not x.is_empty]
        return unary_union(parts) if parts else None
    return None
def overlaps(a,b):return a[0]<=b[2] and a[2]>=b[0] and a[1]<=b[3] and a[3]>=b[1]
def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--input',type=Path,required=True);p.add_argument('--output',type=Path,required=True);p.add_argument('--cities',nargs='+',choices=[c[0] for c in CITIES]);p.add_argument('--write-shp',action='store_true');a=p.parse_args();src=a.input.resolve();out=a.output.resolve()
    if not src.is_dir():p.error('Missing input folder')
    if out==src or src in out.parents:p.error('Output must be outside original CMAB input')
    if out.exists() and any(out.iterdir()):p.error('Use a new empty output folder; never overwrite existing nc_id assignments')
    paths=sorted(x for x in src.rglob('*') if x.is_file() and x.suffix.lower()=='.shp');sources=[]
    for path in paths:
        info=pyogrio.read_info(path,force_total_bounds=True)
        if not info['crs']:raise ValueError(f'Missing CRS: {path}')
        if 'Polygon' not in str(info['geometry_type']):continue
        if info['total_bounds'] is None:raise ValueError(f'Missing bounds: {path}')
        sources.append((path,CRS.from_user_input(info['crs']),info['total_bounds']))
    if not sources:raise ValueError('No polygon shapefiles')
    out.mkdir(parents=True,exist_ok=True);summary=[];windows=[]
    for city,prov,lon,lat in CITIES:
        if a.cities and city not in a.cities:continue
        epsg=32600+math.floor((lon+180)/6)+1;crs=CRS.from_epsg(epsg);x,y=Transformer.from_crs(4326,crs,always_xy=True).transform(lon,lat);h=12000;roi=box(x-h,y-h,x+h,y+h);d=out/city;d.mkdir()
        roi_gdf=gpd.GeoDataFrame({'city':[city],'province':[prov],'epsg':[epsg],'half_m':[h]},geometry=[roi],crs=crs);roi_gdf.to_file(d/f'{city}_ROI.gpkg',driver='GPKG',index=False);windows.append(roi_gdf.to_crs(4326))
        if a.write_shp:roi_gdf.to_file(d/f'{city}_ROI.shp',index=False,encoding='UTF-8')
        pieces=[]
        for path,sc,bounds in sources:
            bbox=Transformer.from_crs(crs,sc,always_xy=True).transform_bounds(*roi.bounds,densify_pts=41)
            if not overlaps(bbox,bounds):continue
            g=pyogrio.read_dataframe(path,bbox=bbox,fid_as_index=True)
            if g.empty:continue
            reserved={'nc_city','nc_src','nc_fid','nc_area0','nc_area','nc_edge','nc_id'}
            if reserved & set(g.columns):raise ValueError(f'Reserved field exists: {path}')
            g['nc_fid']=g.index.astype(str);g['nc_src']=str(path.relative_to(src));g=g.reset_index(drop=True).to_crs(crs)
            g=g.loc[~g.geometry.is_empty].copy();g=g.loc[g.geometry.notna()].copy();invalid=~g.geometry.is_valid
            if invalid.any():g.loc[invalid,'geometry']=g.loc[invalid,'geometry'].map(lambda x:polygon_only(make_valid(x)))
            g=g.loc[~g.geometry.is_empty].copy();g=g.loc[g.geometry.notna()].copy();g=g[g.geometry.intersects(roi)].copy()
            if g.empty:continue
            g['nc_area0']=g.geometry.area;g['nc_edge']=(~g.geometry.covered_by(roi)).astype(int);g['geometry']=g.geometry.intersection(roi).map(polygon_only)
            g=g.loc[~g.geometry.is_empty].copy();g=g.loc[g.geometry.notna()].copy();g['nc_area']=g.geometry.area;g=g[g.nc_area>0].copy()
            if len(g):g['nc_city']=city;pieces.append(g)
        n=edges=duplicates=0;area=0.;status='NO_BUILDINGS'
        if pieces:
            g=gpd.GeoDataFrame(pd.concat(pieces,ignore_index=True),geometry='geometry',crs=crs);duplicates=int(pd.Series(to_wkb(normalize(g.geometry.array))).duplicated().sum());g['nc_id']=[f'{city}_{i:07d}' for i in range(1,len(g)+1)];g.to_file(d/f'CMAB_{city}.gpkg',driver='GPKG',index=False)
            if a.write_shp:g.to_file(d/f'CMAB_{city}.shp',driver='ESRI Shapefile',index=False,encoding='UTF-8')
            n=len(g);edges=int(g.nc_edge.sum());area=float(g.nc_area.sum());status='CHECK_DUPLICATES' if duplicates else 'OK'
        summary.append(dict(city=city,province=prov,lon=lon,lat=lat,epsg=epsg,roi_km2=roi.area/1e6,building_records=n,sum_footprint_m2=area,edge_records=edges,exact_duplicate_records=duplicates,source_files=len(pieces),status=status));print(city,n,status,flush=True)
    gpd.GeoDataFrame(pd.concat(windows,ignore_index=True),geometry='geometry',crs=4326).to_file(out/'City_ROI_Windows.geojson',driver='GeoJSON',index=False);pd.DataFrame(summary).to_csv(out/'CMAB_City_Summary.csv',index=False,encoding='utf-8-sig')
if __name__=='__main__':main()
