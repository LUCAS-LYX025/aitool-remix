# aitool-remix 设计决策记录（Design Decisions）

这份文档记录**为什么这么设计**，而不是「怎么用」。用法见 [README.md](README.md)，收录与校验流程见 [CONTRIBUTING.md](CONTRIBUTING.md)，安全披露见 [SECURITY.md](SECURITY.md)。

把决策单独写下来，是为了让后来的人（包括未来的我）在改代码时知道哪些约束是有意的、哪些边界不能随便拆——尤其是那些「看起来多此一举」的兜底和降级，往往正是踩过坑之后留下的。

---

## 1. `data.json` 是唯一数据源，静态版数据自动生成

**决策**：所有条目、分类、关于我们文案、倒计时、热点种子只写在 `data.json`；静态版的 `data.js` 由 `scripts/build_static_data.py` 生成，并通过 `--check` 断言两者一致。

**为什么**：早期静态版是手工维护的快照，悄悄落后了 Streamlit 版 37 个条目——用户看到两个版本内容不一样，却没人及时发现。把数据收敛到一份、把派生过程脚本化、把一致性做成测试，才能杜绝这种「静默漂移」。

**取舍（当前状态，后续 #66 有更新）**：静态版现在渲染全部 7 个 `role=tab` 栏目（🚀 前线快报 / AI资源库 / 技术资源库 / 开源项目探索 / 方案中心 / 我的工作台 / 关于我们），方案中心六视图与资源对比都完整实现（同源数据 + 同款打分逻辑）；前线快报由 `news.js` 快照在本地渲染同款页面，高星仓库精选由 `data.js` 快照渲染 7 组 tab。只有 12 路新闻的实时抓取与 GitHub Star 定时拉取依赖 Python 运行期，留在 Streamlit 版——静态端的定位仍是「零依赖、扔到任意托管就能跑」。

## 2. 两个前端，一份数据，各取所需

**决策**：同一份数据提供两个入口——`app.py`（Streamlit，全功能）和 `index.html` + `app.js`（纯静态，浏览 / 筛选 / 搜索 / 配方 / 决策器 / 工作台）。

**为什么**：全功能版需要 Python 运行期去拉新闻、算热点、做对比，但很多人只想快速打开一个链接找工具，或者要把页面挂到 GitHub Pages / 对象存储上。静态版不需要装任何依赖、不请求外部 API，打开即用。

**取舍**：两份前端意味着两处渲染逻辑，改一处要想到另一处。用「数据同源 + 测试双向校验」把 divergence 限制在「能力差异」而非「内容差异」。别给静态版偷偷加需要服务端的功能，那会破坏它零依赖的前提。

## 3. 每条链接都结构化，而不只是一个 URL

**决策**：每个条目除 `name`/`url` 外，统一带 `id`、`description`、`category`、`tags`，AI 类还带 `compare` 五字段（价格 / 开源 / API / 中文 / 场景），部分条目带 `aliases`。

**为什么**：一串收藏夹式链接没法筛选、没法搜、更没法对比。用户真正的痛点是「我要找支持中文、有 API、免费的对话模型」——这要求每条数据有可计算的维度。`aliases` 专门解决产品更名 / 被收购后旧名搜不到的问题（#42 的后续）。

**取舍**：`compare` 五字段是人工整理的判断，不是机器抓取的实时事实，会过时。所以界面明确标注它仅供参考、工具能力以官方为准；发现失实请提 issue 更正数据，而不是把它当成权威数据源。

## 4. 图标五级兜底链，本地图标优先

**决策**：图标按 `name_overrides.json` 精确映射 → 显式 name/host 映射 → host slug → 子串模糊匹配 → 站点 favicon / icon.horse / DuckDuckGo 三级外链兜底。`specific_icon_override()` 里那串 `explicit_by_name` / `explicit_by_host` 是有意的，不是冗余。

**为什么**：收录的大多是冷门站点和小工具，favicon 经常缺失或返回默认地球图标；外链服务也会挂。把可靠图标抓到本地 `icons/`、用映射钉死对应关系，才能在离线和弱网下也有稳定观感。

**取舍**：静态版把本地图标以 data URI 打包进 `data.js`，代价是 `data.js` 体积变大、每次加图标都要重新生成并跑 `--check`。这是可接受的——静态版的卖点就是自包含。新图标记得同步 `name_overrides.json` 并重跑生成脚本，否则本地图标不会被引用。

## 5. 所有跳转链接先过安全护栏

**决策**：渲染前用 `_is_safe_http_url()` 判定协议，`_safe_href()` 对合法 URL 做 HTML 转义，非法的一律回退到 `#`；Streamlit 版卡片跳转统一 `target='_blank'`。

**为什么**：`data.json` 里是大量外部 URL，且可由贡献者提交。不设护栏的话，`javascript:` 之类的伪协议或带引号的畸形 URL 可能变成 XSS 入口。转义 + 协议白名单是成本极低、收益极高的防线。

**取舍**：非 http/https 的链接（如 `mailto:`）会被过滤掉，这是刻意收紧——本站定位是工具导航，不需要它们。`target='_blank'` 曾因 Streamlit iframe 环境里 `target='_self'` 导致跳转失效，别改回去。

## 6. 前线快报：分层加权 + 超时并发 + 陈旧快照回退

**决策**：12 个新闻源按 S/A/B 分层并设权重（`TIER_WEIGHT`）；抓取用 4.2 秒超时 + 12 线程并发；结果写 `.cache/` 快照，TTL 15 分钟，最多容忍 7 天陈旧数据；单一源失败不影响其余源。

**为什么**：新闻源质量参差、随时可能挂或变慢。串行抓取会被一个慢源拖死，12 小时无更新又会让页面变成死水。分层加权让官方 / 高质源排在前面，并发 + 超时保证首屏响应速度，快照回退保证「源全挂了也有东西看」。

**取舍**：陈旧快照会有明确标记（`__stale_news_snapshot__`），提示用户数据可能过时，而不是假装新鲜。快照 7 天后不再兜底——宁可显示空，也不拿一周前的新闻冒充快报。

## 7. 热点与快报用局部刷新，刷新不冲掉筛选

**决策**：新闻和 Skill 热点用 `st.fragment` 局部刷新，配合 nonce（`_bump_news_nonce_if_new_window`）控制刷新窗口；新闻多选用 `_reconcile_news_options` / `_reconcile_news_multiselect` 在刷新后重绑定选项。

**为什么**：整页 rerun 会重置用户刚选的筛选条件——正在按「CN 区 + 官方源」筛，30 秒自动刷新后筛选没了，体验很糟。局部刷新 + 选项重绑定把「数据更新」和「用户操作状态」解耦。

**取舍**：这套 nonce / reconcile 逻辑看起来绕，但每一步都对应一个真实的 rerun 竞态。别顺手简化成 `st.rerun()`，否则筛选状态会丢。

## 8. 深链接：筛选状态写进 URL

**决策**：`?tab=` / `?q=` / `?category=` 由 `_hydrate_state_from_query()` 在启动时回填到组件状态，改动也能反映回 URL。

**为什么**：导航站的高频场景是「把当前结果发给同事」。可分享的 URL 让筛选状态可复现，而不是让人复述「你先点 AI 工具，再搜 xxx，再选免费」。

**取舍**：URL 参数需要兼容旧值和异常值（不存在的栏目 / 分类要安全忽略），所以 hydrate 里做了归一化和兜底，不能直接用原始参数当 widget 值。

## 9. 低版本 Streamlit 自动降级

**决策**：`st.pills` 不可用时（< 1.37）自动降级为横向 `st.radio`。

**为什么**：Streamlit Community Cloud 的运行时版本不完全受控，一次平台滚动就可能让依赖新组件的页面整体报错。导航站这种「打开就要能用」的工具，不能因为运行时版本低就白屏。

**取舍**：降级后交互样式略有差异（radio vs pills），但功能一致。这条路径有专门的测试覆盖，改动栏目渲染时别把降级分支删了。

## 10. 防休眠必须用真实浏览器，不用 HTTP GET

**决策**：参考 qa-toolkit 的保活实现，用两套错峰定时任务（`.github/workflows/keep-awake.yml` 与 `keep-awake-backup.yml`）各 6 次/天、时间点交错，全天约每 2 小时用 Playwright 无头 Chromium 访问线上应用，自动点掉休眠门、保持会话直到 `/~/+/` 应用 iframe 渲染出真实组件（最多 90 秒）；不再把成功绑死在 `/~/+/_stcore/health` 端点，health 仅作辅助诊断。

**为什么**：Community Cloud 在约 12 小时无真实浏览器访问后休眠。裸 HTTP GET 只取到静态 HTML 外壳，不会打开启动 Python 容器的 WebSocket，因此不算一次有效唤醒——只有真实浏览器会话完成握手并渲染，才能重置计时器。此外 GitHub Actions 定时调度在高峰期会延迟甚至出现 `startup_failure`（runner 未分配），单一定时任务曾连续 4 次漏跑跨过 12 小时阈值导致休眠，因此拆成两套独立 cron + 独立并发组错峰互为冗余。

**取舍**：无头浏览器比一次 curl 重得多，慢且吃 CI 分钟数，但这是唯一可靠的唤醒方式。冷启动设了 90 秒超时，休眠门按钮文案做了中英文宽松匹配——平台文案可能调整，别写死成单一字符串；即便未能在时限内确认渲染，只要真实浏览器会话访问到了应用就视为一次有效保活，避免因 health 端点在授权/休眠态返回 303/400 而误报失败。

## 11. 静态版收窄 Python 运行期能力，纯前端能力全量保留

**决策（历史，当前状态见 §66）**：当时的边界是对比面板与实时拉取只在 Streamlit 版；后续静态版补齐了对比面板、本地快报页与七组高星仓库 tab，只剩「实时抓取」留在 Streamlit 端。静态版保留浏览 / 筛选 / 搜索 / 方案中心六视图，并把六视图收进「方案中心」侧栏。

**为什么**：收窄的能力要么依赖 Python 运行期，要么需要运行时发网络请求。静态版一旦引入这些，就不再是「零依赖、可离线、可放任意对象存储」的形态。配方 / 决策器 / 工作台是纯前端实现（打分与收藏逻辑在 `app.js` 内闭合），不破坏这个前提，所以两端都有。

**取舍**：用户会在静态版找不到「工具对比」——这是设计边界，需在文档里讲清楚（README「使用边界」已有）。加新栏目时先判断它属于哪一端，别默认两端都要有。

## 12. 数据契约与外链巡检：用机器兜住人工数据

**决策**：`validate_data.py` 校验必填字段、`id` 唯一、分类存在、`tags` 数量、`compare` 五字段齐全、倒计时时效；`check_links.py` 并发巡检外链存活；测试断言 `data.js` 与 `data.json` 一致。

**为什么**：1513 个条目靠人工维护，写错字段、漏填、重复 id、链接失效是必然发生的。把可判定的规则写成校验脚本并在 PR 流程里跑，比靠 review 时发现靠谱得多。

**取舍**：校验只能查客观契约，查不了「这个工具的描述是否准确」。语义正确性仍靠贡献者自觉和 review——这也是 `compare` 标注「仅供参考」的原因。

## 13. 无账号、不收集、快照不入库

**决策**：站点没有账号体系，不收集使用者信息；新闻 / 热点快照写在本机 `.cache/` 并加入 `.gitignore`；点卡片直接打开第三方站点，不经本站中转。

**为什么**：这是一个个人维护的导航站，隐私承诺要简单可信——「不记你任何东西」。快照是运行期缓存、每台机器不同，进版本库只会制造噪音和冲突。

**取舍**：没有账号意味着没有服务端同步。这不是缺失，是刻意保持的轻量定位；个性化收藏只落在浏览器 localStorage 或当前 Streamlit 会话，换设备靠导出 / 导入 JSON 迁移，站点本身仍然不记你任何东西。

## 14. 姊妹项目以引流卡呈现，不混入数据条目

**决策**：「测试工程师常用工具集」栏目用一张 QA Toolkit 引流介绍卡（简介 + 能力标签 + 在线体验 / 源码入口），徽标以本地 data URI 内嵌。栏目文案（标题 / 简介 / 卖点 / 链接）统一放在 `data.json` 的 `toolset` 里，两端读同一份，避免各写一遍再漂移。

