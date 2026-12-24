# 部署与缓存策略

本仓库的纯静态版（`index.html` + `app.js` + `data.js` + `styles.css` + `icons/`）可以扔到任意静态托管。本文记录性能相关的部署约定（对应 Issue #111–#115）。

## 静态资源缓存（#115）

| 资源 | Cache-Control | 原因 |
| --- | --- | --- |
| `index.html` | `no-cache` | 入口文件，每次校验，保证数据/版本更新及时生效 |
| `data.js` / `app.js` / `styles.css` | `public, max-age=86400` | 内容型资源，1 天 TTL 兼顾重复访问性能与更新及时性 |
| `icons/*` | `public, max-age=86400` | 图标按文件名区分，1 天 TTL |

缓存规则已按主流平台写好：

- **Netlify / Cloudflare Pages**：根目录 [`_headers`](../_headers) 自动生效
- **Vercel**：[`vercel.json`](../vercel.json) 自动生效
- **自托管 nginx**：参考 [`nginx.conf.example`](../nginx.conf.example)

> 为什么不用 `immutable` 长缓存？`data.js` 文件名不带内容 hash，永久缓存会让用户看不到数据更新。要么像上面用 1 天 TTL，要么在构建期给资源加版本号/hash 后再上 `immutable`。当前选择前者，简单且不会陈旧。

## 文本压缩（#112 / #115）

`scripts/build_static_data.py` 在生成 `data.js` 时会同步输出：

- `data.js.gz`（gzip，约 -82%，1.6MB → 291KB）
- `data.js.br`（brotli，约 -87%，1.6MB → 220KB）

多数托管（Netlify / Cloudflare / Vercel / nginx `gzip on`）会自动开启压缩，无需手动配置；预压缩副本供不支持自动压缩的托管直接服务。验收口径：#112 定下的首屏 JS 传输 < 150KB 已随条目增长被突破（当前 br 约 220KB）；仍按 #112 的取舍不做按栏目分片，单文件预压缩即可满足，待确有必要时再分片。

## 离线缓存（#115，可选）

[`sw.js`](../sw.js) 是一个零依赖 Service Worker：

- `index.html` 用**网络优先**（离线时回退缓存），保证数据更新可达
- JS/CSS/图标用**缓存优先 + 后台刷新**，重复访问与离线可用

`index.html` 仅在 `http(s)` 下注册它，`file://` 双击打开时自动跳过。不想启用离线能力可删掉 `sw.js` 与 `index.html` 里的注册片段，不影响其他功能。

## 字体（#111）

静态版与 Streamlit 版都**不加载外部字体**，统一用系统字体栈（`-apple-system` / `PingFang SC` / `Microsoft YaHei` / `Noto Sans SC`），首屏零字体网络请求，杜绝国内网络下 Google Fonts 超时导致的 30 秒白屏。

## 图标内存（#114）

Streamlit 版图标改为**浏览器可缓存的静态 URL**（#114 起按需加载，#164 后由 base64 改为 `/app/static/` 静态路径 + jsDelivr CDN 兜底）：内存里只保留 `stem → 路径` 的轻量索引，渲染时按命中的 stem 取静态 URL，浏览器缓存后跨 rerun 零重传。早期方案把全部图标以 base64 常驻内存、每次 rerun 膨胀数 MB；改为静态 URL 后 HTML 载荷与内存都显著下降。

## 静态发布（GitHub Pages / WorkBuddy 云）

线上采用「静态优先 + Streamlit 实时补充」：静态站提供 7 个 tab（含本地快报页、高星仓库精选与收藏云同步），Streamlit 负责服务端实时抓取。静态产物统一由 `scripts/build_static_bundle.py` 生成到 `dist/`：`index.html` + `app.js` / `styles.css` / `data.js`(+`.gz`/`.br`) / `news.js` / `cloud.js` / `sw.js`，以及 `assets/`、`fonts/`、`icons/`、`static/oss-covers/`。漏掉任一目录就会导致整片缺图。

