# Data

Real (non-synthetic) data: Open-Meteo rain and river discharge and Sentinel-1 satellite water-area scenes for Sunamganj, plus division-level files. The bundled app model still trains on synthetic data, and the high river-flow experiment uses its own merged file in `experiments/`. These files are not used by the app or the experiment yet.

## `sunamganj/`

| File | Content | Period | Rows |
|---|---|---|---|
| `open-meteo_rain_25.06N_91.36E_2000-2025.csv` | Daily precipitation sum (mm), Open-Meteo Historical Weather API | 2000-2025 | 9497 |
| `open-meteo_river_discharge_25.08N_91.38E_2000-2025.csv` | Daily modelled river discharge (m3/s), Open-Meteo Flood API | 2000-2025 | 9497 |
| `sunamganj_rain_2015-2018.csv` | Daily precipitation sum (mm), same API, 4-year extract | 2015-2018 | 1461 |
| `sunamganj_river_discharge_2015-2018.csv` | Daily modelled river discharge (m3/s), same API, 4-year extract | 2015-2018 | 1461 |
| `sunamganj_s1_water_2015-2018.csv` | Sentinel-1 water/land area per scene (`orbit`, `pass`, `coverage_percent`, `land_km2`, `water_km2`) | 2015-2018 | 322 |

Notes:
- Open-Meteo files keep their original header: a line of column names and a line of location values (latitude, longitude, elevation, timezone), a blank line, then the daily data with its own column header. Rain is in Asia/Dhaka time (GMT+6); river discharge is in GMT.
- Rain and discharge come from Open-Meteo's reanalysis and river models, not from gauge stations. The rain and discharge files are at slightly different grid points (25.06N 91.36E and 25.08N 91.38E).
- The Sentinel-1 water areas are satellite observations. `water_km2` includes permanent water such as rivers and haors, so it is not by itself a flood-extent label.
- The Sentinel-1 file is kept in the order supplied (not sorted by date). Scenes come from several orbits (41, 77, 114, 150) with different coverage of the area, so compare `water_km2` together with `coverage_percent`.

## `bd_division_points.csv`

Latitude/longitude of the 8 division reference points (Dhaka, Chattogram, Rajshahi, Khulna, Barishal, Sylhet, Rangpur, Mymensingh).

## How the data was collected

For FloodSense BD we collected geospatial and environmental data from international sources:

- NASA GPM IMERG for rainfall
- ESA Sentinel-1 for radar observations
- NASA SMAP for soil moisture
- USGS SRTM for elevation
- JRC Global Surface Water for historical surface water
- ESA WorldCover for land cover
- Global Flood Database for historical flood events

Instead of downloading satellite images one by one, we used Google Earth Engine and its public Data Catalog. We filtered the datasets to Bangladesh's boundary, with 2015-2025 as the study period, then ran separate export tasks that saved data and metadata as GeoTIFF and CSV files to Google Drive for further analysis.

What this repository holds:
- The GeoTIFF exports are not included.
- The Sentinel-1 and SMAP rows in the annual summary have no values, so these two are not usable from this file yet.
- Not every source covers 2015-2025: SRTM is a static map from around 2000, JRC covers 1984-2021, WorldCover is for 2021 and the Global Flood Database ends in 2018.

## Division-level files

The annual summary, boundaries, NDVI, dataset manifest and flood event files were obtained from Google Earth Engine. `dataset_manifest.csv` lists the product IDs for the annual datasets and other layers.

| File | Content | Period | Rows |
|---|---|---|---|
| `annual_division_summary_2015_2025.csv` | One row per division, dataset and year. Only `GPM_Rainfall` has values in `mean`; the `Sentinel1` and `SMAP` rows are empty | 2015-2025 | 231 |
| `bd_division_boundaries.geojson` | Boundaries of the 7 divisions used in the annual summary (no separate Mymensingh). Join on `ADM1_CODE` | Static | 7 features |
| `bd_ndvi_clean.csv` | NDVI at the 8 division reference points, dated by month. Many months are missing, especially June-August | 2000-2023 | 1383 |
| `dataset_manifest.csv` | Source products and their limitations | | 7 |
| `gfd_event_metadata.csv` | Global Flood Database event records, including events centred outside Bangladesh | | 17 |

Notes:
- The annual summary and the boundaries use older spellings (`Barisal`, `Chittagong`); the NDVI file and `bd_division_points.csv` use `Barishal` and `Chattogram`.
- The boundaries come from the `.geo` column of the annual summary export. Their fields match FAO GAUL, which limits use to non-commercial purposes, so the repository's MIT license should not be assumed to cover them. Check the source terms before reuse.
- The NDVI source product ID and processing steps are not recorded.
- The annual summary and NDVI files have not been checked against their original sources.

## Attribution

Weather and river discharge data by [Open-Meteo.com](https://open-meteo.com/), licensed under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Upstream sources include GloFAS (Copernicus Emergency Management Service) and Copernicus Climate Change Service reanalysis; their own terms also apply. See https://open-meteo.com/en/licence
