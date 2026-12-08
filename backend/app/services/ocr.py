"""OCR for scanned textbook pages and student photos (printed English text)."""
from dataclasses import dataclass
from functools import lru_cache
from typing import Protocol

import numpy as np
from PIL import Image, ImageOps, UnidentifiedImageError

from app.services.text import fix_ocr_confusions


@dataclass
class Box:
    x0: float
    y0: float
    x1: float
    y1: float
    text: str
    confidence: float


class OcrEngine(Protocol):
    name: str

    def read(self, image: np.ndarray) -> list[Box]: ...


class RapidOcrEngine:
    name = "rapidocr"

    # The bundled recognition model is Chinese-first and drops spaces between English words.
    REC_REPO = "SWHL/RapidOCR"
    REC_FILE = "PP-OCRv3/en_PP-OCRv3_rec_infer.onnx"

    def __init__(self, threads: int = -1) -> None:
        from huggingface_hub import hf_hub_download
        from rapidocr_onnxruntime import RapidOCR

        try:
            model = hf_hub_download(self.REC_REPO, self.REC_FILE, local_files_only=True)
        except Exception:
            model = hf_hub_download(self.REC_REPO, self.REC_FILE)
        self._engine = RapidOCR(rec_model_path=model, intra_op_num_threads=threads)

    def read(self, image: np.ndarray) -> list[Box]:
        result, _ = self._engine(image)
        boxes = []
        for points, text, confidence in result or []:
            xs, ys = [p[0] for p in points], [p[1] for p in points]
            boxes.append(Box(min(xs), min(ys), max(xs), max(ys), text, float(confidence)))
        return boxes


class EasyOcrEngine:
    """Optional alternative: pip install easyocr, then set OCR_ENGINE=easyocr."""

    name = "easyocr"

    def __init__(self) -> None:
        import easyocr

        self._reader = easyocr.Reader(["en"], gpu=False, verbose=False)

    def read(self, image: np.ndarray) -> list[Box]:
        boxes = []
        for points, text, confidence in self._reader.readtext(image):
            xs, ys = [p[0] for p in points], [p[1] for p in points]
            boxes.append(Box(min(xs), min(ys), max(xs), max(ys), text, float(confidence)))
        return boxes


class TesseractEngine:
    """Optional alternative: install Tesseract and pytesseract, then set OCR_ENGINE=tesseract."""

    name = "tesseract"

    def __init__(self) -> None:
        import pytesseract

        pytesseract.get_tesseract_version()
        self._tess = pytesseract

    def read(self, image: np.ndarray) -> list[Box]:
        data = self._tess.image_to_data(image, output_type=self._tess.Output.DICT)
        lines: dict[tuple, list[int]] = {}
        for i, word in enumerate(data["text"]):
            if word.strip() and float(data["conf"][i]) >= 0:
                lines.setdefault((data["block_num"][i], data["par_num"][i], data["line_num"][i]), []).append(i)
        boxes = []
        for ids in lines.values():
            x0 = min(data["left"][i] for i in ids)
            y0 = min(data["top"][i] for i in ids)
            x1 = max(data["left"][i] + data["width"][i] for i in ids)
            y1 = max(data["top"][i] + data["height"][i] for i in ids)
            conf = sum(float(data["conf"][i]) for i in ids) / len(ids) / 100
            boxes.append(Box(x0, y0, x1, y1, " ".join(data["text"][i] for i in ids), conf))
        return boxes


_ENGINES = {"rapidocr": RapidOcrEngine, "easyocr": EasyOcrEngine, "tesseract": TesseractEngine}


@lru_cache
def get_engine(name: str = "rapidocr") -> OcrEngine:
    if name not in _ENGINES:
        raise ValueError(f"Unknown OCR engine '{name}'. Choose one of {sorted(_ENGINES)}.")
    return _ENGINES[name]()


