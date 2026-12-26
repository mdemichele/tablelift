import json,pickle
from concurrent.futures import ThreadPoolExecutor
from common import *
J=json.load(open('work/items.json'));I=[i for i in J['items'] if i['doc'] in J['keep']]
def f(i): return (i['doc'],i['k']),{m or 'auto':tabula(i['pdf'],i['page'],i['area'],m) for m in (None,'-t','-l')}
def g(k): return k,tabula(k[0],k[1],None,'-g')
with ThreadPoolExecutor(2) as e:
    r=dict(e.map(f,I));p=dict(e.map(g,sorted({(i['pdf'],i['page']) for i in I})))
pickle.dump((r,p),open('work/tab.pkl','wb'))
