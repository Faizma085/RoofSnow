# External data acquisition and input specification

The repository intentionally contains no bulk original raster, building-vector or individual thermal-survey records. Obtain original products from their providers under the applicable terms. The GEE scripts reproduce the study's processed monthly exports; a generic download of monthly means is not an equivalent substitute. Keep a local copy of each original export, asset/version, acquisition date, export task settings and SHA-256 checksum. Catalogs may change retrospectively. Exact equivalence to the original archive cannot be guaranteed without the original export checksums and CMAB release metadata.

## Required data products

The study uses twelve projected 24 × 24 km windows; the climate data additionally cover a 15 km buffer. All winter months are October–April. The original acquisition archive spans calendar 2017–2025 (63 winter-month files per monthly product and city; includes partial edge seasons).

| Product / exact Earth Engine ID | Period and grid | Export basename (prefix with `<City>_`) | Role |
|---|---|---|---|
| [Sentinel-2 SR Harmonized](https://developers.google.com/earth-engine/datasets/catalog/COPERNICUS_S2_SR_HARMONIZED), `COPERNICUS/S2_SR_HARMONIZED` | Winter dates 2017–2025; 20 m UTM export (SWIR native 20 m) | `S2_20m_YYYYMM.tif` | Primary surface and rooftop snow |
| [Landsat 8](https://developers.google.com/earth-engine/datasets/catalog/LANDSAT_LC08_C02_T1_L2) / [Landsat 9](https://developers.google.com/earth-engine/datasets/catalog/LANDSAT_LC09_C02_T1_L2), `LANDSAT/LC08/C02/T1_L2`, `LANDSAT/LC09/C02/T1_L2` | Winter dates 2017–2025; 30 m UTM; L9 only when available | `Landsat_30m_YYYYMM.tif` | Separate optical consistency comparison |
| [Terra MOD10A1](https://developers.google.com/earth-engine/datasets/catalog/MODIS_061_MOD10A1) and [Aqua MYD10A1](https://developers.google.com/earth-engine/datasets/catalog/MODIS_061_MYD10A1), `MODIS/061/MOD10A1`, `MODIS/061/MYD10A1` | Daily, winter 2017–2025; nominal 500 m native grid | `MOD10A1_YYYYMM.tif`, `MYD10A1_YYYYMM.tif` | Regional snow index and QA |
| [Terra MOD11A1](https://developers.google.com/earth-engine/datasets/catalog/MODIS_061_MOD11A1) and [Aqua MYD11A1](https://developers.google.com/earth-engine/datasets/catalog/MODIS_061_MYD11A1), `MODIS/061/MOD11A1`, `MODIS/061/MYD11A1` | Daily, winter 2017–2025; nominal 1 km native grid | `MOD11A1_YYYYMM.tif`, `MYD11A1_YYYYMM.tif` | Day/night LST and paired thermal context |
| [ERA5-Land Hourly](https://developers.google.com/earth-engine/datasets/catalog/ECMWF_ERA5_LAND_HOURLY), `ECMWF/ERA5_LAND/HOURLY` | Winter 2017–2025; native 0.1° grid (~11 km nominal); daily aggregation in Asia/Shanghai | `ERA5_daily_YYYYMM.tif` | Regional air temperature, snowfall, melt, SWE, radiation, wind, humidity; V7 forcing |
| Same Sentinel-2 SR product | May–September, annually 2017–2025; 20 m | `S2_summer_reference_YYYY.tif` | Clear snow-free spectral reference and RGB context |
| [VIIRS VCMSLCFG](https://developers.google.com/earth-engine/datasets/catalog/NOAA_VIIRS_DNB_MONTHLY_V1_VCMSLCFG), `NOAA/VIIRS/DNB/MONTHLY_V1/VCMSLCFG` | Jan–Dec annually 2017–2025; native nominal ~464 m | `VIIRS_monthly_YYYY.tif` | May–Sep activity proxy, not heating energy |
| [GHSL GHS-BUILT-S 10 m](https://developers.google.com/earth-engine/datasets/catalog/JRC_GHSL_P2023A_GHS_BUILT_S_10m), `JRC/GHSL/P2023A/GHS_BUILT_S_10m/2018` | 2018; 10 m export | `GHSL_built_surface_10m_2018.tif` | Static fine-scale built context |
| [GHSL GHS-BUILT-S](https://developers.google.com/earth-engine/datasets/catalog/JRC_GHSL_P2023A_GHS_BUILT_S), `JRC/GHSL/P2023A/GHS_BUILT_S` | 2015, 2020, 2025; 100 m export; fixed 2020 strata in primary V6 | `GHSL_built_surface_100m_YYYY.tif` | Built surface and density |
| [GHSL GHS-BUILT-H](https://developers.google.com/earth-engine/datasets/catalog/JRC_GHSL_P2023A_GHS_BUILT_H), `JRC/GHSL/P2023A/GHS_BUILT_H/2018` | 2018; 100 m export | `GHSL_height_2018.tif` | Neighbourhood building height |
| [GHSL GHS-BUILT-C](https://developers.google.com/earth-engine/datasets/catalog/JRC_GHSL_P2023A_GHS_BUILT_C), `JRC/GHSL/P2023A/GHS_BUILT_C/2018` | 2018; 10 m export | `GHSL_characteristics_2018.tif` | Built environment context |
| [WorldCover 2020](https://developers.google.com/earth-engine/datasets/catalog/ESA_WorldCover_v100) and [2021](https://developers.google.com/earth-engine/datasets/catalog/ESA_WorldCover_v200), `ESA/WorldCover/v100`, `ESA/WorldCover/v200` | 10 m; fixed 2021 primary land mask | `WorldCover_2020.tif`, `WorldCover_2021.tif` | Land classes and water mask |
| [Copernicus DEM GLO-30 2024_1](https://developers.google.com/earth-engine/datasets/catalog/COPERNICUS_DEM_GLO30_2024_1), `COPERNICUS/DEM/GLO30_2024_1` | 30 m DSM | `Copernicus_DSM_30m.tif` | Elevation covariate (surface elevation) |
| [CMAB](https://doi.org/10.17632/b4t2wxhn2y.5) | Original provincial shapefiles for Heilongjiang, Jilin, Liaoning; release used must match original study | Local `CMAB/<province files>`, clip to `CMAB_City_24km/<City>/CMAB_<City>.gpkg` | Rooftop geometry and attributes |
| [Chinese Thermal Comfort Dataset](https://doi.org/10.17605/OSF.IO/D465N) | All 3 original survey CSVs; winter heating observations selected by V7 | `ThermalComfort/Chinese Thermal Comfort Dataset Class I.csv`, similarly II and III | Empirical indoor reference, Harbin and Dalian |
| GEE generated metadata | All selected calendar years / winter start dates | `optical_inventory_YYYY.csv`, `optical_inventory_2017_JanApr.csv`, `ROI.geojson` and city manifest | Acquisition availability, projected study geometry |

Optional: hourly ERA5 CSVs (`ERA5_hourly_YYYYMM.csv`) are not needed for the final daily analysis. Original exports included them; if downloading, use GEE script with daily/hourly switches as desired. Remove identical duplicate CSVs; duplicate boundary hour can occur due to flux interval handling. Optional MOD11A2/MYD11A2 (8-day composite) exports were disabled by default. CBRA, Cloud Score+, HLS, Sentinel-1, field surveys, UAV, insulation and heat-flux measurements are not required inputs to reproduce the present study, and were not used as independent validation.

### Exported band contract

- Optical: blue, green, red, NIR, SWIR1, SWIR2 reflectance × 10000, NDSI × 10000 (`ndsi_x10000`), SCL or QA_PIXEL, `valid`, `snow_candidate`; Landsat also `sensor`. NoData = -9999; do not treat as snow-free. S2 10 m visible/NIR averaged to 20 m SWIR grid. NDSI = (green − SWIR1)/(green + SWIR1).
- MODIS snow: `NDSI_Snow_Cover`, `NDSI_Snow_Cover_Basic_QA`, `NDSI_Snow_Cover_Algorithm_Flags_QA`, `NDSI_Snow_Cover_Class`, `NDSI_QAfiltered`, `valid`. The product index is not subpixel rooftop fractional cover.
- MODIS LST: `day_C`, `night_C`, `QC_Day`, `QC_Night`, `day_valid`, `night_valid`.
- Daily ERA5: `air_C`, `dewpoint_C`, `skin_C`, `snow_depth_m`, `SWE_m`, `snow_density_kg_m3`, `snow_cover_fraction`, `snow_albedo`, `u10_m_s`, `v10_m_s`, `pressure_Pa`, `wind_speed_m_s`, `RH_pct`, `air_day_C`, `air_night_C`, `air_min_C`, `air_max_C`, `PDD_C_day`, `snowfall_mm`, `snowmelt_mm`, `precip_mm`, `SW_J_m2`, `LW_J_m2`, `n_state_hours`, `n_flux_hours`. Temperatures in °C, precipitation/snow fluxes in mm water equivalent per day, radiation J m−2 per day. Inspect unit/QA flags; exported snow-cover variable is not used as a trusted fraction in the pilot. State dates 00:00–24:00 local; flux timestamp refers to preceding hour. Day 06–18 h, night remaining hours.
- Summer reference: optical reflectance bands and `n_clear`; VIIRS `avg_rad`, `cf_cvg`. Use original GEE code as authoritative band schema.

## CMAB and indoor survey files

Download the provincial CMAB shapefiles (all associated `.shp`, `.shx`, `.dbf`, `.prj` and `.cpg` where available). Do not combine other national releases or substitute another rooftop dataset when reproducing. 
## Source citations and terms

- Zhang, Y., Zhao, H. & Long, Y. CMAB: A Multi-Attribute Building Dataset of China. *Scientific Data* (2025). https://doi.org/10.1038/s41597-025-04730-5. Dataset V5: https://doi.org/10.17632/b4t2wxhn2y.5.
- Yang, L. et al. The Chinese thermal comfort dataset. *Scientific Data* **10**, 662 (2023). https://doi.org/10.1038/s41597-023-02568-3. Data: https://doi.org/10.17605/OSF.IO/D465N.
- ERA5-Land product documentation: https://developers.google.com/earth-engine/datasets/catalog/ECMWF_ERA5_LAND_HOURLY. Cite the applicable Copernicus/ECMWF product and access date as requested by the provider.
- For all Earth observation products, follow the citation and attribution terms on the exact linked product catalog pages above. See also https://developers.google.com/earth-engine/datasets/catalog.
Third-party data and any derived data remain subject to provider terms. Code release does not confer redistribution rights or licenses on external data. 

The CMAB paper also identifies an official Figshare code/data deposition: https://doi.org/10.6084/m9.figshare.27992417.v2.
