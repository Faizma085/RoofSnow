"""Run the NatureCity local 12-city pipeline. Python 3.11/3.12 recommended."""
from pathlib import Path
import argparse, logging, traceback, time, sys, os, hashlib
os.environ.setdefault('OMP_NUM_THREADS','2')
os.environ.setdefault('OPENBLAS_NUM_THREADS','2')
from common import *
from context import acquisitions,viirs_static,context_winter
from roofs import load_roofs,add_covariates
from optical import process_optical
from phenology import roof_phenology,summarize_winter,export_roof_gis
from figures import winter_figures
from diagnostics import diagnostics
from regional_models import synthesis

P=argparse.ArgumentParser(description=__doc__)
P.add_argument('--data-root',type=Path,default=Path(r'G:\Nature_City\GoogleDriveDownload'))
P.add_argument('--cmab-root',type=Path,default=Path(r'G:\Nature_City\CMAB_City_24km'))
P.add_argument('--output-root',type=Path,default=Path(r'G:\Nature_City\NatureCity_Analysis_V2'))
P.add_argument('--cities',nargs='+',choices=list(CITIES),default=list(CITIES),help='Default all 12 cities')
P.add_argument('--winters',nargs='+',type=int,choices=list(range(2017,2025)),default=list(range(2017,2025)),help='Winter START years; 2024 means Oct 2024–Apr 2025')
P.add_argument('--year-column',default=None,help='Exact CMAB column containing verified four-digit construction year; inspect audit first')
P.add_argument('--height-column',default=None,help='Exact CMAB column containing verified height in metres; inspect audit first')
P.add_argument('--audit-only',action='store_true',help='Only catalog and building geometry checks, no satellite raster processing')
P.add_argument('--regional-only',action='store_true',help='Combine already processed outputs; no input raster reads')
P.add_argument('--figures-only',action='store_true',help='Read existing derived tables; write figures_v2 and diagnostics_v2 without raster processing')
P.add_argument('--no-figures',action='store_true',help='Skip per-winter plots (regional summary plots remain)')
P.add_argument('--no-ml',action='store_true',help='Skip ridge/XGBoost leave-one-city-out modelling')
P.add_argument('--force',action='store_true',help='Recompute even if inputs and code unchanged; writes only derived output folder')
P.add_argument('--roof-valid',type=float,default=.8,help='Minimum valid interior roof pixel fraction; default 0.8')
P.add_argument('--edge-margin',type=float,default=1.,help='Additional interior margin, metres; default 1')
P.add_argument('--max-gap',type=int,default=10,help='Maximum disappearance bracket width, days; default 10')

def code_hash():
    h=hashlib.sha256()
    for p in sorted(Path(__file__).parent.glob('*.py')):h.update(p.read_bytes())
    return h.hexdigest()

def setup(out):
    out.mkdir(exist_ok=True,parents=True)
    logging.basicConfig(level=logging.INFO,format='%(asctime)s | %(levelname)s | %(message)s',handlers=[logging.StreamHandler(sys.stdout),logging.FileHandler(out/'analysis.log',encoding='utf-8')],force=True)

