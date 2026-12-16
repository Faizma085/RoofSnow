"""Multi-city descriptive synthesis and explicitly exploratory statistical models.
Climate effects use city-winter units. Morphology effects use 2 km block-winter
medians, city-winter fixed effects, and block-clustered standard errors.
"""
from common import *
from scipy.stats import kendalltau, theilslopes
from scipy.special import log_ndtr
from scipy.optimize import minimize
import statsmodels.formula.api as smf
from statsmodels.stats.multitest import multipletests
from sklearn.model_selection import GroupKFold
from sklearn.pipeline import make_pipeline
from sklearn.impute import SimpleImputer
from sklearn.preprocessing import StandardScaler
from sklearn.linear_model import Ridge
from sklearn.metrics import mean_absolute_error,mean_squared_error,r2_score
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from figures import save,regional_figures,BLUE,ORANGE,TEAL,NAVY,GREY


def regression(data,out,name,y,features,fixed_effects,cluster,min_groups=8):
    cols=[y,cluster]+features+fixed_effects
    if not set(cols)<=set(data):return []
    x=data[list(dict.fromkeys(cols))].dropna().copy()
    if len(x)<max(20,len(features)+sum(x[c].nunique()-1 for c in fixed_effects)+5) or x[cluster].nunique()<min_groups:return []
    use=[]
    for k in features:
        sd=x[k].std(ddof=0)
        if np.isfinite(sd) and sd>1e-8:x[k]=(x[k]-x[k].mean())/sd;use.append(k)
    if not use:return []
    formula=y+' ~ '+' + '.join(use+['C('+c+')' for c in fixed_effects]);model=smf.ols(formula,x);rank=np.linalg.matrix_rank(model.exog)
    if rank<model.exog.shape[1]:LOG.warning('%s rank deficient; skip rather than report unstable coefficients',name);return []
    fit=model.fit(cov_type='cluster',cov_kwds={'groups':x[cluster],'use_correction':True},use_t=True);ci=fit.conf_int();rows=[]
    for k in use:rows.append({'model':name,'feature':k,'coefficient_days_per_SD':fit.params[k],'ci_low':ci.loc[k,0],'ci_high':ci.loc[k,1],'p_nominal':fit.pvalues[k],'n_units':len(x),'n_clusters':x[cluster].nunique(),'r2':fit.rsquared,'condition_number':fit.condition_number,'outcome':y,'cluster':cluster})
    (out/f'{name}_model.txt').write_text(fit.summary().as_text()+'\nExploratory; nominal cluster inference, not causal.\n',encoding='utf-8');return rows

def interval_fit(data,out,features):
    """Gaussian interval regression on block-winter median bounds; conditional
    on confirmed roof intervals. This is not a full censoring model of every roof.
    Point estimates only; no falsely independent roof-level likelihood p-values.
    """
    cols=['sdd_lower','sdd_upper','city_winter']+features
    if not set(cols)<=set(data):return
    d=data[cols].dropna().copy();d=d[d.sdd_upper>d.sdd_lower]
    if len(d)<30:return
    X=[];names=[]
    for k in features:
        sd=d[k].std(ddof=0)
        if sd>1e-8:X.append((d[k]-d[k].mean())/sd);names.append(k)
    if not names:return
    dummy=pd.get_dummies(d.city_winter,drop_first=True,dtype=float);X=np.column_stack([np.ones(len(d)),*X,dummy.to_numpy()]);lo=d.sdd_lower.to_numpy();hi=d.sdd_upper.to_numpy()
    if len(d)<=X.shape[1]+5 or np.linalg.matrix_rank(X)<X.shape[1]:return
    mid=(lo+hi)/2;b=np.linalg.lstsq(X,mid,rcond=None)[0];s=max(1.,np.std(mid-X@b));x0=np.r_[b,np.log(s)]
    def loss(theta):
        sigma=np.exp(theta[-1]);mu=X@theta[:-1];a=(lo-mu)/sigma;c=(hi-mu)/sigma
        # stable difference of normal CDF; switch to survival tail for a>=0.
        first=np.where(a>=0,log_ndtr(-a),log_ndtr(c));second=np.where(a>=0,log_ndtr(-c),log_ndtr(a));delta=np.minimum(second-first,-1e-14);lp=first+np.log(-np.expm1(delta))
        pa=np.exp(np.clip(-.5*a*a-.5*np.log(2*np.pi)-lp,-745,500));pc=np.exp(np.clip(-.5*c*c-.5*np.log(2*np.pi)-lp,-745,500))
        gmu=(pa-pc)/sigma;gs=a*pa-c*pc
        return -float(lp.sum()),-np.r_[X.T@gmu,gs.sum()]
    f=minimize(loss,x0,method='L-BFGS-B',jac=True,bounds=[(None,None)]*(len(x0)-1)+[(np.log(.2),np.log(200.))],options={'maxiter':600,'ftol':1e-10})
    write_csv(pd.DataFrame({'feature':names,'coefficient_days_per_SD':f.x[1:1+len(names)],'converged':bool(f.success),'n_block_winters':len(d),'sigma_days':np.exp(f.x[-1]),'objective':f.fun,'message':str(f.message)}),out/'interval_regression_exploratory.csv')


