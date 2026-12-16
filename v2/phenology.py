"""Observation-bracketed snow phenology, not inferred daily physical melting."""
from common import *

def bracket(day,frac_values,last_day,threshold=.1,gap=10,confirm_gap=15):
    """day: integer days since Oct 1; valid, sorted unique observed dates.
    Snow presence is >= threshold, robust episode requires >= 50% once.
    Disappearance: last observed positive -> first subsequent below threshold,
    confirmed by another below-threshold observation within confirm_gap and
    at least one valid observation during final 15 days of April.
    """
    day=np.asarray(day,int);v=np.asarray(frac_values,float);ok=np.isfinite(v);day=day[ok];v=v[ok]
    r={'n_valid_dates':len(day),'first_valid_day':day[0] if len(day) else np.nan,'last_valid_day':day[-1] if len(day) else np.nan,
       'observed_snow_fraction':np.nan,'peak_snow_fraction':np.nan,'peak_day':np.nan,'onset_lower':np.nan,'onset_upper':np.nan,'onset_status':'not_detected','sdd_lower':np.nan,'sdd_upper':np.nan,'sdd_mid':np.nan,'sdd_width':np.nan,'sdd_status':'insufficient_observations','observed_snow_days':0,'snow_span_days':np.nan,'season_span_lower':np.nan,'season_span_upper':np.nan,'depletion_fraction_per_day':np.nan}
    if not len(day):return r
    r['observed_snow_fraction']=float(np.mean(v>=threshold));r['observed_snow_days']=int((v>=threshold).sum());r['peak_snow_fraction']=float(v.max());r['peak_day']=int(day[np.argmax(v)])
    if len(day)<5:return r
    if not np.any(v>=.5):r['sdd_status']='no_robust_snow_detected';return r
    pos=np.flatnonzero(v>=threshold);first,last=pos[0],pos[-1];r['snow_span_days']=int(day[last]-day[first]);r['onset_upper']=day[first];r['onset_status']='left_censored' if first==0 else 'bracketed';r['onset_lower']=day[first-1] if first>0 else np.nan;r['sdd_lower']=day[last]
    if last==len(day)-1:r['sdd_status']='right_censored_last_snow';return r
    low=last+1;r['sdd_upper']=day[low];r['sdd_width']=day[low]-day[last]
    if len(day)-low<2 or day[low+1]-day[low]>confirm_gap:r['sdd_status']='unconfirmed_low';return r
    if day[-1]<last_day-15:r['sdd_status']='incomplete_late_season';return r
    r['sdd_mid']=(day[last]+day[low])/2
    r['sdd_status']='bracketed' if r['sdd_width']<=gap else 'wide_interval'
    if first>0:r['season_span_lower']=max(0,day[last]-day[first]);r['season_span_upper']=day[low]-day[first-1]
    # Decline in visible snow-positive area from the last >=50% observation to first subsequent low, not mass melt.
    last_high=np.flatnonzero(v>=.5)[-1]
    if day[low]>day[last_high]:r['depletion_fraction_per_day']=(v[last_high]-v[low])/(day[low]-day[last_high])
    return r

