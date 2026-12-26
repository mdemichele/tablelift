"""Score Docling on the same tables. UNTESTED END TO END: needs huggingface.co for its models."""
import json,sys
from common import *
from docling.document_converter import DocumentConverter
J=json.load(open('work/items.json'));M=J['messy'];I=[i for i in J['items'] if i['doc'] in (J['keep'] if '--all' in sys.argv else M)]
conv=DocumentConverter();D={}
for pdf,p in sorted({(i['pdf'],i['page']) for i in I}):
    doc=conv.convert(pdf,page_range=(p,p)).document
    T=[[(c.start_row_offset_idx,c.end_row_offset_idx-1,c.start_col_offset_idx,c.end_col_offset_idx-1,c.text) for c in t.data.table_cells] for t in doc.tables]
    its=[i for i in I if (i['pdf'],i['page'])==(pdf,p)]
    s=score(sum((relations(i['cells']) for i in its),Counter()),sum((relations(t) for t in T),Counter()))
    a=D.setdefault(its[0]['doc'],[0,0,0]);[a.__setitem__(j,a[j]+s[j]) for j in range(3)]
for d,(h,g,p) in D.items(): print(d,round(2*h/(g+p) if g+p else 0,3))
print('MEAN',sum(2*h/(g+p) if g+p else 0 for h,g,p in D.values())/len(D))
