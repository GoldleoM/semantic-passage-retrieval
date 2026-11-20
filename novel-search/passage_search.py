"""Find the five closest passages using FAISS."""
import faiss


def nearest(index, vector, allowed, approximate=False):
    count = index.ntotal if allowed is None else len(allowed)
    if not count:
        return []
    params = None
    if allowed is not None:
        selector = faiss.IDSelectorBatch(allowed)
        if approximate:
            params = faiss.SearchParametersHNSW()
            params.efSearch = index.hnsw.efSearch
        else:
            params = faiss.SearchParameters()
        params.sel = selector
    scores, ids = index.search(vector, min(5, count), params=params)
    return [(int(pid), float(score)) for pid, score in zip(ids[0], scores[0]) if pid >= 0]
