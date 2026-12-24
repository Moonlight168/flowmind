# FlowMind AI 服务

基于 FastAPI + LangGraph 的智能流程设计服务，支持 AI 自动生成 Flowable 流程分类、流程和表单。


## 核心功能

| 功能                  | 说明                               |
| --------------------- | ---------------------------------- |
| **AI 设计分类** | 自然语言描述自动生成流程分类       |
| **AI 基本信息** | 自动生成流程名称、分类与业务描述   |
| **AI 设计流程** | 自动生成 BPMN 2.0 流程结构         |
| **AI 设计表单** | 自动生成 v-form-designer 表单 JSON |
| **多轮对话**    | LangGraph 工作流持续优化设计       |
| **SSE 流式**    | 设计接口以 SSE 推送节点级进度，done 事件带最终结果 |
| **逐 token 输出** | 对话 `/chat/stream` 逐 token 流式返回并保留 LangGraph 状态 |
| **多模型支持**  | OpenAI 兼容接口 + 运行时降级      |
| **黄金集评估**  | 全量/单条执行并上报 Langfuse     |
| **提示词灰度**  | Markdown 版本管理、同会话稳定分流与快速回滚 |

## 系统架构

```
┌─────────────────────────────────────────────────────────────────┐
│                        前端层 (flowmind-ui)                      │
│                    Vue 3 + Element Plus                          │
└─────────────────────────────────────────────────────────────────┘
                              │
                              ▼ HTTP
┌─────────────────────────────────────────────────────────────────┐
│                     API 层 (FastAPI)                             │
│              /design/*, /chat 等端点                            │
└─────────────────────────────────────────────────────────────────┘
                              │
                              ▼
┌─────────────────────────────────────────────────────────────────┐
│                    LangGraph 工作流层 (graph/)                    │
│  design → review → format                                       │
└─────────────────────────────────────────────────────────────────┘
                              │
                              ▼
┌─────────────────────────────────────────────────────────────────┐
│                 设计领域与模型运行时                             │
│  design/: 生成、意图、压缩、校验、BPMN/VForm3                   │
│  llm/: Provider 能力过滤、运行时降级、流式安全策略               │
│  integrations/: Java 后端 HTTP Client                           │
└─────────────────────────────────────────────────────────────────┘
                              │
                              ▼
┌─────────────────────────────────────────────────────────────────┐
│                    基础设施层 (Redis / 日志)                      │
└─────────────────────────────────────────────────────────────────┘
```

## 技术栈

| 技术        | 说明                   |
| ----------- | ---------------------- |
| FastAPI     | 高性能 Python Web 框架 |
| LangChain   | LLM 应用开发框架       |
| LangGraph   | 基于图的工作流引擎     |
| Redis       | 会话状态持久化         |
| Python 3.12 | 编程语言               |

## 目录结构

> 本文件是 `flowmind-ai-flow` 的唯一说明文档；`ai-service` 内不再单独维护 README。

