from pathlib import Path
import pandas as pd,numpy as np, matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.colors import ListedColormap, TwoSlopeNorm
from PIL import Image
import shutil
import argparse
parser=argparse.ArgumentParser(description="Regenerate manuscript figures from completed V2 and V6 outputs")
parser.add_argument('--v2',type=Path,required=True,help='V2 output root')
parser.add_argument('--v6',type=Path,required=True,help='V6 output root')
parser.add_argument('--out',type=Path,required=True,help='Separate figure/source-data output directory')
args=parser.parse_args()
V=args.v2.resolve()/'Regional'; P=args.v6.resolve()/'Regional'; O=args.out.resolve()
MAPS=args.v6.resolve()/'Harbin'/'2024_2025'/'S2'/'figures'
for srcroot in [args.v2.resolve(),args.v6.resolve()]:
 if O==srcroot or srcroot in O.parents: parser.error('Output must be outside input results')
F=O/'Figures'; S=O/'Source_data'; F.mkdir(parents=True,exist_ok=True); S.mkdir(parents=True,exist_ok=True)
plt.rcParams.update({'font.family':'DejaVu Sans','font.size':8,'axes.labelsize':8,'axes.titlesize':9,'axes.spines.top':False,'axes.spines.right':False,'xtick.labelsize':7,'ytick.labelsize':7,'pdf.fonttype':42,'svg.fonttype':'none','savefig.facecolor':'white'})
blue='#176d8a';orange='#be562b';teal='#148479';grey='#a8b2ba';dark='#233e50'
cities=['Harbin','Qiqihar','Daqing','Jiamusi','Mudanjiang','Changchun','Jilin','Siping','Shenyang','Fushun','Anshan','Dalian'];years=list(range(2019,2025))
def save(fig,n):
 for ext in ['png','pdf','svg']:fig.savefig(F/(n+'.'+ext),dpi=600,bbox_inches='tight',pad_inches=.05)
 plt.close(fig)
def label(ax,s): ax.set_title(s,loc='left',fontweight='bold',pad=8)
def copy(src,dst):shutil.copy2((MAPS if (MAPS/src).is_file() else P)/src,F/dst)
copy('Fig1_environment_Harbin_2024.png','Fig1_environment.png');copy('Fig_atlas_median_sdd_day_S2.png','Fig2_multiyear_atlas.png');copy('Fig4_multiscale_Harbin_2024.png','Fig4_multiscale.png');copy('Fig_atlas_observed_persistence_pct_S2.png','ExtFig2_frequency_atlas.png')
# Use existing annual map as separate supplementary image; remove its overlapping suptitle via crop, preserving the panels and all legends.
im=Image.open(MAPS/'Fig2_surface_Harbin_2024.png');im.save(F/'ExtFig1_Harbin_annual.png')
b=pd.read_csv(P/'block_surface_panel.csv.gz');cw=pd.read_csv(P/'city_winter_surface_summary.csv');q=pd.read_csv(P/'matched_city_contrasts.csv');summary=pd.read_csv(P/'matched_city_bootstrap.csv');d=pd.read_csv(P/'matched_block_contrasts.csv');a=b.query('ndsi==0.4 and surface=="all_land"');co=pd.read_csv(P/'roof_cohort_regional.csv');v2=pd.read_csv(V/'city_winter_summary.csv');v2p=v2[v2.primary_period & v2.processing_status.eq('processed')];ml=pd.read_csv(V/'held_out_city_metrics.csv');reg=pd.read_csv(V/'exploratory_regression_coefficients.csv');cl=pd.read_csv(P/'matched_urban_climate_contrasts.csv');cs=pd.read_csv(P/'exploratory_within_city_climate_slopes.csv')
# Derived auditable tables
annual=a.groupby('winter_start')[['land_pixels','confirmed_pixels']].sum();annual['confirmed_pct']=100*annual.confirmed_pixels/annual.land_pixels;annual.to_csv(S/'annual_pixel_support.csv')
ct=a.groupby('city')[['land_pixels','confirmed_pixels']].sum();ct['confirmed_pct']=100*ct.confirmed_pixels/ct.land_pixels;ct['n_reportable_winters']=cw.query('ndsi==0.4 and surface=="all_land"').groupby('city').sdd_day.count();ct['median_city_winter_sdd']=cw.query('ndsi==0.4 and surface=="all_land"').groupby('city').sdd_day.median();ct=ct.reindex(cities);ct.to_csv(S/'city_surface_support.csv')
coh=co.groupby('minimum_pixels')[['eligible_roofs','confirmed_roofs','eligible_area_m2','accepted_buildings','accepted_area_m2']].sum();coh['count_pct']=100*coh.eligible_roofs/coh.accepted_buildings;coh['area_pct']=100*coh.eligible_area_m2/coh.accepted_area_m2;coh['confirmation_pct']=100*coh.confirmed_roofs/coh.eligible_roofs;coh.to_csv(S/'roof_cohort_summary.csv')
# sensitivity identical block-winter supports and all available contrasts
v=b[(b.sdd_mid_n>=20)&(b.confirmation_fraction>=.20)];p=v.pivot(index=['city','winter_start','block_id','ndsi'],columns='surface',values='sdd_mid_median');z=(p.built_50_100-p.built_0_10).dropna().unstack('ndsi').dropna();zc=z.groupby(['city','winter_start']).median().groupby('city').mean();rng=np.random.default_rng(42);r=[]
for t in zc:
 x=zc[t].to_numpy();lo,hi=np.quantile(rng.choice(x,(5000,len(x)),replace=True).mean(1),[.025,.975]);r.append(dict(ndsi=t,n_blocks=len(z),n_cities=len(x),mean_days=x.mean(),lo=lo,hi=hi))
