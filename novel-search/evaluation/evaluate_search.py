"""Check the five passages returned by exact FAISS search against labeled evidence."""
import csv
import json
from pathlib import Path
import re
from statistics import median
from time import perf_counter

import faiss
import pandas as pd
from sentence_transformers import SentenceTransformer

from passage_search import nearest


ROOT = Path(__file__).resolve().parents[1]
EVAL = ROOT / "evaluation"


def summarize(rows):
    positives = [q for q in rows if q["book"]]
    negatives = [q for q in rows if not q["book"]]
    return {
        "answerable": len(positives),
        "top1": sum(bool(q["hits"] and q["hits"][0]["gold"]) for q in positives),
        "hit5": sum(any(hit["gold"] for hit in q["hits"]) for q in positives),
        "unsupported": len(negatives),
        "unsupported_with_results": sum(bool(q["hits"]) for q in negatives),
        "median_ms": round(median(q["ms"] for q in rows), 1),
    }


def main():
    with (EVAL / "questions.tsv").open(encoding="utf-8", newline="") as stream:
        questions = list(csv.DictReader(stream, delimiter="\t"))
    data = ROOT / "full_index"
    table = pd.read_csv(data / "cleaned_passages.txt", sep="\t", keep_default_na=False)
    index = faiss.read_index(str(data / "passages.faiss"))
    model = SentenceTransformer("sentence-transformers/all-MiniLM-L6-v2")
    model.encode(["warm up"])
    for q in questions:
        started = perf_counter()
        vector = model.encode([q["query"]], convert_to_numpy=True).astype("float32")
        faiss.normalize_L2(vector)
        allowed = None
        if q["scope"]:
            allowed = table.index[table.book_id == q["scope"]].to_numpy(dtype="int64")
        hits = nearest(index, vector, allowed)
        q["ms"] = round(1000 * (perf_counter() - started), 2)
        q["hits"] = []
        for pid, cosine in hits:
            row = table.iloc[pid]
            gold = (row.book_id == q["book"] and str(row.pdf_page) in q["pages"].split(",")
                    and bool(re.search(q["evidence"], row.passage, re.I)))
            q["hits"].append(dict(pid=pid, book=row.book_id, page=int(row.pdf_page),
                                  cosine=round(cosine, 5), gold=gold))
    metrics = {"all": summarize(questions), "held_out": summarize([q for q in questions if q["split"] == "test"])}
    report = dict(method="Exact FAISS cosine similarity", k=5, metrics=metrics, questions=questions)
    (EVAL / "results.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps(metrics, indent=2))


if __name__ == "__main__":
    main()
