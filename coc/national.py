"""
Aggregate the gridded result to crop x country and crop x region, in the COC tool's own table format.

Writes results/national/:
  COC_factors_by_country.xlsx   six sheets:
      COC_factors_by_geography      the COC tool's own factors (reference/coc_tool_factors_by_geography.csv)
      COC by crop-country           ours, one row per crop x country, + global_production_share
      COC by SPAM crop-country      the same per MapSPAM crop (all 46), not merged onto the tool's items
      COC by crop-region            ours, Global + the 10 Table A-1 regions
      COC aligned to tool rows      ours, on exactly the tool table's rows and order, so the two diff cell by cell
      About COC and peat emission   what COC and the peat-emission columns mean
  coc_by_crop_country.csv, coc_by_spam_crop_country.csv, coc_by_crop_region.csv   the "ours" sheets as CSV

Weighting, over the cells where the crop grows and its carbon difference is defined:
  stock columns and coc_per_ha_tC_ha   crop physical-area-weighted mean
  yield_t_per_ha_yr                    sum of production / sum of physical area (yield per hectare of land)
  coc_per_tonne_tCO2e                  sum of annual COC / sum of production (production-weighted)

Two unit traps, as in the tool's table: coc_per_ha_tC_ha is the carbon difference in tC/ha, neither
annualized nor CO2; and coc_per_tonne_tCO2e uses A = 30. On drained peat the soil pair is dropped (its
cost is the separate peat emission), so there coc_per_ha_tC_ha is the stock-EQUIVALENT of the per-ha COC,
and the four stock columns (which stay the raw mineral values) no longer add up to it.

COC and peat emission are reported apart: coc_* is the stock change alone, and four columns after the
tool's give peat emission (and COC as an annual total), never added into COC.

SPAM crops are accumulated into the tool item they map to: Coffee <- arabica + robusta, Millet <- small +
pearl, Seed Cotton <- cotton + other fibre. REST, RUBB and TOBA have no tool item and keep their SPAM name.
The "COC by SPAM crop-country" sheet keeps every SPAM crop apart instead.
"""
from __future__ import annotations

from collections import defaultdict
from pathlib import Path

import numpy as np
import pandas as pd
import rasterio

from coc import paths
from coc.constants import ANNUALIZATION_YEARS, CO2_PER_C
from coc.engine import ag_plant_pool, ag_soil_pool, crop_area, load_concordance, native_plant_pool, \
    native_soil_pool, peat_blend, peat_split, yield_harv_prod
from coc.geography import REGIONS, norm, slugify
from coc.grid import rd

ANNOTATION_COLS = ["value_source"]      # an annotation of the tool sheet's highlighting, not a value
EXTRA_COLS = ["global_production_share"]
# COC and peat emission as annual totals, and peat emission per hectare and per tonne, after the tool's
# columns. Summed first and divided last, like every other column.
PEAT_COLS = ["coc_tCO2e_yr", "peat_emission_tCO2e_yr", "peat_emission_per_ha_tCO2e_yr",
             "peat_emission_per_tonne_tCO2e"]
SPAM_ID_COLS = ["spam_code", "tool_crop"]


def peat_cols(a, sel):
    "PEAT_COLS for crop accumulator `a` over the country keys in `sel`."
    A, P, F = a["A"][sel].sum(), a["P"][sel].sum(), a["F"][sel].sum()
    return {"coc_tCO2e_yr": a["COC"][sel].sum(), "peat_emission_tCO2e_yr": F,
            "peat_emission_per_ha_tCO2e_yr": (F / A) if A > 0 else np.nan,
            "peat_emission_per_tonne_tCO2e": (F / P) if P > 0 else np.nan}


def about_table(A):
    "The 'About COC and peat emission' sheet."
    return pd.DataFrame([
        ("COC", f"Carbon opportunity cost: the stock change, spread over {A} years. Plant and soil carbon "
                "on mineral hectares; plant carbon only on drained-peat hectares."),
        ("Peat emission", "Annual on-site CO2 + N2O from the crop's drained-peat hectares. Reported apart "
                          "from COC and not included in it."),
        ("coc_per_ha_tC_ha, coc_per_tonne_tCO2e", "COC in the tool's units. Peat emission is not in them."),
        ("coc_tCO2e_yr", "COC of all the crop's hectares, tCO2e/yr."),
        ("peat_emission_tCO2e_yr", "Peat emission of all the crop's hectares, tCO2e/yr."),
        ("peat_emission_per_ha_tCO2e_yr", "Peat emission averaged over all the crop's hectares."),
        ("peat_emission_per_tonne_tCO2e", "Peat emission per tonne of product."),
        ("Another amortization period", f"Multiply the COC columns by {A}/A. Peat emission stays as it is."),
        ("COC by SPAM crop-country",
         "Same columns as 'COC by crop-country', one row per MapSPAM crop x country (all 46 crops), not merged "
         "onto the tool's items: Arabica and Robusta Coffee, Small and Pearl Millet, Cotton and Other Fibre keep "
         "separate rows. crop = MapSPAM name; spam_code and tool_crop follow. global_production_share is the "
         "share of that MapSPAM crop's production."),
    ], columns=["item", "meaning"])


