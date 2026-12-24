from pydantic import BaseModel, EmailStr, Field
from datetime import datetime
from typing import Optional 

from app.limits import SEARCH_RESULTS

class Token(BaseModel):
    access_token: str
    token_type: str

class TokenData(BaseModel):
    email: str | None = None

class UserCreate(BaseModel):
    email: EmailStr
    password: str

class UserOut(BaseModel):
    id: int
    email: EmailStr
    
    class Config:
        from_attributes = True

class DocumentOut(BaseModel):
    id: int
    filename: str
    user_id: int
    status: str  # this will show "processing", "completed", or "failed"
    created_at: datetime

    class Config:
        # allows Pydantic to read data from SQLAlchemy models
        from_attributes = True

class SearchQuery(BaseModel):
    query: str
    limit: int = Field(3, ge=0, le=SEARCH_RESULTS)
    document_id: Optional[int] = None # or can also use: document_id: int | None = None

class SearchResult(BaseModel):
    content: str
    document_id: int
    chunk_index: int