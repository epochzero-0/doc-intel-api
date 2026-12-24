from fastapi import FastAPI, Depends, HTTPException, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy import text
from sqlalchemy.orm import Session
from app.database import engine, Base, get_db
from app import models, schemas, auth, demo, mcp_server
from app.chat import answer_question
from app.dependencies import get_current_user
from app.openai_client import Unavailable, question_clock
from app.request_log import log_request
from fastapi.security import OAuth2PasswordRequestForm 
from contextlib import asynccontextmanager
import logging
import os
import re
import uuid
from fastapi import UploadFile, File
from app.processing.embedder import get_embedding, get_embeddings, make_passages
from app.processing.parser import read_blocks
from app.processing.search import find_relevant_chunks
from app.storage import make_storage
from fastapi import BackgroundTasks

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
log = logging.getLogger("docintel")

storage = make_storage()

@asynccontextmanager
async def lifespan(app):
    # FastAPI ignores on_event("startup") handlers once there's a lifespan, so it's called here
    startup_event()
    async with mcp_server.running():
        yield

app = FastAPI(title="Doc Intel API", lifespan=lifespan)

# CORS configuration
DEFAULT_ORIGINS = "https://doc-intel-api.vercel.app,http://localhost:3000,http://localhost:5173"

def allowed_origins(value: str | None) -> list[str]:
    """ALLOWED_ORIGINS, comma-separated. Unset or blank means the live site and local development."""
    # a browser sends an origin without the trailing slash
    origins = [origin.strip().rstrip("/") for origin in (value or "").split(",")]
    return [origin for origin in origins if origin] or allowed_origins(DEFAULT_ORIGINS)

CORS = {
    "allow_origins": allowed_origins(os.getenv("ALLOWED_ORIGINS")),
    "allow_credentials": True,
    "allow_methods": ["*"],
    "allow_headers": ["*"],
}
app.add_middleware(CORSMiddleware, **CORS)

@app.exception_handler(Exception)
async def unhandled_error(request, exc):
    """Starlette sends this one from outside the middleware above, so it gets the CORS headers here. The
    exception still goes on to the server's log."""
    response = JSONResponse({"detail": "Something went wrong on the server. Try again."}, status_code=500)
    return CORSMiddleware(response, **CORS)

@app.exception_handler(Unavailable)
async def openai_unavailable(request, exc):
    detail = "The answer service isn't responding. Try again in a minute."
    return JSONResponse({"code": "answer_unavailable", "detail": detail}, status_code=503)

@app.get("/")
def home():
    return {"message": "Welcome to the Doc Intel API. Go to /docs for the UI."}

def startup_event():
    with engine.begin() as conn:
        # Each server worker runs this. Without the lock, two of them creating the same new table
        # at once makes one fail to start.
        conn.execute(text("SELECT pg_advisory_xact_lock(463001)"))
        Base.metadata.create_all(bind=conn)
        # create_all doesn't add columns to an existing table
        conn.execute(text("ALTER TABLE documents ADD COLUMN IF NOT EXISTS storage_key VARCHAR"))
        conn.execute(text("ALTER TABLE chunks ADD COLUMN IF NOT EXISTS page_start INTEGER"))
        conn.execute(text("ALTER TABLE chunks ADD COLUMN IF NOT EXISTS page_end INTEGER"))
        conn.execute(text("ALTER TABLE chunks ADD COLUMN IF NOT EXISTS section VARCHAR"))

@app.post("/auth/register", response_model=schemas.UserOut)
def register(user_data: schemas.UserCreate, db: Session = Depends(get_db)):
    # 1. check if user already exists
    existing_user = db.query(models.User).filter(models.User.email == user_data.email).first()
    if existing_user:
        raise HTTPException(status_code=400, detail="Email already registered")
    
    # 2. hash the password
    hashed_pwd = auth.hash_password(user_data.password)
    
    # 3. create new user object
    new_user = models.User(email=user_data.email, password_hash=hashed_pwd)
    
    # 4. save to postgres
    db.add(new_user)
    db.commit()
    db.refresh(new_user)
    
    return new_user

@app.post("/auth/login", response_model=schemas.Token)
# Change user_data: schemas.UserCreate to form_data: OAuth2PasswordRequestForm
def login(form_data: OAuth2PasswordRequestForm = Depends(), db: Session = Depends(get_db)):
    
    # use form_data.username instead of user_data.email
    user = db.query(models.User).filter(models.User.email == form_data.username).first()
    
    if not user or not auth.verify_password(form_data.password, user.password_hash):
        raise HTTPException(
            status_code=401,
            detail="Invalid Credentials",
            headers={"WWW-Authenticate": "Bearer"},
        )

    # create Token
    access_token = auth.create_access_token(data={"sub": user.email})
    
    return {"access_token": access_token, "token_type": "bearer"}

@app.get("/users/me", response_model=schemas.UserOut)
def read_users_me(current_user: models.User = Depends(get_current_user)):
    return current_user

