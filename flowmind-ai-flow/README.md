# FlowMind AI 服务

基于 FastAPI + LangGraph 的智能流程设计服务：把一句自然语言需求，转成可编辑、可校验、可预览、可运行的 Flowable 流程与 VForm3 表单。服务连接真实业务数据（分类 / 表单 / 角色 / 流程模型），以**结构化增量操作**代替整段 XML 输出，并通过确定性校验、失败重试和人工预览确认保证设计可审查。

## 核心能力一览

| 能力 | 说明 | 主要实现 |
| --- | --- | --- |
| **四类 AI 设计** | 流程分类、流程基本信息、流程模型、表单设计四个窗口，共用一套工作流与 SSE 协议 | `design/design_specs.py`、`api/design.py` |
| **增量设计** | 多轮对话中只提交操作（增删改节点 / 连线 / 字段 / 表单配置），在基线上物化，不重写整份设计 | `design/operations.py`、`domain/design_models.py` |
| **意图识别** | 区分设计、追问、回退；判别失败默认按设计处理，不丢真实需求 | `design/intent.py`、`graph/nodes/generate.py` |
| **真实数据检索** | ReAct 按需调用 `search_categories` / `search_forms` / `search_roles` / `search_flow_models`，不把全量数据塞进提示词 | `design/tools.py`、`integrations/` |
| **结构化输出** | 每个设计窗口绑定独立的 Pydantic schema，生成失败带错误反馈做语义重试 | `design/generation.py`、`prompts/builder.py` |
| **校验与自动修正** | 多级校验管线（基线保留 → 结构规则 → BPMN / VForm3 物化），错误反馈给模型重试；死循环自动止损 | `design/validators/`、`graph/nodes/review.py` |
| **预览与变更摘要** | 只返回校验通过的候选结果；按动作分组生成 `message` / `change_details`，前端预览后由用户点击「应用变更」 | `design/change_report.py`、`graph/nodes/finalize.py` |
| **能力表驱动** | 表单 28 个组件与属性策略、流程 9 类节点与字段全部由静态能力表驱动提示词，不再手写组件清单 | `design/catalog/`、`prompts/builder.py` |
| **多轮与回滚** | LangGraph + Redis checkpoint 保存会话；支持按版本指针裁剪历史、删除会话 | `infra/checkpoint/redis.py`、`api/design.py` |
| **SSE 流式** | 设计接口推送节点级进度与最终结果；对话接口逐 token 推送 `meta` / `delta` / `done` | `api/_sse.py`、`graph/design_graph.py`、`api/chat.py` |
| **多模型与降级** | OpenAI 兼容 Provider 列表按优先级调用；结构化任务自动过滤不支持的结构化 Provider；流式在首 token 前可切换 | `llm/runtime.py` |
| **会话锁与额度** | 同一会话并发请求加分布式锁；按用户跨实例统计每日次数与并发任务数，两项均可置 0 关闭 | `graph/design_graph.py`、`api/generation_quota.py` |
| **提示词灰度** | 提示词全部为 Markdown，按任务分层组装；`versions.json` 配置稳定版 / 灰度权重 / 强制覆盖，同会话稳定分流 | `prompts/loader.py`、`prompts/builder.py` |
| **可观测与评估** | Langfuse 记录工作流、模型尝试、提示词版本；四类设计各有对话数据集，支持全量 / 单条评测和 webhook | `evaluation/`、`infra/observability.py` |

## 系统架构

```
┌──────────────────────────────────────────────────────────────────────┐
│                        flowmind-ui (Vue 3)                           │
│       流程 / 表单设计器 · AI 设计对话框 · OA 工作台 · 管理后台         │
└───────────────────────────────┬──────────────────────────────────────┘
                                │ HTTP / SSE（/flowmind-ai/**）
┌───────────────────────────────▼──────────────────────────────────────┐
│                    RuoYi Gateway（JWT 校验、身份注入）                 │
└───────────────────────────────┬──────────────────────────────────────┘
                                │ X-User-Id / username / user_key
┌───────────────────────────────▼──────────────────────────────────────┐
│                      FastAPI（app/main.py）                           │
│  /design/* · /chat/* · /health · webhook · 请求日志 / 异常 / 额度      │
└───────────────────────────────┬──────────────────────────────────────┘
                                │
┌───────────────────────────────▼──────────────────────────────────────┐
│                     LangGraph 工作流（app/graph/）                     │
│   设计：预处理 → 设计生成 → 校验 → 格式化（失败可回到设计生成）          │
│   对话：对话节点（同步 / 逐 token 流式）                               │
└───────────────────────────────┬──────────────────────────────────────┘
                                │
┌───────────────────────────────▼──────────────────────────────────────┐
│                       设计领域（app/design/）                          │
│  表 A 能力注册表 · 意图识别 · 历史压缩 · ReAct 检索 · 增量操作          │
│  表 B 组件/节点能力表 · 校验管线 · BPMN 生成/合并/解析 · VForm3 转换    │
└──────────────┬────────────────────────────────┬──────────────────────┘
               │                                │
┌──────────────▼──────────────┐    ┌────────────▼──────────────────────┐
│ LLM 运行时（app/llm/）       │    │ 业务后端 / 基础设施               │
│ Provider 过滤 · 降级 · 流式  │    │ Java 分类/表单/角色/模型查询       │
└─────────────────────────────┘    │ Redis checkpoint / 额度 / 会话锁   │
                                   │ Langfuse 追踪 · Nacos 注册 · 日志   │
                                   └───────────────────────────────────┘
```

