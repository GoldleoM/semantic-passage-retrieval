"""Serve the seven novels indexed by Novel_Search.ipynb."""
import argparse
from pathlib import Path
import json
import os
import re
import sys
from threading import BoundedSemaphore, Lock
from time import perf_counter

PRODUCTION = os.environ.get("PASSAGE_MODE") != "development"
if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=8000)
    parser.add_argument("--dev", action="store_true", help="Open the local development library with uploads")
    args = parser.parse_args()
    PRODUCTION = not args.dev
if PRODUCTION:
    os.environ.setdefault("HF_HUB_OFFLINE", "1")
if os.name == "nt" and (Path(sys.prefix) / "conda-meta").is_dir():
    # The pip CPU wheel supplies the generic backend. Conda may also have older AVX2 bindings.
    os.environ.setdefault("FAISS_OPT_LEVEL", "generic")

import faiss
from flask import Flask, jsonify, request
import numpy as np
import pandas as pd
from sentence_transformers import SentenceTransformer
from werkzeug.exceptions import HTTPException

from maintenance.release import active_release
from passage_search import nearest

ROOT = Path(__file__).resolve().parent
MAIN_BOOK_IDS = {book["book_id"] for book in json.loads((ROOT / "full_series.json").read_text(encoding="utf-8"))}
DATA = active_release() if PRODUCTION else ROOT / "full_index"
app = Flask(__name__)
search_slots = BoundedSemaphore(2)
encoder = SentenceTransformer("sentence-transformers/all-MiniLM-L6-v2")
encoder_lock = Lock()
if not PRODUCTION:
    from development.uploads import Library, add_uploaded_books, enable_uploads
    uploads = Library(encoder, encoder_lock)


def load_files():
    # Row i in the text file describes vector i in both indexes.
    passages = pd.read_csv(DATA / "cleaned_passages.txt", sep="\t", keep_default_na=False)
    pages = pd.read_csv(DATA / "cleaned_pages.txt", sep="\t", keep_default_na=False)
    embeddings = np.load(DATA / "passage_embeddings.npy", mmap_mode="r")
    flat = faiss.read_index(str(DATA / "passages.faiss"))
    hnsw = faiss.read_index(str(DATA / "passages_hnsw.faiss"))
    if embeddings.shape != (flat.ntotal, flat.d) or embeddings.shape != (hnsw.ntotal, hnsw.d):
        raise ValueError("Index dimensions differ from the saved embeddings.")
    if not np.array_equal(passages["pid"], np.arange(flat.ntotal)):
        raise ValueError("The passage table differs from the index.")

    passages["location"] = "PDF page " + passages["pdf_page"].astype(str)
    passages["demo"] = False
    if not PRODUCTION:
        passages, pages = add_uploaded_books(uploads, passages, pages, flat, hnsw)
    page_text = pages.set_index(["book_id", "pdf_page"])["clean_text"]
    return passages, page_text, flat, hnsw


library = load_files()


def refresh_library():
    global library
    library = load_files()


if not PRODUCTION:
    enable_uploads(app, refresh_library, uploads)
else:
    app.config["MAX_CONTENT_LENGTH"] = 16384


@app.get("/healthz")
def health():
    return jsonify(ready=True, release=DATA.name, passages=library[2].ntotal)


@app.errorhandler(HTTPException)
def request_error(error):
    return jsonify(detail=error.description), error.code


@app.after_request
def response_headers(response):
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Referrer-Policy"] = "no-referrer"
    response.headers["Content-Security-Policy"] = (
        "default-src 'self'; img-src 'self' data:; object-src 'none'; "
        "base-uri 'none'; frame-ancestors 'none'; form-action 'self'")
    if request.path.startswith("/api/"):
        response.headers["Cache-Control"] = "no-store"
    return response


@app.get("/")
def home():
    return app.send_static_file("index.html")


@app.get("/api/library")
def list_books():
    passages = library[0]
    books = []
    for book_id, rows in passages.groupby("book_id", sort=False):
        books.append({"id": book_id, "title": rows.iloc[0]["book"],
                      "passage_count": len(rows), "demo": bool(rows.iloc[0]["demo"])})
    return jsonify(books=books, warnings=[] if PRODUCTION else uploads.load_errors, uploads_enabled=not PRODUCTION)


@app.post("/api/search")
def search():
    if not search_slots.acquire(blocking=False):
        return jsonify(detail="Search is busy. Please try again shortly."), 429, {"Retry-After": "1"}
    try:
        return search_passages()
    finally:
        search_slots.release()


