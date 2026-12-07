import threading

from PIL import Image

from app import ocr


def test_ocr_does_not_deadlock_on_first_use(monkeypatch):
    """ocr_image() used to take the same non-reentrant lock twice (inference + engine creation) and hang forever."""
    monkeypatch.setattr(ocr, "_engine", None)
    created = []

    class Fake:
        def __call__(self, arr):
            return [([[0, 0], [10, 0], [10, 10], [0, 10]], "hello", 0.9)], None

    import sys, types
    mod = types.ModuleType("rapidocr_onnxruntime")
    mod.RapidOCR = lambda: created.append(1) or Fake()
    monkeypatch.setitem(sys.modules, "rapidocr_onnxruntime", mod)

    out = {}
    t = threading.Thread(target=lambda: out.setdefault("r", ocr.ocr_image(Image.new("RGB", (50, 50), "white"))), daemon=True)
    t.start()
    t.join(timeout=10)
    assert not t.is_alive(), "ocr_image deadlocked"
    assert out["r"][0] == "hello" and created == [1]