def predictive(data,out,features,do_ml=True):
    if not do_ml:return
    f=[k for k in features if k in data and data[k].notna().sum()>=10 and data[k].nunique()>1]
    d=data.dropna(subset=['sdd_mid']).copy();d=d[d[ f ].notna().any(axis=1)] if f else d.iloc[:0]
    if len(d)<30 or d.city.nunique()<3 or len(f)<2:return
    try:from xgboost import XGBRegressor
    except ImportError:XGBRegressor=None;LOG.warning('xgboost missing, ridge only. Install requirements for XGBoost and TreeSHAP.')
    folds=GroupKFold(n_splits=d.city.nunique());pred=[];shap_rows=[];coefs=[]
    for train,test in folds.split(d,groups=d.city):
        tr=d.iloc[train];te=d.iloc[test];features_fold=[k for k in f if tr[k].notna().any()];X=tr[features_fold];Y=tr.sdd_mid;Z=te[features_fold]
        if not features_fold:continue
        base=np.repeat(Y.median(),len(te));models={'median_baseline':base};ridge=make_pipeline(SimpleImputer(strategy='median'),StandardScaler(),Ridge(alpha=1.));ridge.fit(X,Y);models['ridge']=ridge.predict(Z)
        for k,b in zip(features_fold,ridge[-1].coef_):coefs.append({'held_out_city':te.city.iloc[0],'feature':k,'standardized_ridge_coefficient':b})
        if XGBRegressor:
            model=XGBRegressor(n_estimators=250,max_depth=3,learning_rate=.04,subsample=.8,colsample_bytree=.8,reg_lambda=2,n_jobs=2,random_state=42,objective='reg:squarederror',verbosity=0);model.fit(X,Y);models['xgboost']=model.predict(Z)
            # Native TreeSHAP contributions on held-out observations only.
            import xgboost as xgb
            contrib=model.get_booster().predict(xgb.DMatrix(Z,feature_names=features_fold),pred_contribs=True)
            for k,vals in zip(features_fold,contrib[:,:-1].T):shap_rows.append({'held_out_city':te.city.iloc[0],'feature':k,'n_test':len(te),'mean_abs_shap_days':np.abs(vals).mean(),'mean_signed_shap_days':vals.mean()})
        for name,val in models.items():
            x=te[['city','winter_start','block_id','sdd_mid']].copy();x['model']=name;x['prediction']=val;pred.append(x)
    if not pred:return
    p=pd.concat(pred,ignore_index=True);write_csv(p,out/'held_out_city_predictions.csv.gz');rows=[]
    for (city,model),a in p.groupby(['city','model']):rows.append({'held_out_city':city,'model':model,'n_block_winters':len(a),'MAE_days':mean_absolute_error(a.sdd_mid,a.prediction),'RMSE_days':np.sqrt(mean_squared_error(a.sdd_mid,a.prediction)),'R2':r2_score(a.sdd_mid,a.prediction) if len(a)>1 else np.nan})
    write_csv(pd.DataFrame(rows),out/'held_out_city_metrics.csv');write_csv(pd.DataFrame(coefs),out/'ridge_standardized_coefficients.csv');sh=pd.DataFrame(shap_rows);write_csv(sh,out/'held_out_TreeSHAP.csv')
    fig,ax=plt.subplots(1,2,figsize=(11,4.7));m=pd.DataFrame(rows).pivot(index='held_out_city',columns='model',values='MAE_days');m.plot.bar(ax=ax[0],color=[GREY,BLUE,TEAL][:len(m.columns)]);ax[0].set_ylabel('Held-out city MAE (days)');ax[0].legend(frameon=False,fontsize=8);ax[0].tick_params(axis='x',rotation=35)
    if len(sh):
        z=sh.groupby('feature').mean_abs_shap_days.mean().sort_values();ax[1].barh(z.index,z,color=TEAL);ax[1].set_xlabel('Mean |TreeSHAP| (days)')
    else:ax[1].axis('off')
    save(fig,out,'ML_held_out_cities','Predictive transfer across cities','Grouped city holdout; SHAP explains predictions, not causal contributions.')


