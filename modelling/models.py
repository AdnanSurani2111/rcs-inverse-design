import os; os.environ.setdefault("OMP_NUM_THREADS","1")
import warnings; warnings.filterwarnings("ignore")
from common import *
from sklearn.preprocessing import StandardScaler as S
from sklearn.gaussian_process import GaussianProcessRegressor as GP
from sklearn.gaussian_process.kernels import RBF, Matern, WhiteKernel as W, ConstantKernel as C, DotProduct
from sklearn.ensemble import RandomForestRegressor as RF, GradientBoostingRegressor as GB, ExtraTreesRegressor as ET
from sklearn.svm import SVR; from sklearn.linear_model import Ridge; from sklearn.neighbors import KNeighborsRegressor as KNN
from sklearn.neural_network import MLPRegressor as MLP
I={f:i for i,f in enumerate(F)}
def feat(X,kind):
    if kind=="raw": return X
    r=X[:,I["resin_pct"]]; h=X[:,I["hexa_pct_of_resin"]]; a=X[:,I["additive_pct_of_resin"]]
    add=[np.log(r),a*r/100,np.log1p(a)]            # physics: strength ~ resin^0.8, additive per sand mass
    Z=np.column_stack([X]+add)
    if kind=="phys": return np.delete(Z,[I["additive_pct_of_resin"]],1)
    return Z
def std(Ztr,Zte):
    s=S().fit(Ztr); sc=np.where(Ztr.std(0)<1e-9,0,1); return s.transform(Ztr)*sc, np.clip(s.transform(Zte),-8,8)*sc
def base(name,kind,xtr,y,xte,w=None,seed=0):
    A,B=std(feat(xtr,kind),feat(xte,kind)); m,s=y.mean(),y.std(); z=(y-m)/s; d=A.shape[1]
    if name=="ridge": f=Ridge(1.0).fit(A,z,sample_weight=w)
    elif name.startswith("svr"): f=SVR(C=float(name[3:]),epsilon=.05,gamma="scale").fit(A,z,sample_weight=w)
    elif name=="knn": f=KNN(3,weights="distance").fit(A,z)
    elif name=="rf": f=RF(300,random_state=seed,max_features=.5).fit(A,z,sample_weight=w)
    elif name=="et": f=ET(300,random_state=seed,max_features=.7).fit(A,z,sample_weight=w)
    elif name=="gb": f=GB(n_estimators=300,learning_rate=.05,subsample=.7,max_depth=3,random_state=seed).fit(A,z,sample_weight=w)
    elif name.startswith("gp"):
        k={"gprbf":RBF(5.,(.3,100)),"gpm":Matern(5.,(.3,100),nu=2.5),"gpm1":Matern(5.,(.3,300),nu=1.5),"gpm0":Matern(5.,(.3,300),nu=.5)}[name.split("_")[0]]
        ker=C(1.,(1e-2,1e2))*k+W(.02,(1e-4,1.))
        if "lin" in name: ker=ker+C(.1,(1e-4,1e2))*DotProduct(1.,(1e-2,1e2))
        al=1e-8 if w is None else (1/np.maximum(w,1e-3)-1)*.05+1e-8
        f=GP(ker,alpha=al,n_restarts_optimizer=1,random_state=seed).fit(A,z)
    elif name.startswith("mlp"):
        p=np.mean([MLP((64,64),alpha=float(name[3:] or 1),max_iter=600,learning_rate_init=3e-3,batch_size=32,random_state=seed+q,early_stopping=False).fit(A,z).predict(B) for q in range(5)],0); return p*s+m
    return f.predict(B)*s+m
