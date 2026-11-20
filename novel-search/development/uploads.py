"""Index optional local uploads and add them to the development website."""
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Lock, RLock
from uuid import uuid4

import faiss
from flask import jsonify, request
import numpy as np
import pandas as pd
from werkzeug.utils import secure_filename

from .ingestion import SUPPORTED, chunk_sections, read_book

ROOT = Path(__file__).resolve().parents[1]
MODEL = "sentence-transformers/all-MiniLM-L6-v2"


class Library:
    def __init__(self, model, model_lock, data_dir=None):
        self.root = Path(data_dir or ROOT / 'data')
        self.lock = RLock()
        self.model_lock = model_lock
        self.model = model
        self.books = {}
        self.load_errors = []
        self.root.mkdir(parents=True, exist_ok=True)
        for path in sorted(self.root.glob('*/metadata.json')):
            try:
                book = json.loads(path.read_text(encoding='utf-8'))
                if book.get('model') != MODEL:
                    raise ValueError('Embedding model mismatch; re-import this book.')
                book['flat'] = faiss.read_index(str(path.parent / 'flat.faiss'))
                book['hnsw'] = faiss.read_index(str(path.parent / 'hnsw.faiss'))
                if book['flat'].ntotal != len(book['chunks']) or book['hnsw'].ntotal != len(book['chunks']):
                    raise ValueError('Index and passage count mismatch; re-import this book.')
                self.books[book['id']] = book
            except Exception as exc:
                self.load_errors.append(f'{path.parent.name}: {exc}')

    @staticmethod
    def summary(book):
        return {k: book[k] for k in ('id', 'title', 'author', 'filename', 'passage_count',
                                     'section_count', 'created_at', 'demo')}

    def list_books(self):
        with self.lock:
            return [self.summary(b) for b in self.books.values()]

    def import_book(self, path, progress=lambda _: None, demo=False):
        path = Path(path)
        digest = hashlib.sha256(path.read_bytes()).hexdigest()
        with self.lock:
            for book in self.books.values():
                if book['digest'] == digest:
                    return self.summary(book)
        progress('Reading book and locating chapters…')
        title, author, sections = read_book(path)
        progress('Splitting text into overlapping passages…')
        with self.model_lock:
            chunks = chunk_sections(sections, self.model.tokenizer)
        if not chunks:
            raise ValueError('No passages found in this book.')
        vectors = []
        for start in range(0, len(chunks), 64):
            progress(f'Embedding passages {start+1}–{min(start+64, len(chunks))} of {len(chunks)}…')
            with self.model_lock:
                batch = self.model.encode([c['text'] for c in chunks[start:start+64]],
                                     normalize_embeddings=True, convert_to_numpy=True,
                                     show_progress_bar=False)
            vectors.append(batch)
        vectors = np.ascontiguousarray(np.concatenate(vectors), dtype='float32')
        progress('Building exact and approximate FAISS indexes…')
        flat = faiss.IndexFlatIP(vectors.shape[1])
        flat.add(vectors)
        hnsw = faiss.IndexHNSWFlat(vectors.shape[1], 32, faiss.METRIC_INNER_PRODUCT)
        hnsw.hnsw.efConstruction = 200
        hnsw.hnsw.efSearch = 64
        hnsw.add(vectors)
        book_id = uuid4().hex
        book = {'id': book_id, 'title': 'The Lantern Archive' if demo else title,
                'author': 'Original development sample' if demo else author,
                'filename': path.name, 'digest': digest, 'model': MODEL,
                'created_at': datetime.now(timezone.utc).isoformat(), 'demo': demo,
                'passage_count': len(chunks), 'section_count': len(sections),
                'sections': sections, 'chunks': chunks}
        folder = self.root / book_id
        folder.mkdir()
        faiss.write_index(flat, str(folder / 'flat.faiss'))
        faiss.write_index(hnsw, str(folder / 'hnsw.faiss'))
        # The metadata is the commit marker: only complete books load on restart.
        temporary = folder / 'metadata.tmp'
        temporary.write_text(json.dumps(book, ensure_ascii=False), encoding='utf-8')
        temporary.replace(folder / 'metadata.json')
        book.update(flat=flat, hnsw=hnsw)
        with self.lock:
            self.books[book_id] = book
        return self.summary(book)


def add_uploaded_books(uploads, passages, pages, flat, hnsw):
    # The seven notebook books already have vectors. Append only extra books.
    notebook_ids = set(passages["book_id"])
    passages["demo"] = False
    extra_passages, extra_pages = [], []
    with uploads.lock:
        books = sorted(uploads.books.values(), key=lambda book: book["created_at"])
    for book in books:
        if book["id"] in notebook_ids:
            continue
        vectors = book["flat"].reconstruct_n(0, book["passage_count"])
        flat.add(vectors)
        hnsw.add(vectors)
        for i, section in enumerate(book["sections"]):
            extra_pages.append(dict(book_id=book["id"], pdf_page=i, clean_text=section["text"]))
        for chunk in book["chunks"]:
            extra_passages.append(dict(book_id=book["id"], book=book["title"],
                                       passage=chunk["text"], location=chunk["location"],
                                       pdf_page=chunk["section"], start=chunk["start"],
                                       end=chunk["end"], demo=book["demo"]))
    if extra_passages:
        passages = pd.concat([passages, pd.DataFrame(extra_passages)], ignore_index=True)
        pages = pd.concat([pages, pd.DataFrame(extra_pages)], ignore_index=True)
    return passages, pages


def enable_uploads(app, refresh, uploads):
    worker = ThreadPoolExecutor(max_workers=1)
    jobs = {}
    lock = Lock()
    app.config["MAX_CONTENT_LENGTH"] = 26 * 1024 * 1024

    def queue(path, temp=None, demo=False):
        key = uuid4().hex
        state = dict(id=key, filename=path.name, status="queued", message="Waiting to import…")
        with lock:
            jobs[key] = state

        def update(**values):
            with lock:
                state.update(values)

        def work():
            try:
                update(status="running")
                book = uploads.import_book(path, lambda msg: update(message=msg), demo=demo)
                refresh()
                update(status="done", message="Ready to search", book=book)
            except Exception as error:
                update(status="error", message=str(error))
            finally:
                if temp:
                    temp.cleanup()

        worker.submit(work)
        return jsonify(job_id=key), 202

    @app.post("/api/import")
    def import_book():
        upload = request.files.get("file")
        if not upload or Path(upload.filename).suffix.lower() not in SUPPORTED:
            return jsonify(detail="Choose a TXT, EPUB or text-based PDF."), 400
        temp = TemporaryDirectory(dir=uploads.root)
        path = Path(temp.name) / secure_filename(upload.filename)
        try:
            upload.save(path)
            if path.stat().st_size > 25 * 1024 * 1024:
                temp.cleanup()
                return jsonify(detail="The upload limit is 25 MB per book."), 413
            return queue(path, temp)
        except Exception:
            temp.cleanup()
            raise

    @app.post("/api/demo")
    def demo():
        return queue(ROOT / "sample" / "the-lantern-archive.txt", demo=True)

    @app.get("/api/jobs/<key>")
    def job_status(key):
        with lock:
            if key not in jobs:
                return jsonify(detail="Import status expired. Check your library."), 404
            return jsonify(jobs[key])
