# 门禁与 CI 实现原理

这份文档回答一个问题：**每次合代码前跑的「门禁」和「CI」，是 GitHub 自带的吗？靠什么拦住坏代码？**

一句话结论：**不是 GitHub 自带的一套现成门禁产品，而是「GitHub 提供的执行与拦截机制」＋「本仓库自己写的检查脚本」拼起来的**。GitHub 负责「什么时候跑、在哪跑、结果挂哪、能不能拦住合并」；「检查什么、什么算通过」全部由仓库自己定义。

用法见 [README.md](../README.md)，设计取舍见 [DESIGN.md](../DESIGN.md)，提交与校验流程见 [CONTRIBUTING.md](../CONTRIBUTING.md)。

---

## 1. 三层分工

| 层             | 谁提供                                       | 职责                                                  |
| ------------- | ----------------------------------------- | --------------------------------------------------- |
| **触发与运行平台**   | GitHub 自带（GitHub Actions）                 | PR / push 时分配临时 Ubuntu 虚拟机（runner），按 `steps` 顺序执行命令 |
| **结果承载与合并拦截** | GitHub 自带（Checks API + Branch protection） | 把每个 job 的绿/红显示在 PR 的 Checks 区，可设为「必过才允许合并」          |
| **具体检查逻辑**    | **本仓库自定义**                                | `.github/workflows/*.yml` + `scripts/*.py` + 测试套件   |

GitHub 给的是「骨架和判官」，「考卷」是这个仓库出的。唯一比较接近「GitHub 自带」的是 CodeQL 代码扫描——它是 GitHub 官方提供的扫描 Action，但仍需在 `.github/workflows/codeql.yml` 里接入才会运行。

---

## 2. 一次 PR 的完整链路

```text
git push 发布分支
   ↓  on: pull_request 事件触发（见 ci.yml:6-10）
GitHub 分配 runner（ubuntu-latest）
   ↓  actions/checkout@v4 拉代码 → setup-python / setup-node → 装依赖
依次执行 ci.yml 里的每条 run 命令
   ↓  每条命令的退出码 (exit code) == 0 才算通过；任一非 0 → 该 job 失败
每个 job 作为一次 Check Run，经 Checks API 回传并显示在 PR 页面
   ↓
分支保护（Require status checks to pass）决定是否硬性拦截合并
   ↓
全绿 → squash merge → 同步 main
```

整套机制的核心只有一句话：**门禁的本质是「进程退出码」**。脚本用 `sys.exit(1)` / `return 1` 表达不合格，测试框架用失败用例数决定退出码；GitHub 只判断退出码是 0 还是非 0，再渲染成绿灯 / 红灯。它不理解业务含义，只忠实执行你写的命令。

---

## 3. 本仓库的门禁清单

CI 主体在 [`.github/workflows/ci.yml`](../.github/workflows/ci.yml)，包含两个 job，另有独立的 CodeQL 与 CDN 预热工作流。

### 3.1 `quality-gate` job（`ci.yml:16-65`）

| 步骤        | 命令                                                | 检查内容                                                   |
| --------- | ------------------------------------------------- | ------------------------------------------------------ |
| 数据契约      | `python3 scripts/validate_data.py`                | `data.json` 结构、必填字段、ID 唯一、分类非空、`compare` 五字段完整、URL 合法等 |
| 数据产物同步    | `python3 scripts/build_static_data.py --check`    | `data.js`(+`.gz`/`.br`) 是否与 `data.json` / `icons/` 一致  |
| 头 CSS 同步  | `python3 scripts/build_header_css.py --check`     | 带指纹的 header CSS 是否最新                                   |
| 图标同步      | `python3 scripts/build_static_icons.py --check`   | 静态图标副本与指纹 SVG 是否最新                                     |
| CDN 版本    | `python3 scripts/check_cdn_version.py`            | `CDN_VERSION` 是否指向不可变 tag 且 `static/` 树一致              |
| 字体子集      | `python3 scripts/build_font_subset.py --check`    | 字体子集是否覆盖所有界面字符                                         |
| Python 单测 | `python3 -m pytest tests/ -q -p no:pylama`        | 229+ 个用例                                               |
| 前端单测      | `cd tests && node --test static_frontend.test.js` | jsdom 环境下 88+ 个用例（Node 22）                             |

