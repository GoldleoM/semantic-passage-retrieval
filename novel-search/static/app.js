const $ = (id) => document.getElementById(id);
let books = [], selectedBook = null, searching = false;
let uploadsEnabled = false;
const pendingJobs = new Set();
let scopeVersion = 0;
const prompts = [
  ['hp-3', 'Who gave Harry the Marauder’s Map?', 'Why did Hermione use a Time-Turner?'],
  ['hp-1', 'How did Harry catch his first Golden Snitch?', 'Where did Hagrid tell Harry he was a wizard?'],
  ['hp-2', 'How did Harry get into the Chamber of Secrets?', 'Why did Dobby visit Harry?'],
  ['hp-4', 'Where did the Triwizard Cup take Harry and Cedric?', 'How did Harry breathe underwater?'],
  ['hp-5', 'Where did Dumbledore’s Army practise?', 'Who could see the thestrals?'],
  ['hp-6', 'What did Harry find in the old Potions textbook?', 'What memory did Slughorn give Harry?'],
  ['hp-7', 'What did Harry tell Albus Severus on the train platform?', 'Where did Harry find the sword of Gryffindor?']
];
let promptIndex = 0;

function showPrompt(animate = false) {
  const pool = prompts.filter(([id]) => selectedBook ? id === selectedBook : books.some(b => b.id === id));
  const choices = pool.flatMap(([, first, second]) => [first, second]);
  $('prompt-strip').hidden = !choices.length;
  if (!choices.length) return;
  const button = $('example-question');
  button.disabled = false;
  button.textContent = choices[promptIndex % choices.length];
  if (animate) {
    button.classList.remove('fresh');
    void button.offsetWidth;
    button.classList.add('fresh');
  }
}

function switchTheme(dark) {
  document.documentElement.dataset.theme = dark ? 'night' : 'day';
  $('theme-switch').setAttribute('aria-pressed', String(dark));
  $('theme-label').textContent = dark ? 'Day mode' : 'Night mode';
  $('theme-switch').querySelector('span').textContent = dark ? '☀' : '☾';
  document.querySelector('meta[name="theme-color"]').content = dark ? '#211e26' : '#f7f4ed';
}
try { switchTheme(localStorage.getItem('passage-theme') === 'night'); } catch { switchTheme(false); }
$('theme-switch').addEventListener('click', () => {
  const dark = document.documentElement.dataset.theme !== 'night';
  switchTheme(dark);
  try { localStorage.setItem('passage-theme', dark ? 'night' : 'day'); } catch {}
});

const hero = document.querySelector('.hero');
const fineMotion = matchMedia('(hover: hover) and (pointer: fine) and (prefers-reduced-motion: no-preference)');
let glideFrame = 0;
hero.addEventListener('pointermove', event => {
  if (!fineMotion.matches || glideFrame) return;
  glideFrame = requestAnimationFrame(() => {
    glideFrame = 0;
    const box = hero.getBoundingClientRect();
    const x = (event.clientX - box.left) / box.width - .5;
    const y = (event.clientY - box.top) / box.height - .5;
    hero.style.setProperty('--glide-x', (x * 18) + 'px');
    hero.style.setProperty('--glide-y', (y * 12) + 'px');
    hero.style.setProperty('--bank', (x * 3) + 'deg');
    hero.style.setProperty('--moon-x', (-x * 9) + 'px');
  });
});
hero.addEventListener('pointerleave', () => {
  cancelAnimationFrame(glideFrame);
  glideFrame = 0;
  for (const property of ['--glide-x', '--glide-y', '--bank', '--moon-x']) hero.style.removeProperty(property);
});
$('shuffle-question').addEventListener('click', () => {
  promptIndex++;
  showPrompt(true);
  hero.classList.remove('dispatch');
  void hero.offsetWidth;
  hero.classList.add('dispatch');
});
$('example-question').addEventListener('click', () => {
  if (searching) return;
  $('query').value = $('example-question').textContent;
  $('search-form').requestSubmit();
});
$('nav-search').addEventListener('click', event => {
  event.preventDefault();
  $('query').focus();
});

function node(tag, text, className) {
  const element = document.createElement(tag);
  if (text !== undefined) element.textContent = text;
  if (className) element.className = className;
  return element;
}

