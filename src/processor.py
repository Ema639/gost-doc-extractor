"""
Document processing pipeline with fault-tolerant status tracking.

Status flow:
  pending → processing → done
                       ↘ error   (retried on next cycle)

On startup, any document stuck in 'processing' (from a crashed run) is reset
to 'pending' so it will be retried.
"""

from __future__ import annotations

import logging
from datetime import datetime
from pathlib import Path

from sqlalchemy.orm import Session

from .database import Abbreviation as DbAbbreviation, Document, Term as DbTerm
from .extractor import DocumentExtractor, ExtractionResult
from .ocr import OCREngine

logger = logging.getLogger(__name__)


class DocumentProcessor:
    def __init__(self, ocr: OCREngine, extractor: DocumentExtractor, session: Session):
        self._ocr = ocr
        self._extractor = extractor
        self._session = session

    # ------------------------------------------------------------------
    # Lifecycle
    # ------------------------------------------------------------------

    def reset_stale(self) -> None:
        """Reset documents that are stuck in 'processing' from a previous crash."""
        stale = (
            self._session.query(Document).filter_by(status="processing").all()
        )
        for doc in stale:
            logger.warning("Resetting stale document: %s", doc.filename)
            doc.status = "pending"
            doc.error_message = None
        if stale:
            self._session.commit()

    def register_files(self, pdf_paths: list[Path]) -> None:
        """Ensure every PDF has a row in *documents* (status=pending if new)."""
        for path in pdf_paths:
            exists = (
                self._session.query(Document).filter_by(filename=path.name).first()
            )
            if not exists:
                self._session.add(Document(filename=path.name, status="pending"))
        self._session.commit()

    # ------------------------------------------------------------------
    # Processing
    # ------------------------------------------------------------------

    def process_pending(self, pdf_dir: Path) -> None:
        """Process every document whose status is pending or error."""
        pending = (
            self._session.query(Document)
            .filter(Document.status.in_(["pending", "error"]))
            .all()
        )
        for doc in pending:
            pdf_path = pdf_dir / doc.filename
            if not pdf_path.exists():
                logger.warning("File not found, skipping: %s", doc.filename)
                continue
            self._process_one(doc, pdf_path)

    def _process_one(self, doc: Document, pdf_path: Path) -> None:
        logger.info("Processing: %s", doc.filename)

        doc.status = "processing"
        doc.error_message = None
        self._session.commit()

        try:
            text = self._ocr.extract_text_from_pdf(pdf_path)
            result: ExtractionResult = self._extractor.extract(text)
            self._persist(doc, result)

            doc.status = "done"
            doc.processed_at = datetime.utcnow()
            logger.info(
                "Done: %s  [%d abbrevs, %d terms]",
                doc.filename,
                len(result.abbreviations),
                len(result.terms),
            )
        except Exception as exc:
            logger.exception("Error processing %s", doc.filename)
            doc.status = "error"
            doc.error_message = str(exc)
        finally:
            self._session.commit()

    def _persist(self, doc: Document, result: ExtractionResult) -> None:
        # Remove stale records from a previous (failed) attempt
        self._session.query(DbAbbreviation).filter_by(document_id=doc.id).delete()
        self._session.query(DbTerm).filter_by(document_id=doc.id).delete()

        for a in result.abbreviations:
            self._session.add(
                DbAbbreviation(
                    document_id=doc.id,
                    abbreviation=a.abbreviation,
                    definition=a.definition,
                )
            )
        for t in result.terms:
            self._session.add(
                DbTerm(
                    document_id=doc.id,
                    term=t.term,
                    definition=t.definition,
                )
            )