def roof_phenology(out,y,g,roof_valid=.8,max_gap=10):
    files=sorted((out/'roof_monthly').glob('*.csv.gz'));rows=[];start=season_dates(y)[0];last_day=len(season_dates(y))-1
    if g is None or not files:
        write_csv(pd.DataFrame(columns=['city','winter_start','roof_id','sensor','method','sdd_status','sdd_mid']),out/'roof_phenology.csv.gz');return pd.DataFrame()
    for sensor in ['S2','Landsat']:
        ff=[p for p in files if p.name.startswith(sensor+'_')]
        if not ff:continue
        df=pd.concat([pd.read_csv(p,parse_dates=['date']) for p in ff],ignore_index=True);df=df.sort_values(['roof_id','date'])
        if df.duplicated(['roof_id','date']).any():raise ValueError('Duplicate roof-date observations: check monthly raster files')
        scenarios=[(f'ndsi{t}_snow{s}_qa{int(roof_valid*100)}',f'snow_frac_{t}',s/100,roof_valid) for t in THRESHOLDS for s in SNOW_THRESHOLDS]
        scenarios += [('summer_screen_snow10','snow_frac_summer_screen',.1,roof_valid)] if sensor=='S2' else []
        scenarios += [('ndsi40_snow10_qa60','snow_frac_40',.1,.6),('ndsi40_snow10_qa100','snow_frac_40',.1,1.)]
        # Avoid duplicate scenario when user configured alternate QA threshold.
        scenarios=list(dict((x[0],x) for x in scenarios).values())
        for roof,h in df.groupby('roof_id',sort=False):
            days=(h.date-start).dt.days.to_numpy();base=h.valid_pixels.to_numpy();support=h.eligible_pixels.to_numpy();vf=h.valid_frac.to_numpy()
            for method,col,threshold,q in scenarios:
                ok=(vf>=q)&(base>=4)
                if col=='snow_frac_summer_screen':ok &= h.summer_screen_qa.to_numpy(bool)
                v=h[col].to_numpy(float);z=bracket(days[ok],v[ok],last_day,threshold,max_gap)
                rows.append(dict(z,city=h.city.iloc[0],winter_start=y,roof_id=roof,sensor=sensor,method=method,ndsi_threshold=int(col.rsplit('_',1)[-1])/100 if col!='snow_frac_summer_screen' else .4,disappearance_threshold=threshold,roof_valid_threshold=q,minimum_interior_pixels=int(support.min()),n_acquisition_dates=len(h)))
    df=pd.DataFrame(rows)
    if len(df):
        meta=g.drop(columns='geometry')[['roof_id','area_m2','x_m','y_m','block_id','construction_year','cmab_height_m','GHSL_height_m','built_frac_100m','built_frac_500m','built_frac_1100m','built_frac_2500m','DSM_m',f'VIIRS_summer_{y}']].rename(columns={f'VIIRS_summer_{y}':'VIIRS_summer'})
        df=df.merge(meta,on='roof_id',validate='many_to_one');df['age_known']=df.construction_year.notna();df['winter_label']=str(y)+'/'+str(y+1)[-2:]
        for col in ['sdd_lower','sdd_upper','sdd_mid','onset_lower','onset_upper']:
            # Keep numeric half-day midpoint; date display is rounded down to date only.
            df[col+'_date']=(start+pd.to_timedelta(df[col],unit='D')).dt.strftime('%Y-%m-%d')
    write_csv(df,out/'roof_phenology.csv.gz');return df

