"""Local web server. It only listens on this computer and never contacts any other."""
import io
import re
import secrets
import threading
import zipfile

import cv2
from flask import Flask, Response, jsonify, request, send_from_directory

from . import export, extract
from .document import Document, NeedsPassword

app = Flask(__name__, static_folder=None)
app.config["MAX_CONTENT_LENGTH"] = 500 * 1024 * 1024
docs = {}
docs_lock = threading.Lock()
MAX_DOCS = 5


class Problem(Exception):
    def __init__(self, text, code=400):
        super().__init__(text)
        self.code = code


@app.errorhandler(Problem)
def problem(e):
    return jsonify(error=str(e)), e.code


@app.errorhandler(500)
def crash(e):
    return jsonify(error="Something went wrong while reading this page. Details are in the terminal window."), 500


@app.before_request
def only_this_computer():
    """Block other websites from reaching the app through the browser."""
    if request.host.rsplit(":", 1)[0] not in ("127.0.0.1", "localhost"):
        return jsonify(error="not allowed"), 403
    if request.method == "POST" and request.headers.get("X-Tablelift") != "1":
        return jsonify(error="not allowed"), 403


@app.after_request
def headers(r):
    r.headers["Cache-Control"] = "no-store"
    r.headers["X-Content-Type-Options"] = "nosniff"
    r.headers["Content-Security-Policy"] = "default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; frame-ancestors 'none'"
    return r


@app.get("/")
def home():
    return send_from_directory(app.root_path + "/static", "index.html")


@app.get("/static/<path:name>")
def static_file(name):
    return send_from_directory(app.root_path + "/static", name)


def add(data, name, password=None):
    d = Document(data, name, password)
    key = secrets.token_urlsafe(9)
    with docs_lock:
        docs[key] = d
        while len(docs) > MAX_DOCS:
            docs.pop(next(iter(docs)))
    return dict(id=key, name=name, pages=d.pages)


@app.post("/api/open")
def open_pdf():
    f = request.files.get("file")
    if not f:
        raise Problem("No file was received.")
    try:
        return jsonify(add(f.read(), f.filename or "document.pdf", request.form.get("password") or None))
    except NeedsPassword:
        return jsonify(error="wrong password" if request.form.get("password") else "password", password=True), 401
    except ValueError as e:
        raise Problem(str(e))


@app.get("/api/recent")
def recent():
    """The file named on the command line, if any."""
    with docs_lock:
        return jsonify([dict(id=k, name=d.name, pages=d.pages) for k, d in list(docs.items())[-1:]])


def target(args):
    d = docs.get(args.get("id"))
    if not d:
        raise Problem("This PDF is no longer open. Please open it again.", 404)
    try:
        n, turn = int(args.get("page", 0)), int(args.get("turn", 0))
    except (TypeError, ValueError):
        raise Problem("Bad page number.")
    if not 0 <= n < d.pages:
        raise Problem("Bad page number.")
    return d, n, turn, str(args.get("ocr", "")).lower() in ("1", "true")


@app.get("/api/page.png")
def page_image():
    d, n, turn, ocr = target(request.args)
    ok, buf = cv2.imencode(".png", cv2.cvtColor(d.page(n, turn, ocr)["img"], cv2.COLOR_RGB2BGR), [cv2.IMWRITE_PNG_COMPRESSION, 1])
    return Response(buf.tobytes(), mimetype="image/png")


@app.get("/api/page")
def page_info():
    d, n, turn, ocr = target(request.args)
    p = d.page(n, turn, ocr)
    return jsonify(w=p["img"].shape[1], h=p["img"].shape[0], scanned=p["scanned"])


@app.post("/api/detect")
def detect():
    a = request.get_json()
    d, n, turn, ocr = target(a)
    words = d.words(n, turn, ocr)
    return jsonify(areas=[[float(v) for v in b] for b in extract.detect(d.page(n, turn, ocr)["img"], words)])


