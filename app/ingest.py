from app.chunking import get_chunks_in_dicts
import hashlib
from app.db import update_chunks
from app.retrieval import embed_chunks
from pathlib import Path
from app.config import ALLOWED_EXTENSIONS, PIPELINE_VERSION
from app.db import update_chunks, update_files

def ingest_file(file, course_id, conn,file_hash):
    file_chunks_in_dicts = get_chunks_in_dicts(file)

    embedded_chunks, total_tokens = embed_chunks(file_chunks_in_dicts)

    num_chunks_updated = update_chunks(embedded_chunks,course_id, conn,file.filename)
    update_files(file, course_id, conn, file_hash)

    return total_tokens, num_chunks_updated

def needs_processing(file,course_id,conn, file_hash):
    cur = conn.execute (
            """SELECT 1
            FROM files
            WHERE course_id = %s
            AND source = %s
            AND file_hash = %s
            LIMIT 1
            """ 
            , (course_id, file.filename, file_hash)
        )
    if cur.fetchone() is not None:
        return False
    return True

def validate_file_types(files):
    for file in files:
        ext = Path(file.filename or "").suffix.lower()

        if ext not in ALLOWED_EXTENSIONS:
            return False
        
    return True


def hash_file(upload):
    data = upload.file.read()
    upload.file.seek(0)
    h = hashlib.sha256()
    h.update(data)
    h.update(PIPELINE_VERSION.encode())
    print(f"returning hash")
    return h.hexdigest()