**为什么**：QA Toolkit 是同作者的另一个完整应用，塞进条目列表既不完整也不合适。用专门的介绍卡引流，既说清楚它是什么，又不污染「一条链接 = 一个工具」的数据模型。

**取舍**：徽标用 data URI 而非外链，是因为外链图片在 Streamlit iframe 里容易失效（GitHub blob 页还会返回 503）。代价是 `app.py` 里多一段 base64；换徽标时替换 `icons/qa_toolkit_logo.webp` 即可，加载函数会自动编码。同一栏目里曾有一张与介绍卡内容重复的卡片，已移除——保持「一栏一卡」，别再加回来。

## 15. 开源治理作为产品的一部分

**决策**：MIT License、Contributor Covenant 2.1 行为准则（含中文版）、CONTRIBUTING、SECURITY.md 齐备；启用 Private vulnerability reporting、Dependabot alerts、Secret scanning（含 push protection）与 CodeQL 代码扫描（`.github/workflows/codeql.yml`）。

**为什么**：个人项目也要让别人敢用、敢贡献、敢报安全问题。清晰的许可证、贡献规范、私下披露渠道和自动安全扫描，是信任的基础设施，不是「大项目才配有的装饰」。

**取舍**：代码扫描走的是 CodeQL workflow（Advanced setup）而非设置页的 Default setup——后者写接口在当前网络环境被拦截，两者效果等价。Dependabot 只做告警，不自动提升级 PR——导航站依赖少，自动改依赖的收益低于噪音。安全告警逐条甄别，不盲目修也不盲目忽略。

## 16. 场景配方：把工具字典串成可执行的方案

**决策**：在 `data.json` 增加顶层 `recipes`，每套配方用 `roles / scene / pain / tools / steps / prompt / checklist / tags` 描述；`tools` 只存工具名，渲染时回查全站条目拿 URL。Streamlit 与静态版都提供搜索、分类筛选和收藏。

**为什么**：用户真正的问题不是「哪个工具好」，而是「我要做 X，应该按什么顺序用哪几个工具、最后拿什么验收」。把 Prompt、Skill、MCP、测试工具这些原本割裂的栏目串起来，才对得起已经沉淀的 1513 条结构化数据。

**取舍**：配方不做成普通条目，也不复制 URL——否则同一工具改域名就要改多处。代价是配方只能引用全站已有工具，新增工具时必须先在对应栏目收录；这反而保证了数据一致性。

## 17. 选型决策器：用可解释的启发式，不假装客观

**决策**：先做硬约束过滤（开源 / API / 中文 / 免费 / 私有部署），再按六个可调权重给候选打 0-100 分，输出推荐 / 备选 / 不推荐，并生成一段选型 Prompt 让用户交给外部 LLM。价格、开源、API、中文直接取 `compare`；维护活跃度与私有部署从描述 / 标签推断，识别不到就给中间值并在文案里说明。

**为什么**：完全客观的排行榜是不存在的，但「先排除不满足硬约束的，再把用户自己的优先级量化」是可解释、可复核的。生成 Prompt 而不是内置 LLM 调用，避免引入 API Key 和费用，也延续了项目「不收集、不中转」的定位。

**取舍**：推断字段会误判（例如某个工具支持 Docker 但不等于支持私有部署）。所以界面明确标注这些是推断，且用户可以把权重调到 0 来忽略它们；宁可少给结论，也不编造事实。

## 18. 工作台与链接健康：轻状态、弱耦合

**决策**：个人收藏不建账号体系——静态版放 `localStorage`，Streamlit 版放 `session_state` 并支持导出 / 导入 JSON；链接巡检结果单独写 `link-status.json`，不并入 `data.js`，前端按 URL 精确匹配后打「链接异常」标记。

**为什么**：导航站的价值在「链接可信」和「用起来顺手」，但这两件事不需要服务端。把高频变化的链接状态从主数据里拆出来，既避免每周重建 `data.js`，也让死链标记可以独立上线 / 撤销。

**取舍**：403 / 429 / 反爬状态码不作为异常，因为对无头巡检返回 403 的站点对真人可能完全正常；跨站跳转才记为可疑，避免误杀。代价是真死链可能漏标，所以脚本仍把详情打印出来供人工复核。

## 19. tabSources 单一映射：双端栏目路由不再各写一遍

**决策**：`data.json` 新增 `tabSources`（tab → items/categories 数据键）作为栏目路由的单一数据源。`build_static_data.py` 把它输出进 `data.js`，Python `section_payload` 与静态 `getTabPayload` 都从它派生，删掉两端各自的硬编码 tab 清单。顺带修复静态构建漏掉 `learningSitesCategories` 的问题（此前「软件测试学习网站」栏目分类筛选为空）。

**为什么**：栏目路由在 Streamlit 和静态端各维护一份映射，加栏目或改数据键时必须改两处，漏一处就静默出错（Issue #118）。数据驱动后新增栏目只改一处，且有 `validate_data.py` 契约校验兜底。

**取舍**：`tabSources` 只覆盖有数据支撑的 7 个栏目；「场景配方 / 选型决策器 / 我的工作台 / 关于我们」是无底层数据列表的特殊栏目，仍由渲染逻辑处理，不塞进映射。

## 20. 跨端计分一致性：用共享 fixture 锁住两端，不引入第二套规则

**决策**：新增 `tests/decision-fixtures.json`（25 个覆盖不同 compare 组合的真实样本），由 Python `decision_metrics` 算出期望 metrics；`app.js` 暴露只读 `__decisionTest` 钩子，前端测试对同一批样本断言产出相同 metrics。两端计分逻辑本身**不改**——只加测试锁定现状。

**为什么**：决策器曾在 Python/JS 各写一遍并漂移过，导致过「收藏首选与推荐表格首行不一致」事故（Issue #75/#117）。共享 fixture 让任何一端改动都会立刻被对端测试发现。

**取舍**：刻意不把计分规则抽成「两端共读的规则文件」——那会形成规则文件与代码两套来源，仍需同步，反而增加腐化面。fixture 只锁定输出，不约束实现，两端可各自优化而不互相掣肘。

## 21. CI 质量门禁：回归不再能静默合入

**决策**：新增 `.github/workflows/ci.yml`，PR / push 到 main 时依次跑 `validate_data.py`（数据契约）、`build_static_data.py --check`（data.js 同步）、pytest（后端 + 数据 + 架构）、`node --test`（前端 DOM 回归）。

**为什么**：此前 4 个 workflow（CodeQL / GHCR / keep-awake / link-check）无一跑测试，回归可以静默合入（Issue #119）。门禁把已有的 97 项 Python + 25 项前端测试变成合并前提。

**取舍**：前端测试依赖 jsdom，CI 里用 `npm ci` 按 `tests/package-lock.json` 安装，保证版本可复现。

## 22. render_header 拆分：样式常量外移，渲染函数回归可读

**决策**：把 `render_header` 内 1048 行 CSS 字符串抽为模块级常量 `_HEADER_CSS`，函数体从 1086 行降到 15 行。纯结构重构，CSS 内容原样保留，零行为变更。

**为什么**：`app.py` 单文件超 4000 行，最大函数 `render_header` 独占 1086 行且几乎全是样式常量，淹没了真正的渲染逻辑（Issue #116）。外移后渲染入口一目了然。

**取舍**：`_render_news_body` 等单一职责的大函数暂不拆——进一步切分收益低于风险，避免为行数指标引入无谓的调用跳转。完整 views/core 分层留待后续独立工程。

## 23. 性能收尾：字体止血补全、传输压缩、图标按需、缓存策略

本轮把此前评审遗留的 5 项性能问题（#111–#115）全部落地：

**#111 字体止血补全**：静态版此前已去外链，但 Streamlit 版 `_HEADER_CSS` 里仍留着 Google Fonts `@import`（同样是渲染阻塞资源，国内超时 30 秒）。本次删掉，两端统一系统字体栈。**取舍**：不引入自托管 woff2 子集（#97 的长期方案），系统字零网络成本已解决首屏阻塞，子集收益边际低。

**#112 传输压缩**：静态 `<script>` 加 `defer`（HTML 解析不阻塞，执行顺序不变）；`build_static_data.py` 生成 `data.js.gz`（gzip −87%）与 `data.js.br`（brotli −89%），559KB → 77KB/59KB，远低于 150KB 验收线。**取舍**：不做按栏目分片（`fetch` + 加载态的复杂度高），单文件压缩已达标；数据继续增长到分片必要时再上。

**#113 交互延迟**：实测确认既有防抖（120ms）+ 事件委托 + `refreshResults` 增量更新已达标——搜索中位 18.8ms / 峰值 30.8ms，切 Tab 11.6ms，点分类 11.3ms，均远低于 P75<50ms / 峰值<100ms。**决策**：不加 keyed diff/预渲染面板（收益不足以抵消复杂度），保持现状，用实测数据关闭。

**#114 图标按需**：Streamlit 端从「全量 878 图标转 base64 常驻（实测 28MB）」改为「stem→路径轻量索引（377KB）+ 单图标按需转 + 按 stem `@st.cache_data` 缓存」。渲染一页 60 张约 1MB，内存不再随图标总数线性膨胀。**取舍**：保留 `load_local_icon_data_uri()` 作为 back-compat 公共入口；热路径全部走按需函数。

**#115 缓存策略**：新增 `_headers`（Netlify/CF）、`vercel.json`、自托管 nginx 示例、`sw.js`（离线缓存）。`index.html` no-cache 保证更新可达，JS/CSS/图标 1 天 TTL。**取舍**：不用 `immutable` 长缓存——`data.js` 文件名不带 hash，永久缓存会让用户看不到数据更新；1 天 TTL 兼顾性能与及时性。Service Worker 用网络优先 + 缓存兜底，仅在 http(s) 注册。

## 24. 遗留三项收尾：自托管字体、图标覆盖锁定、core 分层

UI 合规报告初稿列出 3 项"未完全满足"，本轮逐项关闭：

**#97 自托管 woff2 子集（决策变更）**：第 23 节曾决定"不引入 woff2 子集"，本轮按收尾要求反转该决策。新增 `scripts/build_font_subset.py`，从 Noto Sans CJK SC（系统 TTC 的 face 2）按 `data.json` 全部文本 + UI 文案提取 1245 个可渲染字符（排除 emoji / 变体选择符，它们由系统 emoji 字体渲染），子集化为 **210KB woff2** 并附 OFL 授权。

**为什么可行**：`font-display:swap` 让文字先用系统 fallback 立即绘制、字体到达后再替换——FCP 从不被字体请求阻塞。实测正常加载 100–156ms、字体挂起 30s 仍 124ms，验证了这一点。缺字由系统字栈兜底，不会出现豆腐块。

**取舍（可复现性）**：`--check` 采用**语义校验**（现有 woff2 的 cmap 必须覆盖当前全部字符）而非字节比对——因为 WOFF2 写入器强制写 `head.modified` 当前时间，字节级复现做不到。语义校验反而更贴合真正的不变量：目录新增生僻字时必须重建字体。CI 加了该校验步骤（自动安装 `fonttools[brotli]`）。

**全量图标覆盖锁定**：复现前后端两套图标解析逻辑，实测 938/938 条工具全部命中本地图标（初稿"部分"是改造中期措辞，实际早已 100%）。补 `static_frontend.test.js` 全量断言，与 Python 侧 `test_every_card_has_a_bundled_icon` 跨端呼应，node 测试 25→26。

**`app.py` core 分层**：用 AST 依赖闭包分析，抽出 25 个零副作用纯函数（文本/URL/时间解析/对比评分，282 行）到 `core/pure.py`；`app.py` 通过 `from core.pure import (...)` re-export 全部符号，对外接口零变更，行数 4208→3956。

**取舍**：只抽"零 st 依赖、零模块常量依赖"的纯函数闭包，不强行拆 `views/`——渲染函数与 `st.session_state` 深度耦合，拆分收益低于风险。第 22 节"完整 views/core 分层留待后续"的判断部分落地（core 已建，views 未拆）。新增分层契约测试锁定"core 层无 st 依赖 + 所有纯函数被 re-export 且可调用"，防止未来回退。

**验证**：99 pytest + 27 node 全绿；`import app` 25 符号无缺失；Streamlit 实测 health=`ok`/HTTP 200 无报错。设计符合度 26/28 → **28/28（100%）**。

## 27. L2 聚焦头：把首页 hero 抽成可复用层级（#160）

