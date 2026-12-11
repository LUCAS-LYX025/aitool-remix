# E2E 回归套件（静态前端）

基于 [e2e](https://github.com/e2e-inc/e2e) 框架的浏览器回归测试，覆盖静态版（`/index.html` + `app.js`）的导航、搜索、场景配方、选型决策器、个人工作台与 v1.2.0 新特性。

本套件纳入仓库并在 CI 中作为 PR 合并门槛（issue #141）。此前它游离在仓库外、`APP_ROOT` 写死绝对路径，v1.2.0 改版后 17/17 全失效却无人发现。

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
| `smoke.e2e.ts` | 冒烟：标题与 8 个栏目 tab |
| `navigation.e2e.ts` | 栏目渲染、AI资源库切换、关于我们 |
| `search-filter.e2e.ts` | 名称/别名搜索、空态、清除、切栏保留词 |
| `recipes.e2e.ts` | 配方搜索、收藏持久化 |
| `decision.e2e.ts` | 排序、硬约束、收藏一致性（守护 issue #75） |
| `workspace.e2e.ts` | 收藏、移除、标签 |
| `v12-new-features.e2e.ts` | 搜索分组、测试栏目合并、三视图切换、资源计数一致性（守护 #140） |
| `exploratory.e2e.ts` | 响应式 320/375px、键盘可达、持久化边界 |

## 选择器约定

为减少文案改名导致的批量失效，用例优先使用稳定语义定位：

- 栏目：`getByRole('tab', name)`（v1.2.0 起栏目是 tab 角色）
- 主搜索框：`getByRole('textbox', '搜索名称、描述或标签')`（placeholder 随引擎变化，不宜用）
- 搜索结果卡片：`getByRole('link', '打开 <工具名>')`
- 方案中心三视图：`getByRole('button', '<视图名>')`（侧栏按钮，部分带 `›` 后缀用 `exact:false`）

DOM 契约变更（角色、data 属性）时，须同步更新本套件，CI 会拦截回归。

## CI

`.github/workflows/ci.yml` 的 `e2e` job 在每次 PR 与 push 到 main 时运行全套用例，任一失败即阻断合并。
