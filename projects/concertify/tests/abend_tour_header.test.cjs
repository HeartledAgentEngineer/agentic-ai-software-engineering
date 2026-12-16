const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');

const html = fs.readFileSync(path.join(__dirname, '..', 'templates', 'index.html'), 'utf8');

function extractFunction(name) {
  const start = html.indexOf(`function ${name}(`);
  const asyncStart = html.indexOf(`async function ${name}(`);
  const idx = (asyncStart !== -1 && (start === -1 || asyncStart < start)) ? asyncStart : start;
  assert.notEqual(idx, -1, `${name} not found in templates/index.html`);
  let depth = 0;
  let started = false;
  for (let i = idx; i < html.length; i += 1) {
    if (html[i] === '{') {
      depth += 1;
      started = true;
    } else if (html[i] === '}') {
      depth -= 1;
      if (started && depth === 0) return html.slice(idx, i + 1);
    }
  }
  throw new Error(`Could not extract ${name}`);
}

const scriptSource = [
  "let _abendArtist = '';",
  "let _abendDate = '';",
  "let _abendVenue = '';",
  "let _abendCity = '';",
  "let _abendTour = '';",
  "let _abendActiveTour = '';",
  "let _abendSelectedTour = '';",
  "let _abendUserPickedTour = false;",
  "let _abendFetchSeq = 0;",
  "let _abendTourOptions = [];",
  extractFunction('_abendEffectiveTour'),
  extractFunction('_abendShowTourDialog'),
  extractFunction('_abendFillTourDropdown'),
  extractFunction('_abendShowTourRetry'),
  extractFunction('abendOnTourSelectChange'),
  extractFunction('selectTour'),
  extractFunction('_abendFetchSongs'),
  extractFunction('_abendUpdateDescription'),
  'globalThis.__testApi = {',
  '  _abendShowTourDialog,',
  '  abendOnTourSelectChange,',
  '  selectTour,',
  '  _abendFetchSongs,',
  '  _abendUpdateDescription,',
  '  setState(s) {',
  '    if (s.artist !== undefined) _abendArtist = s.artist;',
  '    if (s.date !== undefined) _abendDate = s.date;',
  '    if (s.venue !== undefined) _abendVenue = s.venue;',
  '    if (s.tour !== undefined) _abendTour = s.tour;',
  '    if (s.activeTour !== undefined) _abendActiveTour = s.activeTour;',
  '    if (s.selectedTour !== undefined) _abendSelectedTour = s.selectedTour;',
  '    if (s.userPickedTour !== undefined) _abendUserPickedTour = s.userPickedTour;',
  '  },',
  '  getState() { return { _abendArtist, _abendTour, _abendActiveTour, _abendSelectedTour, _abendUserPickedTour, _abendFetchSeq }; },',
  '};',
].join('\n\n');

function setup(fetchImpl, mixCacheItems = []) {
  const elements = {
    'abend-song-list': {
      innerHTML: '',
      dataset: {},
      querySelectorAll() { return []; },
    },
    'abend-songs-label': { textContent: '' },
    'abend-tour-select-btn': { style: { display: 'none' }, textContent: '', title: '', onclick: null },
    'abend-tour': { textContent: '' },
    'abend-description-preview': { textContent: '' },
    'abend-playlist-name': { value: '', dataset: {} },
  };
  const ctx = {
    document: {
      getElementById(id) { return elements[id] || null; },
      querySelectorAll(sel) {
        if (sel === '.artist-list .song-list') return mixCacheItems;
        return [];
      },
    },
    window: {},
    fetch: fetchImpl,
    HAS_KI: false,
    excludedSongs: new Set(),
    getTypeSongCounts: () => ({}),
    _esc: s => String(s || ''),
    _applyBadge: () => {},
    updateBulkButtonsState: () => {},
    encodeURIComponent,
    setTimeout,
  };
  vm.createContext(ctx);
  vm.runInContext(scriptSource, ctx);
  return { api: ctx.__testApi, elements };
}

test('tour header and playlist name load in parallel and survive Best-of switch (Issue #199)', async () => {
  const callOrder = [];
  const { api, elements } = setup(async (url, opts) => {
    if (url.startsWith('/get_tour_options')) {
      callOrder.push('tour:fetch');
      return {
        json: async () => ({
          active_tour: { name: 'Ankor/Self Deception EU/UK Co-Headline Tour 2026', shows: 2, from: '2026-11-27', to: '2026-11-28' },
          past_tours: [{ name: 'Summer Headline Shows 2026', shows: 1, from: '2026-06-16', to: '2026-06-16' }],
          total_shows: 60,
        }),
      };
    }
    if (url === '/more_songs') {
      const body = JSON.parse(opts.body);
      callOrder.push(`songs:start:${body.tour_name || 'default'}`);
      await new Promise(r => setTimeout(r, 15));
      callOrder.push(`songs:end:${body.tour_name || 'default'}`);
      return {
        json: async () => ({
          songs: ['Darkbeat'],
          uris: { Darkbeat: 'spotify:track:1' },
          badges: { Darkbeat: 'setlist' },
          scores: { Darkbeat: 0.9 },
          play_counts: { Darkbeat: 20 },
          concerts_analyzed: 25,
          tour_name: '',
        }),
      };
    }
    return { json: async () => ({ results: {} }) };
  });

  api.setState({ artist: 'Ankor', date: '2026-11-28', venue: 'Gruenspan' });
  await api._abendShowTourDialog('Ankor');

  assert.ok(
    callOrder.indexOf('tour:fetch') < callOrder.indexOf('songs:end:default'),
    `Expected parallel tour fetch before songs finished, got ${JSON.stringify(callOrder)}`
  );
  assert.equal(elements['abend-tour'].textContent, '🎸 Ankor/Self Deception EU/UK Co-Headline Tour 2026');
  assert.equal(
    elements['abend-playlist-name'].value,
    'Ankor — Ankor/Self Deception EU/UK Co-Headline Tour 2026 · 28.11.2026'
  );

  // Switching song source to __best_of__ MUST preserve tour in header and playlist name
  api.setState({ selectedTour: '__best_of__' });
  api.abendOnTourSelectChange();
  assert.equal(elements['abend-tour'].textContent, '🎸 Ankor/Self Deception EU/UK Co-Headline Tour 2026');
  assert.equal(
    elements['abend-playlist-name'].value,
    'Ankor — Ankor/Self Deception EU/UK Co-Headline Tour 2026 · 28.11.2026'
  );

  await api.selectTour('concert', '__best_of__');
  assert.equal(elements['abend-tour'].textContent, '🎸 Ankor/Self Deception EU/UK Co-Headline Tour 2026');
  assert.equal(
    elements['abend-playlist-name'].value,
    'Ankor — Ankor/Self Deception EU/UK Co-Headline Tour 2026 · 28.11.2026'
  );
});