sens=pd.DataFrame(r);sens.to_csv(S/'common_block_threshold_sensitivity.csv',index=False);zc.to_csv(S/'common_block_city_effects.csv');x=q.query('surface=="built_50_100"').set_index('city').difference_days;loo=pd.DataFrame({'excluded_city':x.index,'mean_days':[x.drop(i).mean() for i in x.index]});loo.to_csv(S/'leave_one_city_out.csv',index=False)
# Fig3 heatmap and matched contrasts
fig,ax=plt.subplots(1,2,figsize=(7.1,4.25),gridspec_kw={'width_ratios':[1.05,1.3]},layout='constrained');h=cw.query('ndsi==0.4 and surface=="all_land"').pivot(index='city',columns='winter_start',values='sdd_day').reindex(index=cities,columns=years);cm=plt.get_cmap('viridis').copy();cm.set_bad('#e7e9ec');im=ax[0].imshow(h,aspect='auto',cmap=cm,vmin=45,vmax=212);ax[0].set(xticks=range(6),xticklabels=[f'{y%100:02d}/{(y+1)%100:02d}' for y in years],yticks=range(12),yticklabels=cities);ax[0].tick_params(axis='x',rotation=45,length=0);ax[0].tick_params(axis='y',length=0);label(ax[0],'a  City-winter disappearance');cb=fig.colorbar(im,ax=ax[0],orientation='horizontal',pad=.12,shrink=.86);cb.set_label('Days after 1 October');
for i in range(len(cities)):
 for j in range(len(years)):
  x0=h.iloc[i,j]
  if np.isfinite(x0): ax[0].text(j,i,f'{x0:.0f}',ha='center',va='center',fontsize=6,color='white' if x0<143 else '#172531')
order=['built_50_100','built_land','roof_interior_4plus','grassland','cropland','bare','tree_cover'];names=['High vs low built','Built land vs low built','Roof pixels vs low built','Grass vs built land','Crop vs built land','Bare vs built land','Tree vs built land']
for i,(k,n) in enumerate(zip(order,names)):
 r=summary[summary.surface.eq(k)].iloc[0];vals=q[q.surface.eq(k)].difference_days.to_numpy();ax[1].scatter(vals,np.full(len(vals),i)+np.linspace(-.11,.11,len(vals)),s=12,color=grey,alpha=.85,linewidths=0);ax[1].plot([r.lo,r.hi],[i,i],lw=1.5,color=dark);ax[1].scatter(r.mean_days,i,s=30,color=orange,zorder=4,edgecolor='white',linewidth=.4);ax[1].text(27,i,f'{int(r.n_cities)}',va='center',ha='right',fontsize=7,color=dark)
