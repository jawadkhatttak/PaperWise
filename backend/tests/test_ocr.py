"""Photo validation, preprocessing, reading order and OCR."""
import io

import pytest
from PIL import Image, ImageDraw, ImageFont

from app.services import ocr


def image_bytes(image, fmt="PNG"):
    buffer = io.BytesIO()
    image.save(buffer, fmt)
    return buffer.getvalue()


def test_rejects_files_that_are_not_supported_images():
    for bad in (b"", b"%PDF-1.4 not an image", b"GIF89a" + b"0" * 20):
        with pytest.raises(ocr.InvalidImage):
            ocr.prepare_photo(bad)
    with pytest.raises(ocr.InvalidImage, match="JPEG, PNG or WebP"):
        ocr.prepare_photo(image_bytes(Image.new("RGB", (100, 100)), "BMP"))
    with pytest.raises(ocr.InvalidImage, match="too small"):
        ocr.prepare_photo(image_bytes(Image.new("RGB", (30, 30))))


def test_preprocessing_resizes_to_a_readable_range():
    assert ocr.prepare_photo(image_bytes(Image.new("RGB", (4000, 1000), "white"))).shape[:2] == (500, 2000)
    assert ocr.prepare_photo(image_bytes(Image.new("RGB", (400, 200), "white"))).shape == (700, 1400, 3)


def box(x, y, text, width=100):
    return ocr.Box(x, y, x + width, y + 20, text, 0.9)


def test_reading_order_keeps_columns_apart():
    left = [box(0, y * 25, f"left{y}", 200) for y in range(5)]
    right = [box(400, y * 25 + 3, f"right{y}", 200) for y in range(5)]
    lines = ocr.reading_order(left + right)
    assert lines == [f"left{y}" for y in range(5)] + [f"right{y}" for y in range(5)]


def test_reading_order_joins_words_on_one_line():
    assert ocr.reading_order([box(120, 2, "acid"), box(0, 0, "Sulphuric")]) == ["Sulphuric acid"]
    assert ocr.reading_order([]) == []


@pytest.mark.models
def test_reads_a_printed_question():
    image = Image.new("RGB", (1100, 220), "white")
    draw = ImageDraw.Draw(image)
    font = ImageFont.truetype("arial.ttf", 38)
    draw.text((30, 40), "Differentiate between diffusion and effusion.", fill="black", font=font)
    draw.text((30, 120), "Calculate the molarity of 0.5 moles of HCl in 2 dm3.", fill="black", font=font)
    result = ocr.read_photo(image_bytes(image, "JPEG"))
    assert "Differentiate between diffusion and effusion" in result.text
    assert "molarity" in result.text and "HCl" in result.text
    assert result.confidence > 0.85 and result.warnings


@pytest.mark.models
def test_blank_photo_returns_a_helpful_warning():
    result = ocr.read_photo(image_bytes(Image.new("RGB", (800, 400), "white")))
    assert result.text == "" and "No printed text" in result.warnings[0]
