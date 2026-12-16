# Spatial and thermal signatures of snow persistence in cold-region cities

Research code accompanying manuscript workflow. This repository provides data acquisition, spatial snow phenology, matched surface/rooftop comparisons, building geometry mapping, thermal scenario modelling and manuscript figure generation. The original bulk data are intentionally **not included**. They are publicly obtainable from the sources described below, subject to provider access conditions and terms.

## 1. Study domain and design

Twelve 24 × 24 km projected urban windows in Northeast China; these are sampling windows, not municipal boundaries. Climate forcing is sampled over each window with an additional 15 km buffer. The original archive covers calendar 2017–2025; V2 processes eight complete winters (2017/18–2024/25), and the main V4, V6, V7 and V8 experiments use six winters (2019/20–2024/25). `2024` means October 2024–April 2025, not calendar 2024. The primary snow indicator is observation-bracketed disappearance, not physical melt rate. Primary rooftop results concern resolvable large roofs, not the entire building stock.

## 2. Data availability and downloads

**Read [docs/DATA_AVAILABILITY.md](docs/DATA_AVAILABILITY.md) before downloading.** It contains the exact product IDs, periods, resolutions, filenames, bands, preprocessing steps, provider links and citations. No private Drive links or credentials are required by the code.

| Data | Source | Required for |
|---|---|---|
| Sentinel-2 L2A Harmonized surface reflectance (including summer references) | [GEE](https://developers.google.com/earth-engine/datasets/catalog/COPERNICUS_S2_SR_HARMONIZED) | Primary surface and rooftop snow maps |
| Landsat 8/9 Collection 2 Tier 1 L2 | [L8](https://developers.google.com/earth-engine/datasets/catalog/LANDSAT_LC08_C02_T1_L2), [L9](https://developers.google.com/earth-engine/datasets/catalog/LANDSAT_LC09_C02_T1_L2) | Cross-sensor comparisons |
| MODIS C6.1 Terra/Aqua snow | [MOD10A1](https://developers.google.com/earth-engine/datasets/catalog/MODIS_061_MOD10A1), [MYD10A1](https://developers.google.com/earth-engine/datasets/catalog/MODIS_061_MYD10A1) | Regional snow index |
| MODIS C6.1 Terra/Aqua LST | [MOD11A1](https://developers.google.com/earth-engine/datasets/catalog/MODIS_061_MOD11A1), [MYD11A1](https://developers.google.com/earth-engine/datasets/catalog/MODIS_061_MYD11A1) | Native-grid day/night thermal context |
| ERA5-Land Hourly, aggregated to local daily records by supplied script | [GEE](https://developers.google.com/earth-engine/datasets/catalog/ECMWF_ERA5_LAND_HOURLY) | Atmospheric forcing, snow, temperature and V7 thermal scenarios |
| GHSL P2023A built surface, height and characteristics | [JRC GHSL](https://ghsl.jrc.ec.europa.eu/), exact catalog IDs in data guide | Urban morphology and spatial gradients |
| VIIRS VCMSLCFG monthly radiance | [GEE](https://developers.google.com/earth-engine/datasets/catalog/NOAA_VIIRS_DNB_MONTHLY_V1_VCMSLCFG) | Nighttime activity proxy |
| ESA WorldCover 2020/2021 | [2020](https://developers.google.com/earth-engine/datasets/catalog/ESA_WorldCover_v100), [2021](https://developers.google.com/earth-engine/datasets/catalog/ESA_WorldCover_v200) | Land-cover classes and mask |
| Copernicus DSM GLO-30 2024_1 | [GEE](https://developers.google.com/earth-engine/datasets/catalog/COPERNICUS_DEM_GLO30_2024_1) | Surface elevation |
| CMAB provincial building shapefiles | [Mendeley Data V5](https://doi.org/10.17632/b4t2wxhn2y.5) | Building geometry, morphology and function (verify original release) |
| Chinese Thermal Comfort Dataset, Classes I, II and III | [OSF](https://doi.org/10.17605/OSF.IO/D465N) | V7 empirical indoor thermal reference |

Use the two GEE presets separately: `acquisition/GEE_V4_optical_context.js` (all non-ERA5 products) and `acquisition/GEE_V4_ERA5_daily.js` (daily climate TIFFs). Both retain the original export processing and differ from the archived script only in export switches. Export city/year batches via the Earth Engine Tasks panel. Optional ERA5 hourly CSVs are unnecessary for the final daily analysis. Original monthly TIFFs must retain date-labelled bands and spatial metadata. See detailed instructions in the data guide.

## 3. Repository layout

```text
README.md
run_pipeline.py                       # portable CLI wrapper
environment.yml                       # shared conda environment specification
 acquisition/
   GEE_V4_original.js                  # archived, unchanged export script
   GEE_V4_optical_context.js            # separate export preset
   GEE_V4_ERA5_daily.js                 # separate native-grid climate preset
   clip_cmab.py                        # portable adaptation of original clip
 analysis/
   v2/                                # original corrected raster and roof pipeline
  docs/
   DATA_AVAILABILITY.md
   REPRODUCIBILITY.md
```

Keep version folders separate: modules named `common.py`, `roofs.py`, and `phenology.py` differ between versions. Do not mix them or flatten all Python files into one directory. The V2–V7 analytical Python files are preserved from their respective original archives; portable orchestration, clip CLI, GEE presets, and figure-path adaptation are repository additions. Old version instructions are retained as methodological records (their Windows paths are examples). V3 is optional for the final V2/V4/V6/V7/V8 manuscript; V4 is a required input to V7.


## 5. Install and test

Python 3.11 is recommended. Use a single compatible conda-forge environment for GDAL, PROJ and the Python geospatial libraries. The environment file specifies compatible version ranges rather than claiming to be the original exact environment lock.

```bash
conda env create -f environment.yml
conda activate naturecity
python run_pipeline.py test --root /data/naturecity
```

Use `--root "G:\Nature_City"` instead on Windows. The launcher disables PROJ network access for child processes and sets a noninteractive Matplotlib backend. The tests use synthetic datasets and analytical physical checks; they do not establish remote-sensing accuracy. `--dry-run` prints the exact command without processing anything. The full archive is large, so first test a single city/winter in a separate external work directory if existing results must be preserved. Allow substantial free disk space for original GeoTIFFs, temporary data and outputs; requirements depend on imagery availability and compression.

## 8. Citation, licensing and release status

Manuscript: *Urban gradients in surface and rooftop snow disappearance across Northeast China*. Author names, year of publication, DOI and final code release identifier must be supplied by the authors at publication; no DOI or accession is assigned by this preparation. Cite the third-party products and data papers listed in the data guide. In particular:

- Zhang, Zhao & Long (2025), CMAB: https://doi.org/10.1038/s41597-025-04730-5; linked V5 data release https://doi.org/10.17632/b4t2wxhn2y.5.
- Yang et al. (2023), Chinese thermal comfort dataset: https://doi.org/10.1038/s41597-023-02568-3; https://doi.org/10.17605/OSF.IO/D465N.

The authors must select an appropriate code license and confirm rights before making the repository public. No open-source license has been assigned without authorization. The data sources retain their respective terms. See [docs/RELEASE_CHECKLIST.md](docs/RELEASE_CHECKLIST.md). This is a repository-preparation snapshot, not an already published or archived release.
