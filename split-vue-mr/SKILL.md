---
name: split-vue-mr
description: 把大型 Vue/TypeScript 前端改动拆成多个可独立编译、可测、可评审的 MR，每个 MR 的代码新增行严格小于 300。适用于前端仓库中 MR 超限需要重新划界、功能整体替换无法按文件切分、或需要基于 main 分批产出提交的场景。Triggers - "拆分 MR"、"MR 超过 300 行"、"分批提交"、"重新划 MR 边界"、"split frontend MR"、"split vue MR".
---

# Split Vue MR

将一次性的大改动拆成若干个「单独提交就能编译、能跑测试、能评审」的 MR。拆分不是按文件数砍，而是按**依赖闭包**和**可运行性**切。

## 一、硬性口径（先对齐，否则白干）

| 项目 | 规则 |
|---|---|
| 计入行数 | `.ts` `.tsx` `.js` `.jsx` `.mjs` `.cjs` `.vue`，**包含** `*.test.ts` / `*.spec.ts` |
| 不计入 | `.json` `.md` `.scss` `.css` `.svg` 等资产与配置 |
| 阈值 | 单 MR **新增行 < 300**（严格小于，300 不合格） |
| 删除行 | 不计入阈值，但必须在汇报中单独列出（影响评审量） |
| 验证 | 每批必须真跑：`vue-tsc --noEmit` + `eslint src` + `prettier --check`（本批文件）+ `vitest run`（全量）+ `vite build`（改到样式时） |
| 分支 | 每个 MR 必须落在**独立分支**，禁止把多个批次堆在同一分支上 |
| 工作区 | **不使用 worktree**；直接在主工作区逐批切分支、暂存、提交 |
| ChangeLog | 本流程**不修改 ChangeLog**；已有 ChangeLog 改动必须还原或从所有批次中排除 |

口径不确定时先问一句，不要用「删 i18n JSON」这类不影响计入行数的动作去凑数。

### 测试文件纪律（硬规则）

- 已有测试**没红就不要动**。只有它因为本批改动失败时才改，且改动范围只限于修复失败断言。
- **不主动新增测试文件**。唯一例外：本批修改的是共用工具（`core/`、`shared/`、公共 composable、领域 API 契约层），其行为变化会波及多个调用方，才考虑补测试。
- 改测试是为了「让既有断言重新成立」，不是为了「证明自己改对了」。测试行数直接占用 300 行预算，新增测试往往是压垮批次的原因。
- 若测试红但改起来会顶爆行数，正确做法是调整拆分边界（见 3.2 先加后删），而不是改测试。

## 二、先算「最小可编译闭包」

拆之前必须回答：**这批文件里，哪些必须同时改，否则类型检查/测试就红？**

典型前端闭包：

```
models.ts ─┬─> api/dto.ts ─> api/mapper.ts ─┬─> api/apiContract.ts ─> api/userApi.ts ─> service/*.ts ─> integrations.ts ─> public.ts ─> routes.ts ─> views/*.vue
           └─────────────────────────────────┘
```

规律：

- 领域模型/契约被删改 → 所有引用它的 service、测试、页面必须同批。
- 用 `public.ts` 做对外出口的仓库，`integrations.ts` 与 `public.ts` 必须同批（否则导出断裂）。
- `routes.ts` 引用 `views/*.vue`，所以**路由必须和视图同批**，不能提前挂不存在的页面。
- i18n 注册（`src/i18n/register.ts` 里的 `import '@/domains/x/i18n'`）不引入就无法翻译，`translationKeys` 类测试会红，属于隐性同批项。

把闭包算出来以后，通常会发现它本身就超过 300 行。此时不要硬拆文件，改用下面四种手段。

## 三、四种合法达标手段（按优先级）

### 1. 样式外链（最有效、零副作用）

Vue SFC 的 `<style>` 块计入 `.vue` 行数，把样式搬到 `.scss` 后不计入。

```vue
<style lang="scss" scoped src="../styles/profile-editor.scss"></style>
```

- 需要仓库已在 `vite.config.ts` 注入全局变量/mixin（如 `additionalData: '@use "@/styles/responsive.scss" as *;'`），否则外链文件里 `@include` 会报错。
- 组件间共享外观抽到 `profile-shared.scss` 这类文件用 `@mixin` 复用，避免重复。
- **文件名必须是 kebab-case**：多数前端仓库有 `Rule-vue-001` 之类的命名检查，`_partial.scss` 的下划线前缀会被直接判违规。SCSS 的 partial 语义不依赖下划线，`@use './profile-shared'` 照样能解析到 `profile-shared.scss`，因此不要为了「partial」而加下划线。
- 拆分后必须 `vite build` 并确认产物 CSS 里仍有原类名，防止样式静默丢失。

### 2. 先加后删（整体替换场景的主力手段）

当旧实现要被新实现**替换**（不是叠加），一次性切换会让闭包爆炸。拆成两步：

