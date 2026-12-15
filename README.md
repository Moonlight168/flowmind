<p align="center">
	<img alt="logo" src="https://oscimg.oschina.net/oscnet/up-b99b286755aef70355a7084753f89cdb7c9.png">
</p>
<h1 align="center" style="margin: 30px 0 30px; font-weight: bold;">FlowMind</h1>
<h4 align="center">基于 RuoYi-Cloud + Flowable 的智能工作流管理系统</h4>
<p align="center">
  <strong>简体中文</strong> · <a href="./README_EN.md">English</a>
</p>
<p align="center">
	<a href="https://gitee.com/wish168/flowmind"><img src="https://img.shields.io/badge/FlowMind-v3.6.6-brightgreen.svg"></a>
	<a href="https://github.com/Moonlight168/flowmind"><img src="https://img.shields.io/github/stars/Moonlight168/flowmind?style=flat"></a>
	<a href="./LICENSE"><img src="https://img.shields.io/badge/license-MIT-blue.svg"></a>
</p>

## 在线演示

<p align="center">
  <a href="https://flowmind.dpdns.org/" target="_blank">
    <img src="https://img.shields.io/badge/%F0%9F%9A%80%20%E7%AB%8B%E5%8D%B3%E4%BD%93%E9%AA%8C%20FlowMind%20%E5%9C%A8%E7%BA%BF%E6%BC%94%E7%A4%BA-2563EB?style=for-the-badge" alt="🚀 立即体验 FlowMind 在线演示" height="44" />
  </a>
</p>

<p align="center">
  演示地址：<a href="https://flowmind.dpdns.org/"><b>https://flowmind.dpdns.org/</b></a>
</p>

| 🔑 演示账号 | 🔒 演示密码 |
| :---------: | :---------: |
|   `admin`   |   `admin`   |

> 演示站无需验证码，登录页已预填演示账号，点击「登录」即可进入后台首页。演示站使用共享示例数据，请勿填写真实个人信息或业务资料。

**快速入口**

