<template>
  <main class="app-container project-home">
    <el-card shadow="never" class="intro">
      <div class="intro-copy">
        <span class="project-name">FlowMind</span>
        <h1>智能流程审批平台</h1>
        <p>把业务规则整理成可执行的审批流程。通过自然语言生成设计草案，在可视化设计器中确认表单、审批节点和流转条件，发布后由 Flowable 执行。</p>
        <div class="intro-actions">
          <el-button v-if="canTryFormDemo" type="primary" :tag="RouterLink" :to="formDemoRoute">快速体验 AI 表单</el-button>
          <el-button v-if="canTryFlowDemo" type="primary" plain :tag="RouterLink" :to="flowDemoRoute">快速体验流程设计</el-button>
          <el-link href="https://github.com/Moonlight168/flowmind" type="primary" target="_blank" rel="noopener noreferrer">
            查看项目源码 <span class="external-arrow" aria-hidden="true">↗</span>
          </el-link>
        </div>
      </div>
      <ol class="steps" aria-label="流程设计到执行">
        <li v-for="step in steps" :key="step.title">
          <el-icon class="step-icon"><component :is="step.icon" /></el-icon>
          <div>
            <strong>{{ step.title }}</strong>
            <p>{{ step.description }}</p>
          </div>
        </li>
      </ol>
    </el-card>

    <el-card shadow="never" class="example">
      <template #header>
        <h2>示例流程 · 员工请假审批</h2>
      </template>
      <div class="example-grid">
        <div class="example-copy">
          <h3>把审批规则写成一句话</h3>
          <blockquote>请假申请需要填写请假类型、起止时间和事由，由直属主管和部门负责人依次审批。</blockquote>
          <p>AI 将描述拆成表单字段和审批节点。设计人员可以检查字段、办理人和连线，预览变更后再应用。</p>
          <p>发布时一并保存流程定义和表单快照。后续可以调整新的设计版本，历史申请仍可查看提交时使用的表单。</p>
        </div>
        <el-tabs v-model="activePreview" class="previews">
          <el-tab-pane v-for="preview in previews" :key="preview.key" :name="preview.key" :label="preview.label" lazy>
            <figure>
              <el-image :src="preview.image" :alt="preview.caption" fit="contain"
                :preview-src-list="[preview.image]" preview-teleported />
              <figcaption>{{ preview.caption }}。点击查看大图。</figcaption>
            </figure>
          </el-tab-pane>
        </el-tabs>
      </div>
    </el-card>

    <el-card shadow="never" class="architecture">
      <template #header><h2>系统架构</h2></template>
      <dl>
        <div v-for="layer in layers" :key="layer.title">
          <dt>{{ layer.title }}</dt>
          <dd class="stack">{{ layer.stack }}</dd>
          <dd>{{ layer.description }}</dd>
        </div>
      </dl>
      <figure class="architecture-image">
        <el-image :src="architecture" alt="FlowMind 前端、Java 微服务、AI 服务和基础设施架构图"
          fit="contain" loading="lazy" :preview-src-list="[architecture]" preview-teleported />
        <figcaption>系统架构图。点击查看大图。</figcaption>
      </figure>
    </el-card>
  </main>
</template>

<script setup name="Index">
import { ChatDotRound, CircleCheck, Connection } from '@element-plus/icons-vue'
import { computed, ref } from 'vue'
import { RouterLink, useRouter } from 'vue-router'
import { checkPermi } from '@/utils/permission'
import { FLOW_DEMO_PATH, FLOW_DEMO_QUERY, FORM_DEMO_PATH, FORM_DEMO_QUERY } from '@/utils/designDemo'
import form from '@/assets/images/project-home/ai-form-design.png'
import flow from '@/assets/images/project-home/ai-flow-design.png'
import architecture from '@/assets/images/project-home/flowmind-architecture-current.png'

const activePreview = ref('flow')
const router = useRouter()
const formDemoRoute = { path: FORM_DEMO_PATH, query: FORM_DEMO_QUERY }
const flowDemoRoute = { path: FLOW_DEMO_PATH, query: FLOW_DEMO_QUERY }
const canTryFormDemo = computed(() => checkPermi(['workflow:form:add']) &&
  router.getRoutes().some(route => route.path === FORM_DEMO_PATH))
const canTryFlowDemo = computed(() => checkPermi(['workflow:model:designer']) &&
  router.getRoutes().some(route => route.path === FLOW_DEMO_PATH))
