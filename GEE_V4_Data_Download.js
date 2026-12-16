/* ROOFTOP SNOW PHENOLOGY | Northeast China, 12 cities | GEE JavaScript
 * Paste entire file into https://code.earthengine.google.com/ and click Run.
 * V4 DEFAULT: full 2017-2025 archive, one city per run (CITY_BATCH 1-12).
 * Winter data: every Jan-Apr and Oct-Dec month in calendar years 2017-2025.
 * Eight complete winters 2017/18-2024/25, plus two partial edge seasons.
 * Annual summer reference and VIIRS: every year 2017-2025.
 * Set CITY_BATCH to 1, 2, ..., 12; run each batch and start its Tasks.
 * Do not submit all batches at once; wait for available task quota and Drive space.
 * Each city gets its own Drive folder, UTM grid and 24 km x 24 km urban window.
 * Run export tasks in Tasks tab; use city/year batches to manage storage and quota.
 * City centres are approximate sampling centres, not administrative boundaries.
 * Retains V3 geometry corrections and all dataset processing.
 */

// ==================== 1. CONFIGURATION ====================
var CITIES = [
  {name:'Harbin',     province:'Heilongjiang', lon:126.63, lat:45.75},
  {name:'Qiqihar',    province:'Heilongjiang', lon:123.96, lat:47.34},
  {name:'Daqing',     province:'Heilongjiang', lon:125.10, lat:46.59},
  {name:'Jiamusi',    province:'Heilongjiang', lon:130.32, lat:46.80},
  {name:'Mudanjiang', province:'Heilongjiang', lon:129.60, lat:44.58},
  {name:'Changchun',  province:'Jilin',        lon:125.32, lat:43.88},
  {name:'Jilin',      province:'Jilin',        lon:126.55, lat:43.84},
  {name:'Siping',     province:'Jilin',        lon:124.35, lat:43.17},
  {name:'Shenyang',   province:'Liaoning',     lon:123.43, lat:41.81},
  {name:'Fushun',     province:'Liaoning',     lon:123.95, lat:41.88},
  {name:'Anshan',     province:'Liaoning',     lon:122.99, lat:41.11},
  {name:'Dalian',     province:'Liaoning',     lon:121.62, lat:38.92}
];
var OPTIONS = {
  CITY_FILTER: [], // [] = all 12; e.g. ['Harbin','Changchun','Shenyang']
  PROVINCE_FILTER: [], // [] = all; e.g. ['Heilongjiang']; intersects CITY_FILTER
  HALF_WIDTH_M: 12000, // 24 x 24 km standard window; change only with justification
  DRIVE_PREFIX: 'Rooftop_Snow_NE',
  CITY_BATCH: 1, // change to 2, 3, ... 12 for subsequent cities
  CITY_BATCH_SIZE: 1, // one city per run; avoids excessive task creation
  BATCH_YEARS: [2017,2018,2019,2020,2021,2022,2023,2024,2025], // winter start years
  INCLUDE_JAN_APR_2017: true, // partial 2016/17 winter; no exports dated 2016
  MONTH_FILTER: [], // all winter months (Oct-Apr)
  ANNUAL_YEARS: [2017,2018,2019,2020,2021,2022,2023,2024,2025],
  // 2025 winter start means Oct-Dec 2025 only; exclude both partial winters
  // (Jan-Apr 2017 and Oct-Dec 2025) from complete-winter phenology statistics.
  INCLUDE_STATIC: true, // set false after first successful export for each city
  INCLUDE_SUMMER: true,
  INCLUDE_VIIRS: true,
  INCLUDE_S2: true,
  INCLUDE_LANDSAT: true,
  INCLUDE_MODIS_SNOW: true,
  INCLUDE_MODIS_LST: true,
  INCLUDE_MODIS_8DAY: false,
  INCLUDE_ERA5_HOURLY: true,
  INCLUDE_ERA5_DAILY: true,
  EXPORT_INVENTORY: true, // complete selected winters, regardless of MONTH_FILTER
  INVENTORY_ONLY: false, // true: only optical inventories + city manifest, no rasters
  // Optional uploaded vector asset, one national asset or per-city assets.
  ROOF_ASSET: '',
  ROOF_ASSETS: {}, // e.g. {'Harbin':'projects/PROJECT/assets/CMAB_Harbin'}
  NDSI_THRESHOLD: 0.4, // provisional baseline, not validated for urban roofs
  TIMEZONE: 'Asia/Shanghai',
  NODATA: -9999,
  MAX_TASKS_PER_RUN: 600 // guard against accidentally creating thousands of tasks
};
function uniqueYears(a){
  var out=a.filter(function(y,i){return a.indexOf(y)===i;});
  out.forEach(function(y){if(y<2017 || y>2025 || y%1!==0) throw Error('Use integer years 2017-2025 only.');});
  return out;
}
var years=uniqueYears(OPTIONS.BATCH_YEARS).sort(function(a,b){return a-b;}), annualYears=uniqueYears(OPTIONS.ANNUAL_YEARS).sort(function(a,b){return a-b;});
// Internal season code 2016 is used ONLY for Jan-Apr 2017.
if(OPTIONS.INCLUDE_JAN_APR_2017 && years.indexOf(2017)!==-1) years.unshift(2016);
OPTIONS.MONTH_FILTER.forEach(function(m){if([10,11,12,1,2,3,4].indexOf(m)===-1) throw Error('Winter months must be Oct-Apr.');});
var eligibleCities=CITIES.filter(function(c){return (!OPTIONS.CITY_FILTER.length || OPTIONS.CITY_FILTER.indexOf(c.name)!==-1) && (!OPTIONS.PROVINCE_FILTER.length || OPTIONS.PROVINCE_FILTER.indexOf(c.province)!==-1);});
if(!eligibleCities.length) throw Error('No cities selected; check filters.');
if(OPTIONS.CITY_BATCH_SIZE<1 || OPTIONS.CITY_BATCH_SIZE%1!==0) throw Error('CITY_BATCH_SIZE must be a positive integer.');
var totalBatches=Math.ceil(eligibleCities.length/OPTIONS.CITY_BATCH_SIZE);
if(OPTIONS.CITY_BATCH<1 || OPTIONS.CITY_BATCH>totalBatches || OPTIONS.CITY_BATCH%1!==0) throw Error('CITY_BATCH must be 1 to '+totalBatches);
var cities=eligibleCities.slice((OPTIONS.CITY_BATCH-1)*OPTIONS.CITY_BATCH_SIZE,OPTIONS.CITY_BATCH*OPTIONS.CITY_BATCH_SIZE);
print('Full city batch schedule',eligibleCities.map(function(c,i){return {batch:Math.floor(i/OPTIONS.CITY_BATCH_SIZE)+1,city:c.name};}));
print('Current batch '+OPTIONS.CITY_BATCH+' of '+totalBatches);
print('Selected winter-start codes (2016 = Jan-Apr 2017 only)',years);
print('Selected annual reference and VIIRS years',annualYears);
if(!(OPTIONS.HALF_WIDTH_M>0)) throw Error('HALF_WIDTH_M must be positive.');
var NATIVE_GRID_CACHE={};
function cityCRS(c){return 'EPSG:'+String(32600+Math.floor((c.lon+180)/6)+1);}
function cityROI(c) {
  var proj = ee.Projection(cityCRS(c));
  var point = ee.Geometry.Point([c.lon, c.lat])
    .transform(proj, ee.ErrorMargin(1, 'meters'));
  var xy = ee.List(point.coordinates());
  var x = ee.Number(xy.get(0));
  var y = ee.Number(xy.get(1));
  var h = ee.Number(OPTIONS.HALF_WIDTH_M);
  // Construct a square directly in UTM, avoiding projected buffer errors.
  return ee.Geometry.Rectangle(
    ee.List([x.subtract(h), y.subtract(h), x.add(h), y.add(h)]),
    proj, false
  );
}
// Count proposed exports before creating any tasks. Static includes 9 rasters + ROI.
var nMonths=0;
years.forEach(function(y){(y===2016?[1,2,3,4]:y===2025?[10,11,12]:[10,11,12,1,2,3,4]).forEach(function(m){if(!OPTIONS.MONTH_FILTER.length || OPTIONS.MONTH_FILTER.indexOf(m)!==-1) nMonths++;});});
var perMonth=Number(OPTIONS.INCLUDE_S2)+Number(OPTIONS.INCLUDE_LANDSAT)+2*Number(OPTIONS.INCLUDE_MODIS_SNOW)+2*Number(OPTIONS.INCLUDE_MODIS_LST)+2*Number(OPTIONS.INCLUDE_MODIS_8DAY)+Number(OPTIONS.INCLUDE_ERA5_HOURLY)+Number(OPTIONS.INCLUDE_ERA5_DAILY);
var taskCount=1;
cities.forEach(function(c){
  taskCount+=OPTIONS.INVENTORY_ONLY?years.length:nMonths*perMonth+Number(OPTIONS.EXPORT_INVENTORY)*years.length+annualYears.length*(Number(OPTIONS.INCLUDE_SUMMER)+Number(OPTIONS.INCLUDE_VIIRS))+(OPTIONS.INCLUDE_STATIC?10+Number(Boolean(OPTIONS.ROOF_ASSETS[c.name]||OPTIONS.ROOF_ASSET)):0);
});
print('Selected cities',cities.map(function(c){return c.name;}));
print('Estimated number of export tasks',taskCount);
if(taskCount>OPTIONS.MAX_TASKS_PER_RUN) throw Error('Too many tasks ('+taskCount+'). Reduce city/year batch or adjust MAX_TASKS_PER_RUN deliberately.');
// Use a common geographic CRS for display and GeoJSON, with explicit tolerance.
// Individual raster export ROIs and UTM grids remain unchanged.
function geographicROI(roi) {
  return roi.transform(ee.Projection('EPSG:4326'), ee.ErrorMargin(1, 'meters'));
}
var cityFeatures=ee.FeatureCollection(cities.map(function(c){
  return ee.Feature(geographicROI(cityROI(c)), {site:c.name,province:c.province,
    center_lon:c.lon,center_lat:c.lat,utm_crs:cityCRS(c),half_width_m:OPTIONS.HALF_WIDTH_M});
}));
// Center using client-side coordinates, not a server-side collection geometry.
var lonValues=cities.map(function(c){return c.lon;});
var latValues=cities.map(function(c){return c.lat;});
var centerLon=(Math.min.apply(null,lonValues)+Math.max.apply(null,lonValues))/2;
var centerLat=(Math.min.apply(null,latValues)+Math.max.apply(null,latValues))/2;
Map.setCenter(centerLon,centerLat,cities.length===1?10:5);
Map.addLayer(cityFeatures.style({color:'e63946',fillColor:'00000000',width:2}),{},'Selected urban windows');
Export.table.toDrive({collection:cityFeatures,description:'NE_city_windows_manifest_batch_'+OPTIONS.CITY_BATCH,folder:OPTIONS.DRIVE_PREFIX+'_Manifest',fileNamePrefix:'NE_city_windows_manifest_batch_'+OPTIONS.CITY_BATCH,fileFormat:'GeoJSON'});

