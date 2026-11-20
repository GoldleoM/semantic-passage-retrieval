# Passage — semantic search across seven novels

The teaching notebook, **Novel_Search.ipynb**, opens the PDFs in **full_pdfs/**. **full_series.json** identifies one edition of each main novel by name, page count, starting page and SHA-256 fingerprint. The two identical copies of *Half-Blood Prince* contribute one book. The companion titles are outside this collection.

The completed build has **3,386 nonempty source pages and 10,426 passages**. Locations refer to the page number shown by the PDF viewer. The books use different layouts and several have poor bookmarks or OCR errors. Full text coverage here means the extractable story text of these supplied editions.

## Present the project

Use the [viva guide for the basic FAISS version](<Viva Guide - Basic FAISS.docx>) to rehearse the pipeline and demo.

| File | What to show |
| --- | --- |
| [Novel_Search.ipynb](Novel_Search.ipynb) | Extract and clean the PDF text, split it into passages, compute embeddings, then save the text, NumPy array and FAISS indexes. |
| [app.py](app.py) | Flask loads the saved files, accepts the question and sends results and page references to the browser. |
| [passage_search.py](passage_search.py) | The selected FAISS index returns up to five eligible passages in cosine-similarity order. |

Try **Hermione** to show an exact name lookup. Then select the first book and ask **What does the Mirror of Erised show someone who looks into it?** Open the source page to show how to check the answer.

## Run the website on this computer

Use Python 3.11 or newer. From the `novel-search` folder, launch the active release.

```powershell
python app.py --port 8002
```

Open [the website](http://127.0.0.1:8002) or [its health check](http://127.0.0.1:8002/healthz). When the site is already running on that port, open it directly. Running `python app.py` defaults to port 8000. In Anaconda on Windows, the app selects the generic FAISS CPU backend to avoid conflicts with older native bindings. For the notebook and evaluation, use the project's `.venv` interpreter.

For a fresh installation, create the virtual environment and install dependencies with `.\.venv\Scripts\python.exe -m pip install -r requirements.txt`. Run the notebook with that interpreter at least once to obtain the MiniLM weights and build the corpus, then publish the build as described below. The production process uses the local model cache by default.

## Rebuild the corpus

1. Run **Novel_Search.ipynb** from top to bottom. The cells extract the PDF pages, check data quality, clean text, split pages into passages, normalize the embeddings, build two indexes, and run an example query. A changed PDF fingerprint requires reviewing the corresponding edition and starting page in **full_series.json**.
2. Select the completed build with `.\.venv\Scripts\python.exe -m maintenance.release`. It copies the five runtime files into a new folder in `data/releases/`, checks every source offset and indexed vector, and switches the active pointer only after validation succeeds.
3. Restart `app.py`. The running process keeps its loaded index until restart. The new release ID and passage count appear at `/healthz`. To roll back, run `python -m maintenance.release --activate PREVIOUS_RELEASE_ID` with the project interpreter and restart.

| File in full_index/ | Purpose |
| --- | --- |
| cleaned_books/*.txt | Readable text for each novel with page labels |
| cleaned_pages.txt | Source text for the context reader |
| cleaned_passages.txt | Passage IDs, book IDs, PDF pages, character offsets and text |
| passage_embeddings.npy | Normalized matrix with 384 values per passage |
| passages.faiss | Exact inner-product search |
| passages_hnsw.faiss | Approximate HNSW search |

The older preview artifacts remain in `notebook_data/`. The production process loads only the verified active release. Original PDFs, extracted texts and index files are outside the Flask static directory.

## Demonstrate the search

Select *Deathly Hallows* and ask **What did Harry tell Albus Severus about choosing a Hogwarts house?** The first result in the exact-search evaluation is on PDF page 397. Select **Read surrounding context** to see the highlighted passage and, when the excerpt reaches a page edge, a labeled excerpt from the neighboring page. Search **Hermione** to see whole-word mentions. **Search for related passages** switches to meaning-based search.

### Explain the pipeline to a professor

1. Clean each PDF page and group sentences into passages of up to 200 encoder tokens. A neighboring passage can repeat one sentence. We keep the page number and exact character offsets so the reader can check the source.
2. Compute one 384-dimensional embedding per passage and normalize it to length one. At search time, embed and normalize the question using the same MiniLM model.
3. Ask FAISS for five nearest passage IDs. Look up their text, book and PDF page, then show the results in the order returned. Similarity measures how close two vectors are. It does not establish whether the text answers the question.

### Check search quality

The [evaluation questions](evaluation/questions.tsv) include 22 answerable questions and 8 with unsupported premises. Across the 22 answerable questions, exact FAISS search put a labeled answer first 6 times and within the first five 11 times. All 8 unsupported questions returned nearby passages. For the Cup question, the first hit sets up the scene on PDF page 411 and the second shows the graveyard on page 412.

Run `python -m evaluation.evaluate_search` from this folder to regenerate the [per-question results](evaluation/results.json). A hit must match the labeled book, page and answer phrase. Equivalent evidence on another page can be missed by this measure.

## Supporting code

- `development/` handles local TXT, EPUB and PDF uploads when you launch `python app.py --dev`.
- `maintenance/` verifies, publishes and selects an index release.
- `evaluation/` holds the questions, evaluation script and results.
- `tests/` checks search, page references and book imports. Run `python -m unittest discover -s tests` from this folder.

## Deployment

This configuration is for one private server. For a network deployment, run `app.py` under a supervised service account, put an authenticated HTTPS reverse proxy in front of the loopback port, and point its health check at `/healthz`. Keep the runtime files and model cache private. Give release write access to the operator. Configure the service supervisor to restart the process after interruption. The launcher limits simultaneous searches and returns HTTP 429 with a retry interval when busy. No hosting account, public domain, or TLS endpoint is configured in this project.
