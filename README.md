# Course Assistant: RAG service

The backend of a Moodle plugin ([block_coursebot](../moodle-block_coursebot)) that lets students ask questions about their course and get answers **only from that course's material**, with a citation for every claim. It works in **English, Hebrew and Arabic**, splits multi-part questions so each part gets answered, and stays in sync with the course: when a teacher adds, changes, hides or deletes a file, only that file is re-processed or removed.

## Architecture

```mermaid
flowchart LR
    S[Student in Moodle] -->|question| B[block_coursebot<br/>external function]
    T[Teacher in Moodle] -->|Sync| SY[sync.php]
    B -->|POST /ask + API key| API[FastAPI service]
    SY -->|POST /ingest, /sync-manifest| API
    API -->|rewrite and translate query,<br/>generate answer| LLM[OpenAI chat model]
    API -->|embeddings| EMB[OpenAI embeddings]
    API <-->|vector search| DB[(Postgres + pgvector)]
```

## How it works

### Ingestion (`/ingest`)
1. **Extract** the text of each page (PDFs with a text layer, and UTF-8 `.txt` files).
2. **Clean** each page before chunking:
   - drop page headers and footers (page numbers, chapter titles, the publisher footer) and video/multimedia link lines;
   - drop blank pages;
   - drop the **next chapter's first page**, which the source PDFs included at the end of each chapter. Without this, a question about a topic the course doesn't teach got answered from that stray page.
3. **Chunk** the cleaned text into 500-character pieces with a 100-character overlap, cut at word boundaries. Each chunk keeps its source file and page number, which become the citation.
4. **Embed** the chunks (OpenAI `text-embedding-3-small`, in batches of 100) and store them in Postgres with pgvector, per course.

Each file's **hash** (SHA-256 of the file plus a `PIPELINE_VERSION`) is stored. On the next sync, unchanged files are skipped, so re-syncing a course costs nothing. When the cleaning or chunking code changes, bumping `PIPELINE_VERSION` makes every file reprocess automatically.

Files that no longer exist in the course (deleted or hidden by the teacher) are removed with `/sync-manifest`: Moodle sends the full list of current files, and the service deletes the chunks of every other file in that course.

### Answering a question (`/ask`)
1. **Rewrite the query.** One small LLM call returns the question in English plus its separate parts. Two problems drove this:
   - **Language bias:** Hebrew questions were matched to the only Hebrew document (the syllabus) even when the answer was in an English chapter, and Arabic questions scored low against everything. Searching with an English version fixes this. The **original** question is still searched too, so material written in Hebrew or Arabic is still found.
   - **Multi-part questions:** in "When is the loops assignment due and what does break do?", the `break` part matched many chapter pages and pushed the one syllabus chunk with the deadline out of the results. Each part now gets its own search.
2. **Search** with every query (original, English, each part) using cosine similarity in pgvector, 30 candidates each.
3. **Select** the chunks: every query first gets its own best `PER_QUERY_MIN` (2) chunks in, so no part of the question is drowned out by another; the remaining slots are filled with the highest-scoring chunks overall, up to `TOP_K` (16).
4. **Threshold:** if the best chunk scores below `MIN_SCORE` (0.3), the service answers "I don't know" **without calling the LLM**. This is what makes out-of-scope questions get refused.
5. **Answer:** the LLM gets the selected chunks, numbered, with a system prompt that allows only the course material, requires a `[n]` citation for each claim and answers in the student's language. Only the sources the answer actually cites are returned.

## Evaluation

`eval/questions.json` holds 45 questions written the way students ask them: 20 in English, 12 in Hebrew and 13 in Arabic. I generated them with an AI assistant and checked every expected page against the PDFs. 20 of them need more than one source (sometimes across different files), and 4 are out-of-scope traps that must be refused.

`python -m eval.run_eval` tests **retrieval** (no answer generation) and reports:
- **hit@1:** the top chunk is one of the expected pages;
- **recall@k:** the share of expected pages found among the chunks sent to the model;
- **refusals:** for out-of-scope questions, the best score stays under the threshold.

| Step | hit@1 | recall@k | refusals |
|---|---|---|---|
| Baseline | 21/41 | 0.73 | 2/4 |
| + PDF cleaning | 20/41 | 0.74 | 2/4 |
| + translated query | 28/41 | 0.87 | 1/4 |
| + threshold 0.3, 500-char chunks, query decomposition with per-query slots | **30/41** | **0.93** | **4/4** |

What each step fixed:
- **Cleaning** barely moved the totals, but fixed real errors: answers came from the duplicated chapter page, and a question about a topic the course doesn't cover was answered from the stray next-chapter page.
- **Translation** was the biggest gain: Hebrew hit@1 went from 5/11 to 9/11, and Arabic from 6/12 to 10/12.
- **Threshold 0.3:** searching with several queries raises every score a little, including irrelevant ones. 0.3 sits in the gap between the out-of-scope questions (0.16–0.27) and the weakest real question.
- **Smaller chunks and decomposition** fixed multi-part questions. In 900-character chunks, the syllabus deadline was buried in a chunk about the course in general. At 500 characters it has its own chunk, and each part of the question gets its own search. `TOP_K` went from 8 to 16 at the same time, so the model still receives about the same amount of text.

Results of each run are in `eval/results_*.txt`. Because the query rewrite uses the model's default temperature, results vary by about ±1 question between runs.

## Cost

Prices: chat model $0.10 per million input tokens and $0.50 per million output tokens; embeddings $0.02 per million tokens.

| | Cost | How it was measured |
|---|---|---|
| Answering one question | ~$0.0002 | from the token counts returned by the API during development |
| Query rewrite, per question | ~$0.00005 | the full 45-question eval run cost $0.0020 in rewrite calls |
| Query embeddings | negligible | a few short queries per question |
| Indexing the demo course (4 chapters + syllabus) | < $0.001 | from the embedding token counts returned by `/ingest` |

So about **$0.00025 per question**. At university scale, say 20,000 students × 50 questions per semester (one million questions), that's roughly **$250 per semester**, and the rewrite step is about 20% of it.

## API

All endpoints except `/health` require the header `X-Api-Key: <SERVICE_API_KEY>`. A wrong or missing key gives `401`; if the database or the OpenAI API is down, the service returns `503`.

| Endpoint | Request | Response |
|---|---|---|
| `GET /health` | | `{"status": "ok"}` |
| `POST /ask` | JSON: `{"course_id": 2, "question": "..."}` (question up to 1000 characters) | `{"answer": "...", "sources": [{"number": 1, "source": "ch_loops.pdf", "page": 13}]}` |
| `POST /ingest` | multipart form: `course_id`, one or more `files` (.pdf or .txt) | one entry per file: `{"file": "...", "status": "updated" or "unchanged", "chunks_updated": 63, "total_tokens": 9000, "cost": 0.00018}` |
| `POST /sync-manifest` | JSON: `{"course_id": 2, "sources": ["ch_loops.pdf", "syllabus.txt"]}` | `{"removed": ["old_notes.pdf"]}` |

`/sync-manifest` deletes **every** file of that course not in the list, so an empty list clears the course. Only call it after successfully listing the course's files.

Example:
```bash
curl -X POST http://localhost:8001/ask \
  -H "X-Api-Key: $SERVICE_API_KEY" -H "Content-Type: application/json" \
  -d '{"course_id": 2, "question": "What is the difference between break and continue?"}'
```

## Running it

Requires Docker (with Docker Compose) and an OpenAI API key.

```bash
git clone <this repo> rag-service && cd rag-service

# 1. Configuration
cp .env.example .env          # then edit .env: OpenAI key, a database password, a long random SERVICE_API_KEY
python3 -c "import secrets; print(secrets.token_urlsafe(32))"   # one way to generate SERVICE_API_KEY

# 2. Start Postgres + the API (API on http://localhost:8001)
docker compose up -d --build

# 3. Create the tables (first run only)
docker compose exec -T db psql -U rag -d rag < schema.sql

# 4. Check it's up
curl http://localhost:8001/health

# 5. Index some material
export SERVICE_API_KEY=$(grep '^SERVICE_API_KEY' .env | cut -d= -f2-)
curl -X POST http://localhost:8001/ingest -H "X-Api-Key: $SERVICE_API_KEY" \
  -F course_id=2 -F files=@path/to/chapter.pdf -F files=@path/to/syllabus.txt
```

To run the evaluation (from your machine, against the same database on port 5433):
```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
python -m eval.run_eval
```

To connect it to Moodle, install the [block_coursebot](../moodle-block_coursebot) plugin and set its service URL (from inside moodle-docker: `http://host.docker.internal:8001`) and API key.

## Limitations and next steps

- **Cleaning rules are tuned to the OpenStax PDFs** used for the demo (their header and footer format, the "Chapter Outline" page). Other material would need its own rules, or a configurable cleaning step. Scanned PDFs without a text layer aren't supported (no OCR).
- **The evaluation set is small** (45 questions), and the 0.3 threshold was chosen from the same set. A larger, separate test set would make that choice more reliable. The eval measures retrieval only; scoring the final answers (by hand or with an LLM as judge) is the next step.
- **The query rewrite adds an LLM call** (about 0.5 s and about 20% of the cost) and makes results vary slightly between runs. A **self-hosted multilingual embedding model** (e.g. bge-m3) could replace the translation part: no extra call at question time, and course text wouldn't need to leave the university's servers for embedding.
- **Hybrid search** (pgvector plus Postgres full-text search) would help with exact terms like `elif` or "מועד א'", which embeddings sometimes miss.
- **Structure-aware chunking** (splitting on headings, e.g. the syllabus sections) would keep related lines together better than fixed 500-character windows.
- **Access control is per course.** Hidden files are excluded, but Moodle's per-student availability rules (dates, groups, completion) aren't applied to individual chunks.
- **The file name is the source key**, so two activities with the same file name in one course would overwrite each other. Using the activity id plus the file name would fix that.
- **Large syncs run inside the web request.** For courses with many files, the sync should move to a Moodle ad-hoc (background) task.
