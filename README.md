# Inverse design of resin-coated foundry sand

This repository holds the code of the study *Inverse design of resin-coated foundry sand with a hybrid neural ensemble, rule-gated recipe validation and uncertainty-guided test selection*. It contains the modelling pipeline behind the results of the paper and the web platform that puts the models to use in the laboratory. The formulation data of the producer are confidential and are not part of the repository (see [data/README.md](data/README.md)).

## What the code does

- **Hybrid ensemble (forward model).** Five networks of size 34-64-64-3 predict bending strength, loss on ignition (LOI) and AFS grain fineness number (GFN) from 34 recipe and process inputs, and their outputs are averaged. For bending strength the average is combined with a ridge regression. Training uses only the property values that were measured.
- **Inverse design.** Inverse networks and a multi-start search propose recipes for a requested set of properties. Every proposal passes a rule gate that checks resin chemistry, hexa use and the ranges of the data before it is shown.
- **Validation protocol.** For each proposed recipe the platform drafts a test protocol and maps each property to candidate KS, ISO, ASTM and AFS methods.
- **Uncertainty and test planning.** Normalized conformal prediction turns the spread of the ensemble members into intervals. A batch planner picks four recipes by probability of meeting the request and two by uncertainty, with local penalization so that the six recipes differ. A simulated closed loop compares the strategies, and a dry run checks the feedback import.

## Repository layout

```
data/                   description of the input files (no data)
modelling/              scripts of the study (Python)
platform/
  backend/              FastAPI server with the four modules and the dashboard
    app/core            sessions, schema and labels
    app/pipeline        data standardization, inverse design, protocol engine
    app/m3core          rule gate, recipe review and export
    app/routes          REST end points
    vpe_data/           catalog of test standards used by the protocol engine
    tools/m4_figures.py redraws the planner figures (needs matplotlib)
  frontend/             React and TypeScript interface (Vite, Tailwind CSS)
  run.bat, run.sh       build the interface, install the packages and start the server
```

## Reproducing the results

Python 3.10 was used for the paper. Install the packages and place the input files in `data/` (or set `RCS_DATA_DIR`):

```
cd modelling
python -m pip install -r requirements.txt
```

Run the scripts from inside `modelling/` in the order below. Each script writes its results as `.csv` or `.npy` files into the same folder, where git ignores them. Several scripts use 30 parallel workers through joblib, so a machine with many cores is recommended.

| Step | Script | Output |
|---|---|---|
| 1 | `d1_build.py` | corrected data set of 391 formulations (`formulations_v2.csv`) and the log of every correction with its patent source |
| 2 | `s10_groups_ceiling.py` | groups of factory products with the same nominal recipe and of patent recipe families, used when whole sources are held out (`groups.npy`) |
| 3 | `d2_select.py` | screening of single models and blends on the non-test rows (printed) |
| 4 | `d3_final.py` | property-wise model and the baselines (ridge, SVR, KNN, RF, GB and the earlier network) under all divisions (`final_v2.npy`) |
| 5 | `d4_report.py` | scores of step 4 (`results_v2.csv`) |
| 6 | `p3_select_joint.py`, `p4_lock.py` | choice of the hybrid design on the non-test rows only |
| 7 | `p5_final.py` | hybrid ensemble and all other models on the fixed test rows, 10 x 5-fold cross-validation and the two grouped divisions (`final_v4.npy`) |
| 8 | `p1_networks.py` | repeated cross-validation of the three single networks (`cv_table.csv`) |
| 9 | `p6_report.py`, `p7_ci.py` | accuracy tables (`results_v4.csv`) and paired bootstrap intervals of the lead of the hybrid ensemble (`lead_ci.csv`) |
| 10 | `p8_platform.py` | trained models for the platform (`platform/backend/models_v4`) |
| 11 | `p10_planner.py` | intervals, next test batch, simulated closed loop and feedback dry run (`platform/backend/module4_results`) |
| 12 | `p11_ablation.py`, `p12_inverse.py` | contribution of each data preparation step and the scores of the inverse networks |

`common.py` loads the data and defines the splits and scores, `models.py` holds the model builders, `s7_final.py` defines the baseline models and `p2_export.py` holds the network training used by the later steps. These four files are imported by the scripts above and need not be run on their own.

## Running the web platform

The platform needs Python 3.10 to 3.12 and, for the first build of the interface, Node.js 18 or newer. On Windows run `platform\run.bat`, and on Linux or macOS run `platform/run.sh`. The script builds the interface once, creates a Python environment, installs the packages and opens the platform at http://localhost:8000. The REST interface is documented at http://localhost:8000/docs.

For development, start the backend with `uvicorn main:app --reload` inside `platform/backend` and the interface with `npm install` and `npm run dev` inside `platform/frontend`, then open http://localhost:5173.

The data standardization and validation protocol modules work without further files. The reverse design module and the planner pages read the trained models and the planner results, which steps 10 and 11 of the pipeline write from the data.

## License

The code is released under the [MIT License](LICENSE).

## Citation

The reference of the article will be added here after publication.
