from openai import OpenAI
import os
import numpy as np
from app.config import EMBEDDING_MODEL, TOP_K
import hashlib
import re
from app.config import TOP_K, CHAT_MODEL

client = OpenAI()

NON_ENGLISH_SCRIPT = re.compile(r"[\u0590-\u05FF\u0600-\u06FF]")

SYSTEM_PROMPT_TRANSLATE = """
                    You are a teaching assistant for a university course.
                    you are being used to power a chatbot in moodle so accuracy is important
                    only translate text that is not in english, keep python code or key words like if else for while etc
                    only translate dont explain dont anything else to the output except for the translated text
                """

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

def needs_translation(question) -> bool:
    return NON_ENGLISH_SCRIPT.search(question) is not None

def translate_into_english(question):
    response = client.chat.completions.create(
            model=CHAT_MODEL,
            messages=[
                {"role": "system", "content": SYSTEM_PROMPT_TRANSLATE},
                {"role": "user", "content": f":\nQuestion: {question}"},
            ],
        )
    translated_question = response.choices[0].message.content

    usage = response.usage
    input_tokens = usage.prompt_tokens
    output_tokens = usage.completion_tokens
    cost = usage.prompt_tokens * 0.10 / 1_000_000 + usage.completion_tokens * 0.50 / 1_000_000

    return translated_question, cost

def multi_language_search(conn, question, course_id, k=TOP_K):
    embedded_question = embed_single(question)
    rows = search(conn, embedded_question, course_id, k)
    cost = 0
    if needs_translation(question):
        translated_question, cost = translate_into_english(question)
        embedded_question = embed_single(translated_question)
        rows.extend(search(conn, embedded_question, course_id, k))

    best = {}
    for row in rows:
        key = row[:3]
        if key not in best or row[3] > best[key][3]:
            best[key] = row

    rows_sorted = sorted(best.values(), key = lambda r: r[3], reverse = True)
    return rows_sorted[:k], cost