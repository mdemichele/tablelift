import json,pickle,statistics as st
from common import *
J=json.load(open('work/items.json'));I=[i for i in J['items'] if i['doc'] in J['keep']];M=set(J['messy'])
T,TP=pickle.load(open('work/tab.pkl','rb'));R,PG,TM=pickle.load(open('work/proto.pkl','rb'))
def big(ts): return max(ts,key=lambda t:sum(bool(c[4].strip()) for c in t)) if ts else []
def f1(h,g,p): return 2*h/(g+p) if g+p else 0.
def preds(i):
    k=(i['doc'],i['k']);r=R.get(k)
    if not r: return None
    t=T[k];d={'tab_auto':big(t['auto']),'tab_stream':big(t['-t']),'tab_lattice':big(t['-l'])}
    for a in('native','scan'): d[a+'_slanet']=r[a+'_slanet'];d[a+'_img2t']=big(r[a+'_img2t'])
    d['scan_ocr+tabula']=big(r['scan_layer_auto']);return d
def table(fz=True):
    S={}
    for i in I:
        d=preds(i)
        if not d: continue
        gt=relations(i['cells']);S[(i['doc'],i['k'])]={n:score(gt,relations(c),fz and n.startswith('scan')) for n,c in d.items()}
        S[(i['doc'],i['k'])]['tab_best']=max((S[(i['doc'],i['k'])][n] for n in('tab_auto','tab_stream','tab_lattice')),key=lambda x:f1(*x))
    return S
def bydoc(S,n):
    D={}
    for (d,k),v in S.items(): a=D.setdefault(d,[0,0,0]);[a.__setitem__(j,a[j]+v[n][j]) for j in range(3)]
    return {d:f1(*v) for d,v in D.items()}
if __name__=='__main__':
    S=table();print(len(S),'regions')
    for n in next(iter(S.values())):
        D=bydoc(S,n);m=[v for d,v in D.items() if d in M];o=[v for d,v in D.items() if d not in M]
        print(f"{n:18s} messy20 {st.mean(m or [0]):.3f} (n={len(m)})  other {st.mean(o or [0]):.3f} (n={len(o)}) ")
