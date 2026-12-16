const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const test = require('node:test');
const vm = require('node:vm');

const template = fs.readFileSync(path.join(__dirname, '..', 'templates', 'index.html'), 'utf8');

function extractFunction(name) {
  const start = template.indexOf(`function ${name}(`);
  const asyncStart = template.indexOf(`async function ${name}(`);
  const at = start < 0 ? asyncStart : asyncStart < 0 ? start : Math.min(start, asyncStart);
  assert.notEqual(at, -1, `missing ${name}`);
  const brace = template.indexOf('{', at);
  let depth = 0;
  let quote = '';
  let escaped = false;
  for (let i = brace; i < template.length; i++) {
    const char = template[i];
    if (quote) {
      if (escaped) escaped = false;
      else if (char === '\\') escaped = true;
      else if (char === quote) quote = '';
      continue;
    }
    if (char === '"' || char === "'" || char === '`') { quote = char; continue; }
    if (char === '{') depth++;
    if (char === '}' && --depth === 0) return template.slice(at, i + 1);
  }
  throw new Error(`unterminated ${name}`);
}

function makeItem(artist, selected = '__festival__') {
  const songEl = {dataset: {artist}, style: {display: 'block'}, innerHTML: '', querySelectorAll: () => [], querySelector: () => null};
  const arrow = {textContent: ''};
  const name = {querySelector: () => arrow};
  const button = {disabled: false, textContent: 'Neu laden'};
  const select = {value: selected, disabled: false};
  const item = {
    dataset: {}, _tourLoaded: true,
    _tourOptions: [
      {value: '__concert__', label: 'Konzert'}, {value: '__festival__', label: 'Festival'},
      {value: '__best_of__', label: 'Best-of'}, {value: 'Synthetic Tour', label: 'Synthetic Tour'},
    ],
    classList: {add() {}, remove() {}},
    querySelector(selector) {
      if (selector === '.support-act-songs') return songEl;
      if (selector === '.act-arrow') return arrow;
      if (selector === '.support-act-name') return name;
      if (selector === '.support-refresh-btn') return button;
      if (selector === '.abend-support-tour-select') return select;
      return null;
    },
  };
  songEl.closest = () => item;
  select.closest = () => item;
  button.closest = () => item;
  return {item, songEl, arrow, button, select};
}

function setup(fetchImpl) {
  const context = vm.createContext({
    fetch: fetchImpl,
    HAS_KI: false,
    excludedSongs: new Set(),
    _esc: value => String(value),
    getTypeSongCounts: () => ({konzert_songs: 8, festival_songs: 8}),
    _applyBadge() {}, updateBulkButtonsState() {},
    Set, Object, JSON, encodeURIComponent, console,
  });
  for (const name of ['_abendLoadSupportSongs', 'abendSupportTourChange', 'supportRefreshSongs', 'toggleSupportActSongs']) {
    try { vm.runInContext(extractFunction(name), context); } catch (error) { if (!String(error).includes('missing')) throw error; }
  }
  return context;
}

test('Refresh requests only this support with the selected tour and force enabled', async () => {
  const requests = [];
  const ctx = setup(async (url, options) => {
    requests.push({url, body: JSON.parse(options.body)});
    return {json: async () => ({songs: []})};
  });
  const {item, button, select} = makeItem('Synthetic Support', 'Synthetic Tour');
  await ctx.supportRefreshSongs(button);
  assert.equal(requests.length, 1);
  assert.equal(requests[0].url, '/more_songs');
  assert.equal(requests[0].body.artist, 'Synthetic Support');
  assert.equal(requests[0].body.tour_name, 'Synthetic Tour');
  assert.equal(requests[0].body.force, true);
  assert.equal(select.value, 'Synthetic Tour');
  assert.equal(item.querySelector('.support-act-songs').dataset.loaded, '1');
});

test('type changes preserve concert, festival, best-of, and tour values', async () => {
  for (const type of ['__concert__', '__festival__', '__best_of__', 'Synthetic Tour']) {
    const requests = [];
    const ctx = setup(async (_url, options) => {
      requests.push(JSON.parse(options.body));
      return {json: async () => ({songs: []})};
    });
    const {item, select} = makeItem('Synthetic Support', type);
    await ctx.abendSupportTourChange(select);
    assert.equal(requests[0].artist, 'Synthetic Support');
    assert.equal(requests[0].tour_name, type);
    assert.equal(requests[0].force, true);
  }
});

test('initial opening stays cache-friendly and an initial error can be retried', async () => {
  const requests = [];
  let shouldFail = true;
  const ctx = setup(async (_url, options) => {
    requests.push(JSON.parse(options.body));
    if (shouldFail) throw new Error('synthetic offline');
    return {json: async () => ({songs: []})};
  });
  const {item, songEl} = makeItem('Synthetic Support');
  songEl.style.display = 'none';
  const toggle = {closest: () => item};
  await ctx.toggleSupportActSongs(toggle);
  assert.notEqual(songEl.dataset.loaded, '1');
  assert.match(songEl.innerHTML, /support-refresh-btn/);
  shouldFail = false;
  songEl.style.display = 'none';
  await ctx.toggleSupportActSongs(toggle);
  assert.equal(requests.length, 2);
  assert.equal(requests[0].force, false);
  assert.equal(requests[1].force, false);
  assert.equal(songEl.dataset.loaded, '1');
});

