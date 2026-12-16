"""V2 diagnostics from saved roof-date/phenology tables; no raw raster reads."""
from common import *
from phenology import bracket


def conservative_fraction(fraction, valid, eligible, threshold=.1):
    """Full interior support bounds: missing pixels can all be snow or all snow-free.
    Ambiguous states are missing, not snow-free. Lower bound preserves conservative peak test.
    """
    f=np.asarray(fraction,float); n=np.asarray(valid,float); N=np.asarray(eligible,float)
    lo=np.divide(np.rint(f*n),N,out=np.full_like(f,np.nan),where=N>0)
    hi=lo+np.divide(N-n,N,out=np.full_like(f,np.nan),where=N>0)
    v=np.where(lo>=threshold,lo,np.where(hi<threshold,hi,np.nan))
    return v,lo,hi


def diagnostics(out,y,roof_valid=.8,max_gap=10):
    dest=out/'diagnostics_v2';dest.mkdir(exist_ok=True,parents=True)
    ph=table(out/'roof_phenology.csv.gz');main=f'ndsi40_snow10_qa{int(roof_valid*100)}';start=season_dates(y)[0];end=len(season_dates(y))-1
    if ph.empty:return
    strict=[];daily=[];quant=[];cohorts=[];intervals=[];summary=[];support=[];paired=[]
    for sensor,p in ph.groupby('sensor'):
        base=p[p.method.eq(main)].copy();b=base[base.sdd_status.eq('bracketed') & (base.sdd_width<=max_gap)].copy();
        if base.empty:continue
        base_ids=set(b.roof_id); q=p[p.sdd_status.isin(['bracketed','wide_interval'])&(p.sdd_width<=max_gap)].copy()
        methods=sorted(p.method.unique()); sets=[set(q.loc[q.method.eq(m),'roof_id']) for m in methods];common_ids=set.intersection(*sets) if sets else set()
        for m in methods:
            h=q[q.method.eq(m)];ids=set(h.roof_id);z=b[['roof_id','sdd_mid','sdd_lower','sdd_upper']].merge(h[['roof_id','sdd_mid','sdd_lower','sdd_upper']],on='roof_id',suffixes=('_base','_alt'),validate='one_to_one');d=z.sdd_mid_alt-z.sdd_mid_base
            c=h[h.roof_id.isin(common_ids)];cc=b[b.roof_id.isin(common_ids)];
            cohorts.append(dict(sensor=sensor,method=m,n_qualifying=len(h),n_common_baseline=len(z),n_all_scenario_common=len(common_ids),n_gained=len(ids-base_ids),n_lost=len(base_ids-ids),jaccard=len(ids&base_ids)/len(ids|base_ids) if ids|base_ids else np.nan,median_sdd=h.sdd_mid.median(),q25_sdd=h.sdd_mid.quantile(.25),q75_sdd=h.sdd_mid.quantile(.75),median_width=h.sdd_width.median(),common_median_sdd=c.sdd_mid.median(),common_baseline_median=cc.sdd_mid.median(),median_paired_shift=d.median(),q10_paired_shift=d.quantile(.1),q90_paired_shift=d.quantile(.9),median_abs_shift=d.abs().median(),p_changed=mean((d.abs()>1e-8).to_numpy()),p_shift_gt3=mean((d.abs()>3).to_numpy()),p_interval_overlap=mean(((z.sdd_lower_base<z.sdd_upper_alt)&(z.sdd_lower_alt<z.sdd_upper_base)).to_numpy())))
            if len(z):paired.append(z.assign(sensor=sensor,method=m,shift_days=d))
        for (lo,hi),h in b.groupby(['sdd_lower','sdd_upper']):intervals.append(dict(sensor=sensor,lower=lo,upper=hi,mid=(lo+hi)/2,width=hi-lo,n_roofs=len(h),fraction=len(h)/len(b)))
        fs=sorted((out/'roof_monthly').glob(sensor+'_*.csv.gz'))
        if fs:
            a=pd.concat([pd.read_csv(f,parse_dates=['date']) for f in fs],ignore_index=True)
            if a.duplicated(['roof_id','date']).any():raise ValueError('Duplicate roof-date rows in diagnostics')
            a['qa_ok']=(a.valid_frac>=roof_valid)&(a.valid_pixels>=4)&a.snow_frac_40.between(0,1)
            a['strict_value'],a['snow_lower'],a['snow_upper']=conservative_fraction(a.snow_frac_40,a.valid_pixels,a.eligible_pixels)
            a['strict_ok']=a.qa_ok&a.strict_value.notna()
            for k,h in a.groupby('roof_id'):
                h=h.sort_values('date');v=h[h.strict_ok];r=bracket((v.date-start).dt.days,v.strict_value,end,gap=max_gap)
                strict.append(dict(r,sensor=sensor,roof_id=k,n_ambiguous=int((h.qa_ok&~h.strict_ok).sum())))
            for date,h in a.groupby('date'):
                # Explicit denominator: all distinct geometrically eligible roofs for sensor/winter.
                v=h[h.qa_ok];z=v[v.roof_id.isin(base_ids)];w=h[h.strict_ok];daily.append(dict(sensor=sensor,date=date,n_eligible_roofs=a.roof_id.nunique(),n_valid_roofs=len(v),n_valid_common=len(z),n_baseline_qualified=len(base_ids),n_strict_valid=len(w),median_snow_valid=v.snow_frac_40.median(),median_snow_qualified=z.snow_frac_40.median(),median_lower=v.snow_lower.median(),median_upper=v.snow_upper.median(),n_ambiguous=int((h.qa_ok&~h.strict_ok).sum())))
            v=a[a.qa_ok];n=v.valid_pixels.astype(int);# minimum snow-positive count required by each threshold
            t=np.ceil(n.to_numpy()[:,None]*np.array([.05,.10,.20])[None,:]-1e-10)
            for k,h in v.groupby('valid_pixels'):quant.append(dict(sensor=sensor,valid_pixels=k,n_roof_dates=len(h),min_snow_pixels_05=int(np.ceil(k*.05)),min_snow_pixels_10=int(np.ceil(k*.10)),min_snow_pixels_20=int(np.ceil(k*.20))))
            counts=a.groupby('roof_id').eligible_pixels.agg(['min','max']);support.extend(dict(sensor=sensor,roof_id=k,min_pixels=r['min'],max_pixels=r['max'],count_changed=r['min']!=r['max']) for k,r in counts.iterrows())
            qsame=float(np.mean((t[:,0]==t[:,1])&(t[:,1]==t[:,2]))) if len(t) else np.nan
        else:qsame=np.nan
        counts=b.sdd_mid.value_counts();summary.append(dict(sensor=sensor,n_eligible_with_records=len(base),n_bracketed=len(b),n_unique_midpoints=b.sdd_mid.nunique(),modal_midpoint=counts.index[0] if len(counts) else np.nan,modal_midpoint_share=counts.iloc[0]/len(b) if len(counts) else np.nan,median_sdd=b.sdd_mid.median(),median_width=b.sdd_width.median(),q90_width=b.sdd_width.quantile(.9),n_blocks=b.block_id.nunique() if 'block_id' in b else np.nan,age_known_share=mean(base.age_known.to_numpy()) if 'age_known' in base else np.nan,thresholds_05_10_20_identical_roof_date_share=qsame,n_all_scenario_common=len(common_ids)))
    for name,rows in [('sensitivity_matched_cohort',cohorts),('disappearance_intervals',intervals),('daily_roof_coverage',daily),('pixel_threshold_quantization',quant),('strict_missing_pixel_phenology',strict),('timing_diagnostics',summary),('pixel_support_counts',support)]:write_csv(pd.DataFrame(rows),dest/(name+'.csv'))
    if paired:write_csv(pd.concat(paired,ignore_index=True),dest/'sensitivity_roof_paired.csv.gz')
    s=pd.DataFrame(strict)
    if len(s):
        b=ph[ph.method.eq(main)&ph.sdd_status.eq('bracketed')][['sensor','roof_id','sdd_mid','sdd_lower','sdd_upper']];z=b.merge(s,on=['sensor','roof_id'],suffixes=('_base','_strict'));z['shift_days']=z.sdd_mid_strict-z.sdd_mid_base;write_csv(z,dest/'strict_vs_baseline.csv.gz')
    # Cohort representativeness, comparing source geometry to roof observations.
    attrs=table(out.parent/'roof_attributes.csv.gz');rows=[]
    if len(attrs) and 'area_m2' in attrs:
        for sensor,p in ph[ph.method.eq(main)].groupby('sensor'):
            for label,h in [('all_geometry',attrs),('observed_eligible',p),('confirmed',p[p.sdd_status.eq('bracketed')])]:
                rows.append(dict(sensor=sensor,cohort=label,n=len(h),median_area_m2=h.area_m2.median(),q25_area_m2=h.area_m2.quantile(.25),q75_area_m2=h.area_m2.quantile(.75),known_year_fraction=h.construction_year.notna().mean() if 'construction_year' in h else np.nan))
    write_csv(pd.DataFrame(rows),dest/'cohort_representation.csv')
    write_json({'note':'Descriptive diagnostics, not independent validation. Bounds apply to sampled interior support only. No temporal gap filling. All-scenario common cohort may be small or empty. Count stability does not prove pixel identity.', 'winter_start':y,'baseline_method':main,'max_gap_days':max_gap},dest/'method.json')
