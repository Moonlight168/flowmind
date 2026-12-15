<template>
  <main class="overview">
    <header class="hero">
      <div>
        <p class="brand">FlowMind · 管理后台</p>
        <h1>流程管理总览</h1>
        <p>您好，{{ userStore.nickName || userStore.name || '管理员' }}。查看流程部署与待办，管理分类、表单和模型。</p>
      </div>
      <router-link class="oa-link" to="/oa/workplace">打开 OA 工作台 <span aria-hidden="true">→</span></router-link>
    </header>

    <section class="metrics" aria-label="流程统计" :aria-busy="loading">
      <div v-for="item in metrics" :key="item.key" class="metric">
        <span>{{ item.label }}</span>
        <strong>{{ values[item.key] ?? (loading ? '…' : '—') }}</strong>
        <small>{{ item.description }}</small>
      </div>
    </section>

    <div class="grid">
      <section class="panel">
        <div class="heading">
          <h2>最近部署</h2>
          <router-link v-if="canOpen('/process/deploy')" to="/process/deploy">部署管理 →</router-link>
        </div>
        <el-skeleton v-if="loading" :rows="3" animated />
        <ul v-else-if="recent.length">
          <li v-for="item in recent" :key="item.definitionId || item.deploymentId" class="row">
            <span class="icon green"><el-icon><Box /></el-icon></span>
            <div class="item"><strong>{{ item.processName }}</strong><small>版本 {{ item.version }}</small></div>
            <small>{{ item.deploymentTime || '—' }}</small>
          </li>
        </ul>
        <el-empty v-else :description="deployFailed ? '暂时无法读取部署记录' : '暂无部署记录'" :image-size="72" />
      </section>

      <section class="panel">
        <div class="heading"><h2>流程管理</h2></div>
        <router-link v-for="item in availableModules" :key="item.path" :to="item.path" class="row module">
          <span class="icon" :class="item.color"><el-icon><component :is="item.icon" /></el-icon></span>
          <div class="item"><strong>{{ item.title }}</strong><small>{{ item.description }}</small></div>
          <el-icon><ArrowRight /></el-icon>
        </router-link>
        <p v-if="!availableModules.length">可通过 OA 工作台发起和处理申请。</p>
      </section>
    </div>
  </main>
</template>

<script setup name="Index">
import { computed, onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import { ArrowRight, Box, CollectionTag, Connection, Document } from '@element-plus/icons-vue'
import useUserStore from '@/store/modules/user'
import { listCategory } from '@/api/workflow/category'
import { listForm } from '@/api/workflow/form'
import { listDeploy } from '@/api/workflow/deploy'
import { getTaskCounts } from '@/api/workflow/work/process'

const router = useRouter()
const userStore = useUserStore()
const values = ref({})
const recent = ref([])
const loading = ref(true)
const deployFailed = ref(false)
const metrics = [
  { key: 'todo', label: '我的待办', description: '含候选待签收任务' },
  { key: 'deployed', label: '已部署流程', description: '已发布的流程定义' },
  { key: 'forms', label: '表单模板', description: '可关联到流程节点' },
  { key: 'categories', label: '流程分类', description: '按业务场景归类' }
]
const modules = [
  { path: '/process/category', title: '流程分类', description: '维护流程目录与分类', icon: CollectionTag, color: 'blue' },
  { path: '/process/form', title: '表单配置', description: '编辑申请表和字段', icon: Document, color: 'violet' },
  { path: '/process/model', title: '流程模型', description: '配置节点、审批人和流转规则', icon: Connection, color: 'green' },
  { path: '/process/deploy', title: '部署管理', description: '查看流程部署和版本', icon: Box, color: 'orange' }
]
const availableModules = computed(() => modules.filter(item => canOpen(item.path)))
const page = { pageNum: 1, pageSize: 1 }

function canOpen(path) {
  return router.getRoutes().some(route => route.path === path)
}

onMounted(async () => {
  await Promise.allSettled([
    getTaskCounts().then(res => { values.value.todo = res.data?.todoCount }),
    canOpen('/process/category') && listCategory(page).then(res => { values.value.categories = res.total }),
    canOpen('/process/form') && listForm(page).then(res => { values.value.forms = res.total }),
    canOpen('/process/deploy') && listDeploy({ pageNum: 1, pageSize: 5 }).then(res => {
      recent.value = res.rows || []
      values.value.deployed = res.total
    }).catch(() => { deployFailed.value = true })
  ])
  loading.value = false
})
</script>

<style scoped>
.overview { max-width: 1480px; margin: auto; padding: clamp(16px, 3vw, 38px); color: var(--el-text-color-primary); }
.hero { display: flex; flex-wrap: wrap; align-items: end; justify-content: space-between; gap: 20px; padding: clamp(22px, 4vw, 45px); border-radius: 16px; background: radial-gradient(ellipse at 100% 130%, #367e72, transparent 62%), #153930; color: #fff; }
h1, h2, p { margin: 0; }
h1 { margin: 10px 0; font-size: clamp(27px, 3vw, 42px); line-height: 1.2; }
h2 { font-size: 17px; }
.hero p { font-size: 14px; line-height: 1.8; color: #d3ebe4; }
.hero .brand { font-size: 13px; font-weight: 600; letter-spacing: .08em; }
.oa-link { display: inline-flex; gap: 9px; align-items: center; padding: 10px 15px; background: #d7f3e6; color: #184433; border-radius: 8px; font-weight: 600; }
.oa-link:hover { background: #fff; }
.metrics, .grid { display: grid; gap: 16px; margin-top: 18px; }
.metrics { grid-template-columns: repeat(4, minmax(0, 1fr)); }
.metric, .panel { border: 1px solid var(--el-border-color-light); border-radius: 12px; background: var(--el-bg-color); padding: 20px; }
.metric { display: grid; gap: 8px; }
.metric strong { font-size: 30px; font-variant-numeric: tabular-nums; }
small { color: var(--el-text-color-secondary); }
.grid { grid-template-columns: minmax(0, 1.55fr) minmax(0, 1fr); align-items: start; }
.heading { display: flex; justify-content: space-between; gap: 10px; align-items: baseline; padding-bottom: 12px; }
.heading a { font-size: 13px; color: var(--el-color-primary); }
ul { margin: 0; padding: 0; list-style: none; }
.row { display: flex; align-items: center; gap: 12px; min-height: 65px; padding: 10px 0; border-top: 1px solid var(--el-border-color-lighter); }
.module:hover { color: var(--el-color-primary); }
.item { flex: 1; min-width: 0; overflow-wrap: anywhere; }
.item small { display: block; margin-top: 4px; font-size: 12px; }
.icon { display: grid; flex: none; place-items: center; width: 36px; height: 36px; border-radius: 9px; font-size: 18px; }
.green { background: #e4f4ea; color: #236d51; }
.blue { background: #e9f1ff; color: #3266ab; }
.violet { background: #f0ebff; color: #6545a8; }
.orange { background: #fff1e3; color: #a85822; }
@media (max-width: 850px) { .grid { grid-template-columns: 1fr; } }
@media (max-width: 680px) { .metrics { grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 10px; } .metric, .panel { padding: 14px; } }
</style>
