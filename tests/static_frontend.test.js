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
// #240: 快报载荷（news.js）与 data.js 同属静态产物，测试要一并注入。
const NEWS_JS = fs.readFileSync(path.join(ROOT, 'news.js'), 'utf8');
const CSS = fs.readFileSync(path.join(ROOT, 'styles.css'), 'utf8');

// #242: 移动端布局（<992px）——侧栏是底部抽屉，开关行为与桌面 rail 不同。
function bootMobile(url) {
  const dom = new JSDOM('<!doctype html><html><body><main id="app"></main></body></html>', {
    url: url || 'http://localhost:8080/index.html',
    runScripts: 'outside-only',
    pretendToBeVisual: true,
  });
  dom.window.open = () => null;
  dom.window.matchMedia = (q) => ({
    matches: /max-width:\s*991/.test(String(q)),
    media: String(q),
    onchange: null,
    addListener() {},
    removeListener() {},
    addEventListener() {},
    removeEventListener() {},
    dispatchEvent() {
      return false;
    },
  });
  dom.window.eval(DATA_JS);
  dom.window.eval(NEWS_JS);
  dom.window.eval(APP_JS);
  return dom;
}

function boot(url) {
  const dom = new JSDOM('<!doctype html><html><body><main id="app"></main></body></html>', {
    url: url || 'http://localhost:8080/index.html',
    runScripts: 'outside-only',
    pretendToBeVisual: true,
  });
  dom.window.open = () => null;
  dom.window.eval(DATA_JS);
  dom.window.eval(NEWS_JS);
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
  const cards = [...document.querySelectorAll('.mini-card')];
  assert.ok(cards.length > 0, 'expected cards');

  const local = cards.filter((c) => (c.querySelector('.mini-icon').getAttribute('src') || '').startsWith('icons/'));
  assert.ok(local.length > 0, 'at least some cards must use icons/ assets');

  const google = cards.filter((c) => (c.querySelector('.mini-icon').getAttribute('src') || '').includes('google.com/s2/favicons'));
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
  // Mirrors Python-side ICON_GAPS: these sites only return grey letter tiles,
  // so they intentionally use the online favicon fallback with no bundled asset.
  const iconGaps = new Set(['Clockwise', 'KillerPDF', 'OpenPencil', 'Pixlane', 'Woodpecker CI', 'Thine', 'Better Analyst', 'Craft Anything', 'jq',
    'Intelligent-Model-Router', 'Walzer', '格知 AI 表格']);
  const missing = [];
  let total = 0;
  for (const key of itemKeys) {
    for (const item of D[key] || []) {
      total += 1;
      if (iconGaps.has(item.name)) continue;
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
  const hits = [...document.querySelectorAll('[data-results] .mini-hit')];
  assert.ok(hits.length > 0, 'compact cards expose a real anchor');

  for (const hit of hits.slice(0, 50)) {
    assert.strictEqual(hit.tagName, 'A', 'card link should be an anchor');
    assert.ok(hit.getAttribute('href'), 'card needs href');
    assert.strictEqual(hit.getAttribute('target'), '_blank');
    assert.strictEqual(hit.getAttribute('rel'), 'noopener noreferrer');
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
    category: 'AI写作',
  });
  document.getElementById('app').innerHTML = '';
  window.eval(APP_JS);

  assert.strictEqual(document.querySelectorAll('.mini-card img[src="x"], .mini-card script').length, 0);
  // #145: 分类板块里的紧凑卡片用的是 .mini-name；注入的条目会排进对应分类板块。
  assert.ok(
    [...document.querySelectorAll('[data-results] .mini-name')].some((n) => /<img/.test(n.textContent)),
    'injected name must render as escaped text'
  );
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
    category: 'AI写作',
  });
  document.getElementById('app').innerHTML = '';
  window.eval(APP_JS);

  const card = [...document.querySelectorAll('.mini-card')].find(
    (c) => c.querySelector('.mini-name').textContent === 'bad url'
  );
  assert.ok(card, 'card rendered');
  assert.strictEqual(card.querySelector('.mini-hit'), null, 'javascript: URL must not become a link');
  dom.window.close();
});

test('#OSS: 技术资源库不再渲染姊妹项目介绍卡（已并入开源项目探索）', () => {
  const dom = boot();
  const { document, window } = dom.window;
  const btn = [...document.querySelectorAll('[data-tab]')].find(
    (b) => b.getAttribute('data-tab') === '技术资源库'
  );
  assert.ok(btn, 'toolset tab should be rendered in the static build');
  btn.dispatchEvent(new window.MouseEvent('click', { bubbles: true }));

  assert.ok(!document.querySelector('.toolset-intro'), '介绍卡应下线，避免与开源探索重复');
  assert.ok(!document.querySelector('.toolset-logo'), '介绍卡 logo 不应再出现');
  assert.ok(document.querySelector('.toolboard'), '列表主体仍应正常渲染');
  dom.window.close();
});

test('every data tab is either rendered or explicitly excluded', () => {
  // Guards #128's root cause: STATIC_TABS filtered data.tabs silently, so a new
  // tab could ship in Streamlit and never appear on the static site.
  const tabs = [...boot().window.APP_DATA.tabs];
  // #240: 快报改成静态站自己渲染（news.js 快照），静态载荷不再排除任何 tab。
  const excluded = new Set();
  assert.deepStrictEqual(
    tabs.filter((t) => excluded.has(t)),
    [],
    'excluded tabs should not be in the static payload, they are filtered at build time'
  );
  assert.ok(tabs.some((t) => t.indexOf('快报') !== -1), '静态载荷必须包含快报 tab');
  const dom = boot();
  const { document } = dom.window;
  const rendered = [...document.querySelectorAll('[data-tab]')].map((b) => b.textContent);
  assert.deepStrictEqual(rendered, tabs, 'rendered tabs must match the payload order');
  dom.window.close();
});

test('scenario recipe tab renders prompts and checklists', () => {
  const dom = boot();
  const { document, window } = dom.window;
  const btn = [...document.querySelectorAll('[data-tab]')].find((b) => b.textContent === '方案中心');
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
  const btn = [...document.querySelectorAll('[data-tab]')].find((b) => b.textContent === '方案中心');
  assert.ok(btn, 'decision tab should exist');
  btn.dispatchEvent(new window.MouseEvent('click', { bubbles: true }));
  const wbView = document.querySelector('[data-workbench-view="选型决策器"]');
  if (wbView) wbView.dispatchEvent(new window.MouseEvent('click', { bubbles: true }));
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

test('issue #145: each category board shows 20 cards and expands in place', () => {
  const dom = boot();
  const { document, window } = dom.window;
  const sections = document.querySelectorAll('[data-results] .tool-section--cat');
  assert.ok(sections.length > 1, 'AI工具 renders one board per category');

  const first = sections[0];
  const cards = first.querySelectorAll('.mini-card');
  assert.strictEqual(cards.length, 20, 'each board starts with 20 compact cards');

  const key = first.getAttribute('data-section');
  const more = first.querySelector('[data-section-more]');
  assert.ok(more, '查看更多 renders when the board has more entries');
  more.dispatchEvent(new window.MouseEvent('click', { bubbles: true }));
  // 重新渲染后旧引用会脱离文档，按 data-section 重新取
  const after = document.querySelector(`[data-results] .tool-section[data-section="${key}"]`);
  assert.ok(after.querySelectorAll('.mini-card').length > 20, '查看更多 expands the board in place');
  assert.strictEqual(after.querySelector('[data-section-more]').textContent, '收起');
  dom.window.close();
});

test('issue #93: searching an unknown keyword falls back to the empty state', async () => {
  const dom = boot();
  const { document, window } = dom.window;
  const input = document.querySelector('[data-search-input]');
  input.value = 'zzz-no-match-keyword';
  input.dispatchEvent(new window.Event('input', { bubbles: true }));
  await sleep(250);
  assert.ok(document.querySelector('[data-results] .empty'), 'empty state shows when nothing matches');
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
    category: 'AI写作',
    compare: { price: '未知', openSource: '未知', api: '未知', chinese: '是', scenarios: ['未知维度测试'] },
  });
  document.getElementById('app').innerHTML = '';
  window.eval(APP_JS);

  const btn = [...document.querySelectorAll('[data-tab]')].find((b) => b.textContent === '方案中心');
  btn.dispatchEvent(new window.MouseEvent('click', { bubbles: true }));
  const wbDecide = document.querySelector('[data-workbench-view="选型决策器"]');
  if (wbDecide) wbDecide.dispatchEvent(new window.MouseEvent('click', { bubbles: true }));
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

  const target = [...document.querySelectorAll('[data-tab]')].find((b) => b.getAttribute('data-tab') === '技术资源库');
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
  // 静态包没有「🚀 前线快报」（实时快报靠服务端抓取），MCP/Prompt/OpenClaw/Skill
  // 都已并入 AI工具 分类（#181/#190），剩下 AI工具 / 软件测试 / 方案中心 / 关于我们。
  assert.ok(tabs.length >= 4, 'every tab is a tab');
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
  const tab = [...document.querySelectorAll('[data-tab]')].find((b) => b.getAttribute('data-tab') === '方案中心');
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
  const tab = [...document.querySelectorAll('[data-tab]')].find((b) => b.getAttribute('data-tab') === '方案中心');
  tab.click();
  // #149: 三个视图改成侧栏切换，先切到「选型决策器」
  const wbView = document.querySelector('[data-workbench-view="选型决策器"]');
  if (wbView) wbView.dispatchEvent(new window.MouseEvent('click', { bubbles: true }));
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
  // #237: 我的工作台已是顶栏独立 tab。
  const wsTab = [...document.querySelectorAll('[data-tab]')].find((b) => b.getAttribute('data-tab') === '我的工作台');
  assert.ok(wsTab, '我的工作台 独立 tab 应存在');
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
  const cards = document.querySelectorAll('[data-results] .mini-card');
  assert.ok(cards.length > 0, 'cards rendered');
  const withFix = document.querySelectorAll('[data-results] .mini-card [data-card-fix]');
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
  assert.ok(
    document.querySelectorAll('[data-results] .mini-card').length > 0,
    'filters cleared, cards visible again'
  );
  dom.window.close();
});

