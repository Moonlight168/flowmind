<template>
  <AiFloatingWindow
    :model-value="visible"
    :title="title"
    :icon="ChatDotRound"
    :width="440"
    :height="600"
    :min-width="380"
    :min-height="460"
    :z-index="3000"
    :raise-on-interact="false"
    @update:model-value="visible = $event"
  >
    <template #actions>
      <el-button
        link
        type="info"
        title="回退上一版"
        :disabled="loading || pendingPreview || !canRollback"
        @click="handleRollback('prev')"
      >
        <el-icon><Back /></el-icon>
      </el-button>
      <el-select
        v-model="currentVersionIndex"
        class="version-select"
        size="small"
        teleported
        popper-class="version-select-popper"
        :placeholder="''"
        :disabled="loading || pendingPreview || versionCount < 1"
        @change="jumpToVersion"
      >
        <el-option
          v-for="(v, i) in versionOptions"
          :key="i"
          :label="`V${i} · ${v.time || '—'}`"
          :value="i"
        />
      </el-select>
      <el-button
        link
        type="info"
        title="前进"
        :disabled="loading || pendingPreview || !canRedo"
        @click="handleRedo"
      >
        <el-icon><Right /></el-icon>
      </el-button>
      <el-button
        link
        type="info"
        :title="`放弃本次${designLabel}`"
        :disabled="loading || applying"
        @click="confirmClearChat"
      >
        <el-icon><Delete /></el-icon>
      </el-button>
    </template>

    <div class="dialog-messages" ref="messagesContainer">
      <MessageItem
        v-for="(msg, index) in visibleMessages"
        :key="index"
        :message="msg"
        @action="handleMessageAction"
      />
      <div v-if="loading" class="message assistant flex gap-3 mb-4" role="status" aria-live="polite">
        <div class="message-avatar flex-shrink-0 flex items-center justify-center text-blue-500">
          <el-icon :size="20"><ChatDotRound /></el-icon>
        </div>
        <div class="message-text px-3.5 py-2.5 rounded-3xl text-sm bg-white">
          <span v-if="progressText" class="text-gray-600">{{ progressText }}</span>
          <template v-else>
            <span class="typing-dot"></span>
            <span class="typing-dot"></span>
            <span class="typing-dot"></span>
          </template>
        </div>
      </div>
    </div>

    <div v-if="pendingPreview" class="change-preview">
      <div class="change-preview__title">
        <span>变更预览</span>
        <el-button link size="small" @click="previewCollapsed = !previewCollapsed">
          {{ previewCollapsed ? '展开' : '收起' }}
        </el-button>
      </div>
      <template v-if="!previewCollapsed">
      <p v-if="pendingPreview.continued" class="change-preview__pending">
        本轮基于上一版候选继续修改，应用时会写入完整候选。
      </p>
      <div
        v-for="(notice, index) in pendingNotices"
        :key="index"
        class="change-preview__pending"
      >
        {{ notice }}
      </div>
      <!-- 表单 / 流程模型：后端按动作分组好的明细，每个动作一行 -->
      <ul v-if="pendingPreview.change_details?.length" class="change-preview__operations">
        <li
          v-for="(item, index) in pendingPreview.change_details"
          :key="index"
          :class="`is-${item.action}`"
        >
          <span class="change-preview__op-label">{{ item.label }}</span>
          <div class="change-preview__op-detail">
            <div
              v-for="(row, rowIndex) in formatChangeDetails(item)"
              :key="rowIndex"
              class="change-preview__detail-row"
              :class="{ 'is-plain': !row.title }"
            >
              <span v-if="row.title" class="change-preview__detail-title">{{ row.title }}</span>
              <span class="change-preview__detail-changes">{{ row.changes }}</span>
            </div>
          </div>
        </li>
      </ul>
      <!-- 分类 / 流程基本信息：字段少，沿用两列 diff -->
      <dl v-if="previewChanges.length" class="change-preview__fields">
        <div v-for="field in previewChanges" :key="field.key">
          <dt>{{ field.label }}</dt>
          <dd>{{ field.before }} → {{ field.after }}</dd>
        </div>
      </dl>
      <div class="change-preview__actions">
        <el-button :disabled="loading || applying" @click="handleDiscardPreview">放弃</el-button>
        <el-button type="primary" :loading="applying" :disabled="loading || applying" @click="applyPreview">应用变更</el-button>
      </div>
      </template>
    </div>

    <div v-if="pendingChoices.length" class="clarification-choices">
      <el-button
        v-for="(choice, index) in pendingChoices"
        :key="index"
        size="small"
        @click="selectChoice(choice)"
      >
        {{ choiceLabel(choice) }}
      </el-button>
    </div>

    <div class="dialog-footer">
      <el-input
        v-model="inputText"
        :placeholder="pendingPreview ? '继续修改当前候选' : '请描述您的需求'"
        @keydown.enter="handleSend"
        :disabled="loading"
        size="default"
        maxlength="2000"
      />
      <el-button v-if="loading" type="info" plain @click="stopDesign">停止生成</el-button>
      <el-button
        v-else
        class="send-button"
        type="primary"
        :icon="Promotion"
        @click="handleSend"
        :disabled="!inputText.trim() || applying"
        aria-label="发送消息"
        title="发送"
      />
    </div>
  </AiFloatingWindow>
</template>

<script setup>
import { ref, computed, watch, nextTick, onMounted, onBeforeUnmount } from 'vue'
import useUserStore from '@/store/modules/user'
import { designStream, clearDesignState, rollbackDesignState } from '@/api/workflow/design'
import { FLOW_DEMO_PROMPT } from '@/utils/designDemo'
import { ChatDotRound, Delete, Back, Right, Promotion } from '@element-plus/icons-vue'
import AiFloatingWindow from '@/components/AiFloatingWindow/index.vue'
import MessageItem from '../assistant/MessageItem.vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { activeAiWindow } from '@/utils/aiWindow'
import { resolveAssignmentReferences } from '@/utils/assignmentDisplay'
import { createPreviewApplication } from './previewApplication'
import { listAllCategory, listCategory } from '@/api/workflow/category'
import { optionselectRole } from '@/api/system/role'
import { optionselectUser } from '@/api/system/user'

