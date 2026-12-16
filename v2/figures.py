"""V2 publication figures; original numeric tables remain unchanged in redraw mode."""
from common import *
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import matplotlib.dates as mdates
from matplotlib.colors import ListedColormap, Normalize
from matplotlib.patches import Patch
from matplotlib.ticker import FuncFormatter, MaxNLocator
from scipy.stats import spearmanr

NAVY='#172F43'; BLUE='#0072B2'; TEAL='#009E73'; ORANGE='#D55E00'; GOLD='#E69F00'; GREY='#9AA6B2'; LIGHT='#EDF1F4'; PURPLE='#8B60A6'
COL={'S2':BLUE,'Landsat':ORANGE,'MOD10A1':TEAL,'MYD10A1':PURPLE,'MOD11A1':BLUE,'MYD11A1':TEAL}
LABEL={'S2':'Sentinel-2','Landsat':'Landsat 8/9','MOD10A1':'Terra','MYD10A1':'Aqua','MOD11A1':'Terra','MYD11A1':'Aqua'}
plt.rcParams.update({'font.family':'DejaVu Sans','font.size':9,'axes.spines.top':False,'axes.spines.right':False,'axes.labelcolor':NAVY,'axes.edgecolor':'#A0AAB1','axes.titleweight':'bold','axes.titlecolor':NAVY,'xtick.color':NAVY,'ytick.color':NAVY,'figure.facecolor':'white','savefig.facecolor':'white','pdf.fonttype':42,'axes.grid':False,'axes.titlesize':10,'axes.labelsize':9,'xtick.labelsize':8,'ytick.labelsize':8,'legend.fontsize':8,'legend.frameon':False})


def save(fig,out,name,title,subtitle='',bottom=.035):
    out.mkdir(parents=True,exist_ok=True)
    fig.suptitle(title,fontsize=15,fontweight='bold',color=NAVY,x=.065,ha='left',y=.99)
    if subtitle:fig.text(.065,.945,subtitle,fontsize=8.5,color='#596B78',ha='left',va='top',wrap=True)
    fig.tight_layout(rect=(.01,bottom,.99,.90),pad=1.1,h_pad=1.3,w_pad=1.5)
    fig.savefig(out/f'{name}.png',dpi=400,bbox_inches='tight',pad_inches=.12);fig.savefig(out/f'{name}.pdf',bbox_inches='tight',pad_inches=.12);plt.close(fig)


def panel(ax,letter,title):ax.set_title(f'{letter}  {title}',loc='left',pad=8)

def date_axes(ax,dates):
    for a in np.atleast_1d(ax):
        a.set_axisbelow(True);a.grid(axis='y',color='#DDE4E8',lw=.6);a.set_xlim(dates[0],dates[-1]);a.xaxis.set_major_locator(mdates.MonthLocator());a.xaxis.set_major_formatter(mdates.DateFormatter('%b'));a.tick_params(length=3)

def day_format(ax,y,axis='x'):
    f=FuncFormatter(lambda v,p:(season_dates(y)[0]+pd.Timedelta(days=float(v))).strftime('%d %b'))
    getattr(ax,axis+'axis').set_major_formatter(f)

def legend(ax,**kw):
    h,l=ax.get_legend_handles_labels()
    if h:ax.legend(**kw)

def markers(ax,h,x,y,p,**kw):
    ax.scatter(h[x],h[y],s=18,color=COL.get(p,GREY),marker={'S2':'o','Landsat':'^','MOD10A1':'s','MYD10A1':'D'}.get(p,'o'),edgecolor='white',linewidth=.25,label=LABEL.get(p,p),**kw)