```
flowmind-ai-flow/
├── README.md                          # 本文件：架构、逐文件目录说明、能力表与校验矩阵、命令
└── ai-service/
    ├── app/
    │   ├── main.py                    # FastAPI 入口：装配路由、生命周期、全局异常
    │   ├── api/                       # HTTP / SSE 接口层
    │   │   ├── _sse.py                # SSE 事件格式化与流式桥接工具
    │   │   ├── chat.py                # /chat、/chat/stream、/chat/history
    │   │   ├── deps.py                # 依赖注入：网关身份、鉴权上下文
    │   │   ├── design.py              # /design/category|flow|form 与 /design/state 接口
    │   │   ├── generation_quota.py    # 每日生成次数额度校验与计数
    │   │   ├── health.py              # /health、/health/models
    │   │   └── webhook.py             # Langfuse 实验回调 webhook
    │   ├── config/
    │   │   ├── settings.py            # .env 唯一配置入口（模型、redis、灰度、评估等）
    │   │   └── llm_task.py            # 提示词任务枚举 Task / 角色映射
    │   ├── core/
    │   │   ├── auth.py                # 网关身份头部解析
    │   │   ├── auth_context.py        # 请求级 auth token 上下文
    │   │   ├── error_constants.py     # 错误码常量
    │   │   └── exceptions.py          # 业务异常与统一错误响应
    │   ├── domain/
    │   │   ├── design_models.py       # 结构化输出模型：FlowNode/FlowEdge、FormWidget、各操作
    │   │   └── dto/                   # 接口请求/响应 DTO：chat_request、design_request、response
    │   ├── graph/                     # LangGraph 编排
    │   │   ├── design_graph.py        # 设计链路：prepare → generate → review → finalize
    │   │   ├── chat_graph.py          # 普通对话链路
    │   │   ├── state.py               # 图状态定义
    │   │   └── nodes/
    │   │       ├── base.py            # 节点处理器注册与统一错误包装
    │   │       ├── prepare.py         # 预处理：意图识别、会话历史
    │   │       ├── generate.py        # ReAct 生成 + 增量操作物化
    │   │       ├── review.py          # 按 design_specs 选校验管线，组装校验反馈/追问
    │   │       ├── finalize.py        # 生成最终产品数据（BPMN/VForm3）与变更摘要
    │   │       └── chat.py            # 普通对话节点
    │   ├── design/                    # 设计领域核心
    │   │   ├── design_specs.py        # 表 A：4 种设计的能力注册表（task/schema/tools/validators/lookups）
    │   │   ├── generation.py          # ReAct 生成器 + 结构化输出重试
    │   │   ├── intent.py              # 设计意图识别（新增/修改/追问/闲聊）
    │   │   ├── history.py             # 多轮历史压缩
    │   │   ├── operations.py          # 增量操作应用器（flow/form/category/basic）
    │   │   ├── change_report.py       # 变更摘要 message / change_details 生成
    │   │   ├── tools.py               # 检索工具：search_forms/roles/categories/flow_models
    │   │   ├── catalog/               # 表 B：组件 / 节点属性能力表
    │   │   │   ├── vform3_widgets.py  # 28 个 VForm3 组件、options 默认值、面板归属（静态快照）
    │   │   │   ├── form_policy.py     # 表单属性策略：generate / manual / derived
    │   │   │   ├── form_schema.py     # build_options、属性校验、手动提示、表单提示词清单
    │   │   │   ├── flow_nodes.py      # 9 种流程节点 + 节点/连线字段清单
    │   │   │   ├── flow_policy.py     # 流程字段策略（全部可生成）
    │   │   │   └── flow_schema.py     # 流程字段校验与提示词清单
    │   │   ├── form/
    │   │   │   ├── vform3_transformer.py # AI 简化表单 → 完整 VForm3 JSON
    │   │   │   └── widget_tree.py     # 表单组件树遍历工具
    │   │   ├── bpmn/
    │   │   │   ├── generator.py       # 节点/连线 → BPMN 2.0 XML
    │   │   │   ├── merge.py           # 保留原 BPMN 元数据与布局
    │   │   │   └── parser.py          # BPMN XML → 节点/连线基线
    │   │   └── validators/            # 校验器集中按域分层
    │   │       ├── base.py            # Validator 基类、ValidationError/Result/Context、manual_hints
    │   │       ├── pipeline.py        # 顺序执行 + 死循环检测
    │   │       ├── baseline.py        # 增量修改基线保留（flow_model / form）
    │   │       ├── category.py        # 流程分类设计校验（CAT_C*）+ 分类编码解析
    │   │       ├── flow_basic.py      # 流程基本信息校验（FLOW_B*）
    │   │       ├── flow/
    │   │       │   ├── graph.py       # 节点 + 连线结构校验（NODE_N* / EDGE_E*）
    │   │       │   └── bpmn_xml.py    # BPMN XML 物化 + XML 校验（V* → BPMN_V*）
    │   │       └── form/
    │   │           ├── field.py       # 表单字段业务规则 + 属性/表单设置校验（FORM_FF*）
    │   │           └── vform3.py      # VForm3 文档生成可序列化校验（VFORM_V*）
    │   ├── integrations/              # 后端 HTTP 客户端（已扁平化，无 backend/ 层）
    │   │   ├── client.py              # 通用后端 HTTP 客户端与错误处理
    │   │   ├── categories.py          # 流程分类查询
    │   │   ├── forms.py               # 表单查询
    │   │   ├── roles.py               # 角色查询
    │   │   ├── flow_models.py         # 流程模型查询
    │   │   └── request_cache.py       # 请求级缓存
    │   ├── llm/runtime.py             # 统一模型运行时：Provider 过滤、降级、流式安全
    │   ├── evaluation/
    │   │   ├── datasets.py            # 评测数据集加载
    │   │   └── runner.py              # 逐条执行并上报 Langfuse
    │   ├── infra/
    │   │   ├── nacos.py               # Nacos 配置接入
    │   │   ├── observability.py       # Langfuse 追踪
    │   │   ├── checkpoint/redis.py    # Redis checkpoint 存储
    │   │   └── logger/                # 日志配置与装饰器
    │   └── prompts/                   # Markdown 提示词与 versions.json 灰度配置
    │       ├── builder.py             # 组装角色 + 任务 + skill + 能力表清单 + 公共约束
    │       ├── loader.py              # Markdown 加载/渲染/版本分流
    │       └── roles/ tasks/ skills/ shared/ tools/ agents/  # 提示词正文
    ├── tests/
    │   ├── conftest.py                # 测试环境变量、Redis/TestClient fixture
    │   ├── unit/                      # 单元测试（按 app 模块同构分包）
    │   │   ├── api/                   # 路由、SSE、额度、webhook
    │   │   ├── config/                # settings 配置
    │   │   ├── domain/                # 结构化模型与 DTO
    │   │   ├── design/                # 意图、操作、变更摘要、能力表（catalog）、表 A
    │   │   │   ├── form/              # VForm3 转换器、widget_tree
    │   │   │   ├── bpmn/              # BPMN 生成/解析/布局/提示词 skill
    │   │   │   └── validators/        # 各域校验器与管线（flow/、form/）
    │   │   ├── graph/                 # 节点处理器、review、finalize、手动提示
    │   │   ├── llm/                   # 模型运行时
    │   │   ├── infra/                 # Nacos、观测、checkpoint
    │   │   ├── integrations/          # 后端查询客户端、请求缓存
    │   │   ├── prompts/               # 提示词渲染与版本注册
    │   │   └── evaluation/            # 数据集与评估器上传
    │   ├── integration/test_design_chain.py # 设计链路集成测试
    │   ├── system/                    # 需要外部依赖的系统测试（设计工作流、模型管理）
    │   └── e2e/                       # Playwright 页面级测试（不在默认 pytest 层）
    ├── evals/
    │   ├── README.md                  # 评测数据集说明
    │   ├── datasets/*.jsonl           # 分类、基本信息、表单、流程模型四套对话数据集
    │   └── evaluators/status_success.ts # Langfuse 状态评估器
    ├── scripts/                       # 评测/冒烟/测试套件/数据集与提示词上传入口
    ├── pyproject.toml                 # 依赖、pytest、ruff 配置
    ├── requirements.txt               # pip 依赖清单（含 lxml）
    └── .env.example                   # 环境变量样例
```