const props = defineProps({
  modelValue: Boolean,
  designType: {
    type: String,
    default: 'category'
  },
  formData: {
    type: Object,
    default: () => ({})
  },
  mode: {
    type: String,
    default: 'design'
  },
  sessionId: {
    type: String,
    default: null
  },
  initialPrompt: {
    type: String,
    default: ''
  },
  leaveDemo: Boolean,
  // 宿主提供：返回画布/设计器当前最新数据，用于每轮发送前刷新基线
  getCurrentBaseline: {
    type: Function,
    default: null
  }
})

const emit = defineEmits(['update:modelValue', 'fill', 'preview', 'discard', 'progress', 'designing', 'prompt-consumed'])

const visible = computed({
  get: () => props.modelValue,
  set: (val) => emit('update:modelValue', val)
})

const title = computed(() => {
  // 流程设计分两个窗口：基本信息（basic）与流程模型（design）
  if (props.designType === 'flow') {
    return props.mode === 'basic' ? '流程信息' : '流程模型'
  }
  return {
    category: '流程分类',
    form: '表单设计'
  }[props.designType] || 'AI 设计'
})

const designLabel = computed(() => {
  if (props.designType === 'flow') {
    return props.mode === 'basic' ? '流程基本信息设计' : '流程模型设计'
  }
  return {
    category: '流程分类设计',
    form: '表单设计'
  }[props.designType] || '设计'
})

// 首次进入（无历史消息）时展示的固定欢迎语
const WELCOME_BY_TYPE = {
  category: '我是 **AI 分类设计助手**，告诉我分类名称或调整要求，如「新增费用报销分类，下设差旅、办公、招待」。',
  // 流程基本信息：只生成名称、分类、描述
  'flow:basic': '我是 **AI 流程基本信息助手**，描述流程名称或用途即可，如「员工请假审批流程，归入人事管理」。',
  // 流程模型：生成 BPMN 节点与连线
  flow: '我是 **AI 流程模型设计助手**，直接描述流程即可，如「请假审批：员工提交，主管审批后归档」；也可以让我调整现有流程。',
  // 流程模型（空白画布）：不提示改现有流程，避免与空画布状态矛盾
  'flow:empty': '我是 **AI 流程模型设计助手**，直接描述要生成的流程即可，如「请假审批：员工提交，主管审批后归档」。',
  form: '我是 **AI 表单设计助手**，描述表单字段即可，如「差旅报销单：申请人、事由、金额、附件」。'
}

const hasExistingFlow = computed(() => {
  const xml = props.formData?.bpmnXml
  return typeof xml === 'string' && xml.trim().length > 0
})

function getWelcomeText() {
  let key = props.designType === 'flow' && props.mode === 'basic'
    ? 'flow:basic'
    : props.designType
  if (key === 'flow' && !hasExistingFlow.value) key = 'flow:empty'
  return WELCOME_BY_TYPE[key] || WELCOME_BY_TYPE.category
}

function ensureGreeting() {
  if (messages.value.length) return
  const text = getWelcomeText()
  // 欢迎语是纯前端展示，不在后端 checkpoint 里，标记 local 以便算后端历史条数
  messages.value.push({ role: 'assistant', content: text, local: true })
}

const inputText = ref('')
const messages = ref([])
// 版本导航时只改显示范围，不截断 messages —— 这样切回新版本能恢复历史。
// null 表示显示全部（停在最新版本）；数字表示只显示前 N 条。
const displayLimit = ref(null)
const visibleMessages = computed(() =>
  displayLimit.value == null ? messages.value : messages.value.slice(0, displayLimit.value)
)
// 后端 checkpoint 的逻辑消息条数（由 done 事件回传）。前端条数与后端不一致
// （后端会因校验重试追加消息），版本指针必须用后端自己的计数才准确。
const lastBackendCount = ref(null)
const loading = ref(false)
const progressText = ref('')
const pendingPreview = ref(null)
// 当前候选链里各轮 AI 成功消息在 messages 中的下标；放弃时统一替换，避免残留“新增 N 个字段”
const previewMessageIndexes = ref([])
const applying = ref(false)
const previewApplication = createPreviewApplication(value => {
  applying.value = value
  emit('designing', loading.value || value)
})
const pendingChoices = ref([])
const previewBaseline = ref(null)
const messagesContainer = ref(null)
const requestController = ref(null)
let activePrompt = ''
// 统一维护当前表单数据：AI 更新和外部修改都同步到这里
const currentFormData = ref({})
const previewCollapsed = ref(false)
// 流程基本信息预览里分类显示名称而不是编码
const categoryNameByCode = ref({})
// AI 变更预览里把审批人用户 ID / 角色编码解析为姓名
const previewUsers = ref([])
const previewRoles = ref([])

async function loadPreviewAssignmentOptions() {
  try {
    const [userRes, roleRes] = await Promise.all([optionselectUser(), optionselectRole()])
    previewUsers.value = Array.isArray(userRes?.data) ? userRes.data : []
    previewRoles.value = Array.isArray(roleRes?.data) ? roleRes.data : []
  } catch (e) {
    console.warn('加载审批人选项失败，预览将保留原始编号:', e)
  }
}

async function loadCategoryNameMap() {
  try {
    const res = await listAllCategory()
    const rows = res?.data || res?.rows || []
    const map = {}
    rows.forEach((item) => {
      if (item?.code != null) map[String(item.code)] = item.categoryName || String(item.code)
    })
    categoryNameByCode.value = map
  } catch (e) {
    console.warn('加载流程分类名称失败:', e)
  }
}

function formatCategoryValue(value) {
  if (value === undefined || value === null || value === '') return '未设置'
  const code = String(value)
  return categoryNameByCode.value[code] || code
}

// 监听外部 formData 变化，同步到 currentFormData
watch(() => props.formData, (newVal) => {
  if (newVal && Object.keys(newVal).length > 0) {
    // 父页面保存后的数据是权威基线，完整替换可避免已删除字段被旧会话带回。
    currentFormData.value = cloneData(newVal)
  }
}, { deep: true, immediate: true })

// 新建对象无业务标识时生成临时会话 id，保证不同对象会话/版本历史不串扰
const localSessionId = ref(
  props.formData?.code || 's_' + Date.now().toString(36) + Math.random().toString(36).slice(2, 8)
)

