"""Publish one verified notebook build. Restart the server to load it."""
import hashlib
import argparse
import json
from pathlib import Path
import re
import shutil
import uuid

import faiss
import numpy as np
import pandas as pd


ROOT = Path(__file__).resolve().parents[1]
RELEASES = ROOT / "data" / "releases"
FILES = ("cleaned_pages.txt", "cleaned_passages.txt", "passage_embeddings.npy",
         "passages.faiss", "passages_hnsw.faiss")


def checksum(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def active_release():
    pointer = RELEASES / "current.txt"
    if not pointer.is_file():
        raise RuntimeError("Run Novel_Search.ipynb and python -m maintenance.release before starting the site.")
    return verify_release(pointer.read_text(encoding="utf-8").strip())


def verify_release(name):
    if not re.fullmatch("[0-9a-f]{32}", name):
        raise ValueError("Invalid release ID in current.txt.")
    folder = RELEASES / name
    manifest = json.loads((folder / "manifest.json").read_text(encoding="utf-8"))
    for filename in FILES:
        if checksum(folder / filename) != manifest["sha256"][filename]:
            raise ValueError(f"Release file failed its integrity check: {filename}")
    return folder


def publish(source):
    RELEASES.mkdir(parents=True, exist_ok=True)
    release_id = uuid.uuid4().hex
    folder = RELEASES / release_id
    folder.mkdir()
    for name in FILES:
        shutil.copyfile(source / name, folder / name)

    pages = pd.read_csv(folder / FILES[0], sep="\t", keep_default_na=False)
    passages = pd.read_csv(folder / FILES[1], sep="\t", keep_default_na=False)
    vectors = np.load(folder / FILES[2], mmap_mode="r", allow_pickle=False)
    catalogue = json.loads((ROOT / "full_series.json").read_text(encoding="utf-8"))
    titles = {book["book_id"]: book["title"] for book in catalogue}
    indexed_titles = dict(passages[["book_id", "book"]].drop_duplicates().itertuples(index=False, name=None))
    if indexed_titles != titles or len(titles) != 7:
        raise ValueError("Expected the seven novels in full_series.json.")
    if vectors.shape != (len(passages), 384) or vectors.dtype != np.float32:
        raise ValueError("Embedding shape or type differs from the passage table.")
    if not np.allclose(np.linalg.norm(vectors, axis=1), 1, atol=0.001):
        raise ValueError("The embedding matrix contains invalid vectors.")
    if not np.array_equal(passages.pid, np.arange(len(passages))):
        raise ValueError("Passage IDs must be in FAISS row order.")
    text = pages.set_index(["book_id", "pdf_page"], verify_integrity=True).clean_text.to_dict()
    for row in passages.itertuples():
        page = text[row.book_id, row.pdf_page]
        if not 0 <= row.start < row.end <= len(page) or page[row.start:row.end] != row.passage:
            raise ValueError(f"Source reference mismatch at passage {row.pid}.")
    for filename in FILES[3:]:
        index = faiss.read_index(str(folder / filename))
        if (index.ntotal, index.d) != vectors.shape:
            raise ValueError(f"Wrong index dimensions in {filename}.")
        for start in range(0, index.ntotal, 1024):
            batch = vectors[start:start + 1024]
            if not np.array_equal(index.reconstruct_n(start, len(batch)), batch):
                raise ValueError(f"Vector mismatch in {filename} at batch {start}.")

    manifest = {"release": release_id, "books": catalogue, "passages": len(passages),
                "pages_with_text": len(pages), "sha256": {name: checksum(folder / name) for name in FILES}}
    (folder / "manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    activate(release_id)
    return manifest


def activate(name):
    verify_release(name)
    pointer = RELEASES / (uuid.uuid4().hex + ".tmp")
    pointer.write_text(name, encoding="utf-8")
    pointer.replace(RELEASES / "current.txt")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--activate", help="Select an existing verified release")
    args = parser.parse_args()
    if args.activate:
        activate(args.activate)
        print(f"Activated {args.activate}")
    else:
        result = publish(ROOT / "full_index")
        print(f"Activated {result['release']} with {result['passages']} passages.")
