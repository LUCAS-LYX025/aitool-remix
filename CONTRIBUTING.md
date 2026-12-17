# 参与 aitool-remix 贡献

感谢你帮忙维护这份 AI / 测试工具索引。Issue、文档、数据条目、图标、测试和代码都欢迎。参与即表示你同意遵守 [行为准则](CODE_OF_CONDUCT.md)。

## 开始前

- **死链 / 字段失实 / 工具收录**：用 [GitHub Issues](https://github.com/LUCAS-LYX025/aitool-remix/issues)。死链附上条目名称，新工具附上官网地址和建议分类。
- **安全问题**：**不要**开公开 Issue。按 [SECURITY.md](SECURITY.md) 通过仓库的 Security 页私下报告。
- **较大的改动**（新增栏目、改数据结构、改渲染逻辑）：先开 Issue 说明要解决的问题和思路，方向确认后再发 PR。
- **数据真实性**：收录的是第三方站点，`description` 写「解决什么问题」，`compare` 字段是人工判断。请尽量核实官网信息与当前状态，不要写「很强大」这类空话。

## 本地启动

项目有两条渲染路径，按需选一条：

```bash
git clone https://github.com/LUCAS-LYX025/aitool-remix.git
cd aitool-remix
python3 -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
python3 -m pip install -r requirements.txt
streamlit run app.py               # 全功能版，http://localhost:8501
```

静态版无需装依赖：

```bash
python3 -m http.server 8080        # 打开 http://localhost:8080/index.html
```

线上是**静态优先 + Streamlit 实时补充**：静态站（GitHub Pages 与 WorkBuddy 云发布站）承担 7 个 tab 的全部浏览功能，快报由 `news.js` 快照在本页渲染；Streamlit 版负责 12 路新闻与 GitHub Star 的实时抓取，也支持 `?tab=前线快报&standalone=1` 专页模式。规范地址在 `data.json.siteMeta`（`staticSiteUrl` / `newsPageUrl`），云站地址见 `docs/DEPLOY.md`。改静态版时要守住图片显示、`?tab=` 深链与 `cloud.js` 的发布域名配置。

## 提交改动

1. Fork 仓库，从最新的 `main` 建一个短生命周期的分支。
2. 改动保持聚焦。新增或修正条目时按下面的「数据维护」流程走一遍校验。
3. 跑一遍相关的检查（见下）。
4. 发 Pull Request，说明**改了什么**、**为什么**、**怎么验证的**，列出你实际测过的环境（Streamlit / 静态 / 浏览器）。
5. 不要提交 `.cache/`、`.venv/`、`node_modules/`、截图临时文件或任何令牌。

### 检查命令

```bash
# 6 项构建门禁（与 CI quality-gate 一致，PR 必过）
python3 scripts/validate_data.py              # 数据契约 + 倒计时时效
python3 scripts/build_static_data.py --check  # data.js 是否与 data.json 同步
python3 scripts/build_header_css.py --check   # 外置 CSS 是否同步
python3 scripts/build_static_icons.py --check # 图标 / 品牌 SVG 是否同步
python3 scripts/check_cdn_version.py          # CDN tag 与 static/ 树是否一致（见下）
python3 scripts/build_font_subset.py --check  # 字体子集是否覆盖全部字符

# 外链巡检与内容发现（非门禁）
python3 scripts/check_links.py                # 外链存活巡检
python3 scripts/check_links.py --snapshot     # 巡检并更新前端用的 link-status.json
python3 scripts/check_links.py --track-content # 顺带记录官网标题/描述变化（供人工复核）
python3 scripts/discover_tools.py --dry-run    # 拉一批新工具候选（不写 data.json）
python3 scripts/fetch_qa_news_hub.py           # 从 qa-news-hub 同步订阅源文章种子
python3 scripts/fetch_news.py                  # 重新生成快报快照（含订阅源）

# 测试
python3 -m pytest tests/ -q                   # 数据契约 + Streamlit 应用测试
cd tests && npm install && npm test           # 静态版 DOM 行为（Node 22+）
cd e2e && npm ci && npx e2e run               # 浏览器 E2E 回归（Node 22+ / Chromium）
```

> **发版顺序提醒**：静态资源（图标/CSS/字体）进入 `static/` 后，`check_cdn_version.py` 会校验 `CDN_VERSION`（`app.py`）指向的 git tag 的 `static/` 树与当前代码一致。若改了 `static/`，必须先合并改动 → 打出含新树的新 tag → 再用一个 PR 把 `app.py` 的 `CDN_VERSION` 升到该 tag，否则门禁会拦截。详见 [DESIGN.md](DESIGN.md) 第 53 条。

## 数据维护

所有条目都在 `data.json`，是唯一数据源；静态版的 `data.js` 由它生成。场景配方写在顶层 `recipes`，`tools` 必须是已收录的工具名。收录新工具的完整流程：**改 `data.json` → 补图标 → 验链接 → 重生成 → 校验**。

### 加一个条目

在 `data.json` 对应栏目追加对象（`aiTools` / `aiResources` / `techResources` / `testTools` / `learningSites`；`prompts` / `mcps` / `openClaw` / `skills` 是借进 AI资源库 的分类，仍写各自的数组）：

```json
{
  "id": "unique-id",
  "name": "工具名",
  "url": "https://example.com",
  "description": "一句话说清它能干什么",
  "tags": ["标签1", "标签2", "标签3"],
  "category": "AI编程",
  "compare": { "price": "免费", "openSource": "是", "api": "是", "chinese": "是", "scenarios": ["..."] }
}
```

约定：

- `id` 在同栏目内唯一；`url` 必须是 http(s) 的可访问地址
- `tags` 控制 3~6 个，太多会稀释搜索权重
- `description` 写「解决什么问题」，不要写空话
- 带分类的栏目（`aiTools` / `aiResources` / `techResources` / `prompts` / `skills` / `mcps` / `testTools` / `learningSites` / `openClaw`）必须填 `category`，且值要在对应 `*Categories` 列表里，**不允许留空**
- `compare` 五个字段尽量齐全；缺失时页面会按 `tags` / `description` 推断，但对比结果会不准
- `aliases` 可选（1~4 个去重非空字符串）：产品更名 / 收购后的旧名检索别名（如 Clawdbot、通义千问、v0.dev），只参与搜索不渲染
- `aiTools` 的 `category` 目前是 12 个 ai-bot.cn 场景分类：`AI写作 / AI图像 / AI视频 / AI办公 / AI智能体 / AI聊天助手 / AI编程 / AI设计 / AI音频 / AI搜索 / AI开发平台 / AI内容检测`。一个工具跨多个领域时，优先归到更具体的分类；非 AI 的开发工具 / 数据文档进「技术资源库」的 `techResources`

批量收录时先去重：按「规范化名称（小写、去空格与标点）+ 别名」和「归一化 URL（去 utm 等跟踪参数、去 www）」双重比对现有条目，命中任一即视为已收录，避免同一产品重复上架。失效域名（产品更名 / 被收购）要换成当前官网，并在 `description` 里注明。

仓库每周一会自动跑 `discover_tools.py` 生成候选清单并开 Issue（`docs/candidates/` 下也有归档），`check_links.py --track-content` 会把官网标题/描述变化写进 `content-status.json`。这些都只是**待复核线索**，不会改 `data.json`——按上面的流程人工确认后再收录。

线上采用「静态快报页 + Streamlit 实时专页」：`fetch_qa_news_hub.py` 把 qa-news-hub 的订阅源文章导出为 `qa_news_hub_seed.json`，`fetch_news.py` 再与 12 路 RSS 合并生成 `news_seed.json`；`scripts/build_static_news.py` 从种子生成 `news.js`，静态站据此渲染与 Streamlit 版同款的快报页面（hero / banner / 每日摘要 / 日期分组 / 分类 pills / 20 条分页 / 来源筛选 / 搜索 / 收藏）。Streamlit 专页仍按 30 分钟节奏实时刷新，不需要手工维护。每源固定 8 条；热榜（12 条/页）、Claude/Codex 专栏（9 条/页）、每日快讯（20 条/页）三块各自分页；「立即刷新快报」按钮在页面顶部关键词筛选右侧。首次初始化订阅源种子用 `python3 scripts/fetch_qa_news_hub.py --per-column 180 --limit 3000`（五栏目各 180 条），日常增量用 `python3 scripts/fetch_qa_news_hub.py --limit 400`（按归一 URL 累加、不覆盖）。种子更新后要重跑 `build_static_news.py` 才会反映到静态站。
### 加图标

1. 图标丢进 `icons/`，文件名建议用域名 slug，如 `openai-com.png`
2. 在 `icons/name_overrides.json` 加映射：`{ "网站名称": "openai-com" }`
3. 也可以跑 `python3 scripts/fetch_icons.py` 自动抓取缺失的图标

### 加倒计时事件 / 高星仓库分组

- 倒计时事件在 `data.json` 的 `aiUpcomingEvents` 里追加，`target_at` 必须是带时区的未来时间，过期条目会让 `validate_data.py` 报错
- 高星仓库在 `data.json` 的 `skillHotspots` 里按分组维护，渲染在「开源项目探索」默认视图，每组一个并排 tab；新增条目 Star 必须 ≥ 15.2k（`e2e-inc/e2e` 基准），`tests/test_data.py` 会守住 7 组 / 44 条的数量
- Streamlit 端对含 GitHub 仓库地址的条目定时拉最新 Star 和提交时间；静态端用 `data.js` 快照展示

## 代码位置

| 想做什么 | 看这里 |
| --- | --- |
| 加 / 改工具条目 | `data.json` 对应栏目数组 |
| 改静态版渲染 | `app.js` + `styles.css`，数据来自 `data.js`（线上主门面） |
| 改 Streamlit 版 | `app.py`，新闻 / 高星仓库 / 对比逻辑都在这里（`standalone` 快报专页模式见 `is_standalone_news()`） |
| 改静态快报页 | `news.js` 由 `scripts/build_static_news.py` 生成；样式在 `styles.css` 的 `.daily-*` / `.digest-*` 规则里，改完要和 Streamlit 版对照 |
| 改收藏云同步 | `cloud.js`（SDK + OAuth + `public.favorites`）；换发布域名后重新 activate 并同步 endpoint |
| 改线上入口地址 | `data.json` 的 `siteMeta.staticSiteUrl` / `newsPageUrl`，改后重生成 `data.js` |
| 改数据契约校验 | `scripts/validate_data.py` |
| 改静态数据生成 | `scripts/build_static_data.py`；整站产物打包用 `scripts/build_static_bundle.py` |
| 加新字 / 改文案 | 改完跑 `python3 scripts/build_font_subset.py` 重建字体子集 |
| 更新演示截图 / 动图 | `python3 scripts/record_screenshots.py`（见下） |
| 补图标 | `icons/` + `icons/name_overrides.json` |

改完 `data.json` 一定要跑 `python3 scripts/build_static_data.py` 重新生成 `data.js`，否则静态版不生效，`tests/test_data.py` 也会因两者不一致而失败。若改动引入了新的汉字（如新工具描述），还要跑 `python3 scripts/build_font_subset.py` 重建 woff2 子集，否则缺字会回退到系统字体；CI 的 `build_font_subset.py --check` 会拦截这种情况。

**演示素材**：`docs/screenshots/` 下的截图与动图由 `scripts/record_screenshots.py` 从真实运行的实例逐帧录制，不是设计稿。数据大改（工具数、栏目、界面）后应重录一次：先 `pip install playwright && playwright install chromium`，再 `python3 scripts/record_screenshots.py`（脚本会自动拉起静态服务与 Streamlit 实例）。本机没有内置 Chromium 时可设 `PW_CHROME_EXECUTABLE` 指向系统 Chrome，`WB_STREAMLIT_PYTHON` 指向装了 Streamlit 的解释器。`python3 scripts/record_screenshots.py --check` 校验素材时效 **与 DOM 契约**（录制时把栏目列表、12 个资源数组的总数写入 `docs/screenshots/.manifest.json`，比对当前 `data.json`；UI 改版或补条目后必须重录）。新增栏目时记得在脚本的 `SCREENSHOTS` 列表里登记新截图。录制内容说明见 [SCREENSHOTS.md](docs/SCREENSHOTS.md)。

## 许可

aitool-remix 采用 [MIT License](LICENSE) 发布。参与贡献即表示你的改动按同样条款授权。收录的第三方站点与图标版权归各自所有者，列在本项目里不代表它们为本站背书。
