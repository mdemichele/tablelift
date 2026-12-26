# Tablelift (working name)

Pull tables out of PDFs, scans included. Everything runs on your own computer.

![Tablelift showing a PDF page beside the extracted table](docs/screenshot.png)

## Install and run
Needs Python 3.10 or newer. From this folder:

    python -m venv .venv
    .venv/bin/pip install .          # Windows: .venv\Scripts\pip install .
    .venv/bin/tablelift              # Windows: .venv\Scripts\tablelift

It opens in your browser. You can also name a file: `tablelift report.pdf`. Internet is only needed for installing.

## Use
1. Open a PDF and drag a box around a table, or press **Find tables**.
2. Click a cell to see where it came from on the page. Yellow cells are ones OCR was unsure of.
3. Fix it: type to replace, Enter or double-click to edit, Shift+click to select several cells.
4. For a table that runs onto another page, select the second part, then press **Add to previous table**.
5. Save as CSV or Excel. In CSV, a merged cell's text goes in its top-left position.
   CSV keeps text exactly as it appears, so for PDFs you don't trust, prefer Excel: it never stores text as a formula.

If the layout is wrong, try another **Method**. **Read as scan** ignores the PDF's own text, for files where it is garbled.

## How it works
`document.py` renders pages and gets words (the PDF's text, or RapidOCR). `extract.py` finds the structure three ways
(SLANet, img2table, text alignment) and picks the most consistent. `server.py` is a Flask app bound to 127.0.0.1.

## Accuracy
Scores out of 100 (F1 on cell neighbours) on the 20 most complex PDFs of the ICDAR 2013 table set, with the table area already selected:

| | Original PDFs | Simulated scans |
|---|---|---|
| Tabula 1.0.5 engine, default mode | 55 | 51 (with OCR text added) |
| Tabula 1.0.5 engine, best mode per table | 66 | not tested |
| Tablelift, automatic | 94 | 93 |

The automatic choice was tuned on the other 47 files. On those, Tabula's best mode per table scored 87. Code and caveats are in [benchmark](benchmark/).

## Status
Early version, tested only on Linux with Chrome. OCR mistakes are not always flagged, so check important numbers.

## Licenses
The app code is MIT. The bundled SLANet model is Apache 2.0, see `tablelift/model/NOTICE.txt`.
