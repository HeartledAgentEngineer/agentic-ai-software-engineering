const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const test = require('node:test');
const vm = require('node:vm');

const template = fs.readFileSync(path.join(__dirname, '..', 'templates', 'index.html'), 'utf8');

function extractFunction(name) {
  const start = template.indexOf(`function ${name}(`);
  assert.notEqual(start, -1, `missing ${name}`);
  const brace = template.indexOf('{', start);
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
    if (char === '}' && --depth === 0) return template.slice(start, i + 1);
  }
  throw new Error(`unterminated ${name}`);
}

function makeHarness(initialTab = 'r-mix') {
  const radios = {};
  const dispatched = [];
  for (const id of ['r-mix', 'r-abend', 'r-playlists']) {
    let checked = id === initialTab;
    radios[id] = {
      id,
      get checked() { return checked; },
      set checked(val) {
        checked = Boolean(val);
        if (checked) {
          for (const other of ['r-mix', 'r-abend', 'r-playlists']) {
            if (other !== id) radios[other]._setRaw(false);
          }
        }
      },
      _setRaw(val) { checked = Boolean(val); },
      dispatchEvent(ev) { dispatched.push({ id, type: ev.type }); },
    };
  }
  const actionBar = { style: { display: 'flex' } };
  const mainView = { style: { display: 'none' } };
  const overlay = { classList: { remove() {} } };
  const inputs = {
    'abend-artist-manual': { value: '' },
    'abend-date-manual': { value: '' },
    'abend-venue-manual': { value: '' },
  };
  let abendLoaded = 0;

  const context = vm.createContext({
    Event: class FakeEvent { constructor(type) { this.type = type; } },
    document: {
      getElementById(id) {
        if (radios[id]) return radios[id];
        if (id === 'action-bar') return actionBar;
        if (id === 'main-view') return mainView;
        if (id === 'progress-overlay') return overlay;
        if (inputs[id]) return inputs[id];
        return null;
      },
      querySelector() { return { scrollIntoView() {} }; },
    },
    abendLoadConcert() { abendLoaded++; },
  });

  for (const fn of ['syncActionBarVisibility', 'openInAbendTab', 'goBack']) {
    vm.runInContext(extractFunction(fn), context);
  }

  return { ctx: context, radios, actionBar, inputs, dispatched, getAbendLoaded: () => abendLoaded };
}

test('CSS hides Mix action-bar whenever Konzert-Playlist or Meine Playlists tab is checked', () => {
  assert.match(template, /body:has\(#r-abend:checked\)\s+#action-bar,\s*body:has\(#r-playlists:checked\)\s+#action-bar\s*\{\s*display:\s*none\s*!important;\s*\}/);
});

test('syncActionBarVisibility shows action-bar only in Setlist-Mix tab', () => {
  const { ctx, radios, actionBar } = makeHarness('r-mix');

  radios['r-abend'].checked = true;
  ctx.syncActionBarVisibility();
  assert.equal(actionBar.style.display, 'none');

  radios['r-playlists'].checked = true;
  ctx.syncActionBarVisibility();
  assert.equal(actionBar.style.display, 'none');

  radios['r-mix'].checked = true;
  ctx.syncActionBarVisibility();
  assert.equal(actionBar.style.display, 'flex');
});

test('openInAbendTab switches radio, dispatches change and hides Mix action-bar', () => {
  const { ctx, radios, actionBar, dispatched, getAbendLoaded } = makeHarness('r-mix');
  ctx.openInAbendTab('Synthetic Band', '2026-11-28', 'Synthetic Club');

  assert.equal(radios['r-abend'].checked, true);
  assert.equal(radios['r-mix'].checked, false);
  assert.equal(actionBar.style.display, 'none');
  assert.deepEqual(dispatched, [{ id: 'r-abend', type: 'change' }]);
  assert.equal(getAbendLoaded(), 1);
});

test('goBack keeps Mix action-bar hidden when Konzert-Playlist tab is active', () => {
  const { ctx, actionBar } = makeHarness('r-abend');
  actionBar.style.display = 'flex';
  ctx.goBack();
  assert.equal(actionBar.style.display, 'none');

  const mixHarness = makeHarness('r-mix');
  mixHarness.actionBar.style.display = 'none';
  mixHarness.ctx.goBack();
  assert.equal(mixHarness.actionBar.style.display, 'flex');
});
