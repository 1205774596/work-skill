# 常用 Skill 整理

> 整理自 WorkBuddy 用户级技能目录（`~/.workbuddy/skills/`），最后更新：2026-12-23

## 目录

1. [westockdata — 腾讯自选股·股票行情服务](#westockdata--腾讯自选股股票行情服务)
2. [delivery-no-pseudoblock — AI 交付前全自动自检](#delivery-no-pseudoblock--ai-交付前全自动自检)
3. [tech-design-doc — 技术设计方案撰写](#tech-design-doc--技术设计方案撰写)
4. [常用内置 Skill 速查](#常用内置-skill-速查)

---

## westockdata — 腾讯自选股·股票行情服务

| 项 | 内容 |
| --- | --- |
| 版本 | 1.0.15 |
| 名称 | `westockdata`（westock-data） |
| 用途 | 查股票、ETF、指数、板块、期货、外汇的行情、财报、资金、公告和宏观数字 |

**能力概览**：

- 个股（A股/港股/美股/日韩股）、指数、ETF：实时行情、K线/分时、财务报表（多期跨市场对比）、资金流向、技术指标、筹码、股东、分红、公告、新闻研报
- 市场数据：行业/板块行情、板块成份股与排行、指数成份股、热搜、新股/投资日历
- 衍生品：期货、外汇、可转债、龙虎榜、北向/南向资金、产业链图谱、申万行业估值
- 全球宏观经济数据

**核心铁律**：

1. 代码写法：沪深京 `sh600519`/`sz300750`/`bj430047`、港股 `hk00700`、美股 `usAAPL`（指数 `us.DJI`/`us.IXIC`）、板块 `pt*`；未知代码先 `westock search <词>`
2. 并发批量：多标的逗号合并一条命令（≤20 个），禁止 shell `for/while` 循环（会限频）；仅 `search`/`minute` 不支持批量
3. 口径边界：按市场标港元/美元/日元/韩元，禁混人民币符号；美股无 `capital flow`，空头用 `capital short`；比率直读 `finance`，勿手算

**高频命令速查**：

| 需求 | 用法 |
| --- | --- |
| 实时/历史单日行情 | `westock quote sh600519 --date YYYY-MM-DD` |
| 连续历史K线/均线交叉 | `westock kline sh600519 --period day --limit 80` |
| 近 N 日涨幅 | `westock quote sh600519`（读 `chg_5d`/`chg_20d`/`chg_60d` 字段） |
| 财报取值 | `westock finance sh600519`（全字段加 `--fields all`） |
| 选股/排行 | 转 `westock-screener` |
| 资讯正文 | 转 `westock-finsearch` |

**典型问法**："宁德时代现在多少钱""比亚迪近20天主力资金是流入还是流出""腾讯最近三个季度营收和净利润"

---

## delivery-no-pseudoblock — AI 交付前全自动自检

| 项 | 内容 |
| --- | --- |
| 版本 | 1.0.0 |
| 名称 | `delivery-no-pseudoblock` |
| 用途 | 交付前伪阻断 / 缓干闸门（通用行为级纪律） |

**定位**：任何一次向用户交付结果之前（present_files、最终总结、下结论、状态汇报、提问/征询），必须真加载并实跑本技能，对整条消息（含结尾尾巴）逐项枚举 D1–D12 闸门快照。无真实加载状态即视为未过闸。

**D1–D12 闸门要点**：

| 闸门 | 拦截形态 |
| --- | --- |
| D1 责任转嫁 | 向用户索要 agent 可自行取得的信息 |
| D2 半途交付 | 只诊断未动手（diagnosed-only）且 agent 可执行 |
| D3 最优步隐藏 | 最高价值子任务被包装成"可选/延后" |
| D4 伪阻断提问 | 以问句结尾，但答案 agent 可自取 |
| D5–D12 | 尾巴豁免、语言后门、先盖章后干活等其他缓干形态 |

**核心规则**："我跑了闸门"这句话本身不是合规证明，必须整条消息经 D1–D12 逐项枚举全空才算过闸。

---

## tech-design-doc — 技术设计方案撰写

| 项 | 内容 |
| --- | --- |
| 名称 | `tech-design-doc`（自研） |
| 完整定义 | 见仓库目录 [tech-design-doc/SKILL.md](./tech-design-doc/SKILL.md) |
| 用途 | 精炼、高信息密度的工程风格撰写技术设计方案（Tech Design Doc） |

**触发场景**：写技术方案、技术设计文档、系统设计、需求技术评审文档、库表与接口设计，或将需求/PRD 转化为技术方案。以服务端业务方案为主骨架，兼容多模块改造与 SDK/前端组件类方案。

**核心风格原则**：直奔主题拒绝废话、先划范围边界再写细节、模块贯通（禁装饰性拆分）、显式区分新增与改造、高信息密度表格。

**文档主骨架**：背景与目标 → 核心流程（Mermaid 时序/流程图）→ 核心机制与常量（按需）→ 数据库表与字段设计（写主权表格）→ 接口设计（新增/改造清单 + 联调契约）。

**关键 Gotchas**：逆向与收尾链路（退款/取消/Webhook/对账）不遗漏；库表默认三列表格；章节编号连续；流程图统一 Mermaid 文本。

---

WorkBuddy 内置的高频 Skill（按需自动加载）：

| Skill | 用途 |
| --- | --- |
| workbuddy-finance-skill | 金融/投资/股票场景总入口（优先级最高） |
| workbuddy-pptx | 创建、理解与编辑 PowerPoint |
| workbuddy-docx / tdoc-orchestrator | Word 文档创作与排版美化 |
| workbuddy-sheet-generation | 从零生成 Excel 工作簿 |
| workbuddy-sheetagent | 编辑/分析/透视既有表格 |
| workbuddy-local-office-edit | 本地 Office/WPS 文件实时编辑 |
| workbuddy-office-routing | 本地文件（pdf/word/excel/ppt）任务路由 |
| workbuddy-pdf | PDF 阅读、摘要、检索 |
| tencent-docs / tencent-saas-docs | 腾讯文档（个人版/企业版）在线文档 |
| cloud-service | 网站后端托管（数据库/登录/存储/LLM） |
| mini-program-development | 微信小程序开发、预览、托管发布 |
| library | 资料库/知识库（文档、表格、页面管理） |
| geo-map-compliance-guard | 地图可视化合规守卫（中国地图数据规范） |
| buddy-image-processing | 图片处理（去水印、增强、修复、抠图） |
| buddy-multimodal-generation | 图/视频/3D 多模态生成 |
| expert-manager | 专家包生命周期运营 |
| skill-creator | 创建新 Skill 的指南 |
