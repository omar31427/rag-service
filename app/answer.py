from app.retrieval import client
from app.config import TOP_K, CHAT_MODEL
import re

CITATION = re.compile(r"\[(\d+)\]")

SYSTEM_PROMPT = """
                    You are a teaching assistant for a university course.
                    Answer the student's question using ONLY the course material provided.
                    If the answer is not in the material, say you don't know and suggest asking the lecturer or the course forum.
                    If the material contains a closely related rule the student should know about, mention it briefly.
                    Do not use outside knowledge, even if you know the answer.
                    Answer in the same language as the question.
                    Keep answers short and clear.
                    Write plain text only. Do not use Markdown: no backticks, asterisks, bullet symbols or headings.
                    Put each point on its own short line. Keep answers to 2-4 lines.
                    After each fact, cite its source number in brackets, like [1].
                """

def build_context(rows):
    parts = []
    for number, (source, page, content, score) in enumerate(rows, start=1):
        first_line = f"[{number}] (source: {source}, page: {page})"
        part = first_line + "\n" + content
        parts.append(part)
    return "\n\n".join(parts)


def generate_answer(question,course_id,rows, translation_cost):    
    context = build_context(rows)

    response = client.chat.completions.create(
        model=CHAT_MODEL,
        messages=[
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": f"Course material:\n{context}\n\nQuestion: {question}"},
        ],
    )

    answer = response.choices[0].message.content
    
    sources = []
    for number, (source, page, content, score) in enumerate(rows, start=1):
        sources.append({
            "number": number,
            "source": source,
            "page": page
        })

    usage = response.usage
    input_tokens = usage.prompt_tokens
    output_tokens = usage.completion_tokens
    cost = usage.prompt_tokens * 0.10 / 1_000_000 + usage.completion_tokens * 0.50 / 1_000_000
    
    cited = {int(n) for n in CITATION.findall(answer)}
    sources = [s for s in sources if s["number"] in cited]

    return_value ={
        "answer": answer,
        "sources": sources,
        "input_tokens": input_tokens,
        "output_tokens": output_tokens,
        "cost": cost,
        "translation_cost": translation_cost
    }
    return return_value