ax[1].set_yticks(range(7),names);ax[1].invert_yaxis();ax[1].axvline(0,color='#68767b',lw=.8,ls='--');ax[1].set_xlim(-29,29);ax[1].set_xlabel('Timing difference (days)');label(ax[1],'b  Within-block surface contrasts');ax[1].text(.97,1.015,'Cities',transform=ax[1].transAxes,ha='right',fontsize=7);ax[1].grid(axis='x',alpha=.16);save(fig,'Fig3_surface_contrasts')
# Fig5 roof cohort and v2 per city
fig,ax=plt.subplots(1,2,figsize=(7.1,3.55),gridspec_kw={'width_ratios':[1,1.2]},layout='constrained');x=np.arange(5);ax[0].bar(x-.18,coh.count_pct,.35,color=blue,label='Building count');ax[0].bar(x+.18,coh.area_pct,.35,color=teal,label='Footprint area');ax[0].set(xticks=x,xticklabels=coh.index,ylabel='Eligible share (%)',xlabel='Minimum full interior pixels');ax[0].legend(frameon=False,fontsize=7);label(ax[0],'a  Spatial eligibility (V6)');ax[0].grid(axis='y',alpha=.15);q2=v2p.groupby('city')[['S2_eligible_roofs','S2_bracketed_roofs']].sum().reindex(cities);q2['rate']=100*q2.S2_bracketed_roofs/q2.S2_eligible_roofs;q2.to_csv(S/'v2_primary_rooftop_support.csv');
for i,(city,r) in enumerate(q2.iterrows()):
 if r.S2_eligible_roofs>0:ax[1].barh(i,100,color='#e8ecef',height=.6);ax[1].barh(i,r.rate,color=blue,height=.6);ax[1].text(102,i,f'{int(r.S2_bracketed_roofs):,}',va='center',fontsize=7)
 else:ax[1].text(2,i,'No cohort',va='center',color='#777',fontsize=7)
ax[1].set(yticks=np.arange(12),yticklabels=cities,xlim=(0,130),xticks=[0,25,50,75,100],xlabel='Confirmed eligible roof-winters (%)');ax[1].invert_yaxis();ax[1].text(.99,1.02,'Confirmed n',transform=ax[1].transAxes,ha='right',fontsize=7);label(ax[1],'b  Temporal support (V2)');save(fig,'Fig5_rooftop_support')
# Fig6 city contrasts & climate paired interval, plot within city distribution, not mechanistic inference
fig,ax=plt.subplots(1,2,figsize=(7.1,3.8),layout='constrained');x=q.query('surface=="built_50_100"').set_index('city').difference_days.reindex(cities);ax[0].barh(range(12),x,color=[blue if a<0 else orange for a in x],height=.64);ax[0].set(yticks=range(12),yticklabels=cities,xlabel='High minus low built (days)');ax[0].invert_yaxis();ax[0].axvline(0,color='k',lw=.6);ax[0].grid(axis='x',alpha=.15);label(ax[0],'a  Geographic heterogeneity')
for i,(city,h) in enumerate(cl.groupby('city')): ax[1].scatter(h.air_C,h.excess_loss_pp,s=12,alpha=.55,label=city,c=[plt.get_cmap('tab20')(i)],linewidths=0)
ax[1].axhline(0,color='k',lw=.6,ls='--');ax[1].axvline(0,color='#999',lw=.6);ax[1].set(xlabel='Mean intervening air temperature (°C)',ylabel='Excess high-built snow loss (pp)');label(ax[1],'b  Matched observation intervals');ax[1].legend(ncol=2,fontsize=5.8,frameon=False,loc='upper left');ax[1].grid(alpha=.13);save(fig,'Fig6_geographic_climate')
# ExtFig3 matched support threshold and city influence
fig,ax=plt.subplots(1,2,figsize=(7.1,3.3),layout='constrained');ax[0].errorbar(sens.ndsi,sens.mean_days,yerr=[sens.mean_days-sens.lo,sens.hi-sens.mean_days],fmt='o',color=blue,capsize=3);ax[0].axhline(0,color='grey',ls='--',lw=.7);ax[0].set(xticks=[.3,.4,.5],xlabel='NDSI cutoff',ylabel='High minus low built (days)');label(ax[0],'a  Common block-winter support');ax[0].text(.03,.04,f'{len(z):,} block-winters; {len(zc)} cities',transform=ax[0].transAxes,fontsize=7);ax[1].scatter(loo.mean_days,range(len(loo)),s=22,color=blue);ax[1].set(yticks=range(len(loo)),yticklabels=loo.excluded_city,xlabel='Estimate excluding city (days)');ax[1].invert_yaxis();ax[1].axvline(summary.query('surface=="built_50_100"').mean_days.iloc[0],color=orange,ls='--',lw=1);label(ax[1],'b  Leave-one-city-out');save(fig,'ExtFig3_threshold_influence')
# ExtFig4 V2 acquisition and predictive transfer
fig,ax=plt.subplots(1,2,figsize=(7.1,3.6),layout='constrained');a2=v2.groupby('winter_start')[['S2_day_count','S2_usable_dates']].median();ax[0].plot(a2.index,a2.S2_day_count,marker='o',label='Acquisition dates',color=blue);ax[0].plot(a2.index,a2.S2_usable_dates,marker='s',label='≥50% valid land',color=orange);ax[0].axvspan(2016.8,2018.5,color='#e8ecef',zorder=-1);ax[0].set(xticks=a2.index,xticklabels=[f'{y%100:02d}/{(y+1)%100:02d}' for y in a2.index],ylabel='Median city dates',xlabel='Winter');ax[0].tick_params(axis='x',rotation=45);ax[0].legend(frameon=False,fontsize=7);label(ax[0],'a  Optical observation support');mm=ml.pivot(index='held_out_city',columns='model',values='MAE_days')
for j,(mod,n,c) in enumerate([('median_baseline','Median baseline',grey),('ridge','Ridge',blue),('xgboost','XGBoost',orange)]):
 ax[1].scatter(mm[mod],np.full(len(mm),j)+np.linspace(-.12,.12,len(mm)),color=c,alpha=.7,s=15);ax[1].scatter(mm[mod].mean(),j,marker='D',color=dark,s=32);ax[1].text(25.5,j,f'{mm[mod].mean():.2f}',va='center',ha='right',fontsize=7)
