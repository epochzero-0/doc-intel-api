from fastapi import FastAPI, Depends, HTTPException, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy import inspect, text
from sqlalchemy.orm import Session
from app.database import engine, Base, get_db
from app import models, schemas, auth, demo, limits, mcp_server, uploads
from app.chat import answer_question
from app.dependencies import get_current_user
from app.openai_client import Unavailable, question_clock, record_calls
from app.request_log import log_request
from fastapi.security import OAuth2PasswordRequestForm 
from contextlib import asynccontextmanager
import asyncio
import ctypes
import gc
import logging
import os
import re
import uuid
from concurrent.futures import ThreadPoolExecutor
from fastapi import UploadFile, File
from app.processing import embedder
from app.processing.embedder import get_embedding, make_passages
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
app.add_middleware(uploads.BodyLimit)
app.add_middleware(CORSMiddleware, **CORS)  # the last one added is outermost, so a refused body gets the headers too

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

@app.exception_handler(limits.Refused)
async def refused(request, exc):
    return JSONResponse({"code": exc.code, "detail": exc.detail}, status_code=exc.status_code)

@app.get("/")
def home():
    return {"message": "Welcome to the Doc Intel API. Go to /docs for the UI."}

ADDED_COLUMNS = [
    ("documents", "storage_key", "VARCHAR"),
    ("chunks", "page_start", "INTEGER"),
    ("chunks", "page_end", "INTEGER"),
    ("chunks", "section", "VARCHAR"),
]

def startup_event():
    with engine.begin() as conn:
        # Each server worker runs this. Without the lock, two of them creating the same new table
        # at once makes one fail to start.
        conn.execute(text("SELECT pg_advisory_xact_lock(463001)"))
        Base.metadata.create_all(bind=conn)
        # create_all doesn't add columns to an existing table. ALTER TABLE waits for every question being answered, and
        # new ones wait behind it, even with IF NOT EXISTS and nothing to add: so it runs only for a missing column.
        for table, column, kind in ADDED_COLUMNS:
            if column not in {c["name"] for c in inspect(conn).get_columns(table)}:
                conn.execute(text(f"ALTER TABLE {table} ADD COLUMN {column} {kind}"))

@app.post("/auth/register", response_model=schemas.UserOut)
def register(user_data: schemas.UserCreate, db: Session = Depends(get_db)):
    # 1. check if user already exists
    existing_user = db.query(models.User).filter(models.User.email == user_data.email).first()
    if existing_user:
        raise HTTPException(status_code=400, detail="Email already registered")
    
    # 2. hash the password
    hashed_pwd = auth.hash_password(user_data.password)
    
    # 3. create new user object, unless today's new accounts are used up
    limits.check_registrations(db)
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

def get_embeddings(texts: list[str]) -> list[list[float]]:
    """What process_document_task calls."""
    uploads.check_passages(texts)
    return embedder.get_embeddings(texts)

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


# One document is read at a time in each server process, in the order they came. The rest stay "processing".
reader = ThreadPoolExecutor(max_workers=1, thread_name_prefix="reader")

def read_document(doc_id: int, storage_key: str, row_id: int):
    """Reads it, then puts what that cost in the upload's row."""
    with record_calls() as calls:
        process_document_task(doc_id, storage_key)
    with SessionLocal() as db:
        limits.finish_upload(db, row_id, status=200, cost_usd=sum(c.cost_usd for c in calls))
    give_back_memory()

def give_back_memory():
    """What reading a file used stays with the process unless it's handed back, and the server has 1 GB. Linux only."""
    gc.collect()
    try:
        ctypes.CDLL("libc.so.6").malloc_trim(0)
    except (OSError, AttributeError):
        pass

async def read_in_turn(*args):
    # waiting here holds no thread of the pool the routes run in
    await asyncio.wrap_future(reader.submit(read_document, *args))

def safe_extension(filename: str | None) -> str:
    ext = os.path.splitext((filename or "").replace("\\", "/").rsplit("/", 1)[-1])[1].lower()
    return ext if re.fullmatch(r"\.[a-z0-9]{1,10}", ext) else ""

@app.post("/documents/upload", response_model=schemas.DocumentOut)
def upload_document(
    background_tasks: BackgroundTasks,
    file: UploadFile = File(...), 
    db: Session = Depends(get_db),
    current_user: models.User = Depends(get_current_user)
):
    # the client's filename never reaches the filesystem; only its extension does,
    # because the parser picks a reader by extension
    extension = safe_extension(file.filename)
    uploads.check_file(file.file, extension)
    storage_key = f"{current_user.id}/{uuid.uuid4().hex}{extension}"
    new_doc, row_id = limits.take_upload(db, user=current_user, filename=file.filename, storage_key=storage_key)
    try:
        storage.save(storage_key, file.file)
    except Exception:
        db.delete(new_doc)
        limits.finish_upload(db, row_id, status=500, cost_usd=0.0)
        raise
    db.refresh(new_doc)
    accepted = schemas.DocumentOut.model_validate(new_doc)

    background_tasks.add_task(read_in_turn, new_doc.id, storage_key, row_id)
    # FastAPI lets go of these two only after the background task, which may wait a while for its turn
    file.file.close()
    db.close()
    return accepted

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
    user_id = current_user.id
    limits.check_question(search_data.query)
    row_id = limits.take_account_question(db, user=current_user, route="search", document_id=search_data.document_id)
    with log_request(db, route="search", row_id=row_id):
        # 1. turn the user's question into a vector
        query_vector = get_embedding(search_data.query)

        # 2. find the most relevant chunks in the database
        relevant_chunks = find_relevant_chunks(
            db,
            query_vector,
            user_id=user_id,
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
    user_id = current_user.id
    limits.check_question(search_data.query)
    # the row holds numbers only: the question's text is never stored for a signed-in user
    row_id = limits.take_account_question(db, user=current_user, route="chat", document_id=search_data.document_id)
    with log_request(db, route="chat", row_id=row_id) as entry:
        entry.result = answer_question(db, search_data.query, user_id=user_id, doc_id=search_data.document_id)
    return entry.result


app.include_router(demo.router)
app.router.routes.extend(mcp_server.routes)
