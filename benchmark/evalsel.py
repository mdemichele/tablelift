import sys,pickle,json,statistics as st;sys.path.insert(0,__import__('os').path.join(__import__('os').path.dirname(__import__('os').path.abspath(__file__)),'..'))
from tablelift import extract as X; from score import f1,M
Q,P=pickle.load(open('work/app.pkl','rb'))
def run(pick):
    D={}
    for k in P: 
        a=D.setdefault((k[0],k[2]),[0,0,0]);v=P[k][pick(k)];[a.__setitem__(j,a[j]+v[j]) for j in range(3)]
    return {(s,kd):round(st.mean(f1(*v) for (d,q),v in D.items() if q==kd and (d in M)==(s=='messy')),3) for s in('dev','messy') for kd in('native','scan')}
def sel(W,PR): return lambda k:min(X.METHODS,key=lambda m:sum(W[a]*b for a,b in Q[k][m][1].items())+PR[m])
if __name__=='__main__':
    for m in X.METHODS: print(m,run(lambda k:m))
    print('auto',run(sel(X.WEIGHTS,X.PRIOR)));print('oracle',run(lambda k:max(X.METHODS,key=lambda m:f1(*P[k][m]))))
    if '-v' in sys.argv:
        for k in P:
            s=sel(X.WEIGHTS,X.PRIOR)(k);b=max(X.METHODS,key=lambda m:f1(*P[k][m]))
            if k[0] not in M and k[2]=='native' and f1(*P[k][b])-f1(*P[k][s])>.08: print(k,{m:(round(f1(*P[k][m]),2),{a:round(float(b),2) for a,b in Q[k][m][1].items() if b}) for m in X.METHODS},'->',s)