**决策**：以 AI工具 栏目的 hero 为唯一视觉基准，抽出「L2 聚焦头」——复用光斑渐变、品牌线性图标、标题/描述、统计徽章与快捷分类胶囊，但不带搜索分组、四色入口、promo（那是首页门面专属）。Prompt / Skill / MCP / OpenClaw / 软件测试 / 方案中心 六个次级栏目统一走这一层；关于我们保持 L3 文章头。同时把有分类的列表栏目切到「一分类一板块」（每块图标 + 名称 + 计数 + 子分类胶囊），与基准栏目的内容节奏一致。

**为什么**：改造前次级栏目只有一行紧凑页头，内容区是单一大网格 + 过早的「查看更多」，首屏以下是大片留白，和 AI工具 的饱满节奏割裂。这不是配色错了，而是头部与内容层级没有复用基准组件。统一抽象后既保留各栏目个性（图标、文案、徽章数量），又消除突兀感。方案中心原本渲染两个封面头（special 分支与页头各一个），一并收敛为唯一 L2 头。

**取舍**：软件测试/方案中心是独立功能面板（QA Toolkit 介绍、配方/选型/工作台视图），不走 items 网格，因此只统一头部、不做板块化。图标映射在生成器 / `app.js` / `app.py` 三处同步；`bot` 不在现有图标集内，OpenClaw 用 `users`（生态/社区语义）。AI工具 的大网格继续关闭入场动画（#145 性能决策），只有次级栏目板块首屏 12 张做 stagger。快捷分类在静态端走 `data-category` 事件、Streamlit 端走 `?tab=&category=` 深链，两端行为同源。

## 28. 子项查询就地刷新：只更新当前板块、不跳顶部（#163）

**问题**：点侧栏子项或板块里的子分类胶囊时，静态版走 `render()` 整页重建 + `scrollIntoView`，Streamlit 端走 `<a href="?subcat=&sub=#sec-...">` 整页导航。表现是「全部刷了、还跳到顶部」，且大板块（如 AI图像 120 条）切子项时用户位置丢失。

**决策**：两条路径都改成只更新当前板块的 DOM，零整页重建、零导航、零滚动。
- 静态端：新增 `refreshSection(cat)`，用 `sectionResult()` 重算单个板块的卡片/计数/胶囊态，hero、侧栏树、其他板块节点全部原样保留；胶囊与侧栏子项原位改类、不替换节点（保焦点与横向滚动位置）。
- Streamlit 端：服务端把每个板块的**全量卡片**渲染进 DOM，每张带 `data-subs`（所属子分类）与 `data-idx`；桥接脚本拦截胶囊 / 侧栏子项 /「查看更多」点击，用 `applySubFilter()` 只改该板块卡片的 `hidden` 与计数，用 `history.replaceState` 同步深链但不导航。新增 `LOCAL_SUB_NAV` 标志，让 `applyTargetScroll()` 跳过本地切换这一次，杜绝回跳板块顶部。

**为什么不用前端纯 CSS 显隐代替重新生成**：实测多个子分类匹配数超过预览阈值 20（音频处理 48、文档处理 32、智能体平台 28），必须从完整数据里取前 N，不能只在已渲染的 20 张里过滤；所以静态端用数据重算、Streamlit 端预渲染全量，两条路都保证结果完整。

**取舍**：Streamlit 端首屏一次性多渲染了超出预览数的卡片（带 hidden），首次 HTML 略增，换来后续所有子项切换零 rerun——对云端交互体验是净收益（延续 #150 的「传输一次、多次复用」思路）。深链（带 subcat/sub 直接打开）仍由服务端按 URL 算初始显隐，无 JS 时也正确。

## 29. 静态资源 CDN 兜底：Cloud 静态服务失效不丢图标（#164）

**问题**：线上 Streamlit Cloud 出现「所有图标都没了」。根因是 #150 的性能优化把图标、logo、侧栏 CSS 全部从 base64 内联改成 `/app/static/` 静态 URL，且**没有任何失败兜底**。一旦 Cloud 端的 `enableStaticServing` 未生效或静态目录未被服务：卡片 `icon_data_uri()` 返回空串 → `<img src=''>` 既不显示也不触发 `onerror`，连原有的 favicon 三级兜底都用不上；CSS 的 `@import url('/app/static/sidebar-icons.css')` 直接加载失败，侧栏线性图标全丢——于是整站图标归零。

**方案**：静态优先 + 运行时探测降级，正常路径零额外字节。
- 引入 `CDN_BASE`，指向同一 GitHub 仓库静态目录的 jsDelivr 镜像（`@main/static/`），实测图标/CSS 均 200 且 MIME 正确。
- 桥接脚本加载一张已知静态图标做探针：`onload` 且 `naturalWidth>0` 视为静态服务正常，什么都不做；`onerror` 或 3.5s 超时则进入降级态，把整个文档内的 `/app/static/` 引用（`<style>` 文本、`img[src]`、`link[href]`）整体替换为 CDN 前缀。
- 两类卡片图标的 `onerror` 链在最前面插入 `data-cdn` 尝试，即使探针尚未完成，单张图片也能自救；其后才走原来的外部 favicon 兜底。
- 降级态写入 `sessionStorage`，Streamlit 每次 rerun 重建 markdown 节点后由 MutationObserver 幂等重替换（已含 CDN 前缀的不再命中 `/app/static/`，可安全重复执行）。

**为什么不用内联 base64 兜底**：#150 之前全量内联让每次 rerun 膨胀约 4.5MB，正是云端性能差的根因；CDN 镜像把兜底成本转移到浏览器缓存，HTML 载荷不增加。为什么不用 GitHub raw：本机实测 raw 域名连接失败，jsDelivr 可用。

**取舍**：降级态下首屏图标从 CDN 拉取（依赖外网可达 jsDelivr），仅在 Cloud 静态服务失效这一异常分支发生；正常本地与正常 Cloud 仍走轻量静态 URL，性能不变。代价是引入一个外部 CDN 依赖，但它是纯兜底，不影响主路径。

## 30. 板块顺序跟随左侧目录（#166）

**问题**：AI工具右侧的「一分类一板块」此前按卡片数量倒序排列（AI图像 → AI办公 → AI影音编辑 → … → 本地部署 → 安全合规），而左侧目录是 data.json 的业务顺序（AI工具 → AI图像 → AI视频 → … → 开发工具 → 设计工具 → …）。两套排序规则不同，用户从上往下看右侧时，板块顺序和目录对不上，视觉上就像「没展示全 / 顺序乱了」。17 个分类其实都渲染了，只是顺序被打乱。

**方案**：板块分组函数统一接收目录 `categories`（双端同源：Streamlit `section_payload()` 的第二项 / 静态版 `getTabPayload().categories`），按目录里的位置排序；目录里没登记的分类（异常数据）兜底排到末尾，仍按数量倒序。搜索状态与「全部」状态都走这条规则；选中单一分类时本来就只有一个板块，不受影响。

- 静态版 `app.js`：`categoryGroups(items, categories)` 按 `categories` 索引排序，`categorySectionsHtml()` / `refreshSection()` 都把 `payload.categories` 传进去。
- Streamlit `app.py`：`_category_groups(items, categories)` 同理，渲染调用传入 `section_payload()` 的 `categories`；不传 categories 时保持旧的「数量倒序」行为（向后兼容）。
- 守卫：pytest 直接锁 `_category_groups` 的目录顺序 / 尾部分类 / 无参兼容三种情况；jsdom 比对渲染出的板块顺序与 `APP_DATA.aiCategories` 逐项一致。

**取舍**：数量多的热门分类不再自动置顶，换来对目录的严格一致性——用户点侧栏第 N 项，右侧第 N 个板块就是它，肌肉记忆成立。热门内容仍由首页「热门工具 / 最新收录」 curated 板块承载，不依赖分类板块的排序。

## 31. 侧栏子项点击滚到目标板块（#167）

**问题**：#163 为了消除「点子项整页 rerun 后跳到页面顶部」，把子项点击的滚动整个去掉了，只做就地筛选。副作用是：侧栏固定在左侧，而目标分类板块常在视口之外——用户点侧栏子项后筛选确实生效了，但看不到任何变化（实测板块在视口下方 927px，scrollTop 仍为 0），像是「点了没反应」。

**澄清两个「跳」不是一回事**：
- #163 禁止的是「整页重建 + 锚点把用户甩回页面最顶部」，丢掉浏览位置；
- #167 要的是「就地筛选不变，但把目标板块滚进视口」，视线跟过去看结果。

**方案**：按入口区分滚动行为——
- **侧栏子项**（`[data-sub-cat]` / `.side-sub`）：就地筛选 + 滚到目标板块本身。静态版新增 `scrollToCategory(cat)`，Streamlit 桥接在 `applySubFilter` 后 `sec2.scrollIntoView({block:'start'})`。板块元素在 #163 的 `refreshSection` / `applySubFilter` 后仍保留，滚动定位安全；Streamlit 的滚动容器是 `.stMain`，必须用元素自身 `scrollIntoView`（`window.scrollTo` 无效）。
- **页面内胶囊**（`[data-chip-cat]` / `.section-chip`）：保持 #163 行为，就地筛选不滚动——用户视线本就在该板块上，再滚是多余跳动。
- **查看更多**：保持就地展开不滚动。

双端 `.tool-section--cat` 的 `scroll-margin-top` 统一为 84px，滚到板块时不被吸顶栏目栏遮挡。

**取舍**：侧栏点击从「筛选后原地不动」改为「筛选后跳到板块」，与「点主分类会滚到结果区顶部」的心智一致（子项比主分类更精确——落到具体板块）。不整页重建的契约不变，marker / DOM 探针全部保留。

## 32. 软件测试「全部」按左侧目录完整分组（#168）

**问题**：软件测试是双数据源栏目（45 个测试工具 + 21 个学习资源，共 10 个分类），但它的「全部」一直是 66 张卡片平铺。右侧看到的是混在一起的一大片，左侧目录的 10 个分类没有任何对应板块，用户以为「没展示全」。根因是它在 `SECTION_TABS` 之外，被当成「独立面板」处理；静态端更极端，整个栏目只渲染了 qa-toolkit 介绍卡，条目根本没出来。

**方案**：把软件测试并入统一的分类型栏目管线，和 Prompt/Skill/MCP/OpenClaw 一样「一分类一板块」：
- Streamlit：`SECTION_TABS` 加入 `TEST_TOOLSET_TAB`，`render_tools` 走 `_category_groups(filtered, categories)` → `_render_category_section`。分类顺序来自 `tabSources.软件测试`（testCategories + extra.learningSitesCategories），即左侧目录原顺序。
- 静态：`SECTION_TABS` 加入 `'软件测试'`；`render()` 不再用 `renderToolsetPanel()` 顶掉整个结果区，改为「介绍卡 + 筛选 + 对比 + 分组结果」同屏。`resultsHtml` 的 `categorySectionsHtml` 负责 10 个板块。
- qa-toolkit 介绍卡保留在最上方，作为栏目背景说明，不替代列表。

**取舍**：首屏 DOM 从 66 张平铺卡变成 10 个板块 × 20 张预览（共 66 张，含「查看更多」），DOM 量级不变；换来的是目录与内容的一一对应，#166 的排序规则在所有列表栏目统一生效。

## 33. 首屏默认落在 AI工具门面（#169）

**问题**：`data.json` 的 `tabs` 里「🚀 前线快报」排第一（它需要服务端实时抓取，静态端根本不渲染），于是所有首次进入都落在快报。用户明确：站点门面是 AI工具，首屏必须是工具墙 + hero 搜索。

**方案**：新增 `DEFAULT_TAB = "AI工具"`（双端各一份常量）：
- Streamlit `ensure_state()` 用 `_default_tab(data)`：配置里有 AI工具 就默认它，否则退回 `tabs[0]`；`?tab=` 深链仍优先，`_hydrate_state_from_query` 不变。
- 静态 `state.activeTab = defaultTab()`：tab 列表里没有 AI工具 时才退回首项。
- tab 顺序不动（快报仍在第一位，用户可手动切），只改「没有指定时选谁」。

**取舍**：老用户已有 `session_state.active_tab` 的不会被重置，只有新会话 / 首次加载受影响，符合「第一次加载」的诉求。

## 34. 对比模块改成选项切换（#170）

**问题**：软件测试里「测试工具对比」和「学习资源对比」是两个折叠面板，各带一个 45 项 / 21 项的下拉多选。用户要展开两次、在两个下拉里各选一遍才能看出差异；下拉本身也不直观，选了什么、还能选什么都要点开才知道。

