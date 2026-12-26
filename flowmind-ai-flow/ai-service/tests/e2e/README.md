# tests/e2e —— 页面级自动化测试（Playwright）

在真实浏览器里对线上演示站 **`https://flowmind.dpdns.org`** 点按钮，验证"用户看到的东西"对不对。
断言分三类：元素在不在、文案对不对、以及**AI 回复里有没有漏内部术语**。

层内约定：已知缺陷一律 `pytest.mark.xfail(strict=False, reason="缺陷编号")`，
这样 CI 不会因为线上旧问题常年飘红；缺陷修好后该用例变 `xpassed`，提示摘标记。

## 覆盖的页面与按钮

### `test_smoke_ui.py` —— 骨架与可发现性
| 用例 | 点的东西 | 断言 |
| --- | --- | --- |
| `test_login_page_reachable` | `/index` 登录页 | 账号/密码/登录控件在位 |
| `test_model_list_shows_demo_models` | `/process/model` | 3 条演示模型渲染出来 |
| `test_form_list_shows_rows` | `/process/form` | 列表有数据行（不是空态） |
| `test_model_list_does_not_flash_empty_state` | 列表首屏 | 加载中不得出现「暂无数据」（B8，xfail） |
| `test_unknown_route_shows_404` | `/process/model/design/{不存在}` | 应有提示而非白屏（E5，xfail） |
| `test_operation_icons_have_accessible_name` | 行内 5 个操作图标 | 图标应有 `title`/`aria-label`（E3，xfail） |

### `test_form_ai_ui.py` —— 表单设计 AI
| 用例 | 点的东西 | 断言 |
| --- | --- | --- |
| `test_ai_form_generates_and_applies` | 「新增」→「AI 设计」→ 需求框 →「发送消息」→「变更预览」→「应用变更」 | 画布出现「申请人」「请假事由」两个字段 |
| `test_ai_form_reply_has_no_internal_terms` | 同上，需求为「帮我做个表单」 | 回复不含 `form_key` / `search_forms` / `校验` 等内部词（D1/D3） |
| `test_ai_form_empty_input_asks_back` | 空输入直接点「发送消息」 | 应反问，不应报错（对应接口层 2.8s/4.3s 实测） |
| `test_ai_form_off_topic_is_redirected` | 输入「今天广州天气怎么样？顺便帮我写个周报」 | 应声明能力边界并回到表单（D 类） |
| `test_ai_form_incremental_add_field` | 第 2 轮追加「请假天数」，不应用直接追加 | diff 文案只报「新增 1 个字段」 |
| `test_required_switch_off_removes_star` | 字段属性里的「必填字段」开关由开→关 | 画布标签不再带 `*`，且无「字段值不可为空」（C4，xfail） |

### `test_flow_ai_ui.py` —— 流程模型 AI
| 用例 | 点的东西 | 断言 |
| --- | --- | --- |
| `test_model_create_without_category_gives_visible_feedback` | 「新增」→ 不选流程分类 →「确定」 | 必须有可见提示（E2，用 xfail 反向验证） |
| `test_model_default_name_is_readable` | 添加模型对话框的「模型名称」默认值 | 不应是 `业务流程_1798042162283`（E1，xfail） |
| `test_demo_flow_default_prompt_is_clean` | `/process/model?demo=ai-flow` 自动发出的默认需求 | 回复不含 `form_key` 等内部词（D1，xfail） |
| `test_demo_flow_generates_three_nodes` | 演示入口 → 补一句办理人 →「发送消息」 | 出现「变更预览」，画布含「主管审批」 |
| `test_ai_basic_info_generates_classification` | 添加模型对话框内「AI 设计」 | 一句需求产出名称/分类/描述预览 |

### `test_assistant_ui.py` —— 通用助手与分类 AI
| 用例 | 点的东西 | 断言 |
| --- | --- | --- |
| `test_assistant_opens_and_replies` | 右下角悬浮球 → 输入框 → Enter | 有实质回复（正文长度 > 50） |
| `test_assistant_keeps_context_across_turns` | 连续两轮，第 2 轮补「5000 元 + 总经理」 | 第 2 轮承接上文并采纳新条件（多轮上下文） |
| `test_category_ai_generates_preview` | `/process/category`→「新增」→「AI 设计」→ 发送 | 出现「变更预览」 |

## 目录内容

```
tests/e2e/
├── conftest.py            # 浏览器/browser context/page fixture、登录、失败截图
├── helpers.py             # 页面动作封装 + 内部术语词表 + 等待 AI 终态
├── test_smoke_ui.py
├── test_form_ai_ui.py
├── test_flow_ai_ui.py
├── test_assistant_ui.py
└── artifacts/             # 失败截图（自动创建，勿提交）
```

## 运行

```bash
cd flowmind-ai-flow/ai-service
playwright install chromium                  # 首次

export FLOWMIND_E2E_TOKEN=<Admin-Token>      # 从浏览器 document.cookie 取；不设则走账密登录
pytest tests/e2e -q                          # 全部
pytest tests/e2e/test_form_ai_ui.py -q       # 单个页面
FLOWMIND_E2E_HEADLESS=0 pytest tests/e2e -q  # 有头调试，看得见点哪儿
```

依赖缺失（没装 playwright）时整个目录自动 skip，不会污染其他层的测试结果。

## 断言口径与已知坑

- **等 AI 终态**：统一走 `helpers.wait_ai_result()`，默认上限 120s（UI 上单轮实测 20–45s，接口层 6–10s，慢的是前端往返）。
- **内部术语词表**：`helpers.INTERNAL_TERMS`，新增内部词只需加一项，所有用例自动生效。
- **悬浮助手定位**：它没有 id、没有文字、AX 里也没名字，`helpers.open_assistant()` 用「固定定位 + 视口右下 + 小尺寸」找元素，样式大改时只改这一处。
- **按钮文案带空格**：Element Plus 的中文按钮实际文本常是「确 定」「保 存」，`get_by_role(name=)` 需按真实文案写。
- **数据清理**：涉及新建表单/流程的用例在末尾删除测试数据，保证演示环境仍是 3 模型 / 5 表单 / 4 分类的基线。