## 一次设计请求的完整生命周期

以 `/design/form` 为例（`/design/category`、`/design/flow` 除 `design_type` / `mode` 外完全一致）：

1. **接入与隔离**：`api/design.py` 解析网关注入的用户身份，按 `user_id + conversation_id + design_type + mode` 计算稳定 `thread_id`，并套上用户级生成额度与并发租约（`generation_quota.py`）。同一个 `thread_id` 同时注册 Redis 分布式锁，防止同一会话并发重复执行。
2. **预处理（`prepare`）**：归一化前端传入的当前设计基线（`normalize_design_baseline`）；流程设计会把当前 BPMN XML 反解析成扁平的 `nodes` / `edges`（`bpmn/parser.py`），隐藏不可编辑的 BPMN 节点仍以占位节点保留，避免连线悬空。
3. **设计生成（`design`）**：
   - 先做**意图识别**：`design` / `clarification` / `rollback`。追问与回退直接短路，不调用生成模型。
   - 根据 `history_count` 截取回退点之前的历史，再交给 `compress_history` 做前置压缩。
   - 调 `run_react_agent`：模型先通过检索工具读取真实分类 / 表单 / 角色，再以结构化输出返回 `operations`（增量操作）。
   - `operations.py` 在基线深拷贝上物化操作；模型给出 `new_forms` 时检查目标节点存在且不重复绑定；空流程必须用唯一 `replace_graph` 输出完整图。
   - 结构化解析失败和操作物化失败（`ValueError`）都会带错误原因重试，直到配置的预算耗尽。
4. **校验（`review`）**：由表 A 查出该设计对应的校验器顺序，组装 `ValidatorContext`（只预取该设计需要的权威数据，走请求级缓存）。校验失败时把可读错误反馈追加到消息里，回到 `design` 重试；连续两次错误 `rule_id` 集合相同判定死循环并止损；缺少分类 / 表单 / 审批角色等无法靠重试修复的问题直接转成向用户追问。
5. **格式化（`finalize`）**：只输出 `ready` / `needs_input` / `error` 三态之一。`ready` 会组装最终 `form_data`（BPMN XML 或 VForm3 JSON）、变更摘要 `message` + `change_details`、`operations`、`validation`，以及 AI 无法生成属性的 `manual_hints` 提示；`needs_input` / `error` 不携带可覆盖当前设计的草稿。
6. **流式返回**：`stream_design_workflow` 以 LangGraph `stream_mode="custom"` 推送进度事件（`prepare` → `design` → `review` → `format`，重试会提示「正在修正…第 N 次」），最终 `done` 事件带完整结果；SSE 桥接层每 15 秒发送心跳，业务异常统一转成 `error` 事件。

```
POST /design/form (SSE)
  └─ 额度/锁 → prepare → generate(意图/压缩/ReAct/物化) → review(校验/重试/止损) → finalize → done
```

## 核心实现详解

### 1. 表 A：设计能力注册表

`app/design/design_specs.py` 把四种设计能力的差异集中到四行 `DesignSpec`。对外协议仍是 `design_type + mode`，`resolve_spec` 将 `flow_design + basic` 归一为 `flow_basic`，`flow_design + design` 归一为 `flow_model`。

| 设计 | task | schema | 检索工具 | 校验器（按顺序） | 校验预取权威数据 |
| --- | --- | --- | --- | --- | --- |
| `flow_basic`（流程基本信息） | `flow_design_basic` | `BasicDesign` | `search_categories` | `FlowBasicValidator` | 分类 |
| `flow_model`（流程模型设计） | `flow_design` | `FlowDesign` | `search_categories`、`search_forms`、`search_roles`、`search_flow_models` | `BaselineValidator` → `FlowGraphValidator` → `BPMNXMLValidator` | 表单、角色 |
| `form`（表单设计） | `form_design` | `FormDesign` | `search_forms` | `BaselineValidator` → `FormFieldValidator` → `VForm3Validator` | 无 |
| `category`（流程分类设计） | `category_design` | `CategoryDesign` | `search_categories` | `CategoryValidator` | 分类 |

新增/调整一种设计时，只改这张表和对应 schema / 校验器 / 提示词任务，不需要在 graph 节点里加分支。

### 2. 意图识别、多轮上下文与会话状态