// 显式 sessionId 用于让演示画布在变更业务标识后仍保留同一段对话。
// 必须转成字符串 —— 后端 id 是 Long，JSON 里是数字，而接口契约的 thread_id 是 str，
// 直接传数字会被判 422。
const rawFlowKey = computed(() => {
  const fd = props.formData || {}
  const raw = props.sessionId || fd.modelId || fd.modelKey || fd.formId || localSessionId.value
  return String(raw)
})

// 会话代号：清空对话 = 开一段全新会话，后端 thread、聊天记录与版本栈一起换新。
// 代号必须持久化，否则关掉标签页重开又回到刚清掉的那段会话。
const generation = ref(0)
const userStore = useUserStore()
const ownerId = computed(() => String(userStore.id || ''))
const generationKey = computed(() => {
  return `ai_design_gen_user:${ownerId.value}_${props.designType}_${props.mode}_${rawFlowKey.value}`
})

// 会话标识 = 业务标识 + 代号。代号 0 不加后缀，升级前已有的会话不会因为加后缀而丢失。
const flowKey = computed(() => {
  return generation.value > 0 ? `${rawFlowKey.value}#${generation.value}` : rawFlowKey.value
})

watch(flowKey, () => {
  cancelCurrentRequest()
  discardPreview()
}, { flush: 'sync' })

/** 读回当前对象的会话代号（没清空过就是 0）。
 *  存的是纯数字字符串，pruneStore 判定不了 savedAt 就会保留它 —— 这是有意的：
 *  代号被清掉就等于清空失效，旧会话会复活。 */
function readGeneration() {
  const saved = Number(localStorage.getItem(generationKey.value))
  return Number.isInteger(saved) && saved > 0 ? saved : 0
}

// 存储命名空间：必须区分 mode，否则基本信息（basic）与流程模型（design）窗口
// 会共用同一份会话消息与版本历史，互相污染
const storageKey = computed(() => {
  return `ai_design_user:${ownerId.value}_${props.designType}_${props.mode}_${flowKey.value}`
})

// 版本历史：每次"应用变更"存一个版本；导航（回退/前进/下拉）只移动当前指针，不删除版本
const VERSION_LIMIT = 20
// localStorage 不是响应式：版本数必须镜像到 ref，否则按钮状态会永久缓存
const versionCount = ref(0)
// 当前所在版本索引；null 表示还没有任何版本
const currentVersionIndex = ref(null)
const versionKey = computed(() => {
  return `ai_design_versions_user:${ownerId.value}_${props.designType}_${props.mode}_${flowKey.value}`
})

// 会话与版本要活过「关闭标签页」—— sessionStorage 会被浏览器随标签页清掉，只能用 localStorage。
// 代价是 localStorage 没有过期机制，下面自己按 savedAt 清理。
const STORE_PREFIX = 'ai_design_'
const STORE_MAX_AGE_MS = 30 * 24 * 60 * 60 * 1000

function storeWrite(key, value) {
  if (!ownerId.value) return
  try {
    localStorage.setItem(key, value)
  } catch (e) {
    // 配额满：清掉过期条目再试一次，仍失败就放弃持久化（不影响本轮编辑）
    pruneStore()
    try {
      localStorage.setItem(key, value)
    } catch (retryError) {
      console.warn('本地存储写入失败，本次会话不会被持久化:', retryError)
    }
  }
}

function shouldPrune(key) {
  const raw = localStorage.getItem(key)
  if (raw === null) return true
  let saved
  try {
    saved = JSON.parse(raw)
  } catch (e) {
    return true // 内容已损坏，清掉
  }
  const at = Array.isArray(saved) ? saved[saved.length - 1]?.savedAt : saved?.savedAt
  // 没有时间戳说明是旧格式，保守起见保留
  return typeof at === 'number' && Date.now() - at > STORE_MAX_AGE_MS
}

/** 清理超过 30 天没动过的会话与版本 */
function pruneStore() {
  for (let i = localStorage.length - 1; i >= 0; i -= 1) {
    const key = localStorage.key(i)
    if (key && key.startsWith(STORE_PREFIX) && shouldPrune(key)) {
      localStorage.removeItem(key)
    }
  }
}

function getVersions() {
  const saved = localStorage.getItem(versionKey.value)
  let list = []
  try {
    list = saved ? JSON.parse(saved) : []
  } catch (e) {
    return []
  }
  // 兼容旧格式（纯 formData 数组）→ 统一为带元数据的版本对象
  return list.map((item) =>
    item && typeof item === 'object' && 'data' in item
      ? item
      : { data: item, time: '' }
  )
}

// 下拉框选项（依赖 versionCount 触发重算，localStorage 本身非响应式）
const versionOptions = computed(() => {
  versionCount.value
  return getVersions()
})

function syncVersionCount() {
  const versions = getVersions()
  versionCount.value = versions.length
  if (!versions.length) {
    currentVersionIndex.value = null
  } else if (currentVersionIndex.value == null || currentVersionIndex.value >= versions.length) {
    currentVersionIndex.value = versions.length - 1
  }
}

function saveVersion(formData) {
  const versions = getVersions()
  // 从当前版本继续：丢弃当前版本之后的
  if (currentVersionIndex.value != null && currentVersionIndex.value < versions.length - 1) {
    versions.splice(currentVersionIndex.value + 1)
  }
  const baseline = versions[0] // v0 = 会话开始时的原始设计，不参与淘汰
  versions.push({
    data: cloneData(formData),
    time: new Date().toLocaleTimeString('zh-CN', { hour12: false }),
    messageCount: messages.value.length,
    // 后端 checkpoint 的逻辑条数，作为回退/分叉时的历史指针
    backendCount: lastBackendCount.value,
    // 供 pruneStore 判断这份历史有多久没动过
    savedAt: Date.now()
  })
  // 滑窗：钉住 v0，其余只保留最近 N-1 个。
  // 否则用满上限后 v0 会被挤掉，「回到最初」永久失效。
  if (versions.length > VERSION_LIMIT) {
    const recent = versions.slice(-(VERSION_LIMIT - 1))
    versions.splice(0, versions.length, baseline, ...recent)
  }
  storeWrite(versionKey.value, JSON.stringify(versions))
  currentVersionIndex.value = versions.length - 1
  syncVersionCount()
}

