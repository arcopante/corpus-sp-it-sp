import os
from datetime import datetime
from sqlalchemy import Column, Integer, String, Text, DateTime, ForeignKey, create_engine
from sqlalchemy.orm import declarative_base, sessionmaker

BASE_DIR = os.path.abspath(os.path.dirname(__file__))
DB_PATH = os.path.join(BASE_DIR, "corpus.db")
engine = create_engine(f"sqlite:///{DB_PATH}", future=True)
SessionLocal = sessionmaker(bind=engine, autoflush=False, future=True)
Base = declarative_base()


def init_db():
    Base.metadata.create_all(engine)


class CorpusEntry(Base):
    __tablename__ = "corpus_entries"
    id = Column(Integer, primary_key=True)
    es_text = Column(Text, nullable=False)
    it_text = Column(Text, default="", nullable=True)
    category = Column(String(80), default="general", nullable=False)
    direction = Column(String(10), default="es-it", nullable=False)
    source = Column(String(80), default="manual", nullable=False)
    document_id = Column(Integer, ForeignKey("documents.id", ondelete="SET NULL"), nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)


class GlossaryItem(Base):
    __tablename__ = "glossary_items"
    id = Column(Integer, primary_key=True)
    term_es = Column(String(255), nullable=False)
    term_it = Column(String(255), default="", nullable=True)
    category = Column(String(80), default="general", nullable=False)
    note = Column(Text, default="", nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)


class Document(Base):
    __tablename__ = "documents"
    id = Column(Integer, primary_key=True)
    filename = Column(String(255), nullable=False)
    content = Column(Text, default="", nullable=True)
    uploaded_at = Column(DateTime, default=datetime.utcnow)