- **意图识别**（`design/intent.py`）：用低温度结构化输出判定 `design` / `clarification` / `rollback`。上下文带「当前设计窗口」和「当前已有设计」摘要；判别异常统一回退为 `design`，宁可多跑一次生成也不丢真实设计意图。追问会返回 `choices` 供前端渲染可选项。
- **回退**：前端传 `history_count` 时，生成前只保留 `messages[:history_count]` 加本轮输入；`POST /design/state/{type}/rollback` 会裁剪 Redis checkpoint 里的 `messages`，下一轮 `done.message_count` 按真实分支长度返回版本指针。
- **历史压缩**（`design/history.py`）：消息数超过 `COMPRESS_MAX_MESSAGES`（默认 12）且非系统消息超过 `COMPRESS_KEEP_RECENT`（默认 4）时，保留最近 N 条完整消息，中间段在开启 `COMPRESS_ENABLE_LLM_SUMMARY` 时用低温度 LLM 摘要成一条 `[历史摘要]`；摘要失败静默回退为直接裁剪，不阻断主流程。
- **状态持久化**（`infra/checkpoint/redis.py`）：LangGraph checkpoint 以 `thread_id` 存 Redis，默认 TTL 720 小时（30 天）；落盘前移除 `auth_token` 等敏感字段。会话删除接口会同步删除 checkpoint；所有会话 key 都带用户命名空间，避免跨用户串话。

### 3. 检索 + 结构化生成（两段式 ReAct）

`design/generation.py` 的流程是「先检索、再出结构化结果」：

1. 按表 A 绑定本轮可用工具；工具描述本身也是 Markdown（`prompts/tools/*.md`），同样参与灰度。
2. `create_react_agent(llm, versioned_tools)` 让模型按需检索真实数据。工具内部从请求上下文取 JWT，调用 Java 后端并经过 `integrations/request_cache.py` 做请求级缓存，同一请求内重复查询不重复打后端。
3. 检索阶段结束后，使用不带工具调用元数据的上下文再调 `llm.with_structured_output(schema)`：只把工具事实和 Agent 分析文本交给收尾模型，避免历史 `tool_calls` 污染结构化输出。
4. 结构化解析返回 `None` 或抛 `ValidationError` / `ValueError` 等时，把错误摘要反馈给模型做语义重试（`STRUCTURED_MAX_RETRY_COUNT`，默认 3），而不是原样重复三次。
5. 流程模型处于空白基线或 `allow_full_replace=true` 时，提示词追加「必须使用唯一一个 `replace_graph` 输出完整 nodes/edges」约束，禁止引用历史节点 ID。

### 4. 增量设计：怎么做到“只改用户说的那部分”

**统一操作协议**（`domain/design_models.py` + `design/operations.py`）：

| 设计 | 操作 | 语义 |
| --- | --- | --- |
| 流程模型 | `replace_graph` / `add_node` / `update_node` / `remove_node` / `add_edge` / `update_edge` / `remove_edge` | 操作 `nodes` / `edges`；`add_node` 可带 `after_id` |
| 表单 | `replace_form` / `update_form_config` / `add_widget` / `update_widget` / `remove_widget` / `move_widget` | 操作 `widgetList` / `formConfig`；`update_widget` 同时支持 `options` 与平铺属性 |
| 流程基本信息 | `update_flow_metadata` | 修改名称 / 分类编码 / 描述 |
| 流程分类 | `update_category` | 修改分类名称 / 编码 / 备注 |

**物化规则**：

- 所有操作作用在基线深拷贝上，输入基线不会被原地修改；调用方只有在校验通过后才使用结果。
- `add_node` 带 `after_id` 时，会把 `after_id` 原有的单条出边拆成「`after_id → 新节点`」+「新节点 → 原目标」两段，并保留原连线的其余元数据；如果 `after_id` 有多条出边则报错要求模型明确目标连线，不猜测。
- 同一批次中由 `after_id` 自动生成的占位连线，可以被后续 `add_edge` 补全元数据，不会重复加边。
- `update_widget` 兼容模型把属性平铺在 changes 顶层的输出：结构字段（`id` / `type` / `widgetList` 等）进入组件本体，其余进入 `options`，显式 `options` 优先。
- 模型给出的 `new_forms` 会校验目标节点存在且同一节点不被两个草案重复绑定；表单设计会为待创建表单生成占位 `form_key` 写入预览，AI 服务对业务后端只读，真正的表单/分类记录由前端在用户点「应用变更」时创建（`pending_entities`）。

**基线保护**（`validators/baseline.py`）：

- 拦截「用户没要求却静默删除基线节点 / 连线 / 字段」，以及未授权的 `type` / `form_key` 结构字段改动（`BASE_B001` ~ `BASE_B004`）。
- 删除意图只在用户输入明确包含删除类关键词、且不在否定句式（「不要删除」「请勿去掉」）时才放行；`after_id` 拆边属于合法的连线切分，不误报删除。
- 即使模型输出了 `replace_graph` / `replace_form`，也仍需通过校验、返回预览并由用户确认；没有单独的「跳过预览」授权开关。

**变更摘要与预览**（`design/change_report.py`）：

