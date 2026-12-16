"""Synthetic unit/integration smoke tests only; no scientific results."""
from tempfile import TemporaryDirectory
from pathlib import Path
import geopandas as gpd
from shapely.geometry import box
from rasterio.transform import from_origin
import numpy as np
import pandas as pd
import rasterio as rio
from common import Catalog,roi_for
from roofs import roof_grid,load_roofs,add_covariates
from optical import process_optical
from phenology import bracket,roof_phenology,summarize_winter,export_roof_gis
from comparisons import compare_roofs,event_depletion
from diagnostics import diagnostics,conservative_fraction
from figures import winter_figures


def write(path,arr,names,crs,transform):
    arr=np.asarray(arr);path.parent.mkdir(parents=True,exist_ok=True)
    with rio.open(path,'w',driver='GTiff',width=arr.shape[2],height=arr.shape[1],count=arr.shape[0],dtype=arr.dtype,crs=crs,transform=transform,nodata=-9999,compress='deflate') as d:
        d.write(arr)
        for i,k in enumerate(names,1):d.set_band_description(i,k)


def main():
    v,lo,hi=conservative_fraction([0,0,.5],[4,5,4],[5,5,5]);assert np.isnan(v[0]) and v[1]==0 and v[2]==.4
    # Dates in Oct-Apr: confirmed loss, wide intervals, no robust snow, missing spring.
    a=bracket([0,100,150,155,160,210],[0,.8,.6,0,0,0],211)
    assert a['sdd_status']=='bracketed' and a['sdd_lower']==150 and a['sdd_upper']==155 and a['sdd_mid']==152.5
    assert bracket([0,100,150,180,185,210],[0,.8,.6,0,0,0],211)['sdd_status']=='wide_interval'
    assert bracket([0,100,150,155,160],[0,.8,.6,0,0],211)['sdd_status']=='incomplete_late_season'
    assert bracket([0,100,150,155,210],[0,.2,.3,0,0],211)['sdd_status']=='no_robust_snow_detected'
    with TemporaryDirectory() as t:
        p=Path(t);root=p/'inputs';output=p/'derived';output.mkdir();cmab=p/'cmab';(cmab/'Harbin').mkdir(parents=True)
        big,crs=roi_for('Harbin');x,y=big.bounds[:2];roi=box(x,y,x+400,y+400);tr=from_origin(x,y+400,20,20);shape=(20,20)
        # An isolated 100 x 100 m roof and one tiny roof; 9 fully interior pixels at 20 m.
        gpd.GeoDataFrame({'nc_id':['large','small'],'nc_edge':[0,0],'year':[1995,1995],'height':[20,6]},geometry=[box(x+20,y+20,x+120,y+120),box(x+200,y+200,x+210,y+210)],crs=crs).to_file(cmab/'Harbin'/'CMAB_Harbin.gpkg',driver='GPKG',index=False)
        def arr(value):return np.full(shape,value,dtype=np.int16)
        write(root/'Harbin_GHSL_built_surface_100m_2020.tif',[arr(500),arr(0)],['built_surface','built_surface_nres'],crs,tr)
        write(root/'Harbin_WorldCover_2021.tif',[arr(30)],['Map'],crs,tr)
        write(root/'Harbin_S2_summer_reference_2024.tif',[arr(2000),arr(2000),arr(4)],['green_x10000','swir1_x10000','n_clear'],crs,tr)
        dates=['20241001','20250109','20250228','20250305','20250310','20250429'];values=[0,7000,6000,0,0,0]
        for mo in sorted(set(d[:6] for d in dates)):
            vals=[];names=[]
            for d,v in zip(dates,values):
                if d[:6]!=mo:continue
                for key,value in [('ndsi_x10000',v),('valid',1),('SCL',11 if v>0 else 5),('green_x10000',7000 if v>0 else 2000)]:names.append(d+'_'+key);vals.append(arr(value))
            write(root/f'Harbin_S2_20m_{mo}.tif',vals,names,crs,tr)
        cat=Catalog(root,'Harbin',output);g=load_roofs(cmab,'Harbin',roi,crs,output,'year','height');add_covariates(g,cat,output)
        with rio.open(root/'Harbin_S2_20m_202410.tif') as ds:
            ids,n=roof_grid(g,ds);assert n[1]==9 and n[2]==0,(n,ids)
        process_optical(cat,roi,crs,g,2024,output)
        err=pd.read_csv(output/'optical_errors.csv');assert err.empty,err
        ph=roof_phenology(output,2024,g);main=ph[(ph.sensor=='S2')&(ph.method=='ndsi40_snow10_qa80')];assert len(main)==1 and main.iloc[0].sdd_status=='bracketed',main.to_string()
        assert main.iloc[0].roof_id=='large' and main.iloc[0].minimum_interior_pixels==9
        summarize_winter(cat,2024,output,pd.DataFrame(),pd.DataFrame(),pd.DataFrame(),ph)
        export_roof_gis(output,g,ph);assert (output/'roof_phenology_primary.gpkg').exists()
        compare_roofs(output,2024,g);assert (output/'roof_reference_daily.csv.gz').exists()
        diagnostics(output,2024);winter_figures(output,'Harbin',2024);assert (output/'figures'/'08_roof_sensitivity.png').exists();assert (output/'diagnostics_v2'/'timing_diagnostics.csv').exists()
        print('PASS: synthetic roof geometry, 20 m full pixels, QA, optical stack, summer screen, interval phenology, GIS export and local reference integration.')
    print('Synthetic tests are software checks, not empirical validation.')

if __name__=='__main__':main()
