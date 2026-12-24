from sqlalchemy import JSON, Boolean, Column, Float, Integer, String, ForeignKey, DateTime, Text
from pgvector.sqlalchemy import Vector
from datetime import datetime
from uuid import uuid4
from app.database import Base 
from sqlalchemy.orm import relationship 
from pydantic import BaseModel

class User(Base):
    __tablename__ = "users"
    id = Column(Integer, primary_key=True, index=True)
    email = Column(String, unique=True, index=True, nullable=False)
    password_hash = Column(String, nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow)

    # this links User to Documents
    documents = relationship("Document", back_populates="owner", cascade="all, delete-orphan")

class Document(Base):
    __tablename__ = "documents"
    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"))
    filename = Column(String, nullable=False)  # the client's name, for display only
    storage_key = Column(String, unique=True)  # "<user_id>/<uuid><ext>", where the file actually lives
    created_at = Column(DateTime, default=datetime.utcnow)

    status = Column(String, default="processing") # processing, completed, failed

    # relationships
    owner = relationship("User", back_populates="documents")
    chunks = relationship("Chunk", back_populates="document", cascade="all, delete-orphan")

class Chunk(Base):
    __tablename__ = "chunks"
    id = Column(Integer, primary_key=True, index=True)
    document_id = Column(Integer, ForeignKey("documents.id"))
    content = Column(Text, nullable=False)
    chunk_index = Column(Integer, nullable=False)
    # 1536 dimensions for the OpenAI 'text-embedding-3-small' model
    embedding = Column(Vector(1536))
    # where the passage is in the file; null for documents read before these columns, and for text files
    page_start = Column(Integer)
    page_end = Column(Integer)
    section = Column(String)

    document = relationship("Document", back_populates="chunks")

class Request(Base):
    """One question and what answering it took. For a signed-in user's own documents, numbers only:
    question stays null. An upload is a row too, so its cost and its count outlive the document."""
    __tablename__ = "requests"
    id = Column(Integer, primary_key=True)
    public_id = Column(String, unique=True, nullable=False, default=lambda: uuid4().hex)  # what the browser gets
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False, index=True)
    route = Column(String, nullable=False)  # chat, search, upload, demo, mcp
    status = Column(Integer, nullable=False)  # the HTTP status sent
    error = Column(String)  # an exception's class name, or which limit was reached
    document_id = Column(Integer)  # no foreign key: the row outlives the document
    visitor = Column(String, index=True)  # for the daily limits: a hash on the demo, "account:<id>" when signed in
    question = Column(Text)  # demo only
    chunk_ids = Column(JSON)
    refused = Column(Boolean)
    ms_total = Column(Integer)
    ms_steps = Column(JSON)  # {"embed": 120, "search": 8, "answer": 2100}
    tokens_in = Column(Integer)
    tokens_out = Column(Integer)
    cost_usd = Column(Float)  # everything spent on this question, the background check included
    thumbs = Column(Integer)  # 1 or -1
    grounded = Column(Boolean)  # the background check's result; null if this answer wasn't sampled

class SearchQuery(BaseModel):
    query: str
    limit: int = 3
    document_id: int = None  # optional