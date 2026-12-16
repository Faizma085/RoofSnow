"""Historical regional meteorology, acquisition inventory, MODIS snow/LST, VIIRS and urban static summaries."""
from common import *

def acquisitions(cat,out):
    frames=[]
    for k in sorted(cat.files):
        if k.startswith('optical_inventory_'):
            p=cat.get(k)
            if p is None:continue
            df=pd.read_csv(p);df['date']=pd.to_datetime(df.date);frames.append(df[['date','S2_granules','L8_scenes','L9_scenes']])
    if not frames:return pd.DataFrame()
    df=pd.concat(frames).drop_duplicates();conflict=df.date.duplicated(keep=False)
    if conflict.any():LOG.warning('%s conflicting acquisition dates excluded',cat.city);df=df[~conflict]
    df=df.sort_values('date');df['winter_start']=df.date.map(winter_start);df['city']=cat.city
    df['S2_day']=df.S2_granules>0;df['Landsat_day']=(df.L8_scenes+df.L9_scenes)>0;df['either_day']=df.S2_day|df.Landsat_day
    write_csv(df,out/'daily_acquisition.csv');rows=[]
    for y in range(2017,2025):
        dates=season_dates(y);g=df.set_index('date').reindex(dates);r={'city':cat.city,'winter_start':y,'expected_days':len(dates),'inventory_days':int(g.S2_day.notna().sum())}
        for c in ('S2_day','Landsat_day','either_day'):
            have=g[c].fillna(False).astype(bool);a=dates[have];r[c+'_count']=int(have.sum());r[c+'_max_gap']=max((b-a).days-1 for a,b in zip([dates[0]-pd.Timedelta(days=1)]+list(a),list(a)+[dates[-1]+pd.Timedelta(days=1)])) if g[c].notna().all() else np.nan
        rows.append(r)
    x=pd.DataFrame(rows);write_csv(x,out/'acquisition_by_winter.csv');return x

def climate_file(p,roi,crs):
    rows=[]
    with rio.open(p) as ds:
        mask=roi_mask(ds,roi,crs,'ERA5_daily',15000)
        if not ds.crs.is_geographic:raise ValueError('Expected native geographic ERA5 grid')
        lats=np.broadcast_to(np.array([ds.xy(i,0)[1] for i in range(ds.height)])[:,None],ds.shape)[mask];weights=np.cos(np.deg2rad(lats))
        gs=groups(ds)
        for date,b in gs.items():
            if not {'n_state_hours','n_flux_hours'}<=b.keys():raise ValueError('Missing ERA5 completeness bands')
            vals={k:clean(ds.read(i),ds.nodata)[mask] for k,i in b.items()};state=vals['n_state_hours']==24;flux=vals['n_flux_hours']==24
            r={'date':date,'grid_cells':int(mask.sum()),'state_complete_cells':int(state.sum()),'flux_complete_cells':int(flux.sum())}
            for k,v in vals.items():
                if k in ('n_state_hours','n_flux_hours'):continue
                if k=='snow_cover_fraction':r['snow_cover_raw_max']=float(np.nanmax(v)) if np.isfinite(v).any() else np.nan;r['snow_cover_raw_gt1_cells']=int((v>1).sum());continue
                ok=(flux if k in ('snowfall_mm','snowmelt_mm','precip_mm','SW_J_m2','LW_J_m2') else state)&np.isfinite(v)
                if k in ('snowfall_mm','snowmelt_mm','precip_mm'):
                    r[k+'_negative_cells']=int((ok&(v<0)).sum());ok&=v>=-.01;v=np.maximum(v,0)
                r[k]=np.average(v[ok],weights=weights[ok]) if ok.any() else np.nan
                r[k+'_valid_frac']=frac(ok.sum(),len(v))
            rows.append(r)
    return rows

