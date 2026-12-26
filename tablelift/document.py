"""PDF pages as images plus positioned words, using the PDF's own text when it has any and OCR when not."""
import io
import threading

import cv2
import numpy as np
import pdfplumber
import pypdfium2

SCALE = 200 / 72  # working resolution: 200 dpi
MAX_SIDE = 5000   # very large pages are worked on at a lower resolution
_ocr = None
_ocr_lock = threading.Lock()
pdf_lock = threading.RLock()  # pdfium and pdfplumber are not thread safe


class NeedsPassword(Exception):
    pass


def read_text(img):
    """OCR an RGB image -> [(text, x1, y1, x2, y2, confidence)]"""
    global _ocr
    with _ocr_lock:
        if _ocr is None:
            import logging
            from rapidocr import RapidOCR
            _ocr = RapidOCR()
            logging.getLogger("RapidOCR").setLevel(logging.ERROR)
        res = _ocr(img, return_word_box=True)
    words = []
    for line in res.word_results or []:
        for text, conf, box in line:
            b = np.array(box, float)
            if text.strip():
                words.append((text, *b.min(0).tolist(), *b.max(0).tolist(), float(conf)))
    return words


def straighten(img):
    """Undo a small scanning tilt (up to 3 degrees)."""
    g = 255 - cv2.cvtColor(img, cv2.COLOR_RGB2GRAY)
    k = 1000 / max(g.shape)
    s = cv2.resize(g, None, fx=k, fy=k, interpolation=cv2.INTER_AREA) if k < 1 else g
    h, w = s.shape

    def sharp(a):
        t = cv2.warpAffine(s, cv2.getRotationMatrix2D((w / 2, h / 2), a, 1), (w, h))
        return float((np.diff(t.sum(1, dtype=np.float64)) ** 2).sum())

    a = max(np.arange(-3, 3.01, 0.5), key=sharp)
    a = max(np.arange(a - 0.4, a + 0.41, 0.1), key=sharp)
    if abs(a) < 0.05:
        return img
    h, w = img.shape[:2]
    return cv2.warpAffine(img, cv2.getRotationMatrix2D((w / 2, h / 2), float(a), 1), (w, h), flags=cv2.INTER_CUBIC, borderValue=(255, 255, 255))


class Document:
    def __init__(self, data, name="document.pdf", password=None):
        self.name = name
        try:
            self._pdf = pypdfium2.PdfDocument(data, password=password)
            self._plumb = pdfplumber.open(io.BytesIO(data), password=password or "")
        except Exception as e:
            if "password" in str(e).lower() or "password" in type(e).__name__.lower():
                raise NeedsPassword() from e
            raise ValueError("This file could not be opened as a PDF.") from e
        self.pages = len(self._pdf)
        self._cache = {}
        self._lock = threading.RLock()

    def close(self):
        with pdf_lock:
            self._plumb.close()
            self._pdf.close()

    def page(self, n, turn=0, ocr=False):
        """-> dict(img, scale, scanned). Pages with no text of their own are straightened."""
        key = (n, turn % 4, bool(ocr))
        with self._lock:
            if key in self._cache:
                self._cache[key] = self._cache.pop(key)  # most recently used last
                return self._cache[key]
            with pdf_lock:
                p = self._pdf[n]
                scale = min(SCALE, MAX_SIDE / max(p.get_size()))
                img = np.array(p.render(scale=scale).to_pil().convert("RGB"))
                words = [] if (ocr or turn % 4) else self._own_words(n, scale, img.shape)
            scanned = not words
            if scanned:
                img = straighten(np.ascontiguousarray(np.rot90(img, -(turn % 4))))
            self._cache[key] = dict(img=img, scale=scale, scanned=scanned, words=None if scanned else words)
            while len(self._cache) > 6:
                self._cache.pop(next(iter(self._cache)))
            return self._cache[key]

    def _own_words(self, n, scale, shape):
        p = self._plumb.pages[n]
        try:
            # pdfium draws the crop box, so shift the text to match
            x0, y0 = p.cropbox[0], p.cropbox[1]
            words = [(w["text"], (w["x0"] - x0) * scale, (w["top"] - y0) * scale, (w["x1"] - x0) * scale, (w["bottom"] - y0) * scale, 1.0)
                     for w in p.extract_words()]
        except Exception:
            return []
        finally:
            p.close()
        h, w = shape[:2]
        words = [x for x in words if 0 <= (x[1] + x[3]) / 2 <= w and 0 <= (x[2] + x[4]) / 2 <= h]
        # fonts without a readable character map come out as (cid:12); read those pages with OCR instead
        broken = sum("(cid:" in x[0] or "\ufffd" in x[0] for x in words)
        return [] if broken > 0.2 * len(words) else words

    def words(self, n, turn=0, ocr=False):
        page = self.page(n, turn, ocr)
        with self._lock:
            if page["words"] is None:
                page["words"] = read_text(page["img"])
            return page["words"]
