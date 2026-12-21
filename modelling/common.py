"""Data, splits and scoring shared by all scripts of the improved forward model."""
import os, json, numpy as np, pandas as pd
from pathlib import Path
HERE=Path(__file__).resolve().parent; ROOT=HERE.parent
# Input data (not part of the repository, see data/README.md); RCS_DATA_DIR overrides the default folder
DATA=Path(os.environ.get("RCS_DATA_DIR",ROOT/"data")); BACKEND=ROOT/"platform/backend"; M3=DATA
META=json.loads((M3/"split_meta.json").read_text()); F=META["input_features_order"]; T=META["targets_order"]
D=pd.read_csv(M3/"reference_379_formulations.csv")
K=pd.read_csv(DATA/"measured_flags.csv"); assert (K.formulation_id==D.formulation_id).all()
X=D[F].to_numpy(float); Y=D[T].to_numpy(float); KN=K[["measured_"+t for t in T]].to_numpy(bool); SPLIT=K.split.to_numpy(); LIT=D.source_literature.to_numpy()==1
def r2(y,p): return 1-((y-p)**2).sum()/((y-y.mean())**2).sum()
def score(y,p,k): return np.array([r2(y[k[:,j],j],p[k[:,j],j]) for j in range(3)])
def folds(n,seed,k=5):
    from sklearn.model_selection import KFold
    return list(KFold(k,shuffle=True,random_state=seed).split(np.arange(n)))