> 开发基础设施（含 FlowMind 独立 Langfuse）位于 `docker/flowmind/docker-compose.yml`；完整 Docker 环境位于同目录的 `docker-compose.prod.yml`。

> AI 服务自身不重复校验 JWT。生产环境仅允许经 Gateway 的 `/flowmind-ai/**` 路径访问，由网关校验令牌并注入用户身份；AI 容器端口不直接发布到宿主机。

## 设计能力表与校验矩阵

### 表 A：设计能力注册表（`app/design/design_specs.py`）

对外仍是 `design_type + mode`，`resolve_spec` 把 `flow_design + basic` 归一为 `flow_basic`、`flow_design + design` 归一为 `flow_model`。

| 设计 | task | schema | 检索工具 | 校验器（按顺序） | 预取权威数据 |
| --- | --- | --- | --- | --- | --- |
| `flow_basic`（流程基本信息） | `flow_design_basic` | `BasicDesign` | `search_categories` | `FlowBasicValidator` | 分类 |
| `flow_model`（流程模型设计） | `flow_design` | `FlowDesign` | `search_categories`、`search_forms`、`search_roles`、`search_flow_models` | `BaselineValidator` → `FlowGraphValidator` → `BPMNXMLValidator` | 表单、角色 |
| `form`（表单设计） | `form_design` | `FormDesign` | `search_forms` | `BaselineValidator` → `FormFieldValidator` → `VForm3Validator` | 无 |
| `category`（流程分类设计） | `category_design` | `CategoryDesign` | `search_categories` | `CategoryValidator` | 分类 |