def reading_order(boxes: list[Box]) -> list[str]:
    """Turn boxes into text lines in reading order using a recursive X-Y cut.

    This keeps side-margin notes and two-column blocks from being interleaved with body text.
    """
    if not boxes:
        return []
    heights = sorted(b.y1 - b.y0 for b in boxes)
    line_height = heights[len(heights) // 2] or 1.0

    def widest_gap(items: list[Box], start: str, end: str) -> tuple[float, float]:
        ordered = sorted(items, key=lambda b: getattr(b, start))
        reach, best, cut = getattr(ordered[0], end), 0.0, 0.0
        for box in ordered[1:]:
            gap = getattr(box, start) - reach
            if gap > best:
                best, cut = gap, reach + gap / 2
            reach = max(reach, getattr(box, end))
        return best, cut

    def split(items: list[Box], depth: int) -> list[str]:
        if len(items) > 1 and depth < 12:
            v_gap, v_cut = widest_gap(items, "x0", "x1")
            if v_gap > line_height * 1.2:
                left = [b for b in items if b.x1 <= v_cut]
                right = [b for b in items if b.x1 > v_cut]
                # A real column has several lines on both sides; a single label beside text does not.
                if len(left) >= 4 and len(right) >= 4:
                    return split(left, depth + 1) + split(right, depth + 1)
            h_gap, h_cut = widest_gap(items, "y0", "y1")
            if h_gap > line_height * 0.9:
                top = [b for b in items if b.y1 <= h_cut]
                bottom = [b for b in items if b.y1 > h_cut]
                if top and bottom:
                    return split(top, depth + 1) + split(bottom, depth + 1)
        lines: list[list[Box]] = []
        for box in sorted(items, key=lambda b: (b.y0 + b.y1) / 2):
            middle = (box.y0 + box.y1) / 2
            if lines:
                last = lines[-1]
                last_middle = sum((b.y0 + b.y1) / 2 for b in last) / len(last)
                if abs(middle - last_middle) < line_height * 0.55:
                    last.append(box)
                    continue
            lines.append([box])
        return [" ".join(b.text for b in sorted(line, key=lambda b: b.x0)) for line in lines]

    return split(boxes, 0)


class InvalidImage(ValueError):
    pass


ALLOWED_FORMATS = {"JPEG", "PNG", "WEBP"}
MAX_PIXELS = 40_000_000


def prepare_photo(data: bytes) -> np.ndarray:
    """Validate an uploaded photo and prepare it for OCR."""
    import io

    try:
        with Image.open(io.BytesIO(data)) as probe:
            if probe.format not in ALLOWED_FORMATS:
                raise InvalidImage("Please upload a JPEG, PNG or WebP image.")
            if probe.width * probe.height > MAX_PIXELS:
                raise InvalidImage("The image is too large. Use a photo under 40 megapixels.")
            if min(probe.size) < 40:
                raise InvalidImage("The image is too small to read.")
            image = ImageOps.exif_transpose(probe).convert("RGB")
    except (UnidentifiedImageError, OSError, Image.DecompressionBombError) as exc:
        raise InvalidImage("The file is not a readable image.") from exc
    longest = max(image.size)
    target = 2000 if longest > 2000 else 1400 if longest < 900 else longest
    if target != longest:
        scale = target / longest
        image = image.resize((round(image.width * scale), round(image.height * scale)), Image.LANCZOS)
    return np.array(ImageOps.autocontrast(ImageOps.grayscale(image), cutoff=1).convert("RGB"))


@dataclass
class OcrResult:
    text: str
    confidence: float
    warnings: list[str]


def read_photo(data: bytes, engine_name: str = "rapidocr") -> OcrResult:
    boxes = get_engine(engine_name).read(prepare_photo(data))
    if not boxes:
        return OcrResult("", 0.0, ["No printed text was found. Try a sharper, well lit photo."])
    weights = [max(len(b.text), 1) for b in boxes]
    confidence = sum(b.confidence * w for b, w in zip(boxes, weights)) / sum(weights)
    warnings = ["Check formulas, subscripts and numbers carefully before submitting."]
    if confidence < 0.85:
        warnings.insert(0, "The text was hard to read, so some words may be wrong.")
    text = "\n".join(fix_ocr_confusions(line) for line in reading_order(boxes))
    return OcrResult(text, round(confidence, 3), warnings)