function notice(message, error = false) {
  $('notice').textContent = message;
  $('notice').className = `notice${error ? ' error' : ''}`;
  $('notice').hidden = !message;
}

async function api(path, options = {}) {
  const response = await fetch(path, options);
  let data;
  try { data = await response.json(); }
  catch { throw new Error('The server returned an unexpected response. Check that it is still running.'); }
  if (!response.ok) {
    const message = typeof data.detail === 'string' ? data.detail : 'Request failed. Check your input and try again.';
    throw new Error(message);
  }
  return data;
}

function selectBook(id) {
  selectedBook = id;
  scopeVersion++;
  promptIndex = 0;
  showPrompt();
  $('all-books').classList.toggle('active', !id);
  $('all-books').setAttribute('aria-pressed', String(!id));
  document.querySelectorAll('[data-book]').forEach(button => {
    button.classList.toggle('active', button.dataset.book === id);
    button.setAttribute('aria-pressed', String(button.dataset.book === id));
  });
  $('search-scope').textContent = id ? books.find(b => b.id === id)?.title || 'selected book' : 'all books';
  $('results-section').hidden = true;
  notice('');
}

async function refreshLibrary() {
  const data = await api('/api/library');
  books = data.books;
  uploadsEnabled = data.uploads_enabled;
  $('add-books').hidden = !uploadsEnabled;
  $('upload-formats').hidden = !uploadsEnabled;
  $('book-count').textContent = books.length;
  $('passage-count').textContent = `${books.reduce((n, b) => n + b.passage_count, 0).toLocaleString()} passages indexed`;
  $('book-list').replaceChildren();
  for (const book of books) {
    const button = node('button', undefined, 'library-item');
    button.dataset.book = book.id;
    button.title = book.title;
    button.setAttribute('aria-label', 'Search ' + book.title);
    button.setAttribute('aria-pressed', String(book.id === selectedBook));
    const volume = Number(/^hp-([1-7])$/.exec(book.id)?.[1] || 0);
    const numeral = ['','I','II','III','IV','V','VI','VII'][volume];
    const cover = node('span', undefined, 'jacket');
    cover.setAttribute('aria-hidden', 'true');
    const stamp = node('canvas');
    const shortTitle = book.title.replace(/^Harry Potter and the /i, '');
    cover.append(node('span', numeral ? 'Vol. ' + numeral : 'Edition', 'volume'), stamp,
      node('span', shortTitle, 'book-name'));
    button.append(cover, node('small', `${book.passage_count.toLocaleString()} passages`, 'book-note'));
    button.addEventListener('click', () => selectBook(book.id));
    $('book-list').append(button);
    paintJacket(stamp, volume, getComputedStyle(cover).color);
  }
  if (selectedBook && !books.some(b => b.id === selectedBook)) selectedBook = null;
  $('all-books').classList.toggle('active', !selectedBook);
  document.querySelectorAll('[data-book]').forEach(b => b.classList.toggle('active', b.dataset.book === selectedBook));
  $('welcome').hidden = !uploadsEnabled || books.length > 0;
  const sample = books.find(b => b.demo);
  $('sample-panel').hidden = !uploadsEnabled || !!sample;
  $('suggestions').hidden = !sample;
  showPrompt();
  if (data.warnings.length) notice(`Some saved books could not be loaded: ${data.warnings.join(' ')}`, true);
}

async function watchJob(jobId, label) {
  if (pendingJobs.has(jobId)) return;
  pendingJobs.add(jobId);
  localStorage.setItem('passage-jobs', JSON.stringify([...pendingJobs]));
  const row = node('div', undefined, 'job');
  const heading = node('strong', label || 'Importing book');
  const message = node('span', 'Queued…');
  row.append(heading, message);
  $('jobs').append(row);
  let networkFailures = 0;
  try {
    while (true) {
      let job;
      try { job = await api(`/api/jobs/${jobId}`); networkFailures = 0; }
      catch (error) {
        if (++networkFailures >= 3) throw error;
        await new Promise(resolve => setTimeout(resolve, 1500));
        continue;
      }
      heading.textContent = job.filename;
      message.textContent = job.message;
      if (job.status === 'error') throw new Error(job.message);
      if (job.status === 'done') {
        row.className = 'job done';
        await refreshLibrary();
        setTimeout(() => row.remove(), 7000);
        break;
      }
      await new Promise(resolve => setTimeout(resolve, 1000));
    }
  } catch (error) {
    row.className = 'job error';
    message.textContent = error.message;
  } finally {
    pendingJobs.delete(jobId);
    localStorage.setItem('passage-jobs', JSON.stringify([...pendingJobs]));
  }
}