function parseJsonObject(value) {
  if (typeof value !== 'string' || !value.trim()) return null
  try {
    return JSON.parse(value)
  } catch (e) {
    console.error('解析设计内容失败:', e)
    return null
  }
}

/** 把宿主传来的基线归一化成版本快照的形状（与后端 form_data 一致），
 *  否则回退时无法回填到设计器。 */
function toVersionData(baseline) {
  const data = cloneData(baseline || {})
  if (props.designType === 'category') {
    if (!data.category_name) data.category_name = data.categoryName || ''
    return data
  }
  if (props.designType === 'flow') {
    // 宿主给的是 modelName，回填时读的是 flow_name
    if (!data.flow_name) data.flow_name = data.modelName || ''
    return data
  }
  // 表单：宿主给的是 content(JSON 字符串)，需展开成 widgetList/formConfig
  const parsed = parseJsonObject(data.content) || {}
  if (!Array.isArray(data.widgetList)) data.widgetList = parsed.widgetList || []
  if (!data.formConfig) data.formConfig = parsed.formConfig || {}
  if (!data.form_name) data.form_name = data.formName || ''
  delete data.content
  return data
}

/** 会话开始时把当前设计存为 v0，保证任何覆盖都能回退。
 *  新建对象同样建 v0，内容就是空白初始状态——规则统一，不区分新建还是编辑。
 *  必须在任何变更预览渲染之前调用，否则读到的将是预览后的内容。 */
async function ensureBaselineVersion() {
  const key = versionKey.value
  if (versionCount.value > 0) return
  if (typeof props.getCurrentBaseline === 'function') {
    try {
      const fresh = await props.getCurrentBaseline()
      if (key !== versionKey.value) return
      if (fresh && Object.keys(fresh).length > 0) {
        currentFormData.value = { ...currentFormData.value, ...fresh }
      }
    } catch (e) {
      console.error('获取设计基线失败:', e)
    }
  }
  if (key !== versionKey.value) return
  saveVersion(toVersionData(currentFormData.value))
}

const canRollback = computed(() => currentVersionIndex.value > 0)
const canRedo = computed(() =>
  currentVersionIndex.value != null && currentVersionIndex.value < versionCount.value - 1
)

function jumpToVersion(index) {
  const versions = getVersions()
  if (index < 0 || index >= versions.length) return
  const version = versions[index]
  currentVersionIndex.value = index
  currentFormData.value = cloneData(version.data)
  // 只改显示范围，不截断 messages —— 切回较新版本时历史能恢复
  displayLimit.value =
    typeof version.messageCount === 'number' && version.messageCount < messages.value.length
      ? version.messageCount
      : null
  saveSession()
  emit('fill', currentFormData.value)
  ElMessage.info(`已跳转到 V${index}`)
}

function handleRollback(target) {
  const index = target === 'start' ? 0 : currentVersionIndex.value - 1
  if (index < 0 || index === currentVersionIndex.value) {
    ElMessage.info('没有可回退的版本')
    return
  }
  jumpToVersion(index)
}

function handleRedo() {
  const index = currentVersionIndex.value + 1
  if (currentVersionIndex.value == null || index >= versionCount.value) {
    ElMessage.info('没有可前进的版本')
    return
  }
  jumpToVersion(index)
}

function saveSession() {
  storeWrite(storageKey.value, JSON.stringify({
    messages: messages.value,
    currentFormData: currentFormData.value,
    savedAt: Date.now()
  }))
}

async function restoreSession() {
  messages.value = []
  if (!ownerId.value) return
  // 消息从草稿恢复；设计基线始终以外部传入的 props.formData 为准
  currentFormData.value = cloneData(props.formData)
  syncVersionCount()
  const saved = localStorage.getItem(storageKey.value)
  if (saved) {
    try {
      const state = JSON.parse(saved)
      if (Array.isArray(state.messages)) messages.value = state.messages
      // 兼容旧缓存：把之前冗长的欢迎语替换为当前简洁版本
      const first = messages.value[0]
      if (
        first?.role === 'assistant' &&
        first.local &&
        typeof first.content === 'string' &&
        first.content.includes('试着这样描述')
      ) {
        first.content = getWelcomeText()
      }
    } catch (e) {
      console.error('恢复聊天记录失败:', e)
    }
  }
  ensureGreeting()
  scrollToBottom()
  await ensureBaselineVersion()
}

onMounted(() => {
  // 代号决定 storageKey/versionKey，必须在恢复会话之前读回来
  generation.value = readGeneration()
  // localStorage 没有过期机制，启动时清掉久未使用的会话与版本
  pruneStore()
  restoreSession()
  loadCategoryNameMap()
  loadPreviewAssignmentOptions()
})

watch(ownerId, () => {
  cancelCurrentRequest()
  discardPreview()
  inputText.value = ''
  displayLimit.value = null
  lastBackendCount.value = null
  currentFormData.value = {}
  currentVersionIndex.value = null
  versionCount.value = 0
  generation.value = readGeneration()
  messages.value = []
  // 等宿主重新打开并提供新账号的数据，不能把旧画布保存为新账号的基线。
  emit('update:modelValue', false)
}, { flush: 'sync' })

// 全局助手打开时关闭设计窗口
watch(activeAiWindow, (kind) => {
  if (kind === 'assistant') emit('update:modelValue', false)
})

watch(visible, async (val) => {
  if (val) {
    const prompt = props.initialPrompt
    const session = flowKey.value
    const previousInput = inputText.value
    if (prompt) emit('prompt-consumed')
    activeAiWindow.value = 'design'
    await restoreSession()
    if (prompt && visible.value && session === flowKey.value && inputText.value === previousInput) {
      inputText.value = prompt
      await handleSend()
    }
  } else {
    if (activeAiWindow.value === 'design') activeAiWindow.value = null
    cancelCurrentRequest()
    discardPreview()
    saveSession()
  }
})

function cancelCurrentRequest() {
  const controller = requestController.value
  if (!controller) return
  requestController.value = null
  controller.abort()
  loading.value = false
  progressText.value = ''
  emit('designing', false)
}