- 按动作分组生成 `message`（一句话摘要）与 `change_details`：每个动作一行 `{action, label, detail}`，`action` 取 `add/update/remove/move/replace` 供前端着色，`detail` 列出受影响的字段 / 节点。
- 整体替换会给出规模变化（如 `整体替换表单（2 → 5 个字段）`）并列出新内容名称。
- 展示/操作/容器组件用中文友好名（说明文字、分隔线、提交按钮、标签页），组内含非字段组件时统计单位为「个组件」；`update_form_config` 的表单设置修改（标签宽度/位置/尺寸/规则名等）也进入摘要与明细。
- 流程节点审批人/角色/部门摘要旧值缺失 `text` 时回退读取 `assignee`/`candidate_users`/`candidate_groups`；更新操作没有实际属性差异时不计入变更，全部操作都无变化时 `finalize` 返回 `needs_input` 且不下发 `form_data`，避免空预览。
- 表单与流程模型才生成 `change_details`；分类和流程基本信息只改少量文本字段，前端仍按字段 diff 展示。
- `ready` 只代表「候选结果通过语法与业务校验」，并不等于已写入数据库；前端负责预览、放弃、版本回退与最终保存。

### 5. 校验与自动修正

`review` 节点按表 A 顺序执行 `ValidatorPipeline`，收集 `errors` / `warnings` / `manual_hints`，失败时把错误文案翻译成可读反馈追加到会话，让模型在下一轮修正（`REVIEW_MAX_RETRY_COUNT`，默认 3）。关键机制：

- **死循环检测**：连续 2 次校验失败的 `rule_id` 集合完全相同，直接返回 `error`，并把第一条具体校验原因透给用户，避免无限重试。
- **无法重试的问题转追问**：流程没有可用表单（`NODE_N010`）、分类不存在（`FLOW_B001` / `FLOW_B004`）、审批人缺失（`NODE_N004`）等，直接生成面向业务的问题与可选项（例如「这一步由谁审批？」），而不是空转重试。
- **待创建实体放行**：模型在本轮给出 `new_forms` 草案或分类 `category_name` 时，对应的「引用暂不存在」错误会放行，避免先有鸡还是先有蛋；真正的创建由前端应用变更时完成。
- **错误反馈模板**：网关类错误使用专用模板解释出线数量与条件要求（`agents/gateway_feedback.md`），其余使用通用反馈（`agents/review_feedback.md`）；最终失败文案经 `design/error_messages.py` 映射为业务句子，去掉「生成结果未通过校验」等内部术语。
- **生成前确定性预检**：表单上传语义只校验字段组件（容器/展示组件跳过）；自定义 class/样式变体、全局 CSS/字体颜色、最大/最小长度请求直接说明不支持并给手动入口；流程修改/删除不存在的目标节点时返回追问并列出当前节点，不再静默改到相近节点。
- **高级组件兼容**：`rich-editor` / `cascader` 等不支持校验规则的组件若被模型误带 `validation` / `validationHint`，`form_schema.validate_ai_options` 忽略这两个跨组件键，避免整张表单校验失败。

| 校验器 | 文件 | 适用设计 | 规则号 |
| --- | --- | --- | --- |
| `BaselineValidator` | `validators/baseline.py` | flow_model、form | `BASE_B001` ~ `BASE_B004` |
| `FlowGraphValidator` | `validators/flow/graph.py` | flow_model | `NODE_N001` ~ `NODE_N011`、`EDGE_E001` ~ `EDGE_E010` |
| `BPMNXMLValidator` | `validators/flow/bpmn_xml.py` | flow_model | `BPMN_V001` ~ `BPMN_V012` |
| `FormFieldValidator` | `validators/form/field.py` | form | `FORM_FF001` ~ `FORM_FF012` |
| `VForm3Validator` | `validators/form/vform3.py` | form | `VFORM_V001` |
| `CategoryValidator` | `validators/category.py` | category | `CAT_C001` ~ `CAT_C004` |
| `FlowBasicValidator` | `validators/flow_basic.py` | flow_basic | `FLOW_B001` ~ `FLOW_B005` |

### 6. 产物物化：BPMN 与 VForm3

**流程模型**：

- `design/bpmn/parser.py` 把前端 BPMN XML 反解析成 `nodes` / `edges`，支持屏蔽命名空间前缀差异；不可编辑的 ServiceTask / SubProcess 等以不透明占位节点保留，防止连线悬空。
- `design/bpmn/generator.py` 将节点/连线生成 BPMN 2.0 XML：支持 9 类节点（开始、结束、用户任务、排他/并行/包容/复杂/事件网关、中间抛出事件），处理 Flowable 扩展属性（`formKey`、`assignee`、`candidateGroups`、`dataType` 等），并为 BPMN DI 生成分层布局。
- `design/bpmn/merge.py` 做增量合并：AI 可编辑的扁平字段由新图决定，其余未托管的 BPMN 元素、扩展属性、监听器、自定义命名空间与已有图形位置从原 XML 复制保留；进程 ID 默认保持原值，避免改 key 导致已部署定义失联。
- `validators/flow/bpmn_xml.py` 在 review 阶段就物化并缓存 `bpmn_xml`，同时校验 XML 可解析、引用完整、布局可序列化；`finalize` 直接复用，不重复生成。

**表单**：

