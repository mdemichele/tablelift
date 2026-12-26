import sys,types,re,numpy as np,cv2,logging
m=types.ModuleType('rapidocr_onnxruntime');m.RapidOCR=object;sys.modules['rapidocr_onnxruntime']=m
from rapid_table.table_structure import TableStructurer
import rapid_table,os
SL=TableStructurer(os.path.dirname(rapid_table.__file__)+'/models/en_ppstructure_mobile_v2_SLANet.onnx')
from img2table.tables.extractor import TableExtractor
from rapidocr import RapidOCR
logging.getLogger('RapidOCR').setLevel(logging.ERROR)
_o=None
def ocr(img):
    global _o
    if _o is None:_o=RapidOCR()
    r=_o(img,return_word_box=True,return_single_char_box=False);W=[]
    for line in (r.word_results or []):
        for t,s,b in line:
            b=np.array(b); W.append((t,*b.min(0).tolist(),*b.max(0).tolist()))
    return W
def text_in(ws):
    ws=sorted(ws,key=lambda w:(w[2]+w[4])/2);lines=[]
    for w in ws:
        cy=(w[2]+w[4])/2
        if lines and cy-lines[-1][0]<.5*(w[4]-w[2]): lines[-1][1].append(w)
        else: lines.append([cy,[w]])
    return ' '.join(w[0] for _,l in lines for w in sorted(l,key=lambda w:w[1]))
def fill(boxes,words):
    """boxes: (r0,r1,c0,c1,x1,y1,x2,y2); each word goes to one cell: containing, else nearest."""
    if not boxes: return []
    B=np.array([b[4:] for b in boxes],float);A=[[] for _ in boxes]
    for w in words:
        cx,cy=(w[1]+w[3])/2,(w[2]+w[4])/2
        d=np.maximum(np.maximum(B[:,0]-cx,cx-B[:,2]),0)+2*np.maximum(np.maximum(B[:,1]-cy,cy-B[:,3]),0)
        A[int(d.argmin())].append(w)
    return [(*b[:4],text_in(a)) for b,a in zip(boxes,A)]
def slanet(img,words):
    (tok,bb),_=SL(img);bb=np.array(bb).reshape(len(bb),-1) if len(bb) else []
    occ=set();r=-1;c=0;i=0;out=[];rs=cs=1
    for t in tok:
        if t=='<tr>': r+=1;c=0
        m=re.search(r'rowspan="?(\d+)',t); rs=int(m[1]) if m else rs
        m=re.search(r'colspan="?(\d+)',t); cs=int(m[1]) if m else cs
        if '</td>' in t:
            while (r,c) in occ:c+=1
            if i<len(bb):
                b=bb[i]; b=(b[0::2].min(),b[1::2].min(),b[0::2].max(),b[1::2].max())
                out.append((r,r+rs-1,c,c+cs-1,*b))
            for a in range(rs):
                for k in range(cs):occ.add((r+a,c+k))
            c+=cs;i+=1;rs=cs=1
    return fill(out,words)
def img2t(img,words):
    """all tables found on the image, as cell lists"""
    try: T=TableExtractor(img=img).extract_tables(implicit_rows=False,implicit_columns=False,borderless_tables=True)
    except Exception: return []
    res=[]
    for t in T:
        d={}
        for i,row in enumerate(t.rows):
            for j,c in enumerate(row.cells):
                k=(c.x1,c.y1,c.x2,c.y2);e=d.get(k)
                d[k]=(min(e[0],i),max(e[1],i),min(e[2],j),max(e[3],j)) if e else (i,i,j,j)
        bx=[(*v,*k) for k,v in d.items()]
        x1,y1,x2,y2=min(b[4] for b in bx),min(b[5] for b in bx),max(b[6] for b in bx),max(b[7] for b in bx)
        res.append(fill(bx,[w for w in words if x1<=(w[1]+w[3])/2<=x2 and y1<=(w[2]+w[4])/2<=y2]))
    return res
def deskew(img):
    g=255-(img if img.ndim==2 else cv2.cvtColor(img,cv2.COLOR_RGB2GRAY));s=cv2.resize(g,None,fx=.5,fy=.5,interpolation=cv2.INTER_AREA);h,w=s.shape
    f=lambda a:float((np.diff(cv2.warpAffine(s,cv2.getRotationMatrix2D((w/2,h/2),a,1),(w,h)).sum(1,dtype=np.float64))**2).sum())
    a=max(np.arange(-1.5,1.51,.1),key=f); h,w=img.shape[:2]
    return cv2.warpAffine(img,cv2.getRotationMatrix2D((w/2,h/2),a,1),(w,h),flags=cv2.INTER_CUBIC,borderValue=(255,)*3),a
