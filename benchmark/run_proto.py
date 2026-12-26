import json,pickle,time,sys,pypdfium2,pdfplumber
from common import *; from engines import *
from reportlab.pdfgen import canvas
J=json.load(open('work/items.json'));I=[i for i in J['items'] if i['doc'] in J['keep']]
S=200/72;R={};PG={};TM=[];os.makedirs('work/layer',exist_ok=True)
def layer(path,words,W,H):
    c=canvas.Canvas(path,pagesize=(W,H))
    for t,x1,y1,x2,y2 in words:
        t=t.encode('latin-1','replace').decode('latin-1');fs=max(3,(y2-y1)/S*.72);o=c.beginText();o.setFont('Helvetica',fs)
        w=c.stringWidth(t,'Helvetica',fs)
        if w>0:o.setHorizScale(100*(x2-x1)/S/w)
        o.setTextOrigin(x1/S,H-(y2-.22*(y2-y1))/S);o.textOut(t);c.drawText(o)
    c.save()
keys=sorted({(i['pdf'],i['page']) for i in I})
for n,(pdf,p) in enumerate(keys):
    its=[i for i in I if (i['pdf'],i['page'])==(pdf,p)];W,H=its[0]['W'],its[0]['H'];name=os.path.basename(pdf)[:-4]+'-%d'%p
    nat=np.array(pypdfium2.PdfDocument(pdf)[p-1].render(scale=S).to_pil().convert('RGB'))
    nw=[(w['text'],*[w[k]*S for k in('x0','top','x1','bottom')]) for w in pdfplumber.open(pdf).pages[p-1].extract_words()]
    s=time.time();sc,ang=deskew(cv2.cvtColor(cv2.imread('work/scan/'+name+'.jpg'),cv2.COLOR_BGR2RGB));ow=ocr(sc);to=time.time()-s
    lp='work/layer/'+name+'.pdf';layer(lp,ow,W,H)
    PG[(pdf,p)]=dict(native=img2t(nat,nw),scan=img2t(sc,ow))
    for i in its:
        a=[int(round(v*S)) for v in i['area']];r={}
        for kind,im,ws in(('native',nat,nw),('scan',sc,ow)):
            crop=im[a[0]:a[2],a[1]:a[3]].copy();h,w=crop.shape[:2]
            q=[(t,x1-a[1],y1-a[0],x2-a[1],y2-a[0]) for t,x1,y1,x2,y2 in ws];q=[z for z in q if 0<=(z[1]+z[3])/2<=w and 0<=(z[2]+z[4])/2<=h]
            r[kind+'_words']=q;s=time.time();r[kind+'_slanet']=slanet(crop,q);t1=time.time();r[kind+'_img2t']=img2t(crop,q);TM.append((kind,t1-s,time.time()-t1))
        r['scan_layer_auto']=tabula(lp,1,i['area']);R[(i['doc'],i['k'])]=r
    TM.append(('ocr',to,ang));print(n+1,len(keys),name,round(to,1),round(ang,1),flush=True)
    pickle.dump((R,PG,TM),open('work/proto.pkl','wb'))