function stopDesign() {
  if (!requestController.value) return
  if (!inputText.value) inputText.value = activePrompt
  cancelCurrentRequest()
  messages.value.push({ role: 'assistant', content: '已停止接收本轮结果，可修改需求后重新发送。', local: true })
  saveSession()
  scrollToBottom()
}

async function refreshBaseline() {
  // 每轮发送前从宿主取最新画布/数据：AI 增量必须基于用户当前的最新修改，
  // 而不是打开浮窗那一刻的冻结快照。
  if (typeof props.getCurrentBaseline !== 'function') return
  try {
    const fresh = await props.getCurrentBaseline()
    if (fresh && Object.keys(fresh).length > 0) {
      currentFormData.value = { ...currentFormData.value, ...fresh }
    }
  } catch (e) {
    console.error('获取最新设计基线失败:', e)
  }
}

/** 表单基线结构兜底校验：避免把损坏的 widgetList 送到后端被当作服务故障 */
function findFormBaselineError(baseline) {
  if (props.designType !== 'form') return ''
  const widgetList = baseline?.widgetList
  if (widgetList !== undefined && widgetList !== null && !Array.isArray(widgetList)) {
    return '当前表单设计数据格式不正确，请刷新页面后重试，或重新生成一份表单。'
  }
  if (typeof baseline?.content === 'string' && baseline.content.trim()) {
    try {
      const parsed = JSON.parse(baseline.content)
      if (parsed && parsed.widgetList != null && !Array.isArray(parsed.widgetList)) {
        return '当前表单设计数据格式不正确，请刷新页面后重试，或重新生成一份表单。'
      }
    } catch {
      return '当前表单设计数据已损坏，请刷新页面后重试，或重新生成一份表单。'
    }
  }
  return ''
}

function wait(ms) {
  return new Promise((resolve) => setTimeout(resolve, ms))
}

async function handleSend(keyEvent) {
  if (keyEvent?.isComposing || !inputText.value.trim() || loading.value || applying.value) return
  const previousPreview = pendingPreview.value
  const userInput = inputText.value.trim()
  inputText.value = ''
  activePrompt = userInput
  pendingChoices.value = []
  loading.value = true
  progressText.value = '正在准备生成'
  emit('designing', true)
  const controller = new AbortController()
  requestController.value = controller

  try {
    await ensureBaselineVersion()
    if (requestController.value !== controller) return
    const forkBackendCount = useSelectedHistory()
    messages.value.push({ role: 'user', content: userInput })
    scrollToBottom()

    if (!previousPreview) await refreshBaseline()
    if (requestController.value !== controller) return
    const baseline = getDesignBaseline(previousPreview)
    const baselineError = findFormBaselineError(baseline)
    if (baselineError) {
      showDesignError(baselineError, userInput)
      return
    }
    const payload = {
      user_input: userInput,
      current_form_data: baseline,
      mode: props.mode,
      thread_id: flowKey.value,
      history_count: forkBackendCount,
      ...(props.leaveDemo && userInput === FLOW_DEMO_PROMPT ? { leave_demo: true } : {})
    }
    // 网络层故障（连接失败 / 读流中断 / 无结束事件）自动重试一次，仍失败再交给用户决定
    let attempt = 0
    while (true) {
      try {
        await designStream(props.designType, payload, event => {
          if (requestController.value === controller) handleDesignEvent(event, previousPreview, userInput)
        }, controller.signal)
        break
      } catch (error) {
        if (requestController.value !== controller || error?.name === 'AbortError') return
        if (error?.retryable && attempt === 0) {
          attempt += 1
          progressText.value = '网络波动，正在自动重试一次…'
          emit('progress', progressText.value)
          await wait(1000)
          if (requestController.value !== controller) return
          continue
        }
        throw error
      }
    }
  } catch (error) {
    if (requestController.value !== controller || error?.name === 'AbortError') return
    console.error('AI 设计失败:', error)
    showDesignError(error?.message, userInput)
  } finally {
    if (requestController.value === controller) {
      requestController.value = null
      loading.value = false
      progressText.value = ''
      emit('designing', false)
      saveSession()
    }
  }
}

function useSelectedHistory() {
  let historyCount = null
  if (displayLimit.value != null && displayLimit.value < messages.value.length) {
    historyCount = getVersions()[currentVersionIndex.value]?.backendCount ?? null
    messages.value = messages.value.slice(0, displayLimit.value)
  }
  displayLimit.value = null
  return historyCount
}

function getDesignBaseline(preview) {
  if (!preview) return currentFormData.value
  const baseline = cloneData(preview.form_data)
  const dependencies = preview.pending_entities
  if (dependencies?.forms?.length) baseline.new_forms = dependencies.forms
  if (dependencies?.category_name) baseline.category_name = dependencies.category_name
  return baseline
}

function formatChangeDetailGroups(details) {
  if (!Array.isArray(details)) return []
  return details.map((item) => ({
    action: item?.action || '',
    label: item?.label || '',
    rows: formatChangeDetails(item)
  }))
}

function handleDesignEvent(event, previousPreview, userInput) {
  if (event.type === 'progress') {
    progressText.value = event.message
    emit('progress', event.message)
    return
  }
  if (event.type === 'error' || (event.type === 'done' && event.status === 'error')) {
    showDesignError(event.message, userInput)
    return
  }
  if (event.type !== 'done') return
  if (typeof event.message_count === 'number') lastBackendCount.value = event.message_count
  pendingChoices.value = event.status === 'needs_input' && Array.isArray(event.choices) ? event.choices : []

  if (event.kind === 'rollback') {
    discardPreview()
    const index = event.target === 'start' ? 0 : currentVersionIndex.value - 1
    if (index >= 0 && index !== currentVersionIndex.value) jumpToVersion(index)
    ElMessage.info(index >= 0 ? (event.message || '已回退到指定版本') : '没有可回退的版本')
  } else if (event.status === 'ready' && event.form_data != null) {
    if (!previousPreview) {
      previewBaseline.value = cloneData(currentFormData.value)
      previewMessageIndexes.value = []
    }
    pendingPreview.value = { ...event, continued: Boolean(previousPreview) }
    previewCollapsed.value = false
    emit('preview', event.form_data)
    markPendingEntities()
  }
  if (event.message && event.kind !== 'rollback') {
    const assistantMessage = {
      role: 'assistant',
      content: resolveAssignmentReferences(event.message, {
        users: previewUsers.value,
        roles: previewRoles.value
      })
    }
    if (event.status === 'ready' && event.form_data != null) {
      if (event.change_details?.length) {
        assistantMessage.changeDetails = formatChangeDetailGroups(event.change_details)
      }
      previewMessageIndexes.value.push(messages.value.length)
    }
    messages.value.push(assistantMessage)
  }
  scrollToBottom()
}

