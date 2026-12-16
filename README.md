# Snow persistence

Research code accompanying the manuscript workflow. This repository provides data acquisition, spatial snow phenology, matched surface/rooftop comparisons, building geometry mapping, thermal scenario modeling, and manuscript figure generation. The original bulk data are intentionally **not included**. They are publicly obtainable from the sources described below, subject to provider access conditions and terms.

## 1. Study domain and design

Twelve 24 × 24 km projected urban windows in Northeast China; these are sampling windows, not municipal boundaries. Climate forcing is sampled over each window with an additional 15 km buffer. 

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

## 3. Install and test

Python 3.11 is recommended. Use a single compatible conda-forge environment for GDAL, PROJ and the Python geospatial libraries. The environment file specifies compatible version ranges rather than claiming to be the original exact environment lock.

```bash
conda env create -f environment.yml
conda activate naturecity
python run_pipeline.py test --root /data/naturecity
```

Use `--root "G:\Nature_City"` instead on Windows. The launcher disables PROJ network access for child processes and sets a noninteractive Matplotlib backend. The tests use synthetic datasets and analytical physical checks; they do not establish remote-sensing accuracy. `--dry-run` prints the exact command without processing anything. The full archive is large, so first test a single city/winter in a separate external work directory if existing results must be preserved. Allow substantial free disk space for original GeoTIFFs, temporary data and outputs; requirements depend on imagery availability and compression.

## 4. Citation, licensing and release status

Manuscript: *Urban gradients in surface and rooftop snow disappearance across Northeast China*. Author names, year of publication, DOI and final code release identifier must be supplied by the authors at publication; no DOI or accession is assigned by this preparation. Cite the third-party products and data papers listed in the data guide. In particular:

- Zhang, Zhao & Long (2025), CMAB: https://doi.org/10.1038/s41597-025-04730-5; linked V5 data release https://doi.org/10.17632/b4t2wxhn2y.5.
- Yang et al. (2023), Chinese thermal comfort dataset: https://doi.org/10.1038/s41597-023-02568-3; https://doi.org/10.17605/OSF.IO/D465N.