async function uploadFiles(files) {
  if (!uploadsEnabled) return;
  notice('');
  const selected = [...files];
  if (selected.length > 7) { notice('Add up to seven books at a time.', true); return; }
  for (const file of selected) {
    if (!/\.(txt|epub|pdf)$/i.test(file.name)) { notice(`${file.name}: choose TXT, EPUB or PDF.`, true); continue; }
    if (file.size > 25 * 1024 * 1024) { notice(`${file.name} is larger than 25 MB.`, true); continue; }
    const form = new FormData();
    form.append('file', file);
    try {
      const result = await api('/api/import', { method: 'POST', body: form });
      void watchJob(result.job_id, file.name);
    } catch (error) { notice(`${file.name}: ${error.message}`, true); }
  }
  $('file-input').value = '';
}

async function openContext(result, release) {
  try {
    const data = await api(`/api/books/${result.book_id}/passages/${result.id}?release=${encodeURIComponent(release)}`);
    $('context-title').textContent = data.title;
    $('context-location').textContent = data.location;
    $('context-text').replaceChildren(
      node('span', `${data.has_more_before ? '…' : ''}${data.before}`),
      node('mark', data.passage),
      node('span', `${data.after}${data.has_more_after ? '…' : ''}`)
    );
    for (const [side, adjacent] of [['before', data.previous], ['after', data.following]]) {
      if (!adjacent) continue;
      const section = node('section', undefined, 'adjacent-page');
      section.append(node('strong', adjacent.location), node('p', adjacent.text));
      if (side === 'before') $('context-text').prepend(section);
      else $('context-text').append(section);
    }
    $('context-dialog').showModal();
    $('context-dialog').scrollTop = 0;
  } catch (error) { notice(error.message, true); }
}

function renderResults(data) {
  $('results').replaceChildren();
  const count = data.results.length;
  const noun = count === 1 ? 'passage' : 'passages';
  $('results-title').textContent = data.mention
    ? (count ? `${count} ${noun} mentioning “${data.mention}”` : `No passages mention “${data.mention}”`)
    : `${count} matching ${noun}`;
  $('results-note').textContent = data.mention
    ? (count ? 'Mentions are highlighted in the text.' : 'No occurrence found in the indexed text for this search. Check the spelling or search by meaning.')
    : 'Closest passages by cosine similarity. Open a passage to check the scene.';
  $('find-related').hidden = !data.mention;
  $('metrics').hidden = false;
  $('results-time').textContent = `${(data.timing.total_ms / 1000).toFixed(2)}s · ${data.mode === 'flat' ? 'Exact' : 'Approximate'} search`;
  data.results.forEach((result, i) => {
    const card = node('article', undefined, 'result-card');
    const meta = node('div', undefined, 'card-meta');
    meta.append(node('span', String(i + 1).padStart(2, '0'), 'rank'),
      node('span', `${result.book_title} · ${result.location}`, 'card-source'),
      node('span', `${result.score.toFixed(3)} cosine`, 'similarity'));
    const bottom = node('div', undefined, 'card-bottom');
    const context = node('button', 'Read surrounding context');
    context.addEventListener('click', () => openContext(result, data.release));
    bottom.append(node('span', `Passage ${result.id + 1} · ${result.location}`), context);
    const quote = node('blockquote', result.text);
    if (data.mention) {
      // The API returns a single word with optional internal apostrophes or hyphens.
      const pattern = new RegExp(`(?<![\\p{L}\\p{N}_])${data.mention}(?![\\p{L}\\p{N}_])`, 'giu');
      quote.replaceChildren();
      let start = 0;
      for (const match of result.text.matchAll(pattern)) {
        quote.append(result.text.slice(start, match.index), node('mark', match[0]));
        start = match.index + match[0].length;
      }
      quote.append(result.text.slice(start));
    }
    card.append(meta, quote, bottom);
    $('results').append(card);
  });
  $('metrics-values').replaceChildren();
  const metrics = [['Query embedding', `${data.timing.embedding_ms.toFixed(1)} ms`],
    ['FlatIP + collection', `${data.timing.flat_ms.toFixed(2)} ms`],
    ['HNSW + collection', `${data.timing.hnsw_ms.toFixed(2)} ms`],
    ['Raw top-five overlap', `${(data.raw_top5_overlap * 100).toFixed(0)}%`]];
  metrics.forEach(([label, value]) => {
    const metric = node('div', label);
    metric.append(node('strong', value));
    $('metrics-values').append(metric);
  });
  $('results-section').hidden = false;
  $('results-title').focus({preventScroll: true});
  $('results-section').scrollIntoView({block: 'start'});
}