test('tour rate limit keeps static type choices and refresh usable before tour options load', async () => {
  const requests = [];
  const ctx = setup(async (url, options) => {
    requests.push({url, body: options?.body ? JSON.parse(options.body) : null});
    if (url.startsWith('/get_tour_options')) return {json: async () => ({error: 'rate_limited', retry_after: 300})};
    return {json: async () => ({error: 'rate_limited', songs: []})};
  });
  const {item, songEl, button} = makeItem('Synthetic Support', '__festival__');
  item._tourLoaded = false;
  await ctx._abendLoadSupportSongs(songEl, item, '__festival__');
  assert.equal(item._tourLoaded, false);
  assert.match(songEl.innerHTML, /value="__concert__"/);
  assert.match(songEl.innerHTML, /value="__festival__"/);
  assert.match(songEl.innerHTML, /value="__best_of__"/);
  assert.match(songEl.innerHTML, /support-refresh-btn/);
  await ctx.supportRefreshSongs(button);
  const songRequests = requests.filter(request => request.url === '/more_songs');
  assert.equal(songRequests.length, 2);
  assert.equal(songRequests[0].body.tour_name, '__festival__');
  assert.equal(songRequests[0].body.force, false);
  assert.equal(songRequests[1].body.tour_name, '__festival__');
  assert.equal(songRequests[1].body.force, true);
});

test('double refresh while pending sends one request and re-enables the button', async () => {
  let finish;
  let calls = 0;
  const ctx = setup(() => { calls++; return new Promise(resolve => { finish = resolve; }); });
  const {button} = makeItem('Synthetic Support');
  const first = ctx.supportRefreshSongs(button);
  const second = ctx.supportRefreshSongs(button);
  assert.equal(calls, 1);
  finish({json: async () => ({songs: []})});
  await Promise.all([first, second]);
  assert.equal(button.disabled, false);
});

test('empty result, rate limit, and network error allow another refresh', async () => {
  let count = 0;
  const ctx = setup(async () => {
    count++;
    if (count === 1) throw new Error('synthetic offline');
    return {json: async () => count === 2 ? ({error: 'rate_limited'}) : ({songs: []})};
  });
  const {button, songEl} = makeItem('Synthetic Support');
  await ctx.supportRefreshSongs(button);
  assert.match(songEl.innerHTML, /support-refresh-btn/);
  await ctx.supportRefreshSongs(button);
  assert.match(songEl.innerHTML, /support-refresh-btn/);
  await ctx.supportRefreshSongs(button);
  assert.match(songEl.innerHTML, /support-refresh-btn/);
  assert.match(songEl.innerHTML, /aria-label="Setlist für Synthetic Support neu laden"/);
  assert.equal(count, 3);
  assert.equal(button.disabled, false);
});

test('opening a second support does not alter the first support identity or request', async () => {
  const requests = [];
  const ctx = setup(async (_url, options) => {
    requests.push(JSON.parse(options.body));
    return {json: async () => ({songs: []})};
  });
  const first = makeItem('Synthetic Support A');
  const second = makeItem('Synthetic Support B');
  await ctx.supportRefreshSongs(first.button);
  await ctx.supportRefreshSongs(second.button);
  assert.deepEqual(requests.map(request => request.artist), ['Synthetic Support A', 'Synthetic Support B']);
  assert.equal(first.songEl.dataset.artist, 'Synthetic Support A');
});

test('unstarted tour shows 210-day prediction banner while keeping the selected tour', async () => {
  const ctx = setup(async url => {
    if (url === '/more_songs') {
      return {
        json: async () => ({
          songs: ['Live Hit A'],
          uris: {'Live Hit A': 'spotify:track:live1'},
          badges: {'Live Hit A': 'setlist'},
          scores: {'Live Hit A': 0.9},
          play_counts: {'Live Hit A': 7},
          concerts_analyzed: 8,
          tour_name: 'Synthetic Tour',
          tour_not_started: true,
          mode_used: 'recent_210_prediction',
        }),
      };
    }
    return {json: async () => ({results: {}})};
  });
  const {songEl, item} = makeItem('Synthetic Support', 'Synthetic Tour');
  await ctx._abendLoadSupportSongs(songEl, item, 'Synthetic Tour', true);
  assert.match(songEl.innerHTML, /tour-not-started-banner/);
  assert.match(songEl.innerHTML, /Vorhersage aus letzten 210 Tagen \(8 Konzerte\)/);
  assert.match(songEl.innerHTML, /value="Synthetic Tour" selected/);
});