| 入口 | 说明 |
| --- | --- |
| [🏠 进入后台首页](https://flowmind.dpdns.org/index) | 通过员工请假案例了解 AI 辅助设计、表单配置和流程建模，查看真实界面截图与系统架构图。 |
| [⚡ 快速体验 AI 表单](https://flowmind.dpdns.org/process/form?demo=ai-form) | 登录后打开新表单和 AI 聊天，自动发送两字段请假表单示例。可直接查看生成预览，确认后再应用或保存。 |
| [📋 进入 OA 工作台](https://flowmind.dpdns.org/oa/workplace) | 可以发起请假、费用报销和办公采购申请，也可以打开已有示例，体验待办审批并查看已办记录。 |

## 项目简介

FlowMind 是一款**智能流程审批系统**，集成 AI 能力实现智能意图识别、流程自动生成和审批意见智能推荐。系统采用微服务架构，包含三个主要子项目：

| 子项目                     | 技术栈                  | 端口    | 职责                            |
| -------------------------- | ----------------------- | ------- | ------------------------------- |
| **flowmind-ui**      | Vue 3 + Element Plus    | 18088（容器内 88/80） | 用户界面、AI 助手、审批中心     |
| **flowmind-cloud**   | Spring Cloud + Flowable | 9001-9007 | 业务逻辑、Flowable 流程引擎（网关 9001） |
| **flowmind-ai-flow** | FastAPI + LangGraph     | 8000    | AI 意图识别、流程设计、表单生成 |

## 系统架构

![FlowMind 系统架构](./assets/diagrams/flowmind-architecture-current.png)

> FlowMind 由 Vue 3 前端、Java 微服务和 FastAPI AI 服务协同组成，统一接入流程引擎与基础设施，支持从设计、部署到审批执行的完整链路。

## 技术栈

| 层级     | 技术                                                    |
| -------- | ------------------------------------------------------- |
| 前端     | Vue 3 / Element Plus / Vite / BPMN-JS / v-form-designer |
| 后端     | Spring Boot 3.x / Spring Cloud / Flowable 6.x / Nacos   |
| AI       | FastAPI / LangChain / LangGraph / Redis                 |
| 基础设施 | MySQL / Redis / Docker                                  |

## 演示图

### AI 设计闭环

FlowMind 将自然语言需求拆解为可执行的设计步骤。基本信息、表单字段、流程节点和运行配置都可以由 AI 协助生成，再由用户确认和调整。

#### 1. 流程分类设计

根据业务主题生成分类名称、编码和说明，并在应用前展示字段变更。

<p align="center">
  <img src="./assets/demos/ai-category-design.png" alt="AI 流程分类设计" width="960" />
</p>

#### 2. 基本信息生成

输入业务描述后，AI 自动整理流程分类、名称和标识等基础信息，减少重复录入。

<p align="center">
  <img src="./assets/demos/ai-basic-info-design.png" alt="AI 生成流程基本信息" width="960" />
</p>

#### 3. 表单设计

根据业务描述生成可编辑表单，字段、校验和布局仍可在表单设计器中继续调整。

<p align="center">
  <img src="./assets/demos/ai-form-design.png" alt="AI 表单设计与变更预览" width="960" />
</p>

#### 4. 流程设计

用自然语言描述审批路径，AI 生成 BPMN 节点、审批人、表单绑定等配置，并在画布中继续编辑。

<p align="center">
  <img src="./assets/demos/ai-flow-design.png" alt="AI 流程设计与变更预览" width="960" />
</p>

### OA 工作台

<table>
    <tr>
        <td><img src="./flowmind-ui/src/assets/images/README/工作台.png" alt="工作台" width="100%"/><br/><div style="text-align: center;">工作台</div></td>
        <td><img src="./flowmind-ui/src/assets/images/README/流程发起.png" alt="流程发起" width="100%"/><br/><div style="text-align: center;">流程发起</div></td>
    </tr>
    <tr>
        <td><img src="./flowmind-ui/src/assets/images/README/审批中心待办事项.png" alt="审批中心" width="100%"/><br/><div style="text-align: center;">审批中心</div></td>
        <td><img src="./flowmind-ui/src/assets/images/README/我的流程.png" alt="我的流程" width="100%"/><br/><div style="text-align: center;">我的流程</div></td>
    </tr>
    <tr>
        <td><img src="./flowmind-ui/src/assets/images/README/草稿箱.png" alt="草稿箱" width="100%"/><br/><div style="text-align: center;">草稿箱</div></td>
        <td><img src="./flowmind-ui/src/assets/images/README/个人信息.png" alt="个人信息" width="100%"/><br/><div style="text-align: center;">个人信息</div></td>
    </tr>
</table>

### 流程管理

后台管理端提供流程分类、模型设计、部署发布和表单维护能力。

<table>
    <tr>
        <td><img src="./flowmind-ui/src/assets/images/README/流程分类.png" alt="流程分类" width="100%"/><br/><div style="text-align: center;">流程分类</div></td>
        <td><img src="./flowmind-ui/src/assets/images/README/流程设计.png" alt="流程设计" width="100%"/><br/><div style="text-align: center;">流程设计</div></td>
    </tr>
    <tr>
        <td><img src="./flowmind-ui/src/assets/images/README/流程部署.png" alt="流程部署" width="100%"/><br/><div style="text-align: center;">流程部署</div></td>
        <td><img src="./flowmind-ui/src/assets/images/README/表单编辑.png" alt="表单编辑" width="100%"/><br/><div style="text-align: center;">表单编辑</div></td>
    </tr>
</table>

## 核心特性

### AI 智能设计

通过自然语言描述，自动生成流程分类、BPMN 流程结构和用户表单：

| 功能                  | 说明                                          |
| --------------------- | --------------------------------------------- |
| **AI 设计分类** | 自然语言描述 → 自动生成流程分类              |
| **AI 设计流程** | 业务需求描述 → 自动生成 BPMN 2.0 流程        |
| **AI 设计表单** | 表单内容描述 → 自动生成 v-form-designer 表单 |
| **ReAct 模式** | 基于 ReAct 架构的智能 Agent，支持多轮追问     |
| **追问优化**    | AI 主动询问细节，持续优化设计结果直到满意    |

### ReAct 模式 Agent

- **智能推理**：分析用户意图并规划执行步骤
- **工具调用**：查询实际分类、表单、角色和模型后生成变更
- **追问机制**：主动询问缺失信息，逐步完善设计
- **结果验证**：在应用前校验结构化操作和生成结果

### 全局 AI 助手

- 对话历史自动保存
- 支持查看、继续和删除对话
- 一键跳转到对应设计页面

### 审批中心与草稿箱

- 统一管理待办、已办、待签收和我发起的流程
- 支持申请草稿保存、恢复、删除和提交
- 查看流程运行轨迹与完整审批记录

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

| 平台             | 地址                                     |
| ---------------- | ---------------------------------------- |
| **GitHub** | https://github.com/Moonlight168/flowmind |
| **Gitee**  | https://gitee.com/wish168/flowmind       |

## 子项目详情

| 项目                                          | 描述                              |
| --------------------------------------------- | --------------------------------- |
| [flowmind-ui](./flowmind-ui/README.md)           | 前端项目，Vue 3 + Element Plus    |
| [flowmind-cloud](./flowmind-cloud/README.md)     | 后端项目，Spring Cloud + Flowable |
| [flowmind-ai-flow](./flowmind-ai-flow/README.md) | AI 服务，FastAPI + LangGraph      |

---

基于 [RuoYi-Cloud](https://gitee.com/y_project/RuoYi-Cloud) 扩展开发，遵循 [MIT License](./LICENSE) 开源协议。

**最后更新**: 2026-10-14
