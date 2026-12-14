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

- `data.js.gz`（gzip，约 -84%，1MB → 163KB）
- `data.js.br`（brotli，约 -88%，→ 124KB）

多数托管（Netlify / Cloudflare / Vercel / nginx `gzip on`）会自动开启压缩，无需手动配置；预压缩副本供不支持自动压缩的托管直接服务。验收口径：首屏 JS 传输 < 150KB。

## 离线缓存（#115，可选）

[`sw.js`](../sw.js) 是一个零依赖 Service Worker：

- `index.html` 用**网络优先**（离线时回退缓存），保证数据更新可达
- JS/CSS/图标用**缓存优先 + 后台刷新**，重复访问与离线可用

`index.html` 仅在 `http(s)` 下注册它，`file://` 双击打开时自动跳过。不想启用离线能力可删掉 `sw.js` 与 `index.html` 里的注册片段，不影响其他功能。

## 字体（#111）

静态版与 Streamlit 版都**不加载外部字体**，统一用系统字体栈（`-apple-system` / `PingFang SC` / `Microsoft YaHei` / `Noto Sans SC`），首屏零字体网络请求，杜绝国内网络下 Google Fonts 超时导致的 30 秒白屏。

## 图标内存（#114）

Streamlit 版图标改为**浏览器可缓存的静态 URL**（#114 起按需加载，#164 后由 base64 改为 `/app/static/` 静态路径 + jsDelivr CDN 兜底）：内存里只保留 `stem → 路径` 的轻量索引，渲染时按命中的 stem 取静态 URL，浏览器缓存后跨 rerun 零重传。早期方案把全部图标以 base64 常驻内存、每次 rerun 膨胀数 MB；改为静态 URL 后 HTML 载荷与内存都显著下降。

## GitHub Pages（方案 B / 静态优先门面）

线上采用「静态优先」双入口：静态站是主门面（AI资源库 / 技术资源库 / 方案中心），Streamlit 只保留实时快报专页。静态站由 [`.github/workflows/deploy-pages.yml`](../.github/workflows/deploy-pages.yml) 在每次 `main` 更新后自动发布到 GitHub Pages：

- `build` job 只暂存门面所需文件：`index.html` + `app.js`/`styles.css`/`data.js`(+`.gz`/`.br`)/`sw.js`，以及 `assets/`、`fonts/`、`icons/`、`static/`。
- `deploy` job 用官方 `actions/deploy-pages@v4` 发布到 `github-pages` 环境。

**首次启用（需仓库管理员操作一次）**：仓库 Settings → Pages → Build and deployment → Source 选 **GitHub Actions**。之后每次推送 `main` 自动部署，无需手动。

所有静态资源均为相对路径（`icons/xxx`、`fonts/xxx`、`./assets/...`），Pages 的子路径（`https://<user>.github.io/<repo>/`）部署不会破图。线上地址写在 `data.json.siteMeta`（`staticSiteUrl` / `newsPageUrl`），前端与 Streamlit 都从这里读——换域名只改这一处并重生成 `data.js`。

前端页面的 `?tab=` 深链在静态端也可用；深链到「前线快报」会跳转到 Streamlit 专页（`?tab=快报&standalone=1`）。

## 内容定时刷新（动态内容）

除代码发布外，仓库还有三条内容流水线，全部只产出「待复核材料」，不会自动改 `data.json`：

- `content-discovery.yml`：每周一跑 `discover_tools.py`，候选归档到 `docs/candidates/` 并开 Issue。GitHub 源用 Actions 自带的 `GITHUB_TOKEN` 提额。
- `link-check.yml`：每周一在外链巡检之外加 `--track-content`，把官网标题/描述变化写进 `content-status.json`。
- `news-refresh.yml`：每天先跑 `fetch_qa_news_hub.py --limit 400`（配置 `QA_NEWS_HUB_API_URL` 时）把新订阅文章按归一 URL 累加进 `qa_news_hub_seed.json`（不覆盖旧条目），再跑 `fetch_news.py` 合并 12 路 RSS 生成 `news_seed.json`，供 Streamlit 快报专页冷启动；在线专页仍实时抓取。首次初始化用 `fetch_qa_news_hub.py --per-column 180 --limit 3000` 让五个栏目各有约 180 条。

这些文件都是普通文本，随 `main` 一起发布；静态门的缓存表无需为它们单独调整。人工确认候选后，仍按 `CONTRIBUTING.md` 的收录流程修改 `data.json` 并走 PR。
