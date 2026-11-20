"""Read and split books uploaded through the optional development website."""
from io import BytesIO
from pathlib import Path
import re
import zipfile

from bs4 import BeautifulSoup
from ebooklib import epub
from pypdf import PdfReader

MAX_TEXT = 8_000_000
SUPPORTED = {'.txt', '.epub', '.pdf'}


def clean(text):
    text = text.replace('\r\n', '\n').replace('\r', '\n').replace('\x00', '')
    return re.sub(r'\n{3,}', '\n\n', re.sub(r'[^\S\n]+', ' ', text)).strip()


def read_book(path):
    path = Path(path)
    title, author = path.stem.replace('_', ' '), ''
    sections = []
    if path.suffix.lower() == '.txt':
        raw = path.read_bytes()
        try:
            text = raw.decode('utf-8-sig')
        except UnicodeDecodeError:
            text = raw.decode('cp1252')
        text = clean(text)
        headings = list(re.finditer(r'(?im)^(?:chapter|book|part)\s+[^\n]{1,100}$', text))
        if headings:
            prefix = text[:headings[0].start()].strip()
            if prefix:
                sections.append({'label': 'Opening', 'text': prefix})
            for i, heading in enumerate(headings):
                end = headings[i+1].start() if i+1 < len(headings) else len(text)
                sections.append({'label': heading.group().strip(), 'text': text[heading.end():end].strip()})
        else:
            sections = [{'label': 'Full text', 'text': text}]
    elif path.suffix.lower() == '.epub':
        with zipfile.ZipFile(path) as archive:
            if sum(i.file_size for i in archive.infolist()) > 100_000_000:
                raise ValueError('EPUB expands beyond the 100 MB development limit.')
            if 'META-INF/encryption.xml' in archive.namelist():
                encryption = archive.read('META-INF/encryption.xml')
                if b'EncryptedData' in encryption:
                    raise ValueError('This EPUB has encrypted resources. Use an unencrypted text export.')
        book = epub.read_epub(str(path), options={'ignore_ncx': True})
        titles, authors = book.get_metadata('DC', 'title'), book.get_metadata('DC', 'creator')
        title = titles[0][0] if titles else title
        author = authors[0][0] if authors else ''
        for item_id, linear in book.spine:
            if linear == 'no':
                continue
            item = book.get_item_with_id(item_id)
            if not item or isinstance(item, epub.EpubNav):
                continue
            soup = BeautifulSoup(item.get_content(), 'html.parser')
            for tag in soup(['script', 'style', 'nav']):
                tag.decompose()
            heading = soup.find(['h1', 'h2', 'h3'])
            sections.append({'label': clean(heading.get_text(' ')) if heading else f'Section {len(sections)+1}',
                             'text': clean(soup.get_text('\n'))})
    elif path.suffix.lower() == '.pdf':
        reader = PdfReader(BytesIO(path.read_bytes()))
        if reader.is_encrypted:
            raise ValueError('This PDF is encrypted. Use an unencrypted copy.')
        sections = [{'label': f'PDF page {i+1}', 'text': clean(page.extract_text() or '')}
                    for i, page in enumerate(reader.pages)]
        if reader.metadata and reader.metadata.title:
            title = reader.metadata.title
    else:
        raise ValueError('Supported file types: TXT, EPUB and text-based PDF.')
    sections = [s for s in sections if s['text'].strip()]
    size = sum(len(s['text']) for s in sections)
    if size < 80:
        raise ValueError('Not enough readable text. Scanned PDFs require OCR before import.')
    if size > MAX_TEXT:
        raise ValueError('Book exceeds the 8 million character development limit.')
    return str(title), str(author), sections


def chunk_sections(sections, tokenizer, max_tokens=220, overlap=40):
    """Use token offsets to retain exact text; prefer sentence boundaries."""
    chunks = []
    for section_id, section in enumerate(sections):
        text = section['text']
        offsets = tokenizer(text, add_special_tokens=False, return_offsets_mapping=True,
                            truncation=False, verbose=False)['offset_mapping']
        start = 0
        while start < len(offsets):
            end = min(start + max_tokens, len(offsets))
            if end < len(offsets):
                for candidate in range(end, max(start + max_tokens // 2, start + overlap + 1), -1):
                    if text[offsets[candidate-1][0]:offsets[candidate-1][1]].endswith(('.', '!', '?')):
                        end = candidate
                        break
            char_start, char_end = offsets[start][0], offsets[end-1][1]
            passage = text[char_start:char_end]
            if passage.strip():
                chunks.append({'id': len(chunks), 'section': section_id, 'location': section['label'],
                               'start': char_start, 'end': char_end, 'text': passage})
            if end == len(offsets):
                break
            start = max(start + 1, end - overlap)
    return chunks
