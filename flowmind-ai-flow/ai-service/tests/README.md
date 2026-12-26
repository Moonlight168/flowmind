# tests/ —— 服务端测试全景

四层，从"函数对不对"到"用户在页面上点得动吗"，越往下越慢、越靠近真实环境。
每层都可以单独跑，也可以一条命令跑全套并生成 md 报告（见文末）。

| 层 | 目录 | 跑起来需要 | 主要测什么 |
| --- | --- | --- | --- |
| 单元 | `unit/` | 无外部依赖 | 纯函数与模块边界：BPMN 解析/布局/校验、VForm3 转换、widget 树、结构化生成、SSE 桥接、意图识别、提示词版本、鉴权依赖、配额、变更报告 |
| 系统 | `system/` | 真实模型 + Redis | 设计工作流端到端（LangGraph 真实跑）、模型实例管理 |
| 集成 | `integration/` | 后端服务 + Redis | 设计链路：接口 → 工作流 → 落库 |
| 页面 | `e2e/` | Playwright + 线上站 | 浏览器里点按钮：登录、列表、四个 AI 设计入口、多轮对话、异常提示 |

## 页面级（e2e）覆盖的按钮

`e2e/` 直接对 `https://flowmind.dpdns.org` 操作，覆盖用户真正会点的东西：

- **登录页**：账号、密码、「登录」（也可用 `FLOWMIND_E2E_TOKEN` 注入 `Admin-Token` Cookie 跳过登录）。
- **流程模型列表**（`/process/model`）：「新增」、行内 5 个操作图标（编辑 / 删除 / 流程图 / 部署 / 权限）、分页与空态。
- **添加模型对话框**：模型标识、模型名称（含默认名）、**流程分类**下拉、「AI 设计」、确定 / 取消。
- **流程设计器**：画布节点、AI 面板的需求输入框、「发送消息」、「变更预览」、「应用变更」/「放弃」、版本回退。
- **表单配置**（`/process/form`）：「新增」→ 表单设计器、字段画布、字段属性面板（**必填字段**开关）、「保存」与保存对话框。
- **表单设计器 AI 面板**：需求输入框、「发送消息」、「变更预览」、「应用变更」/「放弃」。
- **流程分类**（`/process/category`）：「新增」→「AI 设计」→ 需求输入 → 预览。
- **右下角悬浮 AI 助手**：悬浮球、输入框（Enter 发送）、新建对话、历史对话。
- **异常路径**：未命中路由 `/process/model/design/{id}`、未选必填项点确定、空输入提交、越界提问。

已知缺陷用 `pytest.mark.xfail(strict=False, reason="B8/E5/...")` 标注，跑出来是 `xfailed` 而不是红一片；
缺陷修好后 xfail 会变成 `xpassed`，正好提醒把标记摘掉。

## 怎么跑

```bash
cd flowmind-ai-flow/ai-service

# 单元（最快，日常改代码就跑这个）
pytest tests/unit -q

# 系统 / 集成（需要 Redis 与模型凭据）
pytest tests/system -q
pytest tests/integration -q

# 页面级：默认跑线上站，headless
export FLOWMIND_E2E_TOKEN=<从浏览器 document.cookie 取 Admin-Token>   # 或给账号密码
pytest tests/e2e -q

# 只跑某一个页面
pytest tests/e2e/test_form_ai_ui.py -q
```

页面级环境变量：

| 变量 | 作用 |
| --- | --- |
| `FLOWMIND_E2E_BASE_URL` | 目标站点，默认 `https://flowmind.dpdns.org` |
| `FLOWMIND_E2E_TOKEN` | 直接注入 `Admin-Token` Cookie，优先于账密登录 |
| `FLOWMIND_E2E_USER` / `FLOWMIND_E2E_PASSWORD` | 账密登录（默认用户 `admin`） |
| `FLOWMIND_E2E_HEADLESS` | `1` 无头（默认），`0` 有头调试 |

首次使用页面级测试需装浏览器：`playwright install chromium`。

## 每次跑完出报告

```bash
python scripts/run_test_suite.py                    # 全部层 + 接口冒烟
python scripts/run_test_suite.py --layer pytest     # 只跑 pytest
python scripts/run_test_suite.py --layer api        # 只跑接口用例（含异常与压测）
python scripts/run_test_suite.py --layer evals      # 只跑 agent 评测
```

报告写到 `docs/test-reports/TEST_REPORT_<时间戳>.md`，包含：环境信息、每层通过/失败/跳过数、
失败用例 ID 与错误摘要、接口层每条用例的耗时与终态、以及本次新增/变化的问题清单。
失败截图表在 `tests/e2e/artifacts/`（`pytest` 的失败钩子自动落图，按用例名命名）。

## 约定

- 测试产生的临时数据（新建的表单/流程/分类）必须在用例内清理，不留脏数据到演示环境。
- 浏览器与本地服务用完必须关闭（`conftest.py` 里 session 级 fixture 负责）。
- 新增页面级用例优先补"用户真会做的动作"，不要为了覆盖率去点装饰性元素。
- 每发现一个线上问题，先补一条能复现它的用例，再改 bug。