def heat_dates(ax,dates,rows,labels,title):
    a=np.asarray(rows,float);cm=plt.get_cmap('Blues').copy();cm.set_bad('#E4E7EA');im=ax.imshow(a,aspect='auto',interpolation='nearest',vmin=0,vmax=100,cmap=cm,extent=[mdates.date2num(dates[0])-.5,mdates.date2num(dates[-1])+.5,len(rows)-.5,-.5]);ax.set_yticks(range(len(labels)),labels);ax.xaxis_date();date_axes(ax,dates);ax.grid(False);ax.set_title(title,loc='left');return im

def winter_figures(out,city,y,roof_valid=.8,dest=None):
    dest=Path(dest) if dest else out/'figures';dates=season_dates(y);title=f'{city}  |  {y}/{str(y+1)[-2:]}'
    era=table(out/'ERA5_daily.csv',parse_dates=['date']);snow=table(out/'MODIS_snow.csv',parse_dates=['date']);lst=table(out/'MODIS_LST.csv',parse_dates=['date']);surf=table(out/'urban_surface_daily.csv',parse_dates=['date'])
    if len(era) and {'air_day_C','air_night_C','snowfall_mm','snowmelt_mm','SWE_m'}<=set(era):
        e=era.set_index('date').reindex(dates);fig,ax=plt.subplots(3,1,figsize=(10,6.6),sharex=True,gridspec_kw={'height_ratios':[1.2,1,1]})
        for k,col,lab in [('air_day_C',ORANGE,'Day 06–18 h'),('air_night_C',BLUE,'Night 18–06 h')]:ax[0].plot(dates,e[k],color=col,label=lab,lw=1.35)
        ax[0].axhline(0,color=GREY,ls='--',lw=.8);ax[0].set_ylabel('Air temperature (°C)');legend(ax[0],ncol=2,loc='lower left');panel(ax[0],'a','Diurnal air temperature')
        ax[1].bar(dates,e.snowfall_mm,color=BLUE,label='Snowfall',width=.85);ax[1].bar(dates,-e.snowmelt_mm,color=ORANGE,label='Snowmelt (negative)',width=.85);legend(ax[1],ncol=2,loc='upper right');ax[1].set_ylabel('Water equivalent\n(mm day⁻¹)');panel(ax[1],'b','Snowfall and modelled melt')
        ax[2].plot(dates,e.SWE_m*1000,color=NAVY,lw=1.6);ax[2].fill_between(dates,0,e.SWE_m.to_numpy(float)*1000,color=BLUE,alpha=.16);ax[2].set_ylabel('SWE (mm)');panel(ax[2],'c','Modelled snow water equivalent');date_axes(ax,dates);save(fig,dest,'01_climate',title+'  •  Winter meteorology','ERA5-Land regional forcing, 15 km buffer; no rooftop heat or snow mass measurements.')
    if len(snow) or len(surf):
        fig,ax=plt.subplots(2,1,figsize=(10,5.6),sharex=True,gridspec_kw={'height_ratios':[3,1]});rows=[];labels=[]
        for frame,gcol,val in [(surf[surf.stratum.eq('all_land')] if len(surf) else surf,'sensor','snow_frac_40'),(snow,'product','snow_frac_10')]:
            if frame.empty:continue
            for p,h in frame.groupby(gcol):
                z=h[h.valid_frac>=.5].copy();z['pct']=z[val]*100;markers(ax[0],z,'date','pct',p);rows.append(h.set_index('date').valid_frac.reindex(dates).to_numpy()*100);labels.append(LABEL.get(p,p))
        ax[0].set(ylabel='Snow-positive pixels (%)',ylim=(-3,114));ax[0].set_yticks(range(0,101,20));panel(ax[0],'a','Observed snow signal (≥50% valid area)');legend(ax[0],ncol=4,loc='upper center');im=heat_dates(ax[1],dates,rows,labels,'b  Daily valid area (%)');fig.colorbar(im,cax=ax[1].inset_axes([1.01,0,.012,1]));date_axes(ax[0],dates);save(fig,dest,'02_surface_snow_QA',title+'  •  Surface snow observations','Optical NDSI ≥0.4; MODIS index ≥10. Grey: no record; pale blue: low valid area.')
    if len(lst):
        fig,ax=plt.subplots(2,1,figsize=(10,5.6),sharex=True,gridspec_kw={'height_ratios':[3,1]});rows=[];labels=[]
        for p,h in lst.groupby('product'):
            for k,c in [('day',ORANGE),('night',BLUE)]:
                z=h[h[k+'_valid_frac']>=.5];ax[0].scatter(z.date,z[k+'_C'],s=20,label=LABEL.get(p,p)+' '+k,color=c,marker='o' if p.startswith('MOD') else '^',edgecolor='white',linewidth=.25);rows.append(h.set_index('date')[k+'_valid_frac'].reindex(dates).to_numpy()*100);labels.append(LABEL.get(p,p)+' '+k)
        ax[0].axhline(0,color=GREY,ls='--',lw=.8);ax[0].set_ylabel('LST (°C)');panel(ax[0],'a','Clear-sky overpass temperature (≥50% valid area)');legend(ax[0],ncol=4,loc='upper center');im=heat_dates(ax[1],dates,rows,labels,'b  Day/night spatial coverage (%)');fig.colorbar(im,cax=ax[1].inset_axes([1.01,0,.012,1]));date_axes(ax[0],dates);save(fig,dest,'03_thermal',title+'  •  Daytime and nighttime thermal context','Overpass LST is not air temperature; day and night valid footprints can differ.')
    if len(surf):
        fig,ax=plt.subplots(2,1,figsize=(10,5.8),sharex=True);h=surf[(surf.sensor=='S2')&(surf.valid_frac>=.5)];sensor='S2'
        if h.empty:h=surf[(surf.sensor=='Landsat')&(surf.valid_frac>=.5)];sensor='Landsat'
        for s,col,lab in [('low_built_0_10',BLUE,'<10% built'),('medium_built_10_30',GOLD,'10–30% built'),('high_built_30_plus',TEAL,'≥30% built')]:
            z=h[h.stratum==s];ax[0].scatter(z.date,z.snow_frac_40*100,s=23,label=lab,color=col,edgecolor='white',linewidth=.25)
        z=h[h.stratum=='all_land'].sort_values('date');ax[1].vlines(z.date,z.snow_frac_50*100,z.snow_frac_20*100,color=GREY,alpha=.7,lw=1.4,label='NDSI 0.2–0.5 range');ax[1].scatter(z.date,z.snow_frac_40*100,color=BLUE,s=20,label='NDSI 0.4')
        panel(ax[0],'a','Snow-positive area by built-density class');panel(ax[1],'b','NDSI threshold envelope on acquisition dates');
        for a in ax:legend(a,ncol=3,loc='upper center');a.set_ylim(-3,114);a.set_yticks(range(0,101,20));a.set_ylabel('Snow-positive (%)')
        date_axes(ax,dates);save(fig,dest,'04_built_gradient',title+'  •  Urban density and snow classification',f'{LABEL[sensor]} land pixels; fixed GHSL 2020 built-surface strata, not individual rooftops.')
    pairs=table(out/'surface_cross_sensor_pairs.csv');density=table(out/'built_density_paired_dates.csv',parse_dates=['date'])
    if len(pairs):
        groups=list(pairs.groupby(['sensor_a','sensor_b']));nc=min(3,len(groups));nr=int(np.ceil(len(groups)/nc));fig,axes=plt.subplots(nr,nc,figsize=(3.45*nc,3.35*nr+.5),sharex=True,sharey=True,squeeze=False);axes=axes.ravel()
        for i,((a,b),h) in enumerate(groups):
            ax=axes[i];x=h.value_a*100;v=h.value_b*100;ax.scatter(x,v,color=BLUE,s=20,alpha=.7,edgecolor='white',linewidth=.2);ax.plot([0,100],[0,100],ls='--',color=GREY,lw=.8);rho=spearmanr(x,v).statistic if len(h)>=3 and x.nunique()>1 and v.nunique()>1 else np.nan;ax.text(.04,.96,f'n = {len(h)}\nρ = {rho:.2f}' if np.isfinite(rho) else f'n = {len(h)}',transform=ax.transAxes,va='top',fontsize=8);panel(ax,chr(97+i),f'{LABEL.get(a,a)} / {LABEL.get(b,b)}');ax.set(xlim=(-5,105),ylim=(-5,105),aspect='equal');ax.set_xlabel(LABEL.get(a,a)+' (%)');ax.set_ylabel(LABEL.get(b,b)+' (%)')
        for ax in axes[len(groups):]:ax.axis('off')
        save(fig,dest,'05_paired_comparisons',title+'  •  Same-day sensor consistency','Each panel uses matched dates, not identical pixel footprints. ρ is descriptive, not accuracy.')
    if len(density):
        fig,ax=plt.subplots(figsize=(10,3.8));
        for p,h in density.groupby('sensor'):
            ax.scatter(h.date,h.high_minus_low_pp,s=21,color=COL.get(p,GREY),label=LABEL.get(p,p),alpha=.85)
        ax.axhline(0,color=GREY,lw=.8);ax.set_ylabel('High minus low\nsnow-positive area (pp)');legend(ax,ncol=2);date_axes(ax,dates);save(fig,dest,'05b_density_contrast',title+'  •  Paired urban-density contrast','Negative values indicate less snow-positive area in high built-density land, not a causal heating effect.')
    maps=list((out/'maps').glob('*_snow.tif'))
    if maps:
        fig,axes=plt.subplots(1,len(maps),figsize=(3.0*len(maps),3.7),squeeze=False);cmap=ListedColormap(['#445B69','#C5E7F5']);cmap.set_bad('#D9DDE0')
        for i,(a,p) in enumerate(zip(axes.ravel(),sorted(maps,key=lambda p:(p.stem.split('_')[0],0 if '_winter_' in p.stem else 1)))):
            with rio.open(p) as ds:a.imshow(clean(ds.read(1),ds.nodata),cmap=cmap,vmin=0,vmax=1,extent=[ds.bounds.left/1000,ds.bounds.right/1000,ds.bounds.bottom/1000,ds.bounds.top/1000]);a.set_title(chr(97+i)+'  '+p.stem.replace('_snow','').replace('_','\n'),fontsize=9);a.set(xlabel='UTM east (km)',ylabel='UTM north (km)');a.xaxis.set_major_locator(MaxNLocator(4));a.yaxis.set_major_locator(MaxNLocator(4));a.set_aspect('equal')
        fig.legend(handles=[Patch(color='#D9DDE0',label='Invalid/excluded'),Patch(color='#445B69',label='Below threshold'),Patch(color='#C5E7F5',label='Snow-positive')],loc='lower center',bbox_to_anchor=(.5,.015),ncol=3,frameon=False);save(fig,dest,'06_maps',title+'  •  Seasonal spatial contrasts','Selected high winter and low spring observations; optical NDSI ≥0.4.',bottom=.13)
    roof_figures(out,dest,city,y,roof_valid)


