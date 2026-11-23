from openai import OpenAI
import os
import numpy as np
from app.config import EMBEDDING_MODEL, TOP_K
import hashlib

client = OpenAI()

def embed(texts):
    response = client.embeddings.create(model=EMBEDDING_MODEL, input=texts)
    return [np.array(item.embedding) for item in response.data], response.usage.total_tokens

def embed_single(text):
    vectors, _ = embed([text])
    return vectors[0]
    
def search(conn, vector, course_id, k=TOP_K):
    cur = conn.execute (
            """SELECT source, page, content, 1 - (embedding <=> %s) AS score
            FROM chunks
            WHERE course_id = %s
            ORDER BY embedding <=> %s
            LIMIT %s
            """ 
            , (vector, course_id, vector, k)
        )
    return cur.fetchall()

def embed_chunks(chunks):
    start = 0
    len_chunks = len(chunks)
    total_tokens = 0
    while start < len_chunks:
        batch = chunks[start : start + 100]
        batch_texts = [c["text"] for c in batch]

        end = start + 100
        vectors, batch_tokens = embed(batch_texts)
        for index,v in enumerate(vectors):
            chunks[start + index]["embedding"] = v

        total_tokens += batch_tokens
        start += 100

    return chunks, total_tokens
