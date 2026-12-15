<p align="center">
  <img alt="FlowMind logo" src="https://oscimg.oschina.net/oscnet/up-b99b286755aef70355a7084753f89cdb7c9.png">
</p>

<h1 align="center">FlowMind</h1>
<h4 align="center">AI-assisted workflow management powered by RuoYi-Cloud and Flowable</h4>

<p align="center">
  <a href="./README.md">简体中文</a> · <strong>English</strong>
</p>

<p align="center">
  <a href="https://github.com/Moonlight168/flowmind"><img src="https://img.shields.io/github/stars/Moonlight168/flowmind?style=flat" alt="GitHub stars"></a>
  <a href="./LICENSE"><img src="https://img.shields.io/badge/license-MIT-blue.svg" alt="MIT License"></a>
  <img src="https://img.shields.io/badge/FlowMind-v3.6.6-brightgreen.svg" alt="FlowMind v3.6.6">
</p>

FlowMind is an open-source workflow approval platform that combines visual BPMN modeling, form design, approval operations, and an AI design assistant. Users can describe a business process in natural language, review structured changes, and apply them to the current design only after confirmation.

## Live demo

<p align="center">
  <a href="https://flowmind.dpdns.org/" target="_blank">
    <img src="https://img.shields.io/badge/%F0%9F%9A%80%20Try%20FlowMind%20Live%20Demo-2563EB?style=for-the-badge" alt="🚀 Try FlowMind Live Demo" height="44" />
  </a>
</p>

<p align="center">
  Demo URL: <a href="https://flowmind.dpdns.org/"><b>https://flowmind.dpdns.org/</b></a>
</p>

| 🔑 Demo account | 🔒 Demo password |
| :-------------: | :--------------: |
|     `admin`     |     `admin`      |

> No CAPTCHA is required. The login form is prefilled with the demo credentials — just click **Log in**. The demo uses shared sample data; please avoid entering real personal or business information.

**Quick entry points**

| Entry | Description |
| --- | --- |
| [🏠 Admin homepage](https://flowmind.dpdns.org/index) | Explore AI-assisted design, form configuration, and workflow modeling through an employee leave example, with product screenshots and an architecture diagram. |
| [⚡ Try AI form design](https://flowmind.dpdns.org/process/form?demo=ai-form) | After login, the form designer opens the AI chat and sends a two-field leave form example. Review the generated preview before applying or saving it. |
| [📋 OA workspace](https://flowmind.dpdns.org/oa/workplace) | Submit a leave, expense, or office purchase request, or open a sample request to try approvals and review completed tasks. |

## AI design workflow

| Category | What FlowMind generates |
| --- | --- |
| Workflow category | Name, key, and description |
| Model metadata | Workflow name, category, and business description |
| Form design | Fields, validation rules, options, and layout-compatible schema |
| BPMN design | Nodes, assignees, form bindings, listeners, and extension properties |

<table>
  <tr>
    <td><img src="./assets/demos/ai-category-design.png" alt="AI workflow category design" width="100%"><br><div align="center">Workflow category</div></td>
    <td><img src="./assets/demos/ai-basic-info-design.png" alt="AI workflow metadata generation" width="100%"><br><div align="center">Model metadata</div></td>
  </tr>
  <tr>
    <td><img src="./assets/demos/ai-form-design.png" alt="AI form design" width="100%"><br><div align="center">Form design</div></td>
    <td><img src="./assets/demos/ai-flow-design.png" alt="AI BPMN design" width="100%"><br><div align="center">BPMN design</div></td>
  </tr>
</table>

## Architecture

![FlowMind architecture](./assets/diagrams/flowmind-architecture-current.png)

| Project | Stack | Responsibility |
| --- | --- | --- |
| [flowmind-ui](./flowmind-ui/README.md) | Vue 3, Element Plus, BPMN-JS, VForm 3 | Administration UI, approval workspace, and AI design interaction |
| [flowmind-cloud](./flowmind-cloud/README.md) | Spring Boot, Spring Cloud, Flowable | Gateway, identity, system data, and workflow execution |
| [flowmind-ai-flow](./flowmind-ai-flow/README.md) | FastAPI, LangGraph, LangChain | ReAct generation, validation, conversation state, and observability |

## Highlights

- **AI-assisted design** — generate workflow categories, model metadata, forms, and BPMN changes from natural language.
- **Review before apply** — field-level and node-level previews keep generated changes explicit and reversible.
- **ReAct agent** — retrieves existing categories, forms, roles, and models before proposing structured operations.
- **Visual modeling** — BPMN-JS process editor and VForm 3 form designer remain fully editable after generation.
- **Approval workspace** — launch requests, process tasks, inspect history, and manage drafts from one interface.
- **Production-ready stack** — Spring Cloud services, Flowable, FastAPI, Redis, MySQL, Nacos, and optional Langfuse observability.

## Quick start

### Production-like Docker stack

Build the Java services and frontend assets from the repository root:

```bat
bin\build.bat
```

Start the complete stack:

```bash
cd docker/flowmind
docker compose -f docker-compose.prod.yml up -d --build
```

Open <http://localhost:18088>.

### Docker development stack

The default development stack includes the frontend, AI service, and the Java services required by the AI design flow. Vue and FastAPI source changes reload automatically.

```bash
cd docker/flowmind
docker compose up -d --remove-orphans
```

Optional Java services such as File, Gen, Job, and Monitor can be enabled with:

```bash
docker compose --profile optional up -d
```

Langfuse runs as an independent infrastructure stack:

```bash
docker compose -f docker-compose.langfuse.yml up -d
```

## Local endpoints

| Service | Host endpoint |
| --- | --- |
| Web application | <http://localhost:18088> |
| Gateway | <http://localhost:9001> |
| Nacos console | <http://localhost:19090/nacos> |
| MySQL | `localhost:13306` |
| Redis | `localhost:16379` |
| Langfuse | <http://localhost:13001> |

The production AI container is not published directly to the host. Requests go through Gateway at `/flowmind-ai/**`, where identity is validated and forwarded as trusted user context.

## Development

- Frontend: see [flowmind-ui/README.md](./flowmind-ui/README.md)
- Java services: see [flowmind-cloud/README.md](./flowmind-cloud/README.md)
- AI service and evaluation: see [flowmind-ai-flow/README.md](./flowmind-ai-flow/README.md)
- Public project article: see [BLOG.md](./BLOG.md)

Please keep secrets and local `.env` files out of commits. Generated AI changes should remain reviewable and must not fabricate successful backend operations.

## License

FlowMind is available under the [MIT License](./LICENSE). It extends [RuoYi-Cloud](https://gitee.com/y_project/RuoYi-Cloud).
