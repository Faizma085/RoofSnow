"""Date-preserving optical snow candidates, urban strata and roof-level zonal counts."""
from common import *
from roofs import roof_grid,summer_reference,raster_save


def process_optical(cat,roi,crs,g,y,out,min_pixels=4,edge_margin=1.,roof_valid=.8,area_valid=.5):
    records=[];errors=[];roof_files=[];eligibility=[];map_candidates={};block_refs=[]
    (out/'roof_monthly').mkdir(exist_ok=True,parents=True);(out/'maps').mkdir(exist_ok=True,parents=True)
    # Stale monthly outputs are removed from *derived* folder only, not input.
    for old in (out/'roof_monthly').glob('*.csv.gz'):old.unlink()
    grid_cache={}; sensor_grid={}
    for sensor,product in [('S2','S2_20m'),('Landsat','Landsat_30m')]:
        for mo in season_months(y):
            f=cat.get(f'{product}_{mo}');month_rows=[];month_surface=[]
            if f is None:continue
            LOG.info('%s %s %s',cat.city,sensor,mo)
            try:
                with rio.open(f) as ds:
                    grp=groups(ds)
                    if not grp:continue
                    if any(d.strftime('%Y%m')!=mo for d in grp):raise ValueError('Date bands do not match filename month')
                    gridkey=(sensor,ds.crs.to_wkt(),tuple(ds.transform),ds.shape)
                    if sensor in sensor_grid and sensor_grid[sensor]!=gridkey:
                        raise ValueError('Optical grid changed within winter; cannot compare identical interior support. Re-export on fixed grid.')
                    sensor_grid[sensor]=gridkey
                    if gridkey not in grid_cache:
                        roi_m=roi_mask(ds,roi,crs,product);wc=align(cat.get('WorldCover_2021'),ds);gh=align(cat.get('GHSL_built_surface_100m_2020'),ds,'built_surface')/10000
                        land=roi_m&np.isfinite(wc)&(wc>0)&(wc!=80)
                        # Reproduce Harbin pilot all-land support, requiring GHSL coverage.
                        land &= np.isfinite(gh)&(gh>=0)&(gh<=1)
                        masks={'all_land':land,'low_built_0_10':land&(gh<.1),'medium_built_10_30':land&(gh>=.1)&(gh<.3),'high_built_30_plus':land&(gh>=.3),'open_reference':land&(gh<.1)&np.isin(wc,[30,40,60])}
                        # Never call a neighbourhood proxy an individual rooftop.
                        ids,n=roof_grid(g,ds,min_pixels,edge_margin)
                        if ids is not None:
                            known=g.construction_year.notna().to_numpy();future=known&(g.construction_year.to_numpy()>y)
                            allow=np.r_[False,~future];ids[~allow[ids]]=0;n=np.bincount(ids.ravel(),minlength=len(g)+1);n[0]=0
                        green0,nd0,refok=summer_reference(cat,y,ds) if sensor=='S2' else (None,None,None)
                        # Assign open-reference pixels to the same fixed 2 km blocks as roofs.
                        xx=ds.transform.c+(np.arange(ds.width)+.5)*ds.transform.a;yy=ds.transform.f+(np.arange(ds.height)+.5)*ds.transform.e
                        ix=np.floor((xx-roi.bounds[0])/2000).astype(int);iy=np.floor((yy-roi.bounds[1])/2000).astype(int)
                        block=np.where(masks['open_reference']&(ix[None,:]>=0)&(ix[None,:]<12)&(iy[:,None]>=0)&(iy[:,None]<12),1+ix[None,:]*12+iy[:,None],0).astype('int32')
                        block_n=np.bincount(block.ravel(),minlength=145);block_n[0]=0
                        grid_cache[gridkey]=(masks,ids,n,green0,nd0,refok,gh,block,block_n)
                    masks,ids,n,green0,nd0,refok,gh,block,block_n=grid_cache[gridkey]
                    labels=np.flatnonzero(n>=min_pixels) if n is not None else np.array([],int)
                    if len(labels):
                        selected=g.iloc[labels-1];eligible_ref=np.bincount(ids[refok&(nd0<.4)].ravel(),minlength=len(n)) if refok is not None else np.zeros(len(n),int)
                        eligible_ref[0]=0
                        eligibility.append(pd.DataFrame({'city':cat.city,'winter_start':y,'month':mo,'sensor':sensor,'roof_id':selected.roof_id.to_numpy(),'eligible_pixels':n[labels],'summer_reference_pixels':eligible_ref[labels],'construction_year':selected.construction_year.to_numpy(),'area_m2':selected.area_m2.to_numpy()}))
                    keys=['ndsi_x10000','valid','SCL' if sensor=='S2' else 'QA_PIXEL']
                    if sensor=='S2' and green0 is not None:keys+=['green_x10000']
                    # Only the required bands for a single monthly stack. No 9-year array.
                    for d,raw in read_selected(ds,grp,keys).items():
                        nd=clean(raw['ndsi_x10000'],ds.nodata)/10000;qa=np.where(np.isfinite(raw[keys[2]]),raw[keys[2]],-9999).astype('int32')
                        ok=(raw['valid']==1)&np.isfinite(nd)&(nd>=-1)&(nd<=1)
                        ok &= np.isin(qa,[4,5,6,11]) if sensor=='S2' else (qa>=0)&((qa&31)==0)
                        for stratum,mask in masks.items():
                            v=ok&mask;k=int(v.sum());tot=int(mask.sum());r={'city':cat.city,'winter_start':y,'sensor':sensor,'date':d,'stratum':stratum,'eligible_pixels':tot,'valid_pixels':k,'valid_frac':frac(k,tot)}
                            for t in THRESHOLDS:r[f'snow_frac_{t}']=frac((v&(nd>=t/100)).sum(),k)
                            month_surface.append(r)
                            if stratum=='all_land' and r['valid_frac']>=area_valid:
                                rec=(r['snow_frac_40'],d,f,r['valid_frac']);key=(sensor,'winter' if d.month in (12,1,2) else 'spring' if d.month in (3,4) else 'other')
                                if key[1]!='other' and (key not in map_candidates or (rec[0]>map_candidates[key][0] if key[1]=='winter' else rec[0]<map_candidates[key][0])):map_candidates[key]=rec
                        # Matched block open-land reference; never use road pixels.
                        bl=np.flatnonzero(block_n>=10)
                        if len(bl):
                            bc=np.bincount(block[ok],minlength=145)[bl];bs=np.bincount(block[ok&(nd>=.4)],minlength=145)[bl]
                            block_refs.append(pd.DataFrame({'city':cat.city,'winter_start':y,'sensor':sensor,'date':d,'block_id':[f'{cat.city}_{(i-1)//12}_{(i-1)%12}' for i in bl],'eligible_pixels':block_n[bl],'valid_pixels':bc,'valid_frac':bc/block_n[bl],'snow_frac_40':np.divide(bs,bc,out=np.full(len(bc),np.nan),where=bc>0)}))
                        if len(labels):
                            roof_ok=ok&((qa!=6) if sensor=='S2' else ((qa&128)==0))
                            z=ids[roof_ok];cnt=np.bincount(z,minlength=len(n));nv=cnt[labels];total=n[labels]
                            r={'city':cat.city,'winter_start':y,'sensor':sensor,'date':d,'roof_id':selected.roof_id.to_numpy(),'eligible_pixels':total,'valid_pixels':nv,'valid_frac':nv/total,'passes_qa':(nv/total>=roof_valid)&(nv>=min_pixels)}
                            for t in THRESHOLDS:
                                nn=np.bincount(ids[roof_ok&(nd>=t/100)],minlength=len(n))[labels]
                                r[f'snow_frac_{t}']=np.divide(nn,nv,out=np.full(len(nv),np.nan),where=nv>0)
                            # Sensitivity: require a summer reflectance baseline and increased green reflectance.
                            if refok is not None:
                                vr=roof_ok&refok&(nd0<.4);nr=np.bincount(ids[vr],minlength=len(n))[labels];den=eligible_ref[labels];gwin=clean(raw['green_x10000'],ds.nodata)/10000
                                snow=vr&(nd>=.4)&(nd0<.4)&((gwin-green0)>=.05)
                                ns=np.bincount(ids[snow],minlength=len(n))[labels]
                                r['reference_valid_frac']=np.divide(nr,den,out=np.zeros(len(nr),float),where=den>0);r['reference_support_frac']=den/total
                                r['summer_screen_qa']=(den>=min_pixels)&(nr>=min_pixels)&(den/total>=roof_valid)&(r['reference_valid_frac']>=roof_valid)
                                r['snow_frac_summer_screen']=np.divide(ns,nr,out=np.full(len(nr),np.nan),where=nr>0)
                            else:r.update({'reference_valid_frac':np.nan,'reference_support_frac':np.nan,'summer_screen_qa':False,'snow_frac_summer_screen':np.nan})
                            month_rows.append(pd.DataFrame(r))
                    records.extend(month_surface)
                    if month_rows:
                        dest=out/'roof_monthly'/f'{sensor}_{mo}.csv.gz';write_csv(pd.concat(month_rows,ignore_index=True),dest);roof_files.append(dest)
            except Exception as e:LOG.exception('Optical file failed: %s',f);errors.append({'file':str(f),'error':str(e)})
    write_csv(pd.DataFrame(records),out/'urban_surface_daily.csv');write_csv(pd.DataFrame(errors,columns=['file','error']),out/'optical_errors.csv')
    if eligibility:write_csv(pd.concat(eligibility,ignore_index=True),out/'roof_eligibility_monthly.csv.gz')
    else:write_csv(pd.DataFrame(columns=['city','winter_start','sensor','roof_id','eligible_pixels']),out/'roof_eligibility_monthly.csv.gz')
    # Pixel maps for selected high-snow winter and low-snow spring dates (descriptive extremes).
    for (sensor,season),(pct,d,f,vfrac) in map_candidates.items():
        try:
            with rio.open(f) as ds:
                key=(sensor,ds.crs.to_wkt(),tuple(ds.transform),ds.shape);masks,ids,n,_,_,_,gh,_,_=grid_cache[key];b=groups(ds)[d];nd=clean(ds.read(b['ndsi_x10000']),ds.nodata)/10000;flag=ds.read(b['valid']);q=ds.read(b['SCL' if sensor=='S2' else 'QA_PIXEL']);qa=np.where(np.isfinite(q),q,-9999).astype('int32');ok=masks['all_land']&(flag==1)&(nd>=-1)&(nd<=1)
                ok &= np.isin(qa,[4,5,6,11]) if sensor=='S2' else (qa>=0)&((qa&31)==0)
                a=np.where(ok,(nd>=.4).astype(float),np.nan);raster_save(out/'maps'/f'{sensor}_{season}_{d:%Y%m%d}_snow.tif',ds,a)
                if ids is not None:raster_save(out/'maps'/f'{sensor}_{season}_{d:%Y%m%d}_roof_pixels.tif',ds,np.where(ids>0,a,np.nan))
        except Exception as e:LOG.warning('Map export failed: %s',e)
    write_csv(pd.concat(block_refs,ignore_index=True) if block_refs else pd.DataFrame(),out/'block_open_daily.csv')
    return roof_files
