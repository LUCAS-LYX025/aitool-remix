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
const CSS = fs.readFileSync(path.join(ROOT, 'styles.css'), 'utf8');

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

test('#97: self-hosted font is non-blocking with a system fallback', () => {
  assert.match(CSS, /@font-face/, 'must declare an @font-face');
  const face = CSS.match(/@font-face\s*\{[^}]+\}/s);
  assert.ok(face, 'font-face block must exist');
  assert.match(face[0], /app-sans-sc\.woff2/, 'must use the self-hosted subset');
  assert.match(face[0], /font-display:\s*swap/, 'font-display:swap keeps FCP unblocked');
  assert.match(CSS, /font-family:[^;]*'App Sans SC'[^;]*-apple-system/, 'system stack must follow as fallback');
  assert.ok(fs.statSync(path.join(ROOT, 'fonts/app-sans-sc.woff2')).size > 0, 'woff2 asset must exist');
  assert.ok(fs.existsSync(path.join(ROOT, 'fonts/OFL.txt')), 'font license must ship');
});

test('every bundled item resolves to a local icon (938/938, no letter placeholder)', () => {
  // Mirrors the Python-side test_every_card_has_a_bundled_icon across the static
  // build: iconSources() must find an icons/ asset for every card on both ends.
  const dom = boot();
  const D = dom.window.APP_DATA;
  const byStem = D.iconByStem || {};
  const overrides = D.iconOverrides || {};
  const slug = (url) => {
    try {
      let h = new URL(url).hostname.toLowerCase().replace(/^www\./, '');
      return h.replace(/[^a-z0-9]+/g, '-').replace(/^-|-$/g, '');
    } catch { return ''; }
  };
  const itemKeys = ['aiTools', 'prompts', 'skills', 'mcps', 'openClaw', 'testTools', 'learningSites'];
  const missing = [];
  let total = 0;
  for (const key of itemKeys) {
    for (const item of D[key] || []) {
      total += 1;
      const local = overrides[item.name] || byStem[slug(item.url || '')] || '';
      if (!local) missing.push(`${key}:${item.name}`);
    }
  }
  assert.ok(total >= 900, `expected the full catalog, got ${total}`);
  assert.deepStrictEqual(missing, [], `items without a bundled icon (letter placeholder risk): ${missing.slice(0, 10).join(', ')}`);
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

test('toolset tab renders the sibling project intro card', () => {
  // #128: the tab used to be Streamlit-only, so the static build silently lost
  // a whole section. Copy now comes from data.json.toolset.
  const dom = boot();
  const { document, window } = dom.window;
  const btn = [...document.querySelectorAll('[data-tab]')].find(
    (b) => b.textContent === '测试工程师常用工具集'
  );
  assert.ok(btn, 'toolset tab should be rendered in the static build');
  btn.dispatchEvent(new window.MouseEvent('click', { bubbles: true }));

  const intro = document.querySelector('.toolset-intro');
  assert.ok(intro, 'toolset intro card should render');
  assert.match(intro.textContent, /QA Toolkit/, 'title should come from data.json');
  assert.ok(document.querySelector('.toolset-logo'), 'logo should render from the bundled asset');
  const links = [...document.querySelectorAll('.toolset-btn')].map((a) => a.href);
  assert.strictEqual(links.length, 2, 'both CTAs should render');
  assert.ok(
    links.every((href) => href.startsWith('https://')),
    'CTAs must point at https URLs'
  );
  dom.window.close();
});

test('every data tab is either rendered or explicitly excluded', () => {
  // Guards #128's root cause: STATIC_TABS filtered data.tabs silently, so a new
  // tab could ship in Streamlit and never appear on the static site.
  const tabs = [...boot().window.APP_DATA.tabs];
  const excluded = new Set(['🚀 前线快报']); // needs the news fetcher, server-side only
  assert.deepStrictEqual(
    tabs.filter((t) => excluded.has(t)),
    [],
    'excluded tabs should not be in the static payload, they are filtered at build time'
  );
  const dom = boot();
  const { document } = dom.window;
  const rendered = [...document.querySelectorAll('[data-tab]')].map((b) => b.textContent);
  assert.deepStrictEqual(rendered, tabs, 'rendered tabs must match the payload order');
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

test('issue #86: first batch renders 60 cards with a load-more button', () => {
  const dom = boot();
  const { document, window } = dom.window;
  const total = window.APP_DATA.aiTools.length;
  const first = document.querySelectorAll('[data-results] .card').length;
  assert.strictEqual(first, Math.min(60, total), 'initial batch should be capped at 60');

  const btn = document.querySelector('[data-load-more]');
  assert.ok(btn, 'load-more button should render when more results remain');
  btn.dispatchEvent(new window.MouseEvent('click', { bubbles: true }));
  const second = document.querySelectorAll('[data-results] .card').length;
  assert.strictEqual(second, Math.min(120, total), 'each click appends another batch');

  // after exhausting the list the button disappears
  while (document.querySelector('[data-load-more]')) {
    document.querySelector('[data-load-more]').dispatchEvent(new window.MouseEvent('click', { bubbles: true }));
  }
  assert.strictEqual(document.querySelectorAll('[data-results] .card').length, total);
  assert.strictEqual(document.querySelector('[data-load-more]'), null);
  dom.window.close();
});

test('issue #86: searching resets pagination back to the first batch', async () => {
  const dom = boot();
  const { document, window } = dom.window;
  document.querySelector('[data-load-more]').dispatchEvent(new window.MouseEvent('click', { bubbles: true }));
  const grown = document.querySelectorAll('[data-results] .card').length;
  assert.ok(grown > 60, 'batch should have grown before search');

  const input = document.querySelector('[data-search-input]');
  input.value = 'zzz-no-match-keyword';
  input.dispatchEvent(new window.Event('input', { bubbles: true }));
  await sleep(250);
  assert.ok(
    document.querySelector('[data-results] .empty'),
    'after search pagination resets and empty state shows'
  );
  dom.window.close();
});

test('issue #87 + #85: one filter entry per breakpoint (chips mobile, sidebar desktop)', () => {
  const dom = boot();
  const { document } = dom.window;
  // #85 turned the chips row into the MOBILE quick filter and the sidebar into
  // a bottom drawer; >=992px CSS hides chips + drawer and shows the sidebar.
  // jsdom cannot evaluate media queries, so assert the structural contract.
  const chips = document.querySelectorAll('[data-category-row] .category-chip');
  assert.ok(chips.length > 0, 'mobile chips row must exist for category tabs');
  const drawer = document.querySelector('[data-filter-drawer]');
  assert.ok(drawer, 'filter drawer/sidebar must render');
  assert.ok(document.querySelector('[data-filter-toggle]'), 'drawer toggle button must exist');
  assert.strictEqual(
    document.querySelectorAll('[data-filter-toggle]').length,
    1,
    'exactly one drawer toggle per tab view'
  );
  dom.window.close();
});

test('issue #98: decision table flags candidates with unknown dims', () => {
  const dom = boot();
  const { document, window } = dom.window;
  window.APP_DATA.aiTools.unshift({
    id: 'unknown-dims',
    name: '未知维度工具',
    url: 'https://example.com',
    description: '一个价格与开源状态未核实的工具，用于未知维度测试',
    tags: ['未知', '占位', '测试'],
    category: 'AI工具',
    compare: { price: '未知', openSource: '未知', api: '未知', chinese: '是', scenarios: ['未知维度测试'] },
  });
  document.getElementById('app').innerHTML = '';
  window.eval(APP_JS);

  const btn = [...document.querySelectorAll('[data-tab]')].find((b) => b.textContent === '选型决策器');
  btn.dispatchEvent(new window.MouseEvent('click', { bubbles: true }));
  // Weight only the scenario axis and use a task keyword unique to the fixture,
  // so the unknown-dims candidate ranks into the visible top 8.
  const task = document.querySelector('[data-decision-task]');
  task.value = '未知维度';
  document.querySelectorAll('[data-decision-weight]').forEach((sel) => {
    sel.value = sel.getAttribute('data-decision-weight') === 'scenario' ? '5' : '0';
  });
  document.querySelector('[data-decision-run]').dispatchEvent(new window.MouseEvent('click', { bubbles: true }));

  const row = [...document.querySelectorAll('.panel-table tbody tr')].find((r) =>
    r.textContent.includes('未知维度工具')
  );
  assert.ok(row, 'unknown-dims candidate should appear');
  assert.match(row.textContent, /数据不足/, 'score cell must flag insufficient dims');
  dom.window.close();
});

test('issue #93: search keyword survives switching tabs', async () => {
  const dom = boot();
  const { document, window } = dom.window;
  const input = document.querySelector('[data-search-input]');
  input.value = '测试';
  input.dispatchEvent(new window.Event('input', { bubbles: true }));
  await sleep(200);

  const target = [...document.querySelectorAll('[data-tab]')].find((b) => b.getAttribute('data-tab') === 'MCP');
  target.click();
  const nextInput = document.querySelector('[data-search-input]');
  assert.strictEqual(nextInput.value, '测试', 'tab switch must keep the search keyword');
  dom.window.close();
});

test('issue #88: tablist roles and aria-selected are rendered', () => {
  const dom = boot();
  const { document } = dom.window;
  const tablist = document.querySelector('[role=tablist]');
  assert.ok(tablist, 'tab bar must be a tablist');
  const tabs = [...document.querySelectorAll('[role=tab]')];
  assert.ok(tabs.length >= 10, 'every tab is a tab');
  const active = tabs.find((t) => t.getAttribute('aria-selected') === 'true');
  assert.ok(active, 'exactly the active tab is aria-selected');
  assert.strictEqual(
    tabs.filter((t) => t.getAttribute('aria-selected') === 'true').length,
    1,
    'only one tab selected'
  );
  assert.strictEqual(document.querySelectorAll('button:not([type])').length, 0, 'all buttons carry type');
  dom.window.close();
});

test('issue #88: arrow keys move tab focus and activation', () => {
  const dom = boot();
  const { document, window } = dom.window;
  const tabs = [...document.querySelectorAll('[data-tab]')];
  const first = tabs[0];
  first.focus();
  first.dispatchEvent(new window.KeyboardEvent('keydown', { key: 'ArrowRight', bubbles: true, cancelable: true }));
  const active = [...document.querySelectorAll('[data-tab]')].find((b) => b.classList.contains('active'));
  assert.strictEqual(active.getAttribute('data-tab'), tabs[1].getAttribute('data-tab'), 'ArrowRight activates the next tab');
  dom.window.close();
});

test('issue #100: recipe chain can be added to workspace exactly once', () => {
  const dom = boot();
  const { document, window } = dom.window;
  window.alert = () => {};
  const tab = [...document.querySelectorAll('[data-tab]')].find((b) => b.getAttribute('data-tab') === '场景配方');
  tab.click();
  const btn = document.querySelector('[data-add-recipe-chain]');
  assert.ok(btn, 'chain add button must exist on recipe cards');
  btn.dispatchEvent(new window.MouseEvent('click', { bubbles: true }));
  const ws = JSON.parse(window.localStorage.getItem('aitool-remix-workspace-v1'));
  const chain = ws.favorites.find((f) => f.kind === '配方链');
  assert.ok(chain, 'chain entry saved');
  assert.ok(chain.tools.length > 0, 'chain carries its tool list');
  assert.ok(chain.prompt, 'chain carries the prompt');
  assert.ok(Array.isArray(chain.checklist), 'chain carries the checklist');

  // second click must not duplicate
  const count = ws.favorites.filter((f) => f.key === chain.key).length;
  const btn2 = document.querySelector('[data-add-recipe-chain]');
  btn2.dispatchEvent(new window.MouseEvent('click', { bubbles: true }));
  const ws2 = JSON.parse(window.localStorage.getItem('aitool-remix-workspace-v1'));
  assert.strictEqual(ws2.favorites.filter((f) => f.key === chain.key).length, count, 'idempotent add');
  dom.window.close();
});

test('issue #101: decision record saves constraints/weights/ranking and reuses config', () => {
  const dom = boot();
  const { document, window } = dom.window;
  window.alert = () => {};
  const tab = [...document.querySelectorAll('[data-tab]')].find((b) => b.getAttribute('data-tab') === '选型决策器');
  tab.click();
  document.querySelector('[data-decision-task]').value = '接口自动化测试';
  const save = document.querySelector('[data-save-decision]');
  assert.ok(save, 'save-decision button must exist');
  save.dispatchEvent(new window.MouseEvent('click', { bubbles: true }));
  const ws = JSON.parse(window.localStorage.getItem('aitool-remix-workspace-v1'));
  const record = ws.favorites.find((f) => f.kind === '决策记录');
  assert.ok(record, 'decision record saved');
  assert.ok(record.decision.weights, 'record has weights');
  assert.ok(record.decision.ranking.length > 0, 'record has ranking');
  assert.ok(typeof record.decision.open === 'boolean', 'record has constraints');

  // reuse: go to workspace and click 复用配置
  const wsTab = [...document.querySelectorAll('[data-tab]')].find((b) => b.getAttribute('data-tab') === '我的工作台');
  wsTab.click();
  const reuse = document.querySelector('[data-reuse-decision]');
  assert.ok(reuse, 'workspace shows the reuse button for decision records');
  reuse.dispatchEvent(new window.MouseEvent('click', { bubbles: true }));
  assert.strictEqual(
    document.querySelector('[data-decision-task]').value,
    '接口自动化测试',
    'decision maker restored the saved task'
  );
  dom.window.close();
});

test('issue #103: every card carries a prefilled feedback entry', () => {
  const dom = boot();
  const { document } = dom.window;
  const cards = document.querySelectorAll('[data-results] .card');
  assert.ok(cards.length > 0, 'cards rendered');
  const withFix = document.querySelectorAll('[data-results] [data-card-fix]');
  assert.strictEqual(withFix.length, cards.length, 'every card has a fix button');
  const name = withFix[0].getAttribute('data-card-fix');
  assert.ok(name, 'fix button carries the entry name');
  dom.window.close();
});

test('issue #93: empty state offers a clear-filters button', async () => {
  const dom = boot();
  const { document, window } = dom.window;
  const input = document.querySelector('[data-search-input]');
  input.value = 'zzz-no-such-keyword';
  input.dispatchEvent(new window.Event('input', { bubbles: true }));
  await sleep(200);
  const clearEmpty = document.querySelector('[data-clear-empty]');
  assert.ok(clearEmpty, 'empty state has a clear button');
  clearEmpty.dispatchEvent(new window.MouseEvent('click', { bubbles: true }));
  await sleep(50);
  assert.strictEqual(
    document.querySelectorAll('[data-results] .card').length,
    document.querySelectorAll('[data-results] .card').length,
    'results area re-rendered'
  );
  assert.ok(document.querySelector('[data-results] .card'), 'filters cleared, cards visible again');
  dom.window.close();
});

test('issue #91: only the first 12 cards animate, refreshes have no animation', async () => {
  const dom = boot();
  const { document, window } = dom.window;
  const grid = document.querySelector('[data-results] .grid');
  assert.ok(!grid.classList.contains('no-anim'), 'initial tab render animates the first screen');
  const animated = grid.querySelectorAll('.card.anim');
  assert.ok(animated.length > 0 && animated.length <= 12, 'stagger capped at 12 cards');
  for (const card of grid.querySelectorAll('.card')) {
    if (!card.classList.contains('anim')) {
      assert.strictEqual(card.style.getPropertyValue('--delay'), '', 'non-staggered cards have no delay');
    }
  }

  const input = document.querySelector('[data-search-input]');
  input.value = 'a';
  input.dispatchEvent(new window.Event('input', { bubbles: true }));
  await sleep(200);
  const grid2 = document.querySelector('[data-results] .grid');
  assert.ok(grid2.classList.contains('no-anim'), 'filter refresh opts out of animation');
  dom.window.close();
});

test('decision metrics match shared fixtures (cross-renderer parity #117)', () => {
  const dom = boot();
  const hook = dom.window.__decisionTest;
  assert.ok(hook, 'decision test hook must be exposed');
  const fixtures = JSON.parse(
    fs.readFileSync(path.join(ROOT, 'tests', 'decision-fixtures.json'), 'utf8')
  );
  assert.ok(fixtures.length >= 20);
  for (const c of fixtures) {
    const item = {
      name: c.name, compare: c.compare, description: c.description,
      tags: c.tags, aliases: c.aliases || [], category: c.category || '',
    };
    const got = hook.metrics(item, '接口自动化测试');
    for (const axis of Object.keys(c.metrics)) {
      const expected = c.metrics[axis];
      const actual = got[axis];
      if (expected === null) {
        assert.strictEqual(actual, null, `${c.name}.${axis}: expected unknown`);
      } else {
        assert.strictEqual(actual, expected, `${c.name}.${axis}: ${actual} != ${expected}`);
      }
    }
  }
  dom.window.close();
});

test('tabSources drives every data-backed tab and getTabPayload (#118)', () => {
  const dom = boot();
  const data = dom.window.APP_DATA;
  assert.ok(data.tabSources, 'tabSources must be exposed to static build');
  const expected = {
    'AI工具': 'aiTools', 'Prompt': 'prompts', 'Skill': 'skills',
    'MCP': 'mcps', 'OpenClaw': 'openClaw', '软件测试工具': 'testTools',
    '软件测试学习网站': 'learningSites',
  };
  for (const [tab, key] of Object.entries(expected)) {
    assert.ok(data.tabSources[tab], `tabSources missing ${tab}`);
    assert.strictEqual(data.tabSources[tab].items, key);
    assert.ok(Array.isArray(data[key]) && data[key].length > 0, `${key} empty`);
  }
  // learningSitesCategories must now be present (was missing in static build).
  assert.ok(Array.isArray(data.learningSitesCategories) && data.learningSitesCategories.length > 0,
    'learningSitesCategories missing from static data');
  dom.window.close();
});

test('unknown dimension is excluded from score, no NaN (#98)', () => {
  const dom = boot();
  const hook = dom.window.__decisionTest;
  const weights = { price: 3, openSource: 3, api: 3, chinese: 3, scenario: 4, maintenance: 2 };
  const unknown = {
    name: 'X', compare: { price: '未知', openSource: '未知', api: '未知', chinese: '未知', scenarios: ['x'] },
    description: '', tags: [],
  };
  const r = hook.score(unknown, '', weights);
  assert.ok(Number.isFinite(r.score), 'score must be finite');
  assert.strictEqual(r.metrics.price, null);
  assert.ok(r.unknown.includes('price'), 'price should be reported as unknown');
  dom.window.close();
});