**方案**：
- **对象切换**：一个 `st.pills` 选项行（测试工具对比 / 学习资源对比），一次只渲染一种对比；选项 key `compare_kind_软件测试` 记住选择，切回来不丢。静态端用 `[data-compare-kind]` 按钮组实现同构。
- **条目选择**：`st.multiselect` 下拉换成 `st.pills(selection_mode="multi")` 可点 chip（静态端 `[data-compare-option]`），最多 3 个，`on_change` 里截断；选中项按 kind 隔离（`compare_selection_软件测试_tool/learning`），切换对象不会串选。
- **面板默认展开**，选满 2 个立即出表格；「清空对比选择」保留。
- 维度不变：工具走价格 / 开源 / API / 中文支持 / 适用场景 / 官网；学习资源走类型 / 免费程度 / 中文支持 / 内容形式 / 官网，缺有效数据的严格维度继续隐藏。

**取舍**：chip 平铺比下拉占纵向空间，但「一眼看到所有候选、点一下即选」的交互成本更低；选项区限高 148px 可滚动，避免 45 项把页面撑长。低版本 Streamlit（无 `st.pills`）自动退回 `st.multiselect`，不崩页面。

## 35. 原生「« 收起侧栏」后保留展开入口（#171）

**问题**：侧栏顶部的原生 `«` 收起后，整条侧栏移出屏幕（`data-collapsed="true"`，x=-300），而我们把 `header[data-testid="stHeader"]` 整块 `display:none` 了——Streamlit 的 `»` 展开按钮恰好在这个 header 里，等于把唯一的返回入口一起隐藏。用户看到的就是一条空白窄条，只能刷新页面恢复。

**根因**：隐藏 header 是为了给自定义顶栏导航让位，但用 `display:none` 连布局都一起干掉，里面的 `stExpandSidebarButton` 尺寸变成 0×0（实测 `getBoundingClientRect` 全 0，`visibility` 仍是 visible）。

**方案**：
- header 改为「零高度 + 透明 + 子元素 `visibility:hidden`」，保留布局与可访问性；展开按钮在收起态单独 `visibility:visible` + `position:fixed` 浮到左上角（40×40，白底描边，与站点控件一致）。
- 桥接脚本监听 `[data-testid="stSidebar"]` 的 `data-collapsed` 属性（`MutationObserver` + `attributeFilter`），给 `<html>` 打 `native-sidebar-collapsed`；CSS 据此把顶栏导航从 220px 左移到 60px，并隐藏重复的自定义汉堡（此时 `»` 已负责展开）。
- 自定义汉堡在原生收起态下点击时，先触发 `stExpandSidebarButton.click()` 把侧栏拉回来，再走原有的 80px 图标 rail 逻辑，避免两套收起状态打架。

**取舍**：依赖 Streamlit 的 `data-collapsed` 属性与 `stExpandSidebarButton` testid，属于内部契约；已在 pytest 里锁住关键选择器，Streamlit 升级若改名会直接红。相比自己造一个浮动按钮再模拟点击，复用原生控件行为更稳（键盘焦点、动画、状态同步都由 Streamlit 负责）。

## 36. 右下角悬浮操作：回到顶部 + 深浅色切换（#172）

**参考**：参考站右下角竖排两个圆形小按钮——上面是「回到顶部」箭头，下面是「深色模式」月亮。两者都只在需要时出现/生效，不占正文空间。

**方案**：
- **回到顶部**：滚动超过 360px 才显示；静态版滚 `window`，Streamlit 滚 `.stMain`（scroll 不冒泡，桥接用捕获阶段监听）。点击平滑回顶。
- **深浅色切换**：
  - 静态版走设计系统的别名层：`data-theme="dark"` 覆盖 `--color-*` 令牌；未手动选择时仍跟随 `prefers-color-scheme`，选过就把 `light|dark` 写进 `localStorage`。`index.html` 在样式表之前预读，首屏不闪白。
  - Streamlit 没有动态主题 API，原生组件也没有 CSS 变量，因此按 `data-testid` / `data-variant` 逐项覆盖（App 背景、侧栏、输入框、pills、expander、表格、caption、自定义卡片/板块/聚焦头）。同一份 `aitool-theme` 键持久化，桥接启动时先套用。
- 按钮由静态 `app.js` 的 `ensureFloatingActions()` / Streamlit 桥接的 `ensureFloatActions()` 各自注入 `<body>`，tab 切换与 Streamlit rerun 都不会重复创建；图标用内联 SVG，不引外链。

**取舍**：Streamlit 的深色是「尽力覆盖」而不是官方主题切换——原生组件若未来改 testid 会漏色，但 pytest 锁住了关键选择器；静态版则是完整的设计令牌切换。两端共用同一套按钮样式与交互语义（44px 圆钮、右 22px 底 26px、移动端 40px）。

## 37. 对比模块紧凑化（#173）

**问题**：上一版把 45 个测试工具 / 21 个学习资源全铺成 chip，默认高度约 150px 且一眼望不到头；用户只是想选 2-3 个，却被整墙选项挡住。

**方案**：默认只显示「已选摘要 + ＋ 添加对比项」，选项收进弹层：
- Streamlit：`＋ 添加对比项` 用 `st.popover`，内部是带搜索的 `st.multiselect`（`max_selections=3`）；外面只留 `已选 n/3：A、B` 与清空按钮。
- 静态：`<details class="compare-picker">` 原生折叠，内部一个搜索框 + 可选 chip；选中/取消只改摘要、表格与选项选中态，不重建 `<details>`，弹层不会因一次点击被关上。
- 对比对象切换（测试工具 / 学习资源）与维度表不变。

**取舍**：多一次点击才能看到全部候选，但默认高度从 ~150px 降到 ~60px；常用路径是「已选摘要里删一个、再加一个」，比滚动长 chip 墙快。

## 38. Prompt / MCP / OpenClaw 收进 AI工具（#174）

**背景**：三个模块各只有 23-35 条，却各占一个顶层 tab；用户希望以「资源类型」并入 AI工具，减少顶层导航。

**方案（按确认的低风险版）**：
- AI工具「全部」页在 17 个 AI 分类之后，追加三组资源板块（Prompt 35 / MCP 24 / OpenClaw 23），每组一行卡片 + 原地展开，和 AI 分类同一套版式。
- AI工具侧栏底部新增「资源类型」入口，显示条数，点击进入各自完整页面（保留原有分类浏览）。
- 顶层 tab 不动，深链、收藏、对比逻辑不受影响；搜索时只搜当前 AI工具数据，分组块在搜索/选中分类时隐藏。

## 39. 顶栏收敛到 6 项：三个次级栏目降级成 AI工具 的分类（#181）

**问题**：第 38 条把 Prompt / MCP / OpenClaw 挂进 AI工具 的「资源类型」入口后，顶层 tab 仍然是 9 个——同一个东西在两处出现，用户还得先记住哪条路径才对。用户要的是「和 AI写作、AI图像 一个级别」，不是并列的第二套导航。

**方案**：
- **数据层只用一处声明**：`tabSources["AI工具"].extra` 加三条 `{items, as_category}`，渲染时把借来的条目 `category` 换成组名、原子分类落进 `subcategory`；`aiCategories` 里三个组名相邻插在「智能体」之后，侧栏分类顺序即渲染顺序。
- **子目录靠精确匹配**：`categorySubs` 的规则用 `match_sub` 比较 `subcategory`，不用关键词模糊匹配——「社区」这种词在两个组里都出现，模糊匹配必然串台。
- **老链接不失效**：`LEGACY_TAB_ALIASES` 把 `?tab=MCP` / `?tab=Prompt` / `?tab=OpenClaw` 改写成「AI工具 + 同名分类」，分享出去的旧地址仍落到对应板块。
- **入口带分类**：hero 的「提示词库」改成两级 URL（`?tab=AI工具&category=Prompt`），静态端用 `data-feature-category` 同步，否则点进去只是回到「全部」。
- 第 38 条的「资源类型」入口与 AI工具 底部的 `AI_HUB_SCOPES` 一并删除，避免两套入口并存。

**取舍**：顶栏少三个入口，代价是 Prompt / MCP / OpenClaw 的可见性依赖侧栏——第一次来的用户要滑到分类列表中间才发现。换来的是导航层级单一、深链与收藏行为一致；侧栏分类本身带计数与子目录，发现成本可控。

**连带**：Streamlit 通过 `@import /app/static/sidebar-icons.css` 加载图标，实际服务的是 `build_static_icons.py` 复制到 `static/` 的副本；只重建 `assets/` 会让新分类落不到图标规则，侧栏露灰方块。测试里已加「两份文件逐字节一致」的断言。

## 40. 侧栏顶部那一块交给汉堡，Streamlit 自带的「« 收起」整块去掉（#183）

**问题**：侧栏顶部有 Streamlit 自带的收起控件（60px 高的 header + 16px 间距），下面才是「全部 (860)」。顶栏早就有了自己的汉堡按钮（宽屏收成 80px 图标 rail、窄屏拉出抽屉），这块等于第二个收起入口，还白占 76px 竖向空间——分类有 21 项，这 76px 很值钱。

**方案**：
- CSS 里 `html.has-sidebar-toggle [data-testid="stSidebarHeader"] { display: none }`，整块不渲染。
- 那个 `html.has-sidebar-toggle` 由桥接脚本在**确认汉堡真的挂上**以后才加——脚本没跑起来时原生按钮还在，不会出现「没有任何收起入口」的死局。
- 窄屏抽屉打开时，汉堡要压在抽屉之上（`z-index: 1000004`）并挪到抽屉右上角 216px：左上角是品牌 logo，按钮留在 8px 会两条紫杠压在 logo 上。
- 窄屏原生 `»` 展开按钮同时收起——它和汉堡功能重复，都浮在左上角只会互相打架。

**取舍**：放弃「侧栏自己也能收起」这件事，收起入口统一到顶栏左上角。好处是侧栏顶部从 150px 收到 74px，第一个分类直接顶到导航下面；代价是窄屏抽屉只能靠汉堡或点遮罩关闭，所以把汉堡的层级和位置都单独钉了一遍。

## 41. 热门看板合流：热门工具两行轮换 + 热点 Skill 上下堆叠（#188）

**问题**：热门工具只铺一行 6 个，49 个打了「热门」标签的条目里有 43 个永远看不到；热点 Skill 单独占着 Skill 顶栏的上半屏，用户要在两个栏目之间来回跳才能看全「热门」这件事。

**方案（按确认的组合）**：
- 当时决定顶栏保留 Skill，作为完整 Skill 索引入口；AI工具 首页曾新增「Skill 全量索引 »」文字入口。后续 #190 把 Skill 也并入 AI工具 分类（见 §42），该文字入口最近也按反馈移除，完整索引只从侧栏 Skill 分类进入。
- 热门池来自 `data.json` 的 `热门` 标签，仍由人工维护；展示层按 Unix epoch 小时桶取 12 个（两行），轮换只改展示窗口，不改池子。Python 与 JS 都用 `bucket = now // 3600`，跨时区同一时刻拿到同一批。
- 板块头右端给出「轮换更新于 YYYY-MM-DD HH:MM · 池内 N 个」，让用户知道这批什么时候换的。
- 热点 Skill 从 Skill 栏搬到 AI工具 首页，紧跟热门工具网格上下堆叠：原来三条刷新说明 `st.caption` 撑出近 100px 空白，合并成热点头右侧的小字状态；两边视觉上是一个连续看板。
- 静态端没有服务端，用同一份 `skillHotspots` 种子渲染（静态展示，不拉取）；Streamlit 端保留 60 分钟定时拉取与手动刷新。

**取舍**：用户不再能在 Skill 栏一进门就看到热点榜；换来的是「热门工具 + 热点 Skill」一屏看全，且轮换让 curated 池不再只有前 6 个露脸。#190 之后 Skill 栏也不存在了，完整索引改从 AI工具·Skill 分类进入。

## 42. Skill 按 MCP 的方式并入 AI工具，顶栏入口下线（#190）

**问题**：#188 只是把热点 Skill 搬进热门看板，完整索引仍占一个顶栏栏目。用户看着 MCP / Prompt / OpenClaw 都已经和 AI写作、AI图像 同级，Skill 却还留着独立 tab，导航层级又裂开了。

