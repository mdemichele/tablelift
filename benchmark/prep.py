import json,pypdfium2,pdfplumber,cv2,numpy as np,zlib
from common import *
D=docs();items=[];bad=[]
for d,b in D.items():
    pdf=pdfpath(d,b)
    if not pdf: print('no pdf for',d);continue
    P=pdfplumber.open(pdf);raw=pypdfium2.PdfDocument(pdf)
    for k,t in enumerate(load(b)):
        pg=P.pages[t['page']-1];W,H=float(pg.width),float(pg.height);x1,y1,x2,y2=t['bbox']
        a=[x1,y1,x2,y2] if raw[t['page']-1].get_rotation()==90 else [H-y2,x1,H-y1,x2]
        if raw[t['page']-1].get_rotation()==90: a=[x1,W-y2,x2,W-y1]
        a=[max(0,a[0]-PAD),max(0,a[1]-PAD),min(H,a[2]+PAD),min(W,a[3]+PAD)]
        ws=[w['text'] for w in pg.crop((a[1],a[0],a[3],a[2])).extract_words()]
        g=set(norm(''.join(c[4] for c in t['cells'])));gt=norm(''.join(c[4] for c in t['cells']));pr=norm(''.join(ws))
        cov=len(pr)/max(1,len(gt))
        if not .9<cov<1.1: bad.append((d,k,t['page'],round(cov,2)))
        items.append(dict(doc=d,k=k,pdf=pdf,page=t['page'],area=a,cells=t['cells'],W=W,H=H))
print(len(items),'regions; text-coverage outliers:',bad)
rank=[];seen=set()
for d in sorted(D,key=lambda d:(-sum(c[0]!=c[1] or c[2]!=c[3] for i in items if i['doc']==d for c in i['cells']),-sum(len(i['cells']) for i in items if i['doc']==d))):
    s=re.sub('[ab]$','',d)
    if s not in seen: seen.add(s);rank.append(d)
json.dump(dict(items=items,messy=rank[:20],keep=rank),open('work/items.json','w'));print('MESSY20',rank[:20],'\nunique docs',len(rank))
os.makedirs('work/scan',exist_ok=True)
for pdf,p in sorted({(i['pdf'],i['page']) for i in items if i['doc'] in rank}):
    img=np.array(pypdfium2.PdfDocument(pdf)[p-1].render(scale=200/72).to_pil().convert('L'));h,w=img.shape
    n=os.path.basename(pdf)[:-4]+'-%d'%p;rs=np.random.RandomState(zlib.crc32(n.encode()));ang=rs.uniform(-.7,.7)
    img=cv2.warpAffine(img,cv2.getRotationMatrix2D((w/2,h/2),ang,1),(w,h),borderValue=250)
    img=cv2.GaussianBlur(img,(0,0),.7);nz=np.zeros((h,w),np.int16);cv2.setRNGSeed(int(rs.randint(1e6)));cv2.randn(nz,0,7)
    img=np.clip(img.astype(np.int16)+nz,0,255).astype(np.uint8);cv2.imwrite('work/scan/'+n+'.jpg',img,[1,55])
