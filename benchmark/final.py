from score import *
import csv,re
S=table();Sx=table(False);names=['tab_auto','tab_best','native_slanet','native_img2t','scan_ocr+tabula','scan_slanet','scan_img2t']
def mean(D,sel): 
    v=[x for d,x in D.items() if sel(d)];return sum(v)/len(v)
print('exact-match scans:',{n:round(mean(bydoc(Sx,n),lambda d:d in M),3) for n in names if 'scan' in n})
# lenient: only numeric left-right neighbours (unaffected by wrapped text lines)
num=lambda c:Counter({k:v for k,v in relations(c).items() if k[2]=='H' and re.search(r'\d',k[0]) and re.search(r'\d',k[1])})
L={}
for i in I:
    g=num(i['cells']);d=preds(i)
    if sum(g.values())<3: continue
    v={n:score(g,num(c),n.startswith('scan')) for n,c in d.items()};v['tab_best']=max((v[n] for n in('tab_auto','tab_stream','tab_lattice')),key=lambda x:f1(*x));L[(i['doc'],i['k'])]=v
for lab,sel in(('messy',lambda d:d in M),('other',lambda d:d not in M)):
    print('numeric-only',lab,len({k[0] for k in L if sel(k[0])}),{n:round(mean(bydoc(L,n),sel),3) for n in names})
for lab,sel in(('messy',lambda d:d in M),('all',lambda d:True)):
    rs=[v for k,v in S.items() if sel(k[0])]
    print(lab,'tables',len(rs),'>=0.95:',{n:sum(f1(*v[n])>=.95 for v in rs) for n in names})
    print('  oracle(slanet,img2t) native',round(mean({d:0 for d in[]} or bydoc({k:{'o':max(v['native_slanet'],v['native_img2t'],key=lambda x:f1(*x))} for k,v in S.items()},'o'),sel),3))
A={n:bydoc(S,n) for n in names}
print('messy: slanet beats tab_auto',sum(A['native_slanet'][d]>A['tab_auto'][d]+.005 for d in M),'beats tab_best',sum(A['native_slanet'][d]>A['tab_best'][d]+.005 for d in M))
print('all docs where tab_best wins by >.05:',{d:(round(A['tab_best'][d],2),round(A['native_slanet'][d],2)) for d in A['tab_best'] if A['tab_best'][d]>A['native_slanet'][d]+.05})
# automatic, whole page
P={}
for (pdf,p),v in PG.items():
    its=[i for i in I if (i['pdf'],i['page'])==(pdf,p)];g=sum((relations(i['cells']) for i in its),Counter());o=P.setdefault(its[0]['doc'],{'tab':[0,0,0],'img2t':[0,0,0],'scan':[0,0,0]})
    for n,ts in(('tab',TP[(pdf,p)]),('img2t',v['native']),('scan',v['scan'])):
        s=score(g,sum((relations(t) for t in ts),Counter()),n=='scan');[o[n].__setitem__(j,o[n][j]+s[j]) for j in range(3)]
print('AUTO page messy',{n:round(sum(f1(*P[d][n]) for d in M)/20,3) for n in('tab','img2t','scan')},'other',{n:round(sum(f1(*P[d][n]) for d in P if d not in M)/47,3) for n in('tab','img2t','scan')})
o=[t[1] for t in TM if t[0]=='ocr'];s=[t[1] for t in TM if t[0]=='native'];print('sec/page ocr',st.mean(o),'slanet/table',st.mean(s))
w=csv.writer(open('work/results.csv','w'));w.writerow(['file','messy20']+names)
for d in sorted(A['tab_auto'],key=lambda d:(d not in M,d)): w.writerow([d,d in M]+[round(A[n][d],3) for n in names])
