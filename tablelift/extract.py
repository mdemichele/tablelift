"""Turn an image crop plus positioned words into a table.

Words are (text, x1, y1, x2, y2, confidence) in crop pixels.
Tables are lists of cells: dict(r, c, rs, cs, text, box, conf).
Three methods find the structure; `auto` runs them all and keeps the most consistent one.
"""
import os
import re
import threading

import cv2
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
_lock = threading.Lock()
_session = None
_tokens = None
METHODS = ("ai", "lines", "simple")


# ---------- shared helpers ----------
def join_words(words):
    """Words of one cell in reading order -> text with line breaks kept."""
    lines = []
    for w in sorted(words, key=lambda w: (w[2] + w[4]) / 2):
        cy = (w[2] + w[4]) / 2
        if lines and cy - lines[-1][0] < 0.5 * (w[4] - w[2]):
            lines[-1][1].append(w)
        else:
            lines.append([cy, [w]])
    return "\n".join(" ".join(w[0] for w in sorted(l, key=lambda w: w[1])) for _, l in lines)


def fill(boxes, words):
    """Put every word in the cell that contains it, or else the nearest cell. No word is dropped."""
    if not boxes:
        return []
    b = np.array([x[4:] for x in boxes], float)
    owned = [[] for _ in boxes]
    stray = [0] * len(boxes)  # words that sat outside every cell
    for w in words:
        cx, cy = (w[1] + w[3]) / 2, (w[2] + w[4]) / 2
        dx = np.maximum(np.maximum(b[:, 0] - cx, cx - b[:, 2]), 0)
        dy = np.maximum(np.maximum(b[:, 1] - cy, cy - b[:, 3]), 0)
        k = int((dx + 2 * dy).argmin())
        owned[k].append(w)
        stray[k] += bool(dx[k] + dy[k] > 0.25 * (w[4] - w[2]))
    cells = []
    for (r, rs, c, cs, *box), ws, out in zip(boxes, owned, stray):
        cells.append(dict(
            r=r, c=c, rs=rs, cs=cs, text=join_words(ws), words=ws, stray=out,
            box=[min(w[1] for w in ws), min(w[2] for w in ws), max(w[3] for w in ws), max(w[4] for w in ws)] if ws else [float(v) for v in box],
            conf=min((w[5] for w in ws), default=1.0)))
    return cells


# ---------- method 1: SLANet ----------
def _model():
    global _session, _tokens
    with _lock:
        if _session is None:
            import onnxruntime as ort
            opt = ort.SessionOptions()
            opt.log_severity_level = 3
            s = ort.InferenceSession(os.path.join(HERE, "model", "slanet.onnx"), opt, providers=["CPUExecutionProvider"])
            chars = s.get_modelmeta().custom_metadata_map["character"].splitlines()
            chars.append("<td></td>")
            chars.remove("<td>")
            _tokens = ["sos"] + chars + ["eos"]
            _session = s
    return _session, _tokens


def ai(img, words):
    session, tokens = _model()
    h, w = img.shape[:2]
    k = 488 / max(h, w)
    small = cv2.resize(img, (max(1, int(w * k)), max(1, int(h * k))))
    x = np.zeros((488, 488, 3), np.float32)
    x[:small.shape[0], :small.shape[1]] = (small.astype(np.float32) / 255 - [0.485, 0.456, 0.406]) / [0.229, 0.224, 0.225]
    loc, prob = session.run(None, {"x": x.transpose(2, 0, 1)[None]})
    taken, boxes = set(), []
    r, c, rs, cs, box = -1, 0, 1, 1, None
    for i, t in enumerate(prob[0].argmax(1)):
        t = tokens[int(t)]
        if t == "eos" and i:
            break
        if t in ("sos", "eos"):
            continue
        if t in ("<td", "<td></td>"):
            box = loc[0, i] * [w, h, w, h]
        if t == "<tr>":
            r, c = r + 1, 0
        m = re.search(r'(row|col)span="(\d+)"', t)
        if m:
            rs, cs = (int(m[2]), cs) if m[1] == "row" else (rs, int(m[2]))
        if "</td>" in t:
            while (r, c) in taken:
                c += 1
            if box is not None and r >= 0:
                boxes.append((r, rs, c, cs, *box))
            taken |= {(r + a, c + b) for a in range(rs) for b in range(cs)}
            c, rs, cs, box = c + cs, 1, 1, None
    return fill(boxes, words)