def synthesis(root,cities,winters,roof_valid=.8,do_ml=True):
    full=set(cities)==set(CITIES) and set(winters)==set(range(2017,2025))
    subset_name=('-'.join(cities) if len(cities)<=3 else f'{len(cities)}cities_'+hashlib.sha256(','.join(cities).encode()).hexdigest()[:8])+'_'+('-'.join(map(str,winters)))
    out=root/'Regional' if full else root/'Regional_Subsets'/subset_name
    out.mkdir(exist_ok=True,parents=True);sums=[];blocks=[];clim=[];cohorts=[];age=[];sens=[];parameter_sets=set()
    # Remove stale derived model tables and figures only; never modify inputs.
    for pat in ('*_model.txt','exploratory_*.csv','interval_regression_exploratory.csv','held_out_*.csv*','ridge_standardized_coefficients.csv','ML_held_out_cities.*','city_winter_summary.csv','block_winter_medians.csv','city_winter_roof_outcomes.csv','roof_age_coverage.csv','balanced_roof_panel_sensitivity.csv','all_roof_sensitivity.csv.gz','synthesis_status.json'):
        for f in out.glob(pat):
            if f.is_file():f.unlink()
    for f in (out/'figures').glob('*'):
        if f.is_file() and f.suffix in ('.png','.pdf'):f.unlink()
    main_method=f'ndsi40_snow10_qa{int(roof_valid*100)}'
    for city in cities:
        city_ph=[]
        for y in winters:
            d=root/city/f'{y}_{y+1}';s=table(d/'winter_summary.csv')
            marker=d/'processing_status.json'
            if s.empty or not marker.exists():continue
            meta=json.loads(marker.read_text());status=meta.get('status')
            if status not in ('processed','processed_with_file_errors'):continue
            params=meta.get('analysis_parameters',{})
            if params and params.get('roof_valid')!=roof_valid:raise ValueError('Regional roof QA differs from processed QA; rerun with matching parameters')
            if params:parameter_sets.add(json.dumps(params,sort_keys=True))
            if len(parameter_sets)>1:raise ValueError('Incompatible city-winter analysis parameters. Rerun consistent settings before synthesis.')
            missing=meta.get('missing_monthly_products',[]);s['processing_status']=status;s['missing_monthly_products_n']=len(missing);s['missing_S2_months']=sum(k.startswith('S2_20m') for k in missing)
            sums.append(s);a=table(d/'roof_sensitivity.csv');
            if len(a):sens.append(a)
            if status!='processed' or s.missing_S2_months.iloc[0]>0:continue
            p=table(d/'roof_phenology.csv.gz');
            if not len(p):continue
            p=p[(p.sensor=='S2')&(p.method==main_method)].copy();city_ph.append(p[['roof_id','winter_start','sdd_status','sdd_mid','age_known']]);
            z=p[p.sdd_status.eq('bracketed')].copy();z['log_area']=np.log(z.area_m2);z['log_VIIRS']=np.log1p(z.VIIRS_summer.clip(lower=0));z['height_proxy_m']=z.cmab_height_m.combine_first(z.GHSL_height_m)
            age.append({'city':city,'winter_start':y,'eligible':len(p),'age_known':int(p.age_known.sum()),'bracketed':len(z),'bracketed_age_known':int(z.age_known.sum())})
            if not len(z):continue
            # Only observations wholly after the predictor window enter climate/transfer models.
            q=z[z.sdd_lower>=92]
            c={'city':city,'winter_start':y,'n_roofs_postJan':len(q),'sdd_mid':q.sdd_mid.median(),'sdd_lower':q.sdd_lower.median(),'sdd_upper':q.sdd_upper.median()};clim.append(c)
            for k,a in z.groupby('block_id'):
                for subset,b in [('all_bracketed',a),('post_Jan',a[a.sdd_lower>=92]),('known_age',a[a.age_known])]:
                    if len(b)<3:continue
                    features=['sdd_mid','sdd_lower','sdd_upper','log_area','built_frac_500m','built_frac_1100m','built_frac_2500m','GHSL_height_m','cmab_height_m','DSM_m','log_VIIRS','observed_snow_fraction','sdd_width']
                    r=b[features].median(numeric_only=True).to_dict();r.update({'city':city,'winter_start':y,'block_id':k,'city_winter':f'{city}_{y}','subset':subset,'n_roofs':len(b)});blocks.append(r)
        if city_ph:
            a=pd.concat(city_ph);q=a[a.winter_start>=2019];years=sorted(set(winters)&set(range(2019,2025)))
            if len(years)>=2:
                b=q[q.sdd_status.eq('bracketed')];ids=b.groupby('roof_id').winter_start.nunique();balanced=b[b.roof_id.isin(ids[ids==len(years)].index)]
                for y,g in balanced.groupby('winter_start'):cohorts.append({'city':city,'winter_start':y,'n_roofs_balanced':len(g),'median_sdd_balanced':g.sdd_mid.median(),'required_years':len(years)})
    if not sums:LOG.warning('No processed winter summaries for regional synthesis');return
    s=pd.concat(sums,ignore_index=True).sort_values(['city','winter_start']);acqs=[table(root/c/'acquisition_by_winter.csv') for c in cities];acqs=[a for a in acqs if len(a)];
    if acqs:s=s.merge(pd.concat(acqs,ignore_index=True).drop(columns=['expected_days']),on=['city','winter_start'],how='left',validate='one_to_one')
    write_csv(s,out/'city_winter_summary.csv');write_csv(pd.DataFrame(cohorts),out/'balanced_roof_panel_sensitivity.csv');write_csv(pd.DataFrame(age),out/'roof_age_coverage.csv');
    if sens:write_csv(pd.concat(sens,ignore_index=True),out/'all_roof_sensitivity.csv.gz')
    regional_figures(s,out/'figures');tr=[]
    for city,a in s[s.winter_start>=2019].groupby('city'):
        for v in ['air_C_season','snowfall_mm_season','S2_median_sdd_day','Landsat_median_snow_frac']:
            if v not in a:continue
            q=a[['winter_start',v]].dropna()
            if v=='S2_median_sdd_day' and 'S2_bracketed_roofs' in a:q=q.loc[a.loc[q.index,'S2_bracketed_roofs']>=10]
            if len(q)<6:continue
            ts=theilslopes(q[v],q.winter_start);tau,p=kendalltau(q.winter_start,q[v]);tr.append({'city':city,'variable':v,'n_winters':len(q),'sen_slope_per_year':ts.slope,'sen_low':ts.low_slope,'sen_high':ts.high_slope,'kendall_tau':tau,'p_nominal':p})
    t=pd.DataFrame(tr)
    if len(t):
        t['p_BH']=np.nan;ok=t.p_nominal.notna();t.loc[ok,'p_BH']=multipletests(t.loc[ok,'p_nominal'],method='fdr_bh')[1]
    write_csv(t,out/'exploratory_short_record_trends.csv')
    b=pd.DataFrame(blocks);c=pd.DataFrame(clim);write_csv(b,out/'block_winter_medians.csv');write_csv(c,out/'city_winter_roof_outcomes.csv');fits=[]
    morph=['log_area','built_frac_500m','GHSL_height_m'];climate=['air_day_C_OctDec','air_night_C_OctDec','snowfall_mm_OctDec']
    if len(b):
        a=b[(b.winter_start>=2019)&b.subset.eq('all_bracketed')].copy()
        for outcome in ('sdd_mid','sdd_lower','sdd_upper'):
            fits+=regression(a,out,'morphology_'+outcome,outcome,morph,['city_winter'],'block_id')
        # Alternate spatial scales, and verified-age subgroup when available.
        for scale in (1100,2500):fits+=regression(a,out,f'morphology_scale_{scale}','sdd_mid',['log_area',f'built_frac_{scale}m','GHSL_height_m'],['city_winter'],'block_id')
        if 'log_VIIRS' in a:fits+=regression(a,out,'morphology_with_VIIRS','sdd_mid',morph+['log_VIIRS'],['city_winter'],'block_id')
        v=b[(b.winter_start>=2019)&b.subset.eq('known_age')];fits+=regression(v,out,'morphology_known_age','sdd_mid',morph,['city_winter'],'block_id')
        fits+=regression(a,out,'morphology_CMAB_height','sdd_mid',['log_area','built_frac_500m','cmab_height_m'],['city_winter'],'block_id')
        interval_fit(a,out,morph)
        pre=b[(b.winter_start>=2019)&b.subset.eq('post_Jan')].merge(s,on=['city','winter_start'],suffixes=('','_regional'),validate='many_to_one');predictive(pre,out,morph+['DSM_m','log_VIIRS']+climate+['SW_J_m2_OctDec','RH_pct_OctDec','wind_speed_m_s_OctDec'],do_ml)
    if len(c):
        q=c.merge(s,on=['city','winter_start'],validate='one_to_one');q=q[(q.winter_start>=2019)&(q.n_roofs_postJan>=10)].copy()
        if {'air_day_C_OctDec','air_night_C_OctDec'}<=set(q):q['mean_temp_OctDec']=(q.air_day_C_OctDec+q.air_night_C_OctDec)/2;q['DTR_OctDec']=q.air_day_C_OctDec-q.air_night_C_OctDec
        for outcome in ('sdd_mid','sdd_lower','sdd_upper'):fits+=regression(q,out,'climate_'+outcome,outcome,climate,['city','winter_start'],'city',min_groups=8)
        fits+=regression(q,out,'climate_mean_DTR','sdd_mid',['mean_temp_OctDec','DTR_OctDec','snowfall_mm_OctDec'],['city','winter_start'],'city',min_groups=8)
        # Exploratory effect modification by city-scale morphology. Center/scale
        # outside regression only for constructing interaction; interpret jointly.
        if len(b):
            morph_city=b[(b.winter_start>=2019)&b.subset.eq('post_Jan')].groupby(['city','winter_start']).built_frac_500m.median().rename('median_built').reset_index();q=q.merge(morph_city,on=['city','winter_start'],how='left');
            if {'air_day_C_OctDec','air_night_C_OctDec','median_built'}<=set(q):
                q['day_x_built']=(q.air_day_C_OctDec-q.air_day_C_OctDec.mean())*(q.median_built-q.median_built.mean());q['night_x_built']=(q.air_night_C_OctDec-q.air_night_C_OctDec.mean())*(q.median_built-q.median_built.mean());fits+=regression(q,out,'climate_morphology_interactions','sdd_mid',climate+['median_built','day_x_built','night_x_built'],['city','winter_start'],'city',min_groups=8)
    f=pd.DataFrame(fits);write_csv(f,out/'exploratory_regression_coefficients.csv')
    if len(f):
        z=f[f.model.isin(['morphology_sdd_mid','climate_sdd_mid'])];
        if len(z):
            fig,ax=plt.subplots(figsize=(8,4.8));labels=z.model.str.replace('_sdd_mid','')+': '+z.feature;ax.errorbar(z.coefficient_days_per_SD,np.arange(len(z)),xerr=[z.coefficient_days_per_SD-z.ci_low,z.ci_high-z.coefficient_days_per_SD],fmt='o',color=BLUE,capsize=3);ax.set_yticks(range(len(z)),labels);ax.axvline(0,color=GREY,ls='--');ax.set_xlabel('Difference in timing (days per predictor SD)');save(fig,out/'figures','05_regression','Exploratory associations','Clustered uncertainty; city-winter or block-winter units; not causal.')
    write_json({'cities_requested':cities,'winters_requested':winters,'city_winter_summaries':len(s),'block_winter_records_all_subsets':len(b),'climate_outcome_records':len(c),'regression_coefficients':len(f),'note':'Missing or underpowered analyses are omitted. Use logs and roof status tables before interpreting any estimates.'},out/'synthesis_status.json')
