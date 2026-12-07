"""Extract one chapter from an OpenStax book PDF into your Windows Downloads folder.

Usage (from the rag-service folder, with the venv on):
    python scratch/extract_chapter.py path/to/book.pdf            # list the chapters
    python scratch/extract_chapter.py path/to/book.pdf 8          # extract chapter 8
    python scratch/extract_chapter.py path/to/book.pdf 8 ch_strings.pdf
"""
import glob
import re
import sys
from pathlib import Path

from pypdf import PdfReader, PdfWriter

OUTLINE_ENTRY = re.compile(r"(\d+)\.1\s+(.+)")   # first outline line, e.g. "6.1 Defining functions"


def find_chapters(reader):
    """Return a list of (chapter_number, first_pdf_page, first_section_title), pages 1-based."""
    chapters = []
    for page_number, page in enumerate(reader.pages, start=1):
        text = page.extract_text() or ""
        if "Chapter Outline" not in text:
            continue
        after_outline = text.split("Chapter Outline", 1)[1]
        for line in after_outline.splitlines():
            match = OUTLINE_ENTRY.match(line.strip())
            if match:
                chapters.append((int(match.group(1)), page_number, match.group(2).strip()))
                break
    return chapters


def downloads_folder():
    """Windows Downloads folder when running in WSL, otherwise ~/Downloads."""
    candidates = [p for p in glob.glob("/mnt/c/Users/*/Downloads")
                  if not any(skip in p.lower() for skip in ("public", "default", "all users"))]
    folder = Path(candidates[0]) if candidates else Path.home() / "Downloads"
    folder.mkdir(parents=True, exist_ok=True)
    return folder


def main():
    if len(sys.argv) < 2:
        print(__doc__)
        sys.exit(1)

    reader = PdfReader(sys.argv[1])
    chapters = find_chapters(reader)
    if not chapters:
        sys.exit("No chapters found (no 'Chapter Outline' pages).")

    if len(sys.argv) == 2:
        for number, start, first_section in chapters:
            print(f"Chapter {number:>2}  starts at PDF page {start:>4}  ({first_section})")
        return

    wanted = int(sys.argv[2])
    starts = {number: start for number, start, _ in chapters}
    if wanted not in starts:
        sys.exit(f"Chapter {wanted} not found. Run without a chapter number to list them.")

    start = starts[wanted]
    later = [s for s in starts.values() if s > start]
    end = min(later) - 1 if later else len(reader.pages)   # stop before the next chapter

    writer = PdfWriter()
    for page_index in range(start - 1, end):
        writer.add_page(reader.pages[page_index])

    name = sys.argv[3] if len(sys.argv) > 3 else f"ch_{wanted}.pdf"
    out = Path(sys.argv[1]).parent / name
    with open(out, "wb") as f:
        writer.write(f)
    print(f"Chapter {wanted}: PDF pages {start}-{end} ({end - start + 1} pages) -> {out}")


if __name__ == "__main__":
    main()