**方案**：
- 复用 `tabSources["AI工具"].extra` 的 `{items: "skills", as_category: "Skill"}` 声明，26 条 Skill 整体变成 AI工具 的一个分类；`aiCategories` 里紧跟 OpenClaw，`categorySubs.Skill` 用 `match_sub` 精确对应原来的 5 个原子分类。
- `data.json` 的 `tabs` 与 `tabSources` 都删掉 Skill 键；静态 `STATIC_TABS` 同步去掉，静态站从 5 个 tab 降到 4 个。
- `LEGACY_TAB_ALIASES` 加上 `"Skill": "AI工具"`，老书签 `?tab=Skill` 仍落到「AI工具 + Skill 分类」。
- 热门看板里的「Skill 全量索引 »」曾从 `?tab=Skill` 改成两级入口（Streamlit 用 `?tab=AI工具&category=Skill`，静态用 `data-feature-category="Skill"`）；后来按反馈整块移除，`SECTION_TABS`、L2 聚焦头和录制脚本里残留的 Skill 栏目分支也一并清掉。

**取舍**：Skill 的曝光从「一个顶栏栏目」降到「侧栏分类 + 热门看板文字入口」，第一次来的用户更容易发现，但深度检索仍在同一套分类/筛选管线里，没有第二套 UI 要维护。

## 43. 分类口径对齐 ai-bot.cn：按使用场景重排，撤掉「AI开发」栏目

**问题**：前几轮把 MCP / Prompt / OpenClaw / Skill 收进 AI资源库 之后，AI工具 下的分类还是历史拼出来的——`AI工具`（其实全是聊天助手）、`效率工具`、`AI影音编辑`、`AI3D`、`安全合规` 这些名字既不是行业通用叫法，也互相重叠（影音编辑里的视频、音频、转录混在一类）。同时为了安置 AI编程 / AI开发平台 又额外拆了一个「AI开发」tab，导航层级反而更碎。

