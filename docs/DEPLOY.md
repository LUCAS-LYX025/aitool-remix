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

- `data.js.gz`（gzip，-87%，559KB → 77KB）
- `data.js.br`（brotli，-89%，→ 59KB）

多数托管（Netlify / Cloudflare / Vercel / nginx `gzip on`）会自动开启压缩，无需手动配置；预压缩副本供不支持自动压缩的托管直接服务。验收口径：首屏 JS 传输 < 150KB。

## 离线缓存（#115，可选）

[`sw.js`](../sw.js) 是一个零依赖 Service Worker：

- `index.html` 用**网络优先**（离线时回退缓存），保证数据更新可达
- JS/CSS/图标用**缓存优先 + 后台刷新**，重复访问与离线可用

`index.html` 仅在 `http(s)` 下注册它，`file://` 双击打开时自动跳过。不想启用离线能力可删掉 `sw.js` 与 `index.html` 里的注册片段，不影响其他功能。

## 字体（#111）

静态版与 Streamlit 版都**不加载外部字体**，统一用系统字体栈（`-apple-system` / `PingFang SC` / `Microsoft YaHei` / `Noto Sans SC`），首屏零字体网络请求，杜绝国内网络下 Google Fonts 超时导致的 30 秒白屏。

## 图标内存（#114）

Streamlit 版图标改为**按需 base64**：内存里只保留 `stem → 文件路径` 的轻量索引（约 377KB），仅对当前渲染命中的图标转成 data URI 并按 stem 缓存。旧方案把全部 878 个图标（约 28MB base64）常驻内存；新方案渲染一页（60 张）约 1MB，内存不再随图标总数线性膨胀。