### 表 B：组件 / 流程节点能力表（`app/design/catalog/`）

| 能力表 | 数据来源 | 策略 |
| --- | --- | --- |
| 表单组件 `vform3_widgets.py` | `vform3-builds 3.0.10` 的 `designer.umd.js` 静态快照 | 28 个组件（18 字段 / 6 容器 / 4 展示），116 个 options 键（含默认值与面板归属） |
| 表单属性 `form_policy.py` | 按设计器三大面板口径 | 常见属性全部 AI 可填（`customClass` 除外）；高级属性与事件属性不生成、提示手动设置；`md/sm/xs/active` 派生；`colspan/rowspan/direction/showFileList` 组件私有属性可填 |
| 表单设置 | `FORM_CONFIG_DEFAULTS` | 基本属性（`modelName/refName/rulesName/labelWidth/labelPosition/labelAlign/size`）+ `functions` + `cssCode` 可填；`customClass` 与 `onFormCreated/onFormMounted/onFormDataChange` 不支持 |
| 流程节点 `flow_nodes.py` | 与 `FlowNode` / `FlowEdge` 字段一致性测试约束 | 9 种节点 + 节点 15 字段 + 连线 6 字段，全部允许 AI 生成；未知字段由 `FlowGraphValidator` 报 `NODE_N011` / `EDGE_E010` |
| 提示词注入 | `form_schema.ai_options_prompt()`、`flow_schema.flow_fields_prompt()` | 构建提示词时自动追加可填字段清单，不再手写组件/属性清单 |

AI 写入了不支持的属性时：未知键由 `FormFieldValidator` 报 `FORM_FF011` / `FORM_FF012` 触发重试；高级属性、事件属性、自定义 CSS 等已知但不支持生成的键会被忽略，并通过 `manual_hints` → `validation.manual_hints` 与回复文案提示用户在设计器中手动设置。

## 校验器速查

| 校验器 | 文件 | 适用设计 | 规则号 |
| --- | --- | --- | --- |
| `BaselineValidator` | `validators/baseline.py` | flow_model、form | `BASE_B001`~`BASE_B004` |
| `FlowGraphValidator` | `validators/flow/graph.py` | flow_model | `NODE_N001`~`NODE_N011`、`EDGE_E001`~`EDGE_E010` |
| `BPMNXMLValidator` | `validators/flow/bpmn_xml.py` | flow_model | `BPMN_V001`~`BPMN_V012` |
| `FormFieldValidator` | `validators/form/field.py` | form | `FORM_FF001`~`FORM_FF012` |
| `VForm3Validator` | `validators/form/vform3.py` | form | `VFORM_V001` |
| `CategoryValidator` | `validators/category.py` | category | `CAT_C001`~`CAT_C004` |
| `FlowBasicValidator` | `validators/flow_basic.py` | flow_basic | `FLOW_B001`~`FLOW_B005` |

## 常用验证命令

```bash
cd flowmind-ai-flow/ai-service
pytest tests/unit/ tests/integration/   # 单元 + 集成（pyproject 默认 testpaths 指向 tests/system，需显式传目录）
pytest tests/system/                    # 系统测试（依赖 Redis 等外部环境）
ruff check --fix && ruff format
```

## 核心 API

| 端点                 | 方法 | 说明            |
| -------------------- | ---- | --------------- |
| `/design/category` | POST | AI 设计流程分类（SSE 流式） |
| `/design/flow`     | POST | AI 设计流程（SSE 流式）     |
| `/design/form`     | POST | AI 设计表单（SSE 流式）     |
| `/design/state/{type}` | DELETE | 删除设计会话（含后端 checkpoint） |
| `/design/state/{type}/rollback` | POST | 把会话历史裁剪到指定条数（版本覆盖时丢弃旧分支） |
| `/chat`            | POST | 对话接口（一次性返回）      |
| `/chat/stream`     | POST | 对话接口（SSE 逐 token 流式） |
| `/chat/history`    | GET  | 对话历史                    |
| `/health`          | GET  | 健康检查                    |
| `/health/models`   | GET  | 当前可用模型列表            |

