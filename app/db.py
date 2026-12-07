import psycopg
from pgvector.psycopg import register_vector
import os
from app.config import DB_HOST, POSTGRES_PORT, POSTGRES_DB, POSTGRES_USER, POSTGRES_PASSWORD

def connect():
    conn = psycopg.connect(host=DB_HOST, port=POSTGRES_PORT, dbname=POSTGRES_DB,
                           user=POSTGRES_USER, password=POSTGRES_PASSWORD)
    register_vector(conn)
    return conn

def update_chunks(chunks,course_id,conn,filename=""):
    
    conn.execute(
        "DELETE FROM chunks WHERE course_id = %s AND source = %s", (course_id,filename)
    )
    for chunk in chunks:
        conn.execute(
            "INSERT INTO chunks(course_id, source, page, content, embedding) VALUES (%s, %s, %s, %s, %s)",
            (course_id, chunk["source"], chunk["page"], chunk["text"],chunk["embedding"])
        )
    return len(chunks)

def remove_missing_sources(conn, course_id, sources):
    removed = set()
    cur = conn.execute(
        "DELETE FROM chunks WHERE course_id = %s AND NOT (source = any(%s)) RETURNING source",
        (course_id,sources)
    )

    cur = conn.execute(
        "DELETE FROM files WHERE course_id = %s AND NOT (source = any(%s)) RETURNING source", 
        (course_id,sources)
    )
    removed.update(row[0] for row in cur.fetchall())

    return sorted(removed)
    
def update_files(file, course_id, conn, file_hash):
    conn.execute(
        "DELETE FROM files WHERE course_id = %s AND source = %s", (course_id,file.filename)
        )

    conn.execute(
        """INSERT INTO files (course_id, source, file_hash, updated_at)
        VALUES (%s, %s, %s, now())
        ON CONFLICT (course_id, source)
        DO UPDATE SET file_hash = EXCLUDED.file_hash, updated_at = now()
        """,
        (course_id, file.filename, file_hash)
    )
