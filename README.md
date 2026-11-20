# aitool-remix

> 把散落在收藏夹里的 277 个 AI / 测试工具收进一个页面：带用途说明、能按分类筛、能关键词搜、还能横向对比。

<p>
  <img alt="Python" src="https://img.shields.io/badge/Python-3.9%2B-3776AB?logo=python&logoColor=white">
  <img alt="Streamlit" src="https://img.shields.io/badge/Streamlit-1.37%2B-FF4B4B?logo=streamlit&logoColor=white">
  <img alt="entries" src="https://img.shields.io/badge/entries-277-4CAF50">
  <img alt="icons" src="https://img.shields.io/badge/local%20icons-158-blue">
</p>

![AI 工具导航主页](docs/screenshots/01_ai_tools.jpg)

---

## 为什么做这个

AI 工具更新太快，问题从来不是「找不到工具」，而是：

- 收藏夹攒了几百条链接，过两周就忘了某条是干什么的
- 同一个需求下五个候选，要一个个点开试才知道差别
- 想看 AI 圈今天发生了什么，得在十几个站点之间来回切
- 测试工具和 AI 工具散在两套收藏里，找的时候想不起放哪了

单纯列一堆链接解决不了这些。所以这个站点给每个条目都补了 **用途说明 + 标签 + 结构化对比字段**，再加一层分类筛选、关键词搜索和工具对比，让它从「书签备份」变成真正能用的索引。

## 收录了什么

| 栏目 | 条目 | 分类数 | 说明 |
| --- | --- | --- | --- |
| AI 工具 | 159 | 14 | 图像 / 视频 / 写作 / 编程 / 语音 / 数据文档 / 本地部署 / 智能体 / 效率 / 安全合规 / 开发 / 设计 |
| 软件测试工具 | 37 | 6 | 接口自动化 / 性能 / 安全 / 缺陷用例管理 / 移动端 / AI 测试 |
| Prompt | 23 | — | Prompt 工程与提示词资源 |
| OpenClaw | 17 | 4 | 官方权威 / 中文精选 / 技能开发 / 英文进阶 |
| Skill | 15 | — | 另含 2 组按 Star 排序的热点汇总 |
| MCP | 13 | — | Model Context Protocol 生态 |
| 软件测试学习网站 | 13 | — | 学习与社区站点 |
| **合计** | **277** | — | 全部带 `compare` 对比字段（覆盖率 100%） |

另外两个动态栏目：

- **前线快报**：聚合 12 个 AI 新闻源，实时头条 + 热度趋势榜 + 13 个发布会倒计时卡片
- **测试工程师常用工具集**：跳转到独立的在线工具平台

## 两个前端，一份数据

这个项目有两条渲染路径，共用同一套数据结构：

| | Streamlit 版 | 纯静态版 |
| --- | --- | --- |
| 入口 | `app.py`（3217 行） | `index.html` + `app.js` |
| 数据源 | `data.json`（全量） | `data.js`（精简快照） |
| 栏目 | 10 个 | 8 个 |
| 前线快报 | ✅ 12 源聚合 + 倒计时 | ❌ |
| 工具对比 | ✅ 最多选 3 个横向对比 | ❌ |
| Skill 热点 | ✅ 定时拉 GitHub Star | ❌ |
| 分类筛选 / 搜索 | ✅ | ✅ |
| 部署 | Streamlit Cloud | 任意静态托管 |

静态版是从 Streamlit 版抽出来的轻量壳，适合直接扔到 GitHub Pages 或对象存储。代价是 `data.js` 是 `data.json` 某一时刻的手工快照，两边需要自己保持同步——这是目前比较糙的地方，见文末「已知问题」。

## 界面

| AI 工具 | 软件测试工具 |
| --- | --- |
| ![AI 工具](docs/screenshots/01_ai_tools.jpg) | ![软件测试工具](docs/screenshots/06_test_tools.jpg) |

| Prompt | OpenClaw |
| --- | --- |
| ![Prompt](docs/screenshots/02_prompts.jpg) | ![OpenClaw](docs/screenshots/05_openclaw.jpg) |

<details>
<summary>展开看其余栏目截图</summary>

| | |
| --- | --- |
| ![Skill](docs/screenshots/03_skills.jpg) | ![MCP](docs/screenshots/04_mcp.jpg) |
| ![学习网站](docs/screenshots/07_learning_sites.jpg) | ![公告](docs/screenshots/08_announcement.jpg) |

</details>

## 快速开始

### Streamlit 版（全功能）

```bash
git clone https://github.com/LUCAS-LYX025/aitool-remix.git
cd aitool-remix

python3 -m venv .venv
source .venv/bin/activate        # Windows 用 .venv\Scripts\activate

pip install -r requirements.txt
streamlit run app.py
```

浏览器打开 `http://localhost:8501`。

### 纯静态版（无需装依赖）

```bash
cd aitool-remix
python3 -m http.server 8080
# 打开 http://localhost:8080/index.html
```

因为用的是相对路径，直接把 `index.html`、`app.js`、`data.js`、`styles.css` 和 `icons/` 拷到一个目录里也能跑，双击 `index.html` 即可。