@app.post("/api/extract")
def run():
    a = request.get_json()
    d, n, turn, ocr = target(a)
    p = d.page(n, turn, ocr)
    h, w = p["img"].shape[:2]
    try:
        x1, y1, x2, y2 = (int(round(float(v))) for v in a["area"])
    except (KeyError, TypeError, ValueError):
        raise Problem("Bad selection.")
    x1, y1, x2, y2 = max(0, x1), max(0, y1), min(w, x2), min(h, y2)
    if x2 - x1 < 20 or y2 - y1 < 10:
        raise Problem("That selection is too small.")
    method = a.get("method", "auto")
    if method != "auto" and method not in extract.METHODS:
        raise Problem("Unknown method.")
    words = [(t, l - x1, o - y1, r - x1, b - y1, c) for t, l, o, r, b, c in d.words(n, turn, ocr)
             if x1 <= (l + r) / 2 <= x2 and y1 <= (o + b) / 2 <= y2]
    if not words:
        raise Problem("No text was found in that selection.")
    used, cells = extract.extract(p["img"][y1:y2, x1:x2].copy(), words, method)
    if not cells:
        raise Problem("No table was found this way. Try another method.")
    cells = tidy(cells)
    for c in cells:
        b = c["box"]
        c["box"] = [round(float(v), 1) for v in (b[0] + x1, b[1] + y1, b[2] + x1, b[3] + y1)]
        c["conf"] = round(c["conf"], 3)
    return jsonify(method=used, scanned=p["scanned"], cells=cells,
                   rows=max(c["r"] + c["rs"] for c in cells), cols=max(c["c"] + c["cs"] for c in cells))


def tidy(cells):
    """Remove fully empty rows and columns, resolve overlaps and fill holes, so the result is a proper grid."""
    for pos, span in (("r", "rs"), ("c", "cs")):
        size = max(c[pos] + c[span] for c in cells)
        keep = [any(c["text"] and c[pos] <= k < c[pos] + c[span] for c in cells) for k in range(size)]
        new = [sum(keep[:k]) for k in range(size + 1)]
        out = []
        for c in cells:
            a, b = new[c[pos]], new[c[pos] + c[span]]
            if b > a:
                out.append({**c, pos: a, span: b - a})
        cells = out
    rows, cols = max(c["r"] + c["rs"] for c in cells), max(c["c"] + c["cs"] for c in cells)
    taken, out = {}, []
    for c in sorted(cells, key=lambda c: (not c["text"], c["r"], c["c"])):
        spots = [(r, k) for r in range(c["r"], c["r"] + c["rs"]) for k in range(c["c"], c["c"] + c["cs"])]
        clash = [taken[s] for s in spots if s in taken]
        if clash:
            if not c["text"]:
                continue
            if (c["r"], c["c"]) in taken:  # keep the text rather than lose it
                clash[0]["text"] = (clash[0]["text"] + "\n" + c["text"]).strip()
                continue
            c = {**c, "rs": 1, "cs": 1}
            spots = [(c["r"], c["c"])]
        out.append(c)
        taken.update((s, c) for s in spots)
    for r in range(rows):
        for k in range(cols):
            if (r, k) not in taken:
                out.append(dict(r=r, c=k, rs=1, cs=1, text="", box=[0, 0, 0, 0], conf=1.0))
    return sorted(out, key=lambda c: (c["r"], c["c"]))


@app.post("/api/export")
def save():
    a = request.get_json()
    tables, kind = a.get("tables") or [], a.get("kind")
    if not tables:
        raise Problem("There is no table to export.")
    name = re.sub(r"[^\w .-]", "_", re.sub(r"\.pdf$", "", a.get("name") or "tables", flags=re.I)) or "tables"
    if kind == "xlsx":
        data, mime, ext = export.to_xlsx(tables, a.get("numbers", True)), "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", "xlsx"
    elif len(tables) == 1:
        data, mime, ext = export.to_csv(tables[0]), "text/csv", "csv"
    else:
        f = io.BytesIO()
        with zipfile.ZipFile(f, "w", zipfile.ZIP_DEFLATED) as z:
            for i, t in enumerate(tables):
                z.writestr(f"{name} table {i + 1}.csv", export.to_csv(t))
        data, mime, ext = f.getvalue(), "application/zip", "zip"
    r = Response(data, mimetype=mime)
    r.headers["X-Filename"] = (name + "." + ext).encode("ascii", "replace").decode().replace("?", "_")
    return r