**GitHub Pages**：当前仓库设置为 **Deploy from a branch → main / root**，`main` 更新后即发布到 `https://lucas-lyx025.github.io/aitool-remix/`。仓库另保留 [`.github/workflows/deploy-pages.yml`](../.github/workflows/deploy-pages.yml)（Actions 方案）；若改用 Actions，需管理员在 Settings → Pages → Build and deployment → Source 选 **GitHub Actions**，届时 workflow 的 `build` job 暂存上述文件、`deploy` job 用 `actions/deploy-pages@v4` 发布。

**WorkBuddy 云发布站（国内直连）**：当前地址 `https://aitool-remix-lucas8.app.workbuddy.host/?sharecode=YXHOXG7I6Z`（重新发布换域名时以新链接为准）。它跑同一份 `dist/`，额外启用 `cloud.js`：WorkBuddy OAuth 登录 + `public.favorites` 表同步收藏，RLS 按 `owner_id` 隔离。换域名后必须重新 activate 云服务，把新的 endpoint / publishableKey / oauthRelayBaseUrl 同步到 `cloud.js`，否则 SDK 的 Origin 自检会让云登录不可用。

所有静态资源均为相对路径（`icons/xxx`、`fonts/xxx`、`./assets/...`），Pages 的子路径（`https://<user>.github.io/<repo>/`）部署不会破图。规范地址写在 `data.json.siteMeta`（`staticSiteUrl` / `newsPageUrl`），前端与 Streamlit 都从这里读——换域名只改这一处并重生成 `data.js`。

前端页面的 `?tab=` 深链在静态端也可用，包括 `?tab=🚀 前线快报`：快报由本地 `news.js` 快照渲染，不再跳 Streamlit。只有 `news.js` 缺失时才回退到 `newsPageUrl` 指定的 Streamlit 专页。

## 内容定时刷新（动态内容）

除代码发布外，仓库还有三条内容流水线，全部只产出「待复核材料」，不会自动改 `data.json`：

- `content-discovery.yml`：每周一跑 `discover_tools.py`，候选归档到 `docs/candidates/` 并开 Issue。GitHub 源用 Actions 自带的 `GITHUB_TOKEN` 提额。
- `link-check.yml`：每周一在外链巡检之外加 `--track-content`，把官网标题/描述变化写进 `content-status.json`。
- `news-refresh.yml`：每天先跑 `fetch_qa_news_hub.py --limit 400`（配置 `QA_NEWS_HUB_API_URL` 时）把新订阅文章按归一 URL 累加进 `qa_news_hub_seed.json`（不覆盖旧条目），再跑 `fetch_news.py` 合并 12 路 RSS 生成 `news_seed.json`，再跑 `build_static_news.py` 生成静态站要用的 `news.js`。首次初始化用 `fetch_qa_news_hub.py --per-column 180 --limit 3000` 让五个栏目各有约 180 条。
  - **提交方式（#247）**：`main` 受 ruleset 保护（GH013：必须通过 PR），不能直推。工作流改为推临时分支 → 开 PR → `gh pr merge` 自合并。前置条件：仓库 Settings → Actions → General → Workflow permissions 里开启 **Allow GitHub Actions to create and approve pull requests**（对应 `PUT /actions/permissions/workflow` 的 `can_approve_pull_request_reviews: true`），否则 `gh pr create` 会因 `GitHub Actions is not permitted to create or approve pull requests` 失败。ruleset 要求 0 个 approving review，因此 bot 可自合并。
  - 静态端「立即刷新快报」按钮只能重拉已发布的 `news.js` 快照（没有服务端抓取能力）：对比时间戳，变新则提示「已更新至 X」，未变则提示「已是最新快照」。真正的实时抓取只有 Streamlit 专页有。

这些文件都是普通文本，随 `main` 一起发布；静态门的缓存表无需为它们单独调整。人工确认候选后，仍按 `CONTRIBUTING.md` 的收录流程修改 `data.json` 并走 PR。