def summarize_winter(cat,y,out,era,snow,lst,phen,roof_valid=.8):
    from scipy.stats import spearmanr
    dates=season_dates(y);surface=table(out/'urban_surface_daily.csv',parse_dates=['date']);r={'city':cat.city,'winter_start':y,'primary_period':y>=2019,'expected_days':len(dates)}
    if len(era):
        e=era.set_index('date').reindex(dates)
        for c in ('air_C','air_day_C','air_night_C','snowfall_mm','snowmelt_mm','PDD_C_day','SW_J_m2','LW_J_m2','RH_pct','wind_speed_m_s','SWE_m'):
            if c not in e:continue
            v=e[c].where(e.get(c+'_valid_frac',pd.Series(1,index=e.index))>=.8);r[c+'_days']=int(v.notna().sum());r[c+'_season']= (v.sum() if c in ('snowfall_mm','snowmelt_mm','PDD_C_day','SW_J_m2','LW_J_m2') else v.max() if c=='SWE_m' else v.mean()) if v.notna().all() else np.nan
            pre=v.loc[:f'{y}-12-31'];r[c+'_OctDec']= (pre.sum() if c in ('snowfall_mm','snowmelt_mm','PDD_C_day','SW_J_m2','LW_J_m2') else pre.mean()) if pre.notna().all() else np.nan
    if len(snow):
        for p,a in snow.groupby('product'):
            h=a[a.valid_frac>=.5];r[p+'_usable_days']=len(h);r[p+'_median_snow_frac']=h.snow_frac_10.median()
    if len(lst):
        for p,a in lst.groupby('product'):
            for phase in ('day','night'):
                h=a[a[f'{phase}_valid_frac']>=.5];r[f'{p}_{phase}_usable_days']=len(h);r[f'{p}_{phase}_C']=h[f'{phase}_C'].mean();pre=h[h.date<=pd.Timestamp(f'{y}-12-31')];r[f'{p}_{phase}_OctDec']=pre[f'{phase}_C'].mean() if len(pre)>=10 else np.nan
    # Cross-sensor agreements, not independent validation. Different support for MODIS and optical.
    paired=[];contrasts=[]
    if len(surface):
        h=surface[(surface.stratum=='all_land')&(surface.valid_frac>=.5)]
        for sensor,a in h.groupby('sensor'):
            r[sensor+'_usable_dates']=len(a);r[sensor+'_median_snow_frac']=a.snow_frac_40.median()
        for sensor,a in surface.groupby('sensor'):
            w=a.pivot(index='date',columns='stratum',values=['valid_frac','snow_frac_40']);s=['low_built_0_10','medium_built_10_30','high_built_30_plus']
            if all(x in w['valid_frac'] for x in s):
                b=w.loc[(w['valid_frac'][s]>=.5).all(axis=1),'snow_frac_40'][s].copy();b['high_minus_low_pp']=(b[s[-1]]-b[s[0]])*100;b['sensor']=sensor;b['winter_start']=y;b['city']=cat.city;contrasts.append(b.reset_index());r[sensor+'_median_high_low_pp']=b.high_minus_low_pp.median()
        data={s:a.set_index('date').snow_frac_40 for s,a in h.groupby('sensor')}
        if len(snow):data.update({p:a[a.valid_frac>=.5].set_index('date').snow_frac_10 for p,a in snow.groupby('product')})
        from itertools import combinations
        for k1,k2 in combinations(data,2):
            a=pd.concat([data[k1].rename('value_a'),data[k2].rename('value_b')],axis=1).dropna()
            if len(a):
                a['sensor_a']=k1;a['sensor_b']=k2;a['city']=cat.city;a['winter_start']=y;paired.append(a.reset_index());r[f'{k1}_{k2}_pairs']=len(a);r[f'{k1}_{k2}_spearman']=spearmanr(a.value_a,a.value_b).statistic if len(a)>=3 and a.value_a.nunique()>1 and a.value_b.nunique()>1 else np.nan
    write_csv(pd.concat(paired,ignore_index=True) if paired else pd.DataFrame(),out/'surface_cross_sensor_pairs.csv');write_csv(pd.concat(contrasts,ignore_index=True) if contrasts else pd.DataFrame(),out/'built_density_paired_dates.csv')
    if len(phen):
        main=phen[(phen.method==f'ndsi40_snow10_qa{int(roof_valid*100)}')]
        status=main.groupby(['sensor','sdd_status']).size().rename('n_roofs').reset_index();write_csv(status,out/'roof_status_counts.csv')
        sens=[]
        for (sensor,method),a in phen.groupby(['sensor','method']):
            for gap in (5,10,15):
                for minpx in (4,9,16):
                    cohort=a[a.minimum_interior_pixels>=minpx];z=cohort[cohort.sdd_status.isin(['bracketed','wide_interval'])&(cohort.sdd_width<=gap)];sens.append({'city':cat.city,'winter_start':y,'sensor':sensor,'method':method,'max_gap_days':gap,'minimum_pixels':minpx,'n_roofs':len(cohort),'n_bracketed':len(z),'median_sdd_day':z.sdd_mid.median(),'median_interval_days':z.sdd_width.median()})
        write_csv(pd.DataFrame(sens),out/'roof_sensitivity.csv')
        for sensor,a in main.groupby('sensor'):
            z=a[a.sdd_status.eq('bracketed')];r[sensor+'_eligible_roofs']=len(a);r[sensor+'_bracketed_roofs']=len(z);r[sensor+'_median_sdd_day']=z.sdd_mid.median();r[sensor+'_median_sdd_lower']=z.sdd_lower.median();r[sensor+'_median_sdd_upper']=z.sdd_upper.median();r[sensor+'_median_sdd_width']=z.sdd_width.median()
        a=main[main.sdd_status.eq('bracketed')];x=a.pivot(index='roof_id',columns='sensor',values=['sdd_mid','sdd_lower','sdd_upper']);
        if {'S2','Landsat'}<=set(x.columns.get_level_values(1)):
            x=x.dropna();t=pd.DataFrame({'roof_id':x.index,'S2_sdd_mid':x['sdd_mid']['S2'],'Landsat_sdd_mid':x['sdd_mid']['Landsat'],'intervals_overlap':(x['sdd_lower']['S2']<=x['sdd_upper']['Landsat'])&(x['sdd_lower']['Landsat']<=x['sdd_upper']['S2'])}).reset_index(drop=True);write_csv(t,out/'roof_cross_sensor_timing.csv')
    # Keep one day per row, including unavailable sensor observations (NaN).
    joined=pd.DataFrame({'date':dates})
    if len(era):joined=joined.merge(era,on='date',how='left',validate='one_to_one')
    for frame in (snow,lst):
        if len(frame):
            for product,a in frame.groupby('product'):
                z=a.drop(columns='product').rename(columns={k:product+'_'+k for k in a.columns if k not in ('date','product')});joined=joined.merge(z,on='date',how='left',validate='one_to_one')
    if len(surface):
        for sensor,a in surface[surface.stratum.eq('all_land')].groupby('sensor'):
            z=a[['date','valid_frac','snow_frac_20','snow_frac_30','snow_frac_40','snow_frac_50']].rename(columns={k:sensor+'_'+k for k in ['valid_frac','snow_frac_20','snow_frac_30','snow_frac_40','snow_frac_50']});joined=joined.merge(z,on='date',how='left',validate='one_to_one')
    joined.insert(0,'city',cat.city);joined.insert(1,'winter_start',y);write_csv(joined,out/'daily_join.csv')
    write_csv(pd.DataFrame([r]),out/'winter_summary.csv');return r


