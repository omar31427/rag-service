from pypdf import PdfReader
from pathlib import Path
import re
from app.config import CHUNK_SIZE, CHUNKS_OVERLAP

HEADER_FOOTER = re.compile(r"\d+ \d+ • .+|\d+\.\d+ • .+ \d+")

def chunk_text(text, size=CHUNK_SIZE, overlap=CHUNKS_OVERLAP):
    if overlap >= size:
        raise ValueError("overlap must be smaller than size")

    chunks = []
    start = 0
    while start < len(text):
        end = start + size
        if end < len(text):
            last_space = text.rfind(" ", start, end)
            if last_space > start:
                end = last_space

        chunks.append(text[start : end].strip())
        if start + size >= len(text):   # this chunk reached the end of the text
            break
        
        position = max(end - overlap, start + 1)    # never look back before this chunk
        new_start = text.find(" ", position) + 1    # +1 = first letter after the space
        if new_start <= start or new_start > end:   # didn't move forward, or jumped too far
            new_start = end
        
        start = new_start

    return chunks

def make_chunk_dicts(source, page, chunks):
    dictated_chunks = []
    for chunk in chunks:
        dictated_chunks.append({
            "source": source,
            "page": page+1,
            "text": chunk
        })
    return dictated_chunks

def extract_pages(upload):
    ext = Path(upload.filename).suffix.lower()

    if ext == ".pdf":
        reader = PdfReader(upload.file)
        return [page.extract_text() for page in reader.pages]
    if ext == ".txt":
        text = upload.file.read().decode("utf-8")
        return [text]          # the whole file counts as one page

    raise ValueError(f"Unsupported file type: {ext}")

def get_chunks_in_dicts(file):

    pages = extract_pages(file)

    chunks_in_dicts = []
    for index,page in enumerate(pages):
        cleaned_page = clean_page(page, index)
        if not cleaned_page.strip():
            continue
        cleaned_page = " ".join(cleaned_page.split())
        chunks = chunk_text(cleaned_page, size=CHUNK_SIZE, overlap=CHUNKS_OVERLAP)

        chunks_in_dicts.extend(make_chunk_dicts(file.filename,index,chunks))

    return chunks_in_dicts

def clean_page(text,index) -> str:
    if index != 0 and "Chapter Outline" in text:
        return ""

    text_lines = [" ".join(line.split()) for line in text.splitlines()]   
    text_lines = [line for line in text_lines if 'Access for free at openstax.org' != line]
    text_lines = [line for line in text_lines if not HEADER_FOOTER.fullmatch(line)]
    
    return "\n".join(text_lines)