- 前端传入的 `content` 可能是 JSON 字符串或对象，`normalize_design_baseline` 统一展开为 `widgetList` + `formConfig`；`form/widget_tree.py` 负责递归遍历容器（栅格、表格、标签页等）内的嵌套组件。
- `design/form/vform3_transformer.py` 把 AI 的简化表单结构变换成完整 VForm3 JSON：组件默认值来自 `catalog/vform3_widgets.py` 的静态快照（28 个组件、116 个 options 键），只覆盖 AI 支持生成的属性；`md/sm/xs/active` 等派生字段由转换器计算。
- 常见属性除 `customClass` 外均可由 AI 填写；高级属性与事件属性不生成，检测到时忽略并写入 `manual_hints`，`finalize` 会把「哪个字段的哪个属性，请在哪个面板手动设置」追加到回复末尾。
- 表单设置支持 `modelName` / `refName` / `rulesName` / `labelWidth` / `labelPosition` / `labelAlign` / `size` + 全局 `functions`；不支持 `cssCode`（全局 CSS / 字体颜色）、`customClass` 与 `onFormCreated` / `onFormMounted` / `onFormDataChange`。
- 未识别键由 `FormFieldValidator` 报 `FORM_FF011` / `FORM_FF012` 触发重试；`VForm3Validator` 检查最终文档可 JSON 序列化且结构可被设计器消费。

### 7. 流式响应

- **设计接口**：`/design/category`、`/design/flow`、`/design/form` 都是 `text/event-stream`。事件类型：`progress`（带 `phase`：`prepare` / `design` / `review` / `format`）、`done`（完整结果）、`error`（业务 / 额度 / 锁错误）。`api/_sse.py` 用线程桥接同步 LangGraph 生成器到异步响应，空闲 15 秒发心跳注释，客户端断开时不会提前释放仍在运行的额度租约。
- **对话接口**：`/chat/stream` 先发 `meta`（`thread_id`、`trace_id`），再逐 token 发 `delta`，最后发 `done`（完整 `response`）；`chat_graph.py` 用 LangGraph `custom` 流写出增量，会话状态仍落 Redis checkpoint。
- **前端体验**：设计面板根据 `progress` 显示「正在读取… / 正在生成… / 正在校验… / 正在修正第 N 次 / 正在组装结果」，避免长耗时看起来像卡死。

### 8. 模型运行时与降级

`llm/runtime.py` 把所有模型调用收口到 `ModelRuntime`：

- Provider 按优先级配置（如 `qwen` → `deepseek` → 兼容 OpenAI 的备用端点）；连接地址 / 密钥 / 模型名为占位值时视为未配置，不占重试预算。
- **结构化任务**（设计生成、意图、压缩摘要等）只挑选 `supports_structured_output=true` 的 Provider，并按 Provider 能力选择 `json_schema` 等结构化协议。
- 单次 `execute` 在遇到网络、超时、OpenAI 错误等运行时故障时按优先级切换 Provider；不同任务使用独立参数（设计 `temperature=0.3`，聊天 `0.8`，压缩 / 意图 `0.0`）。
- **流式调用**只在「尚未输出任何 token」时允许切换 Provider；一旦开始输出后连接中断，抛 `PartialStreamError` 由上层转为错误事件，不自动重放（避免重复内容）。
- 所有尝试都写入 Langfuse（Provider、attempt、是否降级、structured_required、token_started），耗尽后抛 `ModelExhaustedError`。

### 9. 提示词分层与灰度发布

`prompts/builder.py` 把一次生成的 system prompt 按层拼装：

```
角色（roles/） + 任务说明（tasks/） + 领域 skill（skills/，如 bpmn_design.md）
+ 能力表清单（表单 ai_options_prompt() / 流程 flow_fields_prompt()）
+ 公共设计约束（shared/design_intent.md）
```

- 提示词正文全部是 `app/prompts/**/*.md`，修改不需要改 Python；`render_prompt` 只替换显式 `{变量}`，保留 JSON 与表达式花括号。
- `app/prompts/versions.json` 维护每个提示词文件的 `stable` 与 `versions`（文件 + 权重）。开启 `PROMPT_ROLLOUT_ENABLED` 后，用 `release_key`（设计 / 对话的 `thread_id`）做 SHA-256 稳定分桶：同一会话、同一轮中所有提示词命中同一灰度侧，避免链路内混用稳定版与灰度版。
- `PROMPT_VERSION_OVERRIDES` 可强制指定某个提示词文件的版本，用于紧急回滚；灰度版本文件缺失时自动回退稳定版并记警告。
- 一次请求实际命中的 `version / cohort` 收集到上下文，写入 Langfuse 的 `prompt_versions` metadata。

### 10. 鉴权、额度与会话锁

