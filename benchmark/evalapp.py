import sys,pickle,statistics as st,pypdfium2,cv2;sys.path.insert(0,__import__('os').path.join(__import__('os').path.dirname(__import__('os').path.abspath(__file__)),'..'))
from score import *; from tablelift import extract as X; from engines import deskew
import numpy as np,os,logging
S=200/72;Q={};im={}
for i in I:
    r=R[(i['doc'],i['k'])];a=[int(round(v*S)) for v in i['area']];n=os.path.basename(i['pdf'])[:-4]+'-%d'%i['page']
    if n not in im:
        im={n:(np.array(pypdfium2.PdfDocument(i['pdf'])[i['page']-1].render(scale=S).to_pil().convert('RGB')),deskew(cv2.cvtColor(cv2.imread('work/scan/'+n+'.jpg'),cv2.COLOR_BGR2RGB))[0])}
    for kind,g in zip(('native','scan'),im[n]):
        w=[(*x,1.0) for x in r[kind+'_words']];c=g[a[0]:a[2],a[1]:a[3]].copy()
        o={m:getattr(X,m)(c,w) for m in X.METHODS};F=X.all_faults(o,w);Q[(i['doc'],i['k'],kind)]={m:([(e['r'],e['r']+e['rs']-1,e['c'],e['c']+e['cs']-1,e['text']) for e in v],F[m]) for m,v in o.items()}
GT={(i['doc'],i['k']):relations(i['cells']) for i in I}
P={k:{m:score(GT[k[:2]],relations(v[0]),k[2]=='scan') for m,v in q.items()} for k,q in Q.items()}
pickle.dump((Q,P),open('work/app.pkl','wb'))