test('stale initial _abendFetchSongs response cannot overwrite newer Best-of selection (Codex Finding 1)', async () => {
  let resolveSlowInitial;
  const slowInitialPromise = new Promise(resolve => { resolveSlowInitial = resolve; });

  const { api, elements } = setup(async (url, opts) => {
    if (url.startsWith('/get_tour_options')) {
      return {
        json: async () => ({
          active_tour: { name: 'Active Tour A', shows: 2, from: '2026-11-27', to: '2026-11-28' },
          past_tours: [],
          total_shows: 10,
        }),
      };
    }
    if (url === '/more_songs') {
      const body = JSON.parse(opts.body);
      if (!body.tour_name) {
        // Initial slow response
        await slowInitialPromise;
        return {
          json: async () => ({
            songs: ['Stale Initial Song'],
            uris: { 'Stale Initial Song': 'spotify:track:stale' },
            badges: { 'Stale Initial Song': 'setlist' },
            scores: { 'Stale Initial Song': 0.5 },
            play_counts: { 'Stale Initial Song': 2 },
            concerts_analyzed: 4,
          }),
        };
      }
      // Fast Best-of response
      return {
        json: async () => ({
          songs: ['Fresh BestOf Hit'],
          uris: { 'Fresh BestOf Hit': 'spotify:track:bestof' },
          badges: { 'Fresh BestOf Hit': 'setlist' },
          scores: { 'Fresh BestOf Hit': 0.95 },
          play_counts: { 'Fresh BestOf Hit': 18 },
          concerts_analyzed: 20,
        }),
      };
    }
    return { json: async () => ({ results: {} }) };
  });

  api.setState({ artist: 'Ankor', date: '2026-11-28', venue: 'Gruenspan' });
  const dialogPromise = api._abendShowTourDialog('Ankor');
  // Let tourPromise finish while initial _abendFetchSongs is still pending
  await new Promise(r => setTimeout(r, 10));

  // User switches to Best-of while initial request is still in flight
  await api.selectTour('concert', '__best_of__');
  assert.match(elements['abend-song-list'].innerHTML, /Fresh BestOf Hit/);

  // Now the older initial request finally resolves — it MUST NOT overwrite Fresh BestOf Hit
  resolveSlowInitial();
  await dialogPromise;

  assert.match(elements['abend-song-list'].innerHTML, /Fresh BestOf Hit/);
  assert.doesNotMatch(elements['abend-song-list'].innerHTML, /Stale Initial Song/);
});

test('header and playlist name stay consistent when Mix cache has Tour B and API returns active Tour A (Codex Finding 2)', async () => {
  const mixCache = [{ dataset: { artist: 'Ankor', tourName: 'Cached Tour B' } }];
  const { api, elements } = setup(async (url) => {
    if (url.startsWith('/get_tour_options')) {
      return {
        json: async () => ({
          active_tour: { name: 'Active Tour A', shows: 2, from: '2026-11-27', to: '2026-11-28' },
          past_tours: [{ name: 'Cached Tour B', shows: 5, from: '2025-05-01', to: '2025-05-10' }],
          total_shows: 20,
        }),
      };
    }
    if (url === '/more_songs') {
      return {
        json: async () => ({
          songs: ['Hit 1'],
          uris: { 'Hit 1': 'spotify:track:1' },
          badges: { 'Hit 1': 'setlist' },
          scores: { 'Hit 1': 0.8 },
          play_counts: { 'Hit 1': 4 },
          concerts_analyzed: 5,
        }),
      };
    }
    return { json: async () => ({ results: {} }) };
  }, mixCache);

  api.setState({ artist: 'Ankor', date: '2026-11-28', venue: 'Gruenspan' });
  await api._abendShowTourDialog('Ankor');

  // Both header AND playlist name MUST agree on Active Tour A (not A in header & B in playlist name!)
  assert.equal(elements['abend-tour'].textContent, '🎸 Active Tour A');
  assert.equal(elements['abend-playlist-name'].value, 'Ankor — Active Tour A · 28.11.2026');
  assert.equal(api.getState()._abendSelectedTour, 'Active Tour A');
});
