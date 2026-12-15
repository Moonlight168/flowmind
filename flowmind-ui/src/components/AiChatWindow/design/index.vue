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
      />
      <div v-if="loading" class="message assistant flex gap-3 mb-4">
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
        <el-button @click="discardPreview">放弃</el-button>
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
        placeholder="请描述您的需求"
        @keydown.enter="handleSend"
        :disabled="loading"
        size="default"
        maxlength="2000"
      />
      <el-button
        class="send-button"
        type="primary"
        :icon="Promotion"
        @click="handleSend"
        :loading="loading"
        :disabled="!inputText.trim() || loading || applying"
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
import { ChatDotRound, Delete, Back, Right, Promotion } from '@element-plus/icons-vue'
import AiFloatingWindow from '@/components/AiFloatingWindow/index.vue'
import MessageItem from '../assistant/MessageItem.vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { activeAiWindow } from '@/utils/aiWindow'
import { addForm } from '@/api/workflow/form'
import { createGeneratedForm, createPreviewApplication } from './previewApplication'
import { addCategory, listCategory } from '@/api/workflow/category'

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
  category: '您好！我是 **AI 设计助手**，可以帮您创建和维护流程分类。\n\n' +
    '试着这样描述：\n' +
    '- 「创建『费用报销』分类，下设差旅、办公、招待三个子类」\n' +
    '- 「把『采购管理』下的子类合并，再新增『供应商管理』」\n\n' +
    '描述越具体，生成越准确。',
  // 流程基本信息：只生成名称、分类、描述
  'flow:basic': '您好！我是 **AI 流程基本信息助手**，可以根据描述生成流程的名称、分类和描述。\n\n' +
    '试着这样描述：\n' +
    '- 「员工请假审批流程，归到人事管理分类」\n' +
    '- 「采购申请流程，用于供应商采购审批」\n\n' +
    '生成后点「应用变更」填入基本信息表单。',
  // 流程模型：生成 BPMN 节点与连线
  flow: '您好！我是 **AI 流程模型设计助手**，可以把业务需求转成可运行的 BPMN 流程图。\n\n' +
    '试着这样描述：\n' +
    '- 「请假审批：员工提交申请，主管审批通过后归档」\n' +
    '- 「采购申请需要会签和驳回修改」\n\n' +
    '也可以让我在现有流程上做局部调整。',
  form: '您好！我是 **AI 表单设计助手**，可以根据描述生成 v-form-designer 表单。\n\n' +
    '试着这样描述：\n' +
    '- 「差旅报销单：申请人、出差事由、金额、附件」\n' +
    '- 「在表单里加上字段校验和联动」'
}

function ensureGreeting() {
  if (messages.value.length) return
  const key = props.designType === 'flow' && props.mode === 'basic'
    ? 'flow:basic'
    : props.designType
  const text = WELCOME_BY_TYPE[key] || WELCOME_BY_TYPE.category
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
const applying = ref(false)
const previewApplication = createPreviewApplication(value => {
  applying.value = value
  emit('designing', loading.value || value)
})
const ensureGeneratedForm = createGeneratedForm(addForm)
const pendingChoices = ref([])
const previewBaseline = ref(null)
const messagesContainer = ref(null)
const requestController = ref(null)
// 统一维护当前表单数据：AI 更新和外部修改都同步到这里
const currentFormData = ref({})
const previewCollapsed = ref(false)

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

watch(flowKey, () => { discardPreview() }, { flush: 'sync' })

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

async function handleSend() {
  if (!inputText.value.trim() || loading.value || applying.value) return
  discardPreview()

  const userInput = inputText.value.trim()
  inputText.value = ''
  pendingChoices.value = []

  // v0 必须在追加本轮输入之前生成，否则快照会带上本轮消息。
  // 正常已在会话恢复时建好，这里只兜住异步竞态。
  await ensureBaselineVersion()

  // 停在旧版本时继续生成 = 分叉：截断当前显示范围之后的历史，再追加本轮输入
  let forkBackendCount = null
  if (displayLimit.value != null && displayLimit.value < messages.value.length) {
    const versions = getVersions()
    forkBackendCount = versions[currentVersionIndex.value]?.backendCount ?? null
    messages.value = messages.value.slice(0, displayLimit.value)
  }
  displayLimit.value = null

  messages.value.push({ role: 'user', content: userInput })
  scrollToBottom()

  loading.value = true
  progressText.value = ''
  emit('designing', true)
  const controller = new AbortController()
  requestController.value = controller
  let wasAborted = false

  try {
    await refreshBaseline()
    await designStream(props.designType, {
      user_input: userInput,
      current_form_data: currentFormData.value,
      mode: props.mode,
      thread_id: flowKey.value,
      history_count: forkBackendCount
    }, (event) => {
      if (requestController.value !== controller) return
      if (event.type === 'progress') {
        progressText.value = event.message
        emit('progress', event.message)
      } else if (event.type === 'done') {
        const data = event
        if (typeof data.message_count === 'number') {
          lastBackendCount.value = data.message_count
        }
        pendingChoices.value = data.status === 'needs_input' && Array.isArray(data.choices)
          ? data.choices
          : []
        // 回退指令：恢复到目标版本（后端判别返回 rollback）
        if (data.kind === 'rollback') {
          const target = data.target
          const index = target === 'start' ? 0 : currentVersionIndex.value - 1
          if (index >= 0 && index !== currentVersionIndex.value) {
            jumpToVersion(index)
            messages.value.push({ role: 'assistant', content: data.message || '已回退到指定版本', local: true })
          } else {
            messages.value.push({ role: 'assistant', content: '没有可回退的版本', local: true })
          }
          scrollToBottom()
        } else if (data.status === 'ready' && data.form_data != null) {
          previewBaseline.value = cloneData(currentFormData.value)
          pendingPreview.value = data
          previewCollapsed.value = false
          emit('preview', data.form_data)
          markPendingEntities()
        }
        if (data.message && data.kind !== 'rollback') {
          messages.value.push({ role: 'assistant', content: data.message })
          scrollToBottom()
        }
      } else if (event.type === 'error') {
        messages.value.push({ role: 'assistant', content: event.message || '服务暂时不可用，请稍后重试。', local: true })
        scrollToBottom()
      }
    }, controller.signal)
  } catch (error) {
    if (error?.name === 'AbortError') {
      wasAborted = true
      return
    }
    console.error('AI 设计失败:', error)
    // error.message 已在 sse.js 里收敛成面向用户的文案，不再显示状态码
    const reason = error instanceof Error && error.message ? error.message : '服务暂时不可用，请稍后重试'
    messages.value.push({ role: 'assistant', content: `抱歉，${reason}`, local: true })
    scrollToBottom()
  } finally {
    if (requestController.value === controller) {
      requestController.value = null
      loading.value = false
      progressText.value = ''
      emit('designing', false)
      if (!wasAborted) saveSession()
    }
  }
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
})

