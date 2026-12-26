# Tabula vs. local table engines
Test set: ICDAR 2013 table competition PDFs (67 EU/US government files, hand-made answer keys), from tabulapdf/tabula-java.

    git clone --depth 1 https://github.com/tabulapdf/tabula-java src/tabula-java
    pip install tabula-py img2table[rapidocr] rapidocr onnxruntime pdfplumber pypdfium2 reportlab rapidfuzz opencv-contrib-python
    pip install --no-deps rapid-table==0.0.8
    mkdir work && python prep.py && python run_tab.py && python run_proto.py && python final.py

Needs Java for Tabula. For Docling: `pip install docling && python run_docling.py` after prep.py (add --all for all 67).
run_docling.py has NOT been run end to end; it needs huggingface.co. It scores whole pages with automatic detection,
so compare it with the "AUTO page" line of final.py, not with the per-table columns in results.csv.

- Score: F1 on ICDAR adjacency relations, averaged per file. Scans allow small OCR typos (80% similarity); exact scores are printed too.
- messy20: the 20 files with the most merged cells, fixed before scoring.
- tab_auto: Tabula's own mode choice. tab_best: best of its three modes per table, picked using the answer key.
- Scans are simulated: 200 dpi, slight skew, blur, noise, JPEG.

To score Tablelift itself, install it (`pip install ..`) and, after the steps above, run `python evalapp.py && python evalsel.py`.
`fit.py` refits the weights behind the automatic choice using only the 47 files outside messy20.
The PDFs are not included here; they come from the tabula-java repository.
