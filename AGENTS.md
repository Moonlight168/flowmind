# AGENTS.md

FlowMind 智能流程审批系统 —— AI 助手的项目级约定（代码规范、命令、架构）。所有 AI 编程助手（含 Claude Code）均以本文件为准。

## 项目概述

FlowMind 是一个**智能流程审批系统**，采用微服务架构，包含三个主要子项目：

| 项目 | 技术栈 | 端口 | 职责 |
|------|--------|------|------|
| **flowmind-ai-flow**（`ai-service`） | FastAPI + LangChain + LangGraph | 8000 | AI 意图识别、流程设计、表单设计、审批意见生成 |
| **flowmind-cloud** | Spring Cloud + Flowable | 9001/9002/9003/9007（网关/认证/系统/Flowable） | 业务逻辑、Flowable 流程引擎、权限管理 |
| **flowmind-ui** | Vue 3 + TypeScript + Element Plus | 88（dev）/80（prod） | 用户界面、Flowable 流程设计器 |

### 服务通信架构

```
flowmind-ui (dev 88) → flowmind-cloud（网关 9001）→ Flowable 流程引擎
     │                        │
     └────────────────────────┴──→ flowmind-ai-flow (8000，SSE 流式推送进度/token)
```

## 快速定位

| 目录 | 内容 |
|---|---|
| `flowmind-ai-flow/ai-service` | Python AI 服务（FastAPI + LangGraph），核心：`app/graph/`（编排）、`app/design/`（设计领域）、`app/llm/`（模型运行时） |
| `flowmind-cloud` | Java 微服务（Spring Cloud + Flowable），核心：`ruoyi-modules/ruoyi-flowable` |
| `flowmind-ui` | Vue 3 前端，核心：`src/components/AiDesignDialog`、`src/components/ProcessDesigner` |
| `private/` | 个人文档：项目介绍、面试问答、superpowers 存档、毕业论文（均不进 git） |

## 常用命令

### AI 服务 (flowmind-ai-flow/ai-service)

```bash
cd flowmind-ai-flow/ai-service

# 安装依赖
poetry install

# 代码格式化 + Lint
ruff check --fix && ruff format

# 运行测试（注意：pyproject 默认 testpaths 指向不存在的 tests/system，请显式传目录）
pytest tests/unit/ tests/integration/

# 单个测试文件（示例）
pytest tests/unit/test_model_runtime.py -v

# Docker 环境（AI 服务 compose 位于仓库根 docker/ai-service）
cd docker/ai-service
docker-compose up -d --build
docker-compose logs -f ai-service
```

### Java 后端 (flowmind-cloud)

```bash
cd flowmind-cloud

# 构建（根目录构建所有模块）
mvn clean package -DskipTests

# 运行（单个模块）
mvn spring-boot:run -pl ruoyi-modules/ruoyi-system

# 运行测试
mvn test -pl ruoyi-modules/ruoyi-flowable
```

### 前端 (flowmind-ui)

```bash
cd flowmind-ui

# 安装依赖
yarn --registry=https://registry.npmmirror.com

# 开发
yarn dev          # 启动开发服务器
yarn build:stage  # 构建测试环境
yarn build:prod   # 构建生产环境

# 测试
yarn test              # Vitest 测试
yarn test:run          # 单次运行
yarn test:coverage     # 覆盖率报告
yarn test:e2e          # E2E 测试
```

## 架构设计

### AI 服务 (flowmind-ai-flow/ai-service)

**核心层级**：`api/` → `graph/` → `design/` → `llm/` / `integrations/` → `infra/`