def export_roof_gis(out,g,ph,roof_valid=.8):
    if g is None or ph.empty:return
    p=out/'roof_phenology_primary.gpkg'
    if p.exists():p.unlink()
    h=ph[ph.method.eq(f'ndsi40_snow10_qa{int(roof_valid*100)}')].copy()
    if h.empty:return
    attrs=['roof_id','sensor','winter_start','sdd_status','sdd_lower','sdd_upper','sdd_mid','sdd_width','sdd_lower_date','sdd_upper_date','sdd_mid_date','n_valid_dates','observed_snow_fraction','peak_snow_fraction','snow_span_days','area_m2','construction_year','cmab_height_m','built_frac_500m','GHSL_height_m','VIIRS_summer']
    # GeoPackage can contain both sensors for the same building; sensor identifies record.
    layer=g[['roof_id','geometry']].merge(h[attrs],on='roof_id',how='inner',validate='one_to_many');layer.to_file(p,layer='roof_phenology',driver='GPKG',index=False)
    groups=[]
    z=h.copy();z['density_group']=pd.cut(z.built_frac_500m,[-.001,.1,.3,1.001],labels=['low','medium','high'],right=False);z['area_group']=pd.cut(z.area_m2,[0,2500,5000,10000,np.inf],labels=['<2500','2500-5000','5000-10000','>=10000'],right=False);z['height_group']=pd.cut(z.cmab_height_m,[0,10,20,50,np.inf],labels=['<10','10-20','20-50','>=50'],right=False);z['construction_decade']=(z.construction_year//10*10).astype('Int64').astype('string')
    for k in ('density_group','area_group','height_group','construction_decade'):
        for (sensor,group),a in z.groupby(['sensor',k],observed=True):
            b=a[a.sdd_status.eq('bracketed')];groups.append({'sensor':sensor,'group_variable':k,'group':str(group),'n_eligible':len(a),'n_bracketed':len(b),'median_sdd_day':b.sdd_mid.median(),'median_observed_snow_fraction':b.observed_snow_fraction.median()})
    write_csv(pd.DataFrame(groups),out/'roof_group_summary.csv')
