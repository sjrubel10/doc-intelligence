"""OCR via RapidOCR (ONNX, no system install needed)."""
import threading

import numpy as np
from PIL import Image, ImageOps

_engine = None
_init_lock = threading.Lock()  # guards engine creation
_infer_lock = threading.Lock()  # serialises inference; must differ from _init_lock (it calls _get_engine)


def _get_engine():
    global _engine
    with _init_lock:
        if _engine is None:
            from rapidocr_onnxruntime import RapidOCR

            _engine = RapidOCR()
    return _engine


def preprocess(img: Image.Image) -> Image.Image:
    img = ImageOps.exif_transpose(img).convert("RGB")
    if min(img.size) < 1000:  # poor / small scans: upscale
        f = 2 if min(img.size) >= 500 else 3
        img = img.resize((img.width * f, img.height * f), Image.LANCZOS)
    return ImageOps.autocontrast(img)


def ocr_image(img: Image.Image) -> tuple[str, float]:
    """Returns (text with line structure, mean confidence 0-1)."""
    img = preprocess(img)
    with _infer_lock:  # onnx session is not guaranteed thread-safe
        result, _ = _get_engine()(np.array(img))
    if not result:
        return "", 0.0
    items = []
    for box, text, score in result:
        ys = [p[1] for p in box]
        xs = [p[0] for p in box]
        items.append((sum(ys) / 4, min(xs), max(ys) - min(ys), text, float(score)))
    items.sort(key=lambda t: t[0])
    lines, cur, cur_y, cur_h = [], [], None, 0
    for y, x, h, text, _ in items:
        if cur and abs(y - cur_y) > max(cur_h, h) * 0.6:
            lines.append(cur)
            cur = []
        if not cur:
            cur_y, cur_h = y, h
        cur.append((x, text))
    if cur:
        lines.append(cur)
    text = "\n".join("  ".join(t for _, t in sorted(line)) for line in lines)
    return text, sum(i[4] for i in items) / len(items)