def roof_figures(out,dest,city,y,roof_valid):
    title=f'{city}  |  {y}/{str(y+1)[-2:]}';p=table(out/'roof_phenology.csv.gz');d=out/'diagnostics_v2';dates=season_dates(y)
    if p.empty:return
    h=p[(p.sensor=='S2')&(p.method==f'ndsi40_snow10_qa{int(roof_valid*100)}')];z=h[h.sdd_status.eq('bracketed')];
    if h.empty:return
    fig,ax=plt.subplots(2,2,figsize=(10,8.0),gridspec_kw={'height_ratios':[1.2,1]});a,b,c,e=ax.ravel();status={'bracketed':'Confirmed narrow interval','unconfirmed_low':'Unconfirmed low','wide_interval':'Wide interval','incomplete_late_season':'Late season incomplete','no_robust_snow_detected':'No robust snow signal','insufficient_observations':'Too few observations','right_censored_last_snow':'Snow at last observation'}
    counts=h.sdd_status.value_counts();a.barh([status.get(k,k) for k in counts.index],counts.values,color=[TEAL if k=='bracketed' else GREY for k in counts.index]);a.invert_yaxis();a.set_xlabel('Roof count');panel(a,'a','Eligibility and timing status');a.bar_label(a.containers[0],padding=3,fontsize=8);a.set_xlim(0,max(counts)*1.25)
    panel(b,'b','Spatial distribution of confirmed roofs');b.set(xlabel='UTM east (km)',ylabel='UTM north (km)',aspect='equal');
    if len(z):
        lo=z.sdd_mid.min();hi=z.sdd_mid.max();norm=Normalize(lo-.5 if lo==hi else lo,hi+.5 if lo==hi else hi);sc=b.scatter(z.x_m/1000,z.y_m/1000,c=z.sdd_mid,cmap='cividis',norm=norm,s=22,edgecolors='white',linewidth=.25);cb=fig.colorbar(sc,ax=b,shrink=.82,pad=.02);cb.ax.yaxis.set_major_formatter(FuncFormatter(lambda v,p:(dates[0]+pd.Timedelta(days=float(v))).strftime('%d %b')));cb.set_label('Disappearance midpoint');roi,_=roi_for(city);b.set_xlim(roi.bounds[0]/1000,roi.bounds[2]/1000);b.set_ylim(roi.bounds[1]/1000,roi.bounds[3]/1000);b.xaxis.set_major_locator(MaxNLocator(4));b.yaxis.set_major_locator(MaxNLocator(4));xmin,xmax=b.get_xlim();ymin,ymax=b.get_ylim();b.plot([xmin+.8,xmin+5.8],[ymin+.8,ymin+.8],color=NAVY,lw=2);b.text(xmin+3.3,ymin+1.15,'5 km',ha='center',fontsize=7)
        counts=z.sdd_mid.value_counts().sort_index();c.bar(counts.index,counts.values,width=.65,color=BLUE);c.axvline(z.sdd_mid.median(),color=ORANGE,ls='--',lw=1,label='Median');day_format(c,y);c.xaxis.set_major_locator(MaxNLocator(5));c.set_ylabel('Roof count');c.tick_params(axis='x',rotation=25);legend(c);panel(c,'c','Midpoint concentration (discrete dates)');
        group=z.groupby(['sdd_lower','sdd_upper']).size().sort_values(ascending=False).head(12).sort_index();
        for i,((l,u),n) in enumerate(group.items()):e.plot([l,u],[i,i],lw=2+5*n/len(z),color=BLUE,solid_capstyle='round');e.scatter((l+u)/2,i,s=12,color=GOLD,zorder=3)
        e.set_yticks(range(len(group)),[str(n) for n in group.values]);e.set_ylabel('Roofs sharing interval');day_format(e,y);e.xaxis.set_major_locator(MaxNLocator(5));e.tick_params(axis='x',rotation=25);panel(e,'d','Most frequent observed brackets');
    else:
        for a in (b,c,e):a.text(.5,.5,'No confirmed intervals',transform=a.transAxes,ha='center');a.set_axis_off()
    save(fig,dest,'07_roof_phenology',title+'  •  Rooftop disappearance intervals',f'Sentinel-2 interior pixels; n = {len(z)} confirmed of {len(h)} observed eligible roofs. Midpoints are not exact melt dates.')
    q=table(d/'sensitivity_matched_cohort.csv');
    if len(q):
        q=q[q.sensor.eq('S2')].copy().sort_values('method');
        if len(q):
            def label(s):
                if s.startswith('summer'):return 'Summer spectral screen'
                m=re.match(r'ndsi(\d+)_snow(\d+)_qa(\d+)',s);return f'NDSI {int(m[1])/100:.1f} | snow {m[2]}% | QA {m[3]}%' if m else s
            labels=[label(s) for s in q.method];yy=np.arange(len(q));fig,ax=plt.subplots(1,3,figsize=(12,6.5),sharey=True,gridspec_kw={'width_ratios':[1.1,1.3,1]});a,b,c=ax
            a.barh(yy,q.n_qualifying,color='#D7E2EA');a.barh(yy,q.n_common_baseline,color=BLUE);a.set_yticks(yy,labels);a.invert_yaxis();a.set_xlabel('Roof count');a.xaxis.set_major_locator(MaxNLocator(5,integer=True));panel(a,'a','Cohort size');a.legend(handles=[Patch(color='#D7E2EA',label='All qualifying'),Patch(color=BLUE,label='Shared with baseline')],loc='upper center',bbox_to_anchor=(.5,-.13),fontsize=7)
            b.hlines(yy,q.q25_sdd,q.q75_sdd,color=GREY,lw=2);b.scatter(q.median_sdd,yy,color=BLUE,s=25,label='Median');b.scatter(q.common_median_sdd,yy,color=ORANGE,marker='|',s=75,label='Fixed-cohort median');day_format(b,y);b.xaxis.set_major_locator(MaxNLocator(4));b.set_xlabel('Disappearance date');panel(b,'b','Median and interquartile range');legend(b,loc='upper center',bbox_to_anchor=(.5,-.13),fontsize=7)
            c.hlines(yy,q.q10_paired_shift,q.q90_paired_shift,color=GREY,lw=2);c.scatter(q.median_paired_shift,yy,color=ORANGE,s=25);c.axvline(0,color=GREY,ls='--',lw=.8);c.set_xlabel('Paired shift (days)');lims=c.get_xlim();c.set_xlim(min(-1,lims[0]),max(1,lims[1]));c.xaxis.set_major_locator(MaxNLocator(5,integer=True));panel(c,'c','Same roofs: Δ median (10–90%)');
            for a in ax:a.grid(axis='x',lw=.5,color=LIGHT);a.set_axisbelow(True)
            save(fig,dest,'08_roof_sensitivity',title+'  •  Threshold robustness and sample selection','Baseline NDSI 0.4; snow 10%; configured roof QA. Paired shifts use shared roof IDs; fixed cohort uses all scenarios.',bottom=.06)
    q=table(d/'daily_roof_coverage.csv',parse_dates=['date']);
    if len(q):
        q=q[q.sensor.eq('S2')].sort_values('date');
        if len(q):
            fig,ax=plt.subplots(2,1,figsize=(10,5.3),sharex=True);a,b=ax;a.vlines(q.date,q.median_lower*100,q.median_upper*100,color=GREY,lw=1.3,label='Median pixel-support bounds');a.scatter(q.date,q.median_snow_valid*100,s=18,color=BLUE,label='All valid roofs');a.scatter(q.date,q.median_snow_qualified*100,s=13,color=ORANGE,marker='x',label='Confirmed seasonal cohort');a.set(ylabel='Snow-positive (%)',ylim=(-4,104));legend(a,ncol=3);panel(a,'a','Roof-date snow signal and missing-pixel bounds');b.scatter(q.date,q.n_valid_roofs/q.n_eligible_roofs*100,color=BLUE,s=18,label='Roof QA passed');b.scatter(q.date,q.n_strict_valid/q.n_eligible_roofs*100,color=TEAL,s=15,marker='^',label='Unambiguous under missing-pixel bounds');b.set(ylabel='Eligible roofs (%)',ylim=(-4,104));legend(b,ncol=2);panel(b,'b','Fraction of seasonal eligible cohort observed');date_axes(ax,dates);save(fig,dest,'09_roof_observation_coverage',title+'  •  Rooftop observation support','Bounds allow all missing interior pixels to be snow or snow-free; no temporal interpolation.')
    q=table(d/'pixel_threshold_quantization.csv');r=table(d/'strict_vs_baseline.csv.gz');
    if len(q):
        q=q[q.sensor.eq('S2')].copy();fig,ax=plt.subplots(1,2,figsize=(10,4));a,b=ax;q['identical']=(q.min_snow_pixels_05==q.min_snow_pixels_10)&(q.min_snow_pixels_10==q.min_snow_pixels_20);a.bar(q.valid_pixels,q.n_roof_dates,color=np.where(q.identical,ORANGE,BLUE),width=.9);a.set(xlabel='Valid interior pixels',ylabel='Roof-date count');a.set_xscale('log');a.legend(handles=[Patch(color=ORANGE,label='5/10/20% identical'),Patch(color=BLUE,label='Thresholds distinguishable')],fontsize=7);panel(a,'a','Pixel-count quantization');
        if len(r):
            r=r[r.sensor.eq('S2')];good=r[r.sdd_status.eq('bracketed')];n=len(r);b.scatter(good.sdd_mid_base,good.sdd_mid_strict,color=TEAL,s=17,alpha=.65);vals=pd.concat([good.sdd_mid_base,good.sdd_mid_strict]).dropna();
            if len(vals):b.plot([vals.min()-1,vals.max()+1],[vals.min()-1,vals.max()+1],ls='--',color=GREY,lw=.8)
            day_format(b,y);day_format(b,y,'y');b.xaxis.set_major_locator(MaxNLocator(4));b.yaxis.set_major_locator(MaxNLocator(4));b.tick_params(axis='x',rotation=25);b.set(xlabel='Baseline midpoint',ylabel='Conservative midpoint');b.text(.03,.97,f'{len(good)} / {n} retained',transform=b.transAxes,va='top',fontsize=8)
        else:b.text(.5,.5,'No matched conservative estimates',transform=b.transAxes,ha='center')
        panel(b,'b','Missing-pixel sensitivity');save(fig,dest,'10_roof_discretization',title+'  •  Discrete thresholds and timing uncertainty','Integer pixel counts may make distinct thresholds equivalent. Conservative estimates exclude ambiguous states.')


