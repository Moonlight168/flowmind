# AI 设计评测数据集（agent 侧）

这里测的是 **agent 本身**：把中文需求喂给四个 AI 设计窗口背后的 LangGraph 工作流，检查它对当前工具链、产品约束和对话上下文的理解，不替代组件/属性全量单测。

## 结构

四个 JSONL 文件对应四个设计窗口；文件只按窗口拆，不按单轮/多轮/异常/可靠性拆。用例类型写在 `case_type`：

| 文件 | 窗口 | Langfuse Dataset |
| --- | --- | --- |
| `category_design.jsonl` | 流程分类 | `flowmind-category-design-v1` |
| `basic_info_design.jsonl` | 流程基本信息 | `flowmind-basic-info-design-v1` |
| `form_design.jsonl` | 表单设计（VForm） | `flowmind-form-design-v1` |
| `flow_model_design.jsonl` | 流程模型（BPMN） | `flowmind-flow-model-design-v1` |

当前 24 条用例、70 轮对话：

| 窗口 | 条数 | 长会话 | single | exception | robustness |
| --- | ---: | ---: | ---: | ---: | ---: |
| category | 4 | 1（10 轮） | 1 | 2 | 0 |
| basic | 4 | 1（10 轮） | 0 | 3 | 0 |
| form | 9 | 1（13 轮） | 1 | 5 | 2 |
| flow | 7 | 1（14 轮） | 1 | 4 | 1 |

`case_type` 含义：

- `multi`：一条 10–14 轮长会话，连续做增删改查、上下文指代、缺信息追问后的补全、闲聊/越界不改产物；每个窗口只保留一条。
- `single`：单轮高复杂度基线，例如复杂布局表单、并行/排他网关流程。
- `exception`：空输入、缺信息、模糊指令、未知节点/字段/角色、越界请求、内部术语回归。
- `robustness`：超长输入、特殊字符/注入。

组件和属性的全量覆盖由 `tests/unit/design/` 里的注册表、VForm3 转换、BPMN 物化和校验器单测负责；评测集只抽样覆盖组件大类、属性族和模型判断风险。

## 数据格式

每行一条 JSON，字段由 `app/evaluation/datasets.py` 的 Pydantic 模型校验：

```json
{"id":"form-leave-long-session","case_type":"multi","source":"curated","turns":[{"user_input":"创建请假申请单，包含申请人和请假事由","expect":{"status":"ready","must_have":["申请人","请假事由"]}}],"tags":["long-session"]}
```

- `id`：`^[a-z0-9][a-z0-9-]*$`，全局唯一，兼作 Langfuse 的稳定用例 ID。
- `case_type`：`single` / `multi` / `exception` / `robustness`。
- `source`：`real_anonymized` 或 `curated`。
- `turns[]`：`user_input` 必填，`current_artifact` 可选，`expect` 必填。
- `expect` 字段：
  - `status`：`ready` 或 `needs_input`；返回 `error` 永远失败。
  - `must_have` / `must_not_have`：产物文本中必须出现 / 不能出现的字段名、节点名、名称、编码。
  - `reply_forbidden`：回复中禁止出现的内部术语；评测器还默认拦截 `form_key`、`search_forms`、`候选角色`、`validate`、`widgetList`、`bpmn_xml`。
  - `reply_contains`：只用于少量强提示，例如“手动设置”。
  - `unchanged`：该轮不允许修改产物，用于闲聊、越界和缺信息追问场景。

多轮执行时与本模块前端 `getDesignBaseline()` 对齐：下一轮请求基线会带上上一轮 `pending_entities.forms` / `pending_entities.category_name`，避免把待创建表单/分类丢失误判成模型问题。

## 判定口径

- 每轮按 `expect` 独立判定，任一断言失败时记录首个失败轮次和原因。
- `status=needs_input` 只有在期望追问时才算通过；缺信息却直接编造产物会失败。
- `case_pass` 要求每轮都有有效输出且全部期望通过。
- 评分由 Langfuse Code Evaluator `evals/evaluators/status_success.ts` 执行。

## 怎么跑

```bash
cd flowmind-ai-flow/ai-service
python scripts/upload_dataset.py              # 改了 jsonl 先同步到 Langfuse
python scripts/upload_evaluator.py            # 改了评测器后同步
python scripts/run_evaluation.py all          # 或 category / basic / form / flow
python scripts/run_evaluation.py form --case-type multi
python scripts/run_evaluation.py flow --case-id flow-no-assignee
```

需要环境变量 `FLOWMIND_AUTH_TOKEN` 与 Langfuse 密钥（`LANGFUSE_PUBLIC_KEY` / `LANGFUSE_SECRET_KEY` / `LANGFUSE_BASE_URL`）。

## 新增用例的约定

1. 只加能被机器判定的断言，不写“看起来不错”。
2. 同类单轮用例只留最复杂基线，其余并入长会话。
3. 异常用例优先来自真实缺陷；先复现再修。
4. `id` 用 `<窗口前缀>-<场景>`，前缀固定为 `category` / `basic` / `form` / `flow`。
5. 改完 jsonl 必须跑一次 `upload_dataset.py`，否则 Langfuse 还是旧数据。