function showDesignError(message, userInput) {
  messages.value.push({
    role: 'assistant',
    content: `${message || 'AI 服务暂时不可用，请稍后重试。'}\n\n可修改需求后重新发送，或点击下方「重试」原样再发一次。`,
    local: true,
    retryPrompt: userInput || '',
    actionLabel: userInput ? '重试' : ''
  })
  scrollToBottom()
}

/** 失败消息上的显式操作：重试（原样再发） */
function handleMessageAction(msg) {
  if (loading.value || applying.value || !msg?.retryPrompt) return
  inputText.value = msg.retryPrompt
  handleSend()
}

function scrollToBottom() {
  nextTick(() => {
    if (messagesContainer.value) {
      messagesContainer.value.scrollTop = messagesContainer.value.scrollHeight
    }
  })
}

onBeforeUnmount(() => {
  cancelCurrentRequest()
  previewApplication.cancel()
  if (pendingPreview.value) {
    markPreviewResultsDiscarded()
    pendingPreview.value = null
    previewBaseline.value = null
    saveSession()
  }
})

/** 依赖实体提示行：区分「将创建」与「使用已有」；体验模式不承诺保存 */
const pendingNotices = computed(() => {
  const pending = pendingPreview.value?.pending_entities
  if (!pending) return []
  const demo = Boolean(props.sessionId)
  const notices = []
  for (const form of pending.forms || []) {
    const fieldCount = form.widgetList?.length || 0
    if (demo) {
      notices.push(
        `应用后将在画布中预览表单「${form.form_name}」（${fieldCount} 个字段），并绑定到 ${form.node_ids.length} 个节点；体验模式不会保存到系统`
      )
    } else {
      notices.push(
        `保存模型时将创建表单「${form.form_name}」（${fieldCount} 个字段），并绑定到 ${form.node_ids.length} 个节点`
      )
    }
  }
  if (pending.category_checked) {
    if (demo && !pending.category_exists) {
      notices.push(`应用后将在画布中预览流程分类「${pending.category_name}」；体验模式不会保存到系统`)
    } else {
      notices.push(
        pending.category_exists
          ? `将归入已有流程分类「${pending.category_name}」`
          : `保存模型时将创建流程分类「${pending.category_name}」`
      )
    }
  }
  return notices
})

/** 分类 / 流程基本信息的字段 diff：字段少，两列对照比一行式更清楚 */
const previewChanges = computed(() => {
  if (!pendingPreview.value) return []
  const fields = props.designType === 'category'
    ? [
        ['category_name', 'categoryName', '分类名称'],
        ['code', 'code', '分类编码'],
        ['remark', 'remark', '备注']
      ]
    : props.designType === 'flow' && props.mode === 'basic'
      ? [
          ['flow_name', 'modelName', '流程名称'],
          ['code', 'category', '流程分类'],
          ['description', 'description', '流程描述'],
          ['flow_key', 'modelKey', '流程标识']
        ]
      : []
  return fields.map(([key, oldKey, label]) => {
    const beforeRaw = previewBaseline.value?.[oldKey] ?? previewBaseline.value?.[key]
    const afterRaw = pendingPreview.value.form_data?.[key]
    const format = key === 'code' && props.designType === 'flow'
      ? formatCategoryValue
      : formatPreviewValue
    return {
      key,
      label,
      before: format(beforeRaw),
      after: format(afterRaw)
    }
  }).filter((field) => field.before !== field.after)
})

function formatPreviewValue(value) {
  return value === undefined || value === null || value === '' ? '未设置' : String(value)
}

function formatChangeDetails(item) {
  const details = String(item?.detail || '')
    .split(item?.action === 'update' ? '；' : '\u0000')
    .map((detail) => detail.trim())
    .filter(Boolean)
  return details.map((detail) => {
    const separatorIndex = detail.indexOf(' · ')
    const title = separatorIndex === -1 ? '' : detail.slice(0, separatorIndex)
    const changes = separatorIndex === -1 ? detail : detail.slice(separatorIndex + 3)
    return {
      title,
      changes: resolveAssignmentReferences(changes, {
        users: previewUsers.value,
        roles: previewRoles.value
      })
    }
  })
}

function choiceLabel(choice) {
  if (typeof choice !== 'object' || choice === null) return String(choice)
  const label = choice.label || choice.name || choice.value || choice.code || choice.id
  return label == null ? JSON.stringify(choice) : String(label)
}

function selectChoice(choice) {
  inputText.value = choiceLabel(choice)
  handleSend()
}

function cloneData(value) {
  return JSON.parse(JSON.stringify(value || {}))
}

/** 按名称查分类，查不到返回 null */
async function findCategoryByName(categoryName) {
  const res = await listCategory({ categoryName })
  const rows = res?.rows || res?.data || []
  return rows.find((item) => item.categoryName === categoryName) || null
}

/** 分类可按名称复用；表单草案始终保留模型明确的新建意图。 */
async function markPendingEntities() {
  const preview = pendingPreview.value
  const pending = preview?.pending_entities
  if (!pending) return
  if (pending.category_name) {
    let existing = null
    try {
      existing = await findCategoryByName(pending.category_name)
    } catch (e) {
      console.warn('查询流程分类失败:', e)
    }
    if (pendingPreview.value !== preview) return
    pending.category_exists = Boolean(existing)
    pending.category_checked = true
  }
}

