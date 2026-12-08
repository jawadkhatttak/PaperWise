"""PDF text extraction with OCR fallback for scanned pages.

Results are cached one JSON file per page, so an interrupted import resumes where it
stopped and OCR is never repeated.
"""
import hashlib
import json
import logging
import os
from concurrent.futures import ProcessPoolExecutor, as_completed
from dataclasses import asdict, dataclass
from pathlib import Path

import numpy as np
import pymupdf

from app.services import ocr

log = logging.getLogger(__name__)

MIN_TEXT_CHARS = 80
OCR_DPI = 150


@dataclass
class PageText:
    pdf_page: int  # 1-based
    text: str
    extraction: str  # text_layer | rapidocr | easyocr | tesseract
    confidence: float | None = None


def file_sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def is_scanned(page: pymupdf.Page) -> bool:
    """A page needs OCR when it has little extractable text but does carry an image."""
    return len(page.get_text().strip()) < MIN_TEXT_CHARS and bool(page.get_images())


def render_page(page: pymupdf.Page, dpi: int = OCR_DPI) -> np.ndarray:
    pix = page.get_pixmap(dpi=dpi, colorspace=pymupdf.csRGB, alpha=False)
    return np.frombuffer(pix.samples, np.uint8).reshape(pix.height, pix.width, 3).copy()


def extract_page(document: pymupdf.Document, index: int, engine: ocr.OcrEngine | None) -> PageText:
    page = document[index]
    if not is_scanned(page):
        return PageText(index + 1, page.get_text(sort=True), "text_layer")
    if engine is None:
        raise RuntimeError("This page is scanned and no OCR engine was given.")
    boxes = engine.read(render_page(page))
    confidence = round(sum(b.confidence for b in boxes) / len(boxes), 4) if boxes else 0.0
    return PageText(index + 1, "\n".join(ocr.reading_order(boxes)), engine.name, confidence)


_worker_engine: ocr.OcrEngine | None = None


def _init_worker(engine_name: str, threads: int) -> None:
    global _worker_engine
    if engine_name == "rapidocr":
        _worker_engine = ocr.RapidOcrEngine(threads=threads)
    else:
        _worker_engine = ocr.get_engine(engine_name)


def _work(path: str, index: int, target: str) -> int:
    with pymupdf.open(path) as document:
        result = extract_page(document, index, _worker_engine)
    temporary = Path(target + ".tmp")
    temporary.write_text(json.dumps(asdict(result), ensure_ascii=False), encoding="utf-8")
    os.replace(temporary, target)
    return index


def _check_cache_matches_file(path: Path, cache_dir: Path) -> None:
    """Pages cached from a different file with the same name would give the wrong text silently."""
    stamp = cache_dir / "source.sha256"
    current = file_sha256(path)
    if stamp.exists() and stamp.read_text().strip() != current:
        log.warning("%s changed since it was read; discarding its cached pages.", path.name)
        for old in cache_dir.glob("page_*.json"):
            old.unlink()
    stamp.write_text(current)


def extract_document(path: Path, cache_dir: Path, engine_name: str = "rapidocr", workers: int = 3) -> list[PageText]:
    cache_dir.mkdir(parents=True, exist_ok=True)
    _check_cache_matches_file(path, cache_dir)
    with pymupdf.open(path) as document:
        total = document.page_count
    targets = {i: cache_dir / f"page_{i + 1:04d}.json" for i in range(total)}
    pending = [i for i, target in targets.items() if not target.exists()]
    if pending:
        threads = max(1, (os.cpu_count() or 4) // max(workers, 1))
        log.info("Extracting %d of %d pages from %s with %d workers", len(pending), total, path.name, workers)
        if engine_name == "rapidocr":
            ocr.RapidOcrEngine()  # download the model once, before the workers start
        with ProcessPoolExecutor(workers, initializer=_init_worker, initargs=(engine_name, threads)) as pool:
            futures = [pool.submit(_work, str(path), i, str(targets[i])) for i in pending]
            for done, future in enumerate(as_completed(futures), 1):
                future.result()
                if done % 20 == 0 or done == len(pending):
                    log.info("%s: %d/%d pages", path.name, done, len(pending))
    return [PageText(**json.loads(targets[i].read_text(encoding="utf-8"))) for i in range(total)]
