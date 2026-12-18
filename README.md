# Anomaly

An Ecoscope workflow that shows how far a satellite measurement departs from what is normal for your area. You pick an Earth Engine collection and band (albedo, NDVI or land surface temperature), a reference period that defines "normal", and an analysis period. For each region you get a chart, a map and data files.

Status: in QA. The calculation lives in `tasks/anomaly_tasks` for now and will move to the Ecoscope task library after approval.

## What you get

For every region of interest:

- **Cumulative anomaly chart.** The difference from the reference is worked out for each image in the analysis period and added up through time. A rising line means conditions were above the reference. A falling line means below. The subtitle states the reference period, the analysis period and the reference value used.
- **Anomaly map.** The same sum for every pixel, in red (below the reference) to green (above it), centred on zero, with a legend.
- **Files** (Files tab, and the results folder):
  - the time series as CSV and/or Parquet: `value`, `reference`, `difference` and `cumulative_anomaly` for each image date
  - the anomaly as a GeoTIFF for GIS software, at 500 m, in the dataset's units (open it in QGIS or similar; macOS Preview cannot)
  - the map and the chart as HTML pages

## Before you start

- An **EarthRanger** data source that holds the regions you want to analyse, as a **spatial features group of polygons**. A region drawn as a line or an open ring cannot be filled in and gives a thin, mostly empty map.
- An **Earth Engine** data source (service account with Earth Engine access).

## Running it in the Ecoscope desktop app

1. Add the template (**Workflow Templates**) and create a workflow from it.
2. Choose your Earth Engine and EarthRanger data sources.
3. Fill in the settings below and run.

### Settings

| Setting | What to enter |
|---|---|
| **Spatial Features Group** | The EarthRanger group whose polygons are the regions. Each polygon is analysed on its own. |
| **Reference and Analysis Periods** | Three dates: *historical start*, *current start* and *current end*. The reference is the time from the historical start up to (not including) the current start. The analysis runs from the current start to the current end, and **the last day you choose is included**. |
| **Collection** and **Band** | Two dropdowns. *MODIS/061/MCD43A3* has the albedo bands (Albedo_BSA_* black-sky, Albedo_WSA_* white-sky; vis, nir or shortwave). *MODIS/061/MYD13A1* has NDVI and EVI. *MODIS/061/MOD11A1* has land surface temperature (LST_Day_1km, LST_Night_1km, in kelvin). The band must belong to the collection, otherwise the run stops with a message listing the bands that do. Values are converted to real units for you. |
| **Mask Water Bodies** | Off by default. On, lakes and other water are left out of the series and the map. MYD13A1 uses its own land/water flag; the other collections use the MODIS MOD44W water mask. |
| **Reference Value** | *month*: compare each image with the average of the same calendar month in the reference period (removes the seasonal cycle). *week* (ISO week), *day_of_year* and *modis_16_day* do the same by week, by day of the year or by MODIS 16-day period. *overall*: one average for the whole reference period. A week or day with no image in the reference period (for example week 53) adds nothing. |
| **Group by** | Leave as Region of Interest. |
| **Files to save** | CSV, Parquet or both. |
| **Map opacity and base layers** | Appearance of the map. |

### Choosing periods

- Use a reference period of several years, so that each month or season is averaged over many years. A single year only compares one year with another.
- Make the reference period end where the analysis begins, with no gap.
- Images only exist up to the latest available date, so the chart can stop before the end date you set. The subtitle says so.

## Reading the results

- The cumulative number is the sum of daily differences, in the dataset's units. It shows how large and how lasting a departure is. It is not a significance test: neighbouring days are strongly correlated, so a large total is not the same as a statistically strong one.
- Check the shape of the line, not only the final value. A steady rise means a lasting shift. A rise then a fall means a temporary departure.
- Causes such as rain, fire or grazing are for you to check against other data. For albedo, fire usually darkens the surface.
- Two regions can be compared directly when they use the same settings, but a larger region is not "more anomalous" just because the number is bigger.

## Limits and tips

- The map is calculated at 500 m (the MODIS resolution), so small regions look coarse.
- Very large regions can exceed Earth Engine's limits. Use a smaller region if a run fails on the map step. The error message states Earth Engine's reason.
- Runs with a long reference period can take several minutes.
- With **Mask Water Bodies** on, a region with no water in it gives exactly the same result as with it off. That is expected.
- Days with no image are carried forward in the chart and do not change the total.
