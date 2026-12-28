(function () {
  const data = window.APP_DATA || {};
  const app = document.getElementById('app');

  if (!app) return;

  const CATEGORY_TABS = ['AI资源库', '技术资源库', '方案中心'];
  // #240: 静态站自己渲染「前线快报」。载荷来自 news.js（scripts/build_static_news.py
  // 从 news_seed.json 裁出），不再外链 Streamlit 专页——那个域名国内被污染。
  const NEWS_TAB = (data.tabs || []).find((t) => String(t).indexOf('快报') !== -1) || '';
  // #240: news.js 有近 1MB，国内慢网下同步加载会把整站首屏拖死，所以改成 async：
  // 这里按需读取，载荷到齐后由 'news-ready' 事件触发重渲染。
  const NEWS_EMPTY = { events: [], sources: [], total: 0, updated_ts: 0 };
  function newsData() {
    const payload = window.APP_NEWS;
    return payload && Array.isArray(payload.events) ? payload : NEWS_EMPTY;
  }
  // #247: 快报快照时间统一格式化，hero 与刷新 toast 共用同一口径。
  function newsStamp(ts) {
    if (!ts) return '—';
    const dt = new Date(Number(ts) * 1000);
    const pad = (n) => String(n).padStart(2, '0');
    return `${dt.getMonth() + 1}月${dt.getDate()}日 ${pad(dt.getHours())}:${pad(dt.getMinutes())}`;
  }
  const NEWS_PAGE = 30;
  // #246: 每日快讯分页与 Streamlit 端一致（NEWS_DIGEST_PAGE_SIZE = 20）
  const NEWS_DIGEST_PAGE_SIZE = 20;
  // #169: 站点门面是 AI资源库。tab 列表里排第一的是实时快报（静态端没有服务端
  // 抓取），所以它不能当默认落地页；配置缺失时才退回列表首项。
  const DEFAULT_TAB = 'AI资源库';
  function defaultTab() {
    const tabs = data.tabs || [];
    return tabs.indexOf(DEFAULT_TAB) !== -1 ? DEFAULT_TAB : tabs[0] || DEFAULT_TAB;
  }
  const WORKSPACE_KEY = 'aitool-remix-workspace-v1';
  // #202: 场景配方执行进度（验收清单勾选）持久化，key 带版本号便于将来迁移。
  const RECIPE_PROGRESS_KEY = 'aitool-remix-recipe-progress-v1';
  // Issue #86: 768 cards in one shot meant ~11.7k DOM nodes and a 57k px page.
  // Issue #141: reference-site layout shows one row (6 cards) per board, with
  // an in-place 查看更多 toggle. Keep this constant for backwards compatibility
  // (tests and state.shown) but render sections with SECTION_PREVIEW_COUNT.
  const PAGE_SIZE = 60;
  const SECTION_PREVIEW_COUNT = 20;
  // #147/#188/#190: 「最新收录」板块已下线；热门工具按小时轮换一批 12 个（两行），
  // 池子仍来自 data.json 的「热门」标签；热点 Skill 与它上下堆叠共用一个热门
  // 板块，Skill 已并进 AI资源库 的 Skill 分类。
  const SECTION_DEFS = [{ key: 'hot', title: '热门工具', icon: 'hot' }];
  const HOT_ROW_COUNT = 12;
  const HOT_ROTATE_SECONDS = 3600;
  function hotRotationBatch(items, nowMs) {
    const pool = items || [];
    if (!pool.length) return { items: [], refreshedAt: '' };
    const bucket = Math.floor(nowMs / 1000 / HOT_ROTATE_SECONDS);
    const start = (bucket * HOT_ROW_COUNT) % pool.length;
    const count = Math.min(HOT_ROW_COUNT, pool.length);
    const batch = [];
    for (let i = 0; i < count; i++) batch.push(pool[(start + i) % pool.length]);
    // +8 与 Python 端的 Asia/Shanghai 标签对齐（epoch 桶，不用本地午夜）。
    const win = new Date(bucket * HOT_ROTATE_SECONDS * 1000 + 8 * 3600 * 1000);
    const iso = win.toISOString();
    return { items: batch, refreshedAt: iso.slice(0, 16).replace('T', ' ') };
  }
  // #156: 参考 ai-bot.cn 的聚合搜索——上方一行 5 个分组标签，点标签切换下方
  // 那组「搜索目标」；选中目标后在搜索框回车，用它的 URL 模板跳过去搜。
  // 配置只写在 data.json，静态包由 build_static_data.py 导出，避免双端漂移。
  const SEARCH_GROUPS =
    data.searchGroups && data.searchGroups.length
      ? data.searchGroups
      : [{ id: 'common', label: '常用', targets: [{ id: 'site', label: '站内', url: '', placeholder: '站内工具搜索' }] }];
  const ENGINE_KEY = 'aitool-search-engine';
  const GROUP_KEY = 'aitool-search-group';

  function currentGroup() {
    return SEARCH_GROUPS.find((g) => g.id === state.searchGroup) || SEARCH_GROUPS[0];
  }

  function currentTarget() {
    const targets = currentGroup().targets || [];
    return targets.find((t) => t.id === state.searchEngine) || targets[0] || { url: '' };
  }
  const linkStatus = { checkedAt: '', failed: {} };
  const SIDEBAR_KEY = 'aitool-sidebar-collapsed';
  const SUBTREE_KEY = 'aitool-sidebar-subtrees';

  function loadSubtreeOpen() {
    try {
      const raw = window.localStorage.getItem(SUBTREE_KEY);
      const parsed = raw ? JSON.parse(raw) : {};
      return parsed && typeof parsed === 'object' && !Array.isArray(parsed) ? parsed : {};
    } catch (error) {
      return {};
    }
  }

  function saveSubtreeOpen(map) {
    try {
      window.localStorage.setItem(SUBTREE_KEY, JSON.stringify(map));
    } catch (error) {
      /* private mode — in-memory state still works */
    }
  }

  function loadSidebarCollapsed() {
    try {
      return window.localStorage.getItem(SIDEBAR_KEY) === '1';
    } catch (error) {
      return false;
    }
  }

  function saveSidebarCollapsed(collapsed) {
    try {
      window.localStorage.setItem(SIDEBAR_KEY, collapsed ? '1' : '0');
    } catch (error) {
      /* private mode / storage disabled — in-memory state still works */
    }
  }

  function applySidebarState() {
    document.body.classList.toggle('sidebar-collapsed', state.sidebarCollapsed);
  }

  function loadSearchGroup() {
    try {
      const saved = window.localStorage.getItem(GROUP_KEY) || '';
      return SEARCH_GROUPS.some((g) => g.id === saved) ? saved : SEARCH_GROUPS[0].id;
    } catch (error) {
      return SEARCH_GROUPS[0].id;
    }
  }

  function saveSearchGroup(group) {
    try {
      window.localStorage.setItem(GROUP_KEY, group);
    } catch (error) {
      /* private mode — in-memory state still works */
    }
  }

  function loadSearchEngine() {
    const group = SEARCH_GROUPS.find((g) => g.id === loadSearchGroup()) || SEARCH_GROUPS[0];
    const targets = group.targets || [];
    const fallback = (targets[0] && targets[0].id) || 'site';
    try {
      const saved = window.localStorage.getItem(ENGINE_KEY) || '';
      return targets.some((t) => t.id === saved) ? saved : fallback;
    } catch (error) {
      return fallback;
    }
  }

  function saveSearchEngine(engine) {
    try {
      window.localStorage.setItem(ENGINE_KEY, engine);
    } catch (error) {
      /* private mode — in-memory state still works */
    }
  }

  const state = {
    activeTab: defaultTab(),
    sidebarCollapsed: loadSidebarCollapsed(),
    searchGroup: loadSearchGroup(),
    searchEngine: loadSearchEngine(),
    search: '',
    shown: PAGE_SIZE,
    // #157: 侧栏每个分类的子树展开状态（按分类名记）。默认收起，
    // 点父项右侧的小指向才展开；收起也记下来，不再因为点一下就自动摊开。
    subtreeOpen: loadSubtreeOpen(),
    expandedSections: {},
    // #145: 每个分类板块当前选中的子分类（空 = 全部）
    subFilters: {},
    // #168/#170: 对比模块用「选项切换」——测试工具 / 学习资源两个选项一次
    // 只显示一种；选中项按 kind 记住，切回时还在，最多 3 个。
    compareKind: 'tool',
    compareSelection: { tool: [], learning: [] },
    // #200: 平替雷达的搜索词与场景分类
    altKeyword: '',
    altCategory: '全部',
    // #202: 场景配方角色筛选与执行进度
    recipeRole: '全部',
    recipeProgress: loadRecipeProgress(),
    workbenchView: '场景配方',
    activeAnnouncement:
      (data.announcement && data.announcement.sections && data.announcement.sections[0] && data.announcement.sections[0].id) ||
      'aboutSite',
    workspace: loadWorkspace(),
    // #237: 工作台独立 tab 的侧栏收藏类型筛选
    workspaceKind: '全部',
    decision: { section: '全部', task: '', open: false, api: false, chinese: false, free: false, private: false,
      weights: { price: 3, openSource: 3, api: 3, chinese: 3, scenario: 4, maintenance: 2 } },
    // #204: 命名决策方案 + 对比回放选中项
    decisionPlanName: '',
    decisionReplayPicks: [],
    // #OSS-SEARCH: 开源项目探索的关键词，与分类胶囊叠加生效
    ossQuery: '',
    // #249: 高星仓库精选当前选中的分组 tab（空 = 第一组）
    skillHotGroup: '',
    // #240: 前线快报的来源筛选 / 关键词 / 已展开条数
    // #244: 来源/区域多选（null = 全选），时间范围，刷新中标记
    newsFeeds: null,
    newsRegions: null,
    newsWindow: '全部',
    newsCat: '全部',
    newsPage: 1,
    newsRefreshing: false,
    newsQuery: '',
    // #243: 云服务（WorkBuddy 账号登录 + 收藏云同步）
    cloud: { status: 'idle', session: null, syncing: false, error: '', syncedAt: 0, count: 0 }
  };
  CATEGORY_TABS.forEach((tab) => {
    state['category_' + tab] = state['category_' + tab] || '全部';
  });

  // 方案B（静态优先）：静态站现在是门面，因此也要支持 ?tab= 深链（与 Streamlit 对称）。
  // #240: 快报已是静态站自己的栏目，深链直接落在快报 tab；只有载荷缺失（news.js 没生成）
  // 时才回退到 Streamlit 专页。
  function applyUrlDeepLink() {
    try {
      const params = new URLSearchParams(window.location.search);
      const tab = (params.get('tab') || '').trim();
      if (!tab) return;
      const tabs = data.tabs || [];
      if (tab.indexOf('快报') !== -1) {
        // #244: news.js 是 async 加载的，启动时 APP_NEWS 可能还没到；
        // 只要静态站有快报 tab 就落在这里（面板自带「加载中」），
        // 不能再按「当前没有事件」跳去 Streamlit——那个域名国内打不开，等于白屏。
        if (NEWS_TAB) {
          state.activeTab = NEWS_TAB;
          return;
        }
        const newsUrl = (data.siteMeta && data.siteMeta.newsPageUrl) || '';
        if (newsUrl && window.location.assign) {
          window.location.assign(newsUrl);
        }
        return;
      }
      if (tabs.indexOf(tab) !== -1) {
        state.activeTab = tab;
        if (!CATEGORY_TABS.includes(tab)) state['category_' + tab] = state['category_' + tab] || '全部';
      }
    } catch (error) {
      /* malformed / unavailable location — keep the default tab */
    }
  }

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

  // #243: 收藏增删的云端增量。所有入口（星标 / 快报 / 工作台删除 / 导入）最终都会
  // 落到 saveWorkspace，所以在这里对比一次快照即可，不用在 6 个调用点各插一遍。
  let cloudFavSnapshot = null;
  function cloudDiffAndPush() {
    const current = new Map((state.workspace.favorites || []).map((f) => [f.key, f]));
    if (!cloudFavSnapshot) {
      cloudFavSnapshot = current;
      return;
    }
    const added = [];
    const removed = [];
    current.forEach((ref, key) => {
      if (!cloudFavSnapshot.has(key)) added.push(ref);
    });
    cloudFavSnapshot.forEach((ref, key) => {
      if (!current.has(key)) removed.push(key);
    });
    cloudFavSnapshot = current;
    if (!added.length && !removed.length) return;
    if (state.cloud.applyingRemote) return; // 云端拉下来的不算本地新增
    if (!(window.WBCloud && window.WBCloud.available) || !state.cloud.session) return;
    added.forEach((ref) => {
      window.WBCloud.push([ref], state.cloud.session).catch((err) => {
        state.cloud.error = String((err && err.message) || '云端写入失败').slice(0, 120);
      });
    });
    removed.forEach((key) => {
      window.WBCloud.remove(key).catch((err) => {
        state.cloud.error = String((err && err.message) || '云端删除失败').slice(0, 120);
      });
    });
  }

  function saveWorkspace() {
    try {
      window.localStorage.setItem(WORKSPACE_KEY, JSON.stringify(state.workspace));
    } catch (error) {
      // Private browsing / storage disabled: keep the in-memory copy only.
    }
    cloudDiffAndPush();
  }

  // #OSS-FAV: 收藏/取消收藏的即时反馈。同一个 toast 节点复用，连点只重启动画。
  let toastTimer = null;
  function showToast(message, icon) {
    let box = document.querySelector('.app-toast');
    if (!box) {
      box = document.createElement('div');
      box.className = 'app-toast';
      box.setAttribute('role', 'status');
      box.setAttribute('aria-live', 'polite');
      document.body.appendChild(box);
    }
    box.textContent = (icon ? icon + ' ' : '') + message;
    box.classList.add('visible');
    if (toastTimer) window.clearTimeout(toastTimer);
    toastTimer = window.setTimeout(() => {
      box.classList.remove('visible');
      toastTimer = null;
    }, 2600);
  }

  function loadRecipeProgress() {
    try {
      const raw = window.localStorage.getItem(RECIPE_PROGRESS_KEY);
      const parsed = raw ? JSON.parse(raw) : null;
      return parsed && typeof parsed === 'object' && !Array.isArray(parsed) ? parsed : {};
    } catch (error) {
      return {};
    }
  }

  function saveRecipeProgress() {
    try {
      window.localStorage.setItem(RECIPE_PROGRESS_KEY, JSON.stringify(state.recipeProgress));
    } catch (error) {
      // private mode — keep the in-memory copy only.
    }
  }

  function isBadLink(url) {
    return Boolean(url && linkStatus.failed && Object.prototype.hasOwnProperty.call(linkStatus.failed, url));
  }

  function findItemByName(name) {
    const wanted = String(name || '').trim();
    if (!wanted) return null;
    const keys = ['aiTools', 'aiResources', 'techResources', 'prompts', 'skills', 'mcps', 'testTools', 'learningSites', 'openClaw'];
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
    let items = (source.items && data[source.items]) || [];
    let categories = (source.categories && data[source.categories]) || [];
    // #222: 主 items 也可整体下沉到一个大分类（技术资源库 testTools -> 测试工具），
    // 原 category 变 subcategory，供 categorySubs 的 match_sub 精确匹配。无此字段的栏目不变。
    const primaryGroup = source.as_category ? String(source.as_category) : '';
    if (primaryGroup && Array.isArray(items)) {
      items = items.map((it) => Object.assign({}, it, { subcategory: it.category || '', category: primaryGroup }));
    }
    // #148: 一个栏目可以吃多份数据源（「技术资源库」= 测试工具 + 学习网站）
    if (Array.isArray(source.extra)) {
      items = items.slice();
      categories = categories.slice();
      source.extra.forEach((extra) => {
        // #181: as_category——把另一份数据整体并入一个新分类（MCP 并入 AI资源库，
        // 与 AI图像 同级；原本的分类名下沉成子目录 subcategory）。
        const group = extra && extra.as_category ? String(extra.as_category) : '';
        if (extra && extra.items && Array.isArray(data[extra.items])) {
          items = items.concat(
            group
              ? data[extra.items].map((it) => Object.assign({}, it, { subcategory: it.category || '', category: group }))
              : data[extra.items]
          );
        }
        if (group && categories.indexOf(group) === -1) categories.push(group);
        if (extra && extra.categories) {
          (data[extra.categories] || []).forEach((cat) => {
            if (categories.indexOf(cat) === -1) categories.push(cat);
          });
        }
      });
    }
    return { items, categories };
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

  function renderTabs(showToggle) {
    const tabs = data.tabs || [];
    return `
      <div class="tab-bar" role="tablist" aria-label="栏目">
        ${
          showToggle === false
            ? ''
            : `<button type="button" class="sidebar-toggle" data-sidebar-toggle
          aria-label="${state.sidebarCollapsed ? '展开' : '收起'}侧栏"
          aria-expanded="${!state.sidebarCollapsed}" title="${state.sidebarCollapsed ? '展开' : '收起'}侧栏">
          <span class="sidebar-toggle-bars" aria-hidden="true"></span>
        </button>`
        }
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

  // 侧栏图标 slug：矢量定义在 assets/sidebar-icons.css，两端共用同一套线性图标。
  // 与 scripts/generate_sidebar_icons.py 的 CATEGORY_ICONS 保持同步（有守卫测试）。
  const SIDE_ICONS = {
    全部: 'all',
    // #160 栏目级图标，与 generate_sidebar_icons.py 的 CATEGORY_ICONS 同步
    Prompt: 'sparkle',
    Skill: 'brain',
    MCP: 'plug',
    OpenClaw: 'users',
    技术资源库: 'flask',
    开源项目探索: 'code',
    方案中心: 'layers',
    我的工作台: 'folder',
    AI资源库: 'sparkle',
    // #222: 技术资源库五大分类（大分类 -> 子分类两级导航）
    测试工具: 'flask',
    开发资源: 'code',
    架构设计: 'layers',
    运维部署: 'server',
    学习资源: 'book',
// 224 技术资源库新增分类图标
    '嵌入式与硬件': 'cube',
    '安全与网络安全': 'shield',
    '数据与AI工程': 'network',
    '移动端与网络通信': 'globe',
    '单片机与开发板': 'cube',
    'EDA与电路设计': 'layers',
    'RTOS实时系统': 'gear',
    '硬件调试与工具链': 'terminal',
    '物联网平台': 'network',
    '渗透测试': 'shield',
    '密码学': 'badge',
    '漏洞情报': 'bug',
    '安全加固': 'gear',
    '合规标准': 'file',
    '数据管道与编排': 'network',
    '数据仓库与湖仓': 'server',
    'BI与可视化': 'monitor',
    'MLOps': 'gear',
    'LLM应用开发': 'sparkle',
    'Android开发': 'phone',
    'iOS开发': 'phone',
    '跨平台开发': 'layers',
    '网络协议与标准': 'globe',
    '抓包与诊断': 'plug',
    'CDN与内容分发': 'globe',
    AI聊天助手: 'chat',
    AI智能体: 'brain',
    AI设计: 'palette',
    AI音频: 'mic',
    AI搜索: 'globe',
    AI内容检测: 'shield',
    AI提示指令: 'sparkle',
    AI图像: 'image',
    AI视频: 'video',
    AI写作: 'pen',
    AI编程: 'code',
    AI语音: 'mic',
    数据文档: 'file',
    本地部署: 'server',
    智能体: 'brain',
    效率工具: 'bolt',
    安全合规: 'shield',
    开发工具: 'terminal',
    设计工具: 'palette',
    AI3D: 'cube',
    AI训练模型: 'network',
    AI开发平台: 'network',
    模型社区: 'network',
    AI办公: 'folder',
    AI影音编辑: 'film',
    '接口/自动化测试工具': 'plug',
    性能测试工具: 'gauge',
    安全测试工具: 'shield',
    '缺陷/用例管理工具': 'clipboard',
    移动端测试工具: 'phone',
    AI测试专属工具: 'flask',
    国际化测试工具: 'globe',
    官方权威: 'badge',
    中文精选: 'book',
    技能开发与进阶: 'gear',
    英文进阶: 'globe',
    生态与社区: 'users',
    支付与卡: 'card',
    社区: 'users',
    市场: 'store',
    教程指南: 'book',
    提示词生成: 'sparkle',
    评测与管理: 'clipboard',
    官方资源: 'badge',
    中文资源: 'book',
    文档教程: 'book',
    社区精选: 'star',
    市场聚合: 'store',
    插件目录: 'puzzle',
    开发框架: 'layers',
    官方服务器: 'server',
    注册表导航: 'list',
    调试工具: 'bug',
    客户端生态: 'monitor',
    社区交流: 'chat',
    官方文档: 'file',
    课程平台: 'cap',
    资讯知识库: 'news',
    // #OSS-SIDEBAR: 开源项目探索侧栏分类图标，与 generate_sidebar_icons.py 同源。
    '写代码 / AI 编程助手': 'code',
    '搭 AI Agent / 多智能体编排': 'brain',
    '记忆 / 上下文 / 知识库(RAG)': 'book',
    '语音 / 配音 / TTS / 播客': 'mic',
    '视频 / 图像 / 海报 / PPT': 'video',
    '文档 / PDF / 笔记整理': 'file',
    '浏览器 / 手机 / 电脑 自动化(RPA)': 'monitor',
    '自托管 / 部署 / 运维 / 文件服务': 'server',
    '内容分发 / 多平台发布': 'globe',
    '代理网络 / 内网穿透 / 网络工具': 'network',
    '办公 / 协作 / 效率': 'bolt',
    '模型训练 / 微调 / 本地推理': 'cube',
    'Agent Skill / 提示词 / 代码审计': 'shield',
    '硬件 / 创意 DIY': 'puzzle',
  };

  // #237: 我的工作台升级为顶栏独立 tab，方案中心侧栏只剩五个方案类视图。
  const WORKBENCH_VIEWS = [
    { key: '场景配方', icon: 'pen' },
    { key: '平替雷达', icon: 'network' },
    { key: '选型决策器', icon: 'bolt' },
    { key: '每日发现', icon: 'sparkle' },
    { key: '学习路径', icon: 'book' }
  ];
  // 工作台侧栏按收藏类型筛选，与 app.py WORKSPACE_KINDS / nav_icons 同源。
  const WORKSPACE_KINDS = ['工具', '开源项目', '配方', '配方链', '决策记录', '每日发现', '学习路径', '平替组', '其他'];
  const WORKSPACE_KIND_ICONS = {
    全部: 'all', 工具: 'sparkle', 开源项目: 'code', 配方: 'pen', 配方链: 'network',
    决策记录: 'bolt', 每日发现: 'sparkle', 学习路径: 'book', 平替组: 'network', 其他: 'folder'
  };

  function workbenchButtons() {
    return WORKBENCH_VIEWS.map((v) => {
      const on = state.workbenchView === v.key;
      const meta = WORKBENCH_META[v.key] || {};
      return `
      <button class="side-item ${on ? 'active' : ''}" data-workbench-view="${escapeHtml(v.key)}" aria-pressed="${on}">
        <span class="side-icon" data-icon="${escapeHtml(meta[0] || v.icon)}" aria-hidden="true"></span>
        <span class="side-label">${escapeHtml(v.key)}</span>
      </button>`;
    }).join('');
  }

  // #157: 侧栏分类树。参考 ai-bot.cn——每个分类项左边是图标，右边一个可点的
  // 「小指向」caret（收起是 ›、展开是 ⌄）。点它就地展开/收起，子项缩进挂在
  // 父项正下方；首项「常用XX」代表该分类全量，选中态和右侧板块胶囊联动。
  function subtreeOpen(cat) {
    return !!(state.subtreeOpen && state.subtreeOpen[cat]);
  }

  function categoryButtons(categories, countMap, selected, className, withAll) {
    const entries = withAll ? ['全部'].concat(categories) : categories;
    const isSide = className === 'side-item';
    const subsAll = data.categorySubs || {};
    return entries
      .map((category) => {
        const count = countMap[category] || 0;
        const active = selected === category;
        const icon = isSide
          ? `<span class="side-icon" data-icon="${escapeHtml(SIDE_ICONS[category] || 'sparkle')}" aria-hidden="true"></span>`
          : '';
        const subs = isSide && subsAll[category] ? subsAll[category] : [];
        const open = subs.length > 0 && subtreeOpen(category);
        const caret = subs.length
          ? `<span class="side-caret${open ? ' open' : ''}" data-side-toggle="${escapeHtml(category)}"` +
            ` role="button" tabindex="0" aria-expanded="${open}"` +
            ` aria-label="${open ? '收起' : '展开'}${escapeHtml(category)}的子分类" title="展开/收起子分类"></span>`
          : '';
        const button =
          `<button type="button" class="${className} ${active ? 'active' : ''}${caret ? ' has-subs' : ''}"` +
          ` data-category="${escapeHtml(category)}" aria-pressed="${active}"` +
          ` title="${escapeHtml(category)} (${count})">` +
          `${icon}<span class="side-label">${escapeHtml(category)} (${count})</span></button>`;
        // 分类按钮与右侧 caret 必须在同一行：侧栏是 grid，散着放会换行。
        const row = isSide && caret
          ? `<div class="side-row">${button}${caret}</div>`
          : button;
        if (!subs.length) return row;
        const subActive = (state.subFilters || {})[category] || '';
        const first = `<button type="button" class="side-item side-sub${subActive ? '' : ' active'}"` +
          ` data-sub-cat="${escapeHtml(category)}" data-sub-label="">` +
          `<span class="side-sub-label">常用${escapeHtml(category)}</span></button>`;
        const children = subs
          .map(
            (sub) =>
              `<button type="button" class="side-item side-sub${subActive === sub.label ? ' active' : ''}"` +
              ` data-sub-cat="${escapeHtml(category)}" data-sub-label="${escapeHtml(sub.label)}">` +
              `<span class="side-sub-label">${escapeHtml(sub.label)}</span></button>`
          )
          .join('');
        return `${row}<div class="side-subtree" data-subtree="${escapeHtml(category)}"${open ? '' : ' hidden'}>${first}${children}</div>`;
      })
      .join('');
  }

  // ai-bot.cn 首页的四色快捷入口；这里换成项目自己的栏目，保持同样的
  // 圆角色块 + 大字号排版，不用它的广告位。
  function renderFeatureStrip() {
    const tabs = data.tabs || [];
    // #240: 快报已在静态站落地成独立 tab，入口改成内部跳转；载荷缺失时仍外链放任。
    const newsUrl = (data.siteMeta && data.siteMeta.newsPageUrl) || '';
    const newsEntry =
      NEWS_TAB && newsData().events.length
        ? { tab: NEWS_TAB, text: '前线快报', tone: 'blue', mark: '✦', live: true }
        : { href: newsUrl, text: '前线快报', tone: 'blue', mark: '✦', live: true };
    // #226: 四个快捷入口名与顶栏 tab 一一对应，不再用「热门工具 / 场景配方」旧称。
    const picks = [
      newsEntry,
      // #233: 第二格由 AI资源库 换成 方案中心（顶栏仍有 AI资源库，入口更突出工作台）。
      { tab: tabs.find((t) => t === '方案中心') || tabs[4] || tabs[1], text: '方案中心', tone: 'green', mark: '◈' },
      { tab: tabs.find((t) => t === '技术资源库') || tabs[1], text: '技术资源库', tone: 'pink', mark: '✎' },
      { tab: tabs.find((t) => t === '开源项目探索') || tabs[2], text: '开源项目探索', tone: 'cyan', mark: '▤' },
    ].filter((p) => p.tab || p.href);
    return `
      <div class="feature-strip" role="group" aria-label="快捷入口">
        ${picks
          .map((p) => {
            const inner = `<span class="feature-mark" aria-hidden="true">${p.mark}</span><span>${p.text}</span>` +
              (p.live ? '<span class="feature-live" title="实时快报由 Streamlit 专页提供">实时</span>' : '');
            return p.href
              ? `<a class="feature-tile ${p.tone}" href="${escapeHtml(p.href)}"` +
                ` target="_blank" rel="noopener noreferrer">${inner}</a>`
              : `<button type="button" class="feature-tile ${p.tone}" data-feature-tab="${escapeHtml(p.tab)}"` +
                `${p.category ? ` data-feature-category="${escapeHtml(p.category)}"` : ''}>${inner}</button>`;
          })
          .join('')}
      </div>
    `;
  }

  // #OSS-SIDEBAR: 开源分类的侧栏按钮，复用 side-item 视觉与 data-oss-cat 事件
  // （与旧主区胶囊同一事件路径，只是换到左侧栏），分类名较长，用 side-label 容纳换行。
  function ossCategorySidebarButtons() {
    const cats = data.ossCategories || [];
    const chosen = state.ossCat || '全部';
    const count = (data.ossProjects || []).length;
    const entries = [['全部', count]].concat(
      cats.map((c) => [c, (data.ossProjects || []).filter((p) => (p.category || '') === c).length])
    );
    return entries.map(([c, n]) => {
      const on = c === chosen;
      return `<button type="button" class="side-item oss-side-item${on ? ' active' : ''}"` +
        ` data-oss-cat="${escapeHtml(c)}" aria-pressed="${on}" title="${escapeHtml(c)} (${n})">` +
        `<span class="side-icon" data-icon="${escapeHtml(SIDE_ICONS[c] || 'sparkle')}" aria-hidden="true"></span>` +
        `<span class="side-label">${escapeHtml(c)} <span class="oss-side-count">${n}</span></span></button>`;
    }).join('');
  }

  // #237: 工作台独立 tab 的侧栏——按收藏类型筛选，复用 side-item 视觉。
  function workspaceSidebarButtons() {
    const favs = state.workspace.favorites || [];
    const counts = {};
    favs.forEach((ref) => {
      const k = WORKSPACE_KINDS.indexOf(ref.kind) >= 0 ? ref.kind : '其他';
      counts[k] = (counts[k] || 0) + 1;
    });
    return [['全部', favs.length]].concat(WORKSPACE_KINDS.map((k) => [k, counts[k] || 0]))
      .map(([k, n]) => {
        const on = (state.workspaceKind || '全部') === k;
        return `<button type="button" class="side-item${on ? ' active' : ''}"` +
          ` data-ws-kind="${escapeHtml(k)}" aria-pressed="${on}" title="${escapeHtml(k)} (${n})">` +
          `<span class="side-icon" data-icon="${escapeHtml(WORKSPACE_KIND_ICONS[k] || 'folder')}" aria-hidden="true"></span>` +
          `<span class="side-label">${escapeHtml(k)}${n ? ` <span class="oss-side-count">${n}</span>` : ''}</span></button>`;
      }).join('');
  }

  // #245: 侧栏顶部品牌名跟随当前栏目（对齐线上 side-brand-overlay 的行为）。
  function brandLabel(tab) {
    return String(tab || '')
      .replace(/^[\u{1F300}-\u{1FAFF}\u{2600}-\u{27BF}]\s*/u, '')
      .trim() || 'AI资源库';
  }

  function renderCategorySidebar(payload, countMap) {
    const selected = selectedCategory(state.activeTab);
    // <992px: bottom drawer (toggled by data-filter-toggle).
    // >=992px: sticky sidebar. Same DOM, CSS decides the presentation.
    const sideContent =
      state.activeTab === '方案中心'
        ? workbenchButtons()
        : state.activeTab === '我的工作台'
        ? workspaceSidebarButtons()
        : state.activeTab === '开源项目探索'
        ? ossCategorySidebarButtons()
        : categoryButtons(payload.categories, countMap, selected, 'side-item', true);
    return `
      <div class="drawer-overlay" data-drawer-overlay hidden></div>
      <aside class="sidebar" data-filter-drawer role="dialog" aria-label="分类筛选">
        <div class="side-brand" aria-hidden="true">
          <span class="side-brand-mark"></span>
          <span class="side-brand-name">${escapeHtml(brandLabel(state.activeTab))}</span>
        </div>
        <p class="side-title">${
          state.activeTab === '开源项目探索' ? '开源分类'
          : state.activeTab === '我的工作台' ? '收藏类型' : '快速筛选'
        }</p>
        <div class="side-list" data-side-list>${sideContent}</div>
      </aside>
    `;
  }

  // 栏目已改名「关于我们」，内部键 announcement / data-ann 沿用不改。
  // #211: 内容导航与方案中心视图侧栏对齐——线性图标 + aria-pressed 激活态。
  const ANN_ICONS = { aboutSite: 'sparkle', explore: 'globe', submit: 'pen', contact: 'phone', follow: 'users' };
  function renderAnnouncementSidebar() {
    const sections = (data.announcement && data.announcement.sections) || [];
    return `
      <aside class="sidebar">
        <p class="side-title">内容导航</p>
        <div class="side-list">
          ${sections
            .map(
              (section) => {
                const on = state.activeAnnouncement === section.id;
                return `
              <button class="side-item ${on ? 'active' : ''}" data-ann="${escapeHtml(section.id)}" aria-pressed="${on}">
                <span class="side-icon" data-icon="${escapeHtml(ANN_ICONS[section.id] || 'sparkle')}" aria-hidden="true"></span>
                <span class="side-label">${escapeHtml(section.label)}</span>
              </button>`;
              }
            )
            .join('')}
        </div>
      </aside>
    `;
  }

  // #156: hero 上方一行是「搜索分组」标签；点它只切下方那组目标，
  // 既不跳栏目也不整页重渲染，搜索框里的词和光标都留着。
  function renderSearchGroups() {
    return `<div class="search-scope" role="group" aria-label="搜索分组">
      ${SEARCH_GROUPS.map(
        (g) =>
          `<button type="button" class="scope-btn${state.searchGroup === g.id ? ' active' : ''}" ` +
          `data-search-group="${escapeHtml(g.id)}" title="切换到「${escapeHtml(g.label)}」搜索">${escapeHtml(g.label)}</button>`
      ).join('')}
    </div>`;
  }

  function engineRowHtml() {
    const group = currentGroup();
    return `<div class="engine-group active" data-engine-group="${escapeHtml(group.id)}">
      ${(group.targets || [])
        .map(
          (t) =>
            `<button type="button" class="engine-btn${state.searchEngine === t.id ? ' active' : ''}" ` +
            `data-engine="${escapeHtml(t.id)}" data-engine-url="${escapeHtml(t.url)}" ` +
            `title="${t.url ? '站外搜索：' + escapeHtml(t.placeholder || t.label) : '在当前站内结果中筛选'}">${escapeHtml(t.label)}</button>`
        )
        .join('')}
    </div>`;
  }

  function updateSearchPlaceholder() {
    const input = app.querySelector('[data-search-input]');
    if (input) input.placeholder = currentTarget().placeholder || '站内工具搜索';
  }

  function renderFilters(payload, countMap, hero) {
    // #85: on <992px the sidebar becomes a bottom drawer, and a horizontally
    // scrollable chip row is the quick filter. On >=992px CSS hides both and
    // the sticky sidebar returns — one visible filter entry per breakpoint.
    // hero=true moves the search field into the centred header, mirroring
    // ai-bot.cn's single wide search bar.
    const selected = selectedCategory(state.activeTab);
    const hasCategories = payload.categories.length > 0;
    return `
      <div class="filters${hero ? ' hero-filters' : ''}">
        <div class="search-wrap">
          <label class="sr-only" for="site-search">搜索名称、描述或标签</label>
          <input
            id="site-search"
            class="search-input"
            data-search-input
            autocomplete="off"
            aria-label="搜索名称、描述或标签"
            value="${escapeHtml(state.search)}"
            placeholder="${hero ? escapeHtml(currentTarget().placeholder || '站内工具搜索') : '搜索名称、描述或标签'}"
          />
          <button class="search-clear" type="button" data-clear aria-label="清除搜索" ${state.search ? '' : 'hidden'}></button>
          ${hero ? '<button class="search-submit" type="button" data-search-submit aria-label="开始搜索" title="开始搜索"></button>' : ''}
        </div>
        ${
          hero
            ? `<div class="search-engines" role="group" aria-label="搜索目标">${engineRowHtml()}</div>`
            : ''
        }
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

  // #206: 与 core/pure.py 同构——价格/许可只读徽标（不推断能力）。
  // 「免费+付费」→「免费增值」（Freemium，独立配色）；「免费/开源」→「免费」，
  // 开源语义交给 openSource 徽标，避免「免费/开源」+「开源」重复表达。
  const PRICE_LABELS = { '免费+付费': '免费增值', '免费/开源': '免费' };
  function priceLicenseBadges(item) {
    const compare = (item && item.compare) || {};
    const badges = [];
    const price = String(compare.price || '').trim();
    if (price && !/未知|未核实|不适用/.test(price)) {
      const label = PRICE_LABELS[price] || price;
      const tone = label === '免费增值' ? 'mix'
        : label.indexOf('免费') !== -1 ? 'free'
        : (/付费|订阅/.test(label) ? 'paid' : 'na');
      badges.push({ text: label, tone });
    }
    const os = String(compare.openSource || '').trim();
    if (os && !/未知|未核实|不适用/.test(os)) {
      if (os === '是') badges.push({ text: '开源', tone: 'open' });
      else if (os === '部分') badges.push({ text: '部分开源', tone: 'open' });
      else if (os === '否') badges.push({ text: '闭源', tone: 'closed' });
    }
    // 未收录不是信息：无徽标时不渲染空容器（尤其别留一排灰标签）。
    return badges;
  }

  function renderBadges(item, tag, cls) {
    const badges = priceLicenseBadges(item);
    if (!badges.length) return '';
    return `<${tag} class="${cls}">${badges.map((b) => `<span class="pl-badge pl-${b.tone}" title="价格 / 开源信息由人工整理，仅供参考，请以官网为准">${escapeHtml(b.text)}</span>`).join('')}</${tag}>`;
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
        ${renderBadges(item, 'div', 'card-badges')}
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

  // issue #141: curated boards mirroring the reference site. Hot = entries
  // explicitly tagged 热门; latest = most recently appended (natural order).
  function sectionPool(tab, kind) {
    const payload = getTabPayload(tab);
    const items = payload.items || [];
    if (kind === 'hot') {
      const pool = items.filter((it) => (it.tags || []).indexOf('热门') !== -1);
      return pool.length ? pool : items.slice(0, SECTION_PREVIEW_COUNT);
    }
    return items.slice().reverse().slice(0, Math.max(24, SECTION_PREVIEW_COUNT * 4));
  }

  function sectionHtml(key, title, icon, pool, animate) {
    if (!pool.length) return '';
    const expanded = !!state.expandedSections[key];
    let visible;
    let refreshNote = '';
    if (key === 'hot') {
      const batch = hotRotationBatch(pool, Date.now());
      visible = batch.items;
      refreshNote = `<span class="section-rotated">轮换更新于 ${escapeHtml(batch.refreshedAt)} · 池内 ${pool.length} 个</span>`;
    } else {
      visible = expanded ? pool : pool.slice(0, SECTION_PREVIEW_COUNT);
    }
    const grid = `<div class="mini-grid">${visible.map((it) => renderMiniCard(it)).join('')}</div>`;
    const toggle = key !== 'hot' && pool.length > SECTION_PREVIEW_COUNT
      ? `<div class="section-more-wrap"><button class="section-more" type="button" data-section-more="${escapeHtml(key)}" data-expanded="${expanded ? '1' : '0'}">${expanded ? '收起' : '查看更多 »'}</button></div>`
      : '';
    return `<section class="tool-section" data-section="${escapeHtml(key)}">
      <div class="section-head"><span class="section-pill${icon === 'hot' ? ' hot-pill' : ''} section-pill--${escapeHtml(icon)}">${escapeHtml(title)}</span><span class="section-count">${visible.length} 个</span>${refreshNote}</div>
      ${grid}${toggle}</section>`;
  }

  // #145: 紧凑卡片——小图标 + 名称 + 一行描述，用于分类板块的密排网格。
  // #160: 次级栏目板块化后，首个板块前 12 张沿用 stagger（#91）；AI资源库 的
  // 大网格仍关闭动画（#145 性能决策），由调用方决定是否传 animate。
  function renderMiniCard(item, index, animate) {
    const rawUrl = item.url || '';
    const safeUrl = sanitizeHttpUrl(rawUrl);
    const name = escapeHtml(item.name || '未命名');
    const desc = escapeHtml(item.description || '暂无描述');
    const icons = iconSources(item);
    const primary = icons.local || icons.primary || icons.fallback;
    const animClass = animate && index < 12 ? ' anim' : '';
    const delayStyle = animate && index < 12 ? ` style="--delay:${index * 30}ms"` : '';
    const hit = safeUrl
      ? `<a class="mini-hit" href="${escapeHtml(safeUrl)}" target="_blank" rel="noopener noreferrer" aria-label="打开 ${name}" title="${name} · ${desc.slice(0, 60)}"></a>`
      : '';
    return `<div class="mini-card${animClass}" data-url="${escapeHtml(rawUrl)}"${delayStyle}>
      <img class="mini-icon" src="${escapeHtml(primary)}" data-fallback1="${escapeHtml(icons.fallback)}" alt="" loading="lazy"
        onerror="if(this.dataset.step){this.style.visibility='hidden';}else{this.dataset.step='1';this.src=this.dataset.fallback1;}" />
      <span class="mini-text"><span class="mini-name">${name}</span><span class="mini-desc">${desc}</span>
        ${renderBadges(item, 'span', 'mini-badges')}</span>
      ${isBadLink(rawUrl) ? '<i class="mini-warn" title="链接异常"></i>' : ''}
      ${hit}
      <button class="mini-fix" type="button" data-card-fix="${escapeHtml(item.name || '')}" title="链接失效、描述失实、分类错误都可以反馈">纠错</button>
    </div>`;
  }

  // #166: 板块顺序必须跟随左侧目录 categories（data.json 业务顺序），
  // 而不是数量倒序——否则右侧看到的板块顺序和目录对不上，视觉上像「没展示全」。
  // 目录里没列出的分类（异常数据）兜底排到末尾，仍按数量倒序。
  function categoryGroups(items, categories) {
    const buckets = new Map();
    (items || []).forEach((it) => {
      const cat = it.category || '未分类';
      if (!buckets.has(cat)) buckets.set(cat, []);
      buckets.get(cat).push(it);
    });
    const order = new Map();
    (categories || []).forEach((c, i) => { if (!order.has(c)) order.set(c, i); });
    const tail = order.size;
    return Array.from(buckets.entries()).sort((a, b) => {
      const ra = order.has(a[0]) ? order.get(a[0]) : tail;
      const rb = order.has(b[0]) ? order.get(b[0]) : tail;
      return (ra - rb) || (b[1].length - a[1].length) || a[0].localeCompare(b[0]);
    });
  }

  // #181: 子目录规则两种写法——keywords 模糊匹配（老的 AI 分类），
  // match_sub 直接比 subcategory（MCP 并入后按原分类值分组）。
  function subRuleHit(it, rule) {
    const needle = String((rule && rule.match_sub) || '').trim();
    if (needle) return String(it.subcategory || it.category || '') === needle;
    const needles = ((rule && rule.keywords) || []).map((k) => String(k).toLowerCase()).filter(Boolean);
    if (!needles.length) return false;
    const hay = [it.name || '', it.description || '', ...(it.tags || [])].join(' ').toLowerCase();
    return needles.some((n) => hay.indexOf(n) !== -1);
  }

  function subMatched(items, rule) {
    if (!rule) return [];
    return items.filter((it) => subRuleHit(it, rule));
  }

  function chipsHtml(cat, subs) {
    if (!subs || !subs.length) return '';
    const active = (state.subFilters || {})[cat] || '';
    const chips = [{ label: '全部', value: '' }, ...subs.map((s) => ({ label: s.label, value: s.label }))];
    return `<div class="section-chips">${chips
      .map((c) => {
        const on = c.value ? active === c.value : !active;
        return `<button class="section-chip${on ? ' active' : ''}" type="button" data-chip-cat="${escapeHtml(cat)}" data-chip-label="${escapeHtml(c.value)}">${escapeHtml(c.label)}</button>`;
      })
      .join('')}</div>`;
  }

  // 一个板块的「子分类结果」——给 render() 建整页用，也给 refreshSection()
  // 只重建这一个板块用，保证两条路径算出的卡片与计数完全一致。
  function sectionResult(cat, pool) {
    const subs = (data.categorySubs && data.categorySubs[cat]) || [];
    const active = (state.subFilters || {})[cat] || '';
    let items = pool;
    if (active) {
      const rule = subs.find((s) => s.label === active);
      const matched = rule ? subMatched(pool, rule) : [];
      if (matched.length) items = matched;
    }
    return { subs, active, items };
  }

  function categorySectionHtml(cat, pool, animate) {
    if (!pool.length) return '';
    const { subs, active, items } = sectionResult(cat, pool);
    const key = 'cat:' + cat;
    const expanded = !!state.expandedSections[key];
    const visible = expanded ? items : items.slice(0, SECTION_PREVIEW_COUNT);
    const toggle = items.length > SECTION_PREVIEW_COUNT
      ? `<button class="section-more" type="button" data-section-more="${escapeHtml(key)}" data-expanded="${expanded ? '1' : '0'}">${expanded ? '收起' : '查看更多 »'}</button>`
      : '';
    const iconSlug = SIDE_ICONS[cat] || 'sparkle';
    return `<section class="tool-section tool-section--cat" data-section="${escapeHtml(key)}" id="sec-${escapeHtml(cat)}">
      <div class="section-head">
        <span class="side-icon section-icon" data-icon="${escapeHtml(iconSlug)}" aria-hidden="true"></span>
        <span class="section-title">${escapeHtml(cat)}</span>
        <span class="section-count">${items.length} 个</span>
      </div>
      <div class="section-bar">${chipsHtml(cat, subs)}<span class="section-bar-spacer"></span>${toggle}</div>
      <div class="mini-grid${animate ? '' : ' no-anim'}">${visible.map((it, i) => renderMiniCard(it, i, animate)).join('')}</div>
      </section>`;
  }

  // #163: 侧栏子项 / 页面子分类胶囊点击后只重建「这一个」板块：卡片网格、
  // 计数、胶囊选中态、侧栏子项选中态就地更新。hero、搜索框、其他板块和
  // 侧栏树全部原样保留，不触发整页 render()，也绝不滚动页面。
  function refreshSection(cat) {
    const section = app.querySelector('[data-section="cat:' + CSS.escape(cat) + '"]');
    if (!section) return false;
    const payload = getTabPayload(state.activeTab);
    const filtered = filterItems(payload.items, state.search, selectedCategory(state.activeTab));
    const group = categoryGroups(filtered, payload.categories).find(([c]) => c === cat);
    const pool = group ? group[1] : [];
    const { subs, active, items } = sectionResult(cat, pool);
    const key = 'cat:' + cat;
    const expanded = !!state.expandedSections[key];
    const visible = expanded ? items : items.slice(0, SECTION_PREVIEW_COUNT);

    const grid = section.querySelector('.mini-grid');
    if (grid) {
      grid.innerHTML = visible.map((it, i) => renderMiniCard(it, i, false)).join('');
      grid.classList.add('no-anim');
    }
    const count = section.querySelector('.section-count');
    if (count) count.textContent = items.length + ' 个';

    // 胶囊：原位改类，不替换节点（保住焦点与横向滚动位置）。
    section.querySelectorAll('[data-chip-cat]').forEach((btn) => {
      const val = btn.getAttribute('data-chip-label') || '';
      const on = val ? active === val : !active;
      btn.classList.toggle('active', on);
      btn.setAttribute('aria-pressed', String(on));
    });
    // 侧栏子树：原位改类，不重建侧栏。
    app.querySelectorAll('[data-subtree="' + CSS.escape(cat) + '"] [data-sub-cat]').forEach((btn) => {
      const val = btn.getAttribute('data-sub-label') || '';
      btn.classList.toggle('active', val === active);
    });

    // 「查看更多」按钮随新的结果数量出现 / 消失 / 改文案。
    const bar = section.querySelector('.section-bar');
    if (bar) {
      const old = bar.querySelector('[data-section-more]');
      if (items.length > SECTION_PREVIEW_COUNT) {
        if (old) {
          old.textContent = expanded ? '收起' : '查看更多 »';
          old.setAttribute('data-expanded', expanded ? '1' : '0');
        } else {
          bar.insertAdjacentHTML(
            'beforeend',
            `<button class="section-more" type="button" data-section-more="${escapeHtml(key)}" data-expanded="${expanded ? '1' : '0'}">${expanded ? '收起' : '查看更多 »'}</button>`
          );
        }
      } else if (old) old.remove();
    }
    return true;
  }

  function categorySectionsHtml(items, animate, categories) {
    return categoryGroups(items, categories).map(([cat, pool]) => categorySectionHtml(cat, pool, animate)).join('');
  }

  // #247: 热点 Skill 汇总迁到「开源项目探索」——它本质是高星 GitHub 仓库榜单，
  // 和开源项目卡片放在一起更顺；仅在默认视图（全部 + 无搜索词）显示，搜索/筛选
  // 项目时让位给项目结果。数据仍来自 data.json 的 skillHotspots 种子，双端同源。
  function skillHotspotsHtml() {
    const groups = data.skillHotspots || [];
    if (!groups.length || state.activeTab !== '开源项目探索') return '';
    // #249: 三组仓库改成并排 tab 切换（原生 tablist 语义），一次只铺当前组，省纵向空间。
    const activeCat = groups.some((g) => (g.category || '热点分类') === state.skillHotGroup)
      ? state.skillHotGroup
      : (groups[0].category || '热点分类');
    const tabs = groups
      .map((group) => {
        const cat = group.category || '热点分类';
        const on = cat === activeCat;
        return `<button type="button" class="skillhot-tab${on ? ' on' : ''}" data-skillhot-group="${escapeHtml(cat)}" role="tab" aria-selected="${on}">${escapeHtml(cat)}<span class="skillhot-tab-count">${(group.items || []).length}</span></button>`;
      })
      .join('');
    const active = groups.find((g) => (g.category || '热点分类') === activeCat) || groups[0];
    const cards = (active.items || []).map((item) => {
      const name = escapeHtml(item.name || '未命名 Skill');
      const star = escapeHtml(item.star || 'N/A');
      const archived = item.archived ? '<span class="skillhot-archived">已归档</span>' : '';
      const url = sanitizeHttpUrl(item.downloadUrl || '');
      const download = url
        ? `<a href="${escapeHtml(url)}" target="_blank" rel="noopener noreferrer">下载地址</a>`
        : '下载地址待补充';
      const cmd = item.downloadCmd
        ? `<div class="skillhot-row">命令：<code>${escapeHtml(item.downloadCmd)}</code></div>`
        : '';
      const fresh = item.freshAt
        ? `<div class="skillhot-row">最近提交：${escapeHtml(item.freshAt)}</div>`
        : '';
      const tags = (item.scenarios || []).slice(0, 5)
        .map((x) => `<span class="skillhot-tag">${escapeHtml(x)}</span>`).join('');
      return `<article class="skillhot-card">
          <div class="skillhot-top"><div class="skillhot-name">${name}${archived}</div><span class="skillhot-star">⭐ ${star}</span></div>
          <div class="skillhot-desc">${escapeHtml(item.summary || '暂无说明')}</div>
          <div class="skillhot-row">下载：${download}</div>${cmd}${fresh}
          <div class="skillhot-tags">${tags}</div></article>`;
    }).join('');
    const stamp = active.updatedAt ? ` · 更新于 ${escapeHtml(active.updatedAt)}` : '';
    return `<section class="skillhot-shell">
      <div class="skillhot-head">高星仓库精选<span class="skillhot-status">按 Star 初筛 · 收录 15.2k+ Star 仓库 · 静态版展示内置快照，Streamlit 版每 60 分钟自动更新</span></div>
      <div class="skillhot-tabs" role="tablist" aria-label="仓库分组">${tabs}</div>
      <section class="skillhot-group" role="tabpanel" data-skillhot-active="${escapeHtml(activeCat)}">
        <div class="skillhot-group-title">${escapeHtml(activeCat)}${stamp}</div>
        <div class="skillhot-grid">${cards}</div>
      </section>
    </section>`;
  }

  function curatedSectionsHtml() {
    // 仅在默认「全部」分类且无搜索词时显示，和 Streamlit 端一致。
    if (state.search || selectedCategory(state.activeTab) !== '全部') return '';
    return SECTION_DEFS.map((def) => sectionHtml(def.key, def.title, def.icon, sectionPool(state.activeTab, def.key), false)).join('');
  }

  // #160/#168: 有分类的列表栏目统一走「一分类一板块」（参考站版式），与 AI资源库
  // 基准的内容节奏一致；技术资源库的「全部」也要按左侧 10 个分类完整分组铺开，
  // 只有方案中心是独立面板，不走 resultsHtml。
  const SECTION_TABS = ['AI资源库', '技术资源库'];

  // #205: 筛选态常驻提示——让用户在长列表里始终知道「我在看什么」。
  function filterStatusHtml() {
    const chips = [];
    const kw = String(state.search || '').trim();
    const cat = selectedCategory(state.activeTab);
    if (kw) chips.push('关键词：' + kw);
    if (cat && cat !== '全部') chips.push('分类：' + cat);
    if (!chips.length) return '';
    return `<div class="filter-banner" role="status">当前筛选：${chips.map((c) => `<span class="filter-tag">${escapeHtml(c)}</span>`).join('')}<button type="button" class="filter-clear" data-global-filter-clear>清除筛选</button></div>`;
  }

  function resultsHtml(payload, animate) {
    const filtered = filterItems(payload.items, state.search, selectedCategory(state.activeTab));
    if (SECTION_TABS.indexOf(state.activeTab) !== -1) {
      // AI资源库 的大网格关闭入场动画（#145）；次级栏目首屏 12 张做 stagger（#91/#160）。
      const cardAnim = animate && state.activeTab !== 'AI资源库';
      const html = filtered.length
        ? categorySectionsHtml(filtered, cardAnim, payload.categories)
        : `<div class="empty"><strong>没有匹配项</strong><p>可以试试更短的关键词、换个同义词，或切回「全部」分类再找。</p>
            <button class="load-more" type="button" data-clear-empty>清除筛选条件，看全部</button></div>`;
      return { html, count: filtered.length, total: payload.items.length };
    }
    const resultKey = 'result_' + state.activeTab + '_' + selectedCategory(state.activeTab);
    const expanded = !!state.expandedSections[resultKey];
    // issue #141: 分类结果先一批 6 个；state.shown 保留给旧测试 / 其他入口。
    const limit = Math.min(SECTION_PREVIEW_COUNT, state.shown);
    const shown = expanded ? filtered.slice(0, state.shown) : filtered.slice(0, limit);
    const rest = filtered.length - shown.length;
    const body = shown.length
      ? `<div class="grid${animate ? '' : ' no-anim'}">${shown.map((item, index) => renderCard(item, index, animate)).join('')}</div>` +
        (rest > 0
          ? expanded
            ? `<div class="load-more-wrap"><button class="load-more" type="button" data-load-more>加载更多（还有 ${rest} 条）</button></div>`
            : `<button class="section-more" type="button" data-section-more="${escapeHtml(resultKey)}" data-expanded="0">查看更多（还有 ${rest} 个）</button>`
          : '')
      : `<div class="empty"><strong>没有匹配项</strong><p>可以试试更短的关键词、换个同义词，或切回「全部」分类再找。</p>
          <button class="load-more" type="button" data-clear-empty>清除筛选条件，看全部</button></div>`;
    return { html: body, count: filtered.length, total: payload.items.length };
  }

  const TAB_INTRO = {
    Prompt: ['提示词与生成器', '按场景挑模板，复制即用；含写作、编程、绘图等方向。'],
    Skill: ['Skill 索引', '可搜索的完整 Skill 列表；上方热点是高星自动榜单。'],
    MCP: ['MCP 服务与工具链', '官方资源、开发框架、注册表与调试工具一站查。'],
    OpenClaw: ['OpenClaw 生态', '命名沿革、官方文档、技能市场与社区资源。'],
    技术资源库: ['技术资源库', '覆盖软件测试、开发、架构、运维、嵌入式硬件、网络安全、数据与 AI 工程、移动端与网络通信、学习资源九大层面，每个层面下再按细分方向查找工具与文档。'],
    开源项目探索: ['开源项目探索', '发现值得关注的 GitHub 开源项目与高星 Skill 仓库，按领域分类浏览，一键直达仓库与中文实战解读。'],
    方案中心: ['方案中心', '场景配方 · 平替雷达 · 选型决策器 · 每日发现 · 学习路径：组合方案、找开源平替、按权重选型、每天发现新工具、照学习路线进阶。'],
    我的工作台: ['我的工作台', '汇总你的收藏与标签，把常用的工具、开源项目与方案集中在一处；按类型筛选、打标签、导出清单，登录 WorkBuddy 账号后还能跨设备同步。'],
    关于我们: ['关于我们', '站点定位、内容范围、收录方式、联系渠道与作者博客公众号。']
  };

  // #211 UI 统一：方案中心六个视图各有自己的图标/标题/描述，focus 头随当前
  // 视图切换，避免点进「平替雷达 / 每日发现 / 学习路径」后顶部仍写着笼统的
  // 「方案中心」。图标 slug 与 SIDE_ICONS / WORKBENCH_VIEWS 同源。
  const WORKBENCH_META = {
    场景配方: ['pen', '场景配方', '按角色挑一套可照做的工具组合，逐条勾选验收清单，进度自动保存。'],
    平替雷达: ['network', '平替雷达', '给商业工具找开源 / 免费替代，仅陈述可核对的授权与自部署差异。'],
    选型决策器: ['bolt', '选型决策器', '按硬约束与权重给候选工具打分排序，可命名方案并回放对比。'],
    每日发现: ['sparkle', '每日发现', '按日期从全站条目里稳定挑选，刷新不变，可分享给同事。'],
    学习路径: ['book', '学习路径', '把学习网站、工具与场景配方串成可跟做的路线，照着走就能从入门到落地。'],
    我的工作台: ['folder', '我的工作台', '汇总你的收藏与标签，把常用的工具、配方与决策集中在一处。']
  };

  // #160 L2 聚焦头：以 AI资源库 hero 为唯一基准，抽出一个「轻量版」——
  // 复用光斑渐变、品牌图标、标题、描述、统计徽章与分类胶囊，但不放搜索组 /
  // 四色入口 / promo（那是首页专属）。六个次级栏目统一走这一层，消除
  // 「一行字 + 大片留白」与基准栏目的割裂感。
  function renderSpotlight(tab, payload) {
    const info = TAB_INTRO[tab] || [tab, ''];
    const items = payload.items || [];
    const categories = payload.categories || [];
    const count = items.length;
    const cats = categories.length;
    let icon = SIDE_ICONS[tab] || 'sparkle';
    let title = info[0];
    let desc = info[1];
    // 数量持续收录、非定值：焦点头不写死「N 个资源 / N 个分类」，改用定性标签。
    const badges = [];
    if (count || cats) badges.push('持续收录 · 分类浏览');
    // 高频分类做快捷 chips，点击复用 data-category 的事件路径切换分类。
    let quick = categories.slice(0, 6)
      .map((c) => `<button class="spot-chip${selectedCategory(tab) === c ? ' active' : ''}" type="button" data-category="${escapeHtml(c)}" aria-pressed="${selectedCategory(tab) === c}">${escapeHtml(c)}</button>`)
      .join('');
    // #211: 方案中心随当前视图换头；六个视图的快捷入口改为可点的「视图胶囊」，
    // 用 data-spotlight-view 走同一条切换路径，和侧栏视图按钮选中态联动。
    if (tab === '方案中心') {
      const meta = WORKBENCH_META[state.workbenchView] || WORKBENCH_META['场景配方'];
      icon = meta[0];
      title = meta[1];
      desc = meta[2];
      badges.length = 0;
      // #211: 胶囊只做视觉状态展示（当前视图高亮），不可点——点击切换仍由侧栏
      // 视图按钮承担，避免与侧栏同名 button 造成 E2E getByRole 歧义。
      const views = WORKBENCH_VIEWS.map((v) => {
        const on = state.workbenchView === v.key;
        return `<span class="spot-chip${on ? ' active' : ''}" data-spotlight-view="${escapeHtml(v.key)}" aria-hidden="true">${escapeHtml(v.key)}</span>`;
      }).join('');
      quick = `<div class="spotlight-chips" role="group" aria-label="方案视图">${views}</div>`;
    }
    return `<header class="spotlight" data-spotlight="${escapeHtml(tab)}" data-view="${escapeHtml(tab === '方案中心' ? state.workbenchView : '')}">
      <div class="spotlight-row">
        <span class="side-icon spotlight-icon" data-icon="${escapeHtml(icon)}" aria-hidden="true"></span>
        <div class="spotlight-copy">
          <div class="spotlight-title">${escapeHtml(title)}</div>
          <p class="spotlight-desc">${escapeHtml(desc)}</p>
        </div>
        ${badges.length ? `<span class="cover-badge">${escapeHtml(badges.join(' · '))}</span>` : ''}
      </div>
      ${quick ? `<div class="spotlight-chips" role="group" aria-label="快捷分类">${quick}</div>` : ''}
    </header>`;
  }

  function renderPageHead(tab, payload) {
    return renderSpotlight(tab, payload);
  }

  function renderAnnouncementPanel() {
    const sections = (data.announcement && data.announcement.sections) || [];
    const current = sections.find((section) => section.id === state.activeAnnouncement) || sections[0];

    if (!current) {
      return '<section class="main-panel"><div class="announcement">暂无关于我们内容。</div></section>';
    }

    // 和 Streamlit 版共用同一套 DOM 与类名。bullets 可以是 {label, text}
    // 的「小标题 + 说明」，也兼容早期纯字符串列表，两端渲染结果一致。
    const bullets = (current.bullets || [])
      .map((line, idx) => {
        const isObject = line && typeof line === 'object' && !Array.isArray(line);
        const label = isObject ? escapeHtml(line.label || '') : '';
        const text = escapeHtml(isObject ? line.text || '' : String(line));
        const body = label ? `<strong class="ann-label">${label}</strong>${text}` : text;
        return `<li><span class="ann-no">${String(idx + 1).padStart(2, '0')}</span><span class="ann-line">${body}</span></li>`;
      })
      .join('');
    // #247: 关注作者——二维码推广卡片（图片只接受 assets/ 下的相对路径，避免外链/穿越）。
    const promos = (current.promos || []).filter((item) => item && item.image);
    const promosHtml = promos.length
      ? `<div class="ann-promos">${promos
          .map((item) => {
            const rawPath = String(item.image || '').trim();
            if (!/^assets\/[A-Za-z0-9._-]+$/.test(rawPath)) return '';
            const href = item.href ? sanitizeHttpUrl(item.href) : '';
            const qrImg = `<img src="./${escapeHtml(rawPath)}" alt="${escapeHtml(item.alt || item.title || '二维码')}" loading="lazy" />`;
            const qrHtml = href
              ? `<a class="ann-promo-qr" href="${escapeHtml(href)}" target="_blank" rel="noopener noreferrer" title="${escapeHtml(item.linkLabel || item.title || '打开主页')}">${qrImg}</a>`
              : `<div class="ann-promo-qr">${qrImg}</div>`;
            return `<article class="ann-promo">
                ${qrHtml}
                <div class="ann-promo-body">
                  ${item.badge ? `<span class="ann-promo-badge">${escapeHtml(item.badge)}</span>` : ''}
                  <h3 class="ann-promo-title">${escapeHtml(item.title || '')}</h3>
                  ${item.desc ? `<p class="ann-promo-desc">${escapeHtml(item.desc)}</p>` : ''}
                  ${item.hint ? `<p class="ann-promo-hint">${escapeHtml(item.hint)}</p>` : ''}
                  ${href ? `<a class="ann-promo-link" href="${escapeHtml(href)}" target="_blank" rel="noopener noreferrer">${escapeHtml(item.linkLabel || '查看主页')} ↗</a>` : ''}
                </div>
              </article>`;
          })
          .join('')}</div>`
      : '';
    // #248: 作者主页链接行（CSDN 博客 / GitHub 主页）
    const links = (current.links || [])
      .map((link) => {
        const href = link && link.href ? sanitizeHttpUrl(link.href) : '';
        if (!href || !link.label) return '';
        return `<a class="ann-link-btn" href="${escapeHtml(href)}" target="_blank" rel="noopener noreferrer">${escapeHtml(link.label)} ↗</a>`;
      })
      .filter(Boolean);
    const linksHtml = links.length ? `<div class="ann-links">${links.join('')}</div>` : '';
    const footer = current.footer ? `<div class="ann-footer">${escapeHtml(current.footer)}</div>` : '';
    const ctaUrl = current.ctaUrl ? sanitizeHttpUrl(current.ctaUrl) : '';
    const cta =
      current.ctaText && ctaUrl
        ? `<div class="ann-cta-wrap"><a class="ann-cta-btn" href="${escapeHtml(ctaUrl)}" target="_blank" rel="noopener noreferrer">${escapeHtml(current.ctaText)}</a></div>`
        : '';

    return `
      <section class="main-panel">
        <article class="ann-shell">
          <div class="ann-kicker">ABOUT US</div>
          <div class="ann-title">${escapeHtml(current.title || '')}</div>
          <div class="ann-intro">${escapeHtml(current.intro || '')}</div>
          ${bullets ? `<ul class="ann-list">${bullets}</ul>` : ''}
          ${promosHtml}
          ${linksHtml}
          ${footer}
          ${cta}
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

  // #200 平替雷达：与 core/pure.py 同构。curated 平替关系只陈述可核对的
  // 开源/免费/可自部署差异，不编造能力事实。逻辑放纯函数，便于双端一致性测试。
  function normalizedAlternatives() {
    return (data.alternatives || []).filter((a) => a && a.target && a.target.name
      && Array.isArray(a.substitutes) && a.substitutes.length);
  }

  function altBlob(g) {
    const parts = [g.target.name, g.target.category, g.category, g.reason];
    (g.substitutes || []).forEach((s) => { parts.push(s.name, s.category); });
    return parts.join(' ').toLowerCase();
  }

  function filterAlternatives(groups, keyword, category) {
    const kw = String(keyword || '').trim().toLowerCase();
    const cat = String(category || '').trim();
    return groups.filter((g) => {
      if (cat && cat !== '全部' && g.category !== cat && g.target.category !== cat) return false;
      if (kw && altBlob(g).indexOf(kw) === -1) return false;
      return true;
    });
  }

  function alternativeCategories(groups) {
    const seen = [];
    groups.forEach((g) => { if (g.category && seen.indexOf(g.category) === -1) seen.push(g.category); });
    return seen;
  }

  function renderAlternativesPanel() {
    const groups = normalizedAlternatives();
    const cats = ['全部'].concat(alternativeCategories(groups));
    const filtered = filterAlternatives(groups, state.altKeyword, state.altCategory);
    const itemsById = {};
    Object.keys(data).forEach((key) => {
      if (Array.isArray(data[key])) data[key].forEach((it) => { if (it && it.id) itemsById[it.id] = it; });
    });
    const linkFor = (obj) => {
      const found = itemsById[obj.id];
      const safe = found && sanitizeHttpUrl(found.url);
      return safe
        ? `<a class="alt-chip" href="${escapeHtml(safe)}" target="_blank" rel="noopener noreferrer">${escapeHtml(obj.name)}</a>`
        : `<span class="alt-chip">${escapeHtml(obj.name)}</span>`;
    };
    const cards = filtered.map((g) => {
      const t = g.target;
      const found = itemsById[t.id];
      const safe = found && sanitizeHttpUrl(found.url);
      const targetHtml = safe
        ? `<a class="alt-target" href="${escapeHtml(safe)}" target="_blank" rel="noopener noreferrer">${escapeHtml(t.name)}</a>`
        : `<span class="alt-target">${escapeHtml(t.name)}</span>`;
      const chips = g.substitutes.map(linkFor).join('');
      return `<article class="alt-card">
        <div class="alt-head">${targetHtml}<span class="alt-arrow">→ 开源 / 免费替代</span></div>
        <div class="alt-subs">${chips}</div>
        <p class="alt-reason">${escapeHtml(g.reason || '')}</p>
        <button class="panel-btn subtle" type="button" data-add-alt="${escapeHtml(t.id)}">收藏这组平替</button>
      </article>`;
    }).join('');
    const catChips = cats.map((c) => `<button class="spot-chip${state.altCategory === c ? ' active' : ''}" type="button" data-alt-category="${escapeHtml(c)}" aria-pressed="${state.altCategory === c}">${escapeHtml(c)}</button>`).join('');
    return `<section class="panel-section" aria-label="平替雷达">
      <h2>平替雷达 · 开源 / 免费替代</h2>
      <p class="panel-lead">给商业工具找开源或免费的同类替代。仅陈述可核对的开源 / 免费 / 可自部署差异，具体能力请自行核对。</p>
      <div class="decision-controls">
        <input data-alt-keyword value="${escapeHtml(state.altKeyword)}" placeholder="搜工具名 / 场景，例如 ChatGPT、图像、编程" />
      </div>
      <div class="alt-cats" role="group" aria-label="场景分类">${catChips}</div>
      <div class="meta-row"><span>匹配 ${filtered.length} / ${groups.length} 组平替关系</span></div>
      <div class="alt-wrap">${cards || '<div class="alt-empty">没有匹配的平替关系。换个关键词，或点「全部」看所有。</div>'}</div>
    </section>`;
  }

  // #202: 与 core/pure.py 同构——角色列表 / 过滤 / 进度统计共用同一口径。
  function recipeRoles(recipes) {
    const seen = [];
    (recipes || []).forEach((r) => {
      (r.roles || []).forEach((role) => {
        const text = String(role).trim();
        if (text && seen.indexOf(text) === -1) seen.push(text);
      });
    });
    return seen;
  }

  function filterRecipes(recipes, keyword, category, role) {
    const kw = String(keyword || '').trim().toLowerCase();
    const cat = String(category || '').trim();
    const wantedRole = String(role || '').trim();
    return (recipes || []).filter((r) => {
      if (cat && cat !== '全部' && String(r.category || '') !== cat) return false;
      const roles = (r.roles || []).map((x) => String(x));
      if (wantedRole && wantedRole !== '全部' && roles.indexOf(wantedRole) === -1) return false;
      if (!kw) return true;
      const blob = [r.scene, r.pain, r.category, (r.tags || []).join(' '), (r.tools || []).join(' '), roles.join(' ')]
        .join(' ')
        .toLowerCase();
      return blob.includes(kw);
    });
  }

  function recipeProgress(recipe, done) {
    const checklist = (recipe && recipe.checklist) || [];
    const ident = String((recipe && recipe.id) || '');
    const marks = done && typeof done === 'object' && !Array.isArray(done) ? done[ident] || {} : {};
    let completed = 0;
    checklist.forEach((_, i) => {
      const value = Array.isArray(marks) ? (i < marks.length && Boolean(marks[i]))
        : Boolean(marks[String(i)] == null ? marks[i] : marks[String(i)]);
      if (value) completed += 1;
    });
    const total = checklist.length;
    return { done: completed, total, percent: total ? Math.round(completed * 100 / total) : 0 };
  }

  // #203: 与 core/pure.py 同构——确定性每日发现 + 学习路径归一化。
  function dailyPicks(items, dateStr, count) {
    const valid = (items || []).filter((it) => it && it.name);
    count = count || 3;
    if (!valid.length || count <= 0) return [];
    let seed = 0;
    const key = String(dateStr || '');
    for (let i = 0; i < key.length; i += 1) seed = (seed * 31 + key.charCodeAt(i)) >>> 0;
    const n = Math.min(count, valid.length);
    if (n === valid.length) return valid.slice(0, n);
    const step = (seed % (valid.length - 1)) + 1;
    let i = seed % valid.length;
    const picked = [];
    const seen = {};
    while (picked.length < n && Object.keys(seen).length < valid.length) {
      if (!seen[i]) { seen[i] = true; picked.push(valid[i]); }
      i = (i + step) % valid.length;
    }
    return picked;
  }

  function normalizedLearningPaths() {
    return (data.learningPaths || []).filter((p) => p && p.title && Array.isArray(p.steps) && p.steps.length)
      .map((p) => ({
        id: String(p.id || ''),
        title: String(p.title),
        roles: Array.isArray(p.roles) ? p.roles.map(String) : [String(p.roles || '')],
        summary: String(p.desc || p.summary || ''),
        steps: p.steps.filter((s) => s && (s.label || s.name)).map((s) => ({
          label: String(s.label || s.name || ''),
          name: String(s.name || ''),
          id: String(s.id || ''),
          url: String(s.url || ''),
          kind: String(s.kind || 'tool'),
        })),
      }));
  }

  // #203 每日发现：按日期确定性挑选，同日稳定、可分享。
  function todayCn() {
    const now = new Date();
    const cn = new Date(now.getTime() + 8 * 60 * 60 * 1000);
    return cn.toISOString().slice(0, 10);
  }

  function allItemsForDiscovery() {
    const items = [];
    ['aiTools', 'aiResources', 'techResources', 'testTools', 'learningSites'].forEach((key) => {
      (data[key] || []).forEach((item) => { if (item && item.name) items.push(item); });
    });
    // #OSS-LINK: 开源项目探索也是全站内容源，每日发现同样从它抽取。
    (data.ossProjects || []).forEach((item) => { if (item && item.name) items.push(item); });
    return items;
  }

  // #OSS 开源项目探索：CSDN 14 类 / 115 项目，图文卡片，按 GitHub 仓库创建时间倒序。
  const OSS_CAT_COLORS = ['#f0a202', '#5961f9', '#12b886', '#e8590c', '#7048e8', '#0ca678', '#e64980',
    '#1c7ed6', '#f76707', '#ae3ec9', '#495057', '#2b8a3e', '#c2255c', '#087f5b'];
  function ossCatColor(cats, cat) {
    const i = cats.indexOf(cat);
    return OSS_CAT_COLORS[(i < 0 ? 0 : i) % OSS_CAT_COLORS.length];
  }
  function renderOssCard(item, cats) {
    const color = ossCatColor(cats, item.category || '');
    const name = escapeHtml(item.name || '');
    const desc = escapeHtml(String(item.description || '').slice(0, 96));
    const created = escapeHtml(item.createdAt || '');
    const stars = Number(item.stars || 0);
    const starsTxt = stars >= 1000 ? `★ ${(stars / 1000).toFixed(1)}k` : (stars ? `★ ${stars}` : '');
    // #OSS-COVER: 优先用仓库内置 WebP（快、不受 GitHub 图床限流），没有再回退外链。
    const cover = item.localCover ? escapeHtml('static/' + item.localCover) : (item.cover ? escapeHtml(item.cover) : '');
    const initial = escapeHtml(((item.name || '开').slice(0, 1) || '开').toUpperCase());
    // #231 有封面时封面自带仓库名/描述/Stars：正文省略标题与 stars，alt 设为项目名兼顾无障碍
    // #OSS-COVER: 先显示分类色块 + 首字占位，封面加载成功后再覆盖。
    // 旧逻辑只在 onerror 时才显示占位：弱网/本地预览时图片长时间 pending 会留白。
    const coverHtml = cover
      ? `<div class="oss-cover" style="--oss-accent:${color}"><img src="${cover}" alt="${name}" loading="lazy" onload="this.nextElementSibling.style.display='none'" onerror="this.style.display='none'"><div class="oss-cover-fallback" style="display:flex">${initial}</div></div>`
      : `<div class="oss-cover" style="--oss-accent:${color}"><div class="oss-cover-fallback" style="display:flex">${initial}</div></div>`;
    const titleHtml = cover ? '' : `<h3 class="oss-title">${name}</h3>`;
    const cardClass = cover ? 'oss-card oss-card--covered' : 'oss-card';
    const isNew = item.isNew ? '<span class="oss-new">NEW</span>' : '';
    const meta = [created ? `<span class="oss-date">创建于 ${created}</span>` : '',
      (!cover && starsTxt) ? `<span class="oss-stars">${escapeHtml(starsTxt)}</span>` : ''].filter(Boolean).join('');
    let badges = (item.tags || []).slice(0, 3).map((t) => `<span class="oss-badge">${escapeHtml(t)}</span>`).join('');
    // 同一仓库的第二篇中文解读：去重后合并成角标链接，不占按钮行、不丢文章入口。
    const csdn2 = item.csdn2Url ? sanitizeHttpUrl(item.csdn2Url) : '';
    if (csdn2) badges += `<a class="oss-badge oss-badge-link" href="${escapeHtml(csdn2)}" target="_blank" rel="noopener noreferrer">解读 ② ↗</a>`;
    const gh = item.githubUrl ? sanitizeHttpUrl(item.githubUrl) : '';
    const gh2 = item.secondUrl ? sanitizeHttpUrl(item.secondUrl) : '';
    const csdn = item.csdnUrl ? sanitizeHttpUrl(item.csdnUrl) : '';
    // 一个条目关联两个仓库时（如 OpenSpec + Superpowers）并列出第二个入口。
    const linkBtns = [
      gh ? `<a class="oss-btn primary" href="${escapeHtml(gh)}" target="_blank" rel="noopener noreferrer">GitHub ↗</a>` : '',
      gh2 ? `<a class="oss-btn" href="${escapeHtml(gh2)}" target="_blank" rel="noopener noreferrer">GitHub ② ↗</a>` : '',
      csdn ? `<a class="oss-btn" href="${escapeHtml(csdn)}" target="_blank" rel="noopener noreferrer">中文解读 ↗</a>` : ''
    ].filter(Boolean);
    // #OSS-STAR: 收藏星标放在按钮行、与 GitHub / 中文解读并排（按钮 flex:1 平分，
    // 星标固定宽度），点一下收藏、再点取消。状态由工作台 favorites 的 key 判断。
    const oid = escapeHtml(String(item.id || item.name || ''));
    const favKey = '开源项目:开源项目探索:' + (item.name || oid);
    const faved = state.workspace.favorites.some((f) => f.key === favKey);
    const star = `<button type="button" class="oss-star${faved ? ' faved' : ''}"` +
      ` data-oss-fav="${oid}" aria-pressed="${faved}"` +
      ` title="${faved ? '取消收藏' : '收藏到工作台'}" aria-label="${faved ? '取消收藏' : '收藏到工作台'}">` +
      `${faved ? '★' : '☆'}</button>`;
    const links = linkBtns.concat(star).join('');
    return `<article class="${cardClass}" style="--oss-accent:${color}">${coverHtml}
      <div class="oss-body">
        <div class="oss-cat">${escapeHtml(item.category || '')}${isNew}</div>
        ${titleHtml}
        <p class="oss-desc">${desc}</p>
        ${badges ? `<div class="oss-badges">${badges}</div>` : ''}
        ${meta ? `<div class="oss-meta">${meta}</div>` : ''}
        ${links ? `<div class="oss-links">${links}</div>` : ''}
      </div></article>`;
  }
  function ossMatches(p, needle) {
    if (!needle) return true;
    const hay = [p.name, p.description, p.category, p.articleTitle, p.ghDesc,
      p.url, p.githubUrl, p.secondUrl, p.csdnUrl, ...(p.tags || [])]
      .map((v) => String(v || '')).join(' ').toLowerCase();
    return hay.indexOf(needle) >= 0;
  }
  // #240: 前线快报（静态端）。数据来自 news.js 的快照，来源筛选 + 关键词 + 分批展开。
  // #244: 「立即刷新快报」——静态站没有抓取能力，重新拉一次快照文件即可。
  function reloadNewsSnapshot() {
    return new Promise(function (resolve, reject) {
      var tag = document.createElement('script');
      tag.src = './news.js?t=' + Date.now();
      tag.async = true;
      tag.onload = function () {
        tag.remove();
        var payload = window.APP_NEWS;
        resolve(payload && Array.isArray(payload.events) ? payload : null);
      };
      tag.onerror = function () {
        tag.remove();
        reject(new Error('news.js 拉取失败'));
      };
      document.head.appendChild(tag);
    });
  }

  function newsEvents() {
    return newsData().events;
  }

  function newsMatches(item, needle) {
    if (!needle) return true;
    const blob = [item.title, item.summary, item.source_line, item.emotion_tag]
      .map((v) => String(v || ''))
      .join(' ')
      .toLowerCase();
    return blob.indexOf(needle) !== -1;
  }

  // #244: 来源 / 区域筛选与线上快报页一致——多选，默认全选；null 表示「全部」。
  function newsFeeds() {
    // 与 Streamlit 端一致：大小写敏感的字典序（大写在前，所以 CSDN 排在 anthropic 前）
    const list = (newsData().feeds || []).slice().sort((a, b) => {
      const x = String(a.name);
      const y = String(b.name);
      return x < y ? -1 : x > y ? 1 : 0;
    });
    if (list.length) return list;
    // 老版 news.js 没有 feeds，退化成按 source_line 归一
    return newsData().sources.map((s) => ({ name: s.name, count: s.count }));
  }

  function newsRegions() {
    return newsData().regions || [];
  }

  function newsPickSet(key, options) {
    const picked = state[key];
    if (!Array.isArray(picked)) return options.map((o) => o.name);
    return options.map((o) => o.name).filter((n) => picked.indexOf(n) !== -1);
  }

  function newsTimeWindowSeconds() {
    return { '24小时': 24 * 3600, '3天': 3 * 24 * 3600, '7天': 7 * 24 * 3600, '30天': 30 * 24 * 3600 }[
      state.newsWindow || '全部'
    ];
  }

  function newsMatches(item, needle) {
    if (!needle) return true;
    const blob = [item.title, item.summary, item.source_line, item.emotion_tag]
      .concat(item.sources || [])
      .map((v) => String(v || ''))
      .join(' ')
      .toLowerCase();
    return blob.indexOf(needle) !== -1;
  }

  function newsFiltered() {
    const feeds = newsPickSet('newsFeeds', newsFeeds());
    const regions = newsPickSet('newsRegions', newsRegions());
    const needle = String(state.newsQuery || '').trim().toLowerCase();
    const windowSeconds = newsTimeWindowSeconds();
    const nowSeconds = Date.now() / 1000;
    const cat = state.newsCat || '全部';
    return newsEvents().filter((item) => {
      if (cat !== '全部' && (item.category || '行业动态') !== cat) return false;
      if (feeds.length && !(item.sources || []).some((f) => feeds.indexOf(f) !== -1)) return false;
      if (regions.length && !(item.regions || []).some((r) => regions.indexOf(r) !== -1)) return false;
      if (windowSeconds) {
        const ts = Number(item.timestamp) || 0;
        if (!ts || nowSeconds - ts > windowSeconds) return false;
      }
      return newsMatches(item, needle);
    });
  }

  // 一排可点选的胶囊：已选=实底，未选=描边。点一下切换，等价线上 multiselect。
  function newsChips(kind, options, picked) {
    return options
      .map((opt) => {
        const on = picked.indexOf(opt.name) !== -1;
        const attr = kind === 'feed' ? 'data-news-feed' : 'data-news-region';
        const dot = on
          ? '<span class="news-chip-x" aria-hidden="true">×</span>'
          : kind === 'region'
          ? ''
          : '<span class="news-chip-ext" aria-hidden="true">↗</span>';
        return (
          `<button type="button" class="news-chip${on ? ' on' : ''}" ${attr}="${escapeHtml(opt.name)}"` +
          ` aria-pressed="${on}" title="${escapeHtml(opt.name)}（${opt.count} 条）">` +
          `${escapeHtml(opt.name)}${dot}</button>`
        );
      })
      .join('');
  }

  // #246: 与 Streamlit 快报页同构——daily-hero / daily-banner + daily-digest 日期分组
  function newsHeroHtml(total, sourceCount, updated) {
    return `<section class="daily-hero">
        <div class="daily-hero-head">
          <div class="daily-hero-title">每日AI快讯热闻</div>
          <div class="daily-hero-meta">
            <span class="daily-hero-cat">AI快讯</span>
            <span class="daily-hero-dot">·</span><span>${escapeHtml(updated)}更新</span>
            <span class="daily-hero-dot">·</span><span>AI小集</span>
            <span class="daily-hero-stats">多源聚合 · 每日更新</span>
          </div>
        </div>
        <div class="daily-banner" role="group" aria-label="每日AI快讯">
          <span class="daily-banner-paper" aria-hidden="true">NEWS</span>
          <span class="daily-banner-copy"><b>每日AI快讯</b><small>AI行业资讯 · 热点 · 融资 · 产品动态</small></span>
          <button type="button" class="daily-refresh" data-news-refresh aria-label="立即刷新快报" title="重新拉取最新快照"${
            state.newsRefreshing ? ' data-busy="1"' : ''
          }>
            <span class="daily-refresh-spin" aria-hidden="true">⟳</span>
            <span class="daily-refresh-label">立即刷新快报</span>
          </button>
        </div>
        <p class="daily-intro">实时聚合 AI 行业的最新资讯、热点、融资与产品动态，按日期归档，助你一页看全人工智能领域的最新趋势与重大事件。</p>
      </section>`;
  }

  const NEWS_WEEKDAY_CN = ['周一', '周二', '周三', '周四', '周五', '周六', '周日'];

  function newsDayLabel(item) {
    const ts = Number(item.timestamp) || 0;
    if (ts > 0) {
      const dt = new Date(ts * 1000);
      const idx = (dt.getDay() + 6) % 7;
      return `${dt.getMonth() + 1}月${dt.getDate()}·${NEWS_WEEKDAY_CN[idx]}`;
    }
    const raw = String(item.published_at || '');
    const hit = raw.match(/^(\d{4})-(\d{2})-(\d{2})/);
    if (hit) {
      const dt = new Date(Number(hit[1]), Number(hit[2]) - 1, Number(hit[3]));
      const idx = (dt.getDay() + 6) % 7;
      return `${Number(hit[2])}月${Number(hit[3])}·${NEWS_WEEKDAY_CN[idx]}`;
    }
    return '更早';
  }

  function newsGroupByDay(list) {
    const buckets = new Map();
    list.forEach((item) => {
      const label = newsDayLabel(item);
      if (!buckets.has(label)) buckets.set(label, []);
      buckets.get(label).push(item);
    });
    return Array.from(buckets.entries());
  }

  // 线上 .digest-item：左图右文，标题 2 行、摘要 2 行，脚注是分类 / 来源 / 相对时间
  function newsDigestEntry(item) {
    const url = sanitizeHttpUrl(item.link);
    const image = sanitizeHttpUrl(item.image || '');
    const summary = String(item.summary || '').replace(/^核心看点：/, '').trim() || '点击标题查看完整内容。';
    const rel = String(item.relative_time || '');
    const thumb = image
      ? `<span class="news-thumb digest-thumb"><img src="${escapeHtml(image)}" alt="" loading="lazy" referrerpolicy="no-referrer" onerror="this.parentNode.style.display='none'" /></span>`
      : '';
    return `<article class="digest-item">
        ${thumb}
        <div class="digest-body">
          <h3 class="digest-title"><a href="${escapeHtml(url)}" target="_blank" rel="noopener noreferrer">${escapeHtml(
      item.title || '无标题'
    )}</a></h3>
          <p class="digest-summary">${escapeHtml(summary)}</p>
          <div class="digest-foot">
            <span class="digest-cat">${escapeHtml(item.category || '行业动态')}</span>
            <span class="digest-source">来源：${escapeHtml(item.source_line || item.source || '未知来源')}</span>
            ${rel ? `<span class="digest-time">${escapeHtml(rel)}</span>` : ''}
          </div>
        </div>
      </article>`;
  }

  // 线上分页器：首页/末页常驻，中间展开当前页 ±2，其余用省略号
  function newsPageWindow(current, total) {
    const cur = Math.min(Math.max(1, current), total);
    if (total <= 7) return Array.from({ length: total }, (_, i) => i + 1);
    const pages = new Set([1, total, cur]);
    for (let i = Math.max(1, cur - 2); i <= Math.min(total, cur + 2); i++) pages.add(i);
    if (cur <= 3) [1, 2, 3, 4, 5].forEach((n) => pages.add(n));
    if (cur >= total - 2) [total - 4, total - 3, total - 2, total - 1, total].forEach((n) => pages.add(n));
    const sorted = Array.from(pages).filter((n) => n >= 1 && n <= total).sort((a, b) => a - b);
    const out = [];
    sorted.forEach((n, i) => {
      if (i && n - sorted[i - 1] > 1) out.push('…');
      out.push(n);
    });
    return out;
  }

  function renderNewsPanel() {
    const feeds = newsFeeds();
    const regions = newsRegions();
    const pickedFeeds = newsPickSet('newsFeeds', feeds);
    const pickedRegions = newsPickSet('newsRegions', regions);
    const categories = (newsData().categories || []).filter((c) => c.name === '全部' || c.count > 0);
    const all = newsFiltered();
    const pageSize = NEWS_DIGEST_PAGE_SIZE;
    const totalPages = Math.max(1, Math.ceil(all.length / pageSize));
    const page = Math.min(Math.max(1, state.newsPage || 1), totalPages);
    const pageEvents = all.slice((page - 1) * pageSize, page * pageSize);
    const groups = newsGroupByDay(pageEvents);
    const updated = newsStamp(newsData().updated_ts);
    const loading = !newsEvents().length;

    const digest = loading
      ? '<section class="daily-digest"><div class="daily-digest-head">每日快讯 <span>按日期归档 · 实时更新</span></div><div class="digest-day"><p class="empty">快报快照加载中…（首次打开需要下载约 1MB 数据）</p></div></section>'
      : `<section class="daily-digest"><div class="daily-digest-head">每日快讯 <span>按日期归档 · 实时更新</span></div>
          ${
            categories.length
              ? `<div class="news-cat-pills" role="group" aria-label="快讯分类">${categories
                  .map((c) => {
                    const on = (state.newsCat || '全部') === c.name;
                    return `<button type="button" class="news-cat-pill${on ? ' on' : ''}" data-news-cat="${escapeHtml(
                      c.name
                    )}" aria-checked="${on}" role="radio">${escapeHtml(c.name)}</button>`;
                  })
                  .join('')}</div>`
              : ''
          }
          ${
            groups.length
              ? groups
                  .map(
                    ([label, events]) =>
                      `<section class="digest-day"><h2 class="digest-day-label"><span class="digest-day-mark" aria-hidden="true"></span>${escapeHtml(
                        label
                      )}</h2><div class="digest-list">${events.map(newsDigestEntry).join('')}</div></section>`
                  )
                  .join('')
              : '<div class="digest-day"><p class="empty">当前筛选下没有快报，放宽来源 / 区域或清空关键词试试。</p></div>'
          }
        </section>`;

    const pager =
      totalPages > 1
        ? `<nav class="news-pager" aria-label="快报分页">
            <button type="button" class="news-page-btn" data-news-page="${page - 1}"${page <= 1 ? ' disabled' : ''}>上一页</button>
            ${newsPageWindow(page, totalPages)
              .map((n) =>
                n === '…'
                  ? '<span class="news-page-gap">…</span>'
                  : `<button type="button" class="news-page-btn${n === page ? ' on' : ''}" data-news-page="${n}">${n}</button>`
              )
              .join('')}
            <button type="button" class="news-page-btn" data-news-page="${page + 1}"${
            page >= totalPages ? ' disabled' : ''
          }>下一页</button>
            <span class="news-page-total">共 ${totalPages} 页 · ${all.length} 条</span>
          </nav>`
        : '';

    return `<section class="main-panel"><div class="toolboard news-board">
      ${newsHeroHtml(newsEvents().length, feeds.length, updated)}
      <div class="news-filter-head">关键词筛选</div>
      <div class="oss-searchbar news-searchbar">
        <span class="oss-search-icon" aria-hidden="true">⌕</span>
        <input type="search" class="oss-search-input" data-news-search
          placeholder="例如：OpenAI / Agent / 模型 / 论文" aria-label="关键词筛选"
          value="${escapeHtml(state.newsQuery || '')}" />
      </div>
      ${
        feeds.length
          ? `<div class="news-filter-head mt">来源筛选</div>
             <div class="news-chips">${newsChips('feed', feeds, pickedFeeds)}</div>`
          : ''
      }
      ${
        regions.length
          ? `<div class="news-filter-head mt">区域筛选</div>
             <div class="news-chips">${newsChips('region', regions, pickedRegions)}</div>`
          : ''
      }
      <div class="news-filter-head mt">时间范围</div>
      <select class="news-window" data-news-window aria-label="时间范围">
        ${['全部', '24小时', '3天', '7天', '30天']
          .map((w) => `<option value="${w}"${(state.newsWindow || '全部') === w ? ' selected' : ''}>${w}</option>`)
          .join('')}
      </select>
      <p class="news-tip">提示：来源/区域筛选留空表示不筛选；选择具体「时间范围」时会排除发布时间无法解析的条目。</p>
      <p class="news-count-sr" data-news-count aria-live="polite">找到 ${all.length} / ${newsEvents().length} 条快报</p>
      ${digest}
      ${pager}
    </div></section>`;
  }

  function renderOssPanel() {
    const projects = data.ossProjects || [];
    const cats = data.ossCategories || [];
    const chosen = state.ossCat || '全部';
    const needle = String(state.ossQuery || '').trim().toLowerCase();
    let shown = chosen === '全部' ? projects : projects.filter((p) => (p.category || '') === chosen);
    shown = shown.filter((p) => ossMatches(p, needle));
    // #OSS-SIDEBAR: 分类胶囊已移到左侧栏，主区只保留搜索框 + 计数 + 卡片，
    // 首屏不再被一长排分类挤占。
    const cards = shown.length ? shown.map((p) => renderOssCard(p, cats)).join('')
      : '<div class="empty">没有匹配的开源项目，换个关键词试试。</div>';
    // #247: 默认视图（全部 + 无搜索词）先铺「高星仓库精选」当入口，
    // 再进入开源项目网格；筛选或搜索时只留项目结果。
    const showSkillHot = chosen === '全部' && !needle;
    const skillHot = showSkillHot ? skillHotspotsHtml() : '';
    const countText = needle
      ? `找到 ${shown.length} / ${projects.length} 个开源项目`
      : `找到 ${shown.length} / ${projects.length} 个开源项目 · 按 GitHub 仓库归档`;
    return `<section class="main-panel"><div class="toolboard">
      <div class="oss-searchbar">
        <span class="oss-search-icon" aria-hidden="true">⌕</span>
        <input type="search" class="oss-search-input" data-oss-search
          placeholder="搜索项目名称、简介、标签或分类…"
          aria-label="搜索开源项目" value="${escapeHtml(state.ossQuery || '')}" />
      </div>
      ${skillHot}
      <p class="oss-count" data-oss-count aria-live="polite">${countText}</p>
      <div class="oss-grid">${cards}</div>
    </div></section>`;
  }

  function renderDiscoverPanel() {
    const today = todayCn();
    const picks = dailyPicks(allItemsForDiscovery(), today, 3);
    const cards = picks.length
      ? picks.map((item) => {
          const name = escapeHtml(item.name || '');
          const safe = item.url ? sanitizeHttpUrl(item.url) : '';
          const desc = escapeHtml(String(item.description || '').slice(0, 120));
          const tags = (item.tags || []).slice(0, 6).map((t) => `<span class="panel-badge">${escapeHtml(t)}</span>`).join('');
          const link = safe ? `<a class="panel-btn" href="${escapeHtml(safe)}" target="_blank" rel="noopener noreferrer">打开工具 ↗</a>` : '';
          return `<article class="panel-card discover-card">
            <div class="panel-card-head"><h3>${name}</h3>${tags}</div>
            <p class="panel-desc">${desc}</p>
            <div class="panel-actions">${link}<button class="panel-btn subtle" type="button" data-add-discover="${escapeHtml(item.id || item.name)}">收藏</button></div>
          </article>`;
        }).join('')
      : '<div class="empty">暂无可发现的条目。</div>';
    return `<section class="main-panel"><div class="toolboard">
      <div class="panel-intro"><h2>每日发现</h2>
        <p>今天的发现（${today}）——按日期从全站条目里稳定挑选，刷新不变，可分享给同事。</p></div>
      <div class="panel-grid">${cards}</div>
    </div></section>`;
  }

  function renderPathsPanel() {
    const paths = normalizedLearningPaths();
    const cards = paths.length
      ? paths.map((path) => {
          const steps = path.steps.map((step, i) => {
            const safe = step.url ? sanitizeHttpUrl(step.url) : '';
            const name = escapeHtml(step.name || step.label);
            const bad = step.url && isBadLink(step.url);
            const label = escapeHtml(step.label);
            const node = safe
              ? `<a href="${escapeHtml(safe)}" target="_blank" rel="noopener noreferrer">${name}</a>${bad ? ' <span class="mini-warn">⚠️ 链接异常</span>' : ''}`
              : name;
            return `<li><span class="path-step-kind">${escapeHtml(step.kind)}</span> ${node}<div class="path-step-label">${label}</div></li>`;
          }).join('');
          return `<article class="panel-card path-card">
            <div class="panel-card-head"><h3>${escapeHtml(path.title)}</h3><span class="panel-badge">${escapeHtml(path.roles.join(' / '))}</span></div>
            <p class="panel-desc">${escapeHtml(path.summary)}</p>
            <ol class="panel-list path-steps">${steps}</ol>
            <button class="panel-btn subtle" type="button" data-add-path="${escapeHtml(path.id)}">收藏此路径</button>
          </article>`;
        }).join('')
      : '<div class="empty">暂无学习路径。</div>';
    return `<section class="main-panel"><div class="toolboard">
      <div class="panel-intro"><h2>学习路径</h2>
        <p>把学习网站、工具与场景配方按先后顺序串成路线，照着走就能从入门到落地。节点链接复用全站真实条目。</p></div>
      <div class="panel-grid">${cards}</div>
    </div></section>`;
  }

  // #204: 与 core/pure.py 同构——决策方案对比回放（Markdown）。
  const DECISION_AXIS_LABELS = {
    price: '价格', openSource: '开源', api: 'API/SDK', chinese: '中文', scenario: '场景', maintenance: '维护'
  };

  function decisionReplayTable(records) {
    const usable = (records || []).filter((r) => r && r.decision && typeof r.decision === 'object')
      .map((r) => ({ name: String(r.name || '未命名方案'), decision: r.decision }));
    if (usable.length < 2) return '';
    const mdCell = (v) => String(v == null ? '' : v).trim().replace(/\\/g, '\\\\').replace(/\|/g, '\\|').replace(/\r?\n/g, ' ') || '待补充';
    const topLine = (d) => {
      const r = Array.isArray(d.ranking) ? d.ranking[0] : null;
      if (!r) return '（无排名）';
      return r.score != null ? `${r.name}（${r.score} 分）` : String(r.name || '');
    };
    const constraintLine = (d) => {
      const labels = [['open', '开源'], ['api', 'API/SDK'], ['chinese', '中文'], ['free', '免费'], ['private', '私有部署']];
      const active = labels.filter(([k]) => d[k]).map(([, l]) => l);
      return active.length ? active.join('、') : '无';
    };
    const weightLine = (d) => {
      const w = d.weights || {};
      const parts = Object.keys(DECISION_AXIS_LABELS).filter((k) => k in w).map((k) => `${DECISION_AXIS_LABELS[k]}${w[k]}`);
      return parts.length ? parts.join('、') : '未设置';
    };
    const headers = usable.map((u) => u.name);
    const lines = [
      '| 对比项 | ' + headers.map(mdCell).join(' | ') + ' |',
      '| --- | ' + headers.map(() => '---').join(' | ') + ' |'
    ];
    const dims = [
      ['解决场景', (d) => String(d.task || '').trim() || '（未填写）'],
      ['硬约束', constraintLine],
      ['权重设置', weightLine],
      ['首选方案', topLine]
    ];
    dims.forEach(([label, fn]) => {
      lines.push('| ' + label + ' | ' + usable.map((u) => mdCell(fn(u.decision))).join(' | ') + ' |');
    });
    return lines.join('\n') + '\n';
  }

  function markdownToHtml(md) {
    // 只用于回放表：转义后按行/单元格拼一个简单表格，避免引入完整 Markdown 依赖。
    const rows = md.split('\n').filter((line) => line.trim().startsWith('|'));
    if (!rows.length) return '';
    const cells = (line) => line.split('|').slice(1, -1).map((c) => c.trim().replace(/\\\|/g, '|'));
    const isSep = (line) => line.replace(/[|\s-]/g, '') === '';
    let html = '<table class="replay-table"><thead><tr>';
    cells(rows[0]).forEach((c) => { html += `<th>${escapeHtml(c)}</th>`; });
    html += '</tr></thead><tbody>';
    rows.slice(1).forEach((line) => {
      if (isSep(line)) return;
      html += '<tr>';
      cells(line).forEach((c) => { html += `<td>${escapeHtml(c)}</td>`; });
      html += '</tr>';
    });
    return html + '</tbody></table>';
  }

  function decisionReplayHtml() {
    const records = state.workspace.favorites.filter((f) => f.kind === '决策记录');
    if (records.length < 2) {
      return records.length === 1
        ? '<p class="panel-note">方案回放：再保存一份不同配置的决策记录，即可并列对比。</p>'
        : '';
    }
    const checked = new Set(state.decisionReplayPicks || []);
    const picks = records.filter((r) => checked.has(String(r.key))).length >= 2
      ? records.filter((r) => checked.has(r.key))
      : records.slice(0, 2);
    const md = decisionReplayTable(picks);
    const toggles = records.map((r, i) => `<label class="replay-pick"><input type="checkbox" data-replay-pick="${escapeHtml(r.key)}" ${picks.some((p) => p.key === r.key) ? 'checked' : ''} /> ${escapeHtml(r.name)}</label>`).join('');
    return `<div class="decision-replay"><p class="panel-label">方案回放对比（工作台里已保存的决策记录）</p>
      <div class="replay-picks">${toggles}</div>${md ? markdownToHtml(md) : '<p class="panel-note">请至少勾选 2 份方案。</p>'}</div>`;
  }

  function renderRecipesPanel() {
    const recipes = data.recipes || [];
    state.recipeSearch = state.recipeSearch || '';
    state.recipeRole = state.recipeRole || '全部';
    const key = state.recipeSearch.trim().toLowerCase();
    const categories = ['全部', ...Array.from(new Set(recipes.map((r) => r.category).filter(Boolean)))];
    const selected = selectedCategory('场景配方');
    const matched = filterRecipes(recipes, key, selected, state.recipeRole);
    const roles = ['全部', ...recipeRoles(recipes)];
    const countMap = { 全部: recipes.length };
    categories.forEach((category) => {
      countMap[category] = recipes.filter((r) => r.category === category).length;
    });
    const roleCountMap = { 全部: recipes.length };
    roles.forEach((role) => {
      roleCountMap[role] = recipes.filter((r) => (r.roles || []).indexOf(role) !== -1).length;
    });
    const allDone = recipes.reduce((sum, r) => sum + recipeProgress(r, state.recipeProgress).done, 0);
    const allTotal = recipes.reduce((sum, r) => sum + ((r.checklist || []).length), 0);
    const activeFilters = [];
    if (selected !== '全部') activeFilters.push('分类：' + selected);
    if (state.recipeRole !== '全部') activeFilters.push('角色：' + state.recipeRole);
    if (key) activeFilters.push('关键词：' + state.recipeSearch.trim());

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
                <p class="panel-label">验收清单（勾选即记录执行进度）</p>
                <ul class="panel-list checklist">${(recipe.checklist || []).map((item, stepIdx) => {
                  const checked = Boolean((state.recipeProgress[id] || {})[String(stepIdx)]);
                  return `<li><label class="check-item"><input type="checkbox" data-recipe-step="${id}" data-step-index="${stepIdx}" ${checked ? 'checked' : ''} /><span>${escapeHtml(item)}</span></label></li>`;
                }).join('')}</ul>
                ${(() => { const p = recipeProgress(recipe, state.recipeProgress); return p.total ? `<div class="recipe-progress" role="progressbar" aria-valuenow="${p.percent}" aria-valuemin="0" aria-valuemax="100"><div class="recipe-progress-bar" style="width:${p.percent}%"></div><span>已完成 ${p.done}/${p.total} 项（${p.percent}%）</span></div>` : ''; })()}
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
            <div class="alt-cats" role="group" aria-label="适用角色">
              <span class="alt-cats-label">适用角色：</span>
              ${roles.map((role) => `<button type="button" class="alt-chip${state.recipeRole === role ? ' active' : ''}" data-recipe-role="${escapeHtml(role)}" aria-pressed="${state.recipeRole === role}">${escapeHtml(role)} <span class="chip-count">${roleCountMap[role] || 0}</span></button>`).join('')}
            </div>
          </div>
          <div class="meta-row"><span>当前栏目：场景配方</span><span>结果：${matched.length} / ${recipes.length} · 验收进度 ${allDone}/${allTotal} 项</span></div>
          ${activeFilters.length ? `<div class="filter-banner" role="status">当前筛选：${activeFilters.map((f) => `<span class="filter-tag">${escapeHtml(f)}</span>`).join('')}<button type="button" class="filter-clear" data-recipe-filter-clear>清除筛选</button></div>` : ''}
          <div class="panel-grid">${cards}</div>
        </div>
      </section>
    `;
  }

  function decisionPayload() {
    // #181: 借入的分类（MCP/Prompt/OpenClaw）已经在 AI资源库 的 payload 里，
    // 这里按 tabSources 取即可，别再硬编码栏目名。
    return Object.keys(data.tabSources || {})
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
          <label class="decision-name-field">给这份方案起个名字（便于回放对比）
            <input class="search-input" data-decision-plan-name value="${escapeHtml(state.decisionPlanName)}" placeholder="例如：优先开源 / 只看免费" />
          </label>
          <div class="decision-actions">
            <button class="panel-btn" type="button" data-fav-decision>把首选方案加入工作台</button>
            <button class="panel-btn subtle" type="button" data-save-decision>保存决策记录（约束 / 权重 / 排名）</button>
          </div>
          ${decisionReplayHtml()}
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

  // #OSS: 技术资源库顶部姊妹项目介绍卡已下线——QA Toolkit 等项目已收进
  // 「开源项目探索」栏，避免同一项目在两栏重复展示。

  // #170: 资源对比从「两个折叠面板各填一次下拉」改成一组选项切换：测试工具 /
  // 学习资源一次只显示一种，条目用可点 chip 勾选（最多 3 个）。Streamlit 端
  // 同步用 st.pills 实现，两端结构 / 维度 / 选中上限一致。
  const COMPARE_SUBJECTS = { tool: '测试工具', learning: '学习资源' };
  const COMPARE_METRICS = {
    tool: ['价格', '开源', 'API', '中文支持', '适用场景', '官网'],
    learning: ['类型', '免费程度', '中文支持', '内容形式', '官网']
  };

  function comparePools(payload, filtered) {
    if (state.activeTab !== '技术资源库') return [{ kind: 'tool', subject: '资源', items: filtered }];
    const toolCats = data.testCategories || [];
    const siteCats = data.learningSitesCategories || [];
    // #222: 大分类改造后 category 是「测试工具/学习资源...」，原子分类下沉到
    // subcategory，对比池按 subcategory 判断归属。
    const atomOf = (it) => it.subcategory || it.category || '';
    return [
      { kind: 'tool', subject: COMPARE_SUBJECTS.tool, items: filtered.filter((it) => toolCats.indexOf(atomOf(it)) !== -1) },
      { kind: 'learning', subject: COMPARE_SUBJECTS.learning, items: filtered.filter((it) => siteCats.indexOf(atomOf(it)) !== -1) }
    ].filter((p) => p.items.length);
  }

  function compareLabel(item, suffix) {
    const name = String(item.name || '未命名').trim() || '未命名';
    const domain = getDomain(item.url || '') || '未知域名';
    return name + ' · ' + domain + (suffix ? ' (' + suffix + ')' : '');
  }

  function compareContext() {
    const payload = getTabPayload(state.activeTab);
    const filtered = filterItems(payload.items, state.search, selectedCategory(state.activeTab));
    const pools = comparePools(payload, filtered);
    const pool = pools.find((p) => p.kind === state.compareKind) || pools[0] || { kind: 'tool', subject: '资源', items: [] };
    const seen = new Set();
    const options = pool.items.map((item, i) => {
      const base = compareLabel(item, 0);
      const label = seen.has(base) ? compareLabel(item, i + 1) : base;
      seen.add(label);
      return { label: label, item: item };
    });
    const chosen = (state.compareSelection[pool.kind] || []).filter((l) => seen.has(l)).slice(0, 3);
    state.compareSelection[pool.kind] = chosen;
    return { pools: pools, pool: pool, options: options, chosen: chosen };
  }

  function comparePrice(item) {
    const compare = item.compare || {};
    const raw = String(compare.price || '').trim();
    if (raw) return raw;
    const tags = (item.tags || []).map((t) => String(t).trim().toLowerCase()).filter(Boolean);
    const tagBlob = tags.join(' ');
    const outer = ['priceModel', 'pricing', 'price', 'billing'].map((key) => String(item[key] || '').trim()).find(Boolean);
    if (outer) return outer;
    if (/免费|free|trial|试用/.test(tagBlob)) return /试用|trial/.test(tagBlob) ? '免费试用' : '免费';
    if (/开源|open source|opensource/.test(tagBlob)) return '免费/开源';
    if (/付费|收费|订阅|pro/.test(tagBlob)) return '付费';
    const blob = itemSearchText(item).toLowerCase();
    if (/免费试用|free trial/.test(blob)) return '免费试用';
    if (/开源|免费|free|opensource|open source/.test(blob)) return '免费/开源';
    if (/付费|收费|订阅|pro|subscription/.test(blob)) return '付费';
    return '待补充';
  }

  function compareFlag(item, key, positive, negative) {
    const compare = item.compare || {};
    if (Object.prototype.hasOwnProperty.call(compare, key)) {
      const raw = compare[key];
      if (typeof raw === 'boolean') return raw ? '是' : '否';
      const text = String(raw || '').trim();
      if (text) return text;
    }
    const tags = (item.tags || []).map((t) => String(t).trim().toLowerCase()).join(' ');
    if (positive.some((k) => tags.indexOf(k) !== -1)) return '是';
    if (negative.some((k) => tags.indexOf(k) !== -1)) return '否';
    const blob = (itemSearchText(item) + ' ' + JSON.stringify(compare)).toLowerCase();
    if (positive.some((k) => blob.indexOf(k) !== -1)) return '是';
    if (negative.some((k) => blob.indexOf(k) !== -1)) return '否';
    return '待补充';
  }

  function compareValue(item, metric) {
    const compare = item.compare || {};
    if (metric === '类型') return String(item.category || '待补充');
    if (metric === '价格' || metric === '免费程度') return comparePrice(item);
    if (metric === '开源') return compareFlag(item, 'openSource', ['开源', 'open source', 'opensource', 'github', 'apache', 'mit'], ['闭源', 'closed source', 'proprietary', '商业版']);
    if (metric === 'API') return compareFlag(item, 'api', ['api', 'sdk', '开发者', 'developer', '接口', 'rest'], ['无api', 'no api']);
    if (metric === '中文支持') return compareFlag(item, 'chinese', ['中文', '国产', '国内', 'china', 'zh'], ['english only', '仅英文', '英文', 'english']);
    if (metric === '内容形式') {
      const blob = (String(item.description || '') + ' ' + (item.tags || []).join(' ')).toLowerCase();
      if (/视频|课程|教程|讲座/.test(blob)) return '视频 / 课程';
      if (/文档|手册|规范|文档库/.test(blob)) return '文档';
      if (/社区|论坛|问答|讨论/.test(blob)) return '社区 / 问答';
      return '图文';
    }
    if (metric === '适用场景') {
      const scenarios = compare.scenarios;
      if (Array.isArray(scenarios) && scenarios.length) return scenarios.slice(0, 3).join(' / ');
      return scenarios ? String(scenarios) : '待补充';
    }
    if (metric === '官网') return getDomain(item.url || '') || '待补充';
    return '待补充';
  }

  function compareUnknown(value) {
    const text = String(value || '').trim();
    return !text || ['待补充', '未知', 'N/A', '-'].indexOf(text) !== -1;
  }

  // 导出对比表：与 core/pure.py 的 comparison_markdown 同构，双端口径一致。
  function mdCell(value) {
    return String(value == null ? '' : value).trim()
      .replace(/\\/g, '\\\\').replace(/\|/g, '\\|').replace(/\r\n|\r|\n/g, ' ') || '待补充';
  }

  function comparisonMarkdown(headers, rows, title, note) {
    const cols = (headers || []).map((h, i) => String(h == null ? '' : h).trim() || ('项' + (i + 1)));
    const lines = ['# ' + (title || '工具横向对比'), ''];
    if (note) lines.push(note, '');
    if (!cols.length || !rows || !rows.length) {
      lines.push('（暂无对比数据）');
      return lines.join('\n') + '\n';
    }
    lines.push('| 对比维度 | ' + cols.map(mdCell).join(' | ') + ' |');
    lines.push('| --- | ' + cols.map(() => '---').join(' | ') + ' |');
    rows.forEach((row) => {
      if (!Array.isArray(row)) return;
      const dim = mdCell(row[0] == null ? '' : row[0]);
      const cells = cols.map((_, i) => mdCell(i + 1 < row.length ? row[i + 1] : ''));
      lines.push('| ' + dim + ' | ' + cells.join(' | ') + ' |');
    });
    lines.push('', '---',
      '数据来源：aitool-remix（https://github.com/LUCAS-LYX025/aitool-remix）。',
      '对比字段由人工整理、仅供参考，实际能力请以各产品官网为准。');
    return lines.join('\n') + '\n';
  }

  function snapshotDateText(checkedAt) {
    const head = String(checkedAt || '').trim().split('T')[0].split(' ')[0];
    const parts = head.split('-');
    return parts.length === 3 && parts.every((p) => /^\d+$/.test(p)) ? head : '';
  }

  // 对比数据单一来源：渲染与导出共用同一套 metric 过滤口径，避免漂移。
  function compareDataRows(ctx) {
    const chosen = ctx.chosen.map((label) => ctx.options.find((o) => o.label === label)).filter(Boolean);
    const strict = ctx.pool.kind === 'learning' ? ['免费程度', '中文支持'] : ['价格', '开源', 'API', '中文支持'];
    const rows = [];
    (COMPARE_METRICS[ctx.pool.kind] || COMPARE_METRICS.tool).forEach((metric) => {
      const values = chosen.map((c) => compareValue(c.item, metric));
      if (strict.indexOf(metric) !== -1 && values.every(compareUnknown)) return;
      rows.push([metric].concat(values));
    });
    return { chosen: chosen, rows: rows };
  }

  function compareTableHtml(ctx) {
    const { chosen, rows } = compareDataRows(ctx);
    if (chosen.length < 2) return `<p class="compare-hint">再选 1 个${escapeHtml(ctx.pool.subject)}即可查看横向对比。</p>`;
    const body = rows
      .map((row) => `<tr><th>${escapeHtml(row[0])}</th>${row.slice(1).map((v) => `<td>${escapeHtml(v)}</td>`).join('')}</tr>`)
      .join('');
    return `<div class="compare-table-wrap"><table class="compare-table">
      <thead><tr><th>对比维度</th>${chosen.map((c) => `<th>${escapeHtml(c.label.split(' · ')[0])}</th>`).join('')}</tr></thead>
      <tbody>${body}</tbody></table></div>`;
  }

  function renderComparePanel() {
    const ctx = compareContext();
    if (!ctx.options.length) return '';
    const switcher = ctx.pools.length > 1
      ? `<div class="compare-switch" role="group" aria-label="对比对象">${ctx.pools.map((p) => `<button type="button" class="compare-option${p.kind === ctx.pool.kind ? ' active' : ''}" data-compare-kind="${escapeHtml(p.kind)}" aria-pressed="${p.kind === ctx.pool.kind}">${escapeHtml(p.subject)}对比</button>`).join('')}</div>`
      : '';
    return `<section class="compare-panel" data-compare-panel>
      <div class="compare-head"><h2>资源对比</h2>${switcher}</div>
      <p class="compare-hint">点选 2-3 个${escapeHtml(ctx.pool.subject)}（最多 3 个），按维度横向对比；再点一次取消。</p>
      <div class="compare-options" role="group" aria-label="选择待对比${escapeHtml(ctx.pool.subject)}">${ctx.options.map((o, i) => {
        const on = ctx.chosen.indexOf(o.label) !== -1;
        return `<button type="button" class="compare-chip${on ? ' active' : ''}" data-compare-option="${i}" aria-pressed="${on}" title="${escapeHtml(o.label)}">${escapeHtml(o.label.split(' · ')[0])}</button>`;
      }).join('')}</div>
      <div class="compare-actions"><span data-compare-count>已选 ${ctx.chosen.length}/3</span><button type="button" class="panel-btn subtle" data-compare-clear>清空选择</button>${ctx.chosen.length >= 2 ? '<button type="button" class="panel-btn subtle" data-compare-export>导出对比表</button>' : ''}</div>
      <div data-compare-result>${compareTableHtml(ctx)}</div>
    </section>`;
  }

  function refreshCompare() {
    const host = app.querySelector('[data-compare-panel]');
    if (!host) return false;
    const html = renderComparePanel();
    if (!html) {
      host.remove();
      return false;
    }
    const holder = document.createElement('div');
    holder.innerHTML = html;
    host.innerHTML = holder.firstElementChild.innerHTML;
    return true;
  }

  // #243: 云服务——WorkBuddy 账号登录 + 收藏跨设备同步。
  // cloud.js 负责 SDK 初始化与接口调用，这里只管状态与 UI。
  function cloudAvailable() {
    return !!(window.WBCloud && window.WBCloud.available);
  }

  function cloudName() {
    const session = state.cloud.session;
    const name = session && session.user && session.user.name;
    return name ? String(name) : 'WorkBuddy 账号';
  }

  function cloudError(err) {
    const msg = (err && (err.message || err.msg)) || '云服务暂时不可用';
    return String(msg).slice(0, 120);
  }

  // 把本地收藏与云端做一次并集：本地独有的推上去，云端独有的拉下来。
  async function syncCloud(manual) {
    if (!cloudAvailable() || !state.cloud.session) return;
    if (state.cloud.syncing) return;
    state.cloud.syncing = true;
    state.cloud.error = '';
    if (manual) render();
    try {
      state.cloud.applyingRemote = true;
      const remote = await window.WBCloud.pull();
      const remoteKeys = new Set(remote.map((r) => r.key));
      const localKeys = new Set((state.workspace.favorites || []).map((f) => f.key));
      const localOnly = (state.workspace.favorites || []).filter((f) => !remoteKeys.has(f.key));
      remote.forEach((ref) => {
        if (!localKeys.has(ref.key)) state.workspace.favorites.push(ref);
      });
      if (localOnly.length) await window.WBCloud.push(localOnly, state.cloud.session);
      saveWorkspace();
      state.cloud.applyingRemote = false;
      state.cloud.count = Math.max(remote.length, state.workspace.favorites.length);
      state.cloud.syncedAt = Date.now();
      if (manual) showToast(`云同步完成：${state.cloud.count} 条收藏`, '☁️');
    } catch (err) {
      state.cloud.applyingRemote = false;
      state.cloud.error = cloudError(err);
      if (manual) showToast('云同步失败：' + state.cloud.error, '⚠️');
    }
    state.cloud.syncing = false;
    render();
  }

  // 收藏增删后就地推一条/删一条，失败只提示，不影响本地收藏。
  async function cloudTrackFavorite(ref, added) {
    if (!cloudAvailable() || !state.cloud.session || !ref || !ref.key) return;
    try {
      if (added) await window.WBCloud.push([ref], state.cloud.session);
      else await window.WBCloud.remove(ref.key);
      state.cloud.syncedAt = Date.now();
      state.cloud.error = '';
    } catch (err) {
      state.cloud.error = cloudError(err);
      showToast('云端同步失败：' + state.cloud.error, '⚠️');
    }
  }

  async function initCloud() {
    if (!cloudAvailable()) {
      state.cloud.status = 'unavailable';
      return;
    }
    state.cloud.status = 'checking';
    try {
      // 回调优先：?code=... 必须在任何鉴权判断之前处理掉（code 一次性）。
      const callback = await window.WBCloud.handleCallback();
      const session = callback.session || (await window.WBCloud.getSession());
      state.cloud.session = session || null;
      state.cloud.status = session ? 'signed-in' : 'signed-out';
      if (session) await syncCloud(false);
      if (callback.handled && session) showToast('已登录，收藏已同步', '☁️');
    } catch (err) {
      state.cloud.status = 'signed-out';
      state.cloud.error = cloudError(err);
    }
    if (state.activeTab === '我的工作台') render();
  }

  function workspaceCloudBar() {
    if (!cloudAvailable()) {
      // 换了域名访问（例如 GitHub Pages 备份站）时说明原因，别让按钮点了才报错。
      if (window.WBCloud && window.WBCloud.expectedOrigin) {
        return `<div class="cloud-bar" data-cloud-bar>
            <div class="cloud-title"><span class="cloud-icon" aria-hidden="true">☁️</span>云同步</div>
            <span class="cloud-state">收藏跨设备同步只在该应用的发布域名（${escapeHtml(
              window.WBCloud.expectedOrigin
            )}）可用，当前域名不匹配，收藏仍保存在本机。</span>
          </div>`;
      }
      return '';
    }
    const c = state.cloud;
    const synced = c.syncedAt
      ? new Date(c.syncedAt).toLocaleTimeString('zh-CN', { hour12: false })
      : '';
    let body = '';
    if (c.status === 'checking' || c.status === 'idle') {
      body = '<span class="cloud-state">正在检查登录状态…</span>';
    } else if (c.session) {
      body =
        `<span class="cloud-state cloud-on">已登录：${escapeHtml(cloudName())}</span>` +
        `<span class="cloud-meta">云端 ${c.count || 0} 条${synced ? ` · 上次同步 ${escapeHtml(synced)}` : ''}</span>` +
        `<button type="button" class="cloud-btn" data-cloud-sync${c.syncing ? ' disabled' : ''}>${c.syncing ? '同步中…' : '立即同步'}</button>` +
        `<button type="button" class="cloud-btn ghost" data-cloud-signout>退出登录</button>`;
    } else {
      body =
        '<span class="cloud-state">收藏目前只存在本机浏览器</span>' +
        '<button type="button" class="cloud-btn primary" data-cloud-signin>使用 WorkBuddy 登录</button>' +
        '<span class="cloud-meta">登录后收藏自动同步，换设备也能看到</span>';
    }
    const error = c.error ? `<p class="cloud-error">${escapeHtml(c.error)}</p>` : '';
    return `<div class="cloud-bar" data-cloud-bar>
        <div class="cloud-title"><span class="cloud-icon" aria-hidden="true">☁️</span>云同步</div>
        ${body}${error}
      </div>`;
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
    // #OSS-LINK: 开源项目是独立数据源，纳入工作台全站搜索与收藏。
    (data.ossProjects || []).forEach((item) => {
      if (!key || itemSearchText(item).includes(key)) matches.push({ section: '开源项目探索', item });
    });
    const labels = matches.slice(0, 30).map((m) => `${m.section} · ${m.item.name}`);
    const favorites = state.workspace.favorites;
    const tagOptions = Array.from(new Set([...(state.workspace.tags || []), ...favorites.flatMap((r) => r.tags || [])]));
    // #237: 侧栏收藏类型筛选。保留完整列表的下标做 data-* 值，筛选后不串位。
    const kindOf = (ref) => (WORKSPACE_KINDS.indexOf(ref.kind) >= 0 ? ref.kind : '其他');
    const shown = favorites.map((ref, index) => ({ ref, index }))
      .filter(({ ref }) => (state.workspaceKind || '全部') === '全部' || kindOf(ref) === state.workspaceKind);
    const sections = new Set(favorites.map((r) => r.section || '其他'));
    const stats = `<div class="ws-stats">
        <div class="ws-stat"><span class="ws-stat-num">${favorites.length}</span><span class="ws-stat-label">已收藏条目</span></div>
        <div class="ws-stat"><span class="ws-stat-num">${sections.size}</span><span class="ws-stat-label">覆盖栏目</span></div>
        <div class="ws-stat"><span class="ws-stat-num">${(state.workspace.tags || []).length}</span><span class="ws-stat-label">自定义标签</span></div>
      </div>`;

    const favoritesHtml = shown.length
      ? shown
          .map(({ ref, index }) => {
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
      : (favorites.length
          ? '<div class="empty">该类型下还没有收藏，试试左侧其它类型。</div>'
          : '<div class="empty">还没有收藏。先在上方搜索并加入，或去「开源项目探索」点卡片里的星标收藏。</div>');

    return `
      <section class="main-panel">
        <div class="toolboard">
          <div class="panel-intro">
            <h2>我的工作台</h2>
            <p>收藏工具、开源项目与方案，打标签、导出清单；默认只保存在本机浏览器，登录 WorkBuddy 账号后可跨设备同步。</p>
          </div>
          ${workspaceCloudBar()}
          ${stats}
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
          <div class="meta-row"><span>已收藏 ${shown.length} 项${(state.workspaceKind || '全部') !== '全部' ? ' · ' + escapeHtml(state.workspaceKind) : ''}</span><span>可选标签：${escapeHtml(tagOptions.join(' / ') || '无')}</span></div>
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
    const keys = ['aiTools', 'aiResources', 'techResources', 'testTools', 'learningSites'];
    return keys.reduce((sum, key) => sum + ((data[key] || []).length || 0), 0);
  }

  // #240: news.js 是 async 脚本，到齐后补一次渲染（停在快报页时才需要）。
  window.addEventListener('news-ready', function () {
    if (NEWS_TAB && state.activeTab === NEWS_TAB) render();
  });

  function render() {
    // Switching tabs (or full re-render into a different tab) resets pagination
    // but deliberately KEEPS the search keyword (#93): switching columns no
    // longer throws away what the user typed.
    if (renderedTab !== state.activeTab) {
      state.shown = PAGE_SIZE;
      state.expandedSections = {};
      renderedTab = state.activeTab;
    }
    const isNewsTab = !!NEWS_TAB && state.activeTab === NEWS_TAB;
    const special =
      isNewsTab
        ? renderNewsPanel()
        : state.activeTab === '开源项目探索'
        ? renderOssPanel()
        : state.activeTab === '方案中心'
        ? (state.workbenchView === '平替雷达'
          ? renderAlternativesPanel()
          : state.workbenchView === '选型决策器'
          ? renderDecisionPanel()
          : state.workbenchView === '每日发现'
          ? renderDiscoverPanel()
          : state.workbenchView === '学习路径'
          ? renderPathsPanel()
          : state.workbenchView === '我的工作台'
          ? renderWorkspacePanel()
          : renderRecipesPanel())
        : state.activeTab === '场景配方'
        ? renderRecipesPanel()
        : state.activeTab === '平替雷达'
        ? renderAlternativesPanel()
        : state.activeTab === '选型决策器'
        ? renderDecisionPanel()
        : state.activeTab === '我的工作台'
        ? renderWorkspacePanel()
        : null;
    // #168: 技术资源库不再是「只显示介绍卡」的 special 面板：介绍卡 + 对比 +
    // 按左侧目录分组的全部条目，都要出现在同一个结果区里。
    const isToolset = state.activeTab === '技术资源库';
    const isAnnouncement = state.activeTab === '关于我们';
    const payload = getTabPayload(state.activeTab);
    const searched = filterByKeyword(payload.items, state.search);
    const countMap = payload.categories.length
      ? categoryCountMap(searched, payload.categories)
      : { 全部: searched.length };
    // #149: 方案中心 也用左侧栏，只是栏里放的是视图而不是分类。
    // #OSS-SIDEBAR: 开源项目探索虽有 special 主面板，但分类已移到左侧栏，也要显示侧栏。
    const isWorkbenchTab = state.activeTab === '方案中心';
    const isOssTab = state.activeTab === '开源项目探索';
    const isWorkspaceTab = state.activeTab === '我的工作台';
    // #244: 快报页的筛选全在主内容区（来源/区域胶囊），不再配左侧分类栏。
    const hasCategorySidebar =
      !isAnnouncement &&
      (isWorkbenchTab || isOssTab || isWorkspaceTab || (!special && payload.categories.length > 0));
    const shellClass = hasCategorySidebar || isAnnouncement ? 'content-shell' : 'content-shell single';
    const results = isAnnouncement ? null : resultsHtml(payload, true);

    // #152: 大 hero 只在 AI资源库 出现；其他栏目用紧凑页头
    const isHomeTab = state.activeTab === 'AI资源库';
    const showMainSearch = isHomeTab;
    app.innerHTML = `
      ${renderTabs(hasCategorySidebar || isAnnouncement)}
      ${
        isHomeTab
          ? `<header class="hero">
        <h1 class="hero-title">
          <img src="./assets/logo-remix.svg" alt="${escapeHtml((data.siteMeta && data.siteMeta.title) || '资源导航')}" />
        </h1>
        <p>${escapeHtml((data.siteMeta && data.siteMeta.subtitle) || '')}</p>
        ${renderSearchGroups()}
        ${renderFilters(payload, countMap, true) + renderFeatureStrip()}
      </header>`
          : isNewsTab
          ? ''
          : renderPageHead(state.activeTab, payload)
      }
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
            :               `<section class="main-panel">
                <div class="toolboard" data-results-anchor>
                  ${showMainSearch ? curatedSectionsHtml() : ''}
                  ${showMainSearch ? '' : renderFilters(payload, countMap)}
                  ${isToolset ? renderComparePanel() : ''}
                  <div class="meta-row" data-meta aria-live="polite">${renderMeta(results.count, results.total)}</div>
                  <div data-filter-status>${filterStatusHtml()}</div>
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

    // #205: 筛选态 banner 也随局部刷新更新（搜索输入走的是 refreshResults）。
    const filterHost = app.querySelector('[data-filter-status]');
    if (filterHost) filterHost.innerHTML = filterStatusHtml();

    const side = app.querySelector('[data-side-list]');
    if (side) {
      side.innerHTML =
        state.activeTab === '方案中心'
          ? workbenchButtons()
          : categoryButtons(payload.categories, countMap, selected, 'side-item', true);
    }

    const chips = app.querySelector('[data-category-row]');
    if (chips) chips.innerHTML = categoryButtons(payload.categories, countMap, selected, 'category-chip', true);

    // #160: 聚焦头的快捷分类与侧栏/胶囊同步选中态（原位改类，不替换节点以保焦点）。
    app.querySelectorAll('.spotlight-chips .spot-chip').forEach((btn) => {
      const on = btn.getAttribute('data-category') === selected;
      btn.classList.toggle('active', on);
      btn.setAttribute('aria-pressed', String(on));
    });

    // #170: 搜索 / 分类变化后对比的可选项也要跟着变，但选中状态按 kind 保留。
    if (state.activeTab === '技术资源库') refreshCompare();

    const clearBtn = app.querySelector('[data-clear]');
    if (clearBtn) clearBtn.hidden = !state.search;

    const input = app.querySelector('[data-search-input]');
    if (input && input.value !== state.search) input.value = state.search;
  }

  // 点击左侧分类后把右侧内容定位到结果区顶部；平滑滚动，但要避开吸顶栏目栏。
  function scrollToResults() {
    const anchor = app.querySelector('[data-results-anchor]');
    if (!anchor || typeof anchor.scrollIntoView !== 'function') return;
    anchor.scrollIntoView({ behavior: 'smooth', block: 'start' });
  }

  // #167: 点侧栏子项后，把目标分类板块滚进视口——滚到板块本身（不是页面
  // 顶部，#163）。板块节点在 refreshSection 后仍保留，所以滚动定位安全。
  // 用元素自身 scrollIntoView + CSS scroll-margin-top 避开吸顶栏目栏。
  function scrollToCategory(cat) {
    const sec = app.querySelector('[data-section="cat:' + CSS.escape(cat) + '"]');
    if (!sec || typeof sec.scrollIntoView !== 'function') return;
    sec.scrollIntoView({ behavior: 'smooth', block: 'start' });
  }

  // #242: 移动端（<992px）侧栏是底部抽屉，不是 80px rail。
  function isMobileLayout() {
    if (!window.matchMedia) return false;
    return window.matchMedia('(max-width: 991.98px)').matches;
  }

  function setFilterDrawer(open) {
    const drawer = app.querySelector('[data-filter-drawer]');
    // 快报页 / 公告页的面板结构不同，按 overlay 判断是否渲染了抽屉。
    const overlay = app.querySelector('[data-drawer-overlay]');
    if (drawer) drawer.classList.toggle('open', !!open);
    if (overlay) overlay.hidden = !open;
    document.body.classList.toggle('drawer-open', !!open);
    const toggle = app.querySelector('[data-sidebar-toggle]');
    if (toggle && isMobileLayout()) {
      toggle.setAttribute('aria-expanded', String(!!open));
      toggle.setAttribute('aria-label', open ? '关闭分类侧栏' : '打开分类侧栏');
      toggle.setAttribute('title', open ? '关闭分类侧栏' : '打开分类侧栏');
      toggle.classList.toggle('is-open', !!open);
    }
    return !!open;
  }

  function closeFilterDrawer() {
    setFilterDrawer(false);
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
    if (element.matches('[data-section-more]')) return `[data-section-more="${element.getAttribute('data-section-more')}"]`;
    if (element.matches('[data-chip-cat]')) {
      return `[data-chip-cat="${element.getAttribute('data-chip-cat')}"][data-chip-label="${element.getAttribute('data-chip-label')}"]`;
    }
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
    // #156: 切分组——只替换分组标签与下方目标行，不整页重渲染，
    // 搜索框里的关键词、光标位置和输入焦点都保留。
    const groupBtn = event.target.closest('[data-search-group]');
    if (groupBtn) {
      const gid = groupBtn.getAttribute('data-search-group');
      if (!SEARCH_GROUPS.some((g) => g.id === gid)) return;
      state.searchGroup = gid;
      saveSearchGroup(gid);
      const targets = currentGroup().targets || [];
      state.searchEngine = (targets[0] && targets[0].id) || 'site';
      saveSearchEngine(state.searchEngine);
      app.querySelectorAll('[data-search-group]').forEach((b) => {
        b.classList.toggle('active', b === groupBtn);
      });
      const row = app.querySelector('.search-engines');
      if (row) row.innerHTML = engineRowHtml();
      updateSearchPlaceholder();
      return;
    }

    // #156: 组内选目标——只切选中态并持久化，不重渲染（避免丢失输入焦点）。
    const engineBtn = event.target.closest('[data-engine]');
    if (engineBtn) {
      const id = engineBtn.getAttribute('data-engine');
      if ((currentGroup().targets || []).some((t) => t.id === id)) {
        state.searchEngine = id;
        saveSearchEngine(id);
        app.querySelectorAll('.engine-group.active [data-engine]').forEach((b) => {
          b.classList.toggle('active', b === engineBtn);
        });
        updateSearchPlaceholder();
      }
      return;
    }

    const sidebarToggle = event.target.closest('[data-sidebar-toggle]');
    if (sidebarToggle) {
      // #242: 移动端同一个汉堡改成开/关抽屉——以前只切 80px rail 的 class，
      // 而 <992px 的侧栏是 display:none，点了毫无反应。
      if (isMobileLayout()) {
        const drawer = app.querySelector('[data-filter-drawer]');
        setFilterDrawer(!(drawer && drawer.classList.contains('open')));
        return;
      }
      state.sidebarCollapsed = !state.sidebarCollapsed;
      saveSidebarCollapsed(state.sidebarCollapsed);
      applySidebarState();
      const label = state.sidebarCollapsed ? '展开' : '收起';
      sidebarToggle.setAttribute('aria-label', label + '侧栏');
      sidebarToggle.setAttribute('aria-expanded', String(!state.sidebarCollapsed));
      sidebarToggle.setAttribute('title', label + '侧栏');
      return;
    }

    // #103: card-level feedback entry. The whole card is an <a>, so cancel
    // navigation before anything else handles the click.
    const cardFix = event.target.closest('[data-card-fix]');
    if (cardFix) {
      event.preventDefault();
      const name = cardFix.getAttribute('data-card-fix') || '';
      const card = cardFix.closest('.card, .mini-card');
      const hit = card && card.querySelector('.mini-hit');
      const link = (card && card.getAttribute('href')) || (hit && hit.getAttribute('href')) || (card && card.getAttribute('data-url')) || '';
      const params = new URLSearchParams();
      params.set('template', 'data-feedback.yml');
      params.set('title', `[纠错] ${name}`);
      params.set('name', name);
      params.set('url', link || '');
      window.open('https://github.com/LUCAS-LYX025/aitool-remix/issues/new?' + params.toString(), '_blank', 'noopener');
      return;
    }

    const featureBtn = event.target.closest('[data-feature-tab]');
    if (featureBtn) {
      cancelScheduledSearchRender();
      state.activeTab = featureBtn.getAttribute('data-feature-tab');
      const featureCat = featureBtn.getAttribute('data-feature-category');
      if (featureCat) state['category_' + state.activeTab] = featureCat;
      state.shown = PAGE_SIZE;
      closeFilterDrawer();
      renderWithFocusRestore();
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
      setFilterDrawer(!(drawer && drawer.classList.contains('open')));
      return;
    }

    const drawerOverlay = event.target.closest('[data-drawer-overlay]');
    if (drawerOverlay) {
      closeFilterDrawer();
      return;
    }

    // #157: 点父项右侧的小指向——只切这一棵子树，不整页重渲染、不滚动、
    // 不丢搜索词。展开状态写进 localStorage，切 tab 回来还在。
    const sideToggle = event.target.closest('[data-side-toggle]');
    if (sideToggle) {
      const cat = sideToggle.getAttribute('data-side-toggle') || '';
      const tree = app.querySelector(`[data-subtree="${CSS.escape(cat)}"]`);
      const next = !sideToggle.classList.contains('open');
      if (!state.subtreeOpen) state.subtreeOpen = {};
      state.subtreeOpen[cat] = next;
      saveSubtreeOpen(state.subtreeOpen);
      sideToggle.classList.toggle('open', next);
      sideToggle.setAttribute('aria-expanded', String(next));
      sideToggle.setAttribute('aria-label', `${next ? '收起' : '展开'}${cat}的子分类`);
      if (tree) tree.hidden = !next;
      return;
    }

    // #243: 云同步按钮——登录 / 立即同步 / 退出。
    const cloudSignin = event.target.closest('[data-cloud-signin]');
    if (cloudSignin) {
      cloudSignin.disabled = true;
      cloudSignin.textContent = '正在前往授权…';
      window.WBCloud.signIn().catch((err) => {
        state.cloud.error = cloudError(err);
        render();
      });
      return;
    }
    const cloudSync = event.target.closest('[data-cloud-sync]');
    if (cloudSync) {
      syncCloud(true);
      return;
    }
    const cloudSignout = event.target.closest('[data-cloud-signout]');
    if (cloudSignout) {
      cloudSignout.disabled = true;
      window.WBCloud.signOut()
        .then(() => {
          state.cloud.session = null;
          state.cloud.status = 'signed-out';
          state.cloud.count = 0;
          state.cloud.syncedAt = 0;
          cloudFavSnapshot = null;
          showToast('已退出登录，收藏仍保留在本机', '👋');
          render();
        })
        .catch((err) => {
          state.cloud.error = cloudError(err);
          render();
        });
      return;
    }

    // #237: 工作台独立 tab 的收藏类型筛选——就地重渲染面板。
    const wsKindBtn = event.target.closest('[data-ws-kind]');
    if (wsKindBtn) {
      state.workspaceKind = wsKindBtn.getAttribute('data-ws-kind') || '全部';
      closeFilterDrawer();
      render();
      return;
    }

    // #244: 快报来源 / 区域胶囊——多选切换，全选时点第一个即「只留它」。
    const feedChip = event.target.closest('[data-news-feed]');
    if (feedChip) {
      const name = feedChip.getAttribute('data-news-feed');
      const allNames = newsFeeds().map((f) => f.name);
      const picked = newsPickSet('newsFeeds', newsFeeds());
      const next = picked.indexOf(name) === -1 ? picked.concat([name]) : picked.filter((n) => n !== name);
      state.newsFeeds = next.length && next.length < allNames.length ? next : next.length ? allNames : [];
      state.newsPage = 1;
      render();
      return;
    }
    const regionChip = event.target.closest('[data-news-region]');
    if (regionChip) {
      const name = regionChip.getAttribute('data-news-region');
      const allNames = newsRegions().map((r) => r.name);
      const picked = newsPickSet('newsRegions', newsRegions());
      const next = picked.indexOf(name) === -1 ? picked.concat([name]) : picked.filter((n) => n !== name);
      state.newsRegions = next.length && next.length < allNames.length ? next : next.length ? allNames : [];
      state.newsPage = 1;
      render();
      return;
    }
    // 刷新：静态站没有服务端抓取，重新拉一次 news.js 快照（带 cache-bust）。
    // #247: 快照由 CI 每天重建，重拉后对比时间戳，如实告诉用户是否真的变新了，
    // 避免「点了没反应」的错觉——按钮本身只能取回已发布的快照，不能实时抓取。
    if (event.target.closest('[data-news-refresh]')) {
      if (!state.newsRefreshing) {
        state.newsRefreshing = true;
        render();
        const beforeTs = Number(newsData().updated_ts) || 0;
        reloadNewsSnapshot()
          .then((payload) => {
            state.newsRefreshing = false;
            const afterTs = Number(payload && payload.updated_ts) || 0;
            if (afterTs > beforeTs) {
              showToast(`已更新至 ${newsStamp(afterTs)} 的快照`, '✅');
            } else {
              showToast(`已是最新快照（${newsStamp(afterTs || beforeTs)}）`, '⟳');
            }
            render();
          })
          .catch(() => {
            state.newsRefreshing = false;
            showToast('刷新失败，请稍后重试', '⚠️');
            render();
          });
      }
      return;
    }
    // #246: 分类胶囊（线上 st.pills 同款）与分页器
    const newsCatBtn = event.target.closest('[data-news-cat]');
    if (newsCatBtn) {
      state.newsCat = newsCatBtn.getAttribute('data-news-cat') || '全部';
      state.newsPage = 1;
      render();
      return;
    }
    const newsPageBtn = event.target.closest('[data-news-page]');
    if (newsPageBtn && !newsPageBtn.disabled) {
      const target = Number(newsPageBtn.getAttribute('data-news-page'));
      if (target >= 1) {
        state.newsPage = target;
        render();
        const anchor = app.querySelector('.daily-digest');
        if (anchor && anchor.scrollIntoView) anchor.scrollIntoView({ behavior: 'smooth', block: 'start' });
      }
      return;
    }

    // #249: 高星仓库精选分组 tab——并排切换，只渲染当前组卡片。
    const skillHotTab = event.target.closest('[data-skillhot-group]');
    if (skillHotTab) {
      state.skillHotGroup = skillHotTab.getAttribute('data-skillhot-group') || '';
      render();
      return;
    }

    // #OSS: 开源项目探索分类胶囊——就地重渲染面板，不滚动、不走通用筛选。
    const ossCatBtn = event.target.closest('[data-oss-cat]');
    if (ossCatBtn) {
      state.ossCat = ossCatBtn.getAttribute('data-oss-cat') || '全部';
      closeFilterDrawer();
      render();
      return;
    }

    const categoryBtn = event.target.closest('[data-category]');
    if (categoryBtn) {
      cancelScheduledSearchRender();
      state['category_' + state.activeTab] = categoryBtn.getAttribute('data-category') || '全部';
      state.shown = PAGE_SIZE;
      closeFilterDrawer();
      if (state.activeTab === '方案中心' || state.activeTab === '场景配方') render();
      else refreshResults();
      // #232: 聚焦头的快捷分类胶囊只做标签筛选，不滚动定位；
      // 侧栏分类 / 内容区分类胶囊仍保留 scrollToResults 定位结果区。
      if (!categoryBtn.classList.contains('spot-chip')) scrollToResults();
      return;
    }

    // issue #141: 板块「查看更多 / 收起」就地切换。
    // #145/#163: 分类板块里的子分类胶囊——只重建当前板块，不整页刷新、不滚动。
    const subItem = event.target.closest('[data-sub-cat]');
    if (subItem) {
      const cat = subItem.getAttribute('data-sub-cat') || '';
      const label = subItem.getAttribute('data-sub-label') || '';
      if (!state.subFilters) state.subFilters = {};
      if (state.subFilters[cat] === label) delete state.subFilters[cat];
      else state.subFilters[cat] = label;
      closeFilterDrawer();
      if (!refreshSection(cat)) renderWithFocusRestore();
      // #226: 用户改回要求「侧栏点击要自动定位」——筛选后平滑滚到对应板块顶部。
      // 复用现成的 scrollToCategory（板块已有 scroll-margin-top 留白）。
      scrollToCategory(cat);
      return;
    }

    // #170: 对比选项切换 / chip 勾选——只重建对比面板，不整页刷新、不滚动。
    const compareKind = event.target.closest('[data-compare-kind]');
    if (compareKind) {
      state.compareKind = compareKind.getAttribute('data-compare-kind') || 'tool';
      refreshCompare();
      return;
    }
    const compareOption = event.target.closest('[data-compare-option]');
    if (compareOption) {
      const ctx = compareContext();
      const index = Number(compareOption.getAttribute('data-compare-option'));
      const option = ctx.options[index];
      if (option) {
        const picked = ctx.chosen.slice();
        const at = picked.indexOf(option.label);
        if (at !== -1) picked.splice(at, 1);
        else if (picked.length < 3) picked.push(option.label);
        state.compareSelection[ctx.pool.kind] = picked;
      }
      refreshCompare();
      return;
    }
    const compareClear = event.target.closest('[data-compare-clear]');
    if (compareClear) {
      state.compareSelection[state.compareKind] = [];
      refreshCompare();
      return;
    }
    const compareExport = event.target.closest('[data-compare-export]');
    if (compareExport) {
      const ctx = compareContext();
      const { chosen, rows } = compareDataRows(ctx);
      const headers = chosen.map((c) => c.label.split(' · ')[0]);
      const note = `对比对象：${headers.join('、')}。共 ${chosen.length} 个${ctx.pool.subject}。`;
      const md = comparisonMarkdown(headers, rows, `${ctx.pool.subject}横向对比`, note);
      downloadText('aitool-remix-comparison.md', md, 'text/markdown;charset=utf-8');
      return;
    }

    const wbView = event.target.closest('[data-workbench-view]');
    if (wbView) {
      state.workbenchView = wbView.getAttribute('data-workbench-view') || '场景配方';
      closeFilterDrawer();
      renderWithFocusRestore();
      return;
    }

    // #200 平替雷达：场景分类 chip
    const altCat = event.target.closest('[data-alt-category]');
    if (altCat) {
      state.altCategory = altCat.getAttribute('data-alt-category') || '全部';
      renderWithFocusRestore();
      return;
    }

    // #202 场景配方：适用角色 chip
    const recipeRoleBtn = event.target.closest('[data-recipe-role]');
    if (recipeRoleBtn) {
      state.recipeRole = recipeRoleBtn.getAttribute('data-recipe-role') || '全部';
      renderWithFocusRestore();
      return;
    }

    // #202 场景配方：清除筛选（分类 / 角色 / 关键词）
    const recipeClear = event.target.closest('[data-recipe-filter-clear]');
    if (recipeClear) {
      state.recipeRole = '全部';
      state.recipeSearch = '';
      Object.keys(state).filter((k) => k.indexOf('category_') === 0).forEach((k) => { state[k] = '全部'; });
      renderWithFocusRestore();
      return;
    }

    // #200 平替雷达：收藏这组平替，复用工作台收藏机制（按 key 幂等）。
    const addAlt = event.target.closest('[data-add-alt]');
    if (addAlt) {
      const tid = addAlt.getAttribute('data-add-alt') || '';
      const group = normalizedAlternatives().find((g) => g.target.id === tid);
      if (group) {
        const key = '平替:平替雷达:' + group.target.name;
        if (state.workspace.favorites.some((f) => f.key === key)) {
          window.alert('这组平替已在工作台中。');
        } else {
          const found = Object.keys(data).reduce((acc, k) => {
            if (!acc && Array.isArray(data[k])) acc = data[k].find((it) => it && it.id === tid);
            return acc;
          }, null);
          state.workspace.favorites.push({
            key, kind: '平替', section: '平替雷达', name: group.target.name,
            url: found && sanitizeHttpUrl(found.url) ? found.url : '',
            tags: group.substitutes.map((s) => s.name)
          });
          saveWorkspace();
          render();
        }
      }
      return;
    }

    // #163: 页面板块里的子分类胶囊——只重建当前板块，保留焦点与滚动位置。
    const chip = event.target.closest('[data-chip-cat]');
    if (chip) {
      const cat = chip.getAttribute('data-chip-cat') || '';
      const label = chip.getAttribute('data-chip-label') || '';
      if (!state.subFilters) state.subFilters = {};
      if (!label || state.subFilters[cat] === label) delete state.subFilters[cat];
      else state.subFilters[cat] = label;
      if (!refreshSection(cat)) renderWithFocusRestore();
      return;
    }

    // #163: 「查看更多 / 收起」同样只重建当前板块，不整页刷新、不滚动。
    const sectionMore = event.target.closest('[data-section-more]');
    if (sectionMore) {
      const key = sectionMore.getAttribute('data-section-more');
      state.expandedSections[key] = sectionMore.getAttribute('data-expanded') !== '1';
      const cat = key.indexOf('cat:') === 0 ? key.slice(4) : '';
      if (!cat || !refreshSection(cat)) renderWithFocusRestore();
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

    // #205: 常驻筛选态的「清除筛选」——整页重渲染以移除 banner。
    const globalClear = event.target.closest('[data-global-filter-clear]');
    if (globalClear) {
      cancelScheduledSearchRender();
      state.search = '';
      state['category_' + state.activeTab] = '全部';
      state.shown = PAGE_SIZE;
      renderWithFocusRestore();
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
      const custom = (state.decisionPlanName || '').trim();
      const nameText = '决策：' + (custom || cfg.task.trim() || '未命名场景') + ' · ' + stamp;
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
        // #149: 视图收进「方案中心」侧栏，复用后切到决策视图
        state.activeTab = '方案中心';
        state.workbenchView = '选型决策器';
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

    // #OSS-STAR: 卡片星标——点一下收藏、再点取消（toggle），实心/空心就地切换。
    const starBtn = event.target.closest('[data-oss-fav]');
    if (starBtn) {
      const oid = starBtn.getAttribute('data-oss-fav') || '';
      const item = (data.ossProjects || []).find((p) => String(p.id || p.name) === oid);
      if (!item) return;
      const key = '开源项目:开源项目探索:' + (item.name || oid);
      const at = state.workspace.favorites.findIndex((f) => f.key === key);
      if (at >= 0) {
        state.workspace.favorites.splice(at, 1);
        starBtn.classList.remove('faved');
        starBtn.textContent = '☆';
        starBtn.setAttribute('aria-pressed', 'false');
        starBtn.setAttribute('aria-label', '收藏到工作台');
        starBtn.title = '收藏到工作台';
        showToast('已取消收藏', '☆');
      } else {
        state.workspace.favorites.push({ key, kind: '开源项目', section: '开源项目探索', name: item.name || oid,
          url: item.githubUrl || item.url || '', tags: (item.tags || []).slice(0, 6) });
        starBtn.classList.add('faved');
        starBtn.textContent = '★';
        starBtn.setAttribute('aria-pressed', 'true');
        starBtn.setAttribute('aria-label', '取消收藏');
        starBtn.title = '取消收藏';
        showToast('已收藏至「我的工作台」', '⭐');
      }
      saveWorkspace(); return;
    }

    // #203 每日发现 / 学习路径：收藏进工作台（按 key 幂等）。
    const addDiscover = event.target.closest('[data-add-discover]');
    if (addDiscover) {
      const name = addDiscover.getAttribute('data-add-discover') || '';
      const item = allItemsForDiscovery().find((it) => String(it.id || it.name) === name);
      const key = '每日发现:每日发现:' + name;
      if (state.workspace.favorites.some((f) => f.key === key)) { window.alert('已在工作台中。'); return; }
      state.workspace.favorites.push({ key, kind: '每日发现', section: '每日发现', name,
        url: item && item.url ? item.url : '', tags: (item && item.tags || []).slice(0, 6) });
      saveWorkspace(); render(); return;
    }
    const addPath = event.target.closest('[data-add-path]');
    if (addPath) {
      const pid = addPath.getAttribute('data-add-path') || '';
      const path = normalizedLearningPaths().find((p) => p.id === pid);
      if (!path) return;
      const key = '学习路径:学习路径:' + path.title;
      if (state.workspace.favorites.some((f) => f.key === key)) { window.alert('已在工作台中。'); return; }
      state.workspace.favorites.push({ key, kind: '学习路径', section: '学习路径', name: path.title, url: '', tags: path.roles });
      saveWorkspace(); render(); return;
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

    // #158: 圆形放大镜——站外目标带关键词新标签打开，站内目标聚焦并定位结果。
    const submitBtn = event.target.closest('[data-search-submit]');
    if (submitBtn) {
      const sInput = app.querySelector('[data-search-input]');
      const sEngine = currentTarget();
      const sKeyword = sInput ? (sInput.value || '').trim() : '';
      if (sEngine && sEngine.url && sKeyword) {
        window.open(sEngine.url + encodeURIComponent(sKeyword), '_blank', 'noopener');
      } else if (sInput) {
        sInput.focus();
        scrollToResults();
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

  // #157: caret 用 span[role=button]，补键盘触发，保证可访问性。
  app.addEventListener('keydown', (event) => {
    if (event.key !== 'Enter' && event.key !== ' ') return;
    const caret = event.target.closest ? event.target.closest('[data-side-toggle]') : null;
    if (!caret) return;
    event.preventDefault();
    caret.click();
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

  // #156: 搜索框回车——站内目标保持原筛选（不拦截）；站外目标新标签跳转。
  app.addEventListener('keydown', (event) => {
    if (event.key !== 'Enter') return;
    const input = event.target;
    if (!input.matches || !input.matches('[data-search-input]')) return;
    const engine = currentTarget();
    if (!engine || !engine.url) return; // 站内：让原有筛选逻辑照常工作
    const keyword = (input.value || '').trim();
    if (!keyword) return;
    event.preventDefault();
    window.open(engine.url + encodeURIComponent(keyword), '_blank', 'noopener');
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

  // #244: 时间范围下拉——change 事件单独处理。
  app.addEventListener('change', (event) => {
    const sel = event.target;
    if (sel.matches && sel.matches('[data-news-window]')) {
      state.newsWindow = sel.value || '全部';
      state.newsPage = 1;
      render();
    }
  });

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
    // #204: 方案命名只写入 state，不重渲染（避免输入时焦点丢失）。
    if (input.matches('[data-decision-plan-name]')) { state.decisionPlanName = input.value || ''; return; }
    if (input.matches('[data-recipe-search]')) state.recipeSearch = input.value || '';
    else if (input.matches('[data-workspace-search]')) state.workspaceSearch = input.value || '';
    else if (input.matches('[data-alt-keyword]')) state.altKeyword = input.value || '';
    else if (input.matches('[data-news-search]')) {
      // #240: 快报搜索同样输入即筛选，焦点与光标靠 restoreOssSearch 复原。
      state.newsQuery = input.value || '';
      state.newsPage = 1;
      restoreOssSearch = true;
    }
    else if (input.matches('[data-oss-search]')) {
      // #OSS-SEARCH: 输入即筛选，保留焦点与光标，避免输入法组合被打断。
      state.ossQuery = input.value || '';
      restoreOssSearch = true;
    }
    else return;
    window.clearTimeout(panelSearchTimer);
    panelSearchTimer = window.setTimeout(() => {
      panelSearchTimer = null;
      const active = document.activeElement;
      const wasTyping = active && active.matches && (active.matches('[data-recipe-search]') || active.matches('[data-workspace-search]') || active.matches('[data-alt-keyword]') || active.matches('[data-oss-search]'));
      const caret = wasTyping && typeof active.selectionStart === 'number' ? active.selectionStart : 0;
      const ossFocus = restoreOssSearch;
      restoreOssSearch = false;
      render();
      if (ossFocus) {
        const next = app.querySelector('[data-news-search]') || app.querySelector('[data-oss-search]');
        if (next) {
          next.focus();
          try { next.setSelectionRange(caret, caret); } catch (e) { /* input[type=search] may reject */ }
        }
      } else if (wasTyping) {
        const next = app.querySelector(state.activeTab === '场景配方' ? '[data-recipe-search]'
          : state.activeTab === '方案中心' && state.workbenchView === '平替雷达' ? '[data-alt-keyword]'
          : '[data-workspace-search]');
        if (next) {
          next.focus();
          next.setSelectionRange(caret, caret);
        }
      }
    }, 180);
  });

  // #OSS-SEARCH: 开源搜索框重渲染后是否要把焦点还给它。
  let restoreOssSearch = false;

  // #202 场景配方：验收清单勾选记录执行进度（写入 localStorage 后局部刷新）。
  app.addEventListener('change', (event) => {
    const step = event.target;
    if (!step.matches || !step.matches('[data-recipe-step]')) return;
    const rid = step.getAttribute('data-recipe-step') || '';
    const idx = String(step.getAttribute('data-step-index') || '0');
    if (!state.recipeProgress[rid]) state.recipeProgress[rid] = {};
    state.recipeProgress[rid][idx] = Boolean(step.checked);
    saveRecipeProgress();
    renderWithFocusRestore();
  });

  // #204: 回放对比勾选（选中 ≥2 份方案）
  app.addEventListener('change', (event) => {
    const pick = event.target;
    if (!pick.matches || !pick.matches('[data-replay-pick]')) return;
    const key = pick.getAttribute('data-replay-pick') || '';
    const set = new Set(state.decisionReplayPicks || []);
    if (pick.checked) set.add(key); else set.delete(key);
    state.decisionReplayPicks = [...set];
    renderWithFocusRestore();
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

  // #172: 右下角悬浮操作——回到顶部 + 深浅色切换。
  // 参考站是两个圆形小按钮竖排：上面回顶，下面切主题。回到顶部只在滚动
  // 超过一屏后出现；主题选择写 localStorage，index.html 的预置脚本会在
  // 首屏绘制前先套上 data-theme，避免闪白。
  const THEME_KEY = 'aitool-theme';
  const UP_SVG =
    '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M12 4.5l7.2 7.6-1.8 1.7-4.1-4.3V20h-2.6V9.5l-4.1 4.3-1.8-1.7z" fill="currentColor"/></svg>';
  const MOON_SVG =
    '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M14.5 3.2a8.6 8.6 0 108.1 11.9 7 7 0 01-8.1-11.9z" fill="currentColor"/><path d="M6.2 4.1l.6 1.5 1.5.6-1.5.6-.6 1.5-.6-1.5L4.1 6.2l1.5-.6z" fill="currentColor"/><circle cx="9.1" cy="2.6" r=".7" fill="currentColor"/></svg>';
  const SUN_SVG =
    '<svg viewBox="0 0 24 24" aria-hidden="true"><circle cx="12" cy="12" r="4.2" fill="currentColor"/><g stroke="currentColor" stroke-width="1.8" stroke-linecap="round"><path d="M12 2.5v2.2M12 19.3v2.2M2.5 12h2.2M19.3 12h2.2M5.2 5.2l1.6 1.6M17.2 17.2l1.6 1.6M18.8 5.2l-1.6 1.6M6.8 17.2l-1.6 1.6"/></g></svg>';

  function systemPrefersDark() {
    return !!(window.matchMedia && window.matchMedia('(prefers-color-scheme: dark)').matches);
  }

  function storedTheme() {
    try {
      const saved = window.localStorage.getItem(THEME_KEY);
      return saved === 'dark' || saved === 'light' ? saved : '';
    } catch (error) {
      return '';
    }
  }

  function currentTheme() {
    return document.documentElement.getAttribute('data-theme') || (systemPrefersDark() ? 'dark' : 'light');
  }

  function updateThemeButton() {
    const btn = document.querySelector('[data-theme-toggle]');
    if (!btn) return;
    const dark = currentTheme() === 'dark';
    btn.innerHTML = dark ? SUN_SVG : MOON_SVG;
    btn.setAttribute('aria-label', dark ? '切换到浅色模式' : '切换到深色模式');
    btn.setAttribute('aria-pressed', String(dark));
    btn.title = dark ? '切换到浅色模式' : '切换到深色模式';
  }

  function applyTheme(theme) {
    if (theme === 'dark' || theme === 'light') {
      document.documentElement.setAttribute('data-theme', theme);
    } else {
      document.documentElement.removeAttribute('data-theme');
    }
    updateThemeButton();
  }

  function updateBackTop() {
    const btn = document.querySelector('[data-back-top]');
    if (!btn) return;
    btn.hidden = (window.scrollY || window.pageYOffset || 0) < 360;
  }

  function ensureFloatingActions() {
    if (document.querySelector('[data-float-actions]')) {
      updateThemeButton();
      updateBackTop();
      return;
    }
    const wrap = document.createElement('div');
    wrap.className = 'float-actions';
    wrap.setAttribute('data-float-actions', '');
    wrap.innerHTML =
      `<button class="float-btn" type="button" data-back-top aria-label="回到顶部" title="回到顶部" hidden>${UP_SVG}</button>` +
      `<button class="float-btn" type="button" data-theme-toggle aria-label="切换到深色模式" title="切换深浅色">${MOON_SVG}</button>`;
    document.body.appendChild(wrap);

    wrap.querySelector('[data-theme-toggle]').addEventListener('click', () => {
      const next = currentTheme() === 'dark' ? 'light' : 'dark';
      try {
        window.localStorage.setItem(THEME_KEY, next);
      } catch (error) {
        /* private mode — theme still applies for this page */
      }
      applyTheme(next);
    });
    wrap.querySelector('[data-back-top]').addEventListener('click', () => {
      window.scrollTo({ top: 0, behavior: 'smooth' });
    });

    window.addEventListener('scroll', updateBackTop, { passive: true });
    if (window.matchMedia) {
      const mq = window.matchMedia('(prefers-color-scheme: dark)');
      const onChange = () => {
        if (!storedTheme()) updateThemeButton();
      };
      if (mq.addEventListener) mq.addEventListener('change', onChange);
      else if (mq.addListener) mq.addListener(onChange);
    }
    updateThemeButton();
    updateBackTop();
  }

  // #117: read-only hook so the frontend test suite can assert that the JS
  // scorer produces the exact same metrics as the Python renderer for the
  // shared fixture set. Does not alter page behaviour.
  window.__decisionTest = {
    metrics: decisionMetrics,
    score: decisionScore
  };
  // #188: 只读钩子——让 jsdom 端可以直接断言轮换批次，和 Python
  // hot_rotation_batch 共用同一个 epoch 桶语义。
  window.__hotRotationTest = (nowMs) =>
    hotRotationBatch(sectionPool('AI资源库', 'hot'), nowMs == null ? Date.now() : nowMs);

  ensureFloatingActions();
  applySidebarState();
  applyUrlDeepLink();
  render();
  // 收藏快照基线：之后的增删都通过 saveWorkspace 的差分同步到云端。
  cloudFavSnapshot = new Map((state.workspace.favorites || []).map((f) => [f.key, f]));
  // #243: 登录态与回调处理放到首屏渲染之后，不拖慢首屏。
  initCloud();
})();