def search_passages():
    started = perf_counter()
    passages, _, flat, hnsw = library
    body = request.get_json()
    if not isinstance(body, dict):
        return jsonify(detail="Send a JSON object containing a query."), 400
    if body.get("book_id") is not None and not isinstance(body["book_id"], str):
        return jsonify(detail="Choose a valid book."), 400
    if not isinstance(body.get("related", False), bool):
        return jsonify(detail="Related must be true or false."), 400
    query = body.get("query", "")
    if not isinstance(query, str) or not query.strip() or len(query) > 1000:
        return jsonify(detail="Enter a question of up to 1000 characters."), 400
    query = query.strip()
    mode = body.get("mode", "flat")
    if mode not in ("flat", "hnsw"):
        return jsonify(detail="Choose FlatIP or HNSW."), 400

    # A name lookup requires a mention. A question uses semantic search.
    rows = passages
    book_id = body.get("book_id")
    if book_id:
        rows = rows[rows["book_id"] == book_id]
        if rows.empty:
            return jsonify(detail="Book not found."), 404
    term = query.rstrip("?!.,")
    mention = None
    if not body.get("related") and re.fullmatch(r"[\w]+(?:[-’'][\w]+)*", term):
        mention = term
        pattern = r"(?<!\w)" + re.escape(term) + r"(?!\w)"
        rows = rows[rows["passage"].str.contains(pattern, case=False)]
    allowed = rows.index.to_numpy(dtype="int64") if book_id or mention else None

    with encoder_lock:
        if len(encoder.tokenizer.encode(query)) > encoder.max_seq_length:
            return jsonify(detail="Please use a shorter question."), 400
        vector = encoder.encode([query], convert_to_numpy=True).astype("float32")
    faiss.normalize_L2(vector)
    encoded = perf_counter()
    exact = nearest(flat, vector, allowed)
    exact_done = perf_counter()
    approx = nearest(hnsw, vector, allowed, approximate=True)
    search_done = perf_counter()

    selected = exact if mode == "flat" else approx
    results = []
    for pid, similarity in selected:
        row = passages.iloc[pid]
        results.append(dict(id=pid, book_id=row.book_id, book_title=row.book,
                            location=row.location, text=row.passage, score=similarity,
                            page=int(row.pdf_page),
                            start=int(row.start), end=int(row.end)))

    exact_ids = {pid for pid, score in exact[:5]}
    approx_ids = {pid for pid, score in approx[:5]}
    timing = dict(embedding_ms=1000 * (encoded - started),
                  flat_ms=1000 * (exact_done - encoded), hnsw_ms=1000 * (search_done - exact_done),
                  total_ms=1000 * (perf_counter() - started))
    return jsonify(query=query, mode=mode, mention=mention, results=results, timing=timing,
                   release=DATA.name,
                   raw_top5_overlap=len(exact_ids & approx_ids) / max(1, len(exact_ids)))


@app.get("/api/books/<book_id>/passages/<int:pid>")
def context(book_id, pid):
    if request.args.get("release", DATA.name) != DATA.name:
        return jsonify(detail="The library was updated. Run your search again."), 409
    passages, page_text, _, _ = library
    if pid >= len(passages) or passages.iloc[pid].book_id != book_id:
        return jsonify(detail="Passage not found."), 404
    row = passages.iloc[pid]
    text = page_text.loc[(book_id, row.pdf_page)]
    left, right = max(0, row.start - 1000), min(len(text), row.end + 1000)
    def neighboring_page(number, take_tail):
        key = (book_id, number)
        if key not in page_text.index:
            return None
        neighbor = page_text.loc[key]
        # End the preview at a word boundary. The exact match stays on its own page.
        if len(neighbor) > 650:
            if take_tail:
                neighbor = "…" + neighbor[-650:].partition(" ")[2]
            else:
                neighbor = neighbor[:650].rpartition(" ")[0] + "…"
        label = f"PDF page {number}" if book_id in MAIN_BOOK_IDS else ("Previous section" if take_tail else "Next section")
        return dict(location=label, text=neighbor)

    return jsonify(title=row.book, location=row.location, before=text[left:row.start],
                   passage=text[row.start:row.end], after=text[row.end:right],
                   previous=neighboring_page(int(row.pdf_page) - 1, True) if left == 0 else None,
                   following=neighboring_page(int(row.pdf_page) + 1, False) if right == len(text) else None,
                   has_more_before=bool(left > 0), has_more_after=bool(right < len(text)))


if __name__ == "__main__":
    from waitress import serve
    if encoder.encode(["library search"], show_progress_bar=False).shape != (1, library[2].d):
        raise RuntimeError("The installed encoder differs from the index.")
    print(f"Open http://127.0.0.1:{args.port}", flush=True)
    serve(app, host="127.0.0.1", port=args.port, threads=4, connection_limit=64,
          channel_timeout=30, max_request_body_size=app.config["MAX_CONTENT_LENGTH"],
          max_request_header_size=16384)
