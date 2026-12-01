(function () {
  const data = window.APP_DATA || {};
  const app = document.getElementById('app');

  if (!app) return;

  const CATEGORY_TABS = ['AI工具', '软件测试工具', 'OpenClaw'];
  const state = {
    activeTab: (data.tabs && data.tabs[0]) || 'AI工具',
    search: '',
    activeAnnouncement:
      (data.announcement && data.announcement.sections && data.announcement.sections[0] && data.announcement.sections[0].id) ||
      'knowledgePlanet'
  };
  CATEGORY_TABS.forEach((tab) => {
    state['category_' + tab] = state['category_' + tab] || '全部';
  });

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
    if (tab === 'AI工具') return { items: data.aiTools || [], categories: data.aiCategories || [] };
    if (tab === 'Prompt') return { items: data.prompts || [], categories: data.promptCategories || [] };
    if (tab === 'Skill') return { items: data.skills || [], categories: data.skillCategories || [] };
    if (tab === 'MCP') return { items: data.mcps || [], categories: data.mcpCategories || [] };
    if (tab === 'OpenClaw') return { items: data.openClaw || [], categories: data.openClawCategories || [] };
    if (tab === '软件测试工具') return { items: data.testTools || [], categories: data.testCategories || [] };
    if (tab === '软件测试学习网站') return { items: data.learningSites || [], categories: data.learningSitesCategories || [] };
    return { items: [], categories: [] };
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
      <div class="tab-bar">
        ${tabs
          .map(
            (tab) => `
          <button class="tab-btn ${tab === state.activeTab ? 'active' : ''}" data-tab="${escapeHtml(tab)}">${escapeHtml(tab)}</button>
        `
          )
          .join('')}
      </div>
    `;
  }

  function categoryButtons(categories, countMap, selected, className, withAll) {
    const entries = withAll ? ['全部'].concat(categories) : categories;
    return entries
      .map((category) => {
        const count = countMap[category] || 0;
        return (
          `<button class="${className} ${selected === category ? 'active' : ''}" data-category="${escapeHtml(category)}">` +
          `${escapeHtml(category)} (${count})` +
          `</button>`
        );
      })
      .join('');
  }

  function renderCategorySidebar(payload, countMap) {
    const selected = selectedCategory(state.activeTab);
    return `
      <aside class="sidebar">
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
    const selected = selectedCategory(state.activeTab);
    return `
      <div class="filters">
        <div class="search-wrap">
          <input
            class="search-input"
            data-search-input
            autocomplete="off"
            value="${escapeHtml(state.search)}"
            placeholder="搜索名称、描述或标签"
          />
          <button class="search-clear" type="button" data-clear aria-label="清除搜索" ${state.search ? '' : 'hidden'}>×</button>
        </div>
        ${
          payload.categories.length
            ? `<div class="category-row" data-category-row>
                ${categoryButtons(payload.categories, countMap, selected, 'category-chip', true)}
              </div>`
            : ''
        }
      </div>
    `;
  }

  function renderCard(item, index) {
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

    // A real <a> keeps cards keyboard reachable and lets the browser open a new
    // tab (no window.open popup-blocker surprises). Invalid URLs stay inert.
    const tag = safeUrl ? 'a' : 'article';
    const hrefAttr = safeUrl ? ` href="${escapeHtml(safeUrl)}" target="_blank" rel="noopener noreferrer"` : '';

    return `
      <${tag} class="card"${hrefAttr} style="--delay:${Math.min(index, 16) * 35}ms">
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
        ${
          tags.length
            ? `<div class="tag-row">${tags.map((tagText) => `<span class="tag">${escapeHtml(tagText)}</span>`).join('')}</div>`
            : ''
        }
        <div class="card-foot">
          ${category}
          <span class="open-hint">打开站点</span>
        </div>
      </${tag}>
    `;
  }

  function renderMeta(count, total) {
    return `<span>当前栏目：${escapeHtml(state.activeTab)}</span><span>结果：${count} / ${total}</span>`;
  }

  function resultsHtml(payload) {
    const filtered = filterItems(payload.items, state.search, selectedCategory(state.activeTab));
    const body = filtered.length
      ? `<div class="grid">${filtered.map((item, index) => renderCard(item, index)).join('')}</div>`
      : '<div class="empty">没有匹配项，试试更短关键词或切换分类。</div>';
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

  function render() {
    const isAnnouncement = state.activeTab === '公告';
    const payload = getTabPayload(state.activeTab);
    const searched = filterByKeyword(payload.items, state.search);
    const countMap = payload.categories.length
      ? categoryCountMap(searched, payload.categories)
      : { 全部: searched.length };
    const hasCategorySidebar = !isAnnouncement && payload.categories.length > 0;
    const shellClass = hasCategorySidebar || isAnnouncement ? 'content-shell' : 'content-shell single';
    const results = isAnnouncement ? null : resultsHtml(payload);

    app.innerHTML = `
      <header class="hero">
        <h1>${escapeHtml((data.siteMeta && data.siteMeta.title) || '资源导航')}</h1>
        <p>${escapeHtml((data.siteMeta && data.siteMeta.subtitle) || '')}</p>
      </header>
      ${renderTabs()}
      <section class="${shellClass}">
        ${
          isAnnouncement
            ? renderAnnouncementSidebar()
            : hasCategorySidebar
            ? renderCategorySidebar(payload, countMap)
            : ''
        }
        ${
          isAnnouncement
            ? renderAnnouncementPanel()
            : `<section class="main-panel">
                <div class="toolboard">
                  ${renderFilters(payload, countMap)}
                  <div class="meta-row" data-meta>${renderMeta(results.count, results.total)}</div>
                  <div data-results>${results.html}</div>
                </div>
              </section>`
        }
      </section>
    `;
  }

  // Update only the result area and counters. The search input is deliberately
  // left in place so an in-progress IME composition and the caret survive.
  function refreshResults() {
    const payload = getTabPayload(state.activeTab);
    const searched = filterByKeyword(payload.items, state.search);
    const countMap = payload.categories.length
      ? categoryCountMap(searched, payload.categories)
      : { 全部: searched.length };
    const selected = selectedCategory(state.activeTab);
    const results = resultsHtml(payload);

    const resultsHost = app.querySelector('[data-results]');
    if (resultsHost) resultsHost.innerHTML = results.html;

    const meta = app.querySelector('[data-meta]');
    if (meta) meta.innerHTML = renderMeta(results.count, results.total);

    const chips = app.querySelector('[data-category-row]');
    if (chips) chips.innerHTML = categoryButtons(payload.categories, countMap, selected, 'category-chip', true);

    const side = app.querySelector('[data-side-list]');
    if (side) side.innerHTML = categoryButtons(payload.categories, countMap, selected, 'side-item', true);

    const clearBtn = app.querySelector('[data-clear]');
    if (clearBtn) clearBtn.hidden = !state.search;

    const input = app.querySelector('[data-search-input]');
    if (input && input.value !== state.search) input.value = state.search;
  }

  function cancelScheduledSearchRender() {
    if (searchRenderTimer) {
      window.clearTimeout(searchRenderTimer);
      searchRenderTimer = null;
    }
  }

  app.addEventListener('click', (event) => {
    const tabBtn = event.target.closest('[data-tab]');
    if (tabBtn) {
      cancelScheduledSearchRender();
      state.activeTab = tabBtn.getAttribute('data-tab');
      state.search = '';
      render();
      return;
    }

    const categoryBtn = event.target.closest('[data-category]');
    if (categoryBtn) {
      cancelScheduledSearchRender();
      state['category_' + state.activeTab] = categoryBtn.getAttribute('data-category') || '全部';
      refreshResults();
      return;
    }

    const annBtn = event.target.closest('[data-ann]');
    if (annBtn) {
      cancelScheduledSearchRender();
      state.activeAnnouncement = annBtn.getAttribute('data-ann') || state.activeAnnouncement;
      render();
      return;
    }

    const clearBtn = event.target.closest('[data-clear]');
    if (clearBtn) {
      cancelScheduledSearchRender();
      state.search = '';
      const input = app.querySelector('[data-search-input]');
      if (input) {
        input.value = '';
        input.focus();
      }
      refreshResults();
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
      refreshResults();
    },
    true
  );

  app.addEventListener('input', (event) => {
    const input = event.target;
    if (!input.matches || !input.matches('[data-search-input]')) return;
    state.search = input.value || '';
    if (composing) return;
    cancelScheduledSearchRender();
    searchRenderTimer = window.setTimeout(() => {
      searchRenderTimer = null;
      refreshResults();
    }, 120);
  });

  render();
})();
