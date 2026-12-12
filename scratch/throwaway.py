from pypdf import PdfReader
from app.chunking import clean_page

reader = PdfReader('/home/omarab/moodle-dev/rag-service/data/ch_functions.pdf')
pages = [page.extract_text() for page in reader.pages]

new_pages =[]
for index,page in enumerate(pages):
    cleaned_page = clean_page(page,index)
    if cleaned_page == "":
        continue
    new_pages.append(" ".join(cleaned_page.split()))
print(f'num of pages: {len(new_pages)}')
print(f'line 2: {new_pages[1]}')
print('\n#####\n')
print(repr(pages[1].splitlines()[-3:]))