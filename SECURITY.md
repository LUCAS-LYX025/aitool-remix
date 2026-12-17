# 报告安全问题

## 如何报告

如果你发现 URL 过滤绕过、危险链接注入、渲染层的脚本执行、依赖漏洞或其他安全问题，请不要在公开 Issue 或 Discussion 里贴出可利用的细节。

通过 GitHub 私下报告：打开仓库的 **Security** 页，选择 **Report a vulnerability**（[打开表单](https://github.com/LUCAS-LYX025/aitool-remix/security/advisories/new)）。如果无法使用 GitHub，可以通过仓库给维护者发私信。

报告请尽量包含：受影响的版本或 commit、操作系统与浏览器、运行方式（Streamlit 版 / 静态版）、最小复现步骤、影响范围，以及脱敏后的日志。请在自己可控的隔离环境里测试，不要访问他人的机器或数据，也不要上传真实令牌、密码或完整会话。

## 报告如何处理

确认影响后，维护者会在私有分支修复并跑相关回归（数据契约、Python 测试、静态版 DOM 测试）。修复随发布一并给出影响说明和升级建议。本策略不承诺响应时限，也不承诺对旧版本长期支持。

## 部署与安全说明

这是一个**以静态展示为主的导航站，没有自建后端，也没有强制账号体系**：

- **本地运行**：所有渲染在浏览器或本机 Streamlit 进程里完成，不上传使用者数据。静态版本地打开 `index.html` 即可，不走网络。
- **外链过滤**：Python 端 `_is_safe_http_url` 只允许 `http` / `https` 且带主机名的 URL；静态版 `app.js` 用 `escapeHtml` 转义文本、校验 URL protocol，外链带 `target="_blank" rel="noopener noreferrer"`。发现绕过请按上面方式报告。
- **数据即内容**：`data.json` / `data.js` 里的条目是渲染内容。收录第三方站点前请核实目标地址，避免收录钓鱼或恶意站点；`description`、`compare`、`aliases` 等字段会进入页面，注意不要写入不可信的 HTML 片段。
- **运行期快照**：前线快报与高星仓库精选会请求外部 API，结果缓存到本机 `.cache/`（已加入 `.gitignore`），不进版本库。请把缓存目录视为不可信数据，不要放入敏感信息。
- **收藏云同步（可选）**：静态站「使用 WorkBuddy 登录」由 WorkBuddy 托管身份与 `public.favorites` 表，RLS 按 `owner_id` 隔离，只写条目标识与标签，不收集浏览行为；未登录时收藏只存在浏览器 `localStorage`。换发布域名后须重新 activate 并同步 `cloud.js` 的 endpoint，Origin 自检失败会自动禁用云入口，不会降级到不安全的跨域请求。
- **云端部署**：Streamlit Community Cloud 上的实例由平台托管，遵循 Streamlit 自身的数据政策；静态托管（GitHub Pages / WorkBuddy 云发布站 / Vercel / 对象存储）只是分发静态文件。两者都不应有任何需要保密的配置写进仓库。
- **防休眠任务**：`.github/workflows/keep-awake.yml` 每 4 小时用无头浏览器访问应用自身的公开 URL（见 `STREAMLIT_APP_URL`）以保持唤醒。脚本通过 `/~/+/_stcore/health` 端点判定状态（休眠 400、醒着 200+ok），必要时点掉休眠门并轮询到唤醒成功，失败时让 CI 报警。只访问应用自身 URL、不上传任何数据，不需要任何凭据或 Secrets。
- **第三方资源**：图标兜底链会请求站点 favicon、`icon.horse`、DuckDuckGo favicon 等外部服务；这些是展示用途，介意的读者可使用纯本地图标的静态版。

## 依赖与校验

`requirements.txt` / `requirements-dev.txt` 管理 Python 依赖，`tests/package.json` 管理静态版测试依赖。数据入口全部走 `scripts/validate_data.py` 的契约校验（URL 为 http(s)、`id` 唯一、必填字段齐全、分类与配方工具引用有效等）。仓库已启用 Dependabot alerts、Secret scanning 与 CodeQL 代码扫描（`.github/workflows/codeql.yml`），并在 Release 时自动发布 GHCR 镜像（`.github/workflows/docker-publish.yml`）。改动依赖、数据契约或渲染逻辑后，仍请手动跑一遍 `pytest`、`npm test`、`validate_data.py` 和 `check_links.py`，确认无回归再提交。
