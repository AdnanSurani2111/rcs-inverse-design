# Input data (not included)

The formulation records of the resin-coated sand producer are confidential, so no data file is part of this repository. This folder only describes the files that the modelling scripts expect. Place them here, or set the environment variable `RCS_DATA_DIR` to another folder that holds them. Every file in this folder except this README is ignored by git.

| File | Rows | Content |
|---|---|---|
| `reference_379_formulations.csv` | 379 | Original formulation table (factory and patent records) with the 23 recipe and process inputs and the three properties |
| `split_meta.json` | | Order of the 23 inputs (`input_features_order`), order of the three properties (`targets_order`) and the sizes of the four data roles |
| `measured_flags.csv` | 379 | For each formulation of the table above its data role and whether each property was measured or filled in |
| `patents_150_original.csv` | 150 | Patent samples as first entered, in the column layout of the formulation table |
| `products.csv` | | Nominal recipe and grain fineness of each product of the producer |

## Columns

**Formulation table and patent samples.** `formulation_id`, the source columns `source_factory`, `source_literature`, `source_provenance`, `replicate_count`, `factory_row_count` and `literature_row_count`, then the 23 inputs listed below and the three properties `bending_strength_MPa`, `loi_pct` and `afs_fn`.

The 23 inputs are `resin_pct`, `hexa_pct_of_resin`, `organic_content_pct`, `additive_pct_of_resin`, `ca_stearate_pct`, `ca_stearate_missing`, `has_additive`, the four resin family flags `resin_family_novolac`, `resin_family_resole`, `resin_family_novolac_resole_blend` and `resin_family_phenolic_furan`, the four sand family flags `sand_family_silica`, `sand_family_silica_slag_ceramic_blend`, `sand_family_synthetic_spherical` and `sand_family_reclaimed`, and the process columns `coating_temp_C`, `coating_temp_missing`, `mixing_capacity_kg`, `cooling_water_pct`, `total_liquid_pct`, `stca_mixing_time_s`, `stca_mixing_stages` and `factory_process_missing`.

`d1_build.py` adds 11 sand and resin descriptors to these inputs, which gives the 34 inputs of the hybrid ensemble.

**measured_flags.csv.** `formulation_id`, `split` (Train, Validation, Calibration or Test), `source_provenance`, `measured_bending_strength_MPa`, `measured_loi_pct` and `measured_afs_fn` (1 when the value was measured).

**products.csv.** The scripts read the product code `p`, the resin content `r` in percent of sand, the hexa content `h` in percent of resin, the number of mixing stages `st` and the grain fineness number `afs`. They do not use the other columns.

## Data for the web platform

The data standardization page of the platform takes a factory file and an optional literature file as `.csv` or `.xlsx`, each in the 33-column layout of the formulation table above. The inverse design, validation and next-experiment pages need the trained models and the reference table in `platform/backend/models_v4` and the planner results in `platform/backend/module4_results`. Both folders are written from the data by `modelling/p8_platform.py` and `modelling/p10_planner.py`.