function stageDependencies(formData, pending) {
  const result = cloneData(formData);
  const previous = currentFormData.value.aiDependencies || {};
  const newForms = (pending?.forms || []).map(form => ({
    name: form.form_name,
    content: JSON.stringify({ widgetList: form.widgetList, formConfig: form.formConfig }),
    nodeIds: form.node_ids.map(String)
  }));
  const rebound = new Set(newForms.flatMap(form => form.nodeIds));
  const retained = (previous.forms || []).map(form => ({
    ...form,
    nodeIds: form.nodeIds.filter(id => !rebound.has(id))
  })).filter(form => form.nodeIds.length);
  const categoryName = pending?.category_name || previous.categoryName;
  const categoryCode = pending?.category_name ? result.code : previous.categoryCode;
  if (newForms.length || retained.length || categoryName) {
    result.aiDependencies = { forms: [...retained, ...newForms], categoryName, categoryCode };
  }
  return result;
}

/** 比较流程业务结构，忽略 XML 格式化和画布布局变化，避免点击/拖动画布误触发确认。 */
function normalizeBpmnXml(xml) {
  if (typeof xml !== 'string' || !xml.trim()) return ''
  try {
    const document = new DOMParser().parseFromString(xml, 'application/xml')
    if (document.querySelector('parsererror')) return xml.trim()
    const layoutNodes = new Set([
      'BPMNDiagram',
      'BPMNPlane',
      'BPMNShape',
      'BPMNEdge',
      'Bounds',
      'waypoint'
    ])
    document.querySelectorAll('*').forEach((node) => {
      if (layoutNodes.has(node.localName)) node.remove()
    })
    // XML 声明和序列化空白不代表流程业务内容。
    return new XMLSerializer().serializeToString(document.documentElement)
      .replace(/>\s+</g, '><')
      .replace(/<\?xml[^>]*\?>/g, '')
      .trim()
  } catch {
    return xml.trim()
  }
}

async function applyPreview() {
  const preview = pendingPreview.value
  if (!preview || applying.value || loading.value) return
  const backendCount = preview.message_count ?? lastBackendCount.value
  const threadId = flowKey.value
  try {
    await previewApplication.run(async isCurrent => {
      // 从旧版本继续生成：应用将丢弃后续版本，先确认。
      const versions = getVersions()
      if (currentVersionIndex.value != null && currentVersionIndex.value < versions.length - 1) {
        const dropped = versions.length - 1 - currentVersionIndex.value
        try {
          await ElMessageBox.confirm(
            `将从 V${currentVersionIndex.value} 继续，后续 ${dropped} 个版本将被丢弃，继续吗？`,
            '提示',
            { type: 'warning', confirmButtonText: '继续', cancelButtonText: '取消', zIndex: 10000 }
          )
        } catch {
          if (isCurrent()) previewApplication.cancel()
          return
        }
      }
      if (!isCurrent() || pendingPreview.value !== preview) return
      return stageDependencies(preview.form_data, preview.pending_entities)
    }, formData => {
      if (!formData || pendingPreview.value !== preview) return
      currentFormData.value = cloneData(formData)
      emit('fill', formData)
      lastBackendCount.value = backendCount
      saveVersion(formData)
      if (backendCount != null) {
        rollbackDesignState(props.designType, {
          message_count: backendCount,
          thread_id: threadId,
          mode: props.mode
        }).catch((e) => console.warn('回退会话历史失败:', e))
      }
      pendingPreview.value = null
      previewBaseline.value = null
      previewMessageIndexes.value = []
      previewCollapsed.value = false
    })
  } catch (e) {
    console.error('应用 AI 设计失败:', e)
    ElMessage.error('应用 AI 设计失败，请稍后重试')
  }
}

function markPreviewResultsDiscarded() {
  const indexes = previewMessageIndexes.value.filter(
    index =>
      index >= 0 &&
      index < messages.value.length &&
      messages.value[index]?.role === 'assistant'
  )
  if (indexes.length) {
    const keep = indexes[indexes.length - 1]
    messages.value[keep] = {
      role: 'assistant',
      content: `已放弃本次${designLabel.value}变更，当前设计保持不变。可继续输入新的需求。`,
      local: true,
      discarded: true
    }
    for (let i = indexes.length - 2; i >= 0; i -= 1) {
      messages.value.splice(indexes[i], 1)
    }
  }
  previewMessageIndexes.value = []
}

function handleDiscardPreview() {
  if (!pendingPreview.value) return
  discardPreview()
  saveSession()
  scrollToBottom()
}

function discardPreview() {
  previewApplication.cancel()
  if (!pendingPreview.value) return
  markPreviewResultsDiscarded()
  if (previewBaseline.value) currentFormData.value = cloneData(previewBaseline.value)
  pendingPreview.value = null
  previewBaseline.value = null
  previewCollapsed.value = false
  emit('discard')
}


/** 开一段全新会话：后端 checkpoint、聊天记录、版本栈一起换新，
 *  当前设计原样保留，作为新会话的 V0。
 *  保存落定（宿主调用）与用户点「清空对话」都是"本轮会话结束"，共用这里。 */
async function startNewSession() {
  cancelCurrentRequest()
  discardPreview()
  messages.value = []
  displayLimit.value = null
  lastBackendCount.value = null
  pendingChoices.value = []
  // 旧会话的前端记录按旧 key 清掉，不让它白占 localStorage 30 天
  localStorage.removeItem(storageKey.value)
  localStorage.removeItem(versionKey.value)
  // 后端 Redis 里的对话历史同样作废
  clearDesignState(props.designType, flowKey.value, props.mode).catch((error) => {
    console.warn('清除后端对话历史失败:', error)
  })
  // 换代号：storageKey / versionKey / thread_id 一起指向新会话
  generation.value += 1
  localStorage.setItem(generationKey.value, String(generation.value))
  syncVersionCount()
  // 顺序同 restoreSession：欢迎语先进 messages，V0 的 messageCount 才是 1
  ensureGreeting()
  // 新会话的 V0 = 用户手上的当前设计（画布不动，只是重新记一个起点）
  await ensureBaselineVersion()
  saveSession()
  scrollToBottom()
}

/** 宿主在保存成功后调用：设计已落定，本轮 AI 会话结束 */
function clearMessages() {
  return startNewSession()
}

/** 标题栏「清空对话」：会重置版本栈，先让用户确认 */
async function confirmClearChat() {
  try {
    await ElMessageBox.confirm(
      `将清空本次${designLabel.value}的聊天记录与版本历史；当前画布中的设计保持不变，但不会自动保存到服务器。`,
      `清空${designLabel.value}对话`,
      { type: 'warning', confirmButtonText: '确认清空', cancelButtonText: '继续编辑', zIndex: 10000 }
    )
  } catch (e) {
    return
  }
  await startNewSession()
}

