"""Entry point for the processing service."""

from __future__ import annotations

import logging
import time
from pathlib import Path

from .config import settings
from .database import create_session_factory
from .extractor import DocumentExtractor
from .ocr import OCREngine
from .processor import DocumentProcessor

logging.basicConfig(
    level=settings.LOG_LEVEL,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger(__name__)


def main() -> None:
    logger.info("=== Document Processor starting ===")

    SessionLocal, _ = create_session_factory(settings.DATABASE_URL)

    ocr = OCREngine(use_gpu=settings.USE_GPU, languages=settings.OCR_LANGUAGES)
    extractor = DocumentExtractor()

    input_dir = Path(settings.INPUT_DIR)
    input_dir.mkdir(parents=True, exist_ok=True)

    # Reset documents stuck in 'processing' from a previous crashed run
    with SessionLocal() as session:
        processor = DocumentProcessor(ocr, extractor, session)
        processor.reset_stale()

    logger.info("Watching '%s' every %ds …", input_dir, settings.SCAN_INTERVAL_SEC)

    while True:
        pdf_files = sorted(input_dir.glob("**/*.pdf"))
        logger.info("Found %d PDF(s) in input directory.", len(pdf_files))

        with SessionLocal() as session:
            processor = DocumentProcessor(ocr, extractor, session)
            processor.register_files(pdf_files)
            processor.process_pending(input_dir)

        logger.info("Cycle complete. Next scan in %ds …", settings.SCAN_INTERVAL_SEC)
        time.sleep(settings.SCAN_INTERVAL_SEC)


if __name__ == "__main__":
    main()