test('issue #91: only the first 12 cards animate, refreshes have no animation', async () => {
  const dom = boot();
  const { document, window } = dom.window;
  // #145: AI工具 密排网格不做入场动画；#160 起次级栏目也板块化，动画守卫改用
  // 软件测试栏目首个板块的 mini-card（首屏 12 张 stagger），验证上限与刷新关闭。
  const qaTab = [...document.querySelectorAll('[data-tab]')].find((b) => b.getAttribute('data-tab') === '技术资源库');
  qaTab.click();
  const grid = document.querySelector('[data-results] .mini-grid');
  assert.ok(grid, '软件测试 renders a compact card grid');
  assert.ok(!grid.classList.contains('no-anim'), 'initial tab render animates the first screen');
  const animated = grid.querySelectorAll('.mini-card.anim');
  assert.ok(animated.length > 0 && animated.length <= 12, 'stagger capped at 12 cards');
  for (const card of grid.querySelectorAll('.mini-card')) {
    if (!card.classList.contains('anim')) {
      assert.strictEqual(card.style.getPropertyValue('--delay'), '', 'non-staggered cards have no delay');
    }
  }

  const input = document.querySelector('[data-search-input]');
  input.value = 'a';
  input.dispatchEvent(new window.Event('input', { bubbles: true }));
  await sleep(200);
  const grid2 = document.querySelector('[data-results] .mini-grid');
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
  const expected = {'AI资源库': 'aiTools', '技术资源库': 'testTools'};
  for (const [tab, key] of Object.entries(expected)) {
    assert.ok(data.tabSources[tab], `tabSources missing ${tab}`);
    assert.strictEqual(data.tabSources[tab].items, key);
    assert.ok(Array.isArray(data[key]) && data[key].length > 0, `${key} empty`);
  }
  // MCP / Prompt / OpenClaw / Skill 四组资源统一收在 AI资源库
  assert.ok(Array.isArray(data.aiResources) && data.aiResources.length > 0, 'aiResources empty');
  // #148/#195: 技术资源库 = 测试工具 + 学习网站 + 与 AI 无关的开发/数据资源
  assert.ok(
    (data.tabSources['技术资源库'].extra || []).some((e) => e.items === 'learningSites'),
    '技术资源库 must also pull learningSites'
  );
  assert.ok(
    (data.tabSources['技术资源库'].extra || []).some((e) => e.items === 'techResources'),
    '技术资源库 must also pull techResources'
  );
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

test('#140: 侧栏可收起为图标 rail，点分类后定位结果区', () => {
  const dom = boot();
  const { document } = dom.window;
  const toggle = document.querySelector('[data-sidebar-toggle]');
  assert.ok(toggle, 'sidebar toggle button must exist');
  assert.ok(document.querySelector('[data-results-anchor]'), 'scroll anchor must exist');

  toggle.dispatchEvent(new dom.window.MouseEvent('click', { bubbles: true }));
  assert.ok(document.body.classList.contains('sidebar-collapsed'), 'toggle should collapse the rail');
  assert.strictEqual(dom.window.localStorage.getItem('aitool-sidebar-collapsed'), '1', 'collapse persists');
  toggle.dispatchEvent(new dom.window.MouseEvent('click', { bubbles: true }));
  assert.ok(!document.body.classList.contains('sidebar-collapsed'), 'toggle should expand again');

  const sideItem = document.querySelector('.sidebar .side-item[data-category="AI图像"]');
  assert.ok(sideItem, 'sidebar category must render');
  assert.ok(sideItem.title.includes('AI图像'), 'collapsed rail needs a title tooltip');
  dom.window.close();
});

test('#138: ai-bot 风格首页包含居中搜索区、四色入口与热门标签', () => {
  const dom = boot();
  const { document } = dom.window;
  assert.ok(document.querySelector('.hero-title img[src$="logo-remix.svg"]'), 'hero logo must render');
  assert.ok(document.querySelector('.hero-filters [data-search-input]'), 'search must live in hero');
  assert.strictEqual(document.querySelectorAll('.feature-tile').length, 4, 'four quick entry tiles');
  assert.ok(document.querySelector('.search-engines'), 'search engine hint row');
  assert.ok(document.querySelector('.hot-pill'), 'hot tools label above the grid');
  assert.strictEqual(document.querySelectorAll('[role="tab"]').length, (dom.window.APP_DATA.tabs || []).length,
    'quick tiles must not be counted as tabs');
  dom.window.close();
});

test('#141: curated sections render above results and expand in place', () => {
  const dom = boot();
  const { document, window } = dom.window;

  const sections = document.querySelectorAll('.toolboard .tool-section');
  assert.ok(sections.length >= 2, '热门工具 + 最新收录 should render');
  // 分类板块的标题是 .section-title，热门/最新是 .section-pill
  const labels = Array.from(sections).map((s) => (s.querySelector('.section-pill') || s.querySelector('.section-title')).textContent);
  assert.ok(labels.includes('热门工具'), 'hot section present');
  assert.ok(!labels.includes('最新收录'), 'latest board was removed in #147');

  const hot = document.querySelector('[data-section="hot"]');
  const hotCards = hot.querySelectorAll('.mini-card');
  assert.strictEqual(hotCards.length, 12, '#188: hot section shows two rows of six');

  // #147: 热门工具只铺固定入口，不再给查看更多
  assert.strictEqual(hot.querySelector('[data-section-more]'), null, 'hot board has no 查看更多');

  // #188: 轮换批次时间保留；Skill 全量索引入口已按反馈去掉，侧栏分类仍可进入。
  assert.ok(hot.querySelector('.section-rotated'), 'rotation timestamp present');
  assert.strictEqual(hot.querySelector('.section-skill-link'), null, 'Skill quick entry removed from hot board');

  // #247: 热点 Skill 已迁到「开源项目探索」，AI资源库首页不再出现
  assert.strictEqual(document.querySelector('.skillhot-shell'), null, 'AI资源库首页不再展示 Skill 热点');
  dom.window.close();
});

test('#247/#249: 高星仓库精选在开源项目探索里用并排 tab 切换分组', async () => {
  const dom = boot('http://localhost:8080/index.html?tab=开源项目探索');
  const { document, window } = dom.window;
  const hot = document.querySelector('.skillhot-shell');
  assert.ok(hot, '开源项目探索应展示高星仓库精选板块');
  assert.match(hot.querySelector('.skillhot-head').textContent, /高星仓库精选/, '#248: 模块改名');
  assert.match(hot.querySelector('.skillhot-status').textContent, /15\.2k\+ Star/, '标明收录阈值');

  // #249: 三组并排 tab，只渲染当前组
  const tabs = [...hot.querySelectorAll('.skillhot-tabs [data-skillhot-group]')];
  assert.deepStrictEqual(
    tabs.map((b) => b.getAttribute('data-skillhot-group')),
    ['官方高星基础', '社区高热实践库', '测试与自动化高星', 'AI Agent 与应用', 'AI 编程工具', '大模型与推理', '安全与渗透测试'],
    '七组 tab 并排'
  );
  assert.strictEqual(tabs[0].getAttribute('aria-selected'), 'true', '默认选中第一组');
  assert.ok(tabs.every((b) => /\d+/.test(b.querySelector('.skillhot-tab-count').textContent)), 'tab 带条数');
  assert.strictEqual(hot.querySelectorAll('.skillhot-group').length, 1, '一次只渲染当前分组');
  assert.strictEqual(hot.querySelectorAll('.skillhot-card').length, 5, '第一组 5 个仓库');
  assert.strictEqual(hot.querySelector('[data-skillhot-active]').getAttribute('data-skillhot-active'), '官方高星基础');
  assert.strictEqual(hot.querySelector('a[href="https://github.com/e2e-inc/e2e"]'), null, 'e2e 不在第一组');

  // 切到「测试与自动化高星」：e2e 阈值基准与 Playwright / Promptfoo 都在
  tabs[2].dispatchEvent(new window.MouseEvent('click', { bubbles: true }));
  let now = document.querySelector('.skillhot-shell');
  assert.strictEqual(now.querySelector('[data-skillhot-active]').getAttribute('data-skillhot-active'), '测试与自动化高星');
  assert.strictEqual(now.querySelectorAll('.skillhot-card').length, 7, '第三组 7 个仓库');
  assert.ok(now.querySelector('a[href="https://github.com/e2e-inc/e2e"]'), 'e2e 下载地址');
  assert.ok(now.querySelector('a[href="https://github.com/microsoft/playwright"]'), 'Playwright 应展示');
  assert.ok(now.querySelector('a[href="https://github.com/promptfoo/promptfoo"]'), 'Promptfoo 应展示');
  assert.strictEqual(
    now.querySelector('[data-skillhot-group="测试与自动化高星"]').getAttribute('aria-selected'),
    'true',
    '选中态跟随切换'
  );

  // 切到「社区高热实践库」
  [...document.querySelectorAll('[data-skillhot-group]')]
    .find((b) => b.getAttribute('data-skillhot-group') === '社区高热实践库')
    .dispatchEvent(new window.MouseEvent('click', { bubbles: true }));
  now = document.querySelector('.skillhot-shell');
  assert.strictEqual(now.querySelectorAll('.skillhot-card').length, 7, '第二组 7 个仓库');
  assert.ok(now.querySelector('a[href="https://github.com/VoltAgent/awesome-openclaw-skills"]'));

  // #250: 新增高星分组：AI Agent 与应用 / AI 编程工具 / 大模型与推理 / 安全与渗透测试
  [...document.querySelectorAll('[data-skillhot-group]')]
    .find((b) => b.getAttribute('data-skillhot-group') === 'AI Agent 与应用')
    .dispatchEvent(new window.MouseEvent('click', { bubbles: true }));
  now = document.querySelector('.skillhot-shell');
  assert.strictEqual(now.querySelectorAll('.skillhot-card').length, 8, 'AI Agent 与应用 8 个');
  assert.ok(now.querySelector('a[href="https://github.com/langgenius/dify"]'));
  assert.ok(now.querySelector('a[href="https://github.com/langchain-ai/langchain"]'));

  [...document.querySelectorAll('[data-skillhot-group]')]
    .find((b) => b.getAttribute('data-skillhot-group') === 'AI 编程工具')
    .dispatchEvent(new window.MouseEvent('click', { bubbles: true }));
  now = document.querySelector('.skillhot-shell');
  assert.strictEqual(now.querySelectorAll('.skillhot-card').length, 7, 'AI 编程工具 7 个');
  assert.ok(now.querySelector('a[href="https://github.com/openai/codex"]'));
  assert.ok(now.querySelector('a[href="https://github.com/anomalyco/opencode"]'));

  [...document.querySelectorAll('[data-skillhot-group]')]
    .find((b) => b.getAttribute('data-skillhot-group') === '大模型与推理')
    .dispatchEvent(new window.MouseEvent('click', { bubbles: true }));
  now = document.querySelector('.skillhot-shell');
  assert.strictEqual(now.querySelectorAll('.skillhot-card').length, 5, '大模型与推理 5 个');
  assert.ok(now.querySelector('a[href="https://github.com/ollama/ollama"]'));
  assert.ok(now.querySelector('a[href="https://github.com/vllm-project/vllm"]'));

  [...document.querySelectorAll('[data-skillhot-group]')]
    .find((b) => b.getAttribute('data-skillhot-group') === '安全与渗透测试')
    .dispatchEvent(new window.MouseEvent('click', { bubbles: true }));
  now = document.querySelector('.skillhot-shell');
  assert.strictEqual(now.querySelectorAll('.skillhot-card').length, 5, '安全与渗透测试 5 个');
  assert.ok(now.querySelector('a[href="https://github.com/usestrix/strix"]'));
  assert.ok(now.querySelector('a[href="https://github.com/OWASP/CheatSheetSeries"]'));

  // 板块在开源项目网格之前，作为入口；计数行仍在
  const board = document.querySelector('.toolboard');
  assert.ok(board.innerHTML.indexOf('skillhot-shell') < board.innerHTML.indexOf('oss-grid'), '高星仓库精选在项目网格之前');
  assert.ok(document.querySelector('[data-oss-count]'), '开源计数行保留');

  // 搜索关键词后，板块让位给项目结果
  const input = document.querySelector('[data-oss-search]');
  input.value = 'qa-toolkit';
  input.dispatchEvent(new window.Event('input', { bubbles: true }));
  await new Promise((r) => setTimeout(r, 260));
  assert.strictEqual(document.querySelector('.skillhot-shell'), null, '搜索时隐藏高星仓库精选');
  assert.strictEqual(document.querySelectorAll('.oss-card').length, 1, '项目结果仍按关键词过滤');
  dom.window.close();
});

test('#188: hot batch rotates by hour and labels the window in Asia/Shanghai', () => {
  const dom = boot();
  const { document, window } = dom.window;
  const before = document.querySelector('[data-section="hot"] .section-rotated').textContent;
  const firstNames = [...document.querySelectorAll('[data-section="hot"] .mini-card .mini-name')]
    .map((n) => n.textContent).join('|');
  // 同一个小时窗口里内容稳定，跨窗口必须换一批。
  window.Date.now = () => 1_800_000_000_000;
  window.dispatchEvent(new window.Event('resize'));
  const api = window.__hotRotationTest;
  assert.ok(api, 'rotation helper exposed for parity tests');
  const ts = 1_800_000_000_000;
  const a = api(ts);
  const b = api(ts + 59 * 60 * 1000);
  const c = api(ts + 61 * 60 * 1000);
  assert.strictEqual(a.items.length, 12, 'batch has 12 entries');
  assert.strictEqual(a.refreshedAt, b.refreshedAt, 'same hour keeps the same label');
  assert.notStrictEqual(a.refreshedAt, c.refreshedAt, 'next hour advances the label');
  assert.notStrictEqual(a.items.map((x) => x.name).join('|'), c.items.map((x) => x.name).join('|'), 'next hour rotates the batch');
  assert.ok(firstNames.length > 0, 'initial batch rendered');
  assert.ok(before.includes('轮换更新于'), 'initial label rendered');
  dom.window.close();
});

test('#156: 常用组的目标切换与站外回车跳转', () => {
  const dom = boot();
  const { document, window } = dom.window;

  const engines = Array.from(document.querySelectorAll('[data-engine]'));
  const labels = engines.map((b) => b.textContent);
  assert.deepStrictEqual(labels, ['站内', 'Bing', '百度', 'Google', 'DuckDuckGo']);
  assert.ok(engines[0].classList.contains('active'), '站内 active by default');

  // click switches selection without wiping the input
  const input = document.querySelector('[data-search-input]');
  input.value = 'chatgpt';
  const bing = document.querySelector('[data-engine="bing"]');
  bing.dispatchEvent(new window.MouseEvent('click', { bubbles: true }));
  assert.ok(bing.classList.contains('active'), 'Bing becomes active');
  assert.ok(!engines[0].classList.contains('active'), '站内 loses active');
  assert.strictEqual(document.querySelector('[data-search-input]').value, 'chatgpt', 'input preserved');

  // Enter on an external engine opens a new tab (stub window.open)
  let opened = null;
  const origOpen = window.open;
  window.open = (url, target) => { opened = { url, target }; return null; };
  input.dispatchEvent(new window.KeyboardEvent('keydown', { key: 'Enter', bubbles: true }));
  window.open = origOpen;
  assert.ok(opened, 'Enter triggers window.open');
  assert.match(opened.url, /^https:\/\/www\.bing\.com\/search\?q=chatgpt$/);
  assert.strictEqual(opened.target, '_blank');
  dom.window.close();
});

test('#156: 分组标签切换下方目标行，且不整页重渲染', () => {
  const dom = boot();
  const { document, window } = dom.window;

  const groups = Array.from(document.querySelectorAll('[data-search-group]'));
  assert.deepStrictEqual(groups.map((b) => b.textContent), ['常用', '搜索', '社区', 'AI', '开发']);
  assert.ok(groups[0].classList.contains('active'), '默认常用组');

  const input = document.querySelector('[data-search-input]');
  input.value = 'chatgpt';

  groups.find((b) => b.getAttribute('data-search-group') === 'community').click();
  assert.ok(document.querySelector('[data-search-group="community"]').classList.contains('active'));
  assert.deepStrictEqual(
    Array.from(document.querySelectorAll('.engine-group.active [data-engine]')).map((b) => b.textContent),
    ['GitHub', 'CSDN', '掘金', '知乎', '微博', '博客园', '百家号']
  );
  assert.strictEqual(document.querySelector('[data-search-input]'), input, '切组不重建搜索框');
  assert.strictEqual(input.value, 'chatgpt', '关键词不丢');
  assert.match(input.placeholder, /GitHub/, 'placeholder 随目标变化');

  // 社区组内选知乎后回车，用它的站内搜索 URL 打开
  let opened = null;
  const origOpen = window.open;
  window.open = (url, target) => { opened = { url, target }; return null; };
  document.querySelector('[data-engine="zhihu"]').dispatchEvent(new window.MouseEvent('click', { bubbles: true }));
  input.dispatchEvent(new window.KeyboardEvent('keydown', { key: 'Enter', bubbles: true }));
  window.open = origOpen;
  assert.ok(opened, '回车触发站外搜索');
  assert.strictEqual(opened.url, 'https://www.zhihu.com/search?type=content&q=chatgpt');
  assert.strictEqual(opened.target, '_blank');

  // 切到「搜索」组：主流引擎都在
  document.querySelector('[data-search-group="search"]').click();
  const labels = Array.from(document.querySelectorAll('.engine-group.active [data-engine]')).map((b) => b.textContent);
  for (const name of ['Bing', '百度', 'Google', 'DuckDuckGo', '360', '搜狗', '神马']) {
    assert.ok(labels.includes(name), '搜索组缺少 ' + name);
  }
  dom.window.close();
});

test('关于我们: 四段式介绍在静态端可切换且与 Streamlit 同构', () => {
  const dom = boot();
  const { document } = dom.window;
  const tabs = [...document.querySelectorAll('[data-tab]')];
  assert.ok(tabs.some((b) => b.getAttribute('data-tab') === '关于我们'), '「关于我们」栏目必须出现在标签栏');
  assert.ok(!tabs.some((b) => b.getAttribute('data-tab') === '公告'), '旧「公告」栏目必须下线');

  tabs.find((b) => b.getAttribute('data-tab') === '关于我们').click();
  assert.strictEqual(document.querySelector('aside.sidebar .side-title').textContent.trim(), '内容导航');
  assert.strictEqual(document.querySelectorAll('[data-ann]').length, 5, '五个章节入口（含关注作者）');
  assert.strictEqual(document.querySelector('.ann-kicker').textContent.trim(), 'ABOUT US');
  assert.match(document.querySelector('.ann-title').textContent, /aitool-remix/);
  assert.strictEqual(document.querySelectorAll('.ann-list .ann-label').length, 4, '首章节 4 条小标题说明');
  assert.ok(document.querySelector('.ann-footer').textContent.trim().length > 0);
  assert.strictEqual(document.querySelector('.page-head'), null, '关于我们不要重复输出页头');

  const submit = [...document.querySelectorAll('[data-ann]')].find(
    (b) => b.getAttribute('data-ann') === 'submit'
  );
  submit.click();
  assert.match(document.querySelector('.ann-title').textContent, /收录/);
  assert.strictEqual(document.querySelectorAll('.ann-list .ann-label').length, 4);

  // #247: 关注作者——CSDN 博客 / 微信公众号二维码推广卡片
  const follow = [...document.querySelectorAll('[data-ann]')].find(
    (b) => b.getAttribute('data-ann') === 'follow'
  );
  assert.ok(follow, '关于我们应有「关注作者」章节');
  assert.strictEqual(follow.querySelector('.side-icon').getAttribute('data-icon'), 'users', '侧栏图标用 users');
  follow.click();
  assert.match(document.querySelector('.ann-title').textContent, /关注作者/);
  assert.strictEqual(document.querySelectorAll('.ann-promo').length, 2, '两张推广卡片');
  const imgs = [...document.querySelectorAll('.ann-promo img')].map((img) => img.getAttribute('src'));
  assert.ok(imgs.some((src) => /promo-csdn\.png$/.test(src)), 'CSDN 博客二维码');
  assert.ok(imgs.some((src) => /promo-wechat\.jpg$/.test(src)), '微信公众号二维码');
  assert.strictEqual(document.querySelector('.ann-list'), null, '无 bullets 时不渲染空列表');

  // #248: CSDN 二维码与链接可直达主页；作者链接行含 CSDN / GitHub 主页
  const csdnLink = document.querySelector('.ann-promo a.ann-promo-qr[href="https://thundergod-lyx.blog.csdn.net/"]');
  assert.ok(csdnLink, 'CSDN 二维码应链到博客主页');
  assert.ok(document.querySelector('.ann-promo-link[href="https://thundergod-lyx.blog.csdn.net/"]'), 'CSDN 卡片应有直达链接');
  const linkHrefs = [...document.querySelectorAll('.ann-links .ann-link-btn')].map((a) => a.getAttribute('href'));
  assert.ok(linkHrefs.includes('https://thundergod-lyx.blog.csdn.net/'), '链接行含 CSDN 博客主页');
  assert.ok(linkHrefs.includes('https://github.com/LUCAS-LYX025/'), '链接行含 GitHub 主页');
  dom.window.close();
});

test('#247: hero 底部不再展示「共收录 N 个资源 · 每周自动巡检链接」', () => {
  const dom = boot();
  const { document } = dom.window;
  assert.strictEqual(document.querySelector('.hero-total'), null, 'hero-total 已下线');
  assert.ok(!/共收录/.test(document.querySelector('.hero').textContent), '首屏不再出现共收录文案');
  assert.ok(!/每周自动巡检链接/.test(document.querySelector('.hero').textContent), '巡检文案已去掉');
  assert.strictEqual(document.querySelector('.promo-b'), null, 'promo 横幅不存在');
  dom.window.close();
});

test('#160/#211: 次级栏目统一 L2 聚焦头，方案中心不重复、关于我们也有头', () => {
  const l2 = ['技术资源库', '方案中心', '关于我们'];
  for (const tab of l2) {
    const dom = boot();
    const { document } = dom.window;
    const btn = [...document.querySelectorAll('[data-tab]')].find((b) => b.getAttribute('data-tab') === tab);
    btn.click();
    assert.strictEqual(document.querySelectorAll('.spotlight').length, 1, `${tab} 只有一个 L2 聚焦头`);
    assert.strictEqual(document.querySelectorAll('.page-cover, .page-head').length, 0, `${tab} 不再用旧页头`);
    assert.ok(document.querySelector('.spotlight .spotlight-title').textContent.length > 0, `${tab} 有标题`);
    assert.strictEqual(document.querySelector('.spotlight').getAttribute('data-spotlight'), tab, `${tab} 头带正确标识`);
    dom.window.close();
  }
});

test('#211: 方案中心聚焦头随视图切换，平替雷达/每日发现/学习路径各有专属标题', () => {
  const views = {
    平替雷达: /平替雷达/,
    每日发现: /每日发现/,
    学习路径: /学习路径/,
  };
  for (const [view, re] of Object.entries(views)) {
    const dom = boot();
    const { document } = dom.window;
    [...document.querySelectorAll('[data-tab]')].find((b) => b.getAttribute('data-tab') === '方案中心').click();
    const btn = [...document.querySelectorAll('[data-workbench-view]')].find((b) => b.getAttribute('data-workbench-view') === view);
    btn.click();
    const head = document.querySelector('.spotlight');
    assert.match(head.querySelector('.spotlight-title').textContent, re, `${view} 头标题匹配`);
    assert.strictEqual(head.getAttribute('data-view'), view, `${view} 头带 data-view`);
    // 视图胶囊是展示态 span（非 button），避免与侧栏同名按钮造成角色歧义
    const chips = head.querySelectorAll('[data-spotlight-view]');
    assert.strictEqual(chips.length, 5, '方案视图胶囊 5 个（我的工作台已独立成 tab）');
    assert.strictEqual([...chips].filter((c) => c.classList.contains('active')).length, 1, '恰好一个视图高亮');
    assert.ok([...chips].every((c) => c.tagName === 'SPAN'), '胶囊不是 button，不与侧栏按钮争 role');
    dom.window.close();
  }
});

test('#160/#232: 聚焦头快捷分类胶囊只筛选、不滚动定位', async () => {
  const dom = boot();
  const { document, window } = dom.window;
  const qaBtn = [...document.querySelectorAll('[data-tab]')].find((b) => b.getAttribute('data-tab') === '技术资源库');
  qaBtn.click();
  const chips = document.querySelectorAll('.spotlight-chips .spot-chip');
  assert.ok(chips.length > 0, '软件测试聚焦头有快捷分类');

  // #232: 顶部胶囊点击不得触发 scrollToResults；侧栏/内容区分类仍保留定位。
  const scrollTargets = [];
  window.Element.prototype.scrollIntoView = function () {
    scrollTargets.push(this.getAttribute && this.getAttribute('data-results-anchor') !== null ? 'results' : this.getAttribute('data-section'));
  };
  const before = document.querySelector('[data-meta]').textContent;
  chips[0].dispatchEvent(new window.MouseEvent('click', { bubbles: true }));
  const active = [...document.querySelectorAll('.spotlight-chips .spot-chip')].filter((c) => c.classList.contains('active'));
  assert.strictEqual(active.length, 1, '点击后恰好一个胶囊选中');
  assert.strictEqual(active[0].getAttribute('aria-pressed'), 'true', '选中态带 aria-pressed');
  const after = document.querySelector('[data-meta]').textContent;
  assert.notStrictEqual(before, after, '快捷分类改变结果计数');
  assert.deepStrictEqual(scrollTargets, [], '顶部胶囊只筛选，不定位到结果区');
  dom.window.close();
});

test('#163: 子项查询只重建当前板块，hero 与其他板块节点引用保持不变', () => {
  const dom = boot();
  const { document, window } = dom.window;
  const homeBtn = [...document.querySelectorAll('[data-tab]')].find((b) => b.getAttribute('data-tab') === 'AI资源库');
  homeBtn.click();

  const hero = document.querySelector('.hero');
  hero.setAttribute('data-probe', 'HERO');
  const allSections = [...document.querySelectorAll('.tool-section--cat')];
  allSections.forEach((s, i) => s.setAttribute('data-probe', 'SEC' + i));

  const target = allSections.find((s) => s.querySelector('[data-chip-cat]:not(.active)'));
  const key = target.getAttribute('data-section');
  const chip = target.querySelector('[data-chip-cat]:not(.active)');
  const label = chip.textContent.trim();
  chip.dispatchEvent(new window.MouseEvent('click', { bubbles: true }));

  // hero 与所有板块的探针都还在 —— 没有整页重建
  assert.strictEqual(document.querySelector('.hero').getAttribute('data-probe'), 'HERO');
  const after = [...document.querySelectorAll('.tool-section--cat')];
  assert.strictEqual(after.length, allSections.length);
  assert.deepStrictEqual(after.map((s) => s.getAttribute('data-probe')), allSections.map((s) => s.getAttribute('data-probe')));
  // 目标板块内容确实变了
  const t = after.find((s) => s.getAttribute('data-section') === key);
  assert.strictEqual(t.querySelector('.section-chip.active').textContent.trim(), label);
  assert.ok(Number.parseInt(t.querySelector('.section-count').textContent, 10) < 120);
  dom.window.close();
});

test('#166: 板块顺序跟随左侧目录 categories，而非数量倒序', () => {
  const dom = boot();
  const { document, window } = dom.window;
  const homeBtn = [...document.querySelectorAll('[data-tab]')].find((b) => b.getAttribute('data-tab') === 'AI资源库');
  homeBtn.click();

  const expected = (window.APP_DATA && window.APP_DATA.aiCategories) || [];
  assert.ok(expected.length > 0, '目录 aiCategories 必须存在');
  const rendered = [...document.querySelectorAll('[data-results] .tool-section--cat')]
    .map((s) => s.getAttribute('data-section').replace(/^cat:/, ''))
    .filter((c) => expected.indexOf(c) !== -1);
  // 渲染出的板块顺序必须等于目录顺序（逐项对齐，不允许数量倒序打乱）
  const expectedRendered = Array.from(expected).filter((c) => rendered.indexOf(c) !== -1);
  assert.deepStrictEqual(rendered, expectedRendered,
    '板块顺序必须与左侧目录一致');
  dom.window.close();
});

test('#163/#226: 侧栏子项点击就地筛选当前板块并自动定位', () => {
  const dom = boot();
  const { document, window } = dom.window;
  const homeBtn = [...document.querySelectorAll('[data-tab]')].find((b) => b.getAttribute('data-tab') === 'AI资源库');
  homeBtn.click();

  const scrollTargets = [];
  window.Element.prototype.scrollIntoView = function () {
    scrollTargets.push(this.getAttribute && this.getAttribute('data-section'));
  };

  const hero = document.querySelector('.hero');
  hero.setAttribute('data-probe', 'HERO');
  const sub = document.querySelector('[data-sub-cat][data-sub-label]:not(.active)');
  assert.ok(sub, '存在可点的侧栏子项');
  const cat = sub.getAttribute('data-sub-cat');
  const allSub = document.querySelector(`[data-sub-cat="${cat}"][data-sub-label=""] .side-sub-label`);
  assert.ok(allSub, '存在该分类的全量子项');
  assert.strictEqual(allSub.textContent, `常用${cat}`, '全量子项不得重复拼「工具」');
  sub.dispatchEvent(new window.MouseEvent('click', { bubbles: true }));

  assert.strictEqual(document.querySelector('.hero').getAttribute('data-probe'), 'HERO', 'hero 未被重建');
  const t = [...document.querySelectorAll('.tool-section--cat')].find((s) => s.getAttribute('data-section') === 'cat:' + cat);
  assert.ok(t, '目标板块仍存在');
  // #226: 用户改回要求「侧栏点击自动定位」——筛选后必须滚到对应板块。
  assert.deepStrictEqual(scrollTargets, ['cat:' + cat], '侧栏子项点击应定位到目标板块');
  dom.window.close();
});

test('#169: 首屏默认落在 AI工具门面，tab 顺序保持快报在前', () => {
  const dom = boot();
  const { document } = dom.window;
  const active = document.querySelector('[data-tab].active');
  assert.strictEqual(active.getAttribute('data-tab'), 'AI资源库');
  const tabs = [...document.querySelectorAll('[data-tab]')].map((b) => b.getAttribute('data-tab'));
  assert.ok(tabs[0].indexOf('快报') !== -1, '顶栏仍把快报排第一（与 Streamlit 一致）');
  assert.ok(tabs.includes('AI资源库'), 'AI资源库 仍在顶栏');
  assert.ok(document.querySelector('.hero'), 'AI工具 首屏必须有 hero / 搜索分组');
  dom.window.close();
});

test('#168: 软件测试「全部」按左侧目录全量分组，顺序一一对应', () => {
  const dom = boot();
  const { document } = dom.window;
  const tab = [...document.querySelectorAll('[data-tab]')].find((b) => b.getAttribute('data-tab') === '技术资源库');
  assert.ok(tab);
  tab.click();
  const sections = [...document.querySelectorAll('[data-section^="cat:"]')].map((s) =>
    s.getAttribute('data-section').slice(4)
  );
  const side = [...document.querySelectorAll('[data-side-list] [data-category]')]
    .map((b) => b.getAttribute('data-category'))
    .filter((c) => c !== '全部');
  assert.strictEqual(sections.length, 9, '#222/#224: 九大分类各渲染一个板块');
  assert.deepStrictEqual(sections, side, '右侧板块顺序必须与左侧目录一致');
  assert.ok(!document.querySelector('.toolset-intro'), '介绍卡已并入开源探索，不应再出现');
  dom.window.close();
});

test('#170: 对比改成选项切换 + chip 勾选，最多 3 个且两类不串选', () => {
  const dom = boot();
  const { document } = dom.window;
  const tab = [...document.querySelectorAll('[data-tab]')].find((b) => b.getAttribute('data-tab') === '技术资源库');
  tab.click();
  assert.ok(document.querySelector('[data-compare-panel]'), '软件测试要有对比面板');

  const kinds = [...document.querySelectorAll('[data-compare-kind]')].map((b) => b.textContent.trim());
  assert.deepStrictEqual(kinds, ['测试工具对比', '学习资源对比']);
  const chips = () => [...document.querySelectorAll('[data-compare-option]')];
  assert.ok(chips().length >= 5, '工具选项要能直接点选，而不是藏在下拉里');

  for (let i = 0; i < 4; i += 1) chips()[i].click();
  assert.strictEqual(document.querySelector('[data-compare-count]').textContent, '已选 3/3', '最多 3 个');
  assert.ok(document.querySelector('.compare-table'), '选满 2 个后出现对比表');

  document.querySelector('[data-compare-kind="learning"]').click();
  assert.strictEqual(
    document.querySelector('[data-compare-kind="learning"]').getAttribute('aria-pressed'),
    'true',
    '选项切换到学习资源'
  );
  assert.strictEqual(document.querySelector('[data-compare-count]').textContent, '已选 0/3', '两类选中项互不串');
  chips()[0].click();
  chips()[1].click();
  assert.ok(
    [...document.querySelectorAll('.compare-table th')].some((th) => th.textContent.includes('内容形式')),
    '学习资源走内容形式维度，不再问 API'
  );
  dom.window.close();
});


test('#181: MCP 收在 AI资源库，点分类就地筛选', () => {
  const dom = boot();
  const { document } = dom.window;
  const data = dom.window.APP_DATA;
  const tabLabels = [...document.querySelectorAll('[data-tab]')].map((b) => b.getAttribute('data-tab'));
  assert.ok(!tabLabels.includes('MCP'), '顶栏不该再有 MCP 入口');
  assert.ok(tabLabels.includes('AI资源库'), '顶栏要有 AI资源库 栏目');

  document.querySelector('[data-tab="AI资源库"]').click();
  const btn = [...document.querySelectorAll('[data-side-list] [data-category]')].find(
    (b) => b.getAttribute('data-category') === 'MCP'
  );
  assert.ok(btn, 'AI资源库 侧栏要有 MCP 分类');
  const mcpCount = data.aiResources.filter((i) => i.category === 'MCP').length;
  assert.ok(btn.textContent.includes(`(${mcpCount})`), `MCP 计数等于 ${mcpCount} 条`);

  btn.click();
  const active = document.querySelector('[data-side-list] [data-category="MCP"]').closest('.side-item');
  assert.ok(active && active.className.includes('active'), 'MCP 侧栏项进入选中态');

  const names = data.aiResources.filter((i) => i.category === 'MCP').map((i) => i.name);
  const section = document.querySelector('[data-section="cat:MCP"]');
  assert.ok(section, 'MCP 板块要渲染');
  const cards = [...section.querySelectorAll('.mini-card')];
  assert.ok(cards.length > 0, 'MCP 分类下要有卡片');
  assert.ok(
    cards.every((c) => names.some((n) => c.textContent.includes(n))),
    '筛出来的卡片都来自 MCP 分类'
  );
  dom.window.close();
});

test('#196: 快捷入口名实相符，Prompt / OpenClaw 收在 AI资源库', () => {
  const dom = boot();
  const { document } = dom.window;
  const data = dom.window.APP_DATA;
  const tiles = [...document.querySelectorAll('.feature-tile')];
  const names = tiles.map((t) => t.textContent);
  for (const name of ['前线快报', '方案中心', '技术资源库', '开源项目探索']) {
    assert.ok(names.some((n) => n.includes(name)), `${name} 入口要与顶栏 tab 名一致`);
  }
  assert.ok(!names.some((n) => n.includes('热门工具')), '旧的「热门工具」入口名不应再出现');
  assert.ok(!names.some((n) => n.includes('场景配方')), '旧的「场景配方」入口名不应再出现');
  assert.ok(!names.some((n) => n.includes('每日快讯')), '旧的「每日快讯」入口名不应再出现');
  assert.ok(!names.some((n) => n.includes('提示词库')), '旧的「提示词库」入口名不应再出现');
  const techTile = tiles.find((t) => t.textContent.includes('技术资源库'));
  assert.strictEqual(techTile.getAttribute('data-feature-tab'), '技术资源库', '入口落到技术资源库栏目');
  assert.strictEqual(techTile.getAttribute('data-feature-category'), null, '入口不再带旧分类深链');
  const ossTile = tiles.find((t) => t.textContent.includes('开源项目探索'));
  assert.strictEqual(ossTile.getAttribute('data-feature-tab'), '开源项目探索', '入口落到开源项目探索栏目');
  const wbTile = tiles.find((t) => t.textContent.includes('方案中心'));
  assert.strictEqual(wbTile.getAttribute('data-feature-tab'), '方案中心', '第二格入口落到方案中心');
  assert.ok(!names.some((n) => n.trim().includes('AI资源库')), '快捷入口不再叫 AI资源库');

  // AI提示指令 / OpenClaw 仍收在 AI资源库：切到该栏目后侧栏可见、计数正确。
  const aiTab = [...document.querySelectorAll('[data-tab]')].find((b) => b.getAttribute('data-tab') === 'AI资源库');
  aiTab.click();
  const cats = [...document.querySelectorAll('[data-side-list] [data-category]')].map((b) =>
    b.getAttribute('data-category')
  );
  assert.ok(cats.includes('AI提示指令'), '侧栏要有 AI提示指令 分类');
  assert.ok(cats.includes('OpenClaw'), '侧栏要有 OpenClaw 分类');
  const promptBtn = [...document.querySelectorAll('[data-side-list] [data-category]')].find(
    (b) => b.getAttribute('data-category') === 'AI提示指令'
  );
  const promptCount = data.aiResources.filter((i) => i.category === 'AI提示指令').length;
  assert.ok(promptBtn.textContent.includes(`(${promptCount})`), `AI提示指令 计数等于 ${promptCount} 条`);
  const clawBtn = [...document.querySelectorAll('[data-side-list] [data-category]')].find(
    (b) => b.getAttribute('data-category') === 'OpenClaw'
  );
  assert.ok(clawBtn.textContent.includes('(23)'), 'OpenClaw 计数等于 23 条');
  dom.window.close();
});

// #200 平替雷达：方案中心第 4 个视图
function openAlternativesView() {
  const dom = boot();
  const { document, window } = dom.window;
  const tab = [...document.querySelectorAll('[data-tab]')].find((b) => b.textContent === '方案中心');
  assert.ok(tab, '方案中心 tab should exist');
  tab.dispatchEvent(new window.MouseEvent('click', { bubbles: true }));
  const view = document.querySelector('[data-workbench-view="平替雷达"]');
  assert.ok(view, '平替雷达 view button should exist');
  view.dispatchEvent(new window.MouseEvent('click', { bubbles: true }));
  return dom;
}

test('#200: 平替雷达视图渲染卡片、分类与收藏按钮', () => {
  const dom = openAlternativesView();
  const { document } = dom.window;
  assert.ok(document.querySelector('[data-alt-keyword]'), 'keyword input should render');
  assert.ok(document.querySelector('.alt-card'), 'at least one alternative card should render');
  assert.ok(document.querySelector('[data-alt-category]'), 'category chips should render');
  assert.ok(document.querySelector('[data-add-alt]'), 'favorite button should render');
  const altChip = document.querySelector('.alt-chip');
  assert.ok(altChip && altChip.textContent.trim(), 'substitute chips should have names');
  dom.window.close();
});

test('#200: 平替雷达目标与替代品都是可跳转链接', () => {
  const dom = openAlternativesView();
  const { document } = dom.window;
  const target = document.querySelector('.alt-target');
  assert.ok(target, 'target should render');
  assert.strictEqual(target.tagName, 'A', 'target with a known URL should be a link');
  assert.strictEqual(target.getAttribute('target'), '_blank', 'external link opens new tab');
  const chips = [...document.querySelectorAll('.alt-chip')];
  assert.ok(chips.length > 0);
  assert.ok(chips.every((c) => !c.getAttribute('href') || /^https?:/.test(c.getAttribute('href'))),
    'substitute links must be safe http(s)');
  dom.window.close();
});

test('#200: 平替雷达关键词过滤命中目标或替代品', async () => {
  const dom = openAlternativesView();
  const { document, window } = dom.window;
  const input = document.querySelector('[data-alt-keyword]');
  input.value = 'ChatGPT';
  input.dispatchEvent(new window.Event('input', { bubbles: true }));
  await sleep(250);
  const cards = [...document.querySelectorAll('.alt-card')];
  assert.strictEqual(cards.length, 1, 'only the ChatGPT group should remain');
  assert.ok(cards[0].textContent.includes('ChatGPT'));
  dom.window.close();
});

test('#200: 平替雷达关键词可命中替代品名（DeepSeek）', async () => {
  const dom = openAlternativesView();
  const { document, window } = dom.window;
  const input = document.querySelector('[data-alt-keyword]');
  input.value = 'DeepSeek';
  input.dispatchEvent(new window.Event('input', { bubbles: true }));
  await sleep(250);
  const cards = [...document.querySelectorAll('.alt-card')];
  assert.ok(cards.length >= 1, 'substitute keyword should match its group');
  assert.ok(cards.some((c) => c.textContent.includes('ChatGPT')));
  dom.window.close();
});

test('#200: 平替雷达场景分类过滤', () => {
  const dom = openAlternativesView();
  const { document, window } = dom.window;
  const chip = [...document.querySelectorAll('[data-alt-category]')].find((b) => b.getAttribute('data-alt-category') === 'AI图像');
  assert.ok(chip, 'AI图像 category chip should exist');
  chip.dispatchEvent(new window.MouseEvent('click', { bubbles: true }));
  const cards = [...document.querySelectorAll('.alt-card')];
  assert.strictEqual(cards.length, 1, 'only the AI图像 group should remain');
  assert.ok(cards[0].textContent.includes('Midjourney'));
  dom.window.close();
});

// #201 对比表导出：按钮存在 + 导出 Markdown 内容正确
test('#201: 选满对比项后出现导出按钮，点击导出 GFM 表格', async () => {
  const dom = boot();
  const { document, window } = dom.window;
  const tab = [...document.querySelectorAll('[data-tab]')].find((b) => b.textContent === '技术资源库');
  assert.ok(tab, '技术资源库 tab should exist');
  tab.dispatchEvent(new window.MouseEvent('click', { bubbles: true }));

  // AI资源库也有对比面板，优先用技术资源库已有的 stable fixture
  let panel = document.querySelector('[data-compare-panel]');
  assert.ok(panel, 'compare panel should exist');
  const chips = () => [...document.querySelectorAll('[data-compare-option]')];
  assert.ok(chips().length >= 2, 'need at least 2 compare options');
  chips()[0].dispatchEvent(new window.MouseEvent('click', { bubbles: true }));
  chips()[1].dispatchEvent(new window.MouseEvent('click', { bubbles: true }));

  const exportBtn = document.querySelector('[data-compare-export]');
  assert.ok(exportBtn, 'export button appears when 2 items selected');

  // 拦截 createObjectURL 捕获导出的 Blob
  let captured = null;
  const origCreate = window.URL.createObjectURL;
  const origRevoke = window.URL.revokeObjectURL;
  window.URL.createObjectURL = (blob) => { captured = blob; return 'blob:mock'; };
  window.URL.revokeObjectURL = () => {};
  exportBtn.dispatchEvent(new window.MouseEvent('click', { bubbles: true }));
  window.URL.createObjectURL = origCreate;
  window.URL.revokeObjectURL = origRevoke;

  assert.ok(captured, 'a Blob should be handed to downloadText');
  const text = await captured.text();
  assert.ok(text.startsWith('# '), 'export starts with a Markdown title');
  assert.ok(text.includes('| 对比维度 |'), 'export contains a GFM table header');
  assert.ok(text.includes('数据来源'), 'export includes a source footnote');
  assert.ok(text.endsWith('\n'), 'export ends with newline');
  dom.window.close();
});

test('#201: 少于 2 项时不显示导出按钮', () => {
  const dom = boot();
  const { document, window } = dom.window;
  const tab = [...document.querySelectorAll('[data-tab]')].find((b) => b.textContent === '技术资源库');
  tab.dispatchEvent(new window.MouseEvent('click', { bubbles: true }));
  assert.ok(document.querySelector('[data-compare-panel]'));
  assert.strictEqual(document.querySelector('[data-compare-export]'), null,
    'no export button before enough items selected');
  dom.window.close();
});

test('#230/#247: hero 不展示最近核验日期与巡检文案', async () => {
  const dom = boot();
  const { document } = dom.window;
  assert.strictEqual(document.querySelector('.hero-total'), null, '#247: hero-total 已移除');
  const heroText = document.querySelector('.hero').textContent;
  assert.doesNotMatch(heroText, /最近核验|链接核验于|每周自动巡检链接/);
  dom.window.close();
});

// #202 场景配方：角色筛选 + 验收清单进度持久化
function openRecipeView() {
  const dom = boot();
  const { document, window } = dom.window;
  const tab = [...document.querySelectorAll('[data-tab]')].find((b) => b.textContent === '方案中心');
  tab.dispatchEvent(new window.MouseEvent('click', { bubbles: true }));
  // 确保落在场景配方视图（默认即场景配方，但显式点击以稳定测试）
  const recipeView = document.querySelector('[data-workbench-view="场景配方"]');
  if (recipeView) recipeView.dispatchEvent(new window.MouseEvent('click', { bubbles: true }));
  return dom;
}

test('#202: 场景配方渲染适用角色筛选 chips 与可勾选验收清单', () => {
  const dom = openRecipeView();
  const { document } = dom.window;
  assert.ok(document.querySelector('[data-recipe-role]'), 'role chips should render');
  const roleChips = [...document.querySelectorAll('[data-recipe-role]')];
  assert.ok(roleChips.some((c) => c.getAttribute('data-recipe-role') === '测试工程师'));
  assert.ok(document.querySelector('[data-recipe-step]'), 'checklist checkbox should render');
  assert.ok(document.querySelector('.recipe-progress'), 'progress bar should render');
  dom.window.close();
});

test('#202: 点角色 chip 过滤配方并显示筛选态', () => {
  const dom = openRecipeView();
  const { document, window } = dom.window;
  const chip = [...document.querySelectorAll('[data-recipe-role]')].find((c) => c.getAttribute('data-recipe-role') === '产品经理');
  assert.ok(chip);
  chip.dispatchEvent(new window.MouseEvent('click', { bubbles: true }));
  const banner = document.querySelector('.filter-banner');
  assert.ok(banner, 'filter banner should appear');
  assert.ok(banner.textContent.includes('角色：产品经理'));
  const cards = [...document.querySelectorAll('.recipe-card')];
  assert.ok(cards.length > 0);
  assert.ok(cards.every((c) => c.textContent.includes('产品经理')), 'only matching role recipes remain');
  dom.window.close();
});

test('#202: 勾选验收清单写入 localStorage 并更新进度', () => {
  const dom = openRecipeView();
  const { document, window } = dom.window;
  const step = document.querySelector('[data-recipe-step]');
  assert.ok(step);
  assert.strictEqual(step.checked, false);
  step.checked = true;
  step.dispatchEvent(new window.Event('change', { bubbles: true }));
  const raw = window.localStorage.getItem('aitool-remix-recipe-progress-v1');
  assert.ok(raw, 'progress should persist to localStorage');
  const parsed = JSON.parse(raw);
  const rid = step.getAttribute('data-recipe-step');
  assert.strictEqual(parsed[rid][step.getAttribute('data-step-index')], true);
  dom.window.close();
});

test('#202: 清除筛选恢复全部配方', () => {
  const dom = openRecipeView();
  const { document, window } = dom.window;
  const chip = [...document.querySelectorAll('[data-recipe-role]')].find((c) => c.getAttribute('data-recipe-role') === '数据分析师');
  chip.dispatchEvent(new window.MouseEvent('click', { bubbles: true }));
  assert.ok(document.querySelector('.filter-banner'));
  const clear = document.querySelector('[data-recipe-filter-clear]');
  assert.ok(clear);
  clear.dispatchEvent(new window.MouseEvent('click', { bubbles: true }));
  assert.strictEqual(document.querySelector('.filter-banner'), null, 'banner gone after clear');
  dom.window.close();
});

// #203 每日发现 + 学习路径：方案中心第 5/6 个视图
function openWorkbenchView(label) {
  const dom = boot();
  const { document, window } = dom.window;
  // #237: 我的工作台已升级为顶栏独立 tab，不再走方案中心的视图按钮。
  if (label === '我的工作台') {
    const tab = [...document.querySelectorAll('[data-tab]')].find((b) => b.textContent === '我的工作台');
    assert.ok(tab, '我的工作台 独立 tab 应存在');
    tab.dispatchEvent(new window.MouseEvent('click', { bubbles: true }));
    return dom;
  }
  const tab = [...document.querySelectorAll('[data-tab]')].find((b) => b.textContent === '方案中心');
  tab.dispatchEvent(new window.MouseEvent('click', { bubbles: true }));
  const view = document.querySelector(`[data-workbench-view="${label}"]`);
  assert.ok(view, `${label} view button should exist`);
  view.dispatchEvent(new window.MouseEvent('click', { bubbles: true }));
  return dom;
}

test('#203: 方案中心注册每日发现与学习路径两个视图', () => {
  const dom = boot();
  const { document } = dom.window;
  const tab = [...document.querySelectorAll('[data-tab]')].find((b) => b.textContent === '方案中心');
  tab.dispatchEvent(new dom.window.MouseEvent('click', { bubbles: true }));
  assert.ok(document.querySelector('[data-workbench-view="每日发现"]'));
  assert.ok(document.querySelector('[data-workbench-view="学习路径"]'));
  dom.window.close();
});

test('#203: 每日发现渲染 3 张确定性卡片与收藏按钮', () => {
  const dom = openWorkbenchView('每日发现');
  const { document } = dom.window;
  assert.ok(document.querySelector('.discover-card'), 'discover card renders');
  assert.ok(document.querySelector('[data-add-discover]'), 'favorite button renders');
  const heading = [...document.querySelectorAll('h2')].find((h) => h.textContent.includes('每日发现'));
  assert.ok(heading, 'heading renders');
  // 确定性：同一天重开得到相同卡片名
  const names1 = [...document.querySelectorAll('.discover-card h3')].map((h) => h.textContent);
  dom.window.close();
  const dom2 = openWorkbenchView('每日发现');
  const names2 = [...dom2.window.document.querySelectorAll('.discover-card h3')].map((h) => h.textContent);
  assert.deepStrictEqual(names1, names2, 'same-day picks should be stable');
  dom2.window.close();
});

test('#203: 学习路径渲染路线、步骤节点与收藏按钮', () => {
  const dom = openWorkbenchView('学习路径');
  const { document } = dom.window;
  assert.ok(document.querySelector('.path-card'), 'path card renders');
  assert.ok(document.querySelector('.path-steps li'), 'path step renders');
  assert.ok(document.querySelector('[data-add-path]'), 'path favorite button renders');
  const stepLinks = [...document.querySelectorAll('.path-steps a')];
  assert.ok(stepLinks.length > 0, 'at least one node links to a real item');
  assert.ok(stepLinks.every((a) => /^https?:/.test(a.getAttribute('href'))), 'step links are safe http(s)');
  dom.window.close();
});

// #204 决策方案命名与对比回放
test('#204: 命名方案保存后可并列回放对比', async () => {
  const dom = boot();
  const { document, window } = dom.window;
  window.alert = () => {};
  const tab = [...document.querySelectorAll('[data-tab]')].find((b) => b.textContent === '方案中心');
  tab.dispatchEvent(new window.MouseEvent('click', { bubbles: true }));
  const wbView = document.querySelector('[data-workbench-view="选型决策器"]');
  wbView.dispatchEvent(new window.MouseEvent('click', { bubbles: true }));

  // 命名输入框存在
  const nameInput = document.querySelector('[data-decision-plan-name]');
  assert.ok(nameInput, 'plan name input should render');

  // 保存第一份（命名 A）
  document.querySelector('[data-decision-task]').value = '接口自动化测试';
  nameInput.value = '优先开源';
  nameInput.dispatchEvent(new window.Event('input', { bubbles: true }));
  document.querySelector('[data-save-decision]').dispatchEvent(new window.MouseEvent('click', { bubbles: true }));

  // 保存第二份（命名 B，改权重）
  const nameInput2 = document.querySelector('[data-decision-plan-name]');
  nameInput2.value = '优先免费';
  nameInput2.dispatchEvent(new window.Event('input', { bubbles: true }));
  document.querySelector('[data-save-decision]').dispatchEvent(new window.MouseEvent('click', { bubbles: true }));

  // 出现回放表，含两份方案名
  const replay = document.querySelector('.replay-table');
  assert.ok(replay, 'replay comparison table renders with 2 saved plans');
  assert.ok(replay.textContent.includes('优先开源'), 'first plan name in replay');
  assert.ok(replay.textContent.includes('优先免费'), 'second plan name in replay');
  assert.ok(replay.textContent.includes('首选方案'), 'replay has top-pick row');
  dom.window.close();
});

test('#204: 少于两份方案时不显示回放表', () => {
  const dom = boot();
  const { document, window } = dom.window;
  window.alert = () => {};
  const tab = [...document.querySelectorAll('[data-tab]')].find((b) => b.textContent === '方案中心');
  tab.dispatchEvent(new window.MouseEvent('click', { bubbles: true }));
  const wbView = document.querySelector('[data-workbench-view="选型决策器"]');
  wbView.dispatchEvent(new window.MouseEvent('click', { bubbles: true }));
  assert.strictEqual(document.querySelector('.replay-table'), null, 'no replay table before 2 plans saved');
  dom.window.close();
});

// #205 全局筛选态提示与引导式空状态
test('#205: 输入搜索词后显示常驻筛选态，清除后消失', async () => {
  const dom = boot();
  const { document, window } = dom.window;
  const input = document.querySelector('[data-search-input]');
  input.value = 'ChatGPT';
  input.dispatchEvent(new window.Event('input', { bubbles: true }));
  await sleep(250);
  const banner = document.querySelector('.filter-banner[data-global-filter-clear], .filter-banner:has([data-global-filter-clear])');
  const globalBanner = [...document.querySelectorAll('.filter-banner')].find((b) => b.querySelector('[data-global-filter-clear]'));
  assert.ok(globalBanner, 'global filter banner should appear');
  assert.ok(globalBanner.textContent.includes('关键词：ChatGPT'));
  const clear = globalBanner.querySelector('[data-global-filter-clear]');
  clear.dispatchEvent(new window.MouseEvent('click', { bubbles: true }));
  const after = [...document.querySelectorAll('.filter-banner')].find((b) => b.querySelector('[data-global-filter-clear]'));
  assert.strictEqual(after, undefined, 'banner gone after clear');
  dom.window.close();
});

test('#205: 空结果时给出引导式提示', async () => {
  const dom = boot();
  const { document, window } = dom.window;
  const input = document.querySelector('[data-search-input]');
  input.value = 'zzzzz不存在的关键词xyzzy';
  input.dispatchEvent(new window.Event('input', { bubbles: true }));
  await sleep(250);
  const empty = document.querySelector('.empty');
  assert.ok(empty, 'empty state renders');
  assert.ok(empty.textContent.includes('换个同义词') || empty.textContent.includes('更短'), 'empty state gives actionable hint');
  const clear = empty.querySelector('[data-clear-empty]');
  assert.ok(clear, 'empty state offers one-click reset');
  dom.window.close();
});

// #206 价格/许可徽标（归一化的短标签，未收录不占位）
test('#206: 工具卡片只渲染简洁有标志的价格/许可徽标', () => {
  const dom = boot();
  const { document, window } = dom.window;
  // 技术资源库走标准 renderCard 网格（首页首屏是 curated 板块，结构不同）
  const tab = [...document.querySelectorAll('[data-tab]')].find((b) => b.textContent === '技术资源库');
  tab.dispatchEvent(new window.MouseEvent('click', { bubbles: true }));
  const badges = [...document.querySelectorAll('.card-badges .pl-badge, .mini-badges .pl-badge')];
  assert.ok(badges.length > 0, 'price/license badges render on cards');
  const allowed = new Set(['免费', '免费增值', '付费', '按量付费', '开源', '部分开源', '闭源']);
  assert.ok(badges.every((b) => allowed.has(b.textContent)), 'only short canonical labels');
  assert.ok(!badges.some((b) => /价格未收录|免费\+付费|免费\/开源|价格\/许可待核实/.test(b.textContent)),
    'no verbose or duplicate labels');
  assert.ok(document.querySelectorAll('.card-badges:empty, .mini-badges:empty').length === 0,
    'no empty badge container left behind');
  assert.ok(badges.every((b) => b.getAttribute('title') && b.getAttribute('title').includes('仅供参考')),
    'badges are marked as reference-only');
  assert.ok(badges.every((b) => b.getAttribute('title').includes('请以官网为准')),
    'badges point users to the official site');
  assert.ok(!document.querySelector('.mini-update'), 'no redundant per-card update link');
  dom.window.close();
});

// ---------------- 方案B：静态优先 / P2 ----------------
test('#P2 前线快报快捷入口：#240 后改成站内跳转，不再外链 Streamlit', () => {
  const dom = boot();
  const { document, window } = dom.window;
  const newsUrl = (window.APP_DATA.siteMeta && window.APP_DATA.siteMeta.newsPageUrl) || '';
  assert.ok(newsUrl, 'siteMeta.newsPageUrl 保留为载荷缺失时的兜底，单一真相源');
  const tile = [...document.querySelectorAll('.feature-tile')]
    .find((el) => el.textContent.includes('前线快报'));
  assert.ok(tile, '前线快报 tile should render');
  assert.strictEqual(tile.tagName, 'BUTTON', '快报已落地成静态 tab，入口改为站内按钮');
  assert.ok(String(tile.getAttribute('data-feature-tab') || '').indexOf('快报') !== -1, '入口指向快报 tab');
  assert.ok(tile.querySelector('.feature-live'), '「快照」角标提示这是快报数据');
  // 四个入口现在都是站内按钮
  const buttons = [...document.querySelectorAll('.feature-tile')]
    .filter((el) => el.tagName === 'BUTTON');
  assert.strictEqual(buttons.length, 4, 'all four tiles are in-page buttons');
  dom.window.close();
});

test('#P2 静态站 ?tab= 深链落到指定栏目', () => {
  const dom = boot('http://localhost:8080/index.html?tab=%E6%8A%80%E6%9C%AF%E8%B5%84%E6%BA%90%E5%BA%93');
  const { document } = dom.window;
  const active = document.querySelector('[data-tab].active');
  assert.ok(active, 'an active tab should exist');
  assert.strictEqual(active.getAttribute('data-tab'), '技术资源库', 'deep link should activate 技术资源库');
  dom.window.close();
});

test('#P2 静态站默认仍落在 AI资源库（无深链）', () => {
  const dom = boot();
  const active = dom.window.document.querySelector('[data-tab].active');
  assert.strictEqual(active.getAttribute('data-tab'), 'AI资源库', 'default tab stays AI资源库');
  dom.window.close();
});

test('#OSS-SIDEBAR: 开源分类在左侧栏，主区不再有横排胶囊', () => {
  const dom = boot('http://localhost:8080/index.html?tab=开源项目探索');
  const { document, window } = dom.window;
  const aside = document.querySelector('aside.sidebar');
  assert.ok(aside, 'OSS tab should render the category sidebar');
  assert.match(document.querySelector('.side-title').textContent, /开源分类/);
  const cats = [...document.querySelectorAll('aside.sidebar [data-oss-cat]')];
  assert.ok(cats.length >= 14, 'all OSS categories should live in the sidebar');
  assert.ok(cats.some((b) => b.getAttribute('data-oss-cat') === '全部'), '全部 category present');
  assert.strictEqual(document.querySelector('.oss-chips'), null, 'no inline category chips in main panel');
  // 侧栏分类仍可切换：点到某分类后主区卡片按该分类过滤、侧栏激活态同步。
  const hw = cats.find((b) => b.getAttribute('data-oss-cat') === '硬件 / 创意 DIY');
  assert.ok(hw, 'hardware category present in sidebar');
  hw.dispatchEvent(new window.MouseEvent('click', { bubbles: true }));
  const sideNow = [...document.querySelectorAll('aside.sidebar [data-oss-cat]')];
  const hwNow = sideNow.find((b) => b.getAttribute('data-oss-cat') === '硬件 / 创意 DIY');
  assert.strictEqual(hwNow.getAttribute('aria-pressed'), 'true', 'clicked category becomes active in sidebar');
  assert.ok(document.querySelectorAll('.oss-card').length > 0, 'cards still render after category switch');
  dom.window.close();
});

test('#OSS: 开源项目探索搜索框过滤、计数与分类叠加', async () => {
  const dom = boot('http://localhost:8080/index.html?tab=开源项目探索');
  const { document, window } = dom.window;
  const input = document.querySelector('[data-oss-search]');
  assert.ok(input, 'OSS tab should render a search box');
  const count = () => document.querySelector('[data-oss-count]').textContent;
  assert.match(count(), /307 \/ 307/, 'baseline should show 307 projects (12 CSDN projects across three batches)');

  input.value = 'qa-toolkit';
  input.dispatchEvent(new window.Event('input', { bubbles: true }));
  await sleep(250);
  assert.match(count(), /1 \/ 307/, 'URL keyword should match QA Toolkit');
  assert.strictEqual(document.querySelectorAll('.oss-card').length, 1);
  assert.ok(document.querySelector('[data-oss-search]'), 'search input survives re-render');

  // 切到不匹配的分类后，搜索与分类叠加，结果为空。
  const chip = [...document.querySelectorAll('[data-oss-cat]')]
    .find((b) => b.getAttribute('data-oss-cat') === '硬件 / 创意 DIY');
  chip.dispatchEvent(new window.MouseEvent('click', { bubbles: true }));
  await sleep(50);
  assert.match(count(), /0 \/ 307/, 'category + keyword should intersect');

  dom.window.close();
});

test('#OSS: OpenSpec 与 Superpowers 拆成两张独立卡片', () => {
  const dom = boot('http://localhost:8080/index.html?tab=开源项目探索');
  const { document, window } = dom.window;
  const input = document.querySelector('[data-oss-search]');
  input.value = 'OpenSpec';
  input.dispatchEvent(new window.Event('input', { bubbles: true }));
  return sleep(250).then(() => {
    const cards = [...document.querySelectorAll('.oss-card')];
    const openSpecCard = cards.find((c) => [...c.querySelectorAll('.oss-btn')]
      .some((b) => (b.getAttribute('href') || '').includes('Fission-AI/OpenSpec')));
    assert.ok(openSpecCard, 'OpenSpec 关键词命中其独立卡片');
    const buttons = [...openSpecCard.querySelectorAll('.oss-btn')];
    assert.strictEqual(buttons.length, 2, '单卡片只保留 GitHub + 中文解读，不再有第二个 GitHub 按钮');
    assert.match(buttons[0].textContent, /GitHub ↗/);
    assert.ok(!buttons.some((b) => /GitHub ②/.test(b.textContent)), '拆条后不再有 GitHub ② 双入口');
    assert.ok(document.querySelector('.oss-star'), '收藏星标仍在封面右上角');

    // Superpowers 作为独立卡片，有自己的 GitHub 链接与 stars
    input.value = 'superpowers';
    input.dispatchEvent(new window.Event('input', { bubbles: true }));
    return sleep(250).then(() => {
      const spCards = [...document.querySelectorAll('.oss-card')];
      const spCard = spCards.find((c) => [...c.querySelectorAll('.oss-btn')]
        .some((b) => (b.getAttribute('href') || '').includes('obra/superpowers')));
      assert.ok(spCard, 'Superpowers 独立成一张卡片并直连其仓库');
      // 两张卡片各有独立 GitHub 链接，互不为第二入口
      assert.ok(openSpecCard !== spCard, 'OpenSpec 与 Superpowers 是两张不同的卡片');
      dom.window.close();
    });
  });
});

test('#OSS-STAR: 卡片封面星标点一下收藏、再点取消（toggle）', () => {
  const dom = boot('http://localhost:8080/index.html?tab=开源项目探索');
  const { document, window } = dom.window;
  const input = document.querySelector('[data-oss-search]');
  input.value = 'qa-toolkit';
  input.dispatchEvent(new window.Event('input', { bubbles: true }));
  return sleep(250).then(() => {
    const star = document.querySelector('[data-oss-fav]');
    assert.ok(star, '开源卡片封面要有收藏星标');
    assert.strictEqual(star.textContent, '☆', '初始为空心星');
    const favs = () => JSON.parse(window.localStorage.getItem('aitool-remix-workspace-v1') || '{}').favorites || [];
    // 第一次点击：收藏，实心星 + 写入工作台。
    star.dispatchEvent(new window.MouseEvent('click', { bubbles: true }));
    assert.strictEqual(star.textContent, '★', '收藏后变实心星');
    assert.strictEqual(star.getAttribute('aria-pressed'), 'true');
    assert.ok(star.classList.contains('faved'));
    assert.strictEqual(favs().filter((f) => f.kind === '开源项目').length, 1, '收藏 1 项');
    assert.match(favs()[0].name, /QA Toolkit/i);
    // 第二次点击：取消收藏，回到空心星 + 从工作台移除。
    star.dispatchEvent(new window.MouseEvent('click', { bubbles: true }));
    assert.strictEqual(star.textContent, '☆', '取消后回到空心星');
    assert.strictEqual(star.getAttribute('aria-pressed'), 'false');
    assert.strictEqual(favs().filter((f) => f.kind === '开源项目').length, 0, '取消后 0 项');
    dom.window.close();
  });
});

test('#OSS-LINK: 工作台全站搜索纳入开源项目', async () => {
  const dom = openWorkbenchView('我的工作台');
  const { document, window } = dom.window;
  const input = document.querySelector('[data-workspace-search]');
  assert.ok(input, '工作台搜索框应存在');
  input.value = 'QA Toolkit';
  input.dispatchEvent(new window.Event('input', { bubbles: true }));
  await sleep(250);
  const options = [...document.querySelectorAll('[data-workspace-choice] option')]
    .map((o) => o.textContent).join(' ');
  assert.match(options, /开源项目探索/, '开源项目应出现在工作台搜索候选里');
  dom.window.close();
});

test('#OSS-LINK: 每日发现候选池构造纳入开源数据源', () => {
  const dom = openWorkbenchView('每日发现');
  const { document } = dom.window;
  const names = [...document.querySelectorAll('.discover-card h3')].map((h) => h.textContent);
  assert.ok(names.length > 0, '每日发现应有卡片');
  // 候选池函数必须显式把 ossProjects 纳入，否则 108 个开源项目永远抽不到。
  const fn = APP_JS.match(/function allItemsForDiscovery\(\)\s*\{[\s\S]*?\n  \}/);
  assert.ok(fn, 'allItemsForDiscovery 函数应存在');
  assert.match(fn[0], /data\.ossProjects/, '每日发现候选池应包含 ossProjects');
  dom.window.close();
});

test('#237: 我的工作台独立 tab + 侧栏收藏类型筛选 + 概览', () => {
  const dom = boot();
  const { document, window } = dom.window;
  const tab = [...document.querySelectorAll('[data-tab]')].find((b) => b.textContent === '我的工作台');
  assert.ok(tab, '顶栏应有独立的「我的工作台」tab');
  tab.dispatchEvent(new window.MouseEvent('click', { bubbles: true }));
  assert.ok(document.querySelector('[data-workspace-search]'), '独立 tab 应渲染工作台面板');
  assert.strictEqual(document.querySelectorAll('.ws-stats .ws-stat').length, 3, '三格概览');
  assert.strictEqual(document.querySelector('aside.sidebar .side-title').textContent.trim(), '收藏类型');
  const kinds = [...document.querySelectorAll('[data-ws-kind]')].map((b) => b.getAttribute('data-ws-kind'));
  assert.ok(kinds.includes('全部') && kinds.includes('开源项目'), '侧栏应有收藏类型筛选');
  assert.strictEqual(document.querySelector('[data-workbench-view="我的工作台"]'), null, '方案中心不再含工作台视图');
  // 切到某个类型，面板仍在工作台 tab 内
  const code = [...document.querySelectorAll('[data-ws-kind]')].find((b) => b.getAttribute('data-ws-kind') === '开源项目');
  code.dispatchEvent(new window.MouseEvent('click', { bubbles: true }));
  assert.ok(document.querySelector('[data-workspace-search]'), '筛选后面板仍在');
  assert.match(document.querySelector('.meta-row').textContent, /开源项目/, '计数行标注当前类型');
  dom.window.close();
});

test('#237: 星标收藏给出 toast 回执（收藏 / 取消）', () => {
  const dom = boot('http://localhost:8080/index.html?tab=开源项目探索');
  const { document, window } = dom.window;
  const star = document.querySelector('[data-oss-fav]');
  assert.ok(star, '星标应存在');
  star.dispatchEvent(new window.MouseEvent('click', { bubbles: true }));
  let toast = document.querySelector('.app-toast.visible');
  assert.ok(toast, '收藏后应出现 toast');
  assert.match(toast.textContent, /已收藏至「我的工作台」/);
  star.dispatchEvent(new window.MouseEvent('click', { bubbles: true }));
  toast = document.querySelector('.app-toast.visible');
  assert.match(toast.textContent, /已取消收藏/);
  dom.window.close();
});

test('#237: 同仓库去重与第二篇解读角标', () => {
  const dom = boot('http://localhost:8080/index.html?tab=开源项目探索');
  const { document } = dom.window;
  const d = dom.window.APP_DATA;
  const urls = d.ossProjects.map((p) => p.githubUrl || '');
  assert.strictEqual(new Set(urls).size, urls.length, '同一 GitHub 仓库只允许一张卡片');
  assert.strictEqual(d.ossProjects.length, 307);
  assert.ok(document.querySelector('a.oss-badge-link'), '第二篇解读应渲染成角标链接');
  assert.strictEqual(document.querySelectorAll('.oss-card').length, 307);
  dom.window.close();
});

test('#246: 前线快报与线上同构——每日快讯 hero + digest 日期分组 + 分类 pills + 分页', () => {
  const dom = boot();
  const { document, window } = dom.window;
  const tab = [...document.querySelectorAll('[data-tab]')].find((b) => String(b.textContent).indexOf('快报') !== -1);
  assert.ok(tab, '顶栏应有前线快报 tab');
  tab.dispatchEvent(new window.MouseEvent('click', { bubbles: true }));

  // hero / banner / 刷新按钮（与 Streamlit 同 class 同名）
  assert.ok(document.querySelector('.daily-hero .daily-hero-title'), '应有每日AI快讯 hero');
  assert.match(document.querySelector('.daily-hero-title').textContent, /每日AI快讯热闻/);
  assert.ok(document.querySelector('.daily-banner .daily-banner-paper'), '横幅应有 NEWS 纸张块');
  assert.ok(document.querySelector('.daily-refresh[data-news-refresh]'), '横幅应内嵌「立即刷新快报」');
  assert.ok(document.querySelector('.daily-intro'), '应有简介段落');

  // 筛选区：关键词 + 时间范围 + 来源/区域胶囊 + 分类 pills
  assert.ok(document.querySelector('[data-news-search]'), '应有应用关键词筛选');
  assert.ok(document.querySelector('[data-news-window]'), '应有时间范围');
  const feeds = [...document.querySelectorAll('[data-news-feed]')];
  assert.ok(feeds.length > 3 && feeds.every((b) => b.getAttribute('aria-pressed') === 'true'), '来源胶囊默认全选');
  assert.deepStrictEqual(
    [...document.querySelectorAll('[data-news-region]')].map((b) => b.getAttribute('data-news-region')).sort(),
    ['CN', 'INTL', 'OFFICIAL']
  );
  const pills = [...document.querySelectorAll('[data-news-cat]')].map((b) => b.getAttribute('data-news-cat'));
  assert.deepStrictEqual(pills, ['全部', '大模型', '产品功能', '行业动态', '研究论文', '开源工具']);

  // digest 结构：容器头 + 日期分组 + 条目
  assert.ok(document.querySelector('.daily-digest .daily-digest-head'), '应有「每日快讯」容器头');
  assert.ok(document.querySelector('.digest-day-label .digest-day-mark'), '日期分组应带方块标记');
  const item = document.querySelector('.digest-item');
  assert.ok(item, '应有 digest 条目');
  assert.ok(item.querySelector('.digest-title a'), '条目应有标题链接');
  assert.ok(item.querySelector('.digest-cat'), '条目应有分类标签');
  assert.ok(/来源：/.test(item.querySelector('.digest-source').textContent), '条目应有来源行');

  // 分页器（每页 20）
  assert.ok(document.querySelector('[data-news-page]'), '应有分页器');

  // 分类筛选生效
  const before = Number((document.querySelector('[data-news-count]').textContent.match(/找到 (\d+)/) || [])[1]);
  const paper = [...document.querySelectorAll('[data-news-cat]')].find((b) => b.getAttribute('data-news-cat') === '研究论文');
  paper.dispatchEvent(new window.MouseEvent('click', { bubbles: true }));
  const after = Number((document.querySelector('[data-news-count]').textContent.match(/找到 (\d+)/) || [])[1]);
  assert.ok(after > 0 && after < before, '选「研究论文」后条数应下降');

  // 快报页不再配左侧分类栏
  assert.strictEqual(document.querySelector('aside.sidebar'), null, '快报页不应再有侧栏');
  dom.window.close();
});

test('#245: 侧栏品牌名跟随当前栏目', () => {
  const dom = boot('http://localhost:8080/index.html?tab=%E6%8A%80%E6%9C%AF%E8%B5%84%E6%BA%90%E5%BA%93');
  const { document } = dom.window;
  const brand = document.querySelector('aside.sidebar .side-brand-name');
  assert.ok(brand, '侧栏应有品牌名');
  assert.strictEqual(brand.textContent.trim(), '技术资源库', '品牌名应等于当前栏目');
  dom.window.close();
});

test('#246: 快报关键词筛选按输入生效', async () => {
  const dom = boot();
  const { document, window } = dom.window;
  const tab = [...document.querySelectorAll('[data-tab]')].find((b) => String(b.textContent).indexOf('快报') !== -1);
  tab.dispatchEvent(new window.MouseEvent('click', { bubbles: true }));
  const input = document.querySelector('[data-news-search]');
  assert.ok(input, '快报应有搜索框');
  input.value = 'zzzz-not-exist';
  input.dispatchEvent(new window.Event('input', { bubbles: true }));
  await new Promise((r) => setTimeout(r, 300));
  const count = document.querySelector('[data-news-count]');
  assert.ok(count && /找到 0 \//.test(count.textContent), '无匹配时应显示 0 条');
  dom.window.close();
});

test('#242: 移动端汉堡打开的是侧栏抽屉（不是桌面 rail 折叠）', () => {
  const dom = bootMobile();
  const { document, window } = dom.window;
  const toggle = document.querySelector('[data-sidebar-toggle]');
  assert.ok(toggle, '移动端应有汉堡按钮');
  toggle.dispatchEvent(new window.MouseEvent('click', { bubbles: true }));

  const drawer = document.querySelector('[data-filter-drawer]');
  const overlay = document.querySelector('[data-drawer-overlay]');
  assert.ok(drawer.classList.contains('open'), '抽屉应被打开');
  assert.strictEqual(overlay.hidden, false, '遮罩应显示');
  assert.ok(document.body.classList.contains('drawer-open'), '打开时应锁背景滚动');
  assert.strictEqual(toggle.getAttribute('aria-expanded'), 'true');

  // 再点一次关闭
  toggle.dispatchEvent(new window.MouseEvent('click', { bubbles: true }));
  assert.ok(!drawer.classList.contains('open'), '再点汉堡应关闭抽屉');
  assert.strictEqual(overlay.hidden, true);
  dom.window.close();
});

test('#242: 移动端点遮罩关闭抽屉，桌面端仍是 80px rail', () => {
  // 移动端：遮罩关闭
  const mobile = bootMobile();
  const md = mobile.window.document;
  md.querySelector('[data-sidebar-toggle]').dispatchEvent(new mobile.window.MouseEvent('click', { bubbles: true }));
  md.querySelector('[data-drawer-overlay]').dispatchEvent(new mobile.window.MouseEvent('click', { bubbles: true }));
  assert.ok(!md.querySelector('[data-filter-drawer]').classList.contains('open'), '点遮罩应关闭抽屉');
  mobile.window.close();

  // 桌面端：不碰抽屉，走 rail 折叠
  const desktop = boot();
  const dd = desktop.window.document;
  const toggle = dd.querySelector('[data-sidebar-toggle]');
  toggle.dispatchEvent(new desktop.window.MouseEvent('click', { bubbles: true }));
  assert.ok(desktop.window.document.documentElement.classList.contains('sidebar-collapsed') ||
    desktop.window.document.body.classList.contains('sidebar-collapsed'), '桌面点汉堡应折叠成 rail');
  desktop.window.close();
});

test('#242: 侧栏样式是移动优先抽屉 + 桌面复位', () => {
  // 基线必须是抽屉（不能是 display:none，否则开关切 .open 毫无反应）
  assert.match(CSS, /\.sidebar\s*\{[^}]*position:\s*fixed/);
  assert.match(CSS, /\.sidebar\s*\{[^}]*transform:\s*translateY\(105%\)/);
  assert.match(CSS, /\.sidebar\.open\s*\{[^}]*transform:\s*translateY\(0\)/);
  assert.match(CSS, /body\.drawer-open\s*\{[^}]*overflow:\s*hidden/);
  // 桌面复位块
  assert.match(CSS, /@media \(min-width: 992px\)[\s\S]*?\.sidebar\.open\s*\{[^}]*transform:\s*none/);
});

test('#247: 快报刷新按快照时间给出如实反馈', async () => {
  const dom = boot();
  const { document, window } = dom.window;
  const tab = [...document.querySelectorAll('[data-tab]')].find((b) => String(b.textContent).indexOf('快报') >= 0);
  tab.dispatchEvent(new window.MouseEvent('click', { bubbles: true }));

  const btn = document.querySelector('[data-news-refresh]');
  assert.ok(btn, '应有刷新按钮');

  // 同时间戳重拉 -> 「已是最新快照」；用假 news.js 让 injected script onload 立即返回同载荷。
  const beforeTs = window.APP_NEWS.updated_ts;
  const origAppend = document.head.appendChild.bind(document.head);
  document.head.appendChild = function (node) {
    if (node.tagName === 'SCRIPT' && /news\.js/.test(node.src || '')) {
      setTimeout(() => node.onload && node.onload(), 0);
      return node;
    }
    return origAppend(node);
  };
  btn.dispatchEvent(new window.MouseEvent('click', { bubbles: true }));
  await new Promise((r) => setTimeout(r, 60));
  const toast = document.querySelector('.app-toast');
  assert.ok(toast, '刷新后应出现 toast');
  assert.match(toast.textContent, /已是最新快照/, '同时间戳应如实提示已是最新，而非谎称已更新');
  assert.equal(window.APP_NEWS.updated_ts, beforeTs, '快照时间不应被改动');
  dom.window.close();
});