def main(argv=None):
    a=P.parse_args(argv);cities=list(dict.fromkeys(a.cities));winters=sorted(set(a.winters));root=a.output_root.resolve()
    if not (0<a.roof_valid<=1) or a.edge_margin<0 or a.max_gap<1:P.error('Invalid QA threshold or margin')
    if root==a.data_root.resolve() or root==a.cmab_root.resolve() or a.data_root.resolve() in root.parents or a.cmab_root.resolve() in root.parents:P.error('Output must be separate from input roots')
    setup(root);logging.getLogger('fontTools').setLevel(logging.WARNING);LOG.info('Data: %s | CMAB: %s | Derived outputs: %s',a.data_root,a.cmab_root,root)
    if a.figures_only:
        found=0
        for city in cities:
            for y in winters:
                d=root/city/f'{y}_{y+1}'
                if not (d/'winter_summary.csv').exists():continue
                found+=1;LOG.info('Redrawing %s %s',city,y);diagnostics(d,y,a.roof_valid,a.max_gap);winter_figures(d,city,y,a.roof_valid,dest=d/'figures_v2')
        if not found:LOG.error('No existing derived winter tables found. Check --output-root.');return 1
        return 0
    if a.regional_only:synthesis(root,cities,winters,a.roof_valid,not a.no_ml);return 0
    if not a.data_root.is_dir():P.error(f'Data folder not found: {a.data_root}')
    if not a.cmab_root.is_dir():LOG.warning('CMAB folder missing: context-only analysis will be performed')
    code=code_hash();config={'code_hash':code,'cities':cities,'winters':winters,'roof_valid':a.roof_valid,'edge_margin_m':a.edge_margin,'max_gap_days':a.max_gap,'min_pixels':4,'construction_year_column':a.year_column,'height_column':a.height_column,'no_figures':a.no_figures}
    write_json(config,root/'run_config.json');errors=[];statuses=[]
    with rio.Env(GDAL_CACHEMAX=256*1024*1024,GDAL_NUM_THREADS='2'):
        for city in cities:
            out=root/city;out.mkdir(exist_ok=True,parents=True);roi,crs=roi_for(city);LOG.info('===== %s | %s =====',city,crs.to_string())
            try:
                cat=Catalog(a.data_root,city,root);cat.audit(out)
                if not cat.files:LOG.warning('No inputs for %s; skip',city);statuses.append({'city':city,'status':'no_input_files'});continue
                acquisitions(cat,out);g=load_roofs(a.cmab_root,city,roi,crs,out,a.year_column,a.height_column)
                if a.audit_only:statuses.append({'city':city,'status':'audit_only','cmab_geometry_records':len(g) if g is not None else 0});continue
                add_covariates(g,cat,out);viirs_static(cat,roi,crs,out)
                gp=Path(a.cmab_root)/city/f'CMAB_{city}.gpkg';cmab_sig=(str(gp),gp.stat().st_size,gp.stat().st_mtime_ns) if gp.exists() else None
                if g is not None and cmab_sig is None:
                    gp=next(Path(a.cmab_root).rglob(f'CMAB_{city}.gpkg'));cmab_sig=(str(gp),gp.stat().st_size,gp.stat().st_mtime_ns)
                # Static outputs preserved separately. Existing original files are never edited.
                for y in winters:
                    d=out/f'{y}_{y+1}';d.mkdir(exist_ok=True);marker=d/'processing_status.json';keys=[f'{p}_{mo}' for p in PRODUCTS+('MOD11A2','MYD11A2') for mo in season_months(y)]+list(STATIC)+[f'S2_summer_reference_{y}',f'VIIRS_monthly_{y}']
                    sig=hashlib.sha256(json.dumps([code,cat.fingerprint(keys),cmab_sig,a.year_column,a.height_column,a.roof_valid,a.edge_margin,a.max_gap,a.no_figures],default=str).encode()).hexdigest()
                    if marker.exists() and not a.force:
                        old=json.loads(marker.read_text())
                        if old.get('fingerprint')==sig and old.get('status')=='processed' and (d/'winter_summary.csv').exists():LOG.info('%s %s already processed, skipping',city,y);statuses.append(old);continue
                    LOG.info('Winter %s/%s',y,y+1);t=time.monotonic()
                    # Remove only prior derived outputs with recognized filenames.
                    for p in (d/'maps').glob('*.tif'):p.unlink()
                    for p in (d/'figures').glob('*'):
                        if p.is_file() and p.suffix in ('.png','.pdf'):p.unlink()
                    for name in ('roof_status_counts.csv','roof_sensitivity.csv','roof_cross_sensor_timing.csv','roof_same_day_pairs.csv.gz','roof_reference_sdd.csv','block_open_daily.csv','roof_reference_daily.csv.gz','roof_event_depletion.csv.gz','roof_phenology_primary.gpkg','roof_group_summary.csv','roof_same_day_agreement_summary.csv'):
                        p=d/name
                        if p.exists():p.unlink()
                    write_json({'city':city,'winter_start':y,'status':'running','fingerprint':sig},marker)
                    try:
                        era,snow,lst=context_winter(cat,roi,crs,y,d);process_optical(cat,roi,crs,g,y,d,edge_margin=a.edge_margin,roof_valid=a.roof_valid)
                        ph=roof_phenology(d,y,g,a.roof_valid,a.max_gap);r=summarize_winter(cat,y,d,era,snow,lst,ph,a.roof_valid);export_roof_gis(d,g,ph,a.roof_valid)
                        from comparisons import compare_roofs, event_depletion
                        compare_roofs(d,y,g,a.roof_valid,a.max_gap);event_depletion(d,y,era,a.roof_valid)
                        diagnostics(d,y,a.roof_valid,a.max_gap)
                        if not a.no_figures:winter_figures(d,city,y,a.roof_valid)
                        errs=sum(len(table(d/p)) for p in ('context_errors.csv','optical_errors.csv'));missing=[k for k in keys if k.rsplit('_',1)[0] in PRODUCTS and cat.get(k) is None]
                        row={'city':city,'winter_start':y,'status':'processed' if errs==0 else 'processed_with_file_errors','fingerprint':sig,'missing_monthly_products':missing,'file_errors':errs,'cmab_available':g is not None,'analysis_parameters':{'roof_valid':a.roof_valid,'edge_margin_m':a.edge_margin,'max_gap_days':a.max_gap,'construction_year_column':a.year_column,'height_column':a.height_column},'elapsed_seconds':round(time.monotonic()-t,1),'warning':'Processed is not proof of usable rooftop observations. See summary and QA.'};write_json(row,marker);statuses.append(row);LOG.info('Finished %s %s in %.1f s; %d file errors',city,y,time.monotonic()-t,errs)
                    except Exception as e:
                        LOG.exception('Winter failed: %s %s',city,y);row={'city':city,'winter_start':y,'status':'failed','fingerprint':sig,'error':str(e)};write_json(row,marker);statuses.append(row);errors.append(row)
            except Exception as e:LOG.exception('City failed: %s',city);errors.append({'city':city,'error':str(e)});statuses.append({'city':city,'status':'failed','error':str(e)})
    write_csv(pd.DataFrame(statuses),root/'processing_status.csv');write_json(errors,root/'processing_errors.json')
    if not a.audit_only:
        try:synthesis(root,cities,winters,a.roof_valid,not a.no_ml)
        except Exception as e:LOG.exception('Regional synthesis failed');errors.append({'stage':'regional','error':str(e)});write_json(errors,root/'processing_errors.json')
    LOG.info('Completed requested run. Review processing_status.csv and analysis.log. %d failed stages.',len(errors));return 1 if errors else 0

if __name__=='__main__':raise SystemExit(main())
