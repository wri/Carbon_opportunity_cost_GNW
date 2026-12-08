# Outputs

What the calculation writes to `results/` (and publishes in the data release), and how to read it. The model
behind the numbers is in [method.md](method.md).

## Grid and format

Every raster is a single-band GeoTIFF on the MapSPAM 2020 grid:

| | |
|---|---|
| CRS | EPSG:4326 (WGS 84, geographic) |
| Size | 4,320 columns × 2,160 rows |
| Cell | 5 arc-minutes (about 9 km at the equator); exact size 0.0833333333333144° |
| Origin | top-left −180°, 90.00000000000004° (MapSPAM's own transform, kept to the last bit) |
| Data type | float32; `geo_key` uint8, `country_key` int32, biome layers int16 |
| No data | NaN for float layers (0 for the integer keys) |
| Compression | deflate, 128 × 128 tiles |

Cell areas vary with latitude, so never average cell values over an area: weight by physical area or
production as described below.

## `results/`

| Path | Unit | What it is |
|---|---|---|
| `per_ha/<CROP>_coc_perha_tco2_yr.tif` | tCO2e / ha / yr | COC of one hectare of the crop in the cell (Equation 1, or 6a on drained peat). Defined wherever the inputs overlap, **whether or not the crop is grown there**, so outside the crop's footprint it is a counterfactual: what a hectare *would* cost |
| `per_tonne/<CROP>_coc_per_tonne_tco2_t.tif` | tCO2e / t | COC per tonne of product (Equation 2): the cell's total COC over its production; only where the crop is grown and produces |
| `total/<CROP>_coc_total_tco2_yr.tif` | tCO2e / yr | COC of all of the crop's physical area in the cell (Equation 3); only where the crop is grown |
| `total_coc_tco2_yr.tif` | tCO2e / yr | Sum of `total/` over the 46 crops. Cells no crop reaches are NaN, not 0 |
| `peat_emission/per_ha/<CROP>_peat_emission_perha_tco2_yr.tif` | tCO2e / ha / yr | Peat emission per hectare of the crop in the cell (Equation 6b): the drainage emissions of the cell's drained agricultural peat, as an average over the crop's hectares. Same footprint as `per_ha/`; 0 where the cell has no drained peat. **Not included in COC** |
| `peat_emission/per_tonne/<CROP>_peat_emission_per_tonne_tco2_t.tif` | tCO2e / t | Peat emission per tonne of product, on the footprint of `per_tonne/` |
| `peat_emission/total/<CROP>_peat_emission_total_tco2_yr.tif` | tCO2e / yr | Peat emission of all of the crop's physical area in the cell |
| `peat_emission/total_peat_emission_tco2_yr.tif` | tCO2e / yr | Sum of `peat_emission/total/` over the 46 crops |
| `qc/coc_per_crop_summary.csv` | | One row per crop: see below |
| `qc/coc_coverage.csv` | | The global headline figures |
| `national/COC_factors_by_country.xlsx` | | Crop × country and crop × region tables beside the COC tool's factors: see below |
| `national/coc_by_crop_country.csv`, `coc_by_spam_crop_country.csv`, `coc_by_crop_region.csv` | | The workbook's three result sheets as CSV |
| `run.json` | | When the run was made, which layer fed which part of the model, and the headline results |

`<CROP>` is the MapSPAM crop code (table at the end).

### `qc/coc_per_crop_summary.csv`

| Column | Meaning |
|---|---|
| `spam_code`, `spam_name` | MapSPAM crop |
| `status` | How the crop maps onto a COC tool item ([reference/coc_crop_concordance.csv](../reference/coc_crop_concordance.csv), with a note per crop): `ok` a direct match; `JUDGMENT` a considered but imperfect match (CITR, ONIO, RICE, TEMF, TOMA, TROF, VEGE); `WEAK` a proxy item (OPUL, ORTS); `ADDED` no direct counterpart, mapped by a project decision (OFIB, REST, RUBB, TOBA). See [limitations.md](limitations.md) |
| `mean_stock_dC_tc_ha`, `mean_coc_tco2_ha_yr`, `mean_yield_t_ha` | Unweighted means over the cells where the crop is grown. Descriptive only; use the weighted figures |
| `coc_per_tonne_tco2_t` | Production-weighted: total COC ÷ total production, over cells where both are defined |
| `total_coc_MtCO2_yr`, `total_production_Mt_yr` | Global totals |
| `n_valid_cells` | Cells with a total COC |
| `area_ha`, `area_costed_ha`, `pct_area_costed` | Physical area, and the part of it where every input exists and a cost is computed |
| `peat_area_costed_ha` | Costed area on drained agricultural organic soil (the organic-soil carve-out) |
| `peat_emission_MtCO2_yr` | Global peat emission of the crop, reported apart from COC |
| `peat_emission_per_tonne_tco2_t` | Production-weighted: total peat emission ÷ total production, over the same cells as `coc_per_tonne_tco2_t` |

`qc/coc_coverage.csv` holds the headline figures, including `total_coc_GtCO2_yr` and `peat_emission_GtCO2_yr`
side by side, and the production-weighted `global_coc_per_tonne_tco2_t` and
`global_peat_emission_per_tonne_tco2_t`.

### `national/COC_factors_by_country.xlsx`

Six sheets. The result sheets carry the COC tool's own ten columns, followed by four peat-emission columns:

| Sheet | Rows |
|---|---|
| `COC_factors_by_geography` | The COC tool's own factors (Global, 10 regions, 4 override countries), for comparison |
| `COC by crop-country` | Ours: one row per tool crop item × country, plus `global_production_share` |
| `COC by SPAM crop-country` | The same per MapSPAM crop (all 46), not merged onto the tool's items: arabica and robusta coffee, small and pearl millet, cotton and other fibre keep their own rows. `crop` is the MapSPAM name, followed at the end by `spam_code` and `tool_crop` (the tool item it maps to) |
| `COC by crop-region` | Ours: Global + the 10 Table A-1 regions |
| `COC aligned to tool rows` | Ours, on exactly the rows and in the order of the first sheet, so the two can be compared cell by cell |
| `About COC and peat emission` | What COC and the peat-emission columns mean |

| Column | Meaning |
|---|---|
| `crop` | COC tool item name. MapSPAM crops that map to the same item are combined: Coffee = arabica + robusta, Millet = small + pearl, Seed Cotton = cotton + other fibre. REST, RUBB and TOBA have no tool item and keep their MapSPAM name |
| `geography` | Country (country sheet), or Global / region |
| `native_plant_tC_ha`, `native_soil_tC_ha`, `ag_plant_tC_ha`, `ag_soil_tC_ha` | The four carbon stocks, physical-area-weighted, tC/ha |
| `coc_per_ha_tC_ha` | The carbon-stock difference in **tC/ha, not annualized and not CO2** (the tool's convention). On drained peat only the plant term counts (Equation 6a), so there the four stock columns no longer add up to it |
| `yield_t_per_ha_yr` | Total production ÷ total physical area: yield per hectare of land |
| `land_use_ha_per_t_yr` | 1 ÷ yield |
| `coc_per_tonne_tCO2e` | Total annual COC ÷ total production, tCO2e/t, A = 30 years. Peat emission is not in it |
| `global_production_share` | (country sheets only) the country's share of the crop's global production; sums to 1 per crop |
| `coc_tCO2e_yr` | COC of all the crop's hectares, tCO2e/yr |
| `peat_emission_tCO2e_yr` | Peat emission of all the crop's hectares, tCO2e/yr |
| `peat_emission_per_ha_tCO2e_yr` | Peat emission averaged over all the crop's hectares |
| `peat_emission_per_tonne_tCO2e` | Peat emission per tonne of product |

Regions contain their override country (Brazil is part of South America, and so on), as in the tool.

## `harmonized/` (the inputs, also published)

| Path | Unit | Built by |
|---|---|---|
| `mapspam/<CROP>_physical_area_ha.tif` | ha per cell | step 01 |
| `mapspam/<CROP>_harvested_area_ha.tif` | ha per cell | step 01 |
| `mapspam/<CROP>_yield_kg_ha.tif` | kg / ha | step 01 |
| `native_plant_carbon_tc_ha.tif` | tC / ha | step 02 |
| `geography/geo_key.tif`, `country_key.tif`, `country_key.csv`, `qc/` | codes | step 03 |
| `ag_plant_tool/<item>_ag_plant_tc_ha.tif`, `qc/` | tC / ha | step 03 |
| `ag_plant_cornell/<CROP>_ag_plant_tc_ha.tif`, `manifest.csv` | tC / ha | step 04 |
| `soc_openlandmap_0-100cm_tc_ha.tif` | tC / ha | step 05 |
| `biome/dinerstein_biome_num.tif`, `a9_native_class.tif`, `qc.csv` | codes | step 06 |
| `native_soil_a9_reverse/native_soil_{annual,perennial}_tc_ha.tif`, `qc.csv` | tC / ha | step 07 |
| `gfw_peat/gfw_peat_ag_frac.tif` | fraction of the cell | step 08 |
| `gfw_peat/gfw_peat_ag_ef_tco2e_ha_yr.tif`, `qc.json` | tCO2e per drained ha per yr | step 08 |

`geo_key` codes: 1 CAS Central Asia, 2 EAS East Asia, 3 EUR Europe, 4 MEA Middle East & N. Africa, 5 NAM North
America, 6 OCE Oceania, 7 RUS Russia, 8 SAM South America, 9 SAS South Asia, 10 SSA Sub-Saharan Africa;
11 Brazil, 12 China, 13 India, 14 United States; 0 outside every listed country. `country_key.csv` decodes
`country_key.tif`.

## The 46 crops

Totals and per-tonne factors are v1.0.0 results. *Ag plant* is the source of agricultural plant carbon (see
[method.md](method.md)); *A-9 column* is the Table A-9 column used for native soil.

| Code | MapSPAM crop | COC tool item | A-9 column | Ag plant | COC (MtCO2e/yr) | COC (tCO2e/t) | Peat emission (MtCO2e/yr) |
|---|---|---|---|---|---:|---:|---:|
| `BANA` | Banana | Banana | perennial | Cao et al. | 91.8 | 0.77 | 0.6 |
| `BARL` | Barley | Barley | annual | Cao et al. | 463.9 | 3.03 | 41.6 |
| `BEAN` | Bean | Common beans | annual | Cao et al. | 413.1 | 15.46 | 0.2 |
| `CASS` | Cassava | Cassava | annual | Cao et al. | 428.6 | 1.42 | 1.1 |
| `CHIC` | Chickpea | Chickpeas | annual | Cao et al. | 130.9 | 8.72 | 0.1 |
| `CITR` | Citrus | Orange | perennial | COC tool | 146.5 | 0.94 | 1.7 |
| `CNUT` | Coconut | Coconut | perennial | COC tool | 209.9 | 3.51 | 21.8 |
| `COCO` | Cocoa | Cocoa | perennial | COC tool | 177.7 | 31.95 | 2.9 |
| `COFF` | Arabica Coffee | Coffee | perennial | COC tool | 117.5 | 19.83 | 0.2 |
| `COTT` | Cotton | Seed Cotton | annual | Cao et al. | 275.6 | 3.62 | 1.1 |
| `COWP` | Cowpea | Cow peas | annual | Cao et al. | 117.3 | 13.28 | 0.0 |
| `GROU` | Groundnut | Peanut (pods) | annual | Cao et al. | 340.9 | 6.58 | 0.6 |
| `LENT` | Lentil | Lentils | annual | Cao et al. | 49.5 | 8.36 | 0.0 |
| `MAIZ` | Maize | Maize | annual | Cao et al. | 2,399.2 | 2.06 | 26.2 |
| `MILL` | Small Millet | Millet | annual | Cao et al. | 54.2 | 6.67 | 0.0 |
| `OCER` | Other Cereals | Other cereals | annual | Cao et al. | 315.3 | 4.77 | 29.0 |
| `OFIB` | Other Fibre | Seed Cotton | annual | Cao et al. | 55.5 | 12.55 | 0.2 |
| `OILP` | Oil palm | Oil palm | perennial | COC tool | 652.2 | 1.58 | 337.6 |
| `ONIO` | Onion | Onion | annual | COC tool | 61.6 | 0.58 | 0.6 |
| `OOIL` | Other Oil Crops | Other oil/prot field crops | annual | Cao et al. | 165.6 | 5.39 | 1.1 |
| `OPUL` | Other Pulses | Peas | annual | Cao et al. | 168.8 | 6.53 | 5.0 |
| `ORTS` | Other Roots | Other below-ground vegetables | annual | Cao et al. | 36.2 | 1.79 | 0.2 |
| `PIGE` | Pigeon Pea | Pigeon peas | annual | Cao et al. | 67.5 | 13.66 | 0.0 |
| `PLNT` | Plantain | Plantain | perennial | COC tool | 92.5 | 2.07 | 0.1 |
| `PMIL` | Pearl Millet | Millet | annual | Cao et al. | 144.3 | 6.75 | 0.3 |
| `POTA` | Potato | White potato | annual | Cao et al. | 245.6 | 0.66 | 7.9 |
| `RAPE` | Rapeseed | Rapeseed | annual | Cao et al. | 437.6 | 6.07 | 13.4 |
| `RCOF` | Robusta Coffee | Coffee | perennial | COC tool | 93.6 | 21.64 | 1.7 |
| `REST` | Rest of Crops | — | annual | mean of all tool items | 293.2 | 8.20 | 5.9 |
| `RICE` | Rice | Rice (unprocessed) | annual | Cao et al. | 2,048.0 | 2.69 | 28.6 |
| `RUBB` | Rubber | — | perennial | IPCC 2019 | 245.3 | 17.57 | 63.7 |
| `SESA` | Sesame | Sesame | annual | Cao et al. | 136.3 | 20.76 | 0.0 |
| `SORG` | Sorghum | Sorghum | annual | Cao et al. | 304.5 | 5.18 | 0.1 |
| `SOYB` | Soybean | Soybean | annual | Cao et al. | 1,625.0 | 4.60 | 5.9 |
| `SUGB` | Sugarbeet | Sugarbeet | annual | Cao et al. | 57.3 | 0.22 | 4.9 |
| `SUGC` | Sugarcane | Sugarcane | annual | Cao et al. | 437.6 | 0.23 | 2.8 |
| `SUNF` | Sunflower | Sunflower | annual | Cao et al. | 267.4 | 4.89 | 0.1 |
| `SWPO` | Sweet Potato | Sweet potato | annual | Cao et al. | 112.7 | 1.30 | 0.2 |
| `TEAS` | Tea | Tea | perennial | COC tool | 95.0 | 3.50 | 0.1 |
| `TEMF` | Temperate Fruit | Other temperate fruits | perennial | COC tool | 273.2 | 0.95 | 1.7 |
| `TOBA` | Tobacco | — | annual | mean of all tool items | 51.1 | 8.47 | 0.3 |
| `TOMA` | Tomato | Tomato | annual | COC tool | 52.7 | 0.29 | 0.3 |
| `TROF` | Tropical Fruit | Other tropical fruits | perennial | COC tool | 258.5 | 0.95 | 2.5 |
| `VEGE` | Other Vegetables | Other above-ground vegetables | annual | COC tool | 663.6 | 0.80 | 3.4 |
| `WHEA` | Wheat | Wheat | annual | Cao et al. | 1,804.6 | 2.37 | 55.8 |
| `YAMS` | Yams | Yams | annual | COC tool | 111.8 | 1.49 | 0.0 |

For the 29 crops marked *Cao et al.*, the COC tool's value is still used in any cell where Cao et al. have no
value (see [limitations.md](limitations.md)).