- **鉴权边界**：AI 服务自身不重复校验 JWT。生产环境只允许经 Gateway 的 `/flowmind-ai/**` 访问；网关校验令牌后以请求头注入 `user_id` / `username` / `user_key`，`api/deps.py` 只读取这些头。AI 容器端口不直接发布到宿主机；若直接暴露，调用方可以伪造身份头。
- **会话命名空间**：设计 `thread_id = design_{short}_{mode}_{sha256(user_id:conversation_id)[:16]}`；聊天 `thread_id` 同样按用户哈希隔离。重新登录但 `user_id` 不变时会话不断裂，换用户或换窗口不会串话。
- **会话锁**：同一 `thread_id` 同时只允许一个设计请求；Redis `SET NX EX 600` 加锁，释放时用 Lua 校验 token 并删除。`APP_DEBUG=true` 且 Redis 不可用时跳过加锁便于本地联调，生产环境 Redis 故障直接报错。
- **额度 / 并发**（`api/generation_quota.py`）：Redis Lua 原子完成「清理过期租约 → 检查并发容量 → 累加每日计数 → 占位租约」，计数按 `user_id` 跨实例共享；返回 429 时带 `Retry-After`。`AI_QUOTA_DAILY=0` 且 `AI_QUOTA_CONCURRENT=0` 时完全不限制（当前演示环境即如此）。

### 11. 可观测性与黄金数据集评估

- **Langfuse 追踪**：设计 / 对话工作流、模型尝试、提示词版本都上报；trace 名区分「设计-流程信息 / 设计-流程模型 / 设计-表单 / 设计-流程分类」，输出记录最终 `design_output`（含 `trace_id` 与 `change_details`），便于定位是哪一轮、哪条规则、哪个 Provider 出错。
- **评估数据集**：`evals/datasets/*.jsonl` 分流程分类、基本信息、表单、流程模型四套窗口；每条用例用 `turns` 表达单轮或多轮真实对话，多轮会按顺序推进 `latest_artifact`，模拟前端持续把当前设计带回来。
- **执行器**（`evaluation/runner.py`）：`build_workflow_task` 可被 CLI 与 Langfuse webhook 共用；每条用例隔离 `thread_id` 并在 finally 删除；下一轮请求会带回上一轮 `pending_entities`（待创建表单/分类）；单条运行异常转为可观测的错误结果，不中断整批。每条用例带 `case_type`（single / multi / exception / robustness），评分由 Langfuse 的 TypeScript 评估器按每轮 `expect` 校验状态、产物字段、回复禁用词和是否保持不变。
- **命令**：

```bash
cd flowmind-ai-flow/ai-service

# 上传全部数据集并执行评测
python -m scripts.upload_dataset all
python -m scripts.run_evaluation all

# 只跑长会话用例
python -m scripts.run_evaluation flow --case-type multi

# 精确执行流程模型数据集中的一条用例
python -m scripts.run_evaluation flow --case-id flow-leave-long-session
```

评测需要配置 Langfuse 密钥、专用测试账号的 `FLOWMIND_AUTH_TOKEN`，并开启 `LANGFUSE_TRACING_ENABLED`。

## 表 B：组件 / 节点能力表

| 能力表 | 数据来源 | 策略 |
| --- | --- | --- |
| 表单组件 `catalog/vform3_widgets.py` | `vform3-builds 3.0.10` 的 `designer.umd.js` 静态快照 | 28 个组件（18 字段 / 6 容器 / 4 展示），116 个 options 键（含默认值与面板归属） |
| 表单属性 `form_policy.py` | 按设计器三大面板口径 | 常见属性全部 AI 可填（`customClass` 除外）；高级属性（含 `maxLength/minLength`）与事件属性不生成，提示手动设置；`md/sm/xs/active` 派生；`colspan/rowspan/direction/showFileList` 等组件私有属性可填 |
| 表单设置 | `FORM_CONFIG_DEFAULTS` | 基本属性（`modelName/refName/rulesName/labelWidth/labelPosition/labelAlign/size`）+ `functions` 可填；`cssCode`（全局 CSS / 字体颜色）、`customClass` 与 `onFormCreated/onFormMounted/onFormDataChange` 不支持 |
| 流程节点 `flow_nodes.py` | 与 `FlowNode` / `FlowEdge` 字段一致性测试约束 | 9 种节点 + 节点 15 字段 + 连线 6 字段，全部允许 AI 生成；未知字段由 `FlowGraphValidator` 报 `NODE_N011` / `EDGE_E010` |
| 提示词注入 | `form_schema.ai_options_prompt()`、`flow_schema.flow_fields_prompt()` | 构建提示词时自动追加可填字段清单，不再手写组件/属性清单 |

AI 写入不支持的属性时：未知键由 `FormFieldValidator` 报 `FORM_FF011` / `FORM_FF012` 触发重试；高级属性（含长度限制）、事件属性、自定义/全局 CSS、字体颜色等已知但不支持生成的键会被忽略，并通过 `manual_hints` → `validation.manual_hints` 与回复文案提示用户在设计器中手动设置；纯长度限制请求和自定义 class 变体由生成前预检直接返回明确不支持说明。

更完整的字段口径见 `private/design/AI_DESIGN_SUPPORT.md`（不进版本库）。

## 目录结构

> 本文件是 `flowmind-ai-flow` 的唯一说明文档；`ai-service` 内不再单独维护 README。

