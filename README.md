# FlowMind

![FlowMind：AI 辅助工作流设计，基于 Spring Cloud、Flowable 和 LangGraph](./assets/diagrams/flowmind-readme-cover.svg)

FlowMind 是一个 **AI 辅助审批设计系统**。业务人员可以用自然语言生成可编辑的表单和 BPMN 审批流程模型，在设计器里预览、调整，确认后再发布。发布后的审批由 Flowable 执行。

**[打开在线演示 ↗](https://flowmind.dpdns.org/)** · [看演示图](#演示图) · [系统架构](#系统架构) · [快速开始](#快速开始) · [English](./README_EN.md)

## 在线演示

登录页已预填演示账号（`admin / admin`）。演示站共用示例数据，请勿录入真实个人信息或业务资料。

- **[体验 AI 表单](https://flowmind.dpdns.org/process/form?demo=ai-form)**：登录后会打开表单设计器，并自动发送一个两字段的请假示例。可以先看变更预览，再决定是否应用。
- **[浏览后台首页](https://flowmind.dpdns.org/index)**：从员工请假示例了解表单、流程模型和发布之间的关系。
- **[体验 OA 工作台](https://flowmind.dpdns.org/oa/workplace)**：发起请假、报销或采购申请，也可以打开示例查看待办和审批记录。

## 演示图

<a name="3-表单设计"></a>

### 表单设计

用对话生成表单字段，应用前先看变更，应用后仍可编辑字段、校验和布局。

[![FlowMind 表单设计与变更预览](./assets/demos/ai-form-design.png)](./assets/demos/ai-form-design.png)

<a name="4-流程设计"></a>

### 流程模型设计

用自然语言描述审批人、条件和分支，生成可编辑的 BPMN 流程模型，再到画布修改节点和表单绑定。

[![FlowMind 流程模型设计与变更预览](./assets/demos/ai-flow-design.png)](./assets/demos/ai-flow-design.png)

<details>
<summary>查看更多截图：流程分类、基本信息、OA 工作台和流程管理</summary>

#### 流程分类设计

根据业务主题生成分类名称、编码和说明，并在应用前展示字段变更。

<p align="center">
  <img src="./assets/demos/ai-category-design.png" alt="AI 流程分类设计" width="960" />
</p>

#### 基本信息生成

输入业务描述后，AI 自动整理流程分类、名称和标识等基础信息，减少重复录入。

<p align="center">
  <img src="./assets/demos/ai-basic-info-design.png" alt="AI 生成流程基本信息" width="960" />
</p>

#### OA 工作台

<table>
    <tr>
        <td><img src="./flowmind-ui/src/assets/images/README/工作台.png" alt="工作台" width="100%"/><br/><div align="center">工作台</div></td>
        <td><img src="./flowmind-ui/src/assets/images/README/流程发起.png" alt="流程发起" width="100%"/><br/><div align="center">流程发起</div></td>
    </tr>
    <tr>
        <td><img src="./flowmind-ui/src/assets/images/README/审批中心待办事项.png" alt="审批中心" width="100%"/><br/><div align="center">审批中心</div></td>
        <td><img src="./flowmind-ui/src/assets/images/README/我的流程.png" alt="我的流程" width="100%"/><br/><div align="center">我的流程</div></td>
    </tr>
    <tr>
        <td><img src="./flowmind-ui/src/assets/images/README/草稿箱.png" alt="草稿箱" width="100%"/><br/><div align="center">草稿箱</div></td>
        <td><img src="./flowmind-ui/src/assets/images/README/个人信息.png" alt="个人信息" width="100%"/><br/><div align="center">个人信息</div></td>
    </tr>
</table>

#### 流程管理

后台管理端提供流程分类、模型设计、部署发布和表单维护能力。

<table>
    <tr>
        <td><img src="./flowmind-ui/src/assets/images/README/流程分类.png" alt="流程分类" width="100%"/><br/><div align="center">流程分类</div></td>
        <td><img src="./flowmind-ui/src/assets/images/README/流程设计.png" alt="流程设计" width="100%"/><br/><div align="center">流程设计</div></td>
    </tr>
    <tr>
        <td><img src="./flowmind-ui/src/assets/images/README/流程部署.png" alt="流程部署" width="100%"/><br/><div align="center">流程部署</div></td>
        <td><img src="./flowmind-ui/src/assets/images/README/表单编辑.png" alt="表单编辑" width="100%"/><br/><div align="center">表单编辑</div></td>
    </tr>
</table>

</details>

## 核心特性

| 能力 | 用途 |
| --- | --- |
| **对话式设计** | 从自然语言生成分类、表单和 BPMN 2.0 流程模型，在提交前预览变更 |
| **Agent 工具调用** | 查询现有分类、角色、表单和模型；信息不全时追问，生成后校验结构化结果 |
| **多轮编辑** | 保存对话历史，支持继续或删除对话，也可跳回对应设计页面 |
| **审批工作台** | 统一查看待办、已办、待签收和我发起的流程；支持申请草稿及审批轨迹 |

## 系统架构

![FlowMind 系统架构](./assets/diagrams/flowmind-architecture-current.png)

| 子项目 | 技术栈 | 职责 |
| --- | --- | --- |
| [flowmind-ui](./flowmind-ui/README.md) | Vue 3 · Element Plus · BPMN-JS | 表单设计器、流程画布和审批工作台 |
| [flowmind-cloud](./flowmind-cloud/README.md) | Spring Boot · Spring Cloud · Flowable | Java 业务服务、模型发布与审批执行 |
| [flowmind-ai-flow](./flowmind-ai-flow/README.md) | FastAPI · LangChain · LangGraph | 意图识别、工具调用、表单和流程模型生成 |

项目基于 **RuoYi-Cloud**，使用 Nacos 做服务注册、MySQL 存储业务数据、Redis 保存会话状态。

## 快速开始

### 生产环境（Docker 一键启动）

一键构建：Java 后端 + 前端，并复制构建产物到 Docker 目录：

```bash
bin\build.bat
```

构建产物：

- Java JAR → `docker/cloud/ruoyi/*/jar/`
- 前端 dist → `docker/cloud/nginx/html/dist/`

启动：

```bash
cd docker\flowmind
docker compose -f docker-compose.prod.yml up -d --build
```

该命令启动前端、Java 微服务、AI 服务、MySQL、Redis 和 Nacos，默认入口为 http://localhost:18088。Sentinel 与 Langfuse 均按需单独启动：

从开发环境切换到生产环境前，先执行 `docker compose down --remove-orphans`，避免 Vite 与 Nginx 同时占用 18088。

```bash
# 可选：Sentinel
docker compose --profile sentinel up -d flowmind-sentinel

# 可选：独立 Langfuse（复用 FlowMind 网络和原有独立数据卷）
docker compose -f docker-compose.langfuse.yml up -d
```

### 开发环境（Docker，支持热更新）

默认 Compose 只启动 AI 功能所需的开发链路：MySQL、Redis、Nacos、Gateway、Auth、System、Flowable、Vite 前端、AI 服务和内网 Webhook 代理。

```bash
cd docker\flowmind
docker compose up -d --remove-orphans
```

也可以在仓库根目录运行 `bin\start.bat`。开发入口仍为 http://localhost:18088。

`--remove-orphans` 会清理之前由生产 Compose 创建的容器。开发和生产都由 Nginx 占用宿主机 18088，但使用各自的 Compose 配置；日志中的 `/docker-entrypoint.sh: Configuration complete` 表示 Nginx 配置成功。

前端源码挂载到 Node 22 容器，由 Vite 自动热更新；AI 的 `app/` 挂载到容器，由 Uvicorn `--reload` 自动重载。Java 服务未引入 DevTools，修改后仍需重新打包并重启对应容器。File、Gen、Job、Monitor、Langfuse 与 Sentinel 不会默认启动。

### 宿主机开发（可选）

需要单独调试某个进程时，也可以在宿主机手动启动 AI：

```bash
cd flowmind-ai-flow/ai-service
poetry install
poetry run uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

> 注意：AI 服务强依赖 Nacos 注册，需先启动 Docker 容器（`bin/start.bat` 已按序处理）。

## 服务端口

开发 Docker 的浏览器入口从宿主机 18088 进入 Nginx，再转发到 Vite 容器 88；直接在宿主机运行 Vite 时才使用 88。

| 服务                 | 端口                     | 访问地址                            |
| -------------------- | ------------------------ | ----------------------------------- |
| 前端（开发 Docker）  | 18088（Nginx → 容器 88） | http://localhost:18088              |
| 前端（宿主机 Vite）  | 88                       | http://localhost:88                 |
| 前端（生产 Nginx）   | 18088                    | http://localhost:18088              |
| API 网关（Gateway）  | 9001                     | http://localhost:9001               |
| Auth 认证            | 9002                     | —                                   |
| System 系统          | 9003                     | —                                   |
| Flowable 流程        | 9007                     | —                                   |
| AI 服务              | 8000（开发容器不发布宿主机端口） | http://localhost:8000               |
| Nacos（Docker 映射） | 18848 / 19090（容器内 8848/8080） | http://localhost:19090/nacos        |
| MySQL（Docker 映射） | 13306（容器内 3306）    | localhost:13306                     |
| Redis（Docker 映射） | 16379（容器内 6379）    | localhost:16379                     |
| Langfuse             | 13001（容器内 3000）    | http://localhost:13001              |

> Gen 9004、Job 9005、File 9006 仅属于生产 Compose 的可选微服务；开发 Compose 不声明这些服务。独立 Langfuse 使用 `docker-compose.langfuse.yml`。
>
> 开发环境浏览器统一通过 Nginx 入口访问 Vite 和 Gateway；Langfuse Remote Experiment 使用标准 HTTP 80 端口访问 Docker 内网服务
> `http://flowmind-webhook/webhooks/experiment`。`flowmind-webhook` 不映射宿主机端口，Webhook 不对外暴露。

## 项目仓库

[GitHub](https://github.com/Moonlight168/flowmind) · [Gitee](https://gitee.com/wish168/flowmind)

基于 [RuoYi-Cloud](https://gitee.com/y_project/RuoYi-Cloud) 扩展开发，遵循 [MIT License](./LICENSE)。