# ---------- method 2: ruling lines and alignment (img2table) ----------
def _img2table(img, words):
    from img2table.tables.extractor import TableExtractor
    try:
        found = TableExtractor(img=img).extract_tables(borderless_tables=True)
    except Exception:  # the library can fail on odd crops; the other methods still run
        return []
    out = []
    for t in found:
        spans = {}
        for i, row in enumerate(t.rows):
            for j, c in enumerate(row.cells):
                k = (c.x1, c.y1, c.x2, c.y2)
                e = spans.get(k, (i, i, j, j))
                spans[k] = (min(e[0], i), max(e[1], i), min(e[2], j), max(e[3], j))
        boxes = [(a, b - a + 1, c, d - c + 1, *k) for k, (a, b, c, d) in spans.items()]
        area = [min(b[4] for b in boxes), min(b[5] for b in boxes), max(b[6] for b in boxes), max(b[7] for b in boxes)]
        inside = [w for w in words if area[0] <= (w[1] + w[3]) / 2 <= area[2] and area[1] <= (w[2] + w[4]) / 2 <= area[3]]
        out.append((area, fill(boxes, inside)))
    return out


def lines(img, words):
    found = _img2table(img, words)
    return max((cells for _, cells in found), key=lambda cs: sum(bool(c["text"]) for c in cs), default=[])


def detect(img, words):
    """Areas of the tables on a full page image."""
    return [area for area, cells in _img2table(img, words) if sum(bool(c["text"]) for c in cells) >= 4]


# ---------- method 3: text alignment only ----------
def simple(img, words):
    if not words:
        return []
    hgt = float(np.median([w[4] - w[2] for w in words]))
    rows = []
    for w in sorted(words, key=lambda w: (w[2] + w[4]) / 2):
        cy = (w[2] + w[4]) / 2
        if rows and cy - rows[-1][0] < 0.6 * hgt:
            rows[-1][1].append(w)
        else:
            rows.append([cy, [w]])
    segs = []
    for _, ws in rows:
        cur = []
        for w in sorted(ws, key=lambda w: w[1]):
            if cur and w[1] - cur[-1][-1][3] < 0.8 * hgt:
                cur[-1].append(w)
            else:
                cur.append([w])
        segs.append(cur)
    cover = np.zeros(int(max(w[3] for w in words)) + 3)
    for row in segs:
        for s in row:
            cover[max(0, int(s[0][1])):int(s[-1][3]) + 1] += 1
    on = np.concatenate([[False], cover > 0.08 * len(rows), [False]])
    edges = np.flatnonzero(on[1:] != on[:-1]).reshape(-1, 2)
    if not len(edges):
        return []
    cells = []
    for r, row in enumerate(segs):
        used = {}
        for s in row:
            hit = np.flatnonzero((edges[:, 0] < s[-1][3]) & (edges[:, 1] > s[0][1]))
            if not len(hit):
                hit = [int(np.abs(edges.mean(1) - (s[0][1] + s[-1][3]) / 2).argmin())]
            a, b = int(hit[0]), int(hit[-1])
            clash = [k for k in used if not (k[1] < a or k[0] > b)]
            ws = list(s)
            for k in clash:
                ws += used.pop(k)
                a, b = min(a, k[0]), max(b, k[1])
            used[(a, b)] = ws
        y1, y2 = min(w[2] for s in row for w in s), max(w[4] for s in row for w in s)
        free = set(range(len(edges))) - {j for k in used for j in range(k[0], k[1] + 1)}
        boxes = [(r, 1, a, b - a + 1, edges[a][0], y1, edges[b][1], y2) for a, b in used] + [(r, 1, j, 1, edges[j][0], y1, edges[j][1], y2) for j in free]
        got = fill(boxes[:len(used)], [])
        for cell, ws in zip(got, used.values()):
            cell.update(text=join_words(ws), words=ws, conf=min(w[5] for w in ws),
                        box=[min(w[1] for w in ws), min(w[2] for w in ws), max(w[3] for w in ws), max(w[4] for w in ws)])
        cells += got + fill(boxes[len(used):], [])
    return cells