**方案**：
- 分类口径整体参考 [ai-bot.cn](https://ai-bot.cn/) 的使用场景划分，AI工具 下固定 12 类：`AI写作 / AI图像 / AI视频 / AI办公 / AI智能体 / AI聊天助手 / AI编程 / AI设计 / AI音频 / AI搜索 / AI开发平台 / AI内容检测`。
- 撤销「AI开发」栏目，编程 / 开发平台 / 本地部署 / 开发工具合回 AI工具；`tabSources` 只剩 AI工具 / AI资源库 / 软件测试 三个工具栏目 + 方案中心 / 关于我们 + 前线快报。
- AI资源库 收 7 类：`AI提示指令`（原 Prompt）、`AI训练模型`（原模型社区 + 模型类条目）、`MCP / OpenClaw / Skill / 开发工具 / 数据文档`。和 AI 完全不沾边的 VS Code / Vite / Vercel / GitHub 归「开发工具」，榜单与文献站归「数据文档」，不硬塞进 AI 分类。
- 新收录的 526 条按 ai-bot.cn 原始分类（`first_cat`）落位，原有条目按旧分类映射；`AI影音编辑` 拆成视频 / 音频 / 转录三份，`AI工具` 里的搜索与检测类拆到 `AI搜索` / `AI内容检测`。关键词分流只对混杂的旧分类生效，避免 Gemini 这类描述里带「语音」的条目被误判。
- `ITEM_KEYS` 收窄为 4 个唯一数据源（aiTools / aiResources / testTools / learningSites）：prompts / skills / mcps / openClaw 已整体并入 aiResources，再计入会把站点总数算成 1576（实际 1468）。

**取舍**：分类名从「我们自己习惯的」换成「用户在其他导航站见过的」，认知成本更低；代价是历史深链 `?tab=Prompt` 需要 `LEGACY_CATEGORY_ALIASES` 把 `Prompt` 映射到 `AI提示指令`，以及一轮全量重排测试基线。

## 44. 顶栏收成两个工具栏目：AI资源库 / 技术资源库

**问题**：上一轮把分类对齐 ai-bot.cn 之后，顶栏是「AI工具（1257）+ AI资源库（145）+ 软件测试（66）」三栏。AI资源库 这个名字只装得下 145 条资源，真正的 AI 工具却在「AI工具」里；软件测试那栏又混着学习网站，而「不干 AI 活的开发工具、榜单文献站」被塞在 AI资源库 里凑数。三栏的命名和内容都对不上。

**方案**：
- 顶栏合并为两栏：**AI资源库** = 原 AI工具 的 12 类场景工具 + AI提示指令 / AI训练模型 / MCP / OpenClaw / Skill，共 1388 条 / 17 类；**技术资源库** = 软件测试 6 类 + 学习资源 4 类 + 开发工具 / 数据文档，共 111 条 / 12 类。
- 数据层把 `aiResources` 里 `开发工具`、`数据文档` 两组拆到新数组 `techResources`（14 条），配 `techCategories`；`tabSources` 用既有的 `extra` 机制合并：AI资源库 吃 aiTools + aiResources，技术资源库 吃 testTools + learningSites + techResources。
- 老深链全部保留：`?tab=AI工具` → AI资源库、`?tab=软件测试` → 技术资源库，`?tab=MCP/Prompt/Skill/openClaw` 仍是「AI资源库 + 同名分类」。
- 站点总数口径改成 5 个唯一数据源（aiTools / aiResources / techResources / testTools / learningSites），仍是 1468，不重复计算。

**取舍**：两个栏目都叫「…资源库」，语义上更像「一个大站的两个书架」；代价是 tab 键改名，所有 pytest/jsdom 基线、README 收录表（从 4 行收成 2 行）、截图 manifest 都要跟着动一轮。

## 45. 快捷入口名实相符 + 快报字体与设置交互收敛（#196）

**问题**：第 44 条把顶栏改名成「前线快报 / AI资源库 / 技术资源库 / 方案中心」后，搜索框下方的四个彩色快捷入口仍是旧称——「每日快讯」「提示词库」。其中「提示词库」还深链到 AI资源库 的 AI提示指令 分类，名字和落点对不上。前线快报「每日快讯」时间轴里，条目标题 1.06rem 相对 0.86rem 摘要偏大、字体不协调，摘要长度参差。侧栏「快报设置」则是五个裸滑块/开关平铺——「每个来源抓取条数」「页面最多展示事件」等术语用户看不懂调了会怎样，主操作「刷新」混在其中不突出。

**方案**：
- 四个快捷入口与栏目名一一对应：**前线快报**（→ 快报栏目）、**热门工具**（→ AI资源库）、**技术资源库**（→ 技术资源库栏目）、**场景配方**（→ 方案中心）。删掉「提示词库」的 `category=AI提示指令` 两级深链，改为纯栏目跳转，名实相符。
- Streamlit（`_hero_after_search`）与静态端（`renderFeatureStrip`）同步改名，测试断言、录制脚本入口点击一起更新；Prompt / OpenClaw 仍在 AI资源库 侧栏可访问。
- 快报条目：`.digest-title` 从 1.06rem 收到 0.98rem、字重 600 保持；`.digest-summary` 加 `-webkit-line-clamp: 3` 三行截断，长度统一。
- 快报设置重排为「常用区 + 高级折叠」：常用区只放三件看得懂的操作——置顶的「立即刷新快报」主按钮、`信息量` 预设（精简/标准/丰富）、`极速模式`（开关配白话说明）；四个数量滑块收进默认收起的 `st.expander「高级设置」`，每个配 `help` 解释控制什么。预设经 `_apply_news_density()` 在滑块实例化前同步到四个滑块（记录 `news_density_applied` 避免覆盖手动微调），不用 `on_change` 回调——AppTest 的 `set_value` 不触发回调，检测式同步两种环境都覆盖。滑块 key 与 label 均不变，深链/测试兼容。

**取舍**：失去「一键直达 AI提示指令」的快捷路径，换来入口名与栏目名一致、认知无歧义；设置项从「五个技术滑块」变成「三个常用操作 + 折叠高级」，新手零认知负担、进阶用户仍可微调，代价是多一层预设与滑块的同步状态需要维护。三类内容（Prompt/MCP/Skill）仍可从 AI资源库 侧栏进入。

## 46. 主 CSS 外置：每次 rerun 从 98KB 降到一行 @import（#197）

**问题**：线上压测（见 `aitool-remix-perf-benchmark-2026-12-11.md`）确认瓶颈约 85% 在 Streamlit Cloud 平台层（冷启动 + 认证跳转 + 框架资源），应用代码本身是毫秒级。但应用层仍有一处确定的浪费：`render_header` 每次 rerun 都用 `st.markdown(_HEADER_CSS, unsafe_allow_html=True)` 把 ~98KB（100,707 bytes）内联 CSS 整块重发，服务端 markdown-it 解析实测 7.7ms/次。一次会话点几十次分类/搜索，累计重传近 10MB。

**方案**：
- 新增 `scripts/build_header_css.py`，把 `_HEADER_CSS` 的 `<style>` body 写成 `static/header.<md5前8位>.css`；文件名带内容指纹，CSS 一变 URL 就变、浏览器缓存自动失效。这与第 39 条已有的 `sidebar-icons.<hash>.css` 外置完全同构。
- `render_header` 改为注入一行 `<style>@import url("/app/static/header.<hash>.css")</style>`（约 100 字节），CSS 本体走 `/app/static/` 浏览器缓存，跨 rerun 零重传；静态文件缺失时回退到内联 `_HEADER_CSS`，保证样式不丢。
- CI 新增 `build_header_css.py --check` 门禁 + `tests/test_new_features.py` 逐字比对，改了 CSS 忘重新生成会直接失败。

**回归与修复（上线当天）**：首次上线后侧栏分类图标全变灰块。根因是外置 CSS 里留了二级 `@import`——`<style>@import header.css</style>` 注入页面后，`header.css` 内部再 `@import sidebar-icons.css` 在 Streamlit Cloud 的代理/CDN 环境下不生效，而 `--side-icon` 变量恰好只定义在 sidebar-icons 里，于是所有 mask 图标失效。本地直连静态服务时二级 @import 正常，所以本地测不出来。修复：`build_header_css.py` 生成时把图标 CSS **内联进** header.css 做成自包含单文件，彻底去掉二级 @import，只剩页面一层。本地浏览器复验：仅请求 1 个 CSS、17/17 图标全部解析出 base64 mask。测试同步改为断言外置文件无真实 @import 且含图标规则本体。

**取舍**：首屏多一次同源静态请求（可被 CDN/浏览器缓存），换来交互阶段每次 rerun 少传 98KB + 少 7.7ms 解析——对「切分类/搜索频繁」的导航站，收益远大于成本。自包含让外置文件多 ~35KB（图标 CSS 内联），但换来跨环境可靠性，仍远小于原来的全量内联。这不改变部署形态，冷启动那 85% 仍需靠静态版边缘部署解决（见压测报告建议一）。

## 47. 品牌 SVG 内容指纹 + 汉堡定位时序修复（#198）

**问题**：#181/#182 外置主 CSS 上线后，用户反馈三处异常：① hero 大字仍是旧名「AI工具集」（源码在 #175 早已改成「AI资源库」）；② 侧栏顶部 logo 空白；③ 顶栏汉堡 ☰ 压在「AI资源库」文字上。本地全部正常、线上全部异常，是关键线索。

**根因**：
- 主 CSS 带 md5 指纹、图标 CSS 带指纹，所以导航名/样式/图标都是新的；但 `logo-remix.svg` / `sidebar-logo.svg` / `sidebar-logo-dark.svg` 走 `/app/static/` **没有指纹**。桥接脚本在静态服务不可用时会把 `/app/static/` 改写成 jsDelivr `@main`，而 CDN 长期缓存了 #175 之前的旧 SVG——于是全站只有 logo 是旧字、侧栏 logo 加载成旧版/空白。
- 汉堡错位：`placeToggle` 用 inline `left` 覆盖 CSS 写死的 `left:220px`。主 CSS 改 `<style>@import</style>` 后是异步加载，桥接脚本可能在样式生效前就执行，此时 radio group 还没 `position:fixed`，`getBoundingClientRect().left` 读到文档流坐标（≈460px，正是截图里 ☰ 压住导航文字的位置）。

**方案**：
- `build_static_icons.py` 为三个品牌 SVG 生成带 md5 的副本（`logo-remix.<hash>.svg` 等），`--check` 同步校验；`_embedded_asset` 对品牌 SVG 优先返回指纹 URL，其余资源不变。CDN 降级时指纹文件名原样带到 jsDelivr，内容一变 URL 就变、缓存自动失效。
- `placeToggle` 加合法性校验：宽屏读到的 left 若越界（<0 或 >260，说明 CSS 未生效、radio group 还在流式布局），显式回退 `left:220px; top:9px` 并延迟重试到读到合法锚点（220 展开 / 80、0 收起）；窄屏仍固定左上角 8px。
- CI 新增 `build_static_icons.py --check` 门禁；`test_new_features.py` 新增品牌 SVG 指纹一致性测试。

**取舍**：品牌 SVG 多出 3 个指纹副本（各 ~2KB，忽略不计），换来改名后线上不再被陈旧 CDN 内容拖住；汉堡校验多一层边界判断，但保住了收起态跟随 radio group left 变化的能力（220→80→0）。

## 48. 平替雷达：显式整理「商业工具 ↔ 开源替代」关系（#200）

**问题**：导航站有 1513 条结构化条目和横向对比，但用户真实的高频问题之一是「这个付费工具有没有开源 / 免费替代」。这个问题在库里搜不到——`compare.openSource` 只说明每个工具自己是否开源，没有任何字段表达「A 可以替 B」。让用户在 1271 条 AI 工具里自己挨个翻对比列，等于没做。

**方案**：
- `data.json` 新增 `alternatives` 关系表：每条把 `target`（商业工具，引用真实条目 id）映射到若干 `substitutes`（开源 / 免费替代，同样引用真实条目 id）与一句 `reason`。作为「方案中心」栏目的第 4 个视图，双端同源渲染（Python `render_alternatives_tab` / JS `renderAlternativesPanel`）。
- 过滤逻辑放 `core/pure.py` 纯函数（`normalized_alternatives` / `filter_alternatives` / `alternative_categories` / `reverse_alternatives`），沿用第 20 条「跨端一致性」做法——app.py 直接 re-export，静态端在 app.js 写同构实现，用测试锁住两端口径。关键词同时匹配商业工具名与替代品名，所以搜替代品能反查它可替谁。
- `scripts/validate_data.py` 新增契约：target 与每个 substitute 的 id 必须真实存在、target 不重复、reason 非空；静态构建 `build_payload` 透传 `alternatives`，并要求 `data.js` 与之一致。写错 id 变死链的情况在 CI 就被拦下。

**取舍**：
- 采用 curated 关系表而非「按 openSource/price 字段自动算相似」——后者会产出大量「看着像其实不能替」的噪音，导航站的价值在于可信。代价是关系表要人工维护，但它只有个位数条目，且校验脚本兜底。
- 卡片只陈述可核对的客观差异（开源 / 免费 / 可自部署），不写「效果等同」这类无法验证的能力断言——延续第 3 条 compare「仅供参考」的克制，避免把 curated 判断伪装成权威事实。
- 静态端分类 chip 用独立的 `.alt-cats` 而非 `.category-row`：后者在 ≥992px 被 `display:none`（桌面端走侧栏分类），直接复用会让桌面用户看不到平替分类过滤。E2E 无障碍树测试抓到了这个「DOM 有但不可见」的陷阱。

## 49. 对比结果可带走 + 诚实的"数据新鲜度"（#201）

**问题**：用户勾选横向对比后经常要"发给同事 / 贴进文档"，但对比表只能看不能带走；同时用户无法判断站内数据是否过时，容易被"最近更新"这类徽标误导——而实际上 `data.json` 的 1513 条条目里没有任何时间字段，逐个编造更新时间是不诚实的。

**方案**：
- 新增 `comparison_markdown`（core 纯函数，双端同构）：把对比表数据转成 GFM Markdown，管道符转义、换行折叠，末尾附数据来源与"仅供参考"脚注。Streamlit 用 `st.download_button`、静态端用 `downloadText`，共用同一口径；静态端把对比行计算抽成 `compareDataRows`，渲染与导出单一来源，避免两处漂移。选满 2 项才出现导出按钮。
- 数据新鲜度用**真实的链接核验快照**：首页 hero 把 `link-status.json` 的 `checkedAt` 转成"最近核验 YYYY-MM-DD"展示（保留原"每周自动巡检链接"文案，E2E 的一致性断言依赖它）。`snapshot_date_text` 做 ISO 日期解析，无有效日期时回退兜底文案。
- 明确不做什么：不新增逐条 `updatedAt` 字段、不显示"某工具最近更新于某日"——没有可信来源就不编造。这是第 3 条 compare"仅供参考"克制原则的延伸。

**取舍**：
- 导出选 Markdown 而非 PNG/CSV：Markdown 可直接贴进飞书/Notion/Issue，无需图片托管，也不引入前端截图依赖（体积与兼容成本更低）。
- 核验日期只展示"链接核验"这一有据可查的维度，不泛指"内容新鲜"——避免把一个真实但窄的信号包装成宽泛承诺。
- 保留旧文案"每周自动巡检链接"作兜底，既兼容既有 E2E 计数一致性测试，也在快照文件缺失/被拦截时给读者稳定的说明。

## 50. 场景配方的角色筛选与执行进度（#202）

**问题**：12 套配方按分类排列，但用户真实的入口是「我是产品经理，哪些写给我」——角色信息只在卡片正文里，没有筛选入口；验收清单此前是静态文字，用户跟着做时无法勾选、无法知道做到哪一步，关掉页面进度也归零。

**方案**：
- `core/pure.py` 新增 `recipe_roles` / `filter_recipes` / `recipe_progress` 三个纯函数，双端同构：`filter_recipes` 统一关键词/分类/角色三条件，`recipe_progress` 容错处理 localStorage 的脏数据（缺字段、list 形态、None），异常状态不破坏渲染。
- Streamlit 端加「适用角色」下拉，验收清单沿用 `st.checkbox(key=...)` 天然存 session_state；顶部汇总全站进度、显示当前筛选条件。静态端加角色 chips、可勾选 checkbox、进度条，进度写 `localStorage`（`aitool-remix-recipe-progress-v1`，带版本号便于迁移），筛选态用常驻 banner + 一键清除。
- 验收清单勾选后局部重渲染并保留焦点，避免整页滚动位置跳动。

**取舍**：
- 进度只存在本地（会话 / localStorage），不做服务端同步——延续全站「无账号、零收集」定位，用户数据不出设备。
- 角色取自 `recipes[].roles` 现有字段（first-seen 顺序去重），不新造角色标签体系，避免维护两套口径。
- 清除筛选同时重置分类/角色/关键词三类条件，不让用户逐个下拉回去——把「回到初始状态」做成一步操作。

## 51. 每日发现、学习路径与决策方案回放（#203 / #204）

**问题**：1271 条 AI 工具里，用户除了搜索「不知道还有啥」；学习网站 / 工具 / 配方三块数据彼此孤立，没有「从入门到落地」的串联；决策器虽能保存记录，但多个方案只能逐个点开，无法并排看「到底选了谁、权重怎么设」。

**方案**：
- 方案中心新增两个视图。「每日发现」用 `daily_picks(items, date_str, count)` 以日期字符串为种子做确定性挑选——同一天所有人看到同一批、刷新不变、可分享，不依赖后端。「学习路径」用 curated `learningPaths` 数据把学习网站 / 工具 / 配方串成有序路线，每个节点引用真实条目 id（校验脚本兜底）。
- 决策器加「方案命名」输入，保存的记录带可读名字（不再只有时间戳）；工作台里 ≥2 份决策记录时，用 `decision_replay_table` 纯函数把场景 / 硬约束 / 权重 / 首选方案并排列成 GFM 表，支持勾选子集回放。
- 全部纯函数放 `core/pure.py`，双端同构；静态端用 `markdownToHtml` 把回放表转成简单表格，避免引入完整 Markdown 运行时依赖。

**取舍**：
- 每日发现按「用户当天」而非服务端统一日期——静态版零依赖、无需同步；确定性保证可复现，代价是跨时区用户看到的「今天」略有差异，可接受。
- 学习路径保持 curated（现 4 条），不自动生成——自动串接会产出大量「看着像其实是硬凑」的路线，与导航站「可信优先」一致。
- 决策回放只读已有收藏记录，不另起存储——复用工作台的无账号 localStorage，零新增数据面。

## 52. 价格/许可徽标、筛选态与「诚实的版本说明」（#205 / #206）

**问题**：价格 / 开源字段藏在对比表里，浏览卡片时看不到；长列表筛选后没有「我在看什么」的常驻提示；用户想要「工具更新日志」，但库里根本没有版本数据。

**方案**：
- `price_license_badges` 把 `compare.price` / `compare.openSource` 现成字段映射成**简洁有标志**的只读徽标，卡片直接展示；徽标悬停提示「价格 / 开源信息由人工整理，仅供参考，请以官网为准」。归一化规则：`免费+付费` → 「免费增值」（Freemium，独立 `mix` 蓝紫配色，不误导成全免费）；`免费/开源` → 「免费」，开源语义交给 `openSource` 徽标，避免「免费/开源」+「开源」重复表达；其余短词（免费 / 付费 / 按量付费 / 开源 / 部分开源 / 闭源）原样。**缺字段 / 未知值不产徽标、也不渲染空容器**——全站 1513 条里 1205 条未收录，早期「价格/许可待核实」→「价格未收录」两版兜底标签都会变成满屏灰块，已彻底去掉。绝不推断或编造免费额度，数据时效靠已有的「纠错 / 建议更新」入口兜底。
- 全局工具列表与配方区加筛选态 banner（关键词 / 分类），一键清除；空状态从一句提示改成「试试更短关键词 / 换同义词 / 切回全部」的可操作引导。Streamlit 端用 caption，静态端 banner 随局部刷新（refreshResults）同步更新。
- **不做伪版本日志**：本站不收录工具版本日志，卡片不再挂「查更新」入口（早期版本是跳官网的链接，但每张卡都重复出现，且与卡片本身的官网跳转语义重叠）。要看最新动态直接点卡片去官网，时效问题走「纠错 / 建议更新」。宁可少做，也不编造时效存疑的版本号。

**取舍**：
- 紧凑网格里徽标**脱离文档流**绝对定位在卡片底部（`.mini-badges`），迷你卡统一 `min-height: 78px` 且内容顶端对齐；大卡片的 `.card-badges` 仍走正常文档流。否则带标签卡片 97px、不带 61px，同一行被撑得参差不齐——标签成了「不合群」的那几张卡。
- 徽标只做「字段可视化」，不升级为决策依据（延续 compare「仅供参考」克制），避免人工维护的旧价格误导用户。
- 静态端卡片是整块 `<a>`（键盘可达、无弹窗拦截），徽标用 `<span>` 兄弟节点嵌入，不引入嵌套链接；卡片本身已是官网链接，不再叠加额外版本入口，减少每张卡的重复操作项。
- 筛选态 banner 在静态端走独立宿主 `[data-filter-status]`，因为搜索输入走的是局部 `refreshResults` 而非整页 render——两处同步更新，避免「筛了但标签不出现」。

## 53. CDN 镜像固定到不可变版本 tag（#207 / 性能 P0-1）

**问题**：云端 Streamlit Cloud 不服务 `/app/static/`，所有图标 / CSS / 字体靠 jsDelivr 镜像兜底。镜像地址此前写死 `@main` 分支——jsDelivr 对分支只缓存 12 小时（`s-maxage=43200`），每次发布后边缘缓存失效、回源 GitHub，实测图片/CSS 单资源延迟 0.7–2.7s，是云端「卡」的可优化主因之一。

**方案**：
- 引入单一真相源 `CDN_VERSION`（如 `v1.9.4`）+ `CDN_REPO`，`CDN_BASE` 由其构造；桥接脚本的 `CDN_PREFIX` 从占位符 `__CDN_PREFIX__` 在 `render_ui_bridge()` 注入，消除 Python / JS 两处硬编码。固定 tag 在 jsDelivr 上是 `max-age=31536000, immutable`（1 年不可变），发布后不再回源。
- 新增构建门禁 `scripts/check_cdn_version.py`：校验 `CDN_VERSION` 是不可变 tag、该 tag 的 `static/` 树与当前 HEAD 完全一致（tree hash 比对）、且无 `@main/static/` 残留；CI 的 checkout 加 `fetch-tags: true` 保证浅克隆也能取到 tag。
- 测试锁定 `to_cdn_url` / 桥接脚本注入 / 门禁通过，且断言写成版本无关（引用 `app.CDN_VERSION`），发版只改一个常量。

**取舍**：
- 固定版本的代价是「发版必须同步更新 tag」——新增 / 删除 `static/` 文件后必须先打出含该树的新 tag 再改 `CDN_VERSION`。用门禁把它变成硬性 CI 检查而非口头约定：tag 的 `static/` 树与代码不一致就直接失败，宁可挡住合并也不让新图标在 CDN 上 404 退化成文字占位。
- 不用 commit SHA 而用语义化 tag：可读性更好、与现有发布流程（已有 v1.9.x tag）一致；jsDelivr 对 tag 和 SHA 都给 immutable 缓存，性能等价。
- 不动图片 fallback 三层链（`data-cdn` → `fallback1` → `fallback2` → 文字首字母）与静态探测逻辑——实测双端图片零破损，改它风险大于收益。本次只换 URL 前缀，不改变任何图片文件与降级顺序。

## 54. 图标瘦身：SVG 内嵌位图转无损 WebP（#208 / 性能 P1）

**问题**：`speedai-com.svg` 单文件 149 KB，比其余全部图标加起来还大。结构上是「SVG 壳 + 内嵌 1487×1941 PNG base64」——源文件给的所谓 SVG 其实是位图套壳，而 `build_static_icons.py` 对 SVG 是直接复制（不像光栅图会转 WebP 缩略图），于是这 149 KB 原样进了 static/ 和 CDN，每次都要全量传输。

**方案**：
- 提取内嵌 PNG（仅 17 色、51.75% 透明的双色 logo），无损转 WebP（18 KB，可见像素逐通道零差异），以 `data:image/webp;base64` 重新内嵌；SVG 壳的 viewBox / `<image>` 尺寸属性完全不动。
- 源文件 `icons/speedai-com.svg` 与产物 `static/icons/speedai-com.svg` 同步替换，两者内容一致。
- 结果：152,856 → 24,404 字节（16%），浏览器渲染截图逐像素比对仅 440/360000 像素差 1 个色阶（边缘抗锯齿舍入，肉眼不可见），白底合成零差异。

**取舍**：
- 选 WebP 无损而非量化 PNG：体积更小（18 KB vs 21 KB）且浏览器原生支持 SVG `<image>` 里的 `data:image/webp`；量化 PNG 虽可见区 RGB 零差，但会改变调色板颜色值本身。
- 不改文件名、引用、`name_overrides.json`、三层 fallback 链——只换内嵌数据格式，图片显示链路零改动。端到端验证：静态站 SpeedAI 卡片图标 `naturalWidth=2315` 正常渲染、无 4xx、全页破损图标 0。
- 加两条守卫测试：`test_svgs_do_not_embed_png_base64`（禁止任何 SVG 再塞 PNG base64）、`test_speedai_icon_stays_compact`（体积 <40 KB 且含 webp data URI），把这类反模式挡在 CI 之外。

## 55. 方案 B：静态优先门面 + 快报专页（P2 / 性能根治）

**问题**：性能测试（报告 `aitool-remix-perf-2026-12-13.md`）定位云端 Streamlit「卡」的根因在平台层——FCP ~11s、TTFB 570ms、首屏 3.3MB/153 脚本，且 `/app/static/` 不被服务导致全部图片/CSS/字体走 jsDelivr 回退。P0-1（CDN 版本化）与 P1（异常 SVG 瘦身）已消除回源与单图 149KB，但平台层的 FCP 无法靠代码根治。迁移静态托管能根治，但会失去实时快报。

**方案（选路径 B：静态为主 + 快报专页）**：
- **静态站作主门面**：AI资源库 / 技术资源库 / 方案中心（用户 99% 访问、本就不需要服务端）用纯静态站承载，部署到 GitHub Pages（`.github/workflows/deploy-pages.yml`，`build` stage 只拷 `index.html` + JS/CSS/data + `assets/ fonts/ icons/ static/`）。实测静态版 FCP 220ms、TTFB 0.7ms、图片本地直取零破损。
- **Streamlit 保留为快报专页**：只服务实时快报 / Skill 热点。新增 `?standalone=1`（`is_standalone_news()`）：栏目 radio 收窄为快报单选并用 CSS 隐藏，顶部注入「← 返回资源主站」栏；`_hydrate_state_from_query` 仍先把 `?tab=快报` 写进 state，radio 绑定同一 key，避免状态冲突。
- **深链互跳**：静态站首页「前线快报」快捷入口从「错误 fallback 到 tabs[0]（AI资源库）」改为外链到 `siteMeta.newsPageUrl`（`?tab=快报&standalone=1`，带「实时」角标、新标签打开）；静态站新增 `?tab=` 深链解析（深链到快报自动跳专页），与 Streamlit 对称。专页顶部有返回主站入口。
- **单一真相源**：两个线上地址写进 `data.json.siteMeta`（`staticSiteUrl` / `newsPageUrl`），Python `_static_site_url()` 与 JS `siteMeta.newsPageUrl` 都从这里读，改域名只改一处；`_static_site_url` 校验 https scheme 并带兜底。

**取舍**：
- 不动图片链路：静态站图标/字体是相对路径（`icons/xxx`、`fonts/xxx`），Pages 子路径部署天然安全；standalone 只加一个返回栏，不改任何图片/CSS 产物（`_HEADER_CSS` 未改，故 `header.2d1e4e1f.css` 与 CDN tag v1.9.4 的 static/ tree 保持一致，CDN 门禁仍绿）。
- 不用 commit SHA 或环境变量存 URL：写进 data.json 与现有「数据驱动」架构一致，且能被构建门禁与测试锁定。
- 保留 Streamlit 而非删除：双端同源（`core/pure.py` + `app.js` 同构、测试锁口径）仍需 Python 端作为载体；快报专页让 Streamlit 有不可替代的实时职责。
- 代价：快报/热点从「内嵌在门面」变成「跨站跳转」，用户点快报会离开静态站；用新标签打开 + 返回栏把割裂感降到最低。真正需要实时的只有快报，其余功能全在静态门面。

**验证**：jsdom 70/70（+3：快报入口外链、?tab= 深链、默认落地）、pytest（+3：siteMeta 双 URL、_static_site_url 兜底、standalone radio 收窄）、构建门禁 6/6、CDN 门禁绿（static tree 未变）、E2E 图片零破损。

## 56. 定期发现与更新：自动产出候选，不自动改数据（动态内容）

**问题**：导航站的价值取决于工具收录是否跟得上新发布。此前新增条目完全靠人工刷 toolify.ai、提 issue、改 `data.json`，更新滞后且依赖个人精力。方案 B 落地后静态站成了门面、快报独立成 Streamlit 专页，内容流水线也需要跟上这个边界。

**方案**：三个 GitHub Actions 定时任务构成内容流水线——
- **发现**：`discover_tools.py` 从 GitHub Search API（近 45 天、topic:ai、Star 门槛）、Hugging Face Spaces、Product Hunt feed 拉候选；按规范化名称（含 aliases）与归一化 URL（去 utm/www）双重去重，复用 `check_links.probe` 验活，产出 `docs/candidates/YYYY-MM-DD.{md,json}` 并开 Issue。
- **刷新**：`check_links.py --track-content` 在死链巡检之外，对存活站点抓 `<title>` 与 meta description，与 `content-status.json` 基线比对，把变化写进 `changes` 列表供人工复核。
- **文章**：`fetch_news.py` 直接复用 `app.py` 的 `AI_NEWS_FEEDS` / `_parse_feed_items` / `_build_news_events`，每天生成 `news_seed.json` 作为快报专页的冷启动种子，避免第二套 RSS 实现漂移；在线专页仍按原有 30 分钟节奏实时刷新。

**取舍**：
- **绝不自动写 `data.json`**。候选只进 Issue / Markdown，描述只摘官网原文，建议分类只是关键词提示。早先 PR #62 因陈旧本地文件全量覆盖他人改动的前车之鉴，加上 `CONTRIBUTING.md` 把「数据真实性」列为底线——自动发现可以省掉「找」的时间，不能省掉「核」的判断。
- **快报专页与冷启动种子并存**。种子只解决 Cloud 冷启动首屏阻塞，不替代实时抓取；静态门面保持零服务端依赖，快报入口外链到专页，与 #208 的方案 B 边界一致。种子放在仓库根目录 `news_seed.json` 而非 `static/`，因为 #207 的 CDN 门禁要求 `static/` 树与不可变 tag 完全一致，每天改种子会误触发「新图标 404」告警。
- **内容变化只提示不改文案**。官网 title 变化可能是改版、改名或 A/B 测试，自动回填 `description` 会把未经核实的信息写进卡片——只记 `was/now` 交给人工判断，与「不做伪版本日志」是同一条克制原则。
- **发现脚本只用标准库**。CI 无需新增依赖；GitHub token 只在 Actions 注入提额，匿名限流时脚本记录失败来源继续跑完，不让单点故障毁掉整轮候选。

## 57. 订阅源入快讯 + 去掉数量设置 + 分页（#212）

**问题**：前线快报的 12 路 RSS 与 [qa-news-hub](https://github.com/LUCAS-LYX025/qa-news-hub) 订阅源各自采一批资讯，用户要在两个站点之间对照；侧栏「信息量 / 极速模式 / 高级设置（数量微调）」对一个阅读页来说全是技术旋钮，而这些旋钮真正解决的问题只是「条数太多」，完全可以用分页解决。

**方案**：
- **数据接入**：`fetch_qa_news_hub.py` 从 qa-news-hub 的 `/api/v1/qa-news/articles` 取最新订阅采集文章，只保留标题、链接、来源、摘要、封面、时间与订阅 ID，写 74 KB 的 `qa_news_hub_seed.json`（不复制 180 MB 全文）。`app.py` 优先读种子；设置 `QA_NEWS_HUB_API_URL` 时改走实时 API，失败回退种子。
- **去重与聚类**：`core/pure.py` 新增 `normalize_news_url` / `dedupe_news_items`，按去 utm/www 的规范 URL 与压缩标题双重去重，再交给既有 `_build_news_events` 按标题相似度聚类；同一篇文章不会因 RSS 与订阅源各报一次而占两条。来源显示原始站点名（#213 起去掉「· 订阅源」后缀）。
- **冷启动一致**：`fetch_news.py` 在生成 `news_seed.json` 时把订阅源条目与 RSS 一起聚类；Streamlit 快取快路径也调用 `_merge_subscription_events` 把种子补进快照，线上 30 分钟实时抓取写回的快照同样包含订阅源，冷启动与实时两条路内容一致。
- **设置收敛**：信息量预设、极速模式开关和四个数量滑块全部删除；每源固定 8 条、来源固定为全部 12 路。数量不再固定截断，由分页承载（见 #213）。
- **#214 去侧栏**：「快报设置」整个侧栏移除，「立即刷新快报」按钮移到主内容区顶部、与关键词筛选同一行（右列，5:1 分栏）。按钮仍落在 `_render_news_body` 的 30 分钟 fragment 内，点击只局部重跑，筛选与三个板块的页码状态都不丢；测试用 `at.sidebar.button` 断言侧栏为空。
- **分页初版**：每日快讯不再 `[:max_total]` 截断，改为每 20 条一页；状态存在 `st.session_state["news_digest_page"]`，30 分钟 fragment 自动刷新不会重置。

**取舍**：
- **不直接读 qa-news-hub 的 data.json**：那是对方内部存储且未入库，路径和 schema 都可能变；走只读 API + 精简种子，两边仓库解耦，对方改版最多影响一次导出。
- **不把订阅源当第 13 个 RSS 源**：订阅文章是列表页抽取的，没有 RSS 结构与图像媒体节点，单独映射到既有 raw item 契约比重用 `_parse_feed_items` 更稳；去重仍统一在一处做。
- **不保留数量滑块**：滑块解决的是「多与少」，分页解决的是「看不完」，后者信息架构更自然；固定数量还省掉预设与滑块同步的那套状态机。

**验证**：pytest 新增 4 例（URL 归一/去重、订阅文章映射、事件合并去重、分页按钮翻页），原有滑块断言改为「设置区只剩刷新按钮」；`fetch_news.py` 重跑后 `news_seed.json` 的 quick/full 各 74 条，其中 59 条来自订阅源。

## 58. 全板块分页 + 栏目均衡初始化（#213）

**问题**：#212 只给每日快讯加了「上一页/下一页」，样式单薄；AI 热度趋势榜和 Claude/Codex 专栏仍被 12/10 条硬截断，订阅源扩充到近千条后这三块都「看不完」。同时来源行上的「· 订阅源」标记对用户没有意义——他们只关心来源站点。

**方案**：
- **一套分页器，三个板块共用**：`_render_news_pager` 渲染「共 N 条 ‹ 1 2 3 … 末页 › 跳至 [X] 页 [确定]」；热榜 12 条/页、Claude/Codex 9 条/页、每日快讯 20 条/页，各自用独立的 `news_hot_page` / `news_agent_page` / `news_digest_page` 状态。页码窗口由 `core.pure.news_page_window` 计算（首末页恒在，当前页附近给 ±2），纯函数便于测试。
- **栏目均衡初始化**：`fetch_qa_news_hub.py --per-column 180 --limit 3000` 用 `news_quota_select` 从订阅文章里按栏目各取 180 条（五栏目共 900 条），保证「研究论文」这类稀缺栏目也有百余条；日常跑默认走 `--limit 400` 增量模式，与已有种子按归一 URL 去重累加，**只增不覆盖**。
- **来源标记去掉**：`qa_news_hub_items` 的 `source` 直接用原始 `source_name`，不再拼「· 订阅源」；种子重新生成后来源筛选里只看到站点名。
- **验活推迟到分页之后**：原来对全量 `filtered` 调 `_attach_verified_images`，近千张图并发探测会拖慢首屏；改为热榜/每日快讯各只对当前页（12/20 条）验活，Claude 卡片本身无图不需要验。

**取舍**：
- **不用 HTML 自定义分页**：Streamlit 的 HTML 按钮无法回写 session state；用原生 `st.button` + `number_input` 才能保持 fragment 内就地刷新、不滚页、30 分钟自动刷新不丢页码。
- **跳页输入框不随翻页回写**：`number_input` 的 key 一旦实例化就不可再改（Streamlit 限制），因此只做「输入页码 → 确定 → 跳页」，翻页不反向同步输入框，避免异常。
- **三块允许内容重叠**：热榜按热度、Claude 专栏按主题、快讯按时间，同一事件出现在不同板块是不同视角，不再用 `hot_ids` 从快讯里剔除。

**验证**：pytest 198 例全绿（新增页码窗口、栏目配额、累加去重、三板块页码状态断言）；`fetch_qa_news_hub.py --per-column 180` 产出 900 条、五栏目各 180；`fetch_news.py` 重跑得到 quick/full 各 908 条事件，栏目分布 169~203。

## 59. 分页下移单行化 + 顶栏/侧栏品牌对齐（#215-217）

**问题**：三个板块的分页控件在标题**上方**，不符合「看完列表再翻页」的阅读习惯；分页还拆成两行、跳页输入框独占半行，紧凑度远不如参考图。另外快报页侧栏已删除，顶栏仍留着展开空抽屉的汉堡按钮和 220px 留白；侧栏顶部品牌 SVG 写死「AI资源库」，切到方案中心/技术资源库等栏目时名称对不上。

**方案**：
- **分页下移 + 单行紧凑**（#215-216）：拆出纯函数 `_news_page_state`（只读 session state，渲染前算页码切片），`_render_news_pager` 改用 `on_click` 回调写 state，从而把控件画在列表**下方**且点击一次即翻页（无需双击）。三板块各自调用：先算页码切片、渲染列表、再在底部画分页。布局从两行 `st.columns` 合并成**一行**：`共N条 ‹ 1 2 3 … 末 › 跳至 [X] 页 确定`，跳页 `number_input` 用窄列 + CSS 去掉步进/内边距压到 46px，整行 `align-items:center`、列间隙 3px。
- **快报去汉堡**（#215）：桥接脚本读选中栏目 `data-selected="true"` 的文本，快报页给 `<html>` 加 `news-tab` 类，CSS 隐藏 `.sidebar-toggle`、栏目导航 `left:0`、内容区左内边距收紧；其他栏目不受影响。
- **侧栏品牌跟随 tab**（#217）：侧栏 `::before` 的品牌 SVG 里文字写死，改用 JS 在 `[data-testid="stSidebar"]` 内插入 `.side-brand-overlay`（absolute 覆盖右侧 60px 起的文字区、左侧花瓣保留），写入当前选中的栏目标题；深浅主题各配一套背景/文字色。不改动任何静态 SVG，CDN tree 不受影响。

**取舍**：
- **页码用 on_click 而非返回值**：widget 放在列表下方后，按钮点击的返回值要在下一次 run 才生效，会导致「点一次没反应」。`on_click` 在 rerun 前写 state，切片和控件在同一次交互里同步。
- **品牌名用 DOM 覆盖而非多套 SVG**：为每个栏目生成深浅两套 SVG 会改动 static tree、放大 CDN 差异；DOM 覆盖零静态改动，切 tab 由同一个 MutationObserver 自动同步。

**验证**：pytest 198 passed（CDN 门禁除外——本轮改了 CSS，static tree 与 v1.9.4 tag 不一致，需发版打新 tag 后自然通过）；浏览器逐 tab 核对侧栏名称（前线快报/AI资源库/技术资源库/方案中心/关于我们），快报页汉堡 `display:none`、导航 `left:0`，分页单行紧凑。

## 60. 分页器按内容聚拢居中（#218）

**问题**：#216 把分页压成单行后，`st.columns` 仍按权重把 11 个列**铺满整行**（约 1245px），`共 33 条` 在最左、页码方块各占 96px、`确定` 贴最右，控件之间是大片空白，视觉上又宽又散。

**方案**：给含 `.pager-total` 的那一行加 `justify-content:center` 与 `gap:8px`，并把 `[data-testid="stColumn"]` 从 `flex: 1 1 calc(<权重>% - 16px)` 改成 `flex:0 0 auto; width:auto`，让列按内容宽度收缩——控件组聚成约 430–540px 的一条，居中于板块底部。另给含 `[data-testid="stNumberInput"]` 的列 `min-width:48px`：该列按内容收缩时会被外层 `max-width` 压到 24px，反而让 44px 的输入框溢出，是个必须单独兜住的细节。

**验证**：浏览器实测三处分页行 `justify=center`、`gap=8px`、控件组宽度 434/541/542px，输入框为正常小方框；pytest 197 passed、jsdom 70/70、五个 `--check` 校验全绿。

## 61. 快报密度与侧栏收起态修正（#220-221）

**问题**：截图反馈五处——① Claude/Codex 板块每页 9 条，4 列网格下最后一行只留 1 张卡、大片空白；② 发布会倒计时数据只有 8 条（非布局问题，是数据不足）；③ 「立即刷新快报」大蓝按钮贴在搜索框右侧突兀；④ 侧栏品牌区图标与文字间露出旧 SVG 的「A」字；⑤ 收起态品牌文字溢出压到顶栏 tab，子项文字竖排挤出。

**方案**：
- **密度**：`NEWS_AGENT_PAGE_SIZE` 9→12（3 行 × 4 列填满）；`aiUpcomingEvents` 补两条查证过的真实会议——KDD 2027（8/1-5，圣何塞，`https://kdd.org/`）、Interspeech 2027（8/29-9/2，圣保罗，`https://www.isca.science/`），共 10 条，`data.js/.gz/.br` 同步重建。
- **刷新按钮**（#220）：从搜索框右侧移到筛选标签行右端，搜索框独占整行；按钮缩到 104×30 的小号次操作，深色模式标签色同步。
- **侧栏**（#221）：品牌遮罩保留 `left:60px` 才能盖住 SVG 写死的「AI资源库」（旧字从约 65px 起），图标-文字间距改用 `padding-left:16px` 拉开；收起态隐藏 `.side-brand-overlay`，窄屏抽屉恢复。关键根因：上游把侧栏子项 `aria-label` 从「…子标签」改成「视图」，导致收起态那批 `[aria-label$="子标签"]` 选择器全部失效、文字没隐藏才竖排挤出——统一改为 `[role="radiogroup"]`。

**取舍**：不用把遮罩右移到 78px 来"留间距"，那会露出旧字；盖住旧字再给新文字加内边距才是正解。收起态选择器不写死 label，避免上游再改文案时又失效。

**验证**：pytest 198 passed、jsdom 71/71、五个 `--check` 全绿；浏览器实测 agent 卡片 12/页、倒计时 10 张、刷新按钮在标签行右端、展开态无残留「A」、收起态 80px rail 且品牌文字 `display:none`、子项文字全部隐藏。

## 62. 国内可访问发布、静态快报对齐、高星分组与收藏云同步（#239-245）

**问题**：Streamlit Community Cloud 域名在国内受 DNS 污染，线上门面必须走静态托管；静态快报页与 Streamlit 版样式/交互不一致；「Skill 热点」放在 AI资源库 首屏过占版面，且只有三组老仓库，和用户的收藏标准（以 `e2e-inc/e2e` ≈15.2k Star 为门槛）不符；收藏只能存本机，换设备要导 JSON；README / 演示素材还停留在旧版界面。

**方案**：
- **三入口**：GitHub Pages（legacy `main` root）与 WorkBuddy 云发布站同时跑 `dist/`，Streamlit 保留实时专页。地址写在 `data.json.siteMeta`，云站额外靠 `cloud.js` 接 WorkBuddy OAuth + `public.favorites`（RLS 按 `owner_id` 隔离，UNIQUE(owner_id,item_key)），登录时做云端/本地并集同步，增删增量推送；Origin 与 endpoint 不同源时自检为不可用，不降级到跨域请求。
- **静态快报对齐**：`scripts/build_static_news.py` 把种子写成 `news.js`；静态页补齐 `.daily-hero` / `.daily-banner` / `.daily-refresh` / `.daily-digest` / `.digest-day-label` / `.news-cat-pills` / `.news-pager`，分类取自 `core/pure.news_category`，20 条一页。`news.js` 用 `async` 加载，首屏不被 1MB 快照阻塞；只有快照缺失才回退 Streamlit 专页。
- **高星仓库精选**：`data.json.skillHotspots` 扩到 7 组 / 44 仓库（官方高星基础、社区高热实践库、测试与自动化高星、AI Agent 与应用、AI 编程工具、大模型与推理、安全与渗透测试），门槛 Star ≥ 15.2k。从 AI资源库移到「开源项目探索」默认视图；静态端用 `.skillhot-tabs` 并排 tab 切换（状态在 `state.skillHotGroup`），Streamlit 端用 `st.tabs` + CSS 覆盖隐藏焦点指示；搜索时隐藏该板块，给项目结果让位。
- **工作台与侧栏**：收藏/取消有 toast 回执，按 `key` 去重，切换 tab 不丢状态；移动端侧栏是底部抽屉，`@media (min-width: 992px)` 才恢复常驻；强化品牌花瓣展开/收起幂等，修复图标重叠与收起后无展开入口。
- **关于我们**：`announcement.sections` 增加 `follow`，展示 CSDN 二维码、公众号二维码与 CSDN / GitHub 主页链接；去掉首页 hero 的「共收录 N 个资源 · 每周自动巡检链接」。
- **文档与素材**：README 修正被改坏的对比表、补齐 7 tab / 1534 图标（png/svg/ico 口径） / 109 项目 / 44 高星仓库 / 三个发布入口；`record_screenshots.py` 补两张新截图（开源项目探索、静态快报）和主演示动图里的高星分组切换，修掉素材契约把 12 个资源数组误写成 5 个的口径漂移，并支持 `PW_CHROME_EXECUTABLE` / `WB_STREAMLIT_PYTHON` 复用本机浏览器与解释器。

**取舍**：
- 静态端不做 GitHub Star 定时拉取：快照由构建期生成，避免把所有访客的浏览器变成 GitHub API 客户端。
- 云同步只同步收藏引用与标签，不做全文索引或浏览历史；未登录时行为与旧版完全一致。
- 素材契约沿用 `tests/test_data.py` 的 12 数组口径（1717），不再用只数 5 个数组的旧 `siteTotal`——后者是早期 hero 统计的遗留物，hero 统计行已下线。
- DESIGN 里 #55/#58 的「快报外链专页」是当时的历史决策，保留原文；当前行为以本节和 README 为准。

**验证**：6 项构建门禁 + pytest 215 passed + jsdom 87 passed；Playwright 重录 13 张截图 / 5 段动图，`record_screenshots.py --check` 通过；GitHub Pages、WorkBuddy 云站、本地 Streamlit 三端逐 tab 核对图片零破损。