## 功能细节

### 前线快报

12 个源按 tier 分层加权，S 级（[OI]、DeepMind、arXiv cs.AI、Hugging Face）权重最高，A 级次之，社区源（Reddit 两个板块）兜底：

- 抓取超时 4.2 秒、12 个线程并发，避免某个源挂掉拖垮整页
- 结果落盘到 `.cache/ai_news_snapshot.json`，快照 TTL 15 分钟
- 源全挂时回退到陈旧快照，最长容忍 7 天
- 页面默认每 30 分钟自动刷新一轮
- `aiUpcomingEvents` 里的 13 个事件渲染成倒计时卡片（发布会、截稿节点等）

### 工具对比（Beta）

每个条目都有一个 `compare` 字段：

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

在同一栏目里勾选最多 3 个工具，会拉出一张横向对比表。字段缺失时会退回到按 `tags` / `description` 关键词推断，所以新加条目忘写 `compare` 也不会直接崩掉，只是对比结果不够准。

### Skill 热点

`Skill` 栏目的热点卡片会定时去 GitHub 拉仓库的 Star 数和最近提交时间：

- 刷新间隔 60 分钟，6 个线程并发
- 结果缓存到 `.cache/skill_hotspots_snapshot.json`，最长容忍 30 天陈旧数据
- 快照写入失败不影响页面渲染，只是会退化成静态数据

### 图标

卡片图标的加载顺序，逐级兜底：

1. 本地图标（`icons/` + `icons/name_overrides.json`，现有 158 个图标、156 条名称映射）
2. 站点自身 favicon
3. `icon.horse`
4. DuckDuckGo favicon
5. 全失败则显示文字占位块

所以即使收录了一个冷门站点、本地也没有备图标，页面不会出现破图。

## 数据维护

### 加一个站点

在 `data.json` 对应栏目追加对象（`aiTools` / `prompts` / `skills` / `mcps` / `testTools` / `learningSites` / `openClaw`）：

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
- 带分类的栏目（AI 工具 / 测试工具 / OpenClaw）必须填 `category`，且要和对应 `*Categories` 列表里的值一致

改完 Streamlit 版直接生效；静态版还需要同步改 `data.js`。

### 加图标

1. 图标丢进 `icons/`，文件名建议用域名 slug，如 `openai-com.png`
2. 在 `icons/name_overrides.json` 加映射：

```json
{ "网站名称": "openai-com" }
```

### 加倒计时事件

在 `data.json` 的 `aiUpcomingEvents` 里追加：

```json
{
  "title": "某发布会",
  "target_at": "2026-06-08T10:00:00-07:00",
  "tag": "S级·官宣",
  "url": "https://...",
  "window_hours": 960
}
```

`title` 和 `target_at` 必填，`target_at` 用带时区的 ISO 时间。`window_hours` 决定提前多久开始展示。

### 加 Skill 热点分组

在 `data.json` 的 `skillHotspots` 里按分类维护：

```json
{
  "category": "分类名",
  "updatedAt": "2026-04-25",
  "items": [
    { "name": "...", "star": 12000, "summary": "...", "downloadUrl": "https://github.com/...", "scenarios": ["..."] }
  ]
}
```

条目里只要有 GitHub 仓库地址，页面就会定时去拉最新 Star 和最近提交时间。

## 目录结构

```text
aitool-remix/
├── app.py                      # Streamlit 主应用（3217 行）
├── data.json                   # 全量导航数据：栏目、卡片、倒计时、热点、公告
├── index.html                  # 纯静态版入口
├── app.js                      # 静态版渲染逻辑
├── data.js                     # 静态版数据（data.json 的精简快照）
├── styles.css                  # 静态版样式
├── icons/                      # 158 个本地图标
│   └── name_overrides.json     # 名称 → 图标文件名映射（156 条）
├── .icon_targets.tsv           # 图标抓取目标清单
├── .cache/                     # 新闻 / 热点快照（运行期产物）
├── docs/screenshots/           # README 用的界面截图
└── requirements.txt
```

## 部署

**Streamlit Community Cloud**：新建应用 → 选仓库和分支 → Main file path 填 `app.py` → 部署。之后只改 `data.json` 或 `icons/` 也会自动触发重新构建。

**纯静态版**：把 `index.html`、`app.js`、`data.js`、`styles.css`、`icons/` 一起上传到 GitHub Pages / Vercel / 对象存储即可，不需要任何服务端。

## 已知问题

- `data.js` 是 `data.json` 的手工快照，两者不同步（当前 153 vs 159 个 AI 工具）。理想做法是写个脚本从 `data.json` 生成 `data.js`，还没做。
- `.idea/` 和 `.cache/` 被一起提交了，前者是 IDE 配置、后者是运行期快照，都不该进版本库，后续会清掉。
- 静态版没有对比、快照和热点能力，只保证「浏览 + 筛选 + 搜索」可用。
- 新闻源和站点链接都可能失效。发现 404 欢迎提 issue，附上条目名称即可。

## 说明

个人维护的导航站，收录的均为第三方站点，版权归各自所有者。工具信息以官方为准，`compare` 字段是人工整理的判断，仅供参考。