defineExpose({
  clearMessages
})
</script>

<style lang="scss" scoped>
.version-select {
  width: 128px;
  margin: 0 4px;

  :deep(.el-select__wrapper) {
    background: rgba(255, 255, 255, 0.15);
    box-shadow: none;
    min-height: 26px;
  }
  :deep(.el-select__selection) {
    justify-content: center;
    flex-wrap: nowrap;
  }
  :deep(.el-select__placeholder) {
    color: transparent;
    flex: 1;
    justify-content: center;
  }
  :deep(.el-select__selected-item) {
    color: #fff;
    flex: 1;
    justify-content: center;
  }
  :deep(.el-select__caret) {
    color: #fff;
  }
}

.dialog-messages {
  flex: 1;
  min-height: 0;
  overflow-y: auto;
  padding: 16px;
  background: #f5f7fa;
}

.message {
  &.user .message-text {
    border-radius: 16px 16px 4px 16px;
  }

  &.assistant .message-text {
    border-radius: 16px 16px 16px 4px;
  }
}

.message-avatar {
  width: 34px;
  height: 34px;
  border-radius: 50%;
  background: #ecf5ff;
}

.message-text {
  max-width: 75%;
  box-shadow: 0 1px 4px rgba(0, 0, 0, 0.08);
}

.typing-dot {
  width: 6px;
  height: 6px;
  border-radius: 50%;
  background-color: #409eff;
  animation: typing 1.4s infinite;
  animation-fill-mode: both;
  display: inline-block;
  margin-right: 4px;

  &:nth-child(1) { animation-delay: 0s; }
  &:nth-child(2) { animation-delay: 0.2s; }
  &:nth-child(3) { animation-delay: 0.4s; }
}

@keyframes typing {
  0%, 100% {
    transform: scale(1);
    opacity: 1;
  }
  50% {
    transform: scale(1.4);
    opacity: 0.6;
  }
}

.dialog-footer {
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 12px 16px;
  border-top: 1px solid #ebeef5;

  .el-input {
    flex: 1;

    :deep(.el-input__wrapper) {
      min-height: 40px;
      padding: 0 14px;
      background: #f7f8fa;
      border-radius: 12px;
      box-shadow: inset 0 0 0 1px #e4e7ed;
      transition: box-shadow 0.2s, background 0.2s;

      &.is-focus {
        background: #fff;
        box-shadow: 0 0 0 3px rgba(64, 158, 255, 0.12), inset 0 0 0 1px #409eff;
      }
    }
  }

  .send-button {
    width: 40px;
    height: 40px;
    padding: 0;
    border: 0;
    border-radius: 12px;
    background: #409eff;
    font-size: 16px;
    transition: background 0.2s, box-shadow 0.2s;

    &:hover:not(:disabled) {
      background: #337ecc;
      box-shadow: 0 4px 12px rgba(64, 158, 255, 0.28);
    }
  }
}

.change-preview {
  padding: 12px 16px;
  border-top: 1px solid #dcdfe6;
  background: #f0f9eb;
}

.change-preview__title {
  display: flex;
  align-items: center;
  justify-content: space-between;
  font-weight: 600;
  color: #303133;
}

.change-preview__pending { margin-top: 4px; font-size: 12px; color: #b88230; }
.change-preview__operations {
  margin: 8px 0;
  padding: 0;
  max-height: 180px;
  overflow: auto;
  font-size: 12px;
}
/* 每个动作一块，左侧色条区分新增/修改/删除/替换 */
.change-preview__operations li {
  padding: 7px 8px;
  margin-bottom: 6px;
  border-left: 2px solid transparent;
  border-radius: 4px;
  background: rgba(255, 255, 255, 0.72);
  color: #303133;
  line-height: 1.5;
}
/* 动作标题与明细分行：挤在一行时，长列表折行后很难扫读 */
.change-preview__op-label {
  display: block;
  font-weight: 600;
}
.change-preview__op-detail {
  display: grid;
  gap: 5px;
  margin-top: 5px;
}
.change-preview__detail-row {
  display: grid;
  grid-template-columns: minmax(92px, 120px) minmax(0, 1fr);
  gap: 8px;
  align-items: start;
}
.change-preview__detail-title {
  color: #303133;
  font-weight: 500;
}
.change-preview__detail-changes {
  color: #606266;
  overflow-wrap: anywhere;
}
.change-preview__detail-row.is-plain {
  display: block;
}
.change-preview__operations li.is-add { border-left-color: #67c23a; }
.change-preview__operations li.is-update { border-left-color: #e6a23c; }
.change-preview__operations li.is-remove { border-left-color: #f56c6c; }
.change-preview__operations li.is-move { border-left-color: #c0c4cc; }
.change-preview__operations li.is-replace { border-left-color: #409eff; }
.change-preview__fields { margin: 8px 0; font-size: 12px; }
.change-preview__fields div { display: grid; grid-template-columns: 88px 1fr; gap: 8px; }
.change-preview__fields dt { color: #606266; }
.change-preview__fields dd { margin: 0; color: #303133; overflow-wrap: anywhere; }
.change-preview__actions { display: flex; justify-content: flex-end; gap: 8px; }
.clarification-choices { display: flex; flex-wrap: wrap; justify-content: center; gap: 8px; padding: 10px 16px; background: #fff; }
</style>

<style>
/* 版本下拉框弹出层 teleport 到 body，需高于浮窗 z-index（3100+） */
.version-select-popper {
  z-index: 3300 !important;
}

/* 确认弹窗必须高于 AI 设计窗，否则会被浮窗覆盖。 */
.el-overlay.el-message-box,
.el-overlay.el-overlay-message-box,
body > .el-overlay:has(.el-overlay-message-box) {
  z-index: 10000 !important;
}
.el-overlay.el-message-box .el-message-box,
.el-overlay.el-overlay-message-box .el-message-box,
body > .el-overlay:has(.el-overlay-message-box) .el-message-box {
  z-index: 10001 !important;
}
</style>