def run(results=None):
    results = Path(results or paths.RESULTS)
    out_dir = results / "national"
    out_dir.mkdir(parents=True, exist_ok=True)
    FACTOR = CO2_PER_C / ANNUALIZATION_YEARS

    with rasterio.open(paths.H_GEOGRAPHY / "country_key.tif") as d:
        ckey = d.read(1)
    ck = pd.read_csv(paths.H_GEOGRAPHY / "country_key.csv")
    NB = len(ck) + 1
    code2country = dict(zip(ck["country_key"], ck["country_name"]))
    code2region = dict(zip(ck["country_key"], ck["region_label"]))

    conc = load_concordance()
    spam_name = {r["spam_code"]: r["spam_name"] for r in conc}
    # round_trip: pandas' default fast float parser is off by one ulp on ~40% of these values
    tool = pd.read_csv(paths.TOOL_FACTORS, float_precision="round_trip")
    TOOL_COLS = [c for c in tool.columns if c not in ANNOTATION_COLS]
    slug2name = {}
    for c in tool["crop"].dropna().unique():
        slug2name.setdefault(slugify(norm(c)), c)

    def crop_label(r):
        slug = r["ag_plant"]
        if slug.startswith("__"):
            return r["spam_name"]
        return slug2name.get(slug, r["spam_name"])
    labels = {r["spam_code"]: crop_label(r) for r in conc}

    np_fn, ns_fn, ap_fn, as_fn = native_plant_pool(), native_soil_pool(), ag_plant_pool(), ag_soil_pool()
    _, peat_frac, peat_ef = peat_blend(conc)

    VARS = ["np", "ns", "ap", "as", "dC"]
    KEYS = ["A", "P", "H", "COC", "F"] + VARS
    acc = defaultdict(lambda: {k: np.zeros(NB) for k in KEYS})          # per tool item
    acc_spam = defaultdict(lambda: {k: np.zeros(NB) for k in KEYS})     # per SPAM crop, nothing merged
    members = defaultdict(list)
    worst = 0.0

    def bsum(idx, w):
        return np.bincount(idx, weights=np.asarray(w, dtype="float64"), minlength=NB)

    for r in conc:
        sc = r["spam_code"]
        area = crop_area(sc)
        _Y, harv, prod = yield_harv_prod(sc)
        prod, harv = np.nan_to_num(prod), np.nan_to_num(harv)
        npl, ns, ap, asl = np_fn(r), ns_fn(r), ap_fn(r), as_fn(r)
        dC = npl + ns - (ap + asl)
        # COC is the stock change, so dC becomes ITS stock-equivalent; the flux goes to peat emission only
        stock_h, flux_h = peat_split(FACTOR * dC, FACTOR * (npl - ap), peat_frac, peat_ef)
        dC = stock_h / FACTOR

        m = (ckey > 0) & np.isfinite(area) & (area > 0) & np.isfinite(dC)
        if not m.any():
            continue
        idx = ckey[m]; w = area[m].astype("float64")
        # this crop's per-country sums, computed once and added to its tool item and to itself
        part = {"A": bsum(idx, w), "P": bsum(idx, prod[m]), "H": bsum(idx, harv[m]),
                "COC": bsum(idx, FACTOR * dC[m].astype("float64") * w),
                "F": bsum(idx, flux_h[m].astype("float64") * w)}
        for key, arr in zip(VARS, (npl, ns, ap, asl, dC)):
            part[key] = bsum(idx, arr[m].astype("float64") * w)
        members[labels[sc]].append(sc)
        for a in (acc[labels[sc]], acc_spam[sc]):
            for key, v in part.items():
                a[key] += v

        # the carbon difference rebuilt here must match the per-ha raster the engine wrote
        dC_engine = rd(results / "per_ha" / f"{sc}_coc_perha_tco2_yr.tif") * ANNUALIZATION_YEARS / CO2_PER_C
        d = np.abs(dC_engine - dC)[m]
        worst = max(worst, float(np.nanmax(d)) if d.size else 0.0)
    assert worst < 1e-2, f"national inputs disagree with results/per_ha (max {worst:.2e} tC/ha)"

    # --- crop x country ---
    def country_rows(accum):
        rows = []
        for label, a in accum.items():
            A, P = a["A"], a["P"]
            Ptot = P.sum()
            # yield per hectare of LAND, so coc_per_tonne == coc_per_ha x 44/12 x land_use / A holds
            yld = np.divide(P, A, out=np.full(NB, np.nan), where=A > 0)
            for c in np.flatnonzero(A > 0):
                y = yld[c]
                rows.append({"crop": label, "geography": code2country[c],
                             "native_plant_tC_ha": a["np"][c] / A[c], "native_soil_tC_ha": a["ns"][c] / A[c],
                             "ag_plant_tC_ha": a["ap"][c] / A[c], "ag_soil_tC_ha": a["as"][c] / A[c],
                             "coc_per_ha_tC_ha": a["dC"][c] / A[c],
                             "land_use_ha_per_t_yr": (1.0 / y) if np.isfinite(y) and y > 0 else np.nan,
                             "yield_t_per_ha_yr": y,
                             "coc_per_tonne_tCO2e": (a["COC"][c] / P[c]) if P[c] > 0 else np.nan,
                             "global_production_share": (P[c] / Ptot) if Ptot > 0 else np.nan,
                             **peat_cols(a, np.array([c]))})
        return pd.DataFrame(rows)[TOOL_COLS + EXTRA_COLS + PEAT_COLS]

    agg = country_rows(acc)
    assert agg.duplicated(subset=["crop", "geography"]).sum() == 0, "duplicate crop-country rows"
    assert (agg.groupby("crop")["global_production_share"].sum() - 1.0).abs().max() < 1e-9

    # --- the same per SPAM crop, nothing merged ---
    agg_spam = country_rows(acc_spam).rename(columns={"crop": "spam_code"})
    agg_spam["crop"] = agg_spam["spam_code"].map(spam_name)
    agg_spam["tool_crop"] = agg_spam["spam_code"].map(labels)
    agg_spam = agg_spam[TOOL_COLS + EXTRA_COLS + PEAT_COLS + SPAM_ID_COLS]
    assert agg_spam.duplicated(subset=["crop", "geography"]).sum() == 0, "duplicate SPAM crop-country rows"
    assert (agg_spam.groupby("crop")["global_production_share"].sum() - 1.0).abs().max() < 1e-9
    # its crops must add back up to the tool items, sum for sum
    d_spam = max(float(np.max(np.abs(sum(acc_spam[sc][k] for sc in mem) - acc[label][k])
                              / np.maximum(np.abs(acc[label][k]), 1e-9)))
                 for label, mem in members.items() for k in KEYS)
    assert d_spam < 1e-9, "the SPAM-crop sheet does not add up to the tool-item sheet"

    # --- crop x region: each country's Table A-1 region (overrides fold into their parent), + Global ---
    REGION_ORDER = [REGIONS[i][0] for i in sorted(REGIONS)]
    SHORT2FULL = {lab: full for (lab, full) in REGIONS.values()}
    GEO_RANK = {"Global": 0, **{SHORT2FULL[r]: i + 1 for i, r in enumerate(REGION_ORDER)}}
    codes = np.array(sorted(code2country))
    rlab = np.array([code2region[c] for c in codes])

    def region_row(label, geography, a, sel):
        A = a["A"][sel].sum()
        if A <= 0:
            return None
        P = a["P"][sel].sum()
        y = P / A                                    # per hectare of land, as in the country rows
        return {"crop": label, "geography": geography,
                "native_plant_tC_ha": a["np"][sel].sum() / A, "native_soil_tC_ha": a["ns"][sel].sum() / A,
                "ag_plant_tC_ha": a["ap"][sel].sum() / A, "ag_soil_tC_ha": a["as"][sel].sum() / A,
                "coc_per_ha_tC_ha": a["dC"][sel].sum() / A,
                "land_use_ha_per_t_yr": (1.0 / y) if np.isfinite(y) and y > 0 else np.nan,
                "yield_t_per_ha_yr": y,
                "coc_per_tonne_tCO2e": (a["COC"][sel].sum() / P) if P > 0 else np.nan,
                **peat_cols(a, sel)}

    rows_reg = []
    for label, a in acc.items():
        for geo, sel in [("Global", codes)] + [(SHORT2FULL[r], codes[rlab == r]) for r in REGION_ORDER]:
            row = region_row(label, geo, a, sel)
            if row:
                rows_reg.append(row)
    agg_reg = pd.DataFrame(rows_reg)[TOOL_COLS + PEAT_COLS]
    tot_nat = sum(a["COC"].sum() for a in acc.values())
    tot_reg = sum(a["COC"][codes].sum() for a in acc.values())
    assert abs(tot_nat - tot_reg) < 1.0, "regional roll-up lost COC"

    # --- the tool's rows, filled from ours (row-wise lookup keeps the tool's order and duplicates) ---
    GEO_FROM_REGION = {"Global"} | set(SHORT2FULL.values())
    GEO_FROM_COUNTRY = {"Brazil": "Brazil", "China": "China", "India": "India", "United States": "USA"}
    VAL_COLS = [c for c in TOOL_COLS if c not in ("crop", "geography")] + PEAT_COLS
    reg_lookup = agg_reg.set_index(["crop", "geography"])[VAL_COLS].to_dict("index")
    cty_lookup = agg.set_index(["crop", "geography"])[VAL_COLS].to_dict("index")
    rows_al = []
    for crop, geo in zip(tool["crop"], tool["geography"]):
        src = None
        if geo in GEO_FROM_REGION:
            src = reg_lookup.get((crop, geo))
        elif geo in GEO_FROM_COUNTRY:
            src = cty_lookup.get((crop, GEO_FROM_COUNTRY[geo]))
        rows_al.append({"crop": crop, "geography": geo, **(src if src is not None else {c: np.nan for c in VAL_COLS})})
    aligned = pd.DataFrame(rows_al)[TOOL_COLS + PEAT_COLS]

    agg_out = agg.sort_values(["crop", "geography"]).reset_index(drop=True)
    spam_out = agg_spam.sort_values(["crop", "geography"]).reset_index(drop=True)
    reg_out = (agg_reg.assign(_r=agg_reg["geography"].map(GEO_RANK)).sort_values(["crop", "_r"])
               .drop(columns="_r").reset_index(drop=True))
    sheets = {"COC_factors_by_geography": tool, "COC by crop-country": agg_out,
              "COC by SPAM crop-country": spam_out, "COC by crop-region": reg_out,
              "COC aligned to tool rows": aligned}
    from openpyxl.styles import Alignment, Font
    with pd.ExcelWriter(out_dir / "COC_factors_by_country.xlsx", engine="openpyxl") as xw:
        for sheet, df_ in sheets.items():
            df_.to_excel(xw, sheet_name=sheet, index=False)
            ws = xw.sheets[sheet]
            ws.freeze_panes = "C2"
            for j, h in enumerate(df_.columns, start=1):
                ws.cell(1, j).font = Font(bold=True)
                ws.column_dimensions[ws.cell(1, j).column_letter].width = (
                    26 if j <= 2 else (15 if h in ANNOTATION_COLS else 20))
        name = "About COC and peat emission"
        about_table(ANNUALIZATION_YEARS).to_excel(xw, sheet_name=name, index=False)
        ws = xw.sheets[name]
        ws.column_dimensions["A"].width, ws.column_dimensions["B"].width = 32, 130
        for j in (1, 2):
            ws.cell(1, j).font = Font(bold=True)
        for row in ws.iter_rows(min_row=2):
            for cell in row:
                cell.alignment = Alignment(wrap_text=True, vertical="top")
    agg_out.to_csv(out_dir / "coc_by_crop_country.csv", index=False, encoding="utf-8")
    spam_out.to_csv(out_dir / "coc_by_spam_crop_country.csv", index=False, encoding="utf-8")
    reg_out.to_csv(out_dir / "coc_by_crop_region.csv", index=False, encoding="utf-8")
    tot_flux = sum(a["F"].sum() for a in acc.values())
    print(f"national: {agg_out['crop'].nunique()} crops x {agg_out['geography'].nunique()} countries "
          f"({len(agg_out):,} rows; {len(spam_out):,} per SPAM crop), {len(reg_out)} regional rows; "
          f"COC {tot_nat / 1e9:.3f} + peat emission {tot_flux / 1e9:.3f} GtCO2e/yr -> {out_dir}")
    return out_dir