/** 依赖实体提示行：区分「将创建」与「使用已有」，更新场景不再被说成新建 */
const pendingNotices = computed(() => {
  const pending = pendingPreview.value?.pending_entities
  if (!pending) return []
  const notices = []
  for (const form of pending.forms || []) {
    const fieldCount = form.widgetList?.length || 0
    notices.push(
      `将创建表单「${form.form_name}」（${fieldCount} 个字段），并绑定到 ${form.node_ids.length} 个节点`
    )
  }
  if (pending.category_checked) {
    notices.push(
      pending.category_exists
        ? `将归入已有流程分类「${pending.category_name}」`
        : `将一并创建流程分类「${pending.category_name}」`
    )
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
  return fields.map(([key, oldKey, label]) => ({
    key,
    label,
    before: formatPreviewValue(previewBaseline.value?.[oldKey] ?? previewBaseline.value?.[key]),
    after: formatPreviewValue(pendingPreview.value.form_data?.[key])
  })).filter((field) => field.before !== field.after)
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
    return separatorIndex === -1
      ? { title: '', changes: detail }
      : {
          title: detail.slice(0, separatorIndex),
          changes: detail.slice(separatorIndex + 3)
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

function bindFormKeyInBpmnXml(xml, nodeIds, formKey) {
  if (!xml || !nodeIds?.length) return xml
  try {
    const document = new DOMParser().parseFromString(xml, 'application/xml')
    if (document.querySelector('parsererror')) return xml
    const targets = new Set(nodeIds.map(String))
    for (const element of Array.from(document.getElementsByTagName('*'))) {
      if (targets.has(element.getAttribute('id'))) {
        element.setAttributeNS('http://flowable.org/bpmn', 'flowable:formKey', formKey)
      }
    }
    return new XMLSerializer().serializeToString(document)
  } catch {
    return xml
  }
}

/** 按名称取分类，不存在则创建（幂等）。
 *  新增接口不回实体，所以直接沿用提交时的 code —— 不能读响应的 code（那是状态码 200）。 */
async function ensureCategory(categoryName, code) {
  const existing = await findCategoryByName(categoryName)
  if (existing) return existing
  const created = await addCategory({
    categoryName,
    code,
    remark: 'AI 流程设计自动创建'
  })
  if (created?.code !== 200) {
    throw new Error(created?.msg || `分类「${categoryName}」创建失败`)
  }
  return { categoryName, code }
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

/** 应用变更前先把缺失的依赖实体建出来，并把引用写回 form_data。
 *  后端对业务库只读，实体创建统一在这里（用户点「应用变更」）完成。 */
async function materializePendingEntities(formData, pending, isCurrent) {
  const result = cloneData(formData)
  for (const draft of pending?.forms || []) {
    if (!isCurrent()) return null
    const form = await ensureGeneratedForm(draft)
    if (!isCurrent()) return null
    const realKey = `key_${form.formId}`
    const targets = new Set((draft.node_ids || []).map(String))
    for (const node of result.nodes || []) {
      if (targets.has(String(node.id))) node.form_key = realKey
    }
    result.bpmn_xml = bindFormKeyInBpmnXml(result.bpmn_xml, draft.node_ids, realKey)
  }
  if (pending?.category_name) {
    if (!isCurrent()) return null
    const category = await ensureCategory(pending.category_name, result.code)
    if (category?.code) result.code = category.code
  }
  return result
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
  const backendCount = lastBackendCount.value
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
      return materializePendingEntities(preview.form_data, preview.pending_entities, isCurrent)
    }, formData => {
      if (!formData || pendingPreview.value !== preview) return
      currentFormData.value = cloneData(formData)
      emit('fill', formData)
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
      previewCollapsed.value = false
      emit('update:modelValue', false)
    })
  } catch (e) {
    console.error('创建依赖实体失败:', e)
    ElMessage.error('创建表单/分类失败，请稍后重试')
  }
}

function discardPreview() {
  previewApplication.cancel()
  if (!pendingPreview.value) return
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
      `将放弃本次${designLabel.value}：聊天记录与版本历史都会重置，当前设计不会被保存。`,
      `放弃本次${designLabel.value}`,
      { type: 'warning', confirmButtonText: '确认放弃', cancelButtonText: '继续编辑', zIndex: 10000 }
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