from app.database import SessionLocal # import your session maker
def process_document_task(doc_id: int, storage_key: str):
    # create a fresh database session for this background thread
    db = SessionLocal()
    try:
        with storage.local_copy(storage_key) as file_path:
            passages = make_passages(read_blocks(file_path))

        if not passages:
            storage.delete(storage_key)
            doc = db.query(models.Document).filter(models.Document.id == doc_id).first()
            if doc:
                doc.status = "failed"
            db.commit()
            log.warning("doc %s: no extractable text, marked failed", doc_id)
            return

        log.info("doc %s: embedding %d passages", doc_id, len(passages))
        vectors = get_embeddings([p.content for p in passages])
        for i, (passage, vector) in enumerate(zip(passages, vectors, strict=True)):
            db.add(models.Chunk(
                document_id=doc_id,
                content=passage.content,
                chunk_index=i,
                embedding=vector,
                page_start=passage.page_start,
                page_end=passage.page_end,
                section=passage.section,
            ))
        
        # NEW: Update the status to completed
        doc = db.query(models.Document).filter(models.Document.id == doc_id).first()
        if doc:
            doc.status = "completed"
        
        db.commit()
        log.info("doc %s: completed", doc_id)

    except Exception:
        db.rollback()
        doc = db.query(models.Document).filter(models.Document.id == doc_id).first()
        if doc:
            doc.status = "failed"
        db.commit()
        log.exception("doc %s: processing failed", doc_id)
    finally:
        db.close() # always close your session


def safe_extension(filename: str | None) -> str:
    ext = os.path.splitext((filename or "").replace("\\", "/").rsplit("/", 1)[-1])[1].lower()
    return ext if re.fullmatch(r"\.[a-z0-9]{1,10}", ext) else ""

@app.post("/documents/upload", response_model=schemas.DocumentOut)
async def upload_document(
    background_tasks: BackgroundTasks, # 
    file: UploadFile = File(...), 
    db: Session = Depends(get_db),
    current_user: models.User = Depends(get_current_user)
):
    # the client's filename never reaches the filesystem; only its extension does,
    # because the parser picks a reader by extension
    storage_key = f"{current_user.id}/{uuid.uuid4().hex}{safe_extension(file.filename)}"
    storage.save(storage_key, file.file)

    new_doc = models.Document(
        filename=file.filename,
        storage_key=storage_key,
        user_id=current_user.id
    )
    db.add(new_doc)
    db.commit()
    db.refresh(new_doc)

    # new: trigger the background worker
    background_tasks.add_task(process_document_task, new_doc.id, storage_key)

    return new_doc

@app.get("/documents", response_model=list[schemas.DocumentOut])
def get_my_documents(
    db: Session = Depends(get_db),
    current_user: models.User = Depends(get_current_user)
):
    # only return documents belonging to the logged-in user
    return db.query(models.Document).filter(models.Document.user_id == current_user.id).all()

@app.post("/documents/search", response_model=list[schemas.SearchResult], dependencies=[Depends(question_clock)])
def search_documents(
    search_data: schemas.SearchQuery,
    db: Session = Depends(get_db),
    current_user: models.User = Depends(get_current_user)
):
    with log_request(db, route="search", document_id=search_data.document_id):
        # 1. turn the user's question into a vector
        query_vector = get_embedding(search_data.query)

        # 2. find the most relevant chunks in the database
        relevant_chunks = find_relevant_chunks(
            db,
            query_vector,
            user_id=current_user.id,
            limit=search_data.limit
        )
        # copied out here: writing the log row ends the transaction, and each chunk would be read again
        return [{"content": c.content, "document_id": c.document_id, "chunk_index": c.chunk_index}
                for c in relevant_chunks]

@app.delete("/documents/{doc_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_document(
    doc_id: int, 
    db: Session = Depends(get_db), 
    current_user: models.User = Depends(get_current_user)
):
    # 1. find the document and verify ownership
    doc = db.query(models.Document).filter(
        models.Document.id == doc_id, 
        models.Document.user_id == current_user.id
    ).first()

    if not doc:
        raise HTTPException(status_code=404, detail="Document not found")

    # 2. delete the physical file from the 'uploads' folder
    if doc.storage_key:
        storage.delete(doc.storage_key)

    # 3. delete from DB (this allso automatically deletes all related chunks)
    db.delete(doc)
    db.commit()

    return None

@app.get("/documents/{doc_id}/status")
def get_document_status(
    doc_id: int, 
    db: Session = Depends(get_db), 
    current_user: models.User = Depends(get_current_user)
):
    doc = db.query(models.Document).filter(
        models.Document.id == doc_id, 
        models.Document.user_id == current_user.id
    ).first()

    if not doc:
        raise HTTPException(status_code=404, detail="Document not found")

    return {
        "document_id": doc.id,
        "filename": doc.filename,
        "status": doc.status
    }

@app.post("/documents/chat", dependencies=[Depends(question_clock)])
def chat_with_docs(
    search_data: schemas.SearchQuery,
    db: Session = Depends(get_db),
    current_user: models.User = Depends(get_current_user)
):
    # numbers only: the question's text is never stored for a signed-in user
    with log_request(db, route="chat", document_id=search_data.document_id) as entry:
        entry.result = answer_question(db, search_data.query, user_id=current_user.id, doc_id=search_data.document_id)
    return entry.result


app.include_router(demo.router)
app.router.routes.extend(mcp_server.routes)