$('search-form').addEventListener('submit', async event => {
  event.preventDefault();
  const query = $('query').value.trim();
  if (searching || !query) return;
  notice('');
  if (!books.length) { notice('Add your books or load the sample story to start searching.'); return; }
  searching = true;
  const submittedScope = scopeVersion;
  $('search-button').disabled = true;
  $('search-label').textContent = 'Searching…';
  $('search-form').setAttribute('aria-busy', 'true');
  $('results-section').hidden = true;
  try {
    const data = await api('/api/search', {method: 'POST', headers: {'Content-Type': 'application/json'},
      body: JSON.stringify({query, book_id: selectedBook, mode: $('search-mode').value,
        related: event.submitter === $('find-related')})});
    if (submittedScope === scopeVersion) renderResults(data);
  } catch (error) { notice(error.message, true); }
  finally {
    searching = false;
    $('search-button').disabled = false;
    $('search-label').textContent = 'Search';
    $('search-form').removeAttribute('aria-busy');
  }
});

$('all-books').addEventListener('click', () => selectBook(null));
for (const id of ['add-books', 'welcome-add']) $(id).addEventListener('click', () => $('file-input').click());
$('file-input').addEventListener('change', event => uploadFiles(event.target.files));
$('load-demo').addEventListener('click', async () => {
  $('load-demo').disabled = true;
  try {
    const result = await api('/api/demo', {method: 'POST'});
    await watchJob(result.job_id, 'The Lantern Archive');
  } catch (error) { notice(error.message, true); }
  finally { $('load-demo').disabled = false; }
});
document.querySelectorAll('[data-query]').forEach(button => button.addEventListener('click', () => {
  const sample = books.find(b => b.demo);
  if (sample) selectBook(sample.id);
  $('query').value = button.dataset.query;
  $('search-form').requestSubmit();
}));
$('close-context').addEventListener('click', () => $('context-dialog').close());
$('context-dialog').addEventListener('click', event => { if (event.target === $('context-dialog')) {
  const rect = $('context-dialog').getBoundingClientRect();
  if (event.clientX < rect.left || event.clientX > rect.right || event.clientY < rect.top || event.clientY > rect.bottom) $('context-dialog').close();
}});
let dragDepth = 0;
document.addEventListener('dragenter', event => {
  if (uploadsEnabled && event.dataTransfer.types.includes('Files')) { event.preventDefault(); dragDepth++; $('drop-overlay').hidden = false; }
});
document.addEventListener('dragover', event => event.preventDefault());
document.addEventListener('dragleave', event => { if (dragDepth > 0 && --dragDepth === 0) $('drop-overlay').hidden = true; });
document.addEventListener('drop', event => {
  event.preventDefault(); dragDepth = 0; $('drop-overlay').hidden = true;
  if (event.dataTransfer.files.length) void uploadFiles(event.dataTransfer.files);
});

refreshLibrary().then(() => {
  if (!uploadsEnabled) return;
  try {
    const saved = JSON.parse(localStorage.getItem('passage-jobs') || '[]');
    saved.forEach(id => void watchJob(id));
  } catch { localStorage.removeItem('passage-jobs'); }
}).catch(error => notice(error.message, true));
