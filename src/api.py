"""FastAPI REST layer — query results by document name."""

from __future__ import annotations

from typing import Optional

from fastapi import Depends, FastAPI, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session

from .config import settings
from .database import Abbreviation as DbAbbreviation, Document, Term as DbTerm, create_session_factory

app = FastAPI(title="Document Term Extractor API", version="1.0")

SessionLocal, _engine = create_session_factory(settings.DATABASE_URL)


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


# ---------------------------------------------------------------------------
# Response schemas
# ---------------------------------------------------------------------------

class AbbreviationOut(BaseModel):
    id: int
    abbreviation: str
    definition: str

    model_config = {"from_attributes": True}


class TermOut(BaseModel):
    id: int
    term: str
    definition: str

    model_config = {"from_attributes": True}


class DocumentOut(BaseModel):
    id: int
    filename: str
    status: str
    processed_at: Optional[str] = None

    model_config = {"from_attributes": True}


class DocumentDetail(DocumentOut):
    abbreviations: list[AbbreviationOut] = []
    terms: list[TermOut] = []


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _get_doc_or_404(name: str, db: Session) -> Document:
    doc = db.query(Document).filter_by(filename=name).first()
    if not doc:
        raise HTTPException(status_code=404, detail=f"Document '{name}' not found")
    return doc


# ---------------------------------------------------------------------------
# Routes
# ---------------------------------------------------------------------------

@app.get("/documents", response_model=list[DocumentOut], summary="List all documents")
def list_documents(db: Session = Depends(get_db)):
    return db.query(Document).order_by(Document.filename).all()


@app.get(
    "/documents/{name}",
    response_model=DocumentDetail,
    summary="Get full extraction result for a document",
)
def get_document(name: str, db: Session = Depends(get_db)):
    doc = _get_doc_or_404(name, db)
    return DocumentDetail(
        id=doc.id,
        filename=doc.filename,
        status=doc.status,
        processed_at=str(doc.processed_at) if doc.processed_at else None,
        abbreviations=[
            AbbreviationOut(id=a.id, abbreviation=a.abbreviation, definition=a.definition)
            for a in doc.abbreviations
        ],
        terms=[
            TermOut(id=t.id, term=t.term, definition=t.definition)
            for t in doc.terms
        ],
    )


@app.get(
    "/documents/{name}/abbreviations",
    response_model=list[AbbreviationOut],
    summary="Get abbreviations for a document",
)
def get_abbreviations(name: str, db: Session = Depends(get_db)):
    doc = _get_doc_or_404(name, db)
    return doc.abbreviations


@app.get(
    "/documents/{name}/terms",
    response_model=list[TermOut],
    summary="Get terms & definitions for a document",
)
def get_terms(name: str, db: Session = Depends(get_db)):
    doc = _get_doc_or_404(name, db)
    return doc.terms


@app.get("/health")
def health():
    return {"status": "ok"}
