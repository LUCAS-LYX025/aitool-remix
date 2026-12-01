/**
 * Static frontend regression tests (index.html + data.js + app.js) in jsdom.
 *
 *   cd tests && npm install && npm test
 */
const test = require('node:test');
const assert = require('node:assert');
const fs = require('fs');
const path = require('path');
const { JSDOM } = require('jsdom');

const ROOT = path.resolve(__dirname, '..');
const DATA_JS = fs.readFileSync(path.join(ROOT, 'data.js'), 'utf8');
const APP_JS = fs.readFileSync(path.join(ROOT, 'app.js'), 'utf8');

function boot() {
  const dom = new JSDOM('<!doctype html><html><body><main id="app"></main></body></html>', {
    url: 'http://localhost:8080/index.html',
    runScripts: 'outside-only',
    pretendToBeVisual: true,
  });
  dom.window.open = () => null;
  dom.window.eval(DATA_JS);
  dom.window.eval(APP_JS);
  return dom;
}

const sleep = (ms) => new Promise((resolve) => setTimeout(resolve, ms));

test('IME composition keeps the search input alive', async () => {
  const dom = boot();
  const { document, window } = dom.window;
  const input = document.querySelector('[data-search-input]');
  assert.ok(input, 'search input should exist');

  input.dispatchEvent(new window.CompositionEvent('compositionstart', { bubbles: true, data: 'c' }));
  input.value = 'ceshi';
  input.dispatchEvent(new window.Event('input', { bubbles: true }));
  await sleep(200);

  assert.strictEqual(
    document.querySelector('[data-search-input]'),
    input,
    'input must not be replaced while composing (it would break the IME)'
  );

  input.dispatchEvent(new window.CompositionEvent('compositionend', { bubbles: true, data: '测试' }));
  await sleep(50);
  const meta = document.querySelector('[data-meta]').textContent;
  assert.match(meta, /结果：\d+ \/ \d+/, 'results should refresh after composition ends');
  dom.window.close();
});

test('caret position survives a search refresh', async () => {
  const dom = boot();
  const { document, window } = dom.window;
  const input = document.querySelector('[data-search-input]');
  input.value = 'abcdef';
  input.setSelectionRange(2, 2);
  input.dispatchEvent(new window.Event('input', { bubbles: true }));
  await sleep(200);

  const after = document.querySelector('[data-search-input]');
  assert.strictEqual(after, input, 'same node');
  assert.strictEqual(after.selectionStart, 2, 'caret must stay where the user put it');
  dom.window.close();
});

test('category counts follow the current keyword', async () => {
  const dom = boot();
  const { document, window } = dom.window;
  const chip = () => document.querySelector('[data-category="AI图像"]').textContent.trim();
  const before = chip();

  const input = document.querySelector('[data-search-input]');
  input.value = 'ChatGPT';
  input.dispatchEvent(new window.Event('input', { bubbles: true }));
  await sleep(200);

  const after = chip();
  assert.notStrictEqual(after, before, `chip should change with the keyword (${before} -> ${after})`);
  assert.match(document.querySelector('[data-meta]').textContent, /结果：\d+ \/ \d+/);
  dom.window.close();
});

test('cards prefer bundled local icons instead of a Google favicon service', () => {
  const dom = boot();
  const { document } = dom.window;
  const cards = [...document.querySelectorAll('.card')];
  assert.ok(cards.length > 0, 'expected cards');

  const local = cards.filter((c) => (c.querySelector('.logo').getAttribute('src') || '').startsWith('icons/'));
  assert.ok(local.length > 0, 'at least some cards must use icons/ assets');

  const google = cards.filter((c) => (c.querySelector('.logo').getAttribute('src') || '').includes('google.com/s2/favicons'));
  assert.strictEqual(google.length, 0, 'must not depend on Google favicons for every card');
  dom.window.close();
});

