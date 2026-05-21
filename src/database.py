from sqlalchemy import (
    create_engine, Column, Integer, String, Text,
    ForeignKey, DateTime, Index,
)
from sqlalchemy.orm import DeclarativeBase, relationship, sessionmaker
from datetime import datetime


class Base(DeclarativeBase):
    pass


class Document(Base):
    __tablename__ = "documents"

    id = Column(Integer, primary_key=True)
    filename = Column(String(500), nullable=False, unique=True, index=True)
    # pending → processing → done | error
    status = Column(String(20), nullable=False, default="pending", index=True)
    processed_at = Column(DateTime, nullable=True)
    error_message = Column(Text, nullable=True)

    abbreviations = relationship(
        "Abbreviation", back_populates="document", cascade="all, delete-orphan"
    )
    terms = relationship(
        "Term", back_populates="document", cascade="all, delete-orphan"
    )

    def __repr__(self) -> str:
        return f"<Document id={self.id} filename={self.filename!r} status={self.status}>"


class Abbreviation(Base):
    __tablename__ = "abbreviations"

    id = Column(Integer, primary_key=True)
    document_id = Column(Integer, ForeignKey("documents.id", ondelete="CASCADE"), nullable=False)
    abbreviation = Column(String(200), nullable=False)
    definition = Column(Text, nullable=False)

    document = relationship("Document", back_populates="abbreviations")

    __table_args__ = (Index("ix_abbrev_doc_id", "document_id"),)


class Term(Base):
    __tablename__ = "terms"

    id = Column(Integer, primary_key=True)
    document_id = Column(Integer, ForeignKey("documents.id", ondelete="CASCADE"), nullable=False)
    term = Column(String(500), nullable=False)
    definition = Column(Text, nullable=False)

    document = relationship("Document", back_populates="terms")

    __table_args__ = (Index("ix_term_doc_id", "document_id"),)


def create_session_factory(database_url: str):
    engine = create_engine(
        database_url,
        pool_pre_ping=True,
        pool_size=5,
        max_overflow=10,
    )
    Base.metadata.create_all(engine)
    return sessionmaker(bind=engine, autoflush=False, autocommit=False), engine