- **graph/**: LangGraph 聊天和设计编排、节点与状态
- **design/**: ReAct 生成、意图、历史压缩、校验器和 BPMN/VForm3 确定性逻辑
- **llm/**: 统一模型运行时，处理 Provider 能力过滤、运行时降级和流式安全策略
- **prompts/**: Markdown 提示词、版本注册表与基于 thread_id 的稳定灰度分流；命中版本写入 Langfuse metadata
- **config/**（`app/config/settings.py`）: `.env` 配置唯一入口，统一承载模型降级、提示词灰度、Langfuse、压缩、校验、Nacos 与评估参数
- **core/**: JWT 认证解析与异常基类（`auth.py`/`auth_context.py`/`exceptions.py`）
- **integrations/backend/**: Java 后端分类、表单、角色和流程模型 HTTP 客户端
- **domain/**: `domain/dto/` 数据传输对象；`domain/design_models.py` 为结构化设计模型
- **evaluation/**: 按设计窗口加载数据集并执行真实链路评测（入口 `scripts/run_evaluation.py`）；Langfuse TypeScript 评估器校验输出和状态
- **infra/**: Redis checkpoint、日志、observability（Langfuse）与 Nacos 封装

**设计模式**：LangGraph 显式编排、统一模型运行时、外部 HTTP Client、确定性校验 Pipeline

### Java 后端 (flowmind-cloud)

**三层架构**：`Controller` → `Service` → `Mapper`

- `ruoyi-modules/ruoyi-flowable/`: Flowable 流程引擎封装（核心）
- `ruoyi-common/`: 公共模块（R、T、异常、日志）
- `ruoyi-gateway/`: Spring Cloud Gateway

**统一响应格式**：`R<T>` `{ code, msg, data }`

### 前端 (flowmind-ui)

- `src/api/workflow/`: 流程相关 API
- `src/views/workflow/`: 流程管理页面
- `src/components/`: 通用组件（含 Flowable 流程设计器）
- `src/package/`: BPMN-JS 流程设计器面板

## 代码规范

### Python (flowmind-ai-flow/ai-service)

#### 导入规范
- **禁止使用延迟导入（lazy import）**，所有 import 必须放在文件顶部
- 异常情况：使用 `__getattr__` 或 property getter 的特殊懒加载除外（如 `settings.debug`、`prompts` 模块导出）
- 循环依赖解决方案：创建子模块的 `__init__.py` 导出，打破导入链

- 命名：模块 snake_case，类 PascalCase，函数 snake_case，常量 SNAKE_CASE
- **类型注解强制**，函数 ≤30 行，类 ≤500 行
- 日志用 `from app.infra.logger import logger`，禁止 print
- 异常处理：捕获具体异常，**禁止 `except Exception`**
- 文件头注释块（必须）

### Java (flowmind-cloud)

- 类 PascalCase，方法/变量 camelCase，常量 SNAKE_CASE
- 文件头注释块
- 统一响应 `R.ok()` / `R.fail()`
- 异常处理：抛出 ServiceException，**禁止捕获通用 Exception**
- 日志 `log.info/warn/error`

### TypeScript/Vue (flowmind-ui)

- 组件 PascalCase，组合式函数 use 前缀，类型/接口 PascalCase
- 组件结构：`template` → `script setup` → `style`
- API 响应处理：检查 code === 200，抛出 Error

## Git 提交规范

**提交信息必须使用中文**，格式：

```
<类型>: <中文描述>

<可选正文>
```

类型：feat、fix、refactor、docs、test、chore、perf、ci

禁止添加 `Co-Authored-By` 署名。

## 分支与发布规范（重要）

- **禁止随意新建分支**：功能、修复、文档改动一律在 `dev` 分支上完成；不要为单次改动新建 `docs/*`、`feat/*`、`fix/*` 等临时分支
- 只保留四类分支：`main`（发布）、`dev`（开发主线）、`release/*`（版本快照）
- 确需试验性分支时，先在 `dev` 完成并推送，试验结束必须删除远程分支，不留残留
- **禁止直接向 `main` 推送**，合入 `main` 走 `release/*` 或明确的发布流程
- **改动必须同步到远程服务器的 dev 部署**：不能只改本地，交付前按下面顺序走完
  1. 本地自测通过（`yarn dev` 起前端，必要时用 Playwright 在手机视口验证）
  2. 提交并推送：`git push origin dev`
  3. 按 dev 发布流程更新远程服务器上部署的 dev 版本（构建 `flowmind-ui` 产物并发布到演示服务器）
  4. 打开 `https://flowmind.dpdns.org` 确认 dev 环境已是最新改动
- 发布到 `dev` 部署前必须确认没有把 `main` 上的未合并改动混入

## 测试与清理

- **打开测试用的浏览器窗口/标签页后必须关闭**：用 Playwright、Chrome DevTools MCP 等方式做页面验证，验证结束立即关闭对应页面，不把浏览器窗口留在用户机器上
- **为测试启动的服务必须全部关闭**：前端 `yarn dev` / `vite`、后端 Spring Boot 进程、AI 服务、Docker 容器、mock 服务、临时数据库等，验证完一律停掉，恢复到测试前的状态
- 结束前自查一遍：端口无残留监听、无遗留容器与后台进程，再汇报完成

## 环境配置

### 启动顺序

1. Docker Compose 基础环境（MySQL、Redis、Nacos）：`cd docker/cloud && docker-compose up -d`（或直接 `bin/start.bat`）
2. AI 服务：`cd docker/ai-service && docker-compose up -d`
3. Java 后端（本地开发）：`cd flowmind-cloud && bin/run-all.bat`，按 9001（Gateway）→9002（Auth）→9003（System）→9007（Flowable）启动
4. 前端：`cd flowmind-ui && yarn dev`（端口 88）

### 密钥管理

- 禁止硬编码，使用环境变量
- AI 服务配置：`flowmind-ai-flow/ai-service/.env`（从 `.env.example` 复制）

## 私人文档约定（重要）

`private/` 目录存放个人文档，**不进 git**（已在 `.gitignore`）：

- `private/项目介绍.md` —— 项目定位、架构、整体链路、关键技术点
- `private/面试问答.md` —— 口语化、简洁的面试题 + 必须答出的答案
- `private/superpowers/` —— 设计规格（`specs/`）与实施计划（`plans/`）存档
- `private/thesis/` —— 毕业论文（开题报告、论文正文）

**禁止在 `private/` 堆放临时产物（重要）：**

- 不要生成构建日志、测试日志、部署日志（`*-build.log`、`*-test.log`、`*-deploy.log` 等）
- 不要生成打包产物（`*.tgz`、`dist` 拷贝、jar 包目录、部署快照目录）
- 构建/测试/部署需要留存输出时，写到 `private/` 之外的工作目录或系统临时目录，用完即删
- `private/` 只保留长期有价值的文档（上面四类）

**规则：每次代码变更后，必须同步更新 `private/` 中对应的文档。**

- 架构 / 链路 / 技术点变化 → 更新 `项目介绍.md`
- 新增功能 / 改动（尤其是面试可能问到的）→ 更新 `面试问答.md`
- 任务进度或计划变化 → 更新 `private/superpowers/` 中对应的状态与记录
- 文档风格：项目介绍"让人一看就懂"；面试问答"口语化、简洁、真实面试题"
- 本次改动若只是修复 bug 不改变对外行为，可只更新关键设计表格，不必重写