# ---------- choosing ----------
def faults(cells, words):
    """Signs that a structure is wrong, each as a share of 0..1."""
    if not cells or not words:
        return dict(empty=1.0)
    hgt = float(np.median([w[4] - w[2] for w in words]))
    full = [c for c in cells if c["words"]]
    missing = 1 - sum(len(c["words"]) for c in full) / len(words)
    wide = 0  # one cell holding two columns
    for c in full:
        by = {}
        for w in c["words"]:
            by.setdefault(round((w[2] + w[4]) / 2 / (0.7 * hgt)), []).append(w)
        gaps = [b[1] - a[3] for l in by.values() for a, b in zip(sorted(l, key=lambda w: w[1]), sorted(l, key=lambda w: w[1])[1:])]
        wide += max(gaps, default=0) > 1.6 * hgt
    n_c = max(c["c"] + c["cs"] for c in cells)
    n_r = max(c["r"] + c["rs"] for c in cells)
    # rows holding only the overflow of wrapped text
    lone = sum(sum(1 for c in full if c["r"] == r) == 1 for r in range(1, n_r)) / n_r if n_c > 2 else 0
    n = len(full)
    stray = sum(c["stray"] for c in full) / len(words)
    return dict(stray=stray, blank=1 - n / len(cells), missing=missing, wide=wide / n, lone=lone)


def pairs(cells):
    """Left-right and top-bottom neighbours, for measuring how far two methods agree."""
    at = {}
    for c in cells:
        if c["words"]:
            for r in range(c["r"], c["r"] + c["rs"]):
                for k in range(c["c"], c["c"] + c["cs"]):
                    at[r, k] = (c["r"], c["c"], re.sub(r"\s+", "", c["text"]))
    rows, cols = {}, {}
    for (r, k), v in sorted(at.items()):
        rows.setdefault(r, []).append(v)
        cols.setdefault(k, []).append(v)
    return {(a[2], b[2], d) for d, g in enumerate((rows, cols)) for l in g.values() for a, b in zip(l, l[1:]) if a != b}


def all_faults(tables, words):
    """faults() for every method, plus how much each disagrees with the others."""
    p = {m: pairs(t) for m, t in tables.items()}
    out = {}
    for m, t in tables.items():
        f = faults(t, words)
        f["alone"] = 1 - max((2 * len(p[m] & p[o]) / max(1, len(p[m]) + len(p[o])) for o in p if o != m), default=0)
        out[m] = f
    return out


# Fitted on 47 benchmark files, checked on 20 others.
WEIGHTS = dict(missing=0.47, wide=0.25, lone=1.04, stray=0.55, blank=0.33, alone=0.06, empty=9)
PRIOR = dict(ai=0.0, lines=0.0, simple=0.02)


def auto(img, words):
    tables = {m: globals()[m](img, words) for m in METHODS}
    bad = all_faults(tables, words)
    best = min(METHODS, key=lambda m: PRIOR[m] + sum(WEIGHTS[k] * v for k, v in bad[m].items()))
    return best, tables[best]


def extract(img, words, method="auto"):
    """-> (method used, cells)"""
    if method == "auto":
        name, cells = auto(img, words)
    elif method in METHODS:
        name, cells = method, globals()[method](img, words)
    else:
        raise ValueError("unknown method")
    return name, [{k: v for k, v in c.items() if k not in ("words", "stray")} for c in cells]
