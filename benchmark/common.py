import glob,os,re,unicodedata,json,subprocess,xml.etree.ElementTree as ET
from collections import Counter
from rapidfuzz import fuzz
from rapidfuzz.distance import Levenshtein
ROOT=os.path.dirname(os.path.abspath(__file__))+'/'
DATA=ROOT+'src/tabula-java/src/test/resources/technology/tabula/icdar2013-dataset/'
import tabula as _t; JAR=glob.glob(os.path.dirname(_t.__file__)+'/tabula-*.jar')[0]
PAD=1
def docs():
    return {os.path.basename(f)[:-8]:f[:-8] for f in sorted(glob.glob(DATA+'*/*-str.xml'))}
def load(base):
    """One entry per hand-labelled table region: page, bbox (PDF points, bottom-left origin), cells."""
    out=[]
    for t in ET.parse(base+'-str.xml').getroot().findall('table'):
        for r in t.findall('region'):
            cells=[];bb=[]
            for c in r.findall('cell'):
                b=c.find('bounding-box')
                try: bb.append([float(b.get(k)) for k in('x1','y1','x2','y2')])
                except (AttributeError,ValueError): pass  # one key has a typo ('26ß')
                sr,sc=int(c.get('start-row')),int(c.get('start-col'))
                cells.append((sr,int(c.get('end-row') or sr),sc,int(c.get('end-col') or sc),c.findtext('content') or ''))
            out.append(dict(page=int(r.get('page')),cells=cells,bbox=[min(b[0] for b in bb),min(b[1] for b in bb),max(b[2] for b in bb),max(b[3] for b in bb)]))
    return out
def pdfpath(doc,base):
    p=base+'.pdf'
    if os.path.exists(p): return p
    q=glob.glob(re.sub(r'[ab]$','',base)+'*.pdf'); return q[0] if q else None
def norm(s):
    s=unicodedata.normalize('NFKC',s or '').casefold()
    s=re.sub(r'[\u2010-\u2015\u2212]','-',s); s=re.sub('[\u2018\u2019`]',"'",s); s=re.sub('[\u201c\u201d]','"',s)
    s=re.sub(r'([.\-_=])(\s*\1){3,}','',s) # leader dots and dashed rules
    return re.sub(r'\s+','',s)
def relations(cells):
    """ICDAR-2013 adjacency relations: nearest non-blank neighbour right and below."""
    g={};cs=[(a,b,c,d,norm(t)) for a,b,c,d,t in cells]; cs=[c for c in cs if c[4]]
    for i,c in enumerate(cs):
        for r in range(c[0],c[1]+1):
            for k in range(c[2],c[3]+1): g[(r,k)]=i
    if not cs: return Counter()
    R=max(c[1] for c in cs);C=max(c[3] for c in cs);rel=set()
    for i,c in enumerate(cs):
        for r in range(c[0],c[1]+1):
            for k in range(c[3]+1,C+1):
                if (r,k) in g: rel.add((i,g[(r,k)],'H'));break
        for k in range(c[2],c[3]+1):
            for r in range(c[1]+1,R+1):
                if (r,k) in g: rel.add((i,g[(r,k)],'V'));break
    return Counter((cs[a][4],cs[b][4],d) for a,b,d in rel)
def score(gt,pred,fuzzy=False):
    hit=sum((gt&pred).values())
    if fuzzy:
        a=list((gt-pred).elements());b=list((pred-gt).elements())
        for x in a:
            for j,y in enumerate(b):
                if y and x[2]==y[2] and Levenshtein.normalized_similarity(x[0],y[0])>=.8 and Levenshtein.normalized_similarity(x[1],y[1])>=.8:
                    hit+=1;b[j]=None;break
    return hit,sum(gt.values()),sum(pred.values())
def grid(rows): return [(i,i,j,j,t) for i,r in enumerate(rows) for j,t in enumerate(r)]
def tabula(pdf,page,area=None,mode=None):
    cmd=['java','-Xmx1g','-jar',JAR,'-p',str(page),'-f','JSON']
    if mode: cmd.append(mode)
    if area: cmd+=['-a',','.join('%.1f'%v for v in area)]
    r=subprocess.run(cmd+[pdf],capture_output=True,text=True,timeout=180)
    try: return [grid([[c['text'] for c in row] for row in t['data']]) for t in json.loads(r.stdout)]
    except Exception: return []