```
flowmind-ai-flow/
├── README.md                          # 本文件：架构、功能实现、逐文件说明、能力表与命令
└── ai-service/
    ├── app/
    │   ├── main.py                    # FastAPI 入口：装配路由、生命周期、全局异常、请求日志中间件
    │   ├── api/                       # HTTP / SSE 接口层
    │   │   ├── _sse.py                # SSE 事件格式化、同步生成器到异步流的桥接、心跳
    │   │   ├── chat.py                # /chat、/chat/stream、/chat/state、/chat/history
    │   │   ├── deps.py                # 依赖注入：解析网关注入的身份头、写入请求上下文
    │   │   ├── design.py              # /design/category|flow|form 与 /design/state 接口
    │   │   ├── generation_quota.py    # 每日生成次数与并发租约（Redis Lua，0=不限制）
    │   │   ├── health.py              # /health、/health/models、Provider 就绪情况
    │   │   └── webhook.py             # Langfuse 实验回调 webhook
    │   ├── config/
    │   │   ├── settings.py            # .env 唯一配置入口（模型、Redis、灰度、压缩、校验、评估等）
    │   │   └── llm_task.py            # 提示词任务枚举 Task 与角色 / 任务映射
    │   ├── core/
    │   │   ├── auth.py                # TokenUser 身份模型
    │   │   ├── auth_context.py        # 请求级 auth token / 当前用户上下文
    │   │   ├── error_constants.py     # 错误码常量
    │   │   └── exceptions.py          # 业务异常、统一错误响应、异常处理器
    │   ├── domain/
    │   │   ├── design_models.py       # 结构化输出模型：FlowNode / FlowEdge、FormWidget、各操作
    │   │   └── dto/                   # 接口请求/响应 DTO：chat_request、design_request、response
    │   ├── graph/                     # LangGraph 编排
    │   │   ├── design_graph.py        # 设计工作流：prepare → generate → review → finalize + 会话锁 + SSE
    │   │   ├── chat_graph.py          # 普通对话工作流（同步 / 逐 token 流式）
    │   │   ├── state.py               # 图状态 AppState 定义
    │   │   └── nodes/
    │   │       ├── base.py            # 节点处理器注册与统一错误包装
    │   │       ├── prepare.py         # 预处理：校验参数、反解析并归一化设计基线
    │   │       ├── generate.py        # 意图识别 + 历史压缩 + ReAct 生成 + 增量操作物化
    │   │       ├── review.py          # 按表 A 选校验管线，组装重试反馈 / 追问
    │   │       ├── finalize.py        # 生成 BPMN / VForm3 产物、变更摘要、手动提示
    │   │       └── chat.py            # 普通对话节点
    │   ├── design/                    # 设计领域核心
    │   │   ├── design_specs.py        # 表 A：4 种设计的能力注册表（task/schema/tools/validators/lookups）
    │   │   ├── generation.py          # 两段式 ReAct 生成器 + 结构化输出语义重试
    │   │   ├── intent.py              # 设计意图识别（design / clarification / rollback）
    │   │   ├── history.py             # 多轮历史压缩（LLM 摘要或纯裁剪）
    │   │   ├── operations.py          # 增量操作应用器（flow / form / category / basic）
    │   │   ├── change_report.py       # 变更摘要 message / change_details 生成
    │   │   ├── error_messages.py      # 校验失败提示的业务化映射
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
    │   │   │   └── widget_tree.py     # 表单组件树遍历（含容器嵌套）
    │   │   ├── bpmn/
    │   │   │   ├── generator.py       # 节点/连线 → BPMN 2.0 XML（含 BPMNDI 分层布局）
    │   │   │   ├── merge.py           # 增量合并时保留原 BPMN 元数据、扩展与布局
    │   │   │   └── parser.py          # BPMN XML → 扁平 nodes/edges 基线
    │   │   └── validators/            # 校验器集中按域分层
    │   │       ├── base.py            # Validator 基类、ValidationError/Result/Context、manual_hints
    │   │       ├── pipeline.py        # 顺序执行 + 死循环检测
    │   │       ├── baseline.py        # 增量修改基线保留（flow_model / form）
    │   │       ├── category.py        # 流程分类校验（CAT_C*）+ 分类编码解析
    │   │       ├── flow_basic.py      # 流程基本信息校验（FLOW_B*）
    │   │       ├── flow/
    │   │       │   ├── graph.py       # 节点 + 连线结构校验（NODE_N* / EDGE_E*）
    │   │       │   └── bpmn_xml.py    # BPMN XML 物化 + XML 校验（BPMN_V*）
    │   │       └── form/
    │   │           ├── field.py       # 字段业务规则 + 属性/表单设置校验（FORM_FF*）
    │   │           └── vform3.py      # VForm3 文档生成可序列化校验（VFORM_V*）
    │   ├── integrations/              # 业务后端 HTTP 客户端（已扁平化）
    │   │   ├── client.py              # 通用后端 HTTP 客户端与错误处理
    │   │   ├── categories.py          # 流程分类查询
    │   │   ├── forms.py               # 表单查询
    │   │   ├── roles.py               # 角色查询
    │   │   ├── flow_models.py         # 流程模型查询
    │   │   └── request_cache.py       # 请求级查询缓存
    │   ├── llm/runtime.py             # 统一模型运行时：Provider 过滤、降级、流式安全
    │   ├── evaluation/
    │   │   ├── datasets.py            # 评测数据集定义与值解码
    │   │   └── runner.py              # 逐条执行、多轮推进并上报 Langfuse
    │   ├── infra/
    │   │   ├── nacos.py               # Nacos 注册 / 注销
    │   │   ├── observability.py       # Langfuse 追踪与模型尝试观测
    │   │   ├── checkpoint/redis.py    # Redis checkpoint 存储、裁剪、会话列表
    │   │   └── logger/                # 日志配置、trace/request context、装饰器
    │   └── prompts/                   # Markdown 提示词与 versions.json 灰度配置
    │       ├── builder.py             # 分层组装角色 + 任务 + skill + 能力表清单 + 公共约束
    │       ├── loader.py              # Markdown 加载/渲染/版本分桶/强制覆盖
    │       └── roles/ tasks/ skills/ shared/ tools/ agents/  # 提示词正文
    ├── tests/
    │   ├── conftest.py                # 测试环境变量、Redis / TestClient fixture
    │   ├── unit/                      # 单元测试（按 app 模块同构分包）
    │   │   ├── api/                   # 路由、SSE、额度、webhook
    │   │   ├── config/                # settings 配置
    │   │   ├── domain/                # 结构化模型与 DTO
    │   │   ├── design/                # 意图、操作、变更摘要、能力表、表 A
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

## 常用验证命令

```bash
cd flowmind-ai-flow/ai-service

