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
| **Collection** and **Band** | Two dropdowns that decide what is measured. See [Choosing a collection and band](#choosing-a-collection-and-band). The band must belong to the collection, otherwise the run stops with a message listing the bands that do. Values are converted to real units for you. |
| **Mask Water Bodies** | Off by default. Turn it on when a region includes water. See [Mask Water Bodies](#mask-water-bodies). |
| **Reference Value** | What each image is compared with. See [Choosing a reference value](#choosing-a-reference-value). |
| **Group by** | Leave as Region of Interest. |
| **Files to save** | CSV, Parquet or both. |
| **Map opacity and base layers** | Appearance of the map. |

### Choosing a collection and band

The collection is the satellite product. The band is the measurement inside it. Pick the collection first, then a band from the list below. The anomaly comes out in the unit shown.

| Collection | What it is | Images | Bands | Unit |
|---|---|---|---|---|
| **MODIS/061/MCD43A3** | Surface albedo: the share of sunlight the ground reflects. Dark ground such as a burn scar has low albedo. Bright ground such as bare soil or dry grass has high albedo. | Daily, 500 m | `Albedo_BSA_vis`, `Albedo_BSA_nir`, `Albedo_BSA_shortwave`, `Albedo_WSA_vis`, `Albedo_WSA_nir`, `Albedo_WSA_shortwave` | 0 to 1 |
| **MODIS/061/MYD13A1** | Vegetation greenness from the Aqua satellite. Each image is a 16-day composite. | Every 16 days, 500 m | `NDVI`, `EVI` | about -1 to 1 |
| **MODIS/061/MOD11A1** | Land surface temperature from the Terra satellite. | Daily, 1 km | `LST_Day_1km`, `LST_Night_1km` | kelvin |

**Albedo bands (MCD43A3).** Use these to see whether the ground has become darker or brighter than normal, for example after a fire, a flush of grass or a drought.
- **BSA (black-sky)** is albedo for direct sunlight. **WSA (white-sky)** is albedo for light spread evenly across the sky. Use *BSA* if you are unsure: it is the default here. Use WSA when you want albedo under evenly diffuse light, such as a cloudy sky. The two usually move together.
- **vis** is visible light, where fire scars and green vegetation show up most. **nir** is near-infrared, which healthy vegetation reflects strongly. **shortwave** is all the sunlight together, which is what matters for the energy balance.

**Greenness bands (MYD13A1).** Use these to see whether vegetation is greener or browner than normal.
- **NDVI** is the standard greenness index. It is the better choice for most questions, and it is comparable with the NDVI workflow.
- **EVI** is similar but keeps responding where vegetation is dense and NDVI levels off. Use it for forest or thick grassland.
- Because images come every 16 days, the chart has one point per image, and the *modis_16_day* reference matches the image dates exactly.

**Temperature bands (MOD11A1).** Use these for heat or cold stress.
- **LST_Day_1km** is the daytime surface temperature. **LST_Night_1km** is the night-time one. A difference of 1 is 1 kelvin, which equals 1 °C.
- This is the temperature of the ground surface, not the air.

### Choosing a reference value

The reference value is what "normal" means for each image. Each image is compared with the average of the reference period (set under Reference and Analysis Periods), grouped in one of these ways.

| Choice | Each image is compared with | Use it when |
|---|---|---|
| **overall** | One average of every image in the reference period. | The measurement has no strong yearly cycle, or you want to see the cycle as part of the result. Wet and dry seasons will show up as swings in the line. |
| **month** | The average of the same calendar month across the reference years. | The default for most work. It removes the yearly cycle, so a result is about being unusual for the time of year. |
| **week** | The average of the same ISO week. | You want a finer match to the season than a month, and the reference period is long enough for each week to hold several images. Week 53, which only some years have, adds nothing. |
| **day_of_year** | The average of the same day number in each reference year. | Daily data over many years, when timing matters, for example a rainy season that starts on a similar date. Needs the longest reference period, since each day is averaged over only one image a year. |
| **modis_16_day** | The average of the same MODIS 16-day period. | You use MYD13A1, whose images follow that 16-day calendar. It lines up exactly with the image dates. |

Longer groups (overall, month) give steadier references. Shorter groups (week, day_of_year) follow the season more closely but rest on fewer images, so they are noisier. A group with no image in the reference period adds nothing to the total.

### Mask Water Bodies

Water looks very different from land in all three collections: low albedo, negative NDVI, and its own temperature. A lake or river inside the region can pull the average and the map.

- **Off (default).** Every pixel is used. Fine when the region is dry land.
- **On.** Water pixels are left out of the chart, the data files and the map. Turn it on for regions with lakes, rivers, reservoirs or coastline.
- For MYD13A1 the mask comes from the product's own land/water flag. For the albedo and temperature collections it comes from the MODIS MOD44W water map.
- If the region has no water, the result is identical to Off.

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
