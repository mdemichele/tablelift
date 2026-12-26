import numpy as np,pickle,statistics as st,sys
sys.path.insert(0,__import__('os').path.join(__import__('os').path.dirname(__import__('os').path.abspath(__file__)),'..'))
from tablelift import extract as X; from score import f1,M
Q,P=pickle.load(open('work/app.pkl','rb'));K=list(Q);F=[k for k in X.WEIGHTS if k!='empty'];ms=X.METHODS
A=np.array([[[Q[k][m][1].get(f,0) for f in F] for m in ms] for k in K]);E=np.array([['empty' in Q[k][m][1] for m in ms] for k in K])*9.
H=np.array([[P[k][m] for m in ms] for k in K],float);docs=sorted({(k[0],k[2]) for k in K});di=np.array([docs.index((k[0],k[2])) for k in K])
def val(w,mask):
    c=(A@w[:len(F)]+E+w[len(F):]).argmin(1);h=H[np.arange(len(K)),c];D=np.zeros((len(docs),3));np.add.at(D,di,h)
    f=2*D[:,0]/np.maximum(1,D[:,1]+D[:,2]);return f[mask].mean()
dev=np.array([d not in M for d,_ in docs]);rng=np.random.default_rng(0)
def fit(mask,n=2500):
    best=None
    for s in range(3):
        w=np.concatenate([rng.uniform(0,2,len(F)),[0,.05,.1]]);v=val(w,mask)
        for i in range(n):
            q=w.copy();j=rng.integers(len(w));q[j]=max(0,q[j]+rng.normal(0,.5 if j<len(F) else .1));u=val(q,mask)-.0002*q.sum()
            if u>=v:w,v=q,u
        if best is None or v>best[1]:best=(w,v)
    return best[0]
names=np.array([d for d,_ in docs]);fold={d:i%5 for i,d in enumerate(sorted({d for d,_ in docs if d not in M}))}
cv=[];
for f in range(5):
    te=np.array([fold.get(d,-1)==f for d in names]);w=fit(dev&~te);cv.append(val(w,te)*te.sum())
print('5-fold CV on dev:',round(sum(cv)/dev.sum(),3),' ai alone:',round(val(np.r_[np.zeros(len(F)),0,9,9],dev),3))
w=fit(dev);print('dev fit',round(val(w,dev),3));print({k:round(float(v),2) for k,v in zip(F,w)},{m:round(float(v),2) for m,v in zip(ms,w[len(F):])})
pickle.dump(w,open('work/w.pkl','wb'))
kind=np.array([k for _,k in docs]);print('HELD-OUT messy: native',round(val(w,~dev&(kind=='native')),3),'scan',round(val(w,~dev&(kind=='scan')),3),'| dev native',round(val(w,dev&(kind=='native')),3),'scan',round(val(w,dev&(kind=='scan')),3))