def regional_figures(summary,out):
    if summary.empty:return
    out=Path(out);cities=[c for c in CITIES if c in set(summary.city)];x=summary.copy()
    for name,col,label in [('00_acquisition','S2_day_count','Sentinel-2 acquisition dates'),('01_coverage','S2_usable_dates','Usable Sentinel-2 dates (≥50% land area)'),('02_climate','air_C_season','Mean winter air temperature (°C)'),('03_roof_sdd','S2_median_sdd_day','Median disappearance day since 1 October'),('04_roof_coverage','S2_bracketed_roofs','Qualifying rooftop intervals')]:
        if col not in x or x[col].notna().sum()==0:continue
        h=x.pivot(index='city',columns='winter_start',values=col).reindex(index=cities,columns=range(2017,2025));fig,ax=plt.subplots(figsize=(9,5.8));a=h.to_numpy(float);cm=plt.get_cmap('cividis').copy();cm.set_bad('#E0E2E4');im=ax.imshow(a,cmap=cm,aspect='auto');ax.set_yticks(range(len(cities)),cities);ax.set_xticks(range(8),[f'{y}/{str(y+1)[-2:]}' for y in range(2017,2025)],rotation=25);fig.colorbar(im,ax=ax,label=label)
        for i in range(a.shape[0]):
            for j in range(a.shape[1]):
                if np.isfinite(a[i,j]):v=a[i,j];color='white' if im.norm(v)<.45 else NAVY;ax.text(j,i,f'{v:.1f}' if col in ('air_C_season','S2_median_sdd_day') else f'{v:.0f}',ha='center',va='center',fontsize=8,color=color)
        save(fig,out,name,label,'Grey cells are unavailable, not zero. First two winters are supplementary.')
