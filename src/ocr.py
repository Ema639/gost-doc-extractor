"""OCR pipeline: PDF → images → text via EasyOCR."""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Optional

import cv2
import numpy as np
from pdf2image import convert_from_path
from PIL import Image

logger = logging.getLogger(__name__)


class OCREngine:
    def __init__(self, use_gpu: bool = True, languages: Optional[list[str]] = None):
        if languages is None:
            languages = ["ru", "en"]
        # Import lazily so the module loads even without CUDA
        import easyocr

        logger.info("Initialising EasyOCR (gpu=%s, langs=%s) …", use_gpu, languages)
        self._reader = easyocr.Reader(languages, gpu=use_gpu)
        logger.info("EasyOCR ready.")

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def extract_text_from_pdf(self, pdf_path: str | Path, dpi: int = 300) -> str:
        """Convert every page of *pdf_path* to an image and run OCR."""
        path = Path(pdf_path)
        logger.info("Converting '%s' to images (dpi=%d) …", path.name, dpi)

        pages = convert_from_path(str(path), dpi=dpi)
        logger.info("  %d page(s) found.", len(pages))

        parts: list[str] = []
        for idx, page_img in enumerate(pages, start=1):
            logger.debug("  OCR page %d/%d …", idx, len(pages))
            page_text = self._ocr_pil_image(page_img)
            parts.append(f"\n[PAGE {idx}]\n{page_text}")

        return "\n".join(parts)

    # ------------------------------------------------------------------
    # Internals
    # ------------------------------------------------------------------

    def _ocr_pil_image(self, pil_image: Image.Image) -> str:
        img = self._preprocess(pil_image)
        # detail=0 → plain strings; paragraph=True → merge adjacent boxes
        results: list[str] = self._reader.readtext(img, detail=0, paragraph=True)
        return "\n".join(results)

    @staticmethod
    def _preprocess(pil_image: Image.Image) -> np.ndarray:
        """Convert to grayscale, denoise, and binarise for better OCR accuracy."""
        img = np.array(pil_image.convert("RGB"))
        gray = cv2.cvtColor(img, cv2.COLOR_RGB2GRAY)

        # Mild Gaussian denoise
        denoised = cv2.GaussianBlur(gray, (3, 3), 0)

        # Otsu binarisation works well on clean scans; for noisy scans
        # adaptive thresholding is safer — try adaptive first.
        _, otsu = cv2.threshold(denoised, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)

        # Deskew: find dominant angle via Hough lines
        skewed = _deskew(otsu)
        return skewed


def _deskew(binary_img: np.ndarray) -> np.ndarray:
    """Rotate image to correct small skew angles (±15°)."""
    coords = np.column_stack(np.where(binary_img < 128))  # dark pixels
    if len(coords) < 100:
        return binary_img

    angle = cv2.minAreaRect(coords.astype(np.float32))[-1]
    # minAreaRect returns angles in [-90, 0); map to [-45, 45)
    if angle < -45:
        angle += 90
    if abs(angle) < 0.5:
        return binary_img

    h, w = binary_img.shape
    center = (w // 2, h // 2)
    M = cv2.getRotationMatrix2D(center, angle, 1.0)
    rotated = cv2.warpAffine(
        binary_img, M, (w, h),
        flags=cv2.INTER_LINEAR,
        borderMode=cv2.BORDER_REPLICATE,
    )
    return rotated
