# E2E 回归套件（静态前端）

基于 [e2e](https://github.com/e2e-inc/e2e) 框架的浏览器回归测试，覆盖静态版（`/index.html` + `app.js`）的导航、搜索、筛选、场景配方、选型决策器、个人工作台，以及后续迭代新增的平替雷达、对比导出、每日发现、学习路径、决策回放、筛选态、价格徽标等模块，共 16 个用例文件 / 42 项测试。

本套件纳入仓库并在 CI 中作为 PR 合并门槛（issue #141）。此前它游离在仓库外、`APP_ROOT` 写死绝对路径，v1.2.0 改版后 17/17 全失效却无人发现。方案 B（静态优先门面）起，静态站是线上主门面，本套件的「静态站图片零破损」结论更是每次改动必须守住的底线。

## 环境要求

- Node.js ≥ 22.22.3 或 ≥ 24.8（CI 使用 22）
- Python 3.11（用于拉起 `http.server` 托管静态站）
- Chromium：`npx e2e-web install chromium`

## 运行

```bash
cd e2e
npm ci
npx e2e doctor          # 环境自检
npx e2e run             # 全量回归（等价于 npm test）
npx e2e run tests/smoke.e2e.ts   # 单文件
```

被测站点由 `e2e.config.ts` 中的 `app.command` 自动拉起：`python3 -m http.server 8080 --directory <repo-root>`。仓库根目录由配置文件位置相对推导，**不依赖运行目录、无绝对路径**。

## 用例清单

| 文件 | 覆盖 |
| --- | --- |
| `smoke.e2e.ts` | 冒烟：标题与静态栏目 tab（AI资源库 / 方案中心 / 关于我们） |
| `navigation.e2e.ts` | 栏目渲染、AI资源库切换、关于我们 |
| `search-filter.e2e.ts` | 名称/别名搜索、空态、清除、切栏保留词 |
| `recipes.e2e.ts` | 配方搜索、收藏持久化 |
| `decision.e2e.ts` | 排序、硬约束、收藏一致性（守护 issue #75） |
| `workspace.e2e.ts` | 收藏、移除、标签 |
| `v12-new-features.e2e.ts` | 搜索分组、测试栏目合并、三视图切换、资源计数一致性（守护 #140）、快报入口站内跳转文案 |
| `exploratory.e2e.ts` | 响应式 320/375px、键盘可达、持久化边界 |
| `floating.e2e.ts` | 悬浮主题切换 / 返回顶部按钮 |
| `alternatives.e2e.ts` | 平替雷达：搜索、分类 chip、桌面端可见性（守护 #197 的 `.alt-cats`） |
| `export.e2e.ts` | 对比表 Markdown 导出（守护 #198） |
| `recipe-progress.e2e.ts` | 配方角色筛选 + 验收清单进度（守护 #199） |
| `discover-paths.e2e.ts` | 每日发现 + 学习路径（守护 #199） |
| `decision-replay.e2e.ts` | 命名方案 + 决策回放对比（守护 #199） |
| `filter-status.e2e.ts` | 筛选态提示 banner + 一键清除（守护 #199） |
| `price-badges.e2e.ts` | 价格 / 许可只读徽标（守护 #199） |

## 选择器约定

为减少文案改名导致的批量失效，用例优先使用稳定语义定位：

- 栏目：`getByRole('tab', name)`（v1.2.0 起栏目是 tab 角色）
- 主搜索框：`getByRole('textbox', '搜索名称、描述或标签')`（placeholder 随引擎变化，不宜用）
- 搜索结果卡片：`getByRole('link', '打开 <工具名>')`
- 方案中心三视图：`getByRole('button', '<视图名>')`（侧栏按钮，部分带 `›` 后缀用 `exact:false`）
- 栏目深链：`?tab=<栏目名>`（URL 编码，静态端也支持；深链到「🚀 前线快报」会落到本地 `news.js` 快报页，不跳 Streamlit）

DOM 契约变更（角色、data 属性）时，须同步更新本套件，CI 会拦截回归。静态站是 GitHub Pages 部署的主门面（`.github/workflows/deploy-pages.yml`），该工作流只做发布、不跑测试；测试全在 `ci.yml` 的 `e2e` job。

## CI

`.github/workflows/ci.yml` 的 `e2e` job 在每次 PR 与 push 到 main 时运行全套用例，任一失败即阻断合并。