- **A 批（只加）**：追加新模型、新 DTO/schema、新 mapper、新接口常量、新适配器契约。
  旧实现原样保留，旧功能继续跑，全绿。
- **B 批（切换）**：替换 `userApi`/`service`/`integrations`/`public`，删除旧契约。

注意两个陷阱：

- 删除旧契约会连带旧测试（`mapper.test.ts` 之类），测试行数可能把 B 批顶爆。**宁可让旧契约在 A 批之后短暂成为死代码**，把删除推迟到专门的清理批次。
- 中间态产生的死代码/未消费导出必须在后续批次登记，否则会烂在主干。

### 3. 按依赖层次切片

固定顺序（自底向上）：

1. 领域模型与类型
2. wire contract（DTO + schema）与 mapper
3. 适配器契约 + mock 实现
4. 真实传输实现 + service
5. 用例出口（integrations / public）
6. 组件（可先提纯展示组件）
7. 页面容器 + 路由
8. 应用壳接线（导航、菜单、常量、全局 i18n 注册）
9. 旧契约清理

先提「纯 props/emit 的子组件」很安全——它不依赖 composable，能单独编译，只是暂时没有路由引用。

### 4. 拆组件

单文件过大时按视图态拆：展示态 / 编辑态 / 容器。容器只做状态编排与请求调用，子组件接收 props、emit 事件。

> 不要用「删注释」「压成一行」来凑行数。

## 四、执行流程（单工作区 + 独立分支，不使用 worktree）

用户明确要求：**每个 MR 一个分支、不使用 worktree、不修改 ChangeLog**。因此所有批次都在当前主工作区完成，靠「切分支 + 只暂存本批文件」隔离。

### 0. 确认基线

```powershell
git fetch origin --quiet
git rev-parse --short origin/main
git rev-list --count origin/main..HEAD
git status --short
```

默认基于 `origin/main`。开拆前先确认 `ChangeLog.md` 无改动；若有，先还原（`git restore --source=HEAD -- ChangeLog.md`）或从所有批次中排除。

### 1. 切出本批分支（每个 MR 一个分支）

```powershell
git reset                         # 只清暂存区，不动工作区改动
git checkout -b <type>-<name> origin/main
git branch --unset-upstream        # 必须执行，见下方说明
```

`git branch --unset-upstream` 不能省：以 `origin/main` 为起点创建的分支会被自动设置上游为 `origin/main`，此时直接 `git push` 会把特性分支推到 `main`。

分支名：`feat-` / `fix-` 前缀 + 语义（`feat-user-register-view`、`fix-test-windows-compat`），禁止 `feat-temp`、`fix-bug`。

只有当前序 MR **尚未合入 `main`** 时，才改为基于上一批分支切出：

```powershell
git checkout -b <next-branch> <prev-branch>
git merge origin/main -m "Merge branch 'main' into <next-branch>"
node count-mr-lines.mjs origin/main   # 应为本批的净增量
```

方向不要搞反：是 **`git merge origin/main` 到特性分支**，而不是把特性分支合进 `main`。`main` 通常受保护，推送会被 `pre-receive hook declined` 拒绝。

切分支时，未提交的改动会随工作区带到新分支；只要目标分支与当前内容无冲突即可。每批开始都要先 `git reset` 清掉上一批残留的暂存状态。

### 2. 应用文件

不需要 worktree / junction / `Copy-Item`。当前工作区已经包含全部目标内容，按本批文件清单暂存即可：

```powershell
git add <本批文件...>
git status --short               # 确认暂存区只有本批文件，且不含 ChangeLog.md
```

若要构造中间态，用 `git checkout <commit> -- <path>` 或 `git restore --source=<commit> -- <path>`，不要手写合并版引入重复 import。

### 3. 核算

```powershell
node <skill>/scripts/count-mr-lines.mjs origin/main    # 已提交后
node <skill>/scripts/count-mr-lines.mjs --staged       # 提交前
```

超限就回到第三节换手段，不要带着超限提交。

### 4. 验证五件套

```powershell
npx vue-tsc --noEmit -p tsconfig.app.json
npx eslint src
npx prettier --check src           # Rule-vue-010 要求；可先只查本批改动文件缩小噪音
npx vitest run --reporter=dot
npx vite build --mode production   # 涉及样式外链/新路由时必跑
```

测试数量应与基线一致（除非本批新增了测试用例）；类型错误若来自**未同批的旧测试**，说明闭包没算对。

**Prettier 必须单独跑**：仓库配置了 `eslint-config-prettier`，格式问题在 eslint 中不会报出（本次教训：eslint 全绿但 CI 的 Rule-vue-010 仍挂）。注意主工作区的 CRLF 行尾副本可能造成 `--check` 假阳性，以暂存内容为准复核。

### 5. ChangeLog（本流程禁止修改）

拆分过程不写入、不修改 `ChangeLog.md`。开拆前若工作区已有 ChangeLog 改动，先还原（`git restore --source=HEAD -- ChangeLog.md`）或确保它不进入任何批次；提交前用 `git diff --cached --name-only | Select-String ChangeLog` 复核。若确需文档修正，另行单独处理，不属于本流程。

