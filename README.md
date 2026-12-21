# Inverse design of resin-coated foundry sand

This repository holds the code of the study *Inverse design of resin-coated foundry sand with a hybrid neural ensemble, rule-gated recipe validation and uncertainty-guided test selection*. It contains the modelling scripts behind the forward model, the inverse network and the data preparation of the paper, and the web platform that an engineer uses to standardize data, ask for recipes, prepare laboratory tests and choose the next experiments. The formulation records of the producer are confidential and are not part of the repository (see [data/README.md](data/README.md)).

## Methods in brief

- **Data.** Simulated batches based on the work standard of 11 factory products are merged with samples from 14 patents into 391 formulations. Each formulation is described by the 23 variables of the basic schema and 11 descriptors of the sand and the resin, which gives 34 variables.
- **Forward model.** The hybrid ensemble consists of five neural networks and one ridge regression. Each network has two hidden layers of 64 rectified linear units and 6595 parameters, and the networks are trained together on bending strength, loss on ignition (LOI) and AFS grain fineness number (GFN) with a loss that counts only known property values. The prediction for bending strength is the mean of the network average and the ridge regression, whereas LOI and GFN use the network average alone.
- **Inverse network and search.** The inverse network predicts a starting recipe from the three requested properties. The continuous variables are then adjusted with the bounded quasi-Newton method L-BFGS-B, the search is started 10N+60 times for N requested recipes and the results are ranked by non-dominated sorting of the three property errors.
- **Validation and next tests.** The platform checks each recipe against resin chemistry rules and the variable ranges of the reference data and against the test methods AFS 3306, AFS 5100 and AFS 1105/1106, and writes a laboratory protocol for it. Prediction intervals of the hybrid ensemble are calibrated with normalized conformal scores, and the next batch of six tests is chosen by the 4+2 split, in which four recipes have the highest probability of meeting the request and two have the largest calibrated uncertainty.

## Repository layout

```
data/                   description of the input files (no data)
modelling/              scripts of the study (Python)
platform/
  backend/              FastAPI server, 40 routes under /api/v1 in six groups
    app/core            sessions, schema and labels
    app/pipeline        data standardization, recipe search, protocol engine
    app/m3core          composition and test-method checks, recipe review and export
    app/routes          route groups /session, /ds, /design, /vpe, /m4 and /dashboard
    vpe_data/           catalog of test standards used by the protocol engine
    tools/m4_figures.py redraws the planner figures (needs matplotlib)
  frontend/             React and TypeScript pages (Vite, Tailwind CSS)
  run.bat, run.sh       build the pages, install the packages and start the server
```

## Where each part of the paper is

| Section of the paper | Code |
|---|---|
| 2.3 and 3.1 Standardization and descriptors | `modelling/d1_build.py`, `platform/backend/app/pipeline/datastd.py` |
| 2.4 and 3.2 Forward model, comparison with other models, Table S4 | `modelling/d3_final.py`, `p3_select_joint.py`, `p4_lock.py`, `p5_final.py`, `p1_networks.py`, `p6_report.py`, `p7_ci.py` |
| 2.4 Contribution of the data preparation | `modelling/p11_ablation.py` |
| 2.5, 3.3 and 3.4 Inverse network and search for recipes, Table S5 | `modelling/p8_platform.py`, `p12_inverse.py`, `platform/backend/app/pipeline/optimize_v3.py` |
| 2.6 Composition and test-method checks of the platform | `platform/backend/app/m3core/`, `app/pipeline/module3.py`, `app/pipeline/vpe.py` |
| 3.2 Prediction intervals of the hybrid ensemble | `modelling/p10_planner.py` |
| 2.10 and 3.8 Web platform | `platform/` |

The platform applies the resin chemistry rules and the variable ranges learned from the reference table. The paper states that the surrogate check with its tiers (Sections 2.6, 3.5 and 3.6) and the virtual factory with the comparison of strategies for choosing tests (Sections 2.7, 2.8 and 3.7) were run as separate scripts outside the web platform. These scripts, the rule miner with density-based clustering that gave the 80 rules of Section 2.6 and the generation of the simulated factory batches (Section 2.2) are not part of this repository. The planner pages of the platform apply the 4+2 split of Section 2.8 to the hybrid ensemble and show their own closed-loop example.