> 设计三接口均以 SSE（`text/event-stream`）先推送节点级进度（生成 → 校验 → 组装），`done` 事件携带最终结果；若校验重试/失败会推送对应进度文案。

## 响应格式

设计接口以 SSE 流返回，下面 JSON 为最终 `done` 事件的载荷：

```json
{
  "status": "ready",
  "form_data": {
    "flow_name": "请假审批流程",
    "category_id": "leave_approval",
    "bpmn_xml": "<?xml version='1.0'...?>",
    "description": "..."
  },
  "message": "流程「请假审批流程」：新增 1 个节点",
  "change_details": [
    {"action": "add", "label": "新增 1 个节点", "detail": "财务审批"}
  ],
  "operations": [{"op": "add_node", "node": {"id": "manager_approve"}}],
  "operation_count": 1,
  "validation": {"passed": true, "errors": []},
  "trace_id": "..."
}
```

`message` 与 `change_details` 由 `app/design/change_report.py` 统一生成，前端直接渲染：`message` 是给人看的一句话摘要（实体 + 名称 + 变更量）；`change_details` 按动作分组，每项拆成 `label`（动作标题，如“新增 6 个字段”）与 `detail`（字段/节点列表），前端分行展示——挤在一行时，长列表折行后很难扫读。`action` 取值 `add` / `update` / `remove` / `move` / `replace`，用于着色。分类设计与流程基本信息只改几个文本字段，仍由前端渲染字段对照，不下发 `change_details`。

`ready` 只表示候选结果已通过语法和业务校验，前端仍需用户点击“应用变更”。整体替换（`replace_form` / `replace_graph`）与增量修改一样走预览确认，没有单独的授权标志；覆盖风险由预览、放弃、版本回退三层兜住。`needs_input` 和 `error` 均不携带可覆盖当前设计的草稿。

## 黄金数据集评估

在 `ai-service` 目录配置 Langfuse 密钥和专用测试账号的 `FLOWMIND_AUTH_TOKEN`，然后执行：

```bash
# 上传全部数据集并执行评测
python -m scripts.upload_dataset all
python -m scripts.run_evaluation all

# 精确执行流程模型数据集中的一条用例
python -m scripts.run_evaluation flow --case-id flow-linear-leave
```

评测按分类、基本信息、表单和流程模型四类设计窗口拆分数据集。每条用例以 `turns` 表示单轮或多轮真实对话；Langfuse 中的 TypeScript 状态评估器检查每轮是否有输出，以及状态是否为 `ready` 或 `needs_input`。单条运行失败会转为可观测的错误结果，不中断其余用例。

## 提示词版本与灰度发布

提示词正文仍统一保存在 `app/prompts/**/*.md`，`app/prompts/versions.json` 只维护稳定版本、版本文件和流量权重。分流使用 `thread_id + 提示词路径` 的稳定哈希，同一会话始终命中同一版本。

新增版本时复制 Markdown 文件并配置权重，例如：

```json
{
  "stable": "v1",
  "versions": {
    "v1": {"file": "agents/chat.md", "weight": 95},
    "v2": {"file": "agents/chat.v2.md", "weight": 5}
  }
}
```

实际命中的 `version/cohort` 会写入 Langfuse 的 `prompt_versions` metadata。所有功能开关统一由 `.env` 管理；开启灰度或强制回滚后重启 AI 服务即可生效：

```bash
PROMPT_ROLLOUT_ENABLED=true
PROMPT_VERSION_OVERRIDES={"agents/chat.md":"v1"}
```

其他功能同样通过 `.env` 控制，包括 `LANGFUSE_TRACING_ENABLED`、`FALLBACK_ENABLED`、`COMPRESS_ENABLE_LLM_SUMMARY` 和 `NACOS_ENABLED`。业务模块只读取 `app/config/settings.py` 的类型化配置，不直接读取环境变量。

---

**文档更新日期**: 2026-10-14