### 6. 提交

提交信息沿用仓库风格（如 `[feat] ...` / `[refactor] ...` / `[fix] ...` / `[docs] ...`），正文用列表写清每一点。

**默认不 push、不 force、不改写历史**；需要 `--amend`、`rebase`、`push --force-with-lease` 时先取得明确授权。

### 7. 推送前自检（必跑，最容易漏）

提交完直接 push 是错的 —— 前序 MR 一旦合入 `main`，分支就落后了，MR 的 diff 会带上不属于本批的内容。每次 push 前执行：

```powershell
git fetch origin --quiet
git rev-list --count HEAD..origin/main    # 输出 0 才可推送
```

不为 0 就先 `git merge origin/main`，再复跑 `count-mr-lines.mjs origin/main` 确认净增量，最后 push。

> 判断依据用 `origin/main`，不要用本地 `main`：本地 `main` 可能未随远端更新。

## 五、常见坑

1. **在已包含本批内容的 main 上重复提交** → `git` 无 diff，白做。提交前先 `git diff --stat main..HEAD` 复核。
2. **漏算 `numstat` 里的新文件** → 预估 262、实际 414。核算必须用 `git diff --numstat`，不要用编辑器行号估算。
3. **行数口径用 `Measure-Object -Line`** → 比真实值少 1~30 行，导致「以为达标实际超限」。统一用 `git diff --numstat`。
4. **测试文件不同批** → 编译红。要么同批，要么用「先加后删」让旧测试继续成立。
5. **路由提前挂未提交的视图** → build 失败。路由永远跟着视图走。
6. **切分支时把上一批的暂存状态带过去** → 每批开始先 `git reset` 清暂存区，只 `git add` 本批文件；本流程不使用 worktree。
7. **中间态死代码** → 必须在后续批次计划里写明清理范围，否则遗留。
8. **为凑行数删 i18n JSON** → JSON 本就不计入，纯负收益。
9. **SCSS partial 用 `_` 前缀** → 触发 `Rule-vue-001`「样式文件必须 kebab-case」。落地前先看 `DevGuide.md` / CI 脚本里的命名规则，`_profile-shared.scss` 应写成 `profile-shared.scss`。
10. **顺手改/加测试文件** → 没报错的测试不要碰，也不要新增测试，除非改的是共用工具。测试计入行数，会挤掉业务代码的预算。
11. **直接 `git push origin main`** → 多数仓库 `main` 受保护，会被 `pre-receive hook declined` 拒绝。正确做法是推送特性分支，由 MR 合并；不要为此改动本地 main 或强行绕过。
12. **重命名/移动 scss 后 dev server 报 ENOENT** → 拆分过程中常出现「先建 `_x.scss`，下一批再改名」的中间态。本地 dev server 的模块图仍指向旧路径，报 `Error: ENOENT .../_x.scss`。此时 `vite build` 与 `npx sass` 都能通过，说明代码没问题，清 `node_modules/.vite` 后重启（必要时 `dev --force`）即可。
13. **eslint 全绿但 CI 的 Rule-vue-010 挂** → 仓库配置了 `eslint-config-prettier`，Prettier 格式问题不会出现在 eslint 结果里，验证必须单独跑 `npx prettier --check`（对应 Makefile 的 `make check` 第一项）。真实案例：MR 推送后 CI 报 2 个格式问题，本地四件套全绿。
14. **顺手把 ChangeLog 写进批次** → 本流程禁止修改 ChangeLog；提交前必须确认暂存区不含 `ChangeLog.md`，已有改动先还原再开拆。
15. **多个批次共用一个分支** → 每个 MR 必须独立分支；切下一批前先回退到正确基线再 `git checkout -b`。

## 六、汇报模板

```
## 产出
- 分支：<branch>（基于 origin/main = <sha>）
- 提交：<sha> <subject>
- 规模：N 个文件，ts/vue/js 新增 X / 删除 Y

| 文件 | 新增 | 删除 |
|---|---|---|
| ... | ... | ... |

## 取舍说明
（为什么这样切、留了什么死代码给下一批、为什么某文件没进本批）

## ChangeLog
未修改（按要求排除）。

## 验证
- vue-tsc / eslint / prettier --check / vitest（N 文件 M 用例）/ vite build

未 push。

## 下一步预估
MR(n+1)：... 约 X 行
```

## 七、决策树

```
改动总量 < 300 ？
├─ 是 → 单 MR 提交
└─ 否 → 找最小可编译闭包
     ├─ 闭包 < 300 → 按闭包提交
     ├─ 闭包 ≥ 300 且属「整体替换」→ 先加后删（A 只加 / B 切换）
     ├─ 闭包 ≥ 300 且属「新增功能」→ 按依赖层次切片
     └─ 单文件 > 300 → 外链样式 → 拆组件 → 仍超则按视图态拆
```
