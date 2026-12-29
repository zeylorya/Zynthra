(() => {
  'use strict';
  const root = document.getElementById('vMovies');
  if (!root || root.dataset.moviesReady) return;
  root.dataset.moviesReady = '1';

  const RELAY_DEFAULT = 'https://zynthra-fhk5.onrender.com';
  const PROXY = 'https://zynthra-scram2.onrender.com';
  const relay = () => {
    let value = '';
    try { value = localStorage.getItem('raccoon.relay') || ''; } catch (_) {}
    value = (value || RELAY_DEFAULT).trim().replace(/\/+$/, '');
    return /^https?:\/\//i.test(value) ? value : RELAY_DEFAULT;
  };
  const $ = (selector, scope = root) => scope.querySelector(selector);
  const esc = value => String(value == null ? '' : value).replace(/[&<>"']/g, c => ({
    '&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'
  }[c]));
  const idOf = item => String(item && (item.imdb_id || item.tmdb_id || item.id) || '');
  const validId = id => /^(tt\d{5,}|[0-9]{2,12})$/.test(id);
  const titleOf = item => item.title || item.name || item.original_title || ('IMDb ' + (item.imdb_id || idOf(item)));
  const yearOf = item => item.year || (item.release_date ? String(item.release_date).slice(0,4) : '');
  const posterOf = item => item.poster || item.poster_url || item.poster_path || item.image || item.thumbnail || '';
  const savedKey = 'zynthra.movies.saved';
  let saved = [];
  try { saved = JSON.parse(localStorage.getItem(savedKey) || '[]'); } catch (_) {}
  if (!Array.isArray(saved)) saved = [];

  const state = { mode:'home', query:'', fresh:[], added:[], selected:null, loading:true, error:'', player:false };
  const style = document.createElement('style');
  style.textContent = [
    '#vMovies .mv2{max-width:1400px;margin:0 auto;color:var(--ink)}',
    '#vMovies .mv2-head{display:flex;align-items:center;gap:14px;flex-wrap:wrap;margin-bottom:22px}',
    '#vMovies .mv2-head h1{margin:0;font-size:1.8rem}',
    '#vMovies .mv2-tabs{display:flex;gap:7px;flex-wrap:wrap}',
    '#vMovies .mv2-search{margin-left:auto;width:min(300px,100%);height:42px;padding:0 15px;border-radius:999px;border:1px solid var(--line);background:var(--glass);color:var(--ink);font:inherit}',
    '#vMovies .mv2-hero{display:grid;grid-template-columns:minmax(0,1fr) 180px;gap:24px;min-height:290px;padding:28px;border:1px solid var(--line);border-radius:20px;background:linear-gradient(115deg,rgba(var(--a1-rgb),.17),rgba(20,20,25,.96) 55%);overflow:hidden}',
    '#vMovies .mv2-hero-copy{display:flex;flex-direction:column;justify-content:flex-end;align-items:flex-start;gap:9px;min-width:0}',
    '#vMovies .mv2-hero h2{font-size:clamp(1.7rem,4vw,2.8rem);line-height:1.08;margin:0}',
    '#vMovies .mv2-muted{color:var(--ink-2);font-size:.9rem}',
    '#vMovies .mv2-poster{width:100%;aspect-ratio:2/3;object-fit:cover;border-radius:13px;background:var(--glass-2);border:1px solid var(--line)}',
    '#vMovies .mv2-actions{display:flex;gap:9px;flex-wrap:wrap;margin-top:8px}',
    '#vMovies .mv2-action{padding:10px 17px;border-radius:999px;border:1px solid var(--line);background:var(--glass);color:var(--ink);font-weight:700}',
    '#vMovies .mv2-action.primary{background:var(--a1);border-color:var(--a1);color:var(--on-a)}',
    '#vMovies .mv2-section{margin-top:27px}',
    '#vMovies .mv2-section h2{font-size:1.08rem;margin:0 0 12px}',
    '#vMovies .mv2-grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(132px,1fr));gap:17px}',
    '#vMovies .mv2-card{min-width:0;padding:0;border:0;background:none;text-align:left;color:inherit;cursor:pointer}',
    '#vMovies .mv2-card img,#vMovies .mv2-art{display:grid;width:100%;aspect-ratio:2/3;object-fit:cover;place-items:center;border:1px solid var(--line);border-radius:12px;background:var(--glass-2);overflow:hidden}',
    '#vMovies .mv2-art{font-size:2rem;color:var(--ink-3)}',
    '#vMovies .mv2-card strong{display:block;margin-top:8px;font-size:.9rem;line-height:1.3;overflow-wrap:anywhere}',
    '#vMovies .mv2-card small{display:block;margin-top:4px;color:var(--ink-3)}',
    '#vMovies .mv2-empty{padding:34px 18px;text-align:center;border:1px dashed var(--line);border-radius:14px;color:var(--ink-2)}',
    '#vMovies .mv2-detail{display:grid;grid-template-columns:minmax(160px,250px) minmax(0,1fr);gap:26px;align-items:start;margin-top:22px}',
    '#vMovies .mv2-detail h2{font-size:clamp(1.7rem,4vw,2.5rem);margin:0 0 12px}',
    '#vMovies .mv2-player{margin-top:18px;background:#050508;border:1px solid var(--line);border-radius:14px;overflow:hidden}',
    '#vMovies .mv2-player iframe{display:block;width:100%;height:min(70vh,760px);min-height:340px;border:0;background:#050508}',
    '#vMovies .mv2-player-note{padding:12px 15px;color:var(--ink-2);font-size:.9rem}',
    '#vMovies .mv2-back{margin-bottom:16px}',
    '@media(max-width:650px){#vMovies .mv2-search{margin-left:0;width:100%}#vMovies .mv2-hero{grid-template-columns:1fr;min-height:0;padding:19px}#vMovies .mv2-hero .mv2-poster{display:none}#vMovies .mv2-detail{grid-template-columns:1fr}#vMovies .mv2-detail .mv2-poster{max-width:190px}#vMovies .mv2-grid{grid-template-columns:repeat(auto-fill,minmax(105px,1fr));gap:12px}}'
  ].join('\n');
  document.head.appendChild(style);

  const movieCard = item => {
    const id = idOf(item);
    const poster = posterOf(item);
    return '<button type="button" class="mv2-card" data-movie-id="' + esc(id) + '">' +
      (poster ? '<img loading="lazy" alt="" src="' + esc(poster) + '">' : '<span class="mv2-art">▣</span>') +
      '<strong>' + esc(titleOf(item)) + '</strong>' +
      '<small>' + esc([yearOf(item), item.quality || ''].filter(Boolean).join(' · ') || id) + '</small></button>';
  };
  const section = (title, items) => {
    if (!items.length) return '';
    return '<section class="mv2-section"><h2>' + esc(title) + '</h2><div class="mv2-grid">' + items.map(movieCard).join('') + '</div></section>';
  };
  const allMovies = () => {
    const map = new Map();
    [...state.fresh, ...state.added].forEach(item => {
      const id = idOf(item);
      if (id && validId(id) && !map.has(id)) map.set(id, item);
    });
    return [...map.values()];
  };
  const savedMovies = () => allMovies().filter(item => saved.includes(idOf(item)));
  const findMovie = id => allMovies().find(item => idOf(item) === id) || state.selected;
  const saveState = () => {
    try { localStorage.setItem(savedKey, JSON.stringify(saved)); } catch (_) {}
  };

  function renderCatalog() {
    const all = allMovies();
    const query = state.query.trim().toLowerCase();
    const filter = items => items.filter(item => !query ||
      [titleOf(item), idOf(item), item.tmdb_id, item.imdb_id, yearOf(item)].join(' ').toLowerCase().includes(query));
    const fresh = filter(state.fresh);
    const added = filter(state.added);
    const list = filter(savedMovies());
    const first = (state.mode === 'mylist' ? list : state.mode === 'films' ? filter(all) : fresh)[0] || all[0];
    const tabs = [['home','Home'],['films','Films'],['mylist','My list']];
    let body = '';
    if (state.loading) body = '<div class="mv2-empty">Loading movie catalog…</div>';
    else if (state.error && !all.length) body = '<div class="mv2-empty">' + esc(state.error) + '<br><button class="mv2-action" type="button" data-reload>Try again</button></div>';
    else if (state.mode === 'mylist') body = list.length ? '<section class="mv2-section"><h2>Saved movies</h2><div class="mv2-grid">' + list.map(movieCard).join('') + '</div></section>' : '<div class="mv2-empty">Your list is empty. Save a movie to keep it here.</div>';
    else if (state.mode === 'films') body = filter(all).length ? '<section class="mv2-section"><h2>Movies</h2><div class="mv2-grid">' + filter(all).map(movieCard).join('') + '</div></section>' : '<div class="mv2-empty">No movies match that search.</div>';
    else body = section('New movies', fresh) + section('Recently added', added) || '<div class="mv2-empty">No movies were returned by the catalog.</div>';
    root.innerHTML = '<div class="mv2"><div class="mv2-head"><h1>Movies</h1><div class="mv2-tabs">' +
      tabs.map(tab => '<button type="button" class="chip" data-mode="' + tab[0] + '" aria-pressed="' + (state.mode === tab[0]) + '">' + tab[1] + '</button>').join('') +
      '</div><input id="mv2Search" class="mv2-search" type="search" placeholder="Search loaded movies or IMDb IDs" aria-label="Search movies" value="' + esc(state.query) + '"></div>' +
      (state.mode === 'home' && first ? '<div class="mv2-hero"><div class="mv2-hero-copy"><span class="mv2-muted">Featured from the movie feed</span><h2>' + esc(titleOf(first)) + '</h2><span class="mv2-muted">' + esc([yearOf(first), first.quality || ''].filter(Boolean).join(' · ') || idOf(first)) + '</span><div class="mv2-actions"><button type="button" class="mv2-action primary" data-open-id="' + esc(idOf(first)) + '">View movie</button><button type="button" class="mv2-action" data-play-id="' + esc(idOf(first)) + '">Play</button></div></div>' +
      (posterOf(first) ? '<img class="mv2-poster" alt="" src="' + esc(posterOf(first)) + '">' : '<div class="mv2-art">▣</div>') + '</div>' : '') +
      body + (state.error && all.length ? '<p class="mv2-muted">' + esc(state.error) + '</p>' : '') + '</div>';
  }

  function renderDetail(item) {
    if (!item) return renderCatalog();
    state.selected = item;
    state.player = false;
    const id = idOf(item);
    const savedOn = saved.includes(id);
    const poster = posterOf(item);
    root.innerHTML = '<div class="mv2"><button type="button" class="mv2-action mv2-back" data-back>← Back to movies</button>' +
      '<div class="mv2-detail">' + (poster ? '<img class="mv2-poster" alt="" src="' + esc(poster) + '">' : '<div class="mv2-art">▣</div>') +
      '<div><span class="mv2-muted">Movie</span><h2>' + esc(titleOf(item)) + '</h2><p class="mv2-muted">' +
      esc([yearOf(item), item.quality ? 'Quality ' + item.quality : '', item.imdb_id ? 'IMDb ' + item.imdb_id : '', item.tmdb_id ? 'TMDB ' + item.tmdb_id : ''].filter(Boolean).join(' · ')) +
      '</p><div class="mv2-actions"><button type="button" class="mv2-action primary" data-play-id="' + esc(id) + '">Play movie</button>' +
      '<button type="button" class="mv2-action" data-save-id="' + esc(id) + '">' + (savedOn ? '✓ In my list' : '+ My list') + '</button></div></div></div></div>';
  }

  function renderPlayer(item) {
    const id = item && (item.imdb_id || item.tmdb_id || idOf(item));
    if (!id || !validId(String(id))) {
      renderDetail(item);
      const note = document.createElement('p');
      note.className = 'mv2-muted';
      note.textContent = 'This catalog entry does not include a valid IMDb or TMDB ID for playback.';
      root.appendChild(note);
      return;
    }
    state.selected = item;
    state.player = true;
    root.innerHTML = '<div class="mv2"><button type="button" class="mv2-action mv2-back" data-back-detail>← Movie details</button>' +
      '<h2>' + esc(titleOf(item)) + '</h2><p class="mv2-muted">Loading through Zynthra Proxy…</p>' +
      '<div class="mv2-player"><iframe id="mv2ProxyFrame" title="Movie player through Zynthra Proxy" allow="autoplay; encrypted-media; fullscreen; picture-in-picture" allowfullscreen sandbox="allow-scripts allow-same-origin allow-forms allow-pointer-lock allow-modals allow-orientation-lock"></iframe>' +
      '<div class="mv2-player-note" id="mv2PlayerNote" role="status">Connecting to the Zynthra proxy…</div></div></div>';
    const frame = $('#mv2ProxyFrame');
    frame.src = PROXY + '/?embed=1';
    window.clearTimeout(state.playerTimer);
    state.playerTimer = window.setTimeout(() => {
      const note = $('#mv2PlayerNote');
      if (note) note.textContent = 'The proxy is taking longer than expected to respond. It may be waking up.';
    }, 45000);
  }

  window.addEventListener('message', event => {
    const frame = $('#mv2ProxyFrame');
    if (!frame || event.origin !== PROXY || event.source !== frame.contentWindow || !event.data || event.data.zyn !== 1) return;
    const note = $('#mv2PlayerNote');
    if (event.data.type === 'ready') {
      window.clearTimeout(state.playerTimer);
      if (note) note.textContent = '';
      const item = state.selected;
      const id = item && (item.imdb_id || item.tmdb_id || idOf(item));
      if (!id || !validId(String(id))) return;
      const url = 'https://vidsrc.mov/embed/movie/' + encodeURIComponent(String(id));
      frame.contentWindow.postMessage({ zyn:1, type:'go', url:url, engine:'scramjet' }, PROXY);
    } else if (event.data.type === 'error' && note) {
      note.textContent = 'The Zynthra proxy could not load this movie.';
    }
  });

  root.addEventListener('click', event => {
    const tab = event.target.closest('[data-mode]');
    if (tab) { state.mode = tab.dataset.mode; renderCatalog(); return; }
    if (event.target.closest('[data-reload]')) { loadCatalog(); return; }
    const play = event.target.closest('[data-play-id]');
    if (play) { const item = findMovie(play.dataset.playId); if (item) renderPlayer(item); return; }
    const saveButton = event.target.closest('[data-save-id]');
    if (saveButton) {
      const id = saveButton.dataset.saveId;
      saved = saved.includes(id) ? saved.filter(value => value !== id) : [...saved, id];
      saveState();
      renderDetail(state.selected);
      return;
    }
    const open = event.target.closest('[data-open-id]');
    if (open) { renderDetail(findMovie(open.dataset.openId)); return; }
    const card = event.target.closest('[data-movie-id]');
    if (card) { renderDetail(findMovie(card.dataset.movieId)); return; }
    if (event.target.closest('[data-back-detail]')) { renderDetail(state.selected); return; }
    if (event.target.closest('[data-back]')) { state.player = false; renderCatalog(); return; }
    if (event.target.closest('[data-fullscreen]')) $('#mv2ProxyFrame')?.requestFullscreen?.();
  });
  root.addEventListener('input', event => {
    if (event.target.id !== 'mv2Search') return;
    const cursor = event.target.selectionStart;
    state.query = event.target.value;
    renderCatalog();
    const input = $('#mv2Search');
    if (input) { input.focus(); input.setSelectionRange(cursor, cursor); }
  });

  async function loadCatalog() {
    state.loading = true;
    state.error = '';
    renderCatalog();
    const request = async type => {
      const response = await fetch(relay() + '/movies/feed/' + type, { cache:'no-store', signal:AbortSignal.timeout(30000) });
      const data = await response.json().catch(() => null);
      if (!response.ok || !data || !Array.isArray(data.result)) throw new Error((data && data.error) || ('Movie catalog returned HTTP ' + response.status));
      return data.result;
    };
    const results = await Promise.allSettled([request('new'), request('add')]);
    state.fresh = results[0].status === 'fulfilled' ? results[0].value : [];
    state.added = results[1].status === 'fulfilled' ? results[1].value : [];
    const errors = results.filter(result => result.status === 'rejected').map(result => result.reason && result.reason.message || 'Unable to load a movie feed');
    state.error = errors.length ? errors.join(' · ') : '';
    state.loading = false;
    renderCatalog();
  }

  renderCatalog();
  loadCatalog();
})();