# 代码格式化 + Lint
ruff check --fix && ruff format

# 单元 + 集成测试（pyproject 默认 testpaths 指向 tests/system，需显式传目录）
pytest tests/unit/ tests/integration/

# 系统测试（依赖 Redis 等外部环境）
pytest tests/system/

# 页面级 E2E（打线上演示站，默认跳过登录或显式传密码）
FLOWMIND_E2E_PASSWORD=<password> pytest tests/e2e -q
```

## 核心 API

| 端点 | 方法 | 说明 |
| --- | --- | --- |
| `/design/category` | POST | AI 设计流程分类（SSE：进度 + done） |
| `/design/flow` | POST | AI 设计流程（`mode=basic` 为基本信息，`mode=design` 为流程模型） |
| `/design/form` | POST | AI 设计表单（SSE） |
| `/design/state/{type}` | DELETE | 删除设计会话（含 Redis checkpoint） |
| `/design/state/{type}/rollback` | POST | 把会话历史裁剪到指定条数（版本覆盖时丢弃旧分支对话） |
| `/chat` | POST | 对话接口（一次性返回） |
| `/chat/stream` | POST | 对话接口（SSE：`meta` → `delta` → `done`） |
| `/chat/state/{thread_id}` | GET / DELETE | 读取或删除单个对话状态 |
| `/chat/state/batch-delete` | POST | 批量删除对话状态 |
| `/chat/history` | GET | 当前用户的对话历史列表 |
| `/health` `/health/models` `/health/ready` | GET | 健康检查、可用 Provider 列表与就绪探针 |
| `/webhooks/experiment` | POST | Langfuse 实验回调入口（容器网络内部使用） |

设计接口的最终 `done` 事件载荷示例：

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
    {"action": "add", "label": "新增 1 个节点", "detail": "财务复核"}
  ],
  "operations": [{"op": "add_node", "node": {"id": "finance_review"}}],
  "operation_count": 1,
  "validation": {"passed": true, "errors": [], "manual_hints": []},
  "trace_id": "..."
}
```

`status` 三态语义：

- `ready`：候选结果已通过校验，前端展示预览并等待用户「应用变更」；**不会自动覆盖当前设计**。
- `needs_input`：需要用户补充或确认（`message` + `choices`），不携带草稿。
- `error`：生成或校验失败，不携带可覆盖草稿；`retryable` 表示是否值得重试。

## 其他配置

所有功能开关统一由 `.env` 管理，业务模块只读取 `app/config/settings.py` 的类型化配置，不直接读环境变量。常用项：

| 配置 | 作用 |
| --- | --- |
| `LLM_PROVIDERS` / `LLM_PRIORITY` / `FALLBACK_ENABLED` / `FALLBACK_MAX_RETRIES` | Provider 列表、优先级与运行时降级预算 |
| `PROMPT_ROLLOUT_ENABLED` / `PROMPT_VERSION_OVERRIDES` | 提示词灰度开关与强制版本覆盖 |
| `COMPRESS_MAX_MESSAGES` / `COMPRESS_KEEP_RECENT` / `COMPRESS_ENABLE_LLM_SUMMARY` | 多轮历史压缩阈值与摘要开关 |
| `REVIEW_MAX_RETRY_COUNT` / `STRUCTURED_MAX_RETRY_COUNT` | 校验重试与结构化生成重试预算 |
| `AI_QUOTA_DAILY` / `AI_QUOTA_CONCURRENT` | 按用户每日生成次数与并发任务数，`0` 表示不限制 |
| `LANGFUSE_TRACING_ENABLED` / `NACOS_ENABLED` | Langfuse 追踪与 Nacos 注册开关 |

---

**文档更新日期**: 2026-12-24