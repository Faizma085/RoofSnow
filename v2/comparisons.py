"""Exploratory roof/reference comparisons and snowfall-event depletion windows."""
from common import *
from phenology import bracket

def compare_roofs(out,y,g,roof_valid=.8,max_gap=10):
    if g is None:return
    files=list((out/'roof_monthly').glob('*.csv.gz'))
    if not files:return
    refs=table(out/'block_open_daily.csv',parse_dates=['date']);start=season_dates(y)[0];last_day=len(season_dates(y))-1
    frame=[]
    for p in files:
        a=pd.read_csv(p,parse_dates=['date']);a=a[(a.valid_frac>=roof_valid)&(a.valid_pixels>=4)][['city','winter_start','roof_id','sensor','date','snow_frac_40','eligible_pixels','valid_pixels']];frame.append(a)
    a=pd.concat(frame,ignore_index=True)
    if a.empty:return
    paired=a[a.sensor.eq('S2')].merge(a[a.sensor.eq('Landsat')],on=['city','winter_start','roof_id','date'],suffixes=('_S2','_Landsat'),validate='one_to_one');paired['difference_pp']=(paired.snow_frac_40_S2-paired.snow_frac_40_Landsat)*100;write_csv(paired,out/'roof_same_day_pairs.csv.gz')
    if len(paired):
        from scipy.stats import spearmanr
        daily=paired.groupby('date')[['snow_frac_40_S2','snow_frac_40_Landsat']].mean();write_csv(pd.DataFrame([{'n_paired_roof_dates':len(paired),'n_dates':len(daily),'n_roofs':paired.roof_id.nunique(),'MAE_pp':paired.difference_pp.abs().mean(),'bias_pp':paired.difference_pp.mean(),'daily_mean_spearman':spearmanr(daily.iloc[:,0],daily.iloc[:,1]).statistic if len(daily)>=3 else np.nan,'note':'Same roofs/dates, different sensor pixel supports. Consistency, not independent validation.'}]),out/'roof_same_day_agreement_summary.csv')
    if refs.empty:return
    a=a.merge(g[['roof_id','block_id']],on='roof_id',validate='many_to_one');ref=refs[(refs.valid_frac>=roof_valid)&(refs.valid_pixels>=10)].copy();joined=a.merge(ref[['sensor','date','block_id','snow_frac_40','valid_frac']].rename(columns={'snow_frac_40':'open_snow_frac','valid_frac':'open_valid_frac'}),on=['sensor','date','block_id'],validate='many_to_one');joined['roof_minus_open_pp']=(joined.snow_frac_40-joined.open_snow_frac)*100;write_csv(joined,out/'roof_reference_daily.csv.gz')
    # Use common roof/reference dates to avoid comparing disparate observation schedules.
    rows=[]
    for (sensor,roof_id),b in joined.groupby(['sensor','roof_id']):
        b=b.sort_values('date');day=(b.date-start).dt.days.to_numpy();r=bracket(day,b.snow_frac_40,last_day,gap=max_gap);q=bracket(day,b.open_snow_frac,last_day,gap=max_gap)
        if r['sdd_status']=='bracketed' and q['sdd_status']=='bracketed':rows.append({'city':b.city.iloc[0],'winter_start':y,'sensor':sensor,'roof_id':roof_id,'block_id':b.block_id.iloc[0],'n_common_dates':len(b),'roof_sdd_mid':r['sdd_mid'],'reference_sdd_mid':q['sdd_mid'],'RSDA_days':q['sdd_mid']-r['sdd_mid'],'RSDA_lower':q['sdd_lower']-r['sdd_upper'],'RSDA_upper':q['sdd_upper']-r['sdd_lower']})
    write_csv(pd.DataFrame(rows),out/'roof_reference_sdd.csv')

def event_depletion(out,y,era,roof_valid=.8):
    # Regional ERA5 snowfall events are proxies; cannot identify actual roof SWE.
    # >=1 mm daily snowfall; group consecutive days. Require complete seasonal forcing.
    if era.empty or not {'date','snowfall_mm','snowfall_mm_valid_frac'}<=set(era):return
    e=era.set_index('date').reindex(season_dates(y));sf=e.snowfall_mm.where(e.snowfall_mm_valid_frac>=.8)
    if not sf.notna().all():return
    high=np.flatnonzero(sf.to_numpy()>=1.);events=[]
    for k in high:
        if events and k==events[-1][-1]+1:events[-1].append(k)
        else:events.append([k])
    if not events:return
    ff=list((out/'roof_monthly').glob('S2_*.csv.gz'))
    if not ff:return
    df=pd.concat([pd.read_csv(p,parse_dates=['date']) for p in ff]);df=df[(df.valid_frac>=roof_valid)&(df.valid_pixels>=4)];df['day']=(df.date-e.index[0]).dt.days;rows=[]
    for roof,a in df.groupby('roof_id'):
        a=a.sort_values('day');days=a.day.to_numpy();v=a.snow_frac_40.to_numpy();
        for i,event in enumerate(events):
            stop=events[i+1][0] if i+1<len(events) else len(e);sel=(days>=event[-1])&(days<stop);dd=days[sel];vv=v[sel]
            # Require visible >=50% snow after event and later low, no subsequent >=10% in this snowfall-defined interval.
            if not len(dd) or not np.any(vv>=.5):continue
            j=np.flatnonzero(vv>=.1)[-1]
            if j+1>=len(dd) or dd[j+1]-dd[j]>10:continue
            if dd[j+1]-event[-1]>45:continue
            rows.append({'city':a.city.iloc[0],'winter_start':y,'roof_id':roof,'event_start':e.index[event[0]],'event_end':e.index[event[-1]],'regional_event_snowfall_mm':sf.iloc[event].sum(),'depletion_lower_days_after_event':dd[j]-event[-1],'depletion_upper_days_after_event':dd[j+1]-event[-1],'interval_width_days':dd[j+1]-dd[j],'n_valid_dates':len(dd),'note':'Regional snowfall-defined event; visible snow-area depletion, not measured melt.'})
    write_csv(pd.DataFrame(rows),out/'roof_event_depletion.csv.gz')