function runCity(city){
  // Local closure: each export task binds this city's independent configuration.
  var CFG={};
  Object.keys(OPTIONS).forEach(function(k){CFG[k]=OPTIONS[k];});
  CFG.SITE=city.name;
  CFG.ROI=cityROI(city);
  CFG.UTM_CRS=cityCRS(city);
  CFG.DRIVE_FOLDER=OPTIONS.DRIVE_PREFIX+'_'+city.name;
  CFG.ROOF_ASSET=OPTIONS.ROOF_ASSETS[city.name]||OPTIONS.ROOF_ASSET;
  var roi=CFG.ROI;
  var climateRoi=geographicROI(roi).buffer(15000, ee.ErrorMargin(10, 'meters'));
  if(OPTIONS.INVENTORY_ONLY){
    CFG.INCLUDE_STATIC=false; CFG.INCLUDE_SUMMER=false; CFG.INCLUDE_VIIRS=false;
    CFG.INCLUDE_S2=false; CFG.INCLUDE_LANDSAT=false; CFG.INCLUDE_MODIS_SNOW=false;
    CFG.INCLUDE_MODIS_LST=false; CFG.INCLUDE_MODIS_8DAY=false;
    CFG.INCLUDE_ERA5_HOURLY=false; CFG.INCLUDE_ERA5_DAILY=false; CFG.EXPORT_INVENTORY=true;
  }
  // ==================== 2. COLLECTIONS AND HELPERS ====================
  var S2 = ee.ImageCollection('COPERNICUS/S2_SR_HARMONIZED').filterBounds(roi);
  var L8 = ee.ImageCollection('LANDSAT/LC08/C02/T1_L2').filterBounds(roi);
  var L9 = ee.ImageCollection('LANDSAT/LC09/C02/T1_L2').filterBounds(roi);
  var MOD10 = ee.ImageCollection('MODIS/061/MOD10A1');
  var MYD10 = ee.ImageCollection('MODIS/061/MYD10A1');
  var MOD11 = ee.ImageCollection('MODIS/061/MOD11A1');
  var MYD11 = ee.ImageCollection('MODIS/061/MYD11A1');
  var MOD11_8 = ee.ImageCollection('MODIS/061/MOD11A2');
  var MYD11_8 = ee.ImageCollection('MODIS/061/MYD11A2');
  var VIIRS = ee.ImageCollection('NOAA/VIIRS/DNB/MONTHLY_V1/VCMSLCFG');
  var ERA = ee.ImageCollection('ECMWF/ERA5_LAND/HOURLY');
  var ERA_PROJ = ee.Image(ERA.first()).select('temperature_2m').projection();
  // Native grids for coarse data: explicit projection/transform prevents artificial downscaling.
  function nativeGrid(col, band) {
    // Cache by explicit band name: each native grid is requested only once.
    if (!NATIVE_GRID_CACHE[band]) {
      var p = ee.Image(col.first()).select(band).projection().getInfo();
      NATIVE_GRID_CACHE[band] = {crs:p.crs, transform:p.transform};
    }
    return NATIVE_GRID_CACHE[band];
  }
  var grids = {};
  if(CFG.INCLUDE_MODIS_SNOW) grids.snow = nativeGrid(MOD10,'NDSI_Snow_Cover');
  if(CFG.INCLUDE_MODIS_LST || CFG.INCLUDE_MODIS_8DAY) grids.lst = nativeGrid(MOD11,'LST_Day_1km');
  if(CFG.INCLUDE_VIIRS) grids.viirs = nativeGrid(VIIRS,'avg_rad');
  if(CFG.INCLUDE_ERA5_DAILY) grids.era = nativeGrid(ERA,'temperature_2m');
  function pad(n){return ('0'+n).slice(-2);}
  function monthDates(y,m){
    var nextY=m===12?y+1:y, nextM=m===12?1:m+1;
    return {s:y+'-'+pad(m)+'-01', e:nextY+'-'+pad(nextM)+'-01', tag:y+pad(m)};
  }
  function winterMonths(y){
    var out=y===2016?[]:[monthDates(y,10),monthDates(y,11),monthDates(y,12)];
    if(y<2025) for(var m=1;m<=4;m++) out.push(monthDates(y+1,m));
    return out;
  }
  function named(img, src){return ee.Image(img).copyProperties(src,['system:time_start']);}
  function dateTag(img){return img.set('date_key',ee.Date(img.get('system:time_start')).format('yyyyMMdd','UTC'));}
  function taskName(tag){return CFG.SITE+'_'+tag;}
  function saveRaster(img, tag, region, grid, isInt){
    // All bands must share a type. Preserve integer QC codes exactly.
    img = isInt ? img.toInt16() : img.toFloat();
    img = img.unmask(CFG.NODATA, false);
    img = isInt ? img.toInt16() : img.toFloat();
    var args={image:img, description:taskName(tag), folder:CFG.DRIVE_FOLDER,
      fileNamePrefix:taskName(tag), region:region, crs:grid.crs,
      maxPixels:1e13, fileFormat:'GeoTIFF',
      formatOptions:{cloudOptimized:true,noData:CFG.NODATA},
      fileDimensions:4096, shardSize:256};
    if(grid.transform) args.crsTransform=grid.transform; else args.scale=grid.scale;
    Export.image.toDrive(args);
  }
  function saveTable(fc,tag,selectors){
    var args={collection:fc,description:taskName(tag),folder:CFG.DRIVE_FOLDER,
      fileNamePrefix:taskName(tag),fileFormat:'CSV'};
    if(selectors) args.selectors=selectors;
    Export.table.toDrive(args);
  }
  function blank(bands){return ee.Image.constant(ee.List.repeat(0,bands.length)).rename(bands).updateMask(ee.Image(0));}
  function stackDates(col,bands,qualityBand){
    // Keep only actual observation dates; do not average snow across a month.
    col=col.map(function(im){return dateTag(im.toFloat());});
    var dates=ee.List(col.aggregate_array('date_key')).distinct().sort();
    var daily=dates.map(function(k){
      k=ee.String(k);
      var sub=col.filter(ee.Filter.eq('date_key',k)).sort('system:time_start');
      var im=qualityBand?sub.qualityMosaic(qualityBand):sub.mosaic();
      return im.select(bands).set('system:index',k);
    });
    // Empty months export a fully masked, explicitly named placeholder.
    var fallback=blank(bands).set('system:index','NO_OBSERVATIONS');
    return ee.ImageCollection.fromImages(ee.List(ee.Algorithms.If(dates.size().gt(0),daily,ee.List([fallback])))).sort('system:index').toBands();
  }
  function reflectanceNDSI(r){
    var g=r.select('green'), sw=r.select('swir1'), den=g.add(sw);
    return g.subtract(sw).divide(den).updateMask(den.gt(0.02).and(g.gte(0)).and(sw.gte(0))).rename('ndsi');
  }
  var s2Bands=['blue_x10000','green_x10000','red_x10000','nir_x10000','swir1_x10000','swir2_x10000','ndsi_x10000','SCL','valid','snow_candidate'];
  var lsBands=['blue_x10000','green_x10000','red_x10000','nir_x10000','swir1_x10000','swir2_x10000','ndsi_x10000','QA_PIXEL','valid','snow_candidate','sensor'];
  function quantReflect(r){return r.multiply(10000).round().clamp(-9998,32767).rename(s2Bands.slice(0,6));}
  function prepS2(im){
    // Average 10m visible/NIR to native SWIR grid, retaining 20m effective resolution.
    var p=im.select('B11').projection();
    var v=im.select(['B2','B3','B4','B8']).multiply(0.0001)
      .reduceResolution({reducer:ee.Reducer.mean(),maxPixels:16}).reproject(p);
    var r=v.addBands(im.select(['B11','B12']).multiply(0.0001))
      .rename(['blue','green','red','nir','swir1','swir2']);
    var scl=im.select('SCL');
    // Retain land, vegetation, water and snow classes. Shadow/cloud/unknown excluded.
    var valid=scl.eq(4).or(scl.eq(5)).or(scl.eq(6)).or(scl.eq(11));
    valid=valid.and(r.mask().reduce(ee.Reducer.min())).rename('valid');
    var ndsi=reflectanceNDSI(r).updateMask(valid);
    valid=valid.and(ndsi.mask()).rename('valid');
    var snow=ndsi.gte(CFG.NDSI_THRESHOLD).rename('snow_candidate');
    return named(quantReflect(r).addBands(ndsi.multiply(10000).round().rename('ndsi_x10000'))
      .addBands(scl).addBands(valid).addBands(snow),im);
  }
  function prepLandsat(im, sensor){
    var r=im.select(['SR_B2','SR_B3','SR_B4','SR_B5','SR_B6','SR_B7'])
      .multiply(0.0000275).add(-0.2).rename(['blue','green','red','nir','swir1','swir2']);
    var qa=im.select('QA_PIXEL');
    // Bits 0-4: fill, dilated cloud, cirrus, cloud, cloud shadow; keep snow bit 5.
    var valid=qa.bitwiseAnd(31).eq(0).and(im.select('QA_RADSAT').eq(0))
      .and(r.mask().reduce(ee.Reducer.min())).rename('valid');
    var ndsi=reflectanceNDSI(r).updateMask(valid);
    valid=valid.and(ndsi.mask()).rename('valid');
    return named(quantReflect(r).addBands(ndsi.multiply(10000).round().rename('ndsi_x10000'))
      .addBands(qa.rename('QA_PIXEL')).addBands(valid)
      .addBands(ndsi.gte(CFG.NDSI_THRESHOLD).rename('snow_candidate'))
      .addBands(ee.Image.constant(sensor).rename('sensor').updateMask(qa.mask())),im);
  }
  function getLandsat(s,e){return L8.filterDate(s,e).map(function(i){return prepLandsat(i,8);})
    .merge(L9.filterDate(s,e).map(function(i){return prepLandsat(i,9);}));}
  // NDSI_Snow_Cover is the product's 0-100 NDSI snow-cover index, not rooftop fractional snow cover.
  var snowBands=['NDSI_Snow_Cover','NDSI_Snow_Cover_Basic_QA','NDSI_Snow_Cover_Algorithm_Flags_QA','NDSI_Snow_Cover_Class','NDSI_QAfiltered','valid'];
  function prepSnow(im){
    var s=im.select('NDSI_Snow_Cover'), q=im.select('NDSI_Snow_Cover_Basic_QA');
    var valid=q.lte(1).and(s.mask()).rename('valid');
    return named(im.select(snowBands.slice(0,4)).addBands(s.updateMask(valid).rename('NDSI_QAfiltered')).addBands(valid),im);
  }
  var lstBands=['day_C','night_C','QC_Day','QC_Night','day_valid','night_valid'];
  function prepLST(im){
    var qd=im.select('QC_Day'), qn=im.select('QC_Night');
    function ok(q){return q.bitwiseAnd(3).eq(0).and(q.rightShift(2).bitwiseAnd(3).eq(0))
      .and(q.rightShift(6).bitwiseAnd(3).lte(1));}
    var d=im.select('LST_Day_1km'), n=im.select('LST_Night_1km');
    var vd=ok(qd).and(d.gt(0)).rename('day_valid'), vn=ok(qn).and(n.gt(0)).rename('night_valid');
    return named(d.multiply(0.02).subtract(273.15).updateMask(vd).rename('day_C')
      .addBands(n.multiply(0.02).subtract(273.15).updateMask(vn).rename('night_C'))
      .addBands(qd).addBands(qn).addBands(vd).addBands(vn),im);
  }

  // ==================== 3. ERA5-LAND HOURLY AND DAILY ====================
  // State variables at timestamp; flux totals over preceding hour.
  var stateSrc=['temperature_2m','dewpoint_temperature_2m','skin_temperature','snow_depth','snow_depth_water_equivalent','snow_density','snow_cover','snow_albedo','u_component_of_wind_10m','v_component_of_wind_10m','surface_pressure'];
  var stateOut=['air_C','dewpoint_C','skin_C','snow_depth_m','SWE_m','snow_density_kg_m3','snow_cover_fraction','snow_albedo','u10_m_s','v10_m_s','pressure_Pa'];
  var fluxSrc=['snowfall_hourly','snowmelt_hourly','total_precipitation_hourly','surface_solar_radiation_downwards_hourly','surface_thermal_radiation_downwards_hourly'];
  var fluxOut=['snowfall_mm','snowmelt_mm','precip_mm','SW_J_m2','LW_J_m2'];
  var hourlyBands=stateOut.concat(['wind_speed_m_s','RH_pct']).concat(fluxOut);
  function prepERA(im){
    var t=im.select('temperature_2m').subtract(273.15), td=im.select('dewpoint_temperature_2m').subtract(273.15);
    var st=t.rename('air_C').addBands(td.rename('dewpoint_C'))
      .addBands(im.select('skin_temperature').subtract(273.15).rename('skin_C'))
      .addBands(im.select(stateSrc.slice(3),stateOut.slice(3)));
    var wind=st.select('u10_m_s').pow(2).add(st.select('v10_m_s').pow(2)).sqrt().rename('wind_speed_m_s');
    // Magnus approximation over liquid water; regional RH proxy, including subzero conditions.
    var rh=td.multiply(17.625).divide(td.add(243.04)).exp()
      .divide(t.multiply(17.625).divide(t.add(243.04)).exp()).multiply(100).clamp(0,100).rename('RH_pct');
    // Keep negative increments (rare packing artifacts) for later QA, not silent clipping.
    var flux=im.select(fluxSrc.slice(0,3),fluxOut.slice(0,3)).multiply(1000)
      .addBands(im.select(fluxSrc.slice(3),fluxOut.slice(3)));
    var localHour=ee.Number.parse(ee.Date(im.get('system:time_start')).format('H',CFG.TIMEZONE));
    return named(st.addBands(wind).addBands(rh).addBands(flux),im).set('local_hour',localHour);
  }
  function localStart(s){return ee.Date.parse('yyyy-MM-dd',s,CFG.TIMEZONE);}
  function exportERA(m){
    var a=localStart(m.s), b=localStart(m.e);
    // Include next month midnight for last day's accumulated flux; duplicate boundary row
    // can be removed by (UTC_time, longitude, latitude) after concatenating CSVs.
    var col=ERA.filterDate(a,b.advance(1,'hour')).map(prepERA).sort('system:time_start');
    if(CFG.INCLUDE_ERA5_HOURLY){
      var list=col.toList(col.size());
      var fc=ee.FeatureCollection(list.map(function(x){
        var im=ee.Image(x), d=ee.Date(im.get('system:time_start'));
        var points=im.select(hourlyBands).addBands(ee.Image.pixelLonLat())
          .sample({region:climateRoi,projection:ERA_PROJ,geometries:false,dropNulls:false,tileScale:2});
        return points.map(function(f){return f.set({UTC_time:d.format('yyyy-MM-dd HH:mm','UTC'),
          local_time:d.format('yyyy-MM-dd HH:mm',CFG.TIMEZONE),time_ms:d.millis(),
          flux_interval_start_UTC:d.advance(-1,'hour').format('yyyy-MM-dd HH:mm','UTC')});});
      })).flatten();
      saveTable(fc,'ERA5_hourly_'+m.tag,['UTC_time','local_time','time_ms','flux_interval_start_UTC','longitude','latitude'].concat(hourlyBands));
    }
    if(CFG.INCLUDE_ERA5_DAILY){
      var daily=ee.List.sequence(0,b.difference(a,'day').subtract(1)).map(function(i){
        var d=a.advance(ee.Number(i),'day'), end=d.advance(1,'day');
        var states=col.filterDate(d,end);
        // Flux timestamps are interval ends, so 01:00 to next 00:00 local time.
        var flows=col.filterDate(d.advance(1,'hour'),end.advance(1,'hour'));
        var day=states.filter(ee.Filter.gte('local_hour',6)).filter(ee.Filter.lt('local_hour',18));
        var night=states.filter(ee.Filter.or(ee.Filter.lt('local_hour',6),ee.Filter.gte('local_hour',18)));
        var avg=states.select(stateOut.concat(['wind_speed_m_s','RH_pct'])).mean();
        var pdd=states.map(function(im){return im.select('air_C').max(0).divide(24).rename('PDD_C_day');}).sum();
        var out=avg.addBands(day.select('air_C').mean().rename('air_day_C'))
          .addBands(night.select('air_C').mean().rename('air_night_C'))
          .addBands(states.select('air_C').min().rename('air_min_C'))
          .addBands(states.select('air_C').max().rename('air_max_C')).addBands(pdd)
          .addBands(flows.select(fluxOut).sum()).addBands(states.select('air_C').count().rename('n_state_hours'))
          .addBands(flows.select('snowfall_mm').count().rename('n_flux_hours'));
        return out.set('system:index',d.format('yyyyMMdd',CFG.TIMEZONE));
      });
      saveRaster(ee.ImageCollection.fromImages(daily).sort('system:index').toBands(),'ERA5_daily_'+m.tag,climateRoi,grids.era,false);
    }
  }

  // ==================== 4. WINTER EXPORTS ====================
  function exportMonth(m){
    var s=m.s,e=m.e,t=m.tag;
    if(CFG.INCLUDE_S2) saveRaster(stackDates(S2.filterDate(s,e).map(prepS2),s2Bands,'valid'),'S2_20m_'+t,roi,{crs:CFG.UTM_CRS,scale:20},true);
    // Float32 for Landsat, because full QA_PIXEL bitmask can exceed signed int16.
    if(CFG.INCLUDE_LANDSAT) saveRaster(stackDates(getLandsat(s,e),lsBands,'valid'),'Landsat_30m_'+t,roi,{crs:CFG.UTM_CRS,scale:30},false);
    if(CFG.INCLUDE_MODIS_SNOW){
      saveRaster(stackDates(MOD10.filterDate(s,e).map(prepSnow),snowBands),'MOD10A1_'+t,roi,grids.snow,true);
      saveRaster(stackDates(MYD10.filterDate(s,e).map(prepSnow),snowBands),'MYD10A1_'+t,roi,grids.snow,true);
    }
    if(CFG.INCLUDE_MODIS_LST){
      saveRaster(stackDates(MOD11.filterDate(s,e).map(prepLST),lstBands),'MOD11A1_'+t,roi,grids.lst,false);
      saveRaster(stackDates(MYD11.filterDate(s,e).map(prepLST),lstBands),'MYD11A1_'+t,roi,grids.lst,false);
    }
    if(CFG.INCLUDE_MODIS_8DAY){
      saveRaster(stackDates(MOD11_8.filterDate(s,e).map(prepLST),lstBands),'MOD11A2_'+t,roi,grids.lst,false);
      saveRaster(stackDates(MYD11_8.filterDate(s,e).map(prepLST),lstBands),'MYD11A2_'+t,roi,grids.lst,false);
    }
    if(CFG.INCLUDE_ERA5_HOURLY || CFG.INCLUDE_ERA5_DAILY) exportERA(m);
  }
  function exportInventory(y){
    var a=ee.Date(y===2016?'2017-01-01':y+'-10-01'), b=ee.Date(y===2025?'2026-01-01':(y+1)+'-05-01');
    function hist(col){return ee.Dictionary(col.filterDate(a,b).map(dateTag).aggregate_histogram('date_key'));}
    var h2=hist(S2), h8=hist(L8), h9=hist(L9);
    var rows=ee.FeatureCollection(ee.List.sequence(0,b.difference(a,'day').subtract(1)).map(function(i){
      var d=a.advance(ee.Number(i),'day'),k=d.format('yyyyMMdd');
      return ee.Feature(null,{site:CFG.SITE,province:city.province,date:d.format('yyyy-MM-dd'),S2_granules:h2.get(k,0),L8_scenes:h8.get(k,0),L9_scenes:h9.get(k,0)});
    }));
    print(CFG.SITE+' winter '+y+' S2 granules (not clear dates)',S2.filterDate(a,b).size());
    saveTable(rows,'optical_inventory_'+(y===2016?'2017_JanApr':y),['site','province','date','S2_granules','L8_scenes','L9_scenes']);
  }
  function exportSummer(y){
    var col=S2.filterDate(y+'-05-01',y+'-10-01').map(prepS2);
    var names=s2Bands.slice(0,6);
    var clear=col.map(function(im){return im.select(names).updateMask(im.select('valid').eq(1)).updateMask(im.select('snow_candidate').eq(0));});
    var ref=ee.Image(ee.Algorithms.If(col.size().gt(0),clear.median().addBands(clear.select(names[0]).count().rename('n_clear')),blank(names.concat(['n_clear']))));
    saveRaster(ref,'S2_summer_reference_'+y,roi,{crs:CFG.UTM_CRS,scale:20},true);
  }
  function exportVIIRS(y){
    var col=VIIRS.filterDate(y+'-01-01',(y+1)+'-01-01').map(function(im){
      var q=im.select('cf_cvg');
      return named(im.select('avg_rad').updateMask(q.gt(0)).addBands(q),im);
    });
    // Not the NASA Black Marble snow-free product. Use May-Sep for activity baseline.
    saveRaster(stackDates(col,['avg_rad','cf_cvg']),'VIIRS_monthly_'+y,roi,grids.viirs,false);
  }

  // ==================== 5. STATIC URBAN DATA ====================
  if(CFG.INCLUDE_STATIC){
    var gh10=ee.Image('JRC/GHSL/P2023A/GHS_BUILT_S_10m/2018');
    saveRaster(gh10,'GHSL_built_surface_10m_2018',roi,{crs:CFG.UTM_CRS,scale:10},false);
    var gh=ee.ImageCollection('JRC/GHSL/P2023A/GHS_BUILT_S');
    [2015,2020,2025].forEach(function(y){
      var im=ee.Image(gh.filterDate(y+'-01-01',(y+1)+'-01-01').first());
      saveRaster(im,'GHSL_built_surface_100m_'+y,roi,{crs:CFG.UTM_CRS,scale:100},false);
    });
    saveRaster(ee.Image('JRC/GHSL/P2023A/GHS_BUILT_H/2018'),'GHSL_height_2018',roi,{crs:CFG.UTM_CRS,scale:100},false);
    saveRaster(ee.Image('JRC/GHSL/P2023A/GHS_BUILT_C/2018'),'GHSL_characteristics_2018',roi,{crs:CFG.UTM_CRS,scale:10},true);
    saveRaster(ee.ImageCollection('ESA/WorldCover/v100').first().select('Map'),'WorldCover_2020',roi,{crs:CFG.UTM_CRS,scale:10},true);
    saveRaster(ee.ImageCollection('ESA/WorldCover/v200').first().select('Map'),'WorldCover_2021',roi,{crs:CFG.UTM_CRS,scale:10},true);
    saveRaster(ee.ImageCollection('COPERNICUS/DEM/GLO30_2024_1').filterBounds(roi).select('DEM').mosaic(),'Copernicus_DSM_30m',roi,{crs:CFG.UTM_CRS,scale:30},false);
    Export.table.toDrive({collection:ee.FeatureCollection([ee.Feature(geographicROI(roi),{site:CFG.SITE,province:city.province,center_lon:city.lon,center_lat:city.lat,utm_crs:CFG.UTM_CRS,half_width_m:OPTIONS.HALF_WIDTH_M})]),description:taskName('ROI'),folder:CFG.DRIVE_FOLDER,fileNamePrefix:taskName('ROI'),fileFormat:'GeoJSON'});
    if(CFG.ROOF_ASSET){
      var roofs=ee.FeatureCollection(CFG.ROOF_ASSET).filterBounds(roi);
      Export.table.toDrive({collection:roofs,description:taskName('roof_footprints'),folder:CFG.DRIVE_FOLDER,fileNamePrefix:taskName('roof_footprints'),fileFormat:'GeoJSON'});
      Map.addLayer(roofs.style({color:'yellow',fillColor:'00000000'}),{},'Uploaded footprints');
    }
  }

  // ==================== 6. EXECUTE SELECTED BATCH ====================
  years.forEach(function(y){
    winterMonths(y).filter(function(m){return CFG.MONTH_FILTER.length===0 || CFG.MONTH_FILTER.indexOf(Number(m.s.slice(5,7)))!==-1;}).forEach(exportMonth);
    if(CFG.EXPORT_INVENTORY) exportInventory(y);
  });
  annualYears.forEach(function(y){
    if(CFG.INCLUDE_SUMMER) exportSummer(y);
    if(CFG.INCLUDE_VIIRS) exportVIIRS(y);
  });
  print('GeoTIFF band names use YYYYMMDD_variable; NO_OBSERVATIONS means no scenes. NODATA = -9999.');
  print('Optical reflectance and NDSI: divide x10000 bands by 10000. Candidate snow is not validated.');
  print('Daily meteorology: local UTC+8, day=06-18 fixed local clock, night=remaining hours.');
}

cities.forEach(runCity);
print("Tasks created for selected city batch. Open Tasks and start exports; check Drive space and pending-task quota.");
print(OPTIONS.CITY_BATCH<totalBatches?'Next: set CITY_BATCH to '+(OPTIONS.CITY_BATCH+1)+' and rerun when quota allows.':'Final city batch selected. Confirm all tasks finish successfully.');