### 3.2 `e2e` job（`ci.yml:70-99`）

安装 Chromium，用 Playwright 真浏览器跑 `npx e2e run`（42 个端到端用例），专门捕捉界面回归。它的由来见 `ci.yml` 注释（issue #141）：早期测试套件在仓库外、写死 `APP_ROOT`，v1.2.0 UI 重写时全部失效却无人察觉，于是搬进 `e2e/` 并设为合并门禁。

### 3.3 其他工作流

| 工作流                                                 | 触发                   | 作用                                        |
| --------------------------------------------------- | -------------------- | ----------------------------------------- |
| [`codeql.yml`](../.github/workflows/codeql.yml)     | push main / PR / 每周一 | GitHub 官方语义代码扫描，上传 SARIF 到 Security 页     |
| [`cdn-warm.yml`](../.github/workflows/cdn-warm.yml) | `v*` tag push / 手动   | 预热 jsDelivr CDN 缓存，避免新 tag 冷缓存 404 导致样式丢失 |

---

## 4. 四类门禁的实现原理

### 4.1 数据契约校验：`validate_data.py`

对 `data.json` 做显式断言：字段齐全、ID 不重复、分类不为空、`compare` 五字段（价格 / 开源 / API / 中文 / 场景）完整、URL 合法、派生文件未漂移等。任何一条不满足即 `return 1`。

> 其中「禁止空分类」是 issue #16 定下的约束：删掉某分类下最后一条资源时，必须一并从 `*Categories` 移除该分类，否则 CI 会红。

### 4.2 派生产物同步：「生成 → 比对」模式

`data.js`、头 CSS 指纹、静态图标、字体子集都是**派生文件**，不是手工维护的快照。以 `build_static_data.py --check` 为例：

```python
expected = render(build_payload())          # 从 data.json / icons/ 现算期望产物
if args.check:
    actual = DATA_JS.read_text(...)         # 读仓库里已提交的产物
    if actual != expected:
        print("STALE: data.js does not match data.json / icons/.")
        return 1
```

其余三个 `build_*.py --check` 同理。这套设计强制「改了源就必须重新生成并提交产物」，杜绝「改了 `data.json` 却忘了重生成 `data.js`」这类静默漂移——这也是 `DESIGN.md` 第 1 条决策的落地手段。

### 4.3 CDN 版本不可变门禁：`check_cdn_version.py`

本仓库特有的硬门禁，源于线上样式的降级机制：Streamlit Cloud 偶尔拒绝服务 `/app/static/`，此时页面回退到 jsDelivr 的 `@CDN_VERSION/static/`。jsDelivr 对不可变 tag 缓存 1 年、对分支只缓存 12 小时，所以 `CDN_VERSION` 必须钉死在三段式 tag 上，且该 tag 的 `static/` 树必须与当前检出完全一致，否则新增图标会 404、退化成文字首字母。

实现完全离线、只依赖 git：`git rev-parse <tag>^{tree}:static` 与 `HEAD:static` 比对 **Git 树哈希**。Git 是内容寻址的，树哈希相同即意味着 `static/` 下所有文件字节级一致。此外还检查 `app.py` 里没有残留 `@main/static/` 硬编码。

```text
1. CDN_VERSION 是 v?\d+\.\d+\.\d+ 形式的不可变 tag（不能是 main）
2. 该 tag 存在（本地没有就 git fetch 该 tag）
3. <tag>^{tree}:static == HEAD:static   ← 树哈希逐字节比对
4. app.py 中无 @main/static/ 硬编码
```

> 这正是前面几次发版「改个空分类也得发新版」「PR 前先推 tag」的根因：只要 `static/` 有任何变化，就必须先有新 tag 且 `CDN_VERSION` 指向它。

### 4.4 测试套件：pytest / jsdom / E2E

三层递进，覆盖不同层面：