## Reproducing the results

Python 3.10 was used for the results. Install the packages and place the input files in `data/` (or set `RCS_DATA_DIR`):

```
cd modelling
python -m pip install -r requirements.txt
```

Run the scripts from inside `modelling/` in the order below. Each script writes its results as `.csv` or `.npy` files into the same folder, where git ignores them. Several scripts use 30 parallel workers through joblib, so a machine with many cores is recommended.

| Step | Script | Output |
|---|---|---|
| 1 | `d1_build.py` | corrected data set of 391 formulations (`formulations_v2.csv`) and the log of every correction with its patent source |
| 2 | `s10_groups_ceiling.py` | groups of factory products with the same nominal recipe and of patent recipe families, used when whole sources are held out (`groups.npy`) |
| 3 | `d2_select.py` | screening of single models and blends on the formulations outside the test set (printed) |
| 4 | `d3_final.py` | property-wise model and the other models of the comparison under all divisions of the data (`final_v2.npy`) |
| 5 | `d4_report.py` | scores of step 4 (`results_v2.csv`) |
| 6 | `p3_select_joint.py`, `p4_lock.py` | choice of the ensemble design by cross-validation on the 340 formulations outside the test set |
| 7 | `p5_final.py` | hybrid ensemble and all other models on the fixed test set, in ten repeats of five-fold cross-validation and in the two stricter divisions (`final_v4.npy`) |
| 8 | `p1_networks.py` | repeated cross-validation of the single networks (`cv_table.csv`) |
| 9 | `p6_report.py`, `p7_ci.py` | accuracy of all models (`results_v4.csv`) and paired bootstrap intervals for the lead of the hybrid ensemble (`lead_ci.csv`) |
| 10 | `p8_platform.py` | trained forward and inverse networks and the reference table for the platform (`platform/backend/models_v4`) |
| 11 | `p10_planner.py` | calibrated intervals, next batch, closed-loop example and feedback dry run for the planner pages (`platform/backend/module4_results`) |
| 12 | `p11_ablation.py`, `p12_inverse.py` | contribution of each data preparation step and the accuracy of the inverse networks |

`common.py` loads the data and defines the splits and scores, `models.py` holds the model builders, `s7_final.py` defines the other models of the comparison and `p2_export.py` holds the network training used by the later steps. These four files are imported by the scripts above and need not be run on their own.

The result files name the models with short labels. They correspond to the names in the paper as follows.

| Label in the scripts | Name in the paper |
|---|---|
| Hybrid ensemble | Hybrid ensemble |
| Large network, Wide network, Basic network | Single network, Large, Wide and Basic |
| Deeper network | Deeper network with four hidden layers |
| GB, RF, SVR, Ridge, KNN | Gradient boosting, random forest, support vector regression, ridge regression, nearest neighbors |
| Five networks, Property-wise | Intermediate designs from the choice of the ensemble design (Section 2.4), not listed in the tables of the paper |

## Running the web platform

The platform needs Python 3.10 to 3.12 and, for the first build of the pages, Node.js 18 or newer. On Windows run `platform\run.bat`, and on Linux or macOS run `platform/run.sh`. The script builds the pages once, creates a Python environment, installs the packages and opens the platform at http://localhost:8000. FastAPI describes all routes at http://localhost:8000/docs.

For development, start the server with `uvicorn main:app --reload` inside `platform/backend` and the pages with `npm install` and `npm run dev` inside `platform/frontend`, then open http://localhost:5173.

The data standardization page works without further files. The inverse design, validation and next-experiment pages read the trained models, the reference table and the planner results, which steps 10 and 11 write from the data. The trained models are evaluated with NumPy and need no deep-learning library.

## License

The code is released under the [MIT License](LICENSE).

## Citation

The reference of the article will be added here after publication.
