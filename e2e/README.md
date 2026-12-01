# aitool-remix 回归测试套件（e2e）

基于 [e2e](https://github.com/e2e-inc/e2e) agentic 测试框架的静态版回归测试，覆盖导航、搜索、筛选、场景配方、选型决策器、个人工作台等核心流程。

## 环境要求

- Node.js ≥ 22.22.3 或 ≥ 24.8（套件验证于 v24.23.0）
- 首次运行需安装 Chromium：`npx e2e-web install chromium`

## 运行

```bash
cd e2e
npm ci                            # 首次 / CI 用；本地也可 npm install
npm run install:browser           # 首次需安装 Chromium
npm run doctor                    # 环境自检
npm test                          # 全套回归（17 项）
npx e2e run tests/decision.e2e.ts # 单个文件
npx e2e list                      # 列出所有用例
```

被测应用由 `e2e.config.ts` 中的 `app.command` 自动拉起（`python3 -m http.server 8080` 指向**仓库根目录**，由 `import.meta.url` 推导，不写死绝对路径），无需手动启动。若仓库目录布局特殊，可用环境变量 `AITOOL_REMIX_ROOT` 覆盖。

CI：`.github/workflows/e2e.yml` 每周二定时跑，并在 `main` 的 push / PR（涉及静态版或 `e2e/` 时）触发，可直接手动触发。

## 用例清单（17 项）

| 文件 | 覆盖 |
| --- | --- |
| `smoke.e2e.ts` | 冒烟：标题与栏目渲染 |
| `navigation.e2e.ts` | 11 栏目渲染、切换、公告侧栏 |
| `search-filter.e2e.ts` | 名称/别名搜索、空态、清除、切栏清空 |
| `recipes.e2e.ts` | 配方搜索、收藏与 localStorage 持久化 |
| `decision.e2e.ts` | 排序、硬约束生效、**收藏与推荐一致性** |
| `workspace.e2e.ts` | 收藏、移除、自定义标签 |

`decision.e2e.ts` 的「一致性」用例对应 [Issue #75](https://github.com/LUCAS-LYX025/aitool-remix/issues/75)，是本次回归发现并修复的缺陷守护用例。

## 结果

- 修复前：16 passed / 1 failed
- 修复后（PR #76 合并后）：**17 passed / 0 failed**