def modis_file(p,roi,crs,product):
    rows=[]
    with rio.open(p) as ds:
        mask=roi_mask(ds,roi,crs,product);n=mask.sum();gs=groups(ds)
        if '10A1' in product:
            keys=['NDSI_QAfiltered','NDSI_Snow_Cover_Basic_QA','valid']
            for d,raw in read_selected(ds,gs,keys).items():
                v=clean(raw[keys[0]],ds.nodata);q=clean(raw[keys[1]],ds.nodata);ok=mask&(raw['valid']==1)&(q>=0)&(q<=1)&(v>=0)&(v<=100)
                r={'date':d,'product':product,'roi_pixels':int(n),'valid_frac':frac(ok.sum(),n)}
                for t in (10,20,40):r[f'snow_frac_{t}']=frac((ok&(v>=t)).sum(),ok.sum())
                rows.append(r)
        else:
            keys=['day_C','night_C','day_valid','night_valid','QC_Day','QC_Night']
            for d,raw in read_selected(ds,gs,keys).items():
                day=clean(raw['day_C'],ds.nodata);night=clean(raw['night_C'],ds.nodata)
                def ok(t,label,qname):
                    q=np.where(np.isfinite(raw[qname]),raw[qname],-9999).astype('int32');return mask&(raw[label]==1)&(t>-80)&(t<80)&(q>=0)&(q<=255)&((q&3)==0)&(((q>>2)&3)==0)&(((q>>6)&3)<=1)
                vd=ok(day,'day_valid','QC_Day');vn=ok(night,'night_valid','QC_Night');vp=vd&vn
                rows.append({'date':d,'product':product,'roi_pixels':int(n),'day_C':mean(day[vd]),'night_C':mean(night[vn]),'day_valid_frac':frac(vd.sum(),n),'night_valid_frac':frac(vn.sum(),n),'paired_valid_frac':frac(vp.sum(),n),'paired_day_night_C':mean((day-night)[vp])})
    return rows

def viirs_static(cat,roi,crs,out):
    rows=[]
    for year in range(2017,2026):
        p=cat.get(f'VIIRS_monthly_{year}')
        if p is None:continue
        with rio.open(p) as ds:
            m=roi_mask(ds,roi,crs,'VIIRS');gs=groups(ds)
            for d,b in gs.items():
                r=clean(ds.read(b['avg_rad']),ds.nodata);q=clean(ds.read(b['cf_cvg']),ds.nodata);ok=m&(q>0)&np.isfinite(r)
                rows.append({'city':cat.city,'date':d,'radiance_mean':mean(r[ok]),'valid_frac':frac(ok.sum(),m.sum()),'mean_clear_obs':mean(q[ok])})
    v=pd.DataFrame(rows);write_csv(v,out/'VIIRS_monthly.csv')
    rows=[]
    for k in STATIC:
        p=cat.get(k)
        if p is None:continue
        with rio.open(p) as ds:
            m=roi_mask(ds,roi,crs,k)
            for i,b in enumerate(ds.descriptions,1):
                a=clean(ds.read(i),ds.nodata)[m];ok=np.isfinite(a);r={'city':cat.city,'product':k,'band':b or str(i),'n_valid':int(ok.sum()),'valid_frac':frac(ok.sum(),len(a))}
                if k.startswith(('WorldCover','GHSL_characteristics')):
                    for cls,c in zip(*np.unique(a[ok],return_counts=True)):
                        rows.append(dict(r,category=int(cls),category_fraction=frac(c,ok.sum())))
                else:
                    if k.startswith('GHSL_built_surface'):a=a/(abs(ds.transform.a*ds.transform.e)) # m2 per native exported pixel area; V4 resampling nearest; 10/100 m equal-area approximate
                    rows.append(dict(r,mean=mean(a[ok]),median=float(np.median(a[ok])) if ok.any() else np.nan))
    write_csv(pd.DataFrame(rows),out/'static_context.csv')
    return v

def context_winter(cat,roi,crs,y,out):
    era=[];snow=[];lst=[];errors=[]
    for mo in season_months(y):
        for p in ('ERA5_daily','MOD10A1','MYD10A1','MOD11A1','MYD11A1','MOD11A2','MYD11A2'):
            f=cat.get(f'{p}_{mo}')
            if f is None:continue
            try:
                if p=='ERA5_daily':era.extend(climate_file(f,roi,crs))
                elif '10A1' in p:snow.extend(modis_file(f,roi,crs,p))
                else:lst.extend(modis_file(f,roi,crs,p))
            except Exception as e:LOG.exception('Context file failed: %s',f);errors.append({'file':str(f),'error':str(e)})
    for name,rows in [('ERA5_daily',era),('MODIS_snow',snow),('MODIS_LST',lst)]:
        df=pd.DataFrame(rows)
        if len(df):df['city']=cat.city;df['winter_start']=y;df=df.sort_values('date')
        write_csv(df,out/f'{name}.csv')
    write_csv(pd.DataFrame(errors,columns=['file','error']),out/'context_errors.csv')
    return pd.DataFrame(era),pd.DataFrame(snow),pd.DataFrame(lst)
