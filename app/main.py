from fastapi import FastAPI, File, UploadFile, Form, HTTPException, Header, Depends, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field
from app.answer import generate_answer 
from app.retrieval import multi_language_search
from app.db import connect, remove_missing_sources
from typing import Annotated
from app.config import ALLOWED_EXTENSIONS, EMBEDDING_PRICE_PER_M, SERVICE_API_KEY, MIN_SCORE
from app.ingest import ingest_file, needs_processing, validate_file_types, hash_file
from fastapi.security import APIKeyHeader
import secrets
import openai
import logging
import psycopg
import pypdf



app = FastAPI()
api_key_header = APIKeyHeader(name="X-Api-Key", auto_error=False)
logger = logging.getLogger(__name__)

class Source(BaseModel):
    number: int
    source: str
    page: int

class AskRequest(BaseModel):
    course_id: int
    question: str = Field(max_length = 1000)

class ManifestRequest(BaseModel):
    course_id: int
    sources: list[str]

class AskResponse(BaseModel):
    answer: str
    sources: list[Source] | None

class IngestResponse(BaseModel):
    file_updated: str
    status: str
    chunks_updated: int = 0
    total_tokens: int = 0
    cost: float = 0.0


def verify_api_key(api_key: Annotated[str | None, Depends(api_key_header)]):
    if api_key is None or not secrets.compare_digest(api_key, SERVICE_API_KEY):
        raise HTTPException(status_code=401, detail="Invalid or missing api key")

@app.exception_handler(psycopg.OperationalError)
def database_unavailable(request: Request, exc: psycopg.OperationalError):
    logger.error("Database error: %s", exc)
    return JSONResponse(status_code=503, content={"detail": "Database unavailable, try again later"})

@app.exception_handler(openai.APIError)
def ai_api_error(request: Request, exc: openai.APIError):
    logger.error("API error: %s", exc)
    return JSONResponse(status_code=503, content={"detail": "AI api unavailable, try again later"})


@app.post("/ask", dependencies=[Depends(verify_api_key)])
def ask(request: AskRequest)-> AskResponse:
    with connect() as conn:
        rows, cost = multi_language_search(conn, request.question, request.course_id)

    if not rows or rows[0][3] < MIN_SCORE:
        return {
        "answer":"i dont know",
        "sources": []
        }
    generated_answer = generate_answer(request.question, request.course_id, rows, cost)
    return generated_answer


@app.post("/ingest", dependencies=[Depends(verify_api_key)])
def ingest(
    course_id: Annotated[int, Form()],
    files: Annotated[list[UploadFile], File()]
)-> list[IngestResponse]:

    if not validate_file_types(files):
        raise HTTPException(
                    status_code=400,
                    detail=f"Unsupported file detected, Please Upload only .pdf or .txt files"
                )

    result = []
    try:

        for file in files:
            file_hash = hash_file(file)
            with connect() as conn:
                if not needs_processing(file, course_id, conn, file_hash):
                    result.append({
                        "file_updated": file.filename,
                        "status": "unchanged"
                        })
                    continue 
                print(f"going to ingest")
                try:
                    total_tokens, num_chunks_updated = ingest_file(file, course_id, conn, file_hash)
                except UnicodeDecodeError:
                    raise HTTPException(status_code=400, detail=f"{file.filename}: text files must be UTF-8")
            result.append({
                "file_updated": file.filename,
                "status": "updated",
                "chunks_updated": num_chunks_updated,
                "total_tokens": total_tokens,
                "cost": total_tokens * EMBEDDING_PRICE_PER_M / 1_000_000,
            })
    except pypdf.errors.PdfReadError:
        raise HTTPException(status_code=400, detail="there was a problem reading the files")
    return result

@app.post("/sync-manifest", dependencies=[Depends(verify_api_key)])
def sync_manifest(request: ManifestRequest):
    with connect() as conn:
        removed = remove_missing_sources(conn, request.course_id, request.sources)
    return {"removed": removed}

@app.get("/health")
def health():
    return {"status": "ok"}