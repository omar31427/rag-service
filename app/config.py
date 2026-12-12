from dotenv import load_dotenv
import os
load_dotenv()

POSTGRES_PASSWORD = os.getenv("POSTGRES_PASSWORD")
POSTGRES_DB = os.getenv("POSTGRES_DB","rag")
POSTGRES_USER = os.getenv("POSTGRES_USER","rag")
POSTGRES_PORT = int(os.getenv("DB_PORT",5433))
DB_HOST = os.getenv("DB_HOST","localhost")
EMBEDDING_MODEL=os.getenv("EMBEDDING_MODEL","text-embedding-3-small")
CHAT_MODEL=os.getenv("CHAT_MODEL","gpt-6-luna")
ALLOWED_EXTENSIONS = {".txt", ".pdf"}
EMBEDDING_PRICE_PER_M = 0.02
SERVICE_API_KEY = os.getenv("SERVICE_API_KEY")
if not SERVICE_API_KEY:
    raise RuntimeError("SERVICE_API_KEY is not set in .env")
TOP_K = 16
MIN_SCORE = 0.3
PIPELINE_VERSION = "2.2"
CANDIDATES = 30
PER_QUERY_MIN = 2
CHUNK_SIZE = 500
CHUNKS_OVERLAP = 100