test('cards are keyboard reachable links', () => {
  const dom = boot();
  const { document } = dom.window;
  const cards = [...document.querySelectorAll('.card')];
  assert.ok(cards.length > 0);

  for (const card of cards.slice(0, 50)) {
    assert.strictEqual(card.tagName, 'A', 'card should be an anchor');
    assert.ok(card.getAttribute('href'), 'card needs href');
    assert.strictEqual(card.getAttribute('target'), '_blank');
    assert.strictEqual(card.getAttribute('rel'), 'noopener noreferrer');
  }
  dom.window.close();
});

test('untrusted fields are escaped', () => {
  const dom = boot();
  const { document, window } = dom.window;
  window.APP_DATA.aiTools.unshift({
    id: 'xss',
    name: '<img src=x onerror=alert(1)>',
    url: 'https://example.com',
    description: '<script>alert(2)</script>',
    tags: ['<b>x</b>'],
    category: 'AI工具',
  });
  document.getElementById('app').innerHTML = '';
  window.eval(APP_JS);

  assert.strictEqual(document.querySelectorAll('.card img[src="x"], .card script').length, 0);
  assert.match(document.querySelector('.card-title').textContent, /<img/);
  dom.window.close();
});

test('javascript: URLs are not turned into links', () => {
  const dom = boot();
  const { document, window } = dom.window;
  window.APP_DATA.aiTools.unshift({
    id: 'js',
    name: 'bad url',
    url: 'javascript:alert(1)',
    description: 'x',
    tags: ['a', 'b', 'c'],
    category: 'AI工具',
  });
  document.getElementById('app').innerHTML = '';
  window.eval(APP_JS);

  const card = [...document.querySelectorAll('.card')].find(
    (c) => c.querySelector('.card-title').textContent === 'bad url'
  );
  assert.ok(card, 'card rendered');
  assert.strictEqual(card.tagName, 'ARTICLE');
  assert.strictEqual(card.getAttribute('href'), null);
  dom.window.close();
});

test('scenario recipe tab renders prompts and checklists', () => {
  const dom = boot();
  const { document, window } = dom.window;
  const btn = [...document.querySelectorAll('[data-tab]')].find((b) => b.textContent === '场景配方');
  assert.ok(btn, 'recipe tab should exist');
  btn.dispatchEvent(new window.MouseEvent('click', { bubbles: true }));
  assert.ok(document.querySelector('[data-recipe-search]'), 'recipe search should render');
  assert.ok(document.querySelector('.recipe-card'), 'at least one recipe card should render');
  assert.ok(document.querySelector('.panel-pre'), 'prompt block should render');
  assert.ok(document.querySelector('[data-fav-recipe]'), 'favorite button should render');
  dom.window.close();
});

test('decision tab renders candidates and prompt', () => {
  const dom = boot();
  const { document, window } = dom.window;
  const btn = [...document.querySelectorAll('[data-tab]')].find((b) => b.textContent === '选型决策器');
  assert.ok(btn, 'decision tab should exist');
  btn.dispatchEvent(new window.MouseEvent('click', { bubbles: true }));
  assert.ok(document.querySelector('[data-decision-run]'), 'run button should render');
  assert.ok(document.querySelector('.panel-table'), 'candidate table should render');
  assert.ok(document.querySelector('[data-fav-decision]'), 'favorite button should render');
  dom.window.close();
});

test('workspace tab renders favorites and export actions', () => {
  const dom = boot();
  const { document, window } = dom.window;
  const btn = [...document.querySelectorAll('[data-tab]')].find((b) => b.textContent === '我的工作台');
  assert.ok(btn, 'workspace tab should exist');
  btn.dispatchEvent(new window.MouseEvent('click', { bubbles: true }));
  assert.ok(document.querySelector('[data-workspace-search]'), 'workspace search should render');
  assert.ok(document.querySelector('[data-add-fav]'), 'add favorite button should render');
  assert.ok(document.querySelector('[data-export-ws="json"]'), 'JSON export should render');
  assert.ok(document.querySelector('[data-export-ws="md"]'), 'Markdown export should render');
  dom.window.close();
});
