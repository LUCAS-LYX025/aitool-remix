(function () {
  const data = window.APP_DATA || {};
  const app = document.getElementById('app');

  if (!app) return;

  const CATEGORY_TABS = ['AI工具', '软件测试工具', 'OpenClaw', '场景配方'];
  const WORKSPACE_KEY = 'aitool-remix-workspace-v1';
  // Issue #86: 768 cards in one shot meant ~11.7k DOM nodes and a 57k px page.
  // Render the first batch and let the user pull more.
  const PAGE_SIZE = 60;
  const linkStatus = { checkedAt: '', failed: {} };
  const state = {
    activeTab: (data.tabs && data.tabs[0]) || 'AI工具',
    search: '',
    shown: PAGE_SIZE,
    activeAnnouncement:
      (data.announcement && data.announcement.sections && data.announcement.sections[0] && data.announcement.sections[0].id) ||
      'knowledgePlanet',
    workspace: loadWorkspace(),
    decision: { section: '全部', task: '', open: false, api: false, chinese: false, free: false, private: false,
      weights: { price: 3, openSource: 3, api: 3, chinese: 3, scenario: 4, maintenance: 2 } }
  };
  CATEGORY_TABS.forEach((tab) => {
    state['category_' + tab] = state['category_' + tab] || '全部';
  });

  function loadWorkspace() {
    try {
      const raw = window.localStorage.getItem(WORKSPACE_KEY);
      const parsed = raw ? JSON.parse(raw) : null;
      return parsed && Array.isArray(parsed.favorites)
        ? { favorites: parsed.favorites, tags: Array.isArray(parsed.tags) ? parsed.tags : [] }
        : { favorites: [], tags: [] };
    } catch (error) {
      return { favorites: [], tags: [] };
    }
  }

  function saveWorkspace() {
    try {
      window.localStorage.setItem(WORKSPACE_KEY, JSON.stringify(state.workspace));
    } catch (error) {
      // Private browsing / storage disabled: keep the in-memory copy only.
    }
  }

  function isBadLink(url) {
    return Boolean(url && linkStatus.failed && Object.prototype.hasOwnProperty.call(linkStatus.failed, url));
  }

  function findItemByName(name) {
    const wanted = String(name || '').trim();
    if (!wanted) return null;
    const keys = ['aiTools', 'prompts', 'skills', 'mcps', 'testTools', 'learningSites', 'openClaw'];
    for (const key of keys) {
      const found = (data[key] || []).find((item) => item.name === wanted);
      if (found) return { section: key, item: found };
    }
    return null;
  }

  function downloadText(name, text, mime) {
    const blob = new Blob([text], { type: mime || 'text/plain;charset=utf-8' });
    const url = URL.createObjectURL(blob);
    const link = document.createElement('a');
    link.href = url;
    link.download = name;
    document.body.appendChild(link);
    link.click();
    document.body.removeChild(link);
    URL.revokeObjectURL(url);
  }

  let searchRenderTimer = null;
  let composing = false;

  function escapeHtml(value) {
    return String(value === undefined || value === null ? '' : value)
      .replace(/&/g, '&amp;')
      .replace(/</g, '&lt;')
      .replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;')
      .replace(/'/g, '&#39;');
  }

  function getDomain(url) {
    try {
      return new URL(url).hostname.replace(/^www\./, '');
    } catch (error) {
      const match = String(url || '').match(/(?:https?:\/\/)?(?:www\.)?([^/]+)/i);
      return match ? match[1] : String(url || '');
    }
  }

  function sanitizeHttpUrl(url) {
    const raw = String(url || '').trim();
    if (!raw) return '';
    try {
      const parsed = new URL(raw, window.location.href);
      if (parsed.protocol === 'http:' || parsed.protocol === 'https:') {
        return parsed.href;
      }
    } catch (error) {
      return '';
    }
    return '';
  }

  function hostOf(url) {
    const safe = sanitizeHttpUrl(url);
    if (!safe) return '';
    try {
      return new URL(safe).hostname;
    } catch (error) {
      return '';
    }
  }

  function slugOf(host) {
    return String(host || '')
      .replace(/^www\./, '')
      .replace(/[^a-z0-9]+/g, '-')
      .replace(/^-+|-+$/g, '');
  }

  // Icon priority: bundled local icon (exact name, then domain slug), the site's
  // own favicon, DuckDuckGo, and finally a letter placeholder. The old build only
  // ever used Google's favicon service and ignored the icons/ folder.
  function iconSources(item) {
    const overrides = data.iconOverrides || {};
    const byStem = data.iconByStem || {};
    const local = overrides[item.name] || byStem[slugOf(getDomain(item.url))] || '';
    const host = hostOf(item.url);
    const ownFavicon = host ? 'https://' + host + '/favicon.ico' : '';
    const duckDuckGo = host ? 'https://icons.duckduckgo.com/ip3/' + encodeURIComponent(host) + '.ico' : '';
    return { local: local, primary: ownFavicon, fallback: duckDuckGo };
  }

  function getTabPayload(tab) {
    // #118: derive from the shared tabSources map (single source of truth).
    const source = (data.tabSources || {})[tab] || {};
    return {
      items: (source.items && data[source.items]) || [],
      categories: (source.categories && data[source.categories]) || []
    };
  }

  function itemSearchText(item) {
    const scenarios = ((item.compare && item.compare.scenarios) || []).join(' ');
    return (
      (item.name || '') +
      ' ' +
      (item.description || '') +
      ' ' +
      (item.tags || []).join(' ') +
      ' ' +
      (item.aliases || []).join(' ') +
      ' ' +
      scenarios +
      ' ' +
      (item.category || '')
    ).toLowerCase();
  }

  function filterByKeyword(items, keyword) {
    const key = String(keyword || '').trim().toLowerCase();
    if (!key) return items;
    return items.filter((item) => itemSearchText(item).includes(key));
  }

  function filterItems(items, keyword, category) {
    return filterByKeyword(items, keyword).filter((item) => {
      if (category && category !== '全部' && item.category !== category) return false;
      return true;
    });
  }

  function categoryCountMap(items, categories) {
    const map = { 全部: items.length };
    categories.forEach((category) => (map[category] = 0));
    items.forEach((item) => {
      if (Object.prototype.hasOwnProperty.call(map, item.category)) {
        map[item.category] += 1;
      }
    });
    return map;
  }

  function selectedCategory(tab) {
    return state['category_' + tab] || '全部';
  }

  function renderTabs() {
    const tabs = data.tabs || [];
    return `
      <div class="tab-bar" role="tablist" aria-label="栏目">
        ${tabs
          .map((tab, index) => {
            const active = tab === state.activeTab;
            return `
          <button type="button" role="tab" id="tab-${index}" aria-selected="${active}" aria-controls="main-panel"
            class="tab-btn ${active ? 'active' : ''}" data-tab="${escapeHtml(tab)}">${escapeHtml(tab)}</button>
        `;
          })
          .join('')}
      </div>
    `;
  }

  function categoryButtons(categories, countMap, selected, className, withAll) {
    const entries = withAll ? ['全部'].concat(categories) : categories;
    return entries
      .map((category) => {
        const count = countMap[category] || 0;
        const active = selected === category;
        return (
          `<button type="button" class="${className} ${active ? 'active' : ''}" data-category="${escapeHtml(category)}"` +
          ` aria-pressed="${active}">` +
          `${escapeHtml(category)} (${count})` +
          `</button>`
        );
      })
      .join('');
  }

  function renderCategorySidebar(payload, countMap) {
    const selected = selectedCategory(state.activeTab);
    // <992px: bottom drawer (toggled by data-filter-toggle).
    // >=992px: sticky sidebar. Same DOM, CSS decides the presentation.
    return `
      <div class="drawer-overlay" data-drawer-overlay hidden></div>
      <aside class="sidebar" data-filter-drawer role="dialog" aria-label="分类筛选">
        <p class="side-title">快速筛选</p>
        <div class="side-list" data-side-list>
          ${categoryButtons(payload.categories, countMap, selected, 'side-item', true)}
        </div>
      </aside>
    `;
  }

  function renderAnnouncementSidebar() {
    const sections = (data.announcement && data.announcement.sections) || [];
    return `
      <aside class="sidebar">
        <p class="side-title">公告菜单</p>
        <div class="side-list">
          ${sections
            .map(
              (section) => `
              <button class="side-item ${state.activeAnnouncement === section.id ? 'active' : ''}" data-ann="${escapeHtml(section.id)}">
                ${escapeHtml(section.label)}
              </button>
            `
            )
            .join('')}
        </div>
      </aside>
    `;
  }

  function renderFilters(payload, countMap) {
    // #85: on <992px the sidebar becomes a bottom drawer, and a horizontally
    // scrollable chip row is the quick filter. On >=992px CSS hides both and
    // the sticky sidebar returns — one visible filter entry per breakpoint.
    const selected = selectedCategory(state.activeTab);
    const hasCategories = payload.categories.length > 0;
    return `
      <div class="filters">
        <div class="search-wrap">
          <label class="sr-only" for="site-search">搜索名称、描述或标签</label>
          <input
            id="site-search"
            class="search-input"
            data-search-input
            autocomplete="off"
            aria-label="搜索名称、描述或标签"
            value="${escapeHtml(state.search)}"
            placeholder="搜索名称、描述或标签"
          />
          <button class="search-clear" type="button" data-clear aria-label="清除搜索" ${state.search ? '' : 'hidden'}></button>
        </div>
        ${
          hasCategories
            ? `<div class="category-row" data-category-row role="group" aria-label="分类快选">
                ${categoryButtons(payload.categories, countMap, selected, 'category-chip', true)}
              </div>
              <button class="filter-toggle" type="button" data-filter-toggle aria-haspopup="dialog">⚙ 全部分类筛选</button>`
            : ''
        }
      </div>
    `;
  }

  function feedbackUrl(item) {
    // #103: pre-filled issue form so reporters only pick a type and describe.
    const params = new URLSearchParams();
    params.set('template', 'data-feedback.yml');
    params.set('title', `[纠错] ${item.name || '未命名条目'}`);
    params.set('name', item.name || '');
    params.set('url', item.url || '');
    return 'https://github.com/LUCAS-LYX025/aitool-remix/issues/new?' + params.toString();
  }

  function renderCard(item, index, animate) {
    const rawUrl = item.url || '';
    const safeUrl = sanitizeHttpUrl(rawUrl);
    const name = escapeHtml(item.name || '未命名');
    const desc = escapeHtml(item.description || '暂无描述');
    const domain = escapeHtml(getDomain(safeUrl || rawUrl || ''));
    const category = item.category ? `<span class="category-badge">${escapeHtml(item.category)}</span>` : '<span></span>';
    const tags = (item.tags || []).slice(0, 4);
    const firstLetter = escapeHtml(String(item.name || '?').trim().charAt(0) || '?');
    const icons = iconSources(item);
    const primary = icons.local || icons.primary || icons.fallback;
    // #91: stagger only the first 12 cards (12 * 30ms max), no animation
    // below the first screen and none on filter refreshes (animate=false).
    const animClass = animate && index < 12 ? ' anim' : '';
    const delayStyle = animate && index < 12 ? ` style="--delay:${index * 30}ms"` : '';

    // A real <a> keeps cards keyboard reachable and lets the browser open a new
    // tab (no window.open popup-blocker surprises). Invalid URLs stay inert.
    const tag = safeUrl ? 'a' : 'article';
    const hrefAttr = safeUrl ? ` href="${escapeHtml(safeUrl)}" target="_blank" rel="noopener noreferrer"` : '';

    return `
      <${tag} class="card${animClass}"${hrefAttr}${delayStyle}>
        <div class="card-top">
          <img class="logo" src="${escapeHtml(primary)}" alt="" loading="lazy"
            data-fallback1="${escapeHtml(icons.fallback)}"
            onerror="if(this.dataset.step){this.style.display='none';this.nextElementSibling.style.display='grid';}else{this.dataset.step='1';this.src=this.dataset.fallback1;}" />
          <span class="logo-fallback" style="display:none">${firstLetter}</span>
          <div>
            <h3 class="card-title">${name}</h3>
            <p class="card-domain">${domain}</p>
          </div>
        </div>
        <p class="card-desc">${desc}</p>
        <div class="card-extra">
        ${
          tags.length
            ? `<div class="tag-row">${tags.map((tagText) => `<span class="tag">${escapeHtml(tagText)}</span>`).join('')}</div>`
            : ''
        }
        <div class="card-foot">
          ${category}
          ${isBadLink(rawUrl) ? '<span class="link-warn">链接异常</span>' : ''}
          <span class="open-hint">打开站点</span>
        </div>
        <div class="card-foot">
          <button class="card-fix" type="button" data-card-fix="${escapeHtml(item.name || '')}" title="链接失效、描述失实、分类错误都可以反馈">纠错 / 建议更新</button>
        </div>
        </div>
      </${tag}>
    `;
  }

  function renderMeta(count, total) {
    return `<span>当前栏目：${escapeHtml(state.activeTab)}</span><span>结果：${count} / ${total}</span>`;
  }

  function resultsHtml(payload, animate) {
    const filtered = filterItems(payload.items, state.search, selectedCategory(state.activeTab));
    const shown = filtered.slice(0, state.shown);
    const rest = filtered.length - shown.length;
    const body = shown.length
      ? `<div class="grid${animate ? '' : ' no-anim'}">${shown.map((item, index) => renderCard(item, index, animate)).join('')}</div>` +
        (rest > 0
          ? `<div class="load-more-wrap"><button class="load-more" type="button" data-load-more>加载更多（还有 ${rest} 条）</button></div>`
          : '')
      : `<div class="empty">没有匹配项，试试更短关键词或切换分类。
          <button class="load-more" type="button" data-clear-empty>清除筛选条件</button></div>`;
    return { html: body, count: filtered.length, total: payload.items.length };
  }

  function renderAnnouncementPanel() {
    const sections = (data.announcement && data.announcement.sections) || [];
    const current = sections.find((section) => section.id === state.activeAnnouncement) || sections[0];

    if (!current) {
      return '<section class="main-panel"><div class="announcement">暂无公告内容。</div></section>';
    }

    return `
      <section class="main-panel">
        <article class="announcement">
          <h2>${escapeHtml(current.title)}</h2>
          <p>${escapeHtml(current.intro)}</p>
          <ul>
            ${(current.bullets || []).map((line) => `<li>${escapeHtml(line)}</li>`).join('')}
          </ul>
          <div class="announcement-footer">${escapeHtml(current.footer || '')}</div>
        </article>
      </section>
    `;
  }

  function recipeToolsHtml(recipe) {
    return (recipe.tools || [])
      .map((name) => {
        const found = findItemByName(name);
        if (!found) return `<li>${escapeHtml(name)}（索引中暂无详情页）</li>`;
        const safe = sanitizeHttpUrl(found.item.url);
        const badge = isBadLink(found.item.url) ? ' <span class="link-warn">链接异常</span>' : '';
        const title = safe
          ? `<a href="${escapeHtml(safe)}" target="_blank" rel="noopener noreferrer">${escapeHtml(name)}</a>`
          : escapeHtml(name);
        return `<li>${title}${badge} — ${escapeHtml(found.item.description || '')}</li>`;
      })
      .join('');
  }

  function renderRecipesPanel() {
    const recipes = data.recipes || [];
    state.recipeSearch = state.recipeSearch || '';
    const key = state.recipeSearch.trim().toLowerCase();
    const categories = ['全部', ...Array.from(new Set(recipes.map((r) => r.category).filter(Boolean)))];
    const selected = selectedCategory('场景配方');
    const matched = recipes.filter((r) => {
      if (selected !== '全部' && r.category !== selected) return false;
      if (!key) return true;
      const blob = [r.scene, r.pain, r.category, (r.tags || []).join(' '), (r.tools || []).join(' '), (r.roles || []).join(' ')]
        .join(' ')
        .toLowerCase();
      return blob.includes(key);
    });
    const countMap = { 全部: recipes.length };
    categories.forEach((category) => {
      countMap[category] = recipes.filter((r) => r.category === category).length;
    });

    const cards = matched.length
      ? matched
          .map((recipe) => {
            const id = escapeHtml(recipe.id || 'recipe');
            return `
              <article class="panel-card recipe-card">
                <div class="panel-card-head">
                  <h3>${escapeHtml(recipe.scene || '未命名场景')}</h3>
                  <span class="panel-badge">${escapeHtml(recipe.category || '未分类')}</span>
                </div>
                <p class="panel-note">适用角色：${escapeHtml((recipe.roles || []).join(' / '))}</p>
                <p class="panel-desc">${escapeHtml(recipe.pain || '')}</p>
                <p class="panel-label">推荐工具链</p>
                <ul class="panel-list">${recipeToolsHtml(recipe)}</ul>
                <p class="panel-label">执行步骤</p>
                <ol class="panel-list">${(recipe.steps || []).map((step) => `<li>${escapeHtml(step)}</li>`).join('')}</ol>
                <p class="panel-label">Prompt（可直接复制）</p>
                <pre class="panel-pre">${escapeHtml(recipe.prompt || '')}</pre>
                <p class="panel-label">验收清单</p>
                <ul class="panel-list checklist">${(recipe.checklist || []).map((item) => `<li>${escapeHtml(item)}</li>`).join('')}</ul>
                <button class="panel-btn" type="button" data-add-recipe-chain="${id}">整套加入工作台</button>
                <button class="panel-btn subtle" type="button" data-fav-recipe="${id}">收藏配方本身</button>
              </article>
            `;
          })
          .join('')
      : '<div class="empty">没有匹配配方，换个关键词或分类试试。</div>';

    return `
      <section class="main-panel">
        <div class="toolboard">
          <div class="panel-intro">
            <h2>场景配方库</h2>
            <p>把工具、步骤、Prompt 与验收清单串成一套可直接复用的方案；工具链接复用全站数据。</p>
          </div>
          <div class="filters">
            <div class="search-wrap">
              <input class="search-input" data-recipe-search autocomplete="off" value="${escapeHtml(state.recipeSearch)}" placeholder="搜索场景、痛点、标签或工具名" />
            </div>
            <div class="category-row" data-recipe-category-row>
              ${categoryButtons(categories, countMap, selected, 'category-chip', false)}
            </div>
          </div>
          <div class="meta-row"><span>当前栏目：场景配方</span><span>结果：${matched.length} / ${recipes.length}</span></div>
          <div class="panel-grid">${cards}</div>
        </div>
      </section>
    `;
  }

  function decisionPayload() {
    return ['AI工具', 'Prompt', 'Skill', 'MCP', 'OpenClaw', '软件测试工具', '软件测试学习网站']
      .map((tab) => ({ tab, payload: getTabPayload(tab) }))
      .filter((entry) => entry.payload.items.length);
  }

  // Issue #98: 未知/未核实/不适用 returns null so the scorer can exclude the
  // axis instead of silently granting a mid-band score to a guess.
  function flagScore(value) {
    const text = String(value || '').trim();
    if (text === '是') return 5;
    if (text === '部分') return 3;
    if (text === '否') return 1;
    return null;
  }

  function decisionMetrics(item, task) {
    const compare = item.compare || {};
    const rawPrice = String(compare.price || '').trim();
    const priceUnknown = !rawPrice || /未知|未核实|不适用|unknown/i.test(rawPrice);
    const priceScore = priceUnknown
      ? null
      : /免费|开源|试用|free|trial/.test(rawPrice.toLowerCase())
      ? 5
      : /付费|订阅|商业|paid/.test(rawPrice.toLowerCase())
      ? 3
      : null;
    const blob = itemSearchText(item) + ' ' + JSON.stringify(item.compare || {});
    const lower = blob.toLowerCase();
    const maintenance = /停止维护|已停服|unmaintained|deprecated|不再维护/.test(lower)
      ? 0
      : /活跃|持续更新|定期更新|actively maintained/.test(lower)
      ? 5
      : 3;
    const key = String(task || '').trim().toLowerCase();
    const scenario = key && lower.includes(key) ? 5 : 2;
    return {
      price: priceScore,
      openSource: flagScore(compare.openSource),
      api: flagScore(compare.api),
      chinese: flagScore(compare.chinese),
      scenario: scenario,
      maintenance: maintenance
    };
  }

  function decisionScore(item, task, weights) {
    const metrics = decisionMetrics(item, task);
    const keys = Object.keys(weights);
    const known = keys.filter((k) => metrics[k] !== null && metrics[k] !== undefined);
    const total = known.reduce((sum, k) => sum + Math.max(0, Number(weights[k]) || 0), 0);
    if (!total) return { score: 0, metrics, unknown: keys.filter((k) => !known.includes(k)) };
    const weighted = known.reduce(
      (sum, k) => sum + metrics[k] * Math.max(0, Number(weights[k]) || 0),
      0
    );
    return {
      score: Math.round((weighted / (total * 5)) * 100),
      metrics,
      unknown: keys.filter((k) => !known.includes(k))
    };
  }

  function decisionVerdict(score) {
    return score >= 78 ? '推荐' : score >= 60 ? '备选' : '不推荐';
  }

  // Single source of truth for the ranked candidates: the recommendation table,
  // the generated prompt, and "favorite the top pick" must all see the same
  // hard-constraint-filtered list. Keeping this in one place prevents the table
  // (filtered) and the favorite button (previously unfiltered) from drifting.
  function decisionScored(cfg) {
    const entries = decisionPayload();
    const candidates = [];
    entries.forEach((entry) => {
      if (cfg.section !== '全部' && entry.tab !== cfg.section) return;
      entry.payload.items.forEach((item) => candidates.push({ tab: entry.tab, item }));
    });
    const scored = [];
    candidates.forEach(({ tab, item }) => {
      const metrics = decisionMetrics(item, cfg.task);
      // Hard constraints require a *known* positive; unknown dims cannot
      // silently satisfy a requirement (issue #98).
      if (cfg.open && !(metrics.openSource > 1)) return;
      if (cfg.api && !(metrics.api > 1)) return;
      if (cfg.chinese && !(metrics.chinese > 1)) return;
      if (cfg.free && metrics.price !== 5) return;
      if (cfg.private) {
        const blob = itemSearchText(item).toLowerCase();
        if (!/私有部署|本地部署|自托管|self-host|self host|docker|离线/.test(blob)) return;
      }
      const result = decisionScore(item, cfg.task, cfg.weights);
      scored.push({ tab, item, score: result.score, metrics: result.metrics, unknown: result.unknown });
    });
    scored.sort((a, b) => b.score - a.score);
    return scored;
  }

  function renderDecisionPanel() {
    const cfg = state.decision;
    const entries = decisionPayload();
    const scored = decisionScored(cfg);
    const top = scored.slice(0, 8);

    const selectOptions = (current) =>
      ['0', '1', '2', '3', '4', '5']
        .map((n) => `<option value="${n}" ${String(current) === n ? 'selected' : ''}>${n}</option>`)
        .join('');
    const axisLabels = {
      price: '价格', openSource: '开源', api: 'API', chinese: '中文支持', scenario: '场景匹配', maintenance: '维护活跃度'
    };

    const table = top.length
      ? `<table class="panel-table"><thead><tr><th>工具</th><th>栏目</th><th>得分</th><th>结论</th></tr></thead><tbody>${top
          .map((row) => {
            const warn =
              row.unknown && row.unknown.length
                ? ` <span class="score-warn" title="${escapeHtml(row.unknown.join('、'))}">（${row.unknown.length} 个维度数据不足）</span>`
                : '';
            return `<tr><td>${escapeHtml(row.item.name)}</td><td>${escapeHtml(row.tab)}</td><td>${row.score}${warn}</td><td>${decisionVerdict(row.score)}</td></tr>`;
          })
          .join('')}</tbody></table>`
      : '<div class="empty">没有满足硬约束的候选，试着放宽条件。</div>';

    const constraints = [
      cfg.open && '开源', cfg.api && 'API/SDK', cfg.chinese && '中文友好', cfg.free && '免费/试用', cfg.private && '私有部署'
    ].filter(Boolean);
    const promptLines = [
      `我要做：${cfg.task.trim() || '（未填写场景）'}`,
      `硬约束：${constraints.length ? constraints.join('、') : '无硬约束'}`,
      `权重：${Object.keys(axisLabels).map((k) => `${axisLabels[k]}=${cfg.weights[k]}`).join('、')}`,
      '候选与本站评分：',
      ...top.slice(0, 5).map((row) => `- ${row.item.name}（${row.tab}，${row.score} 分，${decisionVerdict(row.score)}）`),
      '',
      '请你作为独立技术选型顾问：',
      '1. 给出最终推荐及理由，不要照抄本站排序；',
      '2. 指出每个候选的适用边界与不适合谁；',
      '3. 列出 3 条落地风险与对应的验证方式；',
      '4. 如果我遗漏了关键约束，请先追问。'
    ];
    const promptText = promptLines.join('\n');

    return `
      <section class="main-panel">
        <div class="toolboard">
          <div class="panel-intro">
            <h2>选型决策器</h2>
            <p>先设硬约束，再按权重打分。未知/未核实的维度不计入总分并在结果中标注「数据不足」，不会编造中间分。</p>
          </div>
          <div class="decision-controls">
            <label>候选范围
              <select data-decision-section>
                ${['全部', ...entries.map((e) => e.tab)]
                  .map((name) => `<option value="${escapeHtml(name)}" ${cfg.section === name ? 'selected' : ''}>${escapeHtml(name)}</option>`)
                  .join('')}
              </select>
            </label>
            <label>我要解决的问题
              <input data-decision-task value="${escapeHtml(cfg.task)}" placeholder="例如：接口自动化测试" />
            </label>
            <div class="decision-checks">
              <label><input type="checkbox" data-decision-open ${cfg.open ? 'checked' : ''} /> 必须开源</label>
              <label><input type="checkbox" data-decision-api ${cfg.api ? 'checked' : ''} /> 必须有 API/SDK</label>
              <label><input type="checkbox" data-decision-chinese ${cfg.chinese ? 'checked' : ''} /> 必须中文友好</label>
              <label><input type="checkbox" data-decision-free ${cfg.free ? 'checked' : ''} /> 只看免费/试用</label>
              <label><input type="checkbox" data-decision-private ${cfg.private ? 'checked' : ''} /> 必须支持私有部署</label>
            </div>
            <div class="decision-weights">
              ${Object.keys(axisLabels)
                .map(
                  (k) => `<label>${axisLabels[k]}<select data-decision-weight="${k}">${selectOptions(cfg.weights[k])}</select></label>`
                )
                .join('')}
            </div>
            <button class="panel-btn" type="button" data-decision-run>生成推荐</button>
          </div>
          <div class="meta-row"><span>满足硬约束的候选：${top.length}（最多展示 8 个）</span></div>
          ${table}
          <p class="panel-label">一键生成选型 Prompt</p>
          <pre class="panel-pre">${escapeHtml(promptText)}</pre>
          <div class="decision-actions">
            <button class="panel-btn" type="button" data-fav-decision>把首选方案加入工作台</button>
            <button class="panel-btn subtle" type="button" data-save-decision>保存决策记录（约束 / 权重 / 排名）</button>
          </div>
        </div>
      </section>
    `;
  }

  function workspaceMarkdown() {
    const lines = ['# 我的 aitool-remix 工作台', ''];
    state.workspace.favorites.forEach((ref) => {
      const name = String(ref.name || '未命名');
      const url = String(ref.url || '');
      const title = url ? `[${name}](${url})` : name;
      const tags = (ref.tags || []).join(' / ');
      lines.push(`- **${title}** · ${ref.section || ''} · ${ref.kind || ''}${tags ? ' · ' + tags : ''}`);
      // #100/#101: recipe chains and decision records export their payload.
      if (ref.kind === '配方链' && Array.isArray(ref.tools)) {
        ref.tools.forEach((tool) => {
          lines.push(`  - ${tool.url ? `[${tool.name}](${tool.url})` : tool.name}`);
        });
        if (ref.prompt) {
          lines.push('  - Prompt:');
          String(ref.prompt).split('\n').forEach((line) => lines.push(`    > ${line}`));
        }
        if (Array.isArray(ref.checklist)) {
          lines.push('  - 验收清单:');
          ref.checklist.forEach((item) => lines.push(`    - [ ] ${item}`));
        }
      }
      if (ref.kind === '决策记录' && ref.decision) {
        const d = ref.decision;
        const constraints = [d.open && '开源', d.api && 'API/SDK', d.chinese && '中文友好', d.free && '免费/试用', d.private && '私有部署']
          .filter(Boolean)
          .join('、');
        lines.push(`  - 约束：${constraints || '无硬约束'} · 任务：${d.task || '未填写'}`);
        lines.push('  - 权重：' + Object.entries(d.weights || {}).map(([k, v]) => `${k}=${v}`).join('、'));
        (d.ranking || []).forEach((row, i) => lines.push(`  - ${i + 1}. ${row.name}（${row.tab}，${row.score} 分，${row.verdict}）`));
      }
    });
    return lines.join('\n');
  }

  // #128: 「测试工程师常用工具集」是纯静态介绍卡（姊妹项目 qa-toolkit），
  // 之前只在 Streamlit 端渲染，静态端整栏都看不到。文案统一放在 data.json
  // 的 toolset 里，两端读同一份，避免以后又各写一遍。
  function renderToolsetPanel() {
    const cfg = data.toolset || {};
    if (!cfg.title) return '<section class="main-panel"><div class="empty">栏目内容缺失。</div></section>';
    const points = (cfg.points || [])
      .map((point) => `<span class="toolset-point">${escapeHtml(point)}</span>`)
      .join('');
    const logo = escapeHtml(cfg.logo || '');
    const appUrl = sanitizeHttpUrl(cfg.appUrl || '');
    const repoUrl = sanitizeHttpUrl(cfg.repoUrl || '');
    return `
      <section class="main-panel">
        <div class="toolset-intro">
          <div class="toolset-top">
            ${logo ? `<img class="toolset-logo" src="${logo}" alt="QA Toolkit 徽标" loading="lazy" />` : ''}
            <div>
              <h2 class="toolset-title">${escapeHtml(cfg.title)}</h2>
              <p class="toolset-subtitle">${escapeHtml(cfg.subtitle || '')}</p>
            </div>
          </div>
          <p class="toolset-desc">${escapeHtml(cfg.description || '')}</p>
          <div class="toolset-points">${points}</div>
          <div class="toolset-actions">
            ${appUrl ? `<a class="toolset-btn toolset-btn-primary" href="${escapeHtml(appUrl)}" target="_blank" rel="noopener noreferrer">在线体验 ↗</a>` : ''}
            ${repoUrl ? `<a class="toolset-btn toolset-btn-secondary" href="${escapeHtml(repoUrl)}" target="_blank" rel="noopener noreferrer">查看源码与文档 ↗</a>` : ''}
          </div>
        </div>
      </section>
    `;
  }

  function renderWorkspacePanel() {
    state.workspaceSearch = state.workspaceSearch || '';
    const key = state.workspaceSearch.trim().toLowerCase();
    const matches = [];
    ['aiTools', 'prompts', 'skills', 'mcps', 'testTools', 'learningSites', 'openClaw'].forEach((section) => {
      (data[section] || []).forEach((item) => {
        if (!key || itemSearchText(item).includes(key)) matches.push({ section, item });
      });
    });
    const labels = matches.slice(0, 30).map((m) => `${m.section} · ${m.item.name}`);
    const favorites = state.workspace.favorites;
    const tagOptions = Array.from(new Set([...(state.workspace.tags || []), ...favorites.flatMap((r) => r.tags || [])]));

    const favoritesHtml = favorites.length
      ? favorites
          .map((ref, index) => {
            // #100: recipe chains show their toolchain; #101: decision records
            // show constraints/weights/ranking and offer config reuse.
            let detail = '';
            if (ref.kind === '配方链' && Array.isArray(ref.tools)) {
              detail =
                '<p class="panel-note">工具链：' +
                ref.tools.map((t) => escapeHtml(t.name)).join(' → ') +
                `</p><p class="panel-note">Prompt ${String(ref.prompt || '').length} 字 · 验收清单 ${((ref.checklist || []).length)} 项</p>`;
            }
            if (ref.kind === '决策记录' && ref.decision) {
              const d = ref.decision;
              const constraints = [d.open && '开源', d.api && 'API/SDK', d.chinese && '中文友好', d.free && '免费/试用', d.private && '私有部署']
                .filter(Boolean)
                .join('、');
              const ranking = (d.ranking || [])
                .map((row, i) => `${i + 1}. ${escapeHtml(row.name)}（${row.score} 分，${row.verdict}）`)
                .join('；');
              detail =
                `<p class="panel-note">任务：${escapeHtml(d.task || '未填写')} · 约束：${escapeHtml(constraints || '无硬约束')}</p>` +
                `<p class="panel-note">权重：${escapeHtml(Object.entries(d.weights || {}).map(([k, v]) => `${k}=${v}`).join('、'))}</p>` +
                `<p class="panel-note">排名：${ranking || '（空）'}</p>` +
                `<button class="panel-btn subtle" type="button" data-reuse-decision="${index}">复用配置到决策器</button>`;
            }
            return `
              <article class="panel-card workspace-item">
                <div>
                  <strong>${ref.url ? `<a href="${escapeHtml(sanitizeHttpUrl(ref.url))}" target="_blank" rel="noopener noreferrer">${escapeHtml(ref.name)}</a>` : escapeHtml(ref.name)}</strong>
                  <p class="panel-note">${escapeHtml(ref.section || '')} · ${escapeHtml(ref.kind || '')}</p>
                  <p class="panel-note">标签：${escapeHtml((ref.tags || []).join(' / ') || '无')}</p>
                  ${detail}
                </div>
                <button class="panel-btn subtle" type="button" data-remove-fav="${index}">移除</button>
              </article>
            `;
          })
          .join('')
      : '<div class="empty">还没有收藏。先在上方搜索并加入，或在配方/决策器里收藏。</div>';

    return `
      <section class="main-panel">
        <div class="toolboard">
          <div class="panel-intro">
            <h2>我的工作台</h2>
            <p>收藏、打标签、导出清单——不登录、不上传，数据保存在本机浏览器。</p>
          </div>
          <div class="decision-controls">
            <label>全站搜索并收藏
              <input data-workspace-search value="${escapeHtml(state.workspaceSearch)}" placeholder="输入工具名或关键词" />
            </label>
            <label>选择条目
              <select data-workspace-choice>${labels.length ? labels.map((label) => `<option value="${escapeHtml(label)}">${escapeHtml(label)}</option>`).join('') : '<option value="">（无匹配）</option>'}</select>
            </label>
            <button class="panel-btn" type="button" data-add-fav>加入收藏</button>
            <label>新增自定义标签
              <input data-workspace-tag placeholder="例如：本季度选型" />
            </label>
            <button class="panel-btn subtle" type="button" data-add-tag>添加标签</button>
          </div>
          <div class="meta-row"><span>已收藏 ${favorites.length} 项</span><span>可选标签：${escapeHtml(tagOptions.join(' / ') || '无')}</span></div>
          <div class="panel-grid workspace-grid">${favoritesHtml}</div>
          <div class="decision-actions">
            <button class="panel-btn" type="button" data-export-ws="json">导出 JSON</button>
            <button class="panel-btn" type="button" data-export-ws="md">导出 Markdown</button>
            <label class="panel-btn file-label">导入 JSON<input type="file" accept="application/json,.json" data-import-ws /></label>
          </div>
        </div>
      </section>
    `;
  }

  let renderedTab = null;

  function siteTotal() {
    const keys = ['aiTools', 'prompts', 'skills', 'mcps', 'testTools', 'learningSites', 'openClaw'];
    return keys.reduce((sum, key) => sum + ((data[key] || []).length || 0), 0);
  }

  function render() {
    // Switching tabs (or full re-render into a different tab) resets pagination
    // but deliberately KEEPS the search keyword (#93): switching columns no
    // longer throws away what the user typed.
    if (renderedTab !== state.activeTab) {
      state.shown = PAGE_SIZE;
      renderedTab = state.activeTab;
    }
    const special =
      state.activeTab === '场景配方'
        ? renderRecipesPanel()
        : state.activeTab === '选型决策器'
        ? renderDecisionPanel()
        : state.activeTab === '我的工作台'
        ? renderWorkspacePanel()
        : state.activeTab === '测试工程师常用工具集'
        ? renderToolsetPanel()
        : null;
    const isAnnouncement = state.activeTab === '公告';
    const payload = getTabPayload(state.activeTab);
    const searched = filterByKeyword(payload.items, state.search);
    const countMap = payload.categories.length
      ? categoryCountMap(searched, payload.categories)
      : { 全部: searched.length };
    const hasCategorySidebar = !isAnnouncement && !special && payload.categories.length > 0;
    const shellClass = hasCategorySidebar || isAnnouncement ? 'content-shell' : 'content-shell single';
    const results = isAnnouncement ? null : resultsHtml(payload, true);

    app.innerHTML = `
      <header class="hero">
        <h1>${escapeHtml((data.siteMeta && data.siteMeta.title) || '资源导航')}</h1>
        <p>${escapeHtml((data.siteMeta && data.siteMeta.subtitle) || '')}</p>
        <p class="hero-total">共收录 ${siteTotal()} 个资源 · 每周自动巡检链接</p>
      </header>
      ${renderTabs()}
      <section class="${shellClass}" id="main-panel" role="tabpanel" aria-label="${escapeHtml(state.activeTab)}">
        ${
          isAnnouncement
            ? renderAnnouncementSidebar()
            : hasCategorySidebar
            ? renderCategorySidebar(payload, countMap)
            : ''
        }
        ${
          special
            ? special
            : isAnnouncement
            ? renderAnnouncementPanel()
            : `<section class="main-panel">
                <div class="toolboard">
                  ${renderFilters(payload, countMap)}
                  <div class="meta-row" data-meta aria-live="polite">${renderMeta(results.count, results.total)}</div>
                  <div data-results>${results.html}</div>
                </div>
              </section>`
        }
      </section>
    `;
  }

  // Update only the result area and counters. The search input is deliberately
  // left in place so an in-progress IME composition and the caret survive.
  // Filter refreshes render without the entrance animation (#91).
  function refreshResults() {
    const payload = getTabPayload(state.activeTab);
    const searched = filterByKeyword(payload.items, state.search);
    const countMap = payload.categories.length
      ? categoryCountMap(searched, payload.categories)
      : { 全部: searched.length };
    const selected = selectedCategory(state.activeTab);
    const results = resultsHtml(payload, false);

    const resultsHost = app.querySelector('[data-results]');
    if (resultsHost) resultsHost.innerHTML = results.html;

    const meta = app.querySelector('[data-meta]');
    if (meta) meta.innerHTML = renderMeta(results.count, results.total);

    const side = app.querySelector('[data-side-list]');
    if (side) side.innerHTML = categoryButtons(payload.categories, countMap, selected, 'side-item', true);

    const chips = app.querySelector('[data-category-row]');
    if (chips) chips.innerHTML = categoryButtons(payload.categories, countMap, selected, 'category-chip', true);

    const clearBtn = app.querySelector('[data-clear]');
    if (clearBtn) clearBtn.hidden = !state.search;

    const input = app.querySelector('[data-search-input]');
    if (input && input.value !== state.search) input.value = state.search;
  }

  function closeFilterDrawer() {
    const drawer = app.querySelector('[data-filter-drawer]');
    const overlay = app.querySelector('[data-drawer-overlay]');
    if (drawer) drawer.classList.remove('open');
    if (overlay) overlay.hidden = true;
  }

  function cancelScheduledSearchRender() {
    if (searchRenderTimer) {
      window.clearTimeout(searchRenderTimer);
      searchRenderTimer = null;
    }
  }

  // #88: full re-renders reset focus to <body>. Capture a selector for the
  // active control before render(), then restore focus afterwards.
  function focusSelectorOf(element) {
    if (!element || !element.matches) return null;
    if (element.matches('[data-tab]')) return `[data-tab="${element.getAttribute('data-tab')}"]`;
    if (element.matches('[data-ann]')) return `[data-ann="${element.getAttribute('data-ann')}"]`;
    if (element.matches('[data-filter-toggle]')) return '[data-filter-toggle]';
    if (element.matches('[data-load-more]')) return '[data-load-more]';
    return null;
  }

  function renderWithFocusRestore() {
    const restoreTo = focusSelectorOf(document.activeElement);
    render();
    if (restoreTo) {
      const next = app.querySelector(restoreTo);
      if (next) next.focus();
    }
  }

  app.addEventListener('click', (event) => {
    // #103: card-level feedback entry. The whole card is an <a>, so cancel
    // navigation before anything else handles the click.
    const cardFix = event.target.closest('[data-card-fix]');
    if (cardFix) {
      event.preventDefault();
      const name = cardFix.getAttribute('data-card-fix') || '';
      const card = cardFix.closest('.card');
      const link = card && card.getAttribute('href');
      const params = new URLSearchParams();
      params.set('template', 'data-feedback.yml');
      params.set('title', `[纠错] ${name}`);
      params.set('name', name);
      params.set('url', link || '');
      window.open('https://github.com/LUCAS-LYX025/aitool-remix/issues/new?' + params.toString(), '_blank', 'noopener');
      return;
    }

    const tabBtn = event.target.closest('[data-tab]');
    if (tabBtn) {
      cancelScheduledSearchRender();
      state.activeTab = tabBtn.getAttribute('data-tab');
      // #93: keep the search keyword across tabs.
      state.shown = PAGE_SIZE;
      closeFilterDrawer();
      renderWithFocusRestore();
      return;
    }

    const drawerToggle = event.target.closest('[data-filter-toggle]');
    if (drawerToggle) {
      const drawer = app.querySelector('[data-filter-drawer]');
      const overlay = app.querySelector('[data-drawer-overlay]');
      if (drawer) drawer.classList.toggle('open');
      if (overlay) overlay.hidden = !(drawer && drawer.classList.contains('open'));
      return;
    }

    const drawerOverlay = event.target.closest('[data-drawer-overlay]');
    if (drawerOverlay) {
      closeFilterDrawer();
      return;
    }

    const categoryBtn = event.target.closest('[data-category]');
    if (categoryBtn) {
      cancelScheduledSearchRender();
      state['category_' + state.activeTab] = categoryBtn.getAttribute('data-category') || '全部';
      state.shown = PAGE_SIZE;
      closeFilterDrawer();
      if (state.activeTab === '场景配方') render();
      else refreshResults();
      return;
    }

    const loadMore = event.target.closest('[data-load-more]');
    if (loadMore) {
      state.shown += PAGE_SIZE;
      refreshResults();
      return;
    }

    // #93: empty state offers a one-click reset of search + category.
    const clearEmpty = event.target.closest('[data-clear-empty]');
    if (clearEmpty) {
      cancelScheduledSearchRender();
      state.search = '';
      state['category_' + state.activeTab] = '全部';
      state.shown = PAGE_SIZE;
      refreshResults();
      return;
    }

    const annBtn = event.target.closest('[data-ann]');
    if (annBtn) {
      cancelScheduledSearchRender();
      state.activeAnnouncement = annBtn.getAttribute('data-ann') || state.activeAnnouncement;
      renderWithFocusRestore();
      return;
    }

    const recipeFav = event.target.closest('[data-fav-recipe]');
    if (recipeFav) {
      const id = recipeFav.getAttribute('data-fav-recipe') || 'recipe';
      const recipe = (data.recipes || []).find((r) => r.id === id);
      if (recipe) {
        const key = '配方:场景配方:' + recipe.scene;
        if (!state.workspace.favorites.some((f) => f.key === key)) {
          state.workspace.favorites.push({
            key: key,
            kind: '配方',
            section: '场景配方',
            name: recipe.scene,
            url: '',
            tags: recipe.tags || []
          });
          saveWorkspace();
        } else {
          window.alert('该配方已在工作台中。');
        }
        render();
      }
      return;
    }

    // #100: one click saves the whole toolchain + prompt + checklist as a
    // single workspace entry. Idempotent by key.
    const recipeChain = event.target.closest('[data-add-recipe-chain]');
    if (recipeChain) {
      const id = recipeChain.getAttribute('data-add-recipe-chain') || 'recipe';
      const recipe = (data.recipes || []).find((r) => r.id === id);
      if (recipe) {
        const key = '配方链:场景配方:' + recipe.scene;
        if (state.workspace.favorites.some((f) => f.key === key)) {
          window.alert('整套方案已加入工作台，无需重复添加。');
        } else {
          state.workspace.favorites.push({
            key: key,
            kind: '配方链',
            section: '场景配方',
            name: recipe.scene,
            url: '',
            tags: recipe.tags || [],
            tools: (recipe.tools || []).map((toolName) => {
              const found = findItemByName(toolName);
              return { name: toolName, url: found ? found.item.url || '' : '' };
            }),
            prompt: recipe.prompt || '',
            checklist: recipe.checklist || []
          });
          saveWorkspace();
          window.alert('整套工具链 + Prompt + 验收清单已加入工作台。');
        }
        render();
      }
      return;
    }

    const decisionRun = event.target.closest('[data-decision-run]');
    if (decisionRun) {
      const value = (selector) => app.querySelector(selector);
      state.decision = {
        section: value('[data-decision-section]') ? value('[data-decision-section]').value : '全部',
        task: value('[data-decision-task]') ? value('[data-decision-task]').value : '',
        open: Boolean(value('[data-decision-open]') && value('[data-decision-open]').checked),
        api: Boolean(value('[data-decision-api]') && value('[data-decision-api]').checked),
        chinese: Boolean(value('[data-decision-chinese]') && value('[data-decision-chinese]').checked),
        free: Boolean(value('[data-decision-free]') && value('[data-decision-free]').checked),
        private: Boolean(value('[data-decision-private]') && value('[data-decision-private]').checked),
        weights: state.decision.weights
      };
      app.querySelectorAll('[data-decision-weight]').forEach((select) => {
        state.decision.weights[select.getAttribute('data-decision-weight')] = Number(select.value);
      });
      render();
      return;
    }

    const decisionFav = event.target.closest('[data-fav-decision]');
    if (decisionFav) {
      // Reuse the exact same filtered + ranked list the table shows, so the
      // "top pick" that gets favorited always matches the first table row.
      const top = decisionScored(state.decision)[0];
      if (top) {
        const key = '选型:' + top.tab + ':' + top.item.name;
        if (!state.workspace.favorites.some((f) => f.key === key)) {
          state.workspace.favorites.push({
            key: key,
            kind: '选型',
            section: top.tab,
            name: top.item.name,
            url: top.item.url || '',
            tags: state.decision.task.trim() ? [state.decision.task.trim()] : []
          });
          saveWorkspace();
          render();
        } else {
          window.alert('该首选方案已在工作台中。');
        }
      }
      return;
    }

    // #101: persist the whole decision — constraints, weights, ranking and
    // verdict — as a reusable workspace record. Reads the CURRENT control
    // values (not the last-run config) so a user can save without clicking
    // 生成推荐 first.
    const saveDecision = event.target.closest('[data-save-decision]');
    if (saveDecision) {
      const value = (selector) => app.querySelector(selector);
      const cfg = {
        section: value('[data-decision-section]') ? value('[data-decision-section]').value : '全部',
        task: value('[data-decision-task]') ? value('[data-decision-task]').value : '',
        open: Boolean(value('[data-decision-open]') && value('[data-decision-open]').checked),
        api: Boolean(value('[data-decision-api]') && value('[data-decision-api]').checked),
        chinese: Boolean(value('[data-decision-chinese]') && value('[data-decision-chinese]').checked),
        free: Boolean(value('[data-decision-free]') && value('[data-decision-free]').checked),
        private: Boolean(value('[data-decision-private]') && value('[data-decision-private]').checked),
        weights: { ...state.decision.weights }
      };
      app.querySelectorAll('[data-decision-weight]').forEach((select) => {
        cfg.weights[select.getAttribute('data-decision-weight')] = Number(select.value);
      });
      const ranked = decisionScored(cfg).slice(0, 5);
      if (!ranked.length) {
        window.alert('没有满足硬约束的候选，先放宽条件再保存。');
        return;
      }
      const stamp = new Date().toLocaleString('zh-CN', { hour12: false });
      const nameText = '决策：' + (cfg.task.trim() || '未命名场景') + ' · ' + stamp;
      state.workspace.favorites.push({
        key: '决策记录:' + nameText,
        kind: '决策记录',
        section: '选型决策器',
        name: nameText,
        url: '',
        tags: cfg.task.trim() ? [cfg.task.trim()] : [],
        decision: {
          section: cfg.section,
          task: cfg.task,
          open: cfg.open,
          api: cfg.api,
          chinese: cfg.chinese,
          free: cfg.free,
          private: cfg.private,
          weights: { ...cfg.weights },
          ranking: ranked.map((row) => ({
            name: row.item.name,
            tab: row.tab,
            score: row.score,
            verdict: decisionVerdict(row.score)
          }))
        }
      });
      saveWorkspace();
      render();
      return;
    }

    // #101: load a saved decision back into the decision maker.
    const reuseDecision = event.target.closest('[data-reuse-decision]');
    if (reuseDecision) {
      const index = Number(reuseDecision.getAttribute('data-reuse-decision'));
      const record = Number.isInteger(index) ? state.workspace.favorites[index] : null;
      if (record && record.decision) {
        const d = record.decision;
        state.decision = {
          section: d.section || '全部',
          task: d.task || '',
          open: Boolean(d.open),
          api: Boolean(d.api),
          chinese: Boolean(d.chinese),
          free: Boolean(d.free),
          private: Boolean(d.private),
          weights: { price: 3, openSource: 3, api: 3, chinese: 3, scenario: 4, maintenance: 2, ...(d.weights || {}) }
        };
        state.activeTab = '选型决策器';
        renderedTab = null;
        render();
        return;
      }
    }

    const addFav = event.target.closest('[data-add-fav]');
    if (addFav) {
      const select = app.querySelector('[data-workspace-choice]');
      const choice = select ? select.value : '';
      if (!choice) return;
      const separator = choice.indexOf(' · ');
      const section = choice.slice(0, separator);
      const name = choice.slice(separator + 3);
      const found = findItemByName(name);
      const key = '工具:' + section + ':' + name;
      if (state.workspace.favorites.some((f) => f.key === key)) {
        window.alert('该条目已在工作台中。');
        return;
      }
      state.workspace.favorites.push({
        key: key,
        kind: '工具',
        section: section,
        name: name,
        url: found ? found.item.url || '' : '',
        tags: []
      });
      saveWorkspace();
      render();
      return;
    }

    const addTag = event.target.closest('[data-add-tag]');
    if (addTag) {
      const input = app.querySelector('[data-workspace-tag]');
      const tag = input ? input.value.trim() : '';
      if (tag && !state.workspace.tags.includes(tag)) state.workspace.tags.push(tag);
      saveWorkspace();
      render();
      return;
    }

    const removeFav = event.target.closest('[data-remove-fav]');
    if (removeFav) {
      const index = Number(removeFav.getAttribute('data-remove-fav'));
      if (Number.isInteger(index)) state.workspace.favorites.splice(index, 1);
      saveWorkspace();
      render();
      return;
    }

    const exportBtn = event.target.closest('[data-export-ws]');
    if (exportBtn) {
      const kind = exportBtn.getAttribute('data-export-ws');
      if (kind === 'json') {
        downloadText('aitool-remix-workspace.json', JSON.stringify(state.workspace, null, 2), 'application/json');
      } else {
        downloadText('aitool-remix-workspace.md', workspaceMarkdown(), 'text/markdown;charset=utf-8');
      }
      return;
    }

    const clearBtn = event.target.closest('[data-clear]');
    if (clearBtn) {
      cancelScheduledSearchRender();
      state.search = '';
      state.shown = PAGE_SIZE;
      const input = app.querySelector('[data-search-input]');
      if (input) {
        input.value = '';
        input.focus();
      }
      refreshResults();
    }
  });

  // #88: ArrowLeft / ArrowRight / Home / End move focus and activation across
  // the tab bar without leaving the keyboard.
  app.addEventListener('keydown', (event) => {
    const tabBtn = event.target.closest ? event.target.closest('[data-tab]') : null;
    if (!tabBtn) return;
    const tabs = Array.from(app.querySelectorAll('[data-tab]'));
    const current = tabs.indexOf(tabBtn);
    let next = -1;
    if (event.key === 'ArrowRight') next = (current + 1) % tabs.length;
    else if (event.key === 'ArrowLeft') next = (current - 1 + tabs.length) % tabs.length;
    else if (event.key === 'Home') next = 0;
    else if (event.key === 'End') next = tabs.length - 1;
    else return;
    event.preventDefault();
    const target = tabs[next];
    if (target) {
      target.focus();
      target.click();
    }
  });

  // CJK input methods fire `input` on every pinyin keystroke; re-rendering then
  // destroys the composition. Track composition and refresh only after commit.
  app.addEventListener(
    'compositionstart',
    (event) => {
      if (!event.target.matches || !event.target.matches('[data-search-input]')) return;
      composing = true;
      cancelScheduledSearchRender();
    },
    true
  );

  app.addEventListener(
    'compositionend',
    (event) => {
      if (!event.target.matches || !event.target.matches('[data-search-input]')) return;
      composing = false;
      state.search = event.target.value || '';
      state.shown = PAGE_SIZE;
      refreshResults();
    },
    true
  );

  app.addEventListener('input', (event) => {
    const input = event.target;
    if (!input.matches || !input.matches('[data-search-input]')) return;
    if (input.value !== state.search) state.shown = PAGE_SIZE;
    state.search = input.value || '';
    if (composing) return;
    cancelScheduledSearchRender();
    searchRenderTimer = window.setTimeout(() => {
      searchRenderTimer = null;
      refreshResults();
    }, 120);
  });

  let panelSearchTimer = null;
  app.addEventListener('input', (event) => {
    const input = event.target;
    if (!input.matches || input.isComposing) return;
    if (input.matches('[data-recipe-search]')) state.recipeSearch = input.value || '';
    else if (input.matches('[data-workspace-search]')) state.workspaceSearch = input.value || '';
    else return;
    window.clearTimeout(panelSearchTimer);
    panelSearchTimer = window.setTimeout(() => {
      panelSearchTimer = null;
      const active = document.activeElement;
      const wasTyping = active && active.matches && (active.matches('[data-recipe-search]') || active.matches('[data-workspace-search]'));
      const caret = wasTyping && typeof active.selectionStart === 'number' ? active.selectionStart : 0;
      render();
      if (wasTyping) {
        const next = app.querySelector(state.activeTab === '场景配方' ? '[data-recipe-search]' : '[data-workspace-search]');
        if (next) {
          next.focus();
          next.setSelectionRange(caret, caret);
        }
      }
    }, 180);
  });

  app.addEventListener('change', (event) => {
    const input = event.target;
    if (!input.matches || !input.matches('[data-import-ws]')) return;
    const file = input.files && input.files[0];
    if (!file) return;
    const reader = new FileReader();
    reader.onload = () => {
      try {
        const parsed = JSON.parse(String(reader.result || ''));
        if (parsed && Array.isArray(parsed.favorites)) {
          state.workspace = { favorites: parsed.favorites, tags: Array.isArray(parsed.tags) ? parsed.tags : [] };
          saveWorkspace();
          render();
        }
      } catch (error) {
        window.alert('导入失败：JSON 格式不正确');
      }
    };
    reader.readAsText(file);
  });

  // Link-health snapshot is generated weekly by GitHub Actions. Loading it
  // after first paint keeps the page usable when the file is absent/blocked.
  if (typeof fetch === 'function') {
    fetch('link-status.json')
      .then((response) => (response.ok ? response.json() : null))
      .then((snapshot) => {
        if (snapshot && snapshot.failed && typeof snapshot.failed === 'object') {
          linkStatus.failed = snapshot.failed;
          linkStatus.checkedAt = String(snapshot.checkedAt || '');
          render();
        }
      })
      .catch(() => {});
  }

  // #117: read-only hook so the frontend test suite can assert that the JS
  // scorer produces the exact same metrics as the Python renderer for the
  // shared fixture set. Does not alter page behaviour.
  window.__decisionTest = {
    metrics: decisionMetrics,
    score: decisionScore
  };

  render();
})();