ax[1].set(yticks=[0,1,2],yticklabels=['Median baseline','Ridge','XGBoost'],xlabel='Held-out city MAE (days)',xlim=(0,27));ax[1].invert_yaxis();label(ax[1],'b  Geographic transfer');save(fig,'ExtFig4_observation_and_transfer')
# Locator and source data references
coords=[(126.63,45.75),(123.96,47.34),(125.10,46.59),(130.32,46.80),(129.60,44.58),(125.32,43.88),(126.55,43.84),(124.35,43.17),(123.43,41.81),(123.95,41.88),(122.99,41.11),(121.62,38.92)];prov=['Heilongjiang']*5+['Jilin']*3+['Liaoning']*4
fig,ax=plt.subplots(figsize=(5.2,4.2),layout='constrained');colors={'Heilongjiang':blue,'Jilin':teal,'Liaoning':orange};offs={'Harbin':(5,4),'Qiqihar':(5,4),'Daqing':(-5,-9),'Jiamusi':(5,3),'Mudanjiang':(5,3),'Changchun':(-4,7),'Jilin':(6,0),'Siping':(-4,-9),'Shenyang':(-7,9),'Fushun':(5,-3),'Anshan':(-5,-9),'Dalian':(5,2)}
for k in colors:
 ii=[i for i,p0 in enumerate(prov) if p0==k];ax.scatter([coords[i][0] for i in ii],[coords[i][1] for i in ii],label=k,color=colors[k],s=28)
for i,c in enumerate(cities): dx,dy=offs[c];ax.annotate(c,coords[i],xytext=(dx,dy),textcoords='offset points',ha='right' if dx<0 else 'left',fontsize=7)
ax.set(xlim=(120.5,132),ylim=(38,48.3),xlabel='Longitude (°E)',ylabel='Latitude (°N)');ax.set_aspect(1/np.cos(np.deg2rad(43)));ax.grid(alpha=.2);ax.legend(frameon=False,fontsize=7,loc='lower right');label(ax,'Study-window centres');save(fig,'ExtFig5_study_locations');pd.DataFrame({'city':cities,'province':prov,'longitude':[x[0] for x in coords],'latitude':[x[1] for x in coords]}).to_csv(S/'study_locations.csv',index=False)
for n in ['matched_city_bootstrap.csv','matched_city_contrasts.csv','city_winter_surface_summary.csv','matched_urban_climate_contrasts.csv','exploratory_within_city_climate_slopes.csv','coverage.csv','spatial_autocorrelation.csv','roof_cohort_regional.csv'] :shutil.copy2(P/n,S/n)
for n in ['city_winter_summary.csv','held_out_city_metrics.csv','exploratory_regression_coefficients.csv','roof_age_coverage.csv','balanced_roof_panel_sensitivity.csv','exploratory_short_record_trends.csv']:shutil.copy2(V/n,S/('V2_'+n))
print('annual\n',annual.to_string());print('city\n',ct.to_string());print('cohort\n',coh.to_string());print('sensitivity\n',sens.to_string(index=False));print('LOO',loo.mean_days.min(),loo.mean_days.max());print('climate event count',len(cl),cl.city.nunique(),cl.excess_loss_pp.median(),cl.groupby('city').excess_loss_pp.mean().mean()); print('V6 overall',a.confirmed_pixels.sum()/a.land_pixels.sum())
