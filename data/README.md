# Data

Real input files for Sunamganj (and the division reference points). The bundled app model still trains on synthetic data; these files are not used by the app yet.

## `sunamganj/`

| File | Content | Period | Rows |
|---|---|---|---|
| `open-meteo_rain_25.06N_91.36E_2000-2025.csv` | Daily precipitation sum (mm), Open-Meteo Historical Weather API | 2000-2025 | 9497 |
| `open-meteo_river_discharge_25.08N_91.38E_2000-2025.csv` | Daily modelled river discharge (m3/s), Open-Meteo Flood API | 2000-2025 | 9497 |
| `sunamganj_rain_2015-2018.csv` | Daily precipitation sum (mm), same API, 4-year extract | 2015-2018 | 1461 |
| `sunamganj_river_discharge_2015-2018.csv` | Daily modelled river discharge (m3/s), same API, 4-year extract | 2015-2018 | 1461 |
| `sunamganj_s1_water_2015-2018.csv` | Sentinel-1 water/land area per scene (`orbit`, `pass`, `coverage_percent`, `land_km2`, `water_km2`) | 2015-2018 | 322 |

Notes:
- Open-Meteo files keep their original 3-line metadata header (location, elevation, timezone), then a blank line, then the data. Rain is in Asia/Dhaka time (GMT+6); river discharge is in GMT.
- Discharge is modelled, not gauge-measured.
- The Sentinel-1 file is kept in the order supplied (not sorted by date). Scenes come from several orbits (41, 77, 114, 150) with different coverage of the area, so compare `water_km2` together with `coverage_percent`.

## `bd_division_points.csv`

Latitude/longitude of the 8 division reference points (Dhaka, Chattogram, Rajshahi, Khulna, Barishal, Sylhet, Rangpur, Mymensingh).

## Attribution

Weather and river discharge data by [Open-Meteo.com](https://open-meteo.com/), licensed under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Upstream sources include GloFAS (Copernicus Emergency Management Service) and Copernicus Climate Change Service reanalysis; their own terms also apply. See https://open-meteo.com/en/licence
