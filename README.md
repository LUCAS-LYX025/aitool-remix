> **项目文档：[设计决策](DESIGN.md) · [贡献指南](CONTRIBUTING.md) · [行为准则](CODE_OF_CONDUCT.md)（[中文](docs/code_of_conduct.zh-CN.md)） · [安全策略](SECURITY.md) · [MIT 许可](LICENSE)**

**简体中文** · 文档入口：[快速开始](#快速开始) · [功能演示（截图+动图）](docs/SCREENSHOTS.md) · [功能细节](#功能细节) · [数据维护](#数据维护) · [目录结构](#目录结构)

> **本机两条路：[Streamlit 全功能版](#streamlit-版全功能) · [纯静态版](#纯静态版无需装依赖) · 数据结构见 [data.json](data.json)**

> **线上入口**：[GitHub Pages 静态站](https://lucas-lyx025.github.io/aitool-remix/) 与 [WorkBuddy 云发布站](https://aitool-remix-lucas8.app.workbuddy.host/?sharecode=YXHOXG7I6Z) 都提供完整的静态版体验：7 个 tab、本地快报页（`news.js` 快照）、高星仓库精选 7 组并排切换、方案中心六视图，以及 WorkBuddy 登录后的收藏云同步（云站可国内直连；重新发布若换域名需更新云接入配置）。[Streamlit 全功能版](https://aitool-remix-lucas.streamlit.app/?tab=%F0%9F%9A%80%20%E5%89%8D%E7%BA%BF%E5%BF%AB%E6%8A%A5&standalone=1) 保留服务端实时抓取的快报与热点，国内访问可能受限。`data.json.siteMeta` 里的 `staticSiteUrl` / `newsPageUrl` 是前两个规范地址的单一真相源，云站地址见 [docs/DEPLOY.md](docs/DEPLOY.md)。静态产物由 `scripts/build_static_bundle.py` 统一打包（`index.html` + `favicon.ico` + `app.js` + `styles.css` + `data.js`(+`.gz`/`.br`) + `news.js` + `cloud.js` + `sw.js` + `assets/` + `fonts/` + `icons/` + `static/oss-covers/`，约 27MB；漏一个目录就会整片缺图）。详见 [部署](#部署) 与 [docs/DEPLOY.md](docs/DEPLOY.md)。

<div align="center">

# aitool-remix

## 2018 个 AI 与技术资源，收进一个能筛、能搜、能对比的页面

**收藏夹只是一堆链接；这里给每个条目补上用途说明、标签和结构化对比字段，让它从「书签备份」变成真正能用的索引。**

**云服务（收藏跨设备同步 + WorkBuddy 账号登录） · 双端同源 · 分类筛选 · 关键词搜索 · 横向对比 · 平替雷达 · 场景配方（角色筛选 + 执行进度） · 选型决策器（命名方案 + 回放对比） · 每日发现 · 学习路径 · 价格/许可徽标 · 筛选态提示 · 我的工作台 · 前线快报 · 本地图标**

![aitool-remix 功能演示：栏目切换、高星分组、关键词搜索、分类筛选](docs/screenshots/demo-main.gif)

*动图演示：栏目切换 → 高星仓库分组切换 → 关键词搜索 → 分类筛选（静态版；实时快报抓取为 Streamlit 全功能版专属，静态版有同款快报页面，见 [演示文档](docs/SCREENSHOTS.md)）*

收录 AI资源库（含 Prompt / MCP / OpenClaw / Skill 分类）· 技术资源库（含软件测试工具、学习网站）· 开源项目探索（307 个 GitHub 项目图文卡片 + 44 个高星仓库精选）· 前线快报

</div>

<div align="left">

**从源码运行**

Streamlit 版（全功能）：

```bash
git clone https://github.com/LUCAS-LYX025/aitool-remix.git
cd aitool-remix
python3 -m venv .venv
source .venv/bin/activate        # Windows 用 .venv\Scripts\activate
pip install -r requirements.txt
streamlit run app.py
```

纯静态版（无需装依赖）：

```bash
cd aitool-remix
python3 -m http.server 8080
# 打开 http://localhost:8080/index.html
```

Windows 用户把 `source .venv/bin/activate` 换成 `.venv\Scripts\activate`。Streamlit 版打开 `http://localhost:8501`，静态版打开 `http://localhost:8080/index.html`。

Docker 版（免装 Python 依赖）：

```bash
docker run --rm -p 8501:8501 ghcr.io/lucas-lyx025/aitool-remix:latest
# 打开 http://localhost:8501
```

</div>

**[GitHub](https://github.com/LUCAS-LYX025/aitool-remix)** · [Issues](https://github.com/LUCAS-LYX025/aitool-remix/issues) · [界面与功能演示](docs/SCREENSHOTS.md) · [数据维护](#数据维护) · [测试](#测试)

[![Python](https://img.shields.io/badge/Python-3.9%2B-3776AB?logo=python&logoColor=white)](https://www.python.org/)
[![Streamlit](https://img.shields.io/badge/Streamlit-1.37%2B-FF4B4B?logo=streamlit&logoColor=white)](https://streamlit.io/)
[![entries](https://img.shields.io/badge/entries-2018-4CAF50)](#收录了什么)
[![icons](https://img.shields.io/badge/local%20icons-1645-blue)](#图标)
[![tests](https://img.shields.io/badge/tests-pytest%20%2B%20jest-blue)](#测试)

---

## aitool-remix 能为你做什么

| | |
| --- | --- |
| **记住每个工具是干什么的** | 2018 个条目都带一句话用途、标签和分类，收藏夹里那串忘了含义的链接，在这里一眼就知道能用来干嘛 |
| **同类工具直接横着比** | 勾选最多 3 个工具，按价格、开源、API、中文支持、适用场景拉出对比表，不用一个个点开试；一键导出 Markdown 发给同事 |
| **给商业工具找开源平替** | 平替雷达把「ChatGPT ↔ 开源/免费替代」这类关系显式整理好，搜工具名或场景就能查 |
| **AI 圈的动静集中看** | 前线快报聚合 12 个新闻源，实时头条 + 热度趋势 + 发布会倒计时，不用在十几个站点之间来回切 |
| **按场景直接抄作业** | 12 套场景配方把工具、步骤、Prompt、验收清单串起来，从「找工具」变成「能落地」；可按适用角色筛选，勾选验收项即记录执行进度（本地保存） |
| **带着约束做选型** | 选型决策器支持硬约束过滤 + 加权评分，还能一键生成可复制的选型 Prompt；多份命名方案可并列回放对比 |
| **每天发现新工具** | 「每日发现」按日期从全站稳定挑选 3 个工具，刷新不变、可分享；「学习路径」把学习网站、工具、配方串成可跟做的路线 |
| **一眼看清价格与许可** | 卡片上直接显示价格 / 开源只读徽标，数据来自人工整理的 compare 字段并标注「仅供参考」，可一键纠错 |
| **把常用东西收进工作台** | 工具 / 配方 / 平替 / 决策 / 每日发现 / 学习路径 / 开源项目都能收藏，打标签、导出 Markdown/JSON；静态版可登录 WorkBuddy 账号把收藏同步到云端，换设备继续用；未登录时仍只存本机 |

## 核心理念

<table>
<tr>
<td width="33%" valign="top">

**🗂️ 结构化索引**

**每条链接都补上用途、标签和对比字段。**

- 2018 个条目统一数据结构，带 `compare` 对比字段
- 分类筛选 + 关键词搜索，找东西不用翻收藏夹
- 产品更名 / 收购后的旧名也能搜到（`aliases`）
- 场景配方跨栏目串联工具、步骤、Prompt 与验收清单

</td>
<td width="33%" valign="top">

**⚡ 双端同源**

**一套数据，两个前端，各取所需。**

- Streamlit 版全功能：对比、快报、热点都在
- 纯静态版零依赖：扔到任意静态托管就能跑
- `data.js` 由 `data.json` 自动生成，测试断言两者一致

</td>
<td width="33%" valign="top">

**🔄 持续新鲜**

**热点和资讯会自动更新，不是死快照。**

- 前线快报 12 源分层加权、快照 TTL 15 分钟
- 高星仓库精选按 Star 阈值（15.2k+）收录 44 个仓库、7 组并排切换；Streamlit 端定时拉最新 Star 和提交时间
- 外链每周自动巡检并生成 `link-status.json`，双端卡片直接标记异常链接
- 数据契约校验与 `data.js` 一致性检查随测试运行

</td>
</tr>
</table>

## 快速开始

> 个人维护的导航站，两条渲染路径共用同一套数据。按需选一条即可，静态版不需要 Python 环境。

<details>
<summary><b>Streamlit 版（全功能）</b></summary>

```bash
git clone https://github.com/LUCAS-LYX025/aitool-remix.git
cd aitool-remix
python3 -m venv .venv
source .venv/bin/activate        # Windows 用 .venv\Scripts\activate

pip install -r requirements.txt
streamlit run app.py
```

浏览器打开 `http://localhost:8501`。兼容 Streamlit 1.37 ~ 1.x：1.37 没有 `st.pills`，栏目分类会自动降级为横向 radio，不会因为版本低而崩页面。

</details>

<details>
<summary><b>纯静态版（无需装依赖）</b></summary>

```bash
cd aitool-remix
python3 -m http.server 8080
# 打开 http://localhost:8080/index.html
```

因为用的是相对路径，直接把 `index.html`、`app.js`、`data.js`、`styles.css` 和 `icons/` 拷到一个目录里也能跑，双击 `index.html` 即可（完整部署还要带上 `news.js`、`assets/`、`fonts/` 和 `static/oss-covers/`，见 `scripts/build_static_bundle.py`）。静态版现在与 Streamlit 版同源同构：**浏览、筛选、搜索、资源对比（最多 3 项，支持导出 Markdown）、方案中心六视图（场景配方 / 平替雷达 / 选型决策器 / 每日发现 / 学习路径 / 我的工作台）**都可用；**前线快报**由 `news.js` 快照自行渲染，样式与 Streamlit 版对齐（hero / banner / 每日摘要 / 日期分组 / 分类 pills / 分页 20 条一页 / 来源筛选 / 搜索 / 收藏），不再外链 Streamlit 专页——国内访问 Streamlit 域名受限；**高星仓库精选**以 `data.json` 快照展示 7 组并排 tab（不定时拉取）。静态版支持 `?tab=` 深链，落到指定栏目（含 `?tab=🚀 前线快报`）；只有 `news.js` 缺失时才回退到 Streamlit 专页。

</details>

<details>
<summary><b>数据为什么要先生成一次？</b></summary>

静态版的 `data.js` 不再是手工快照，它由 `scripts/build_static_data.py` 从 `data.json` 生成（连同图标映射一起打包）。改完 `data.json` 后要重新生成一次：

```bash
python3 scripts/build_static_data.py          # 重新生成 data.js
python3 scripts/build_static_data.py --check  # 只检查是否已同步（CI 用）
```

`tests/test_data.py` 会断言两者条目完全一致，漏跑生成脚本会直接测试失败。

</details>

<details>
<summary><b>Streamlit 版的首屏样式为什么要生成一次？</b></summary>

`app.py` 的 ~163KB 内联 CSS 没有每次 rerun 都整块重发，而是外置成带内容指纹的 `static/header.<hash>.css`，页面只注入一行 `@import`，浏览器缓存后跨 rerun 零重传。外置文件是**自包含**的——侧栏图标 CSS 也已内联进去，不依赖二级 `@import`（Cloud 代理下二级 @import 不生效会让图标变灰块）。改完 `app.py` 里的 `_HEADER_CSS` 或侧栏图标后要重新生成一次：

```bash
python3 scripts/build_header_css.py          # 重新生成 static/header.<hash>.css
python3 scripts/build_header_css.py --check  # 只检查外置包是否已同步（CI 用）
```

文件名带 md5 指纹，内容一变 URL 就变、缓存自动失效；漏跑生成脚本会在 CI 的 `build_header_css.py --check` 和 `tests/test_new_features.py` 里失败。

</details>

## 为什么是 aitool-remix

把链接收进一个页面只是第一步，**让它能被找到、能被比较、能跟上变化**才是重点。日常用工具时通常卡在这几处：

| 遇到的问题 | aitool-remix 的做法 |
| --- | --- |
| **收藏夹爆炸** —— 攒了几百条链接，过两周就忘了某条是干什么的 | **用途 + 标签** —— 每个条目一句话说清「解决什么问题」，关键词一搜就出来 |
| **候选太多难抉择** —— 同一个需求下五个工具，要一个个点开试才知道差别 | **横向对比** —— `compare` 字段覆盖价格、开源、API、中文、场景，勾选即出对比表 |
| **追热点太累** —— 想看 AI 圈今天发生了什么，得在十几个站点之间来回切 | **前线快报** —— 12 源分层聚合，头条 + 热度趋势 + 发布会倒计时一页看全 |
| **测试工具和 AI 工具散在两处** —— 找的时候想不起放哪了 | **统一索引** —— AI资源库（含 Prompt / MCP / OpenClaw / Skill 分类）、测试工具、学习网站收录在同一站 |

## 工作方式

一条数据，从 `data.json` 出发，经两套前端渲染，最终落到浏览器里：

```mermaid
flowchart LR
  A[data.json<br/>唯一数据源] --> B[build_static_data.py<br/>生成图标映射]
  A --> C[app.py<br/>Streamlit 全功能版]
  B --> D[data.js<br/>静态版数据]
  D --> E[index.html + app.js<br/>纯静态版]
  C --> F[筛选 · 搜索 · 对比<br/>前线快报 · 高星仓库精选]
  E --> G[筛选 · 搜索 · 对比 · 本地快报 · 云同步]
  A --> H[validate_data.py<br/>契约校验]
  H --> A
```

| 谁 | 怎么用 |
| --- | --- |
| **想找工具的人** | 按栏目和分类筛，关键词搜，勾选对比，点卡片跳官网 |
| **关注 AI 动态的人** | 在前线快报看头条、热度榜和发布会倒计时 |
| **维护站点的人** | 改 `data.json` → 补图标 → 验链接 → 重生成 → 校验，五步收录新工具 |
| **部署的人** | Streamlit 版丢到 Cloud，静态版丢到任意静态托管 |

所有条目都是第三方站点，数据只在 `data.json` 里，改一处两个前端同步生效。

## 收录了什么

| 栏目 | 条目 | 分类数 | 说明 |
| --- | --- | --- | --- |
| AI 资源库 | 1593 | 17 | AI写作 / AI图像 / AI视频 / AI办公 / AI智能体 / AI聊天助手 / AI编程 / AI设计 / AI音频 / AI搜索 / AI开发平台 / AI内容检测（按 ai-bot.cn 的使用场景分类）+ AI提示指令 / AI训练模型 / MCP / OpenClaw / Skill |
| 技术资源库 | 425 | 9 | 九大层面（测试工具 / 开发资源 / 架构设计 / 运维部署 / 嵌入式与硬件 / 安全与网络安全 / 数据与AI工程 / 移动端与网络通信 / 学习资源），每个层面下再按细分方向设子分类，侧栏可展开逐级筛选 |
| **合计** | **2018** | — | 全部带 `compare` 对比字段（覆盖率 100%）；开源项目单列，不计入此合计 |

顶栏只留两个工具栏目：**AI资源库** 与 **技术资源库**。AI资源库 的分类口径参考 [ai-bot.cn](https://ai-bot.cn/) 按使用场景划分：写作、图像、视频、办公、智能体、聊天助手、编程、设计、音频、搜索、开发平台、内容检测；MCP（26 条）、Prompt（39 条，现名「AI提示指令」）、OpenClaw（23 条）、Skill（33 条）、AI训练模型（62 条）也收在这里。与 AI 不直接相关的开发工具（VS Code / Vite / Vercel / GitHub）、榜单与文献站、软件测试工具和学习网站，统一进「技术资源库」。老链接 `?tab=AI工具`、`?tab=软件测试`、`?tab=MCP`、`?tab=Prompt`、`?tab=Skill` 都会落到对应栏目，不会掉回首页。

> **一次全量扩充**：为对齐主流 AI 导航站的覆盖面，2026-12 一次补入 589 个工具，并按 ai-bot.cn 的场景分类重新归档。收录前按「名称 + 别名 + 归一化 URL」去重，重复条目（如文心一言、Qwen、Sora）不重复上架；失效域名（Kimi、Tabnine）已替换为当前官网。逐条明细见 [docs/added-tools-589.csv](docs/added-tools-589.csv)。

另一个独立板块：

| 板块 | 项目 | 分组 | 说明 |
| --- | --- | --- | --- |
| 开源项目探索 | 307 | 13 领域 + 7 组高星精选 | GitHub 图文卡片；高星精选按 Star ≥ 15.2k 收录 44 个仓库，7 组并排 tab 切换 |

另外两个栏目：

- **前线快报**：聚合 12 个 AI 新闻源，实时头条 + 热度趋势榜 + 发布会倒计时卡片；静态版由 `news.js` 快照渲染同款页面，Streamlit 版负责实时抓取
- **开源项目探索**：307 个 GitHub 开源项目的图文卡片库，领域分类放在左侧栏筛选（与其它栏目一致，首屏不被分类挤占）、支持关键词搜索，一键直达仓库与中文实战解读；按 GitHub 仓库去重（同仓库多篇文章合并为「解读 ②」角标）；按钮行内星标点一下收藏、再点取消并给 toast 回执（收进「我的工作台」）；默认视图的「高星仓库精选」按 7 组并排 tab 切换（44 个仓库，Star ≥ 15.2k）；QA Toolkit 等姊妹项目已收进这里，技术资源库不再重复展示项目介绍卡

<details>
<summary>展开看界面截图（含顶部动图演示）</summary>

各栏目的静态截图见下表；栏目切换、搜索、筛选、对比的完整操作流程见顶部 [动图演示](#aitool-remix)。

| AI资源库 | 技术资源库 |
| --- | --- |
| ![AI资源库](docs/screenshots/01_ai_tools.jpg) | ![技术资源库](docs/screenshots/06_test_tools.jpg) |

| AI资源库 · Prompt 分类 | AI资源库 · OpenClaw 分类 |
| --- | --- |
| ![Prompt](docs/screenshots/02_prompts.jpg) | ![OpenClaw](docs/screenshots/05_openclaw.jpg) |

| AI资源库 · Skill 分类 | AI资源库 · MCP 分类 |
| --- | --- |
| ![Skill](docs/screenshots/03_skills.jpg) | ![MCP](docs/screenshots/04_mcp.jpg) |

| 技术资源库（含学习资源，Streamlit） | 关于我们 |
| --- | --- |
| ![技术资源库（Streamlit）](docs/screenshots/07_learning_sites.jpg) | ![关于我们](docs/screenshots/08_announcement.jpg) |

| 开源项目探索 · 高星仓库精选 | 前线快报（静态版） |
| --- | --- |
| ![开源项目探索](docs/screenshots/12_oss_projects.jpg) | ![前线快报](docs/screenshots/13_news.jpg) |

</details>

## 两个前端，一份数据

这个项目有两条渲染路径，共用同一套数据结构：

| | Streamlit 版 | 纯静态版 |
| --- | --- | --- |
| 入口 | `app.py`（9903 行） | `index.html` + `app.js`（+ `news.js` / `cloud.js`） |
| 数据源 | `data.json`（全量） | `data.js`（由 `data.json` 生成） |
| 栏目 | 7 个 tab（前线快报 / AI资源库 / 技术资源库 / 开源项目探索 / 方案中心 / 我的工作台 / 关于我们） | 同 7 个 tab；方案中心六视图收进侧栏 |
| 前线快报 | ✅ 12 源实时聚合 + 倒计时（`?standalone=1` 专页模式） | ✅ `news.js` 快照渲染同款页面：hero / banner / 每日摘要 / 日期分组 / 分类 pills / 20 条分页 / 来源筛选 / 搜索 / 收藏 |
| 资源对比 | ✅ 最多选 3 个横向对比 + 导出 Markdown | ✅ 同款对比面板「资源对比」+ 导出 Markdown（可选工具 / 学习资源池） |
| 高星仓库精选 | ✅ 7 组 / 44 仓库，定时拉 GitHub Star | ✅ 同 7 组并排 tab，使用 `data.json` 快照（不定时拉取） |
| 分类筛选 / 搜索 | ✅ | ✅ |
| 场景配方 / 选型决策器 / 我的工作台 | ✅ | ✅（同款交互；静态版可登录 WorkBuddy 账号云同步收藏） |
| 卡片纠错入口 | ✅ | ✅（预填 Issue 模板） |
| `?tab=` 深链 | ✅ | ✅（含 `?tab=🚀 前线快报`，直接落到本地快报页） |
| 云同步收藏 | —（会话 + 导出 / 导入迁移） | ✅ `cloud.js` + WorkBuddy OAuth，`public.favorites` 表按 `owner_id` 隔离；未登录时存 `localStorage` |
| 部署 | Streamlit Community Cloud（国内访问受限） | GitHub Pages / WorkBuddy 云发布站 / 任意静态托管 |

## 功能细节

> 想先看效果：顶部有全局演示动图，下面「场景配方库」「选型决策器」两节各有一段真实操作录屏，跟着走一遍就能上手。完整的分步演示（含深链接、工作台、其余栏目）见 [界面与功能演示](docs/SCREENSHOTS.md)。

### 前线快报

12 个源按 tier 分层加权，S 级（OpenAI News、DeepMind、arXiv cs.AI、Hugging Face）权重最高，A 级次之，社区源（Reddit 两个板块）兜底；另叠加 [qa-news-hub](https://github.com/LUCAS-LYX025/qa-news-hub) 订阅源采集的文章（归一 URL + 标题双重去重后并入同一批事件，来源显示原始站点名）：

- 抓取超时 4.2 秒、12 个线程并发，避免某个源挂掉拖垮整页
- 订阅源文章由 `qa_news_hub_seed.json` 提供；设置 `QA_NEWS_HUB_API_URL` 后会优先实时拉取，拉不到自动回退种子
- 结果落盘到 `.cache/ai_news_snapshot.json`，快照 TTL 15 分钟；每源条数固定 8 条，无侧栏设置，「立即刷新快报」按钮在页面顶部关键词筛选右侧
- 源全挂时回退到陈旧快照，最长容忍 7 天；拉取失败的来源逐条列在「抓取提示」折叠面板里
- 页面默认每 30 分钟自动刷新一轮：刷新跑在 `st.fragment` 局部渲染里，关键词、来源/区域筛选、时间范围等设置不会被清掉
- 信息量预设、极速模式开关和四个数量滑块已移除；**AI 热度趋势榜（12 条/页）、Claude/Codex 专栏（9 条/页）、每日快讯（20 条/页）三块各自分页**，样式为「共 N 条 ‹ 1 2 3 … 末页 › 跳至 [X] 页 [确定]」，页码状态在 30 分钟自动刷新后保留
- 订阅源种子按栏目均衡初始化（每栏目 180 条）；后续每日刷新按归一 URL 累加新文章、不覆盖旧条目。封面图只验活当前页，避免近千条事件拖慢首屏
- 来源/区域筛选留空表示不筛选；自动刷新抓到的新来源会自动加入选中集，不会被静默过滤
- 选择具体「时间范围」时会排除发布时间无法解析的条目（「全部」下仍然展示）
- `aiUpcomingEvents` 里未过期的事件渲染成倒计时卡片；过期条目会被 `scripts/validate_data.py` 拦下

静态版不走服务端，但页面结构已经对齐 Streamlit 版：`scripts/build_static_news.py` 把快照写进 `news.js`，前端渲染 hero / banner /「今日快讯」摘要 / 日期分组 / 分类 pills /「全部 / 未读」筛选 / 20 条一页的翻页控件，并支持关键词搜索与收藏进工作台。样式差异（字号、卡片、分页条）已逐项对齐，截图见 [docs/SCREENSHOTS.md](docs/SCREENSHOTS.md)。

### 资源对比

**它做什么**：把几个候选工具的关键属性并排摆在一张表里，省掉逐个点开官网、翻定价页的功夫。Streamlit 版与静态版都有对比面板（静态版标题为「资源对比」），选满 2 项即可导出 Markdown。

**怎么用**：进任一工具栏目 → 展开对比面板 → 勾选最多 3 个条目（如 ChatGPT / Claude / Gemini；技术资源库可在「工具 / 学习资源」之间切换对比池）→ 对比表按价格、开源、API、中文支持、适用场景几个维度拉出来。选满 2 个后点「导出对比表」，会下载一份 Markdown 表格，可直接发给同事或贴进文档；表格末尾自带数据来源与「仅供参考」脚注。

每个条目的 `compare` 字段是对比表的数据来源：

```json
{
  "compare": {
    "price": "免费+付费",
    "openSource": "是/否/部分",
    "api": "是/否/部分",
    "chinese": "是/否/部分",
    "scenarios": ["适用场景1", "适用场景2", "适用场景3"]
  }
}
```

字段缺失时会退回到按 `tags` / `description` 关键词推断，所以新加条目忘写 `compare` 也不会直接崩掉，只是对比结果不够准。这个兜底是有意的：数据总有补不齐的时候，页面不该因此白屏。

### 平替雷达

**它做什么**：给商业工具找开源 / 免费的同类替代。「ChatGPT 有没有能本地跑的开源版」「Midjourney 的免费替代是什么」这类问题，用关键词在导航站里搜是搜不出来的——平替雷达把这种「商业工具 ↔ 开源替代」的关系显式整理出来。位于「方案中心」栏目的一个视图，双端都有。

**怎么用**：方案中心 → 平替雷达 → 输入工具名（如 ChatGPT）或从场景分类里挑一类 → 每张卡片左边是商业工具，右边是可点击的开源 / 免费替代品，下面一句说明为什么能替。

`data.json` 的 `alternatives` 是人工整理的关系表，每条的 `target` / `substitutes` 都必须引用真实条目 id：

```json
{
  "target": {"id": "1", "name": "ChatGPT"},
  "substitutes": [{"id": "8", "name": "DeepSeek"}, {"id": "41", "name": "Ollama"}],
  "reason": "想要开源或本地部署的对话助手……",
  "category": "AI聊天助手"
}
```

- 关键词同时匹配商业工具名和替代品名——搜 `DeepSeek` 也能反查到它可替 ChatGPT / Claude
- 卡片只陈述可核对的客观差异（开源 / 免费 / 可自部署），不编造「效果一样」之类的能力断言；具体能力以官方为准
- 整组可一键收藏进工作台；`scripts/validate_data.py` 会拦截写错的 id、重复 target 和空说明，避免死链与空卡片

### 场景配方库

**它做什么**：工具收得再全，真接手一个任务时还是不知道「先开哪个、按什么顺序做、做到什么程度算完」。配方把这件事变成照着走的步骤，从「找工具」变成「能落地」。这是本项目最有别于普通导航站的一块。

`data.json` 的 `recipes` 收录 12 套跨栏目方案：

| 场景 | 适用角色 |
| --- | --- |
| 接口自动化测试 | 测试工程师 / 产品工程师 |
| 性能压测与容量评估 | 测试工程师 / 产品工程师 |
| Web UI 自动化与视觉回归 | 测试工程师 / 产品工程师 |
| 移动端兼容与抓包排查 | 测试工程师 |
| 安全测试基础扫描 | 测试工程师 / 产品工程师 |
| 需求到测试用例与缺陷闭环 | 测试工程师 / 项目经理 |
| 契约测试与依赖隔离 | 测试工程师 / 产品工程师 |
| AI 辅助测试提效 | 测试工程师 / 产品工程师 |
| Prompt 质量评估与回归 | 产品工程师 / 测试工程师 |
| 产品需求到上线验收 | 项目经理 / 产品工程师 / 测试工程师 |
| AI 辅助内容创作 | 内容运营 / 自媒体作者 / 产品经理 |
| AI 辅助数据分析 | 数据分析师 / 运营 / 产品经理 |

每套配方包含五个部分：

- `roles` / `scene` / `pain`：适用角色、场景与痛点，先确认这套是不是写给你的
- `tools`：工具名列表，渲染时按名称回查全站条目拿 URL，不留重复链接
- `steps`：执行步骤，从第一步到最后一步的顺序
- `prompt`：一段可直接复制的 Prompt，粘到外部大模型就能生成用例、脚本或报告初稿
- `checklist`：验收清单，上线前逐条确认的检查项；现在可以直接勾选，进度本地保存

**按角色筛选与执行进度**：配方区顶部有一行「适用角色」筛选（测试工程师 / 产品经理等），点一下就只留写给你那几套；筛选条件会以标签形式常驻显示，一键清除。每套配方的验收清单可以逐条勾选，进度条实时显示「已完成 N/M 项」——Streamlit 版存在会话里，静态版存 `localStorage`，刷新页面不丢。筛选逻辑放在 `core/pure.py` 的 `filter_recipes` / `recipe_roles`，双端同构。

**怎么用**（以「接口自动化测试」为例）：

![场景配方操作演示：搜索、展开配方、查看 Prompt、收藏到工作台](docs/screenshots/tutorial-recipe.gif)

1. 点「方案中心」tab → 左侧栏切到「场景配方」视图，12 套方案按场景列好
2. 搜索框输入「接口自动化」，从 12 套缩到 1 套
3. 点开「接口自动化测试」折叠面板，角色、痛点、工具链全展开
4. 往下看「执行步骤」和「可直接复制的 Prompt」
5. 点「下载 Prompt」或「收藏此配方到工作台」，拿到 .txt 文件或存进收藏

接口自动化这套给的工具链是 Apifox + HttpRunner + pytest + Allure Report + ChatGPT，步骤从「用 Apifox 梳理接口文档与环境变量」写到「用 Allure 生成报告归档」，附的 Prompt 覆盖正常值、边界值、必填缺失、权限异常、幂等重复提交五类用例。验收清单里的 5 条（环境变量隔离、token 不入库、每条用例至少一条业务断言、失败可单独重跑、报告含请求响应原文）直接当 code review 检查项也合适。

配方里的工具名字不是写死链接，而是渲染时回查全站条目拿 URL——某个工具的官网换了地址，改一处数据，所有配方里的链接跟着更新，不会留下一堆失效副本。Streamlit 版可下载 Prompt 并把配方收藏进工作台；静态版同样支持搜索、分类筛选与收藏。

### 选型决策器

**它做什么**：一堆工具摆在面前，「我觉得这个好」说不出依据，团队里也难达成共识。决策器把主观判断拆成硬约束和加权评分，算出 0 到 100 的分数，分推荐 / 备选 / 不推荐三档，并生成一段可直接复核的 Prompt。评分只使用现有 `compare`、标签和描述，不编造事实：未知/未核实的维度不计入总分，结果里标注「N 个维度数据不足」，而不是给猜出来的中间分。

**怎么用**（以「免费、开源、中文友好的接口测试工具」为例）：

![选型决策器操作演示：填场景、勾硬约束、调权重、看推荐](docs/screenshots/tutorial-decision.gif)

1. 点「方案中心」tab → 左侧栏切到「选型决策器」视图，候选范围默认「全部」，可缩到单个栏目
2. 在「我要解决的问题」填场景，比如「接口自动化测试」——这一项参与「场景匹配」打分
3. 勾硬约束：必须开源 + 必须中文友好 + 只看免费 / 试用，不满足的候选直接被过滤，不进候选池
4. 拖六个权重滑块（0 = 不考虑，5 = 最重要），分数当场重算，不用点确定
5. 看推荐表格，往下翻到「一键生成选型 Prompt」，可下载 Prompt 或把首选加进工作台

六个评分维度是价格、开源、API、中文支持、场景匹配、维护活跃度。每个候选右边的「关键维度」会列出各项打分，能看清分是怎么来的。

两个设计取舍值得说明：

- **未知维度不参与打分**：批量收录的工具若价格 / 开源 / API 尚未核实，这些维度记为「未知」，既不计入得分也不计入权重分母，硬约束（如「必须开源」）也不会被未知值糊弄过去。
- **推断字段明示**：维护活跃度与私有部署属于推断值——出现「停止维护 / 已停服 / unmaintained」判 0 分，出现「持续更新 / 活跃」给 5 分，否则给中间值，界面上也标了这是推断，不假装客观。
- **机器打分 + 大模型复核**：生成的 Prompt 以「独立技术选型顾问」的身份要求大模型给出最终推荐及理由、指出适用边界与不适合谁、列出 3 条落地风险与验证方式；如果遗漏关键约束，先追问。两路结果放在一起互相印证。

### 我的工作台

- Streamlit 版用 `session_state` 保存收藏与标签，支持导出 / 导入 JSON、导出 Markdown；换设备靠导出文件迁移
- 静态版用 `localStorage`（键 `aitool-remix-workspace-v1`），刷新不丢，支持同样的导出 / 导入
- 静态版可点「使用 WorkBuddy 登录」：OAuth 登录后在发布域名内把本地收藏与云端 `public.favorites` 做并集合并，后续增删实时推送；表按 `owner_id` + RLS 隔离，换设备登录即同步。云接入层 `cloud.js` 从 CDN 按需加载 SDK，初始化参数来自 WorkBuddy 云服务 publicConfig；**重新发布换了域名要重新 activate 并同步 endpoint**
- 收藏 / 取消收藏都有 toast 回执，同一条目按 `key` 去重，不会重复上架；未登录时完全本机保存，不上传

### 链接健康

`scripts/check_links.py --snapshot` 每周由 GitHub Actions 跑一次（也可手动触发），生成 `link-status.json`。只把明确死链、不可达和跨站跳转到不同主机的链接记为异常；403 / 429 等反爬状态不算异常，避免误杀。两个前端读取该文件，在卡片上标记「链接异常」。

### 高星仓库精选

「开源项目探索」默认视图展示「高星仓库精选」，7 组并排 tab 切换：**官方高星基础（5）/ 社区高热实践库（7）/ 测试与自动化高星（7）/ AI Agent 与应用（8）/ AI 编程工具（7）/ 大模型与推理（5）/ 安全与渗透测试（5）**。共 44 个仓库，收录门槛是 Star 不低于 15.2k（以 `e2e-inc/e2e` 的 Star 数为基准）。

- 静态版从 `data.json` 的同名快照渲染，分组状态写进 URL，刷新后仍停在该组；搜索时自动让位给项目结果
- Streamlit 版每 60 分钟、6 线程并发去 GitHub 拉最新 Star 和最近提交时间，结果缓存到 `.cache/skill_hotspots_snapshot.json`，最长容忍 30 天陈旧数据
- 快照写入失败不影响页面渲染，只是退化成静态数据；卡片上的星标可一键收藏进「我的工作台」

### 图标

两个前端共用同一条兜底链，逐级降级：

1. 本地图标（`icons/` + `icons/name_overrides.json`，现有 1645 个图标文件、225 条名称映射）：先按名称精确匹配，再按域名 slug 匹配
2. 站点自身 favicon
3. `icon.horse`（仅 Streamlit 版）
4. DuckDuckGo favicon
5. 全失败则显示文字占位块

静态版会把本地图标和映射一起打包进 `data.js`，不依赖 Google 的 favicon 服务；所以即使收录了一个冷门站点、本地也没有备图标，页面不会出现破图。

图标文件本身也做了瘦身：少数站点给的「SVG」其实是内嵌 PNG 的壳（如 SpeedAI 曾是 149 KB 的 PNG 套 SVG），已把内嵌位图无损转成 WebP（ SpeedAI 149 KB → 24 KB），视觉逐像素比对零可见差异；`tests/test_data.py` 有守卫禁止再往 SVG 里塞 PNG base64。

Streamlit Cloud 有时不服务 `/app/static/`，此时图标 / CSS / 字体统一降级到 jsDelivr 镜像。该镜像固定到版本 tag（`app.py` 的 `CDN_VERSION`，如 `v2.0.11`）而非移动的 `@main` 分支：tag 在 jsDelivr 上是 1 年不可变缓存，分支只有 12 小时，固定后每次发布不再触发全量图片回源（实测延迟从 0.7–2.7s 降到边缘命中）。**发版约定**：新增 / 删除 `static/` 文件后，必须先打出包含该 `static/` 树的新 tag，再把 `CDN_VERSION` 更新到该 tag；`scripts/check_cdn_version.py` 在每次 PR/CI 校验 tag 的 `static/` 树与当前代码一致，不一致直接失败，防止新图标在 CDN 上 404。

## 与同类方式的区别

- **相比浏览器收藏夹**：收藏夹只有链接，这里补了用途、标签、分类和对比字段，能搜能筛能比。
- **相比 AI 导航网站**：数据开放在仓库里、结构清晰，可按自己的收录标准维护，还能本地离线跑静态版。
- **相比自己整理表格**：分类筛选、关键词搜索、横向对比和前线快报都是现成的，不用手工维护公式和视图。
- **相比逐个试工具**：`compare` 字段把价格、开源、API、中文、场景摊开对比，选之前先缩小范围。

<details>
<summary>能力对比表</summary>

| 能力 | 浏览器收藏夹 | AI 导航网站 | 自己整理表格 | aitool-remix |
| --- | :---: | :---: | :---: | :---: |
| 用途说明 + 标签 + 分类 | — | ✓ | ◐ | ✓ |
| 关键词搜索 + 分类筛选 | ◐ | ◐ | ✓ | ✓ |
| 多工具横向对比 | — | — | ◐ | ✓ |
| 数据开放可自维护 | — | — | ✓ | ✓ |
| 静态版本地离线浏览 | ◐ | — | ◐ | ✓ |
| 前线快报 + 热点聚合 | — | ◐ | — | ✓ |
| 双端同源，改一处同步 | — | — | — | ✓ |

<sub>✓ 支持　◐ 部分支持或因产品而异　— 不支持。按各类方式的常见形态归纳。</sub>

</details>

### 对照常见做法

如果你正在用下面这些方式管理 AI 工具，这张表说明 aitool-remix 和它们的关系——定位不同，各有所长：

| 方式 | 它是什么 | 上手成本 | 最适合 | 与 aitool-remix 的关系 |
| --- | --- | --- | --- | --- |
| 浏览器书签 / 收藏夹 | 随手存的链接列表 | 低 | 个人临时收藏 | 解决「忘了这条是干嘛的」：补上用途和标签 |
| awesome-* 系列列表 | GitHub 上的主题资源清单 | 低 | 按主题找开源项目 | 结构化的分类和条目字段被吸收进数据契约 |
| 在线 AI 导航站 | 第三方维护的工具目录 | 低 | 快速浏览热门工具 | 开放数据 + 静态离线 + 对比能力是这里的侧重点 |
| Notion / 飞书表格 | 自己搭的多维表 | 中 | 团队内部协作维护 | 双端同源、自动校验省去手工维护视图的功夫 |

**怎么选**：

- 只是随手存几个链接 → 收藏夹最轻
- 想按主题找开源项目 → awesome-* 列表更全
- 想快速看看有什么热门工具 → 在线导航站更省事
- 想要「能搜能筛能比、数据开放、可离线、双端同源」的索引 → 这种场景才轮到 aitool-remix

## 架构概览

**这些事情已经处理好：**

| 难题 | aitool-remix 怎么做 |
| --- | --- |
| 两个前端数据不同步 | `data.json` 唯一数据源，`data.js` 自动生成，测试断言两者一致 |
| 冷门站点图标缺失 | 五级兜底链，静态版把本地图标打包进 `data.js`，不依赖外部服务 |
| 新闻源挂掉拖垮页面 | 4.2 秒超时 + 12 线程并发 + 陈旧快照回退 + 局部刷新保筛选状态 |
| 条目字段写错写漏 | `validate_data.py` 校验契约：`id` 唯一、必填齐全、`tags` 3~6 个、`compare` 五字段齐全、分类非空 |
| 失效外链长期没人发现 | `check_links.py` 并发巡检外链存活 |
| 低版本 Streamlit 崩页面 | 1.37 无 `st.pills` 时自动降级为横向 radio |

```mermaid
flowchart TB
  subgraph Data[数据层]
    A[data.json 唯一数据源]
    B[icons/ 本地图标 + 名称映射]
  end
  subgraph Build[构建与校验]
    C[build_static_data.py]
    D[validate_data.py / check_links.py / fetch_icons.py]
  end
  subgraph Front[前端层]
    E[app.py Streamlit]
    F[index.html + app.js 静态]
  end
  subgraph Cache[运行期快照]
    G[.cache/ 新闻与热点]
  end
  A --> C --> F
  A --> E
  B --> C
  B --> E
  A --> D
  E --> G
```

<details>
<summary>使用边界</summary>

- 静态版支持浏览、筛选、搜索、资源对比、方案中心六个视图、本地快报页与 7 组高星仓库精选；只有「实时抓取」依赖 Streamlit 运行期，静态端用构建时生成的 `news.js` / `data.js` 快照。静态版可登录 WorkBuddy 账号同步收藏，未登录时不需要账号。
- 新闻源和站点链接都可能失效，发现 404 欢迎提 issue，附上条目名称即可。
- `compare` 字段是人工整理的判断，仅供参考，工具能力以官方为准。
- `.icon_targets.tsv` 和 `docs/screenshots/` 是维护工具产物，不影响运行。

</details>

## 数据在哪里

一句话：**条目数据全在仓库的 `data.json` 里，静态版完全本地，Streamlit 版的快照落在运行机器本地。**

| 你的操作 | 数据去哪 |
| --- | --- |
| 用静态版浏览、筛选、搜索、看快报 | 只读本地 `data.js`、`news.js` 和 `icons/`，不请求服务端 |
| 用 Streamlit 版浏览 | 读 `data.json`；新闻 / 热点会请求对应外部 API |
| 前线快报 / 高星仓库刷新 | 结果缓存到本机 `.cache/`，已加入 `.gitignore` |
| 静态版收藏（未登录） | 浏览器 `localStorage`（`aitool-remix-workspace-v1`），不上传 |
| 静态版收藏（WorkBuddy 登录） | 云端 `public.favorites`，`owner_id` + RLS 隔离；仅存条目标识与标签，不收集浏览行为 |
| 点卡片跳转工具 | 直接打开第三方站点，不经本站中转 |

`.cache/` 是运行期新闻 / 热点快照，不进版本库。站点没有强制账号体系；只有主动点「使用 WorkBuddy 登录」才会启用收藏云同步。收录的均为第三方站点，版权归各自所有者。

## 常见问题

<details>
<summary><b>静态版和 Streamlit 版该选哪个？</b></summary>

想零依赖、扔到 GitHub Pages / WorkBuddy 云站就跑 → 静态版（对比、方案中心六视图、本地快报页、7 组高星仓库都能用；收藏可登录云同步）；需要服务端实时抓取 12 路新闻、实时 GitHub Star → Streamlit 版（国内域名可能受限）。两者共用数据，收藏和筛选体验一致。

</details>

<details>
<summary><b>为什么改了 data.json 静态版没变化？</b></summary>

静态版读的是 `data.js`，不是 `data.json`。改完要跑一次 `python3 scripts/build_static_data.py` 重新生成，否则 `tests/test_data.py` 也会因两者不一致而失败。

</details>

<details>
<summary><b>新加的工具图标不显示怎么办？</b></summary>

先跑 `python3 scripts/fetch_icons.py` 抓本地图标，再把图标放进 `icons/`、在 `icons/name_overrides.json` 补一条名称映射。兜底链会在本地图标缺失时依次尝试 favicon，实在找不到才显示文字占位块。

</details>

<details>
<summary><b>前线快报打不开 / 一直显示旧数据？</b></summary>

各新闻源可能临时失效。页面会把失败来源列在「抓取提示」折叠面板里，并回退到最近一次成功快照（最长容忍 7 天）。源恢复后会自动重新抓取。

</details>

<details>
<summary><b>项目在持续维护吗？</b></summary>

在维护。近期提交集中在软件测试工具栏目修复、全站外链巡检、OpenClaw 板块专项 QA 等。发现死链、字段失实或想加工具，按下面「参与贡献」的方式提 Issue 或 PR 即可。

</details>

## 路线图

| 状态 | 事项 |
| --- | --- |
| ✅ 已完成 | 2018 个条目的结构化收录，2 个工具栏目（AI资源库 / 技术资源库）+ 方案中心 / 关于我们 + 前线快报 |
| ✅ 已完成 | 双端同源渲染，`data.js` 自动生成 + 一致性校验 |
| ✅ 已完成 | 双端资源对比（含导出 Markdown）、前线快报、高星仓库精选、五级图标兜底链 |
| ✅ 已完成 | 数据契约校验 + 外链巡检 + Python / JS 自动化测试 |
| ✅ 已完成 | 场景配方库、选型决策器、个人工作台（可选 WorkBuddy 云同步）、每周链接健康快照 |
| ✅ 已完成 | 平替雷达：商业工具 ↔ 开源/免费替代关系，双端同源 + 数据契约校验 |
| ✅ 已完成 | 静态版本地快报页与 Streamlit 版样式对齐（hero / banner / 摘要 / 日期分组 / 分类 pills / 分页） |
| ✅ 已完成 | 场景配方按适用角色筛选 + 验收清单勾选记录执行进度（本地持久化），双端同源 |
| ✅ 已完成 | 每日发现（按日期确定性挑选）+ 学习路径视图；决策方案命名保存 + 并列回放对比 |
| ✅ 已完成 | 开源项目探索独立 tab（307 项目 / 分类 / 搜索 / 双仓库入口 / 按仓库去重），并接入工作台收藏、每日发现候选池与全站搜索 |
| ✅ 已完成 | 高星仓库精选扩到 7 组 / 44 仓库（Star ≥ 15.2k），分组并排 tab 切换；关于我们补上作者主页与公众号 / CSDN 推广位 |
| ✅ 已完成 | 卡片定价/开源短徽标（免费增值、去重、未收录不占位）+ 全局筛选态常驻提示 + 引导式空状态；纠错入口一键反馈 |
| ✅ 已完成 | WorkBuddy 账号登录 + 收藏跨设备云同步（RLS 按 owner 隔离）；GitHub Pages 与 WorkBuddy 云双静态发布 |
| 进行中 | 根据巡检结果替换失效条目；扩充平替关系覆盖 |
| 计划中 | 更多工具收录与数据时效维护（欢迎在 Issues 提需求） |

## 社区

- **问题反馈与工具收录**：[GitHub Issues](https://github.com/LUCAS-LYX025/aitool-remix/issues)
- **代码与文档**：[Pull Requests](https://github.com/LUCAS-LYX025/aitool-remix/pulls)
- **项目主页**：[github.com/LUCAS-LYX025/aitool-remix](https://github.com/LUCAS-LYX025/aitool-remix)

## 参与贡献

欢迎提交 Issue、文档和代码。发现死链或字段失实，附上条目名称即可；想加工具，按下面的流程走一遍校验。开始前请先读 [贡献指南](CONTRIBUTING.md) 和 [行为准则](CODE_OF_CONDUCT.md)。

1. Fork 仓库，新建分支，按项目约定提交改动。
2. 按「数据维护」五步流程收录，跑一遍 `validate_data.py` 和测试，确认没有回归。
3. 发起 Pull Request，说明改了什么、怎么验证的。

完整的提交约定、校验命令和代码位置见 [CONTRIBUTING.md](CONTRIBUTING.md)。

<details>
<summary>开发者指南</summary>

| 想做什么 | 看这里 |
| --- | --- |
| 理解为什么这么设计 | [DESIGN.md](DESIGN.md)——双端同源、图标兜底、快照降级等决策的取舍记录 |
| 加一个工具条目 | 改 `data.json` 对应栏目对象，按「数据维护」流程校验 |
| 补图标 | 图标丢进 `icons/`，在 `icons/name_overrides.json` 加名称映射 |
| 重新生成静态数据 | `python3 scripts/build_static_data.py` |
| 数据契约校验 | `python3 scripts/validate_data.py` |
| 外链巡检 | `python3 scripts/check_links.py` |
| 抓本地图标 | `python3 scripts/fetch_icons.py` |
| 跑构建门禁 | 6 项 `scripts/*.py --check`（validate / build_static_data / build_header_css / build_static_icons / check_cdn_version / build_font_subset，详见 [CONTRIBUTING.md](CONTRIBUTING.md)） |
| 跑测试 | `pytest tests/ -q`、`cd tests && npm test`、`cd e2e && npx e2e run` |

</details>

### 数据维护

**加一个站点**：在 `data.json` 对应对象里追加条目（`aiTools` / `aiResources` / `techResources` / `testTools` / `learningSites` / `devResources` / `archResources` / `opsResources` / `embeddedResources` / `securityResources` / `dataAiResources` / `mobileNetworkResources`；`prompts` / `mcps` / `openClaw` / `skills` 是借进 AI资源库 的分类，仍写各自的数组）：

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

- `id` 在同栏目内唯一
- `tags` 控制 3~6 个，太多会稀释搜索权重
- `description` 写「解决什么问题」，不要写「很强大」这类空话
- 带分类的栏目（AI资源库 / 技术资源库）必须填 `category`，且要和对应 `*Categories` 列表里的值一致；`prompts` / `mcps` / `openClaw` / `skills` 的条目 `category` 写自己的原子分类，渲染时由 `tabSources` 的 `as_category` 换成组名、原子分类落到 `subcategory`
- 技术资源库走「大分类 → 子分类」两级结构：`tabSources["技术资源库"].categories` 指向 `techGroups`（测试工具 / 开发资源 / 架构设计 / 运维部署 / 学习资源），主数据源与各 `extra` 用 `as_category` 把原子分类下沉为 `subcategory`；子目录在 `categorySubs[大分类]` 里用 `match_sub` 精确匹配，侧栏展开树与就地筛选双端同源
- `aliases` 可选（1~4 个去重非空字符串）：产品更名 / 收购后的旧名检索别名（如 Clawdbot、通义千问、v0.dev），只参与搜索不渲染在卡片上
- 场景配方写在 `data.json` 的 `recipes`：`tools` 必须是全站已有的工具名（渲染时回查 URL），`steps` / `checklist` 至少 2 条，`prompt` 写可直接复制的模板

改完 Streamlit 版直接生效；静态版需要重新生成一次数据：

```bash
python3 scripts/build_static_data.py          # 重新生成 data.js
python3 scripts/build_static_data.py --check  # 只检查是否已同步（CI 用）
python3 scripts/validate_data.py              # 校验数据契约与倒计时时效
python3 scripts/check_links.py                # 外链存活巡检（收录新条目后跑一遍）
python3 scripts/fetch_icons.py                # 为缺图标的条目抓取本地图标
```

`validate_data.py` 会检查：`id` 唯一、必填字段齐全、`url` 为 http(s)、`tags` 3~6 个、`compare` 五个字段齐全、`category` 属于对应分类表、**分类不允许为空**、倒计时事件未过期、配方 `tools` 能回查到真实条目、`data.js` 与 `data.json` 条目及配方 ID 一致。收录新工具的完整流程：改 `data.json` → 跑 `fetch_icons.py` 补图标 → 跑 `check_links.py` 验链接 → `build_static_data.py` 重生成 → `validate_data.py` 收尾。

### 定期发现与更新（自动，但人工确认）

目录是活资料，光靠手工提 issue 追不上新工具。仓库用三个 GitHub Actions 定时任务保持内容新鲜，**自动任务只产出候选和快照，绝不直接改 `data.json`**：

| 任务 | 频率 | 脚本 | 产出 |
| --- | --- | --- | --- |
| 新工具发现 | 每周一 | `scripts/discover_tools.py` | GitHub / Hugging Face / Product Hunt 拉候选 → 按名称+别名、归一化 URL 双重去重 → 验活 → `docs/candidates/YYYY-MM-DD.md` + Issue |
| 外链与内容巡检 | 每周一 | `scripts/check_links.py --track-content` | 死链写 `link-status.json`；官网标题/描述变化写 `content-status.json`，供人工复核是否要更新文案 |
| 快报种子 | 每天 | `scripts/fetch_news.py` | 12 源 RSS + qa-news-hub 订阅源文章 → `news_seed.json`，作为 Streamlit 快报专页的冷启动种子；在线仍每 30 分钟实时刷新 |
| 订阅源导出 | 每天（需配置 API 地址） | `scripts/fetch_qa_news_hub.py` | 从 qa-news-hub 取最新订阅采集文章，按归一 URL 累加进精简的 `qa_news_hub_seed.json`（不覆盖旧条目），供快报种子与冷启动叠加 |

手动也能跑：

```bash
python3 scripts/discover_tools.py --source github --source producthunt --dry-run
python3 scripts/check_links.py --workers 16 --snapshot --track-content
python3 scripts/fetch_qa_news_hub.py --limit 400                       # 每日增量：累加新文章
python3 scripts/fetch_qa_news_hub.py --per-column 180 --limit 3000     # 一次性初始化：每栏目 180 条
python3 scripts/fetch_news.py --max-per-feed 8
```

`discover_tools.py` 完全用标准库；GitHub 源在 Actions 里用 `GITHUB_TOKEN` 提额，本机匿名调用会限流（脚本会记录失败来源并继续）。发现结果只是**候选清单**：描述只摘官网原文，不生成未经证实的字段；建议分类只是关键词提示，最终分类必须在对应 `*Categories` 里。你确认后仍走上面那套手工收录流程，CI 质量门禁全程守着。

**加图标**：

1. 图标丢进 `icons/`，文件名建议用域名 slug，如 `openai-com.png`
2. 在 `icons/name_overrides.json` 加映射：`{ "网站名称": "openai-com" }`

**加倒计时事件**：在 `data.json` 的 `aiUpcomingEvents` 里追加（`target_at` 必须是未来时间，过期条目会让 `validate_data.py` 报错）：

```json
{
  "title": "某发布会",
  "target_at": "2026-06-08T10:00:00-07:00",
  "tag": "S级·官宣",
  "url": "https://...",
  "window_hours": 960
}
```

`title` 和 `target_at` 必填，`target_at` 用带时区的 ISO 时间，`window_hours` 决定提前多久开始展示。

**加高星仓库分组**：在 `data.json` 的 `skillHotspots` 里按分类维护，渲染在「开源项目探索」默认视图的「高星仓库精选」，每组一个并排 tab：

```json
{
  "category": "分组名",
  "updatedAt": "2026-12-17",
  "items": [
    {
      "id": "hs46",
      "name": "仓库名",
      "star": 15200,
      "summary": "一句话说清它解决什么问题",
      "downloadUrl": "https://github.com/...",
      "downloadCmd": "git clone https://github.com/...",
      "scenarios": ["适用场景1", "适用场景2"]
    }
  ]
}
```

门槛是 Star ≥ 15.2k（`e2e-inc/e2e` 的 Star 数），`tests/test_data.py` 会守住分组数和条目数。条目只要有 GitHub 仓库地址，Streamlit 端就会定时去拉最新 Star 和最近提交时间；静态端用 `data.js` 里的快照展示。

## 目录结构

```text
aitool-remix/
├── app.py                      # Streamlit 主应用
├── data.json                   # 唯一数据源：栏目、卡片、配方、倒计时、热点、关于我们
├── link-status.json            # 每周外链巡检快照（由 Actions 更新）
├── index.html                  # 纯静态版入口
├── app.js                      # 静态版渲染逻辑
├── data.js                     # 静态版数据（由 scripts/build_static_data.py 生成）
├── styles.css                  # 静态版样式
├── icons/                      # 1645 个本地图标（png/svg/ico），另有 webp 品牌徽标
│   ├── name_overrides.json     # 名称 → 图标文件名映射（225 条）
│   └── qa_toolkit_logo.webp     # QA Toolkit 徽标（工具集栏目引流用）
├── core/                       # 纯逻辑层：与 UI 框架无关的纯函数
│   └── pure.py                 # 从 app.py 抽出的 47 个零副作用函数（文本/时间/评分等）
├── scripts/
│   ├── build_static_data.py    # data.json → data.js（含图标映射）
│   ├── build_font_subset.py    # 从 data.json 文本子集化 woff2 字体（--check 校验）
│   ├── build_header_css.py     # 外置 Streamlit 首屏 CSS 为 static/header.<hash>.css
│   ├── build_static_icons.py   # 同步图标到 static/ + 品牌 SVG 指纹校验
│   ├── check_cdn_version.py    # CDN tag 与 static/ 树一致性门禁
│   ├── validate_data.py        # 数据契约 + 倒计时时效校验
│   ├── fetch_icons.py          # 为缺图标的条目抓取本地图标（icon.horse）
│   ├── fetch_oss_covers.py     # 下载开源封面到 static/oss-covers/ 并转 WebP（限流）
│   ├── inject_oss_local_covers.py # 给 data.json 写入 localCover 字段（封面本地化）
│   ├── check_links.py          # 外链存活并发巡检（--snapshot 写前端快照）
│   ├── discover_tools.py       # 从多源拉取新工具候选（--dry-run 不写 data.json）
│   ├── fetch_news.py           # 合并订阅源 + RSS 生成快报种子 news_seed.json
│   ├── fetch_qa_news_hub.py    # 从 qa-news-hub 同步订阅源文章种子
│   ├── generate_sidebar_icons.py # 侧栏线性图标 CSS 生成
│   └── record_screenshots.py   # Playwright 重录演示截图/动图（--check 校验时效）
├── tests/
│   ├── test_data.py            # 数据契约 / 同步性（无需 Streamlit）
│   ├── test_app.py             # 纯函数 + AppTest 深链接 / 各栏目冒烟
│   ├── test_new_features.py    # 配方 / 选型评分 / 工作台 / 链接标记
│   ├── static_frontend.test.js # 静态版 DOM 行为（jsdom）
├── .github/
│   ├── workflows/
│   │   ├── ci.yml              # PR/push 门禁：数据契约 + 6 项构建校验 + pytest + jsdom + E2E
│   │   ├── deploy-pages.yml    # main 更新后把静态门面发布到 GitHub Pages（方案 B）
│   │   ├── keep-awake.yml      # 每 4 小时唤醒 Streamlit 应用（主任务，等待 iframe 渲染）
│   │   ├── keep-awake-backup.yml # 错峰 2 小时的保活冗余，防 GitHub 调度 startup_failure
│   │   ├── codeql.yml          # Python + JS/TS 代码扫描
│   │   ├── content-discovery.yml # 定时拉取新工具候选
│   │   ├── news-refresh.yml    # 定时刷新前线快报种子
│   │   ├── docker-publish.yml  # Release 触发构建并推送 GHCR 镜像
│   │   ├── link-check.yml      # 每周外链巡检并更新 link-status.json
│   └── scripts/
│       └── keep_awake.py       # 无头浏览器访问 + 点掉休眠门 + 等待渲染
├── .icon_targets.tsv           # 图标抓取目标清单
├── docs/
│   ├── SCREENSHOTS.md          # 界面与功能演示（分步教程 + 截图 + 动图）
│   ├── screenshots/            # 演示素材：demo-main / tutorial-recipe / tutorial-decision / deeplink / workspace.gif
│   └── code_of_conduct.zh-CN.md # 行为准则中文版
├── README.md                   # 项目说明（本文档）
├── DESIGN.md                   # 设计决策记录（为什么这么设计）
├── CONTRIBUTING.md             # 贡献指南与数据维护流程
├── CODE_OF_CONDUCT.md          # 行为准则（Contributor Covenant 2.1，英文）
├── SECURITY.md                 # 安全报告与部署说明
├── LICENSE                     # MIT 许可证
├── requirements.txt
└── requirements-dev.txt
```

## 部署

线上是**静态优先 + Streamlit 实时补充**：规范地址写在 `data.json.siteMeta`（`staticSiteUrl` / `newsPageUrl`），前端与 Streamlit 都从这里读，换域名只改这一处并重新生成 `data.js`。国内推荐用 WorkBuddy 云站，境外可用 GitHub Pages / Streamlit。

**GitHub Pages（静态站）**：当前仓库 Pages 设置为 **Deploy from a branch → main / root**，`main` 更新后即发布到 `https://lucas-lyx025.github.io/aitool-remix/`。仓库另保留 [deploy-pages 工作流](.github/workflows/deploy-pages.yml)（Actions 方案）；若要切换，需管理员在 Settings → Pages → Build and deployment 把 Source 改成 **GitHub Actions**。图标 / 字体均为相对路径，子路径部署不破图。也可把 `scripts/build_static_bundle.py` 产出的 `dist/` 上传到 Vercel / 对象存储（仓库内置 `_headers` / `vercel.json` / `nginx.conf.example` / `sw.js`）。缓存头、压缩与离线缓存见 [docs/DEPLOY.md](docs/DEPLOY.md)。

**WorkBuddy 云发布站（国内直连）**：当前地址 `https://aitool-remix-lucas8.app.workbuddy.host/?sharecode=YXHOXG7I6Z`（重新发布换域名时以新链接为准）。它和 Pages 跑同一份 `dist/`，额外启用 `cloud.js`：WorkBuddy OAuth 登录 + `public.favorites` 表同步收藏，RLS 按 `owner_id` 隔离。云接入参数来自 `workbuddy_cloud_service` 的 publicConfig；**换域名后必须重新 activate 并把新 endpoint / publishableKey / oauthRelayBaseUrl 同步回 `cloud.js`**。

**Streamlit 全功能版**：新建应用 → 选仓库和分支 → Main file path 填 `app.py` → 部署。带 `?tab=前线快报&standalone=1` 时进入专页模式（隐藏其它栏目、显示返回主站入口）。之后只改 `data.json` 或 `icons/` 也会自动触发重新构建；国内访问该域名可能受限，快报与高星仓库在静态站也有对应页面。

**防休眠**：Community Cloud 会在应用约 12 小时无真实浏览器访问后将其休眠，访客首次打开会看到「唤醒」提示。仓库内置两套错峰保活定时任务（[主任务](.github/workflows/keep-awake.yml) + [冗余任务](.github/workflows/keep-awake-backup.yml)），各 6 次/天、时间点交错，全天约每 2 小时一次用真实浏览器（Playwright + Chromium）访问线上应用——这样即使 GitHub Actions 定时调度在高峰期偶发 `startup_failure`（runner 未分配）或延迟，也能避免连续漏跑跨过 12 小时休眠阈值。脚本参考 qa-toolkit 的保活实现：打开应用、点掉「Yes, get this app back up!」休眠门，保持浏览器会话直到 `/~/+/` 应用 iframe 渲染出真实组件（最多 90 秒），确保 WebSocket 握手与闲置计时器重置；不再把成功绑死在 `/~/+/_stcore/health` 端点（该端点在授权/休眠态可能返回 303/400 造成误判，health 仅作辅助诊断输出）。普通 HTTP GET 只取到静态 HTML 外壳、不会打开启动 Python 容器的 WebSocket，所以必须用真实浏览器会话才算一次有效唤醒。任务只访问应用自身 URL、不上传任何数据，可在 Actions 页面手动触发；换部署地址时改两个 workflow 里的 `STREAMLIT_APP_URL` 即可。

## 测试

```bash
# 6 项构建门禁（CI 的 quality-gate 全跑）
python3 scripts/validate_data.py
python3 scripts/build_static_data.py --check
python3 scripts/build_header_css.py --check
python3 scripts/build_static_icons.py --check
python3 scripts/check_cdn_version.py
python3 scripts/build_font_subset.py --check

# 数据契约 + Streamlit 应用（纯逻辑 / AppTest）
pip install -r requirements-dev.txt
python3 -m pytest tests/ -q

# 静态版 DOM 行为（需要 Node 22+）
cd tests && npm install && npm test

# 浏览器 E2E 回归（Chromium，含静态站图片零破损校验）
cd e2e && npm ci && npx e2e doctor && npx e2e run
```

测试覆盖：`?tab=`/`?q=`/`?category=` 深链接恢复、每个工具栏目渲染、`st.pills` 缺失时的降级路径、价格推断的词边界（避免 `prompt` 被误判为付费）、危险 URL 过滤、倒计时过期校验、`data.js` 与 `data.json` 一致性，以及静态版的中文输入法组合、光标保持、分类计数、本地图标与键盘可达性。Streamlit 端的高星仓库与新闻用 `st.fragment` 局部刷新，不触发整页 reload；静态端有本地快报页、7 组高星 tab、云同步与 `?tab=` 深链的专项测试，Streamlit `standalone` 专页模式也有测试。

## 安全

站点只做第三方链接的展示，默认不收集使用者信息、不要求账号；只有静态站点「使用 WorkBuddy 登录」才会使用 WorkBuddy 身份并在 `public.favorites` 存收藏条目（RLS 按 `owner_id` 隔离），不收集浏览行为。如果发现收录的条目指向可疑站点，请通过 [Issues](https://github.com/LUCAS-LYX025/aitool-remix/issues) 反馈，不要在公开 Issue 里贴敏感信息。安全问题请按 [SECURITY.md](SECURITY.md) 通过 GitHub Security 页私下报告。

## 说明与致谢

个人维护的导航站，收录的均为第三方站点，版权归各自所有者。工具信息以官方为准，`compare` 字段是人工整理的判断，仅供参考。感谢 Streamlit 与各工具、图标项目让这个索引成为可能；列在这里不代表这些项目为本站背书。

本项目采用 [MIT License](LICENSE) 发布，可自由使用、修改与商用，只需保留版权声明。行为准则见 [CODE_OF_CONDUCT.md](CODE_OF_CONDUCT.md)，贡献指南见 [CONTRIBUTING.md](CONTRIBUTING.md)，安全策略见 [SECURITY.md](SECURITY.md)。