- **pytest**：Python 侧数据契约、构建脚本、图标映射、统计口径等逻辑；
- **node --test（jsdom）**：静态前端在 DOM 模拟环境下的渲染与交互逻辑；
- **E2E（Playwright + Chromium）**：真实浏览器里的端到端流程，兜住前两层测不到的界面回归。

### 4.5 分支保护：GitHub 侧的拦截开关

工作流跑出红绿灯只是「报告」，真正阻止合并靠的是 Settings → Branches → **Branch protection rules** 里的 *Require status checks to pass before merging*，把 `quality-gate`、`e2e`、`CodeQL` 勾为必过。未勾时即使红灯也能手动合并（仅作提示）；勾上后 GitHub 会在 Merge 按钮上强制拦截。本仓库的既定流程始终以「CI 全绿」为合并硬前提。

---

## 5. 本地预检 vs CI 权威裁决

|     | 本地门禁        | GitHub CI                        |
| --- | ----------- | -------------------------------- |
| 命令  | 与 CI 同一套脚本  | `ci.yml` 定义的命令                   |
| 目的  | 快速自查，几分钟内反馈 | 最终权威裁决，干净环境复现                    |
| 额外项 | 无           | CodeQL、tag 触发的 `cdn-warm`、分支保护拦截 |

合并前先在本地跑一遍：

```bash
python3 scripts/validate_data.py
python3 scripts/build_static_data.py --check
python3 scripts/build_header_css.py --check
python3 scripts/build_static_icons.py --check
python3 scripts/build_font_subset.py --check
python3 scripts/check_cdn_version.py
pytest -q -p no:pylama
/root/.nvm/versions/node/v22.22.3/bin/node --test tests/static_frontend.test.js
cd e2e && npx e2e run
```

这样能避免推上去等 CI 跑十几分钟才看到红灯。

---

## 6. 常见红灯速查

| 现象                                                       | 根因                                               | 处理                                                                      |
| -------------------------------------------------------- | ------------------------------------------------ | ----------------------------------------------------------------------- |
| `STALE: data.js does not match ...`                      | 改了 `data.json` / `icons/` 未重生成                   | 跑 `python3 scripts/build_static_data.py` 并提交                            |
| `FAIL: CDN_VERSION ... static/ tree differs from HEAD`   | `static/` 变了但 tag 未更新                            | 发新 tag、升级 `app.py` 的 `CDN_VERSION` 后重跑                                  |
| `FAIL: CDN_VERSION tag ... does not exist`               | 引用了尚未推送的 tag                                     | 先推送对应 tag（CI 阶段可先推 tag 供门禁校验）                                           |
| `validate_data` 报空分类                                     | 删光了某分类下最后一条                                      | 同步从 `*Categories` 移除该空分类                                                |
| 侧栏图标测试失败                                                 | 分类数变化导致图标索引偏移                                    | 跑 `python3 scripts/generate_sidebar_icons.py` 与 `build_static_icons.py` |
| Actions 全部 `startup_failure` / 保活断档                      | GitHub 账户邮箱未验证                                   | 在 GitHub Settings → Emails 完成主邮箱验证                                      |
| `cdn-warm` 报 `Cannot fetch both <sha> and refs/tags/...` | tag push 下 `checkout@v4` 与 `fetch-tags: true` 冲突 | 移除 `fetch-tags: true`（`check_cdn_version.py` 会自行 fetch）                 |

---

## 7. 与发版流程的关系

门禁决定了本仓库的标准发版顺序，任何一步红灯都走不下去：

```text
同步 main → 切发布分支 → 改数据/代码 → 本地全部门禁绿灯
   → 推送分支（必要时先推 tag 供 check_cdn_version 校验）
   → 开 PR → 等 CI（quality-gate / e2e / CodeQL）+ CDN 预热全绿
   → squash merge → 同步 main → tag 对齐 main、创建 Release → 清理分支
```

其中 tag 与 `CDN_VERSION` 的耦合是最容易卡住的一环：静态资源一变，就必须发新版本，让不可变 tag 的 `static/` 树与 main 对齐。理解 `check_cdn_version.py` 的树哈希比对，就理解了这条看似繁琐的流程为什么必要。
