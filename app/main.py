from fastapi import FastAPI, File, UploadFile, Form, HTTPException
from pydantic import BaseModel, Field
from app.answer import generate_answer 
from app.retrieval import search, embed_single
from app.db import connect
from typing import Annotated
from app.config import ALLOWED_EXTENSIONS, EMBEDDING_PRICE_PER_M
from app.ingest import ingest_file, needs_processing, validate_file_types, hash_file

app = FastAPI()


class Source(BaseModel):
    number: int
    source: str
    page: int

class AskRequest(BaseModel):
    course_id: int
    question: str = Field(max_length = 1000)

class AskResponse(BaseModel):
    answer: str
    sources: list[Source] | None

class IngestResponse(BaseModel):
    file_updated: str
    chunks_updated: int
    total_tokens: int
    cost: float


@app.post("/ask")
def ask(request: AskRequest)-> AskResponse:
    with connect() as conn:
        rows = search(conn, embed_single(request.question), request.course_id)

    if not rows or rows[0][3] < 0.2:
        return {
        "answer":"i dont know",
        "sources": []
        }
    return generate_answer(request.question, request.course_id, rows)
    return 


@app.post("/ingest")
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
    for file in files:
        file_hash = hash_file(file)
        with connect() as conn:
            if not needs_processing(file, course_id, conn, file_hash):
                continue
            total_tokens, num_chunks_updated = ingest_file(file, course_id, conn, file_hash)
        result.append({
            "file_updated": file.filename,
            "chunks_updated": num_chunks_updated,
            "total_tokens": total_tokens,
            "cost": total_tokens * EMBEDDING_PRICE_PER_M / 1_000_000,
        })
    return result