const previews = [
  { key: 'flow', label: '流程设计', image: flow, caption: 'BPMN 设计器中的审批节点与 AI 变更预览' },
  { key: 'form', label: '表单设计', image: form, caption: '表单设计器中的字段配置与 AI 变更预览' }
]

const steps = [
  { icon: ChatDotRound, title: '描述需求', description: '说明谁来申请、需要填写什么，以及什么情况下由谁审批。' },
  { icon: CircleCheck, title: '预览并确认', description: '查看 AI 生成的表单字段和流程节点，按业务要求调整。' },
  { icon: Connection, title: '发布和执行', description: '确认后部署流程定义与表单快照，审批实例沿已发布的版本运行。' }
]

const layers = [
  { title: '交互前端', stack: 'Vue 3 · Element Plus · BPMN.js', description: '提供流程和表单设计器、管理后台与 OA 工作台。' },
  { title: '审批服务', stack: 'Spring Cloud · Flowable', description: '负责流程部署、实例执行、任务流转及业务权限。' },
  { title: 'AI 设计服务', stack: 'FastAPI · LangGraph', description: '识别设计意图，编排生成与校验，并流式返回设计进度。' }
]
</script>

<style scoped>
.project-home { display: grid; gap: 16px; }
.intro :deep(.el-card__body) {
  display: grid;
  grid-template-columns: minmax(0, 1.2fr) minmax(0, 1fr);
  gap: clamp(24px, 5vw, 70px);
  align-items: center;
  padding: clamp(20px, 4vw, 44px);
}
.project-name { color: var(--el-color-primary); font-weight: 650; font-size: 14px; }
h1, h2, h3, p, dl, dd, figure, blockquote { margin: 0; }
h1 { margin: 8px 0 12px; color: var(--el-text-color-primary); font-size: clamp(24px, 3vw, 38px); line-height: 1.25; }
h2 { font-size: 17px; font-weight: 650; }
h3 { font-size: 16px; line-height: 1.5; font-weight: 650; }
.intro-copy p { max-width: 36em; margin-bottom: 18px; }
.intro-actions { display: flex; flex-wrap: wrap; align-items: center; gap: 16px; }
.intro-actions .el-button { margin: 0; }
p, dd { color: var(--el-text-color-secondary); line-height: 1.8; font-size: 14px; }
.external-arrow { margin-left: 4px; }
.steps { margin: 0; padding: 0; list-style: none; }
.steps li { display: flex; align-items: flex-start; gap: 12px; padding: 14px 0; }
.steps li + li { border-top: 1px solid var(--el-border-color-lighter); }
.steps strong, dt { display: block; margin-bottom: 4px; color: var(--el-text-color-primary); font-weight: 650; }
.step-icon { display: grid; flex: none; place-items: center; height: 34px; width: 34px; border-radius: var(--el-border-radius-base); color: var(--el-color-primary); background: var(--el-color-primary-light-9); font-size: 17px; }
dl { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 18px; }
dl > div + div { border-left: 1px solid var(--el-border-color-lighter); padding-left: 18px; }
.stack { margin-bottom: 5px; color: var(--el-color-primary); font-weight: 500; }
.example-grid { display: grid; grid-template-columns: minmax(0, 1fr) minmax(0, 1.65fr); align-items: start; gap: clamp(16px, 3vw, 36px); }
.example-copy { display: grid; gap: 14px; padding-top: 10px; }
blockquote { border-left: 3px solid var(--el-color-primary); background: var(--el-color-primary-light-9); border-radius: 0 var(--el-border-radius-base) var(--el-border-radius-base) 0; padding: 12px 14px; font-size: 14px; line-height: 1.75; color: var(--el-text-color-primary); }
.previews { min-width: 0; }
figure .el-image { display: block; overflow: hidden; border: 1px solid var(--el-border-color-light); border-radius: var(--el-border-radius-base); background: #fff; }
figcaption { padding-top: 8px; color: var(--el-text-color-secondary); font-size: 12px; }
.architecture-image { margin: 20px 0 0; }
.architecture-image .el-image { max-width: 1050px; }
@media (max-width: 850px) {
  .intro :deep(.el-card__body) { grid-template-columns: 1fr; gap: 12px; }
  .example-grid { grid-template-columns: 1fr; }
}
@media (max-width: 680px) {
  dl { grid-template-columns: 1fr; gap: 12px; }
  dl > div + div { padding: 12px 0 0; border-left: 0; border-top: 1px solid var(--el-border-color-lighter); }
}
</style>
