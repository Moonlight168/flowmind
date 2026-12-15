<template>
  <teleport to="body">
    <div
      v-if="modelValue"
      ref="rootEl"
      class="fm-float-window"
      :class="{ 'is-mobile': isMobile }"
      :style="windowStyle"
      @mousedown="bringToFront"
    >
      <!-- 头部：拖拽区域 -->
      <div class="fm-fw-header" @mousedown.prevent="onHeaderMouseDown">
        <div class="fm-fw-title">
          <el-icon v-if="icon" :size="20" class="fm-fw-title-icon"><component :is="icon" /></el-icon>
          <slot name="title">{{ title }}</slot>
        </div>
        <div class="fm-fw-actions" @mousedown.stop>
          <slot name="actions" />
          <el-button v-if="closable !== false" link type="info" class="fm-fw-close" title="关闭" @click="close">
            <el-icon><Close /></el-icon>
          </el-button>
        </div>
      </div>

      <!-- 内容区 -->
      <div class="fm-fw-body">
        <slot />
      </div>

      <!-- 右下角缩放手柄：手机屏幕没有多余空间，隐藏 -->
      <div v-if="!isMobile" class="fm-fw-resize fm-fw-resize-se" @mousedown.prevent.stop="onResizeMouseDown">
        <el-icon :size="12"><MoreFilled /></el-icon>
      </div>
    </div>
  </teleport>
</template>

<script>
// 模块级共享：点击窗口时递增 z-index，保证被点窗口置顶
let zCounter = 3100
// 与 layout 的设备断点保持一致
const MOBILE_MAX_WIDTH = 992
// 手机端弹层左右/底部留白
const MOBILE_GAP = 8
// 手机端弹层高度：留出顶部页面内容，不铺满整屏
const MOBILE_HEIGHT = '82vh'
</script>

<script setup>
import { ref, reactive, computed, watch, onMounted, onUnmounted } from 'vue'
import { Close, MoreFilled } from '@element-plus/icons-vue'

const zIndex = ref(++zCounter)

const props = defineProps({
  modelValue: { type: Boolean, default: false },
  title: { type: String, default: '' },
  icon: { type: [Object, String], default: null },
  width: { type: Number, default: 420 },
  height: { type: Number, default: 600 },
  minWidth: { type: Number, default: 340 },
  minHeight: { type: Number, default: 460 },
  // 默认出现位置：视口右下角（右边距 / 底边距）
  right: { type: Number, default: 24 },
  bottom: { type: Number, default: 20 },
  closable: { type: Boolean, default: true },
  // 允许调用方调整浮窗层级，以便在设计器弹窗与确认弹窗之间分层。
  zIndex: { type: Number, default: null },
  raiseOnInteract: { type: Boolean, default: true }
})

const emit = defineEmits(['update:modelValue'])

const rootEl = ref(null)
const pos = reactive({ x: 0, y: 0, ready: false })
const size = reactive({ w: props.width, h: props.height })
const isMobile = ref(window.innerWidth < MOBILE_MAX_WIDTH)

// 手机端改为底部弹层：左右与底部留白、高度约 82vh，不再铺满整屏
const windowStyle = computed(() => {
  if (isMobile.value) {
    return {
      left: MOBILE_GAP + 'px',
      right: MOBILE_GAP + 'px',
      bottom: MOBILE_GAP + 'px',
      top: 'auto',
      width: 'auto',
      height: MOBILE_HEIGHT,
      zIndex: props.zIndex ?? zIndex.value
    }
  }
  return {
    left: pos.x + 'px',
    top: pos.y + 'px',
    width: size.w + 'px',
    height: size.h + 'px',
    zIndex: props.zIndex ?? zIndex.value
  }
})

function syncMobileState() {
  isMobile.value = window.innerWidth < MOBILE_MAX_WIDTH
}

onMounted(() => {
  syncMobileState()
  window.addEventListener('resize', syncMobileState)
})

function close() {
  emit('update:modelValue', false)
}

function bringToFront() {
  if (!props.raiseOnInteract) return
  zIndex.value = ++zCounter
}

function ensureInitialized() {
  if (pos.ready) return
  pos.x = window.innerWidth - size.w - props.right
  pos.y = window.innerHeight - size.h - props.bottom
  pos.ready = true
}

watch(
  () => props.modelValue,
  (val) => {
    if (val) ensureInitialized()
  },
  { immediate: true }
)

// 供父级动态修改默认尺寸（如不同场景换默认大小）
watch(
  () => [props.width, props.height],
  ([w, h]) => {
    if (!props.modelValue) {
      size.w = w
      size.h = h
    }
  }
)

// ---------- 拖拽 ----------
const dragState = ref(null)

function onHeaderMouseDown(e) {
  if (e.button !== 0 || isMobile.value) return
  dragState.value = {
    startX: e.clientX,
    startY: e.clientY,
    originX: pos.x,
    originY: pos.y
  }
  document.addEventListener('mousemove', onMove)
  document.addEventListener('mouseup', onUp)
}

function onMove(e) {
  const state = dragState.value
  if (!state) return
  const maxX = window.innerWidth - size.w
  const maxY = window.innerHeight - 48
  pos.x = Math.min(Math.max(0, state.originX + e.clientX - state.startX), maxX)
  pos.y = Math.min(Math.max(0, state.originY + e.clientY - state.startY), maxY)
}

function onUp() {
  dragState.value = null
  document.removeEventListener('mousemove', onMove)
  document.removeEventListener('mouseup', onUp)
}

// ---------- 缩放 ----------
const resizeState = ref(null)

function onResizeMouseDown(e) {
  if (e.button !== 0) return
  resizeState.value = {
    startX: e.clientX,
    startY: e.clientY,
    width: size.w,
    height: size.h
  }
  document.addEventListener('mousemove', onResizeMove)
  document.addEventListener('mouseup', onResizeUp)
}

function onResizeMove(e) {
  const state = resizeState.value
  if (!state) return
  size.w = Math.min(
    Math.max(props.minWidth, state.width + (e.clientX - state.startX)),
    window.innerWidth - pos.x
  )
  size.h = Math.min(
    Math.max(props.minHeight, state.height + (e.clientY - state.startY)),
    window.innerHeight - pos.y - 8
  )
}

function onResizeUp() {
  resizeState.value = null
  document.removeEventListener('mousemove', onResizeMove)
  document.removeEventListener('mouseup', onResizeUp)
}

onUnmounted(() => {
  window.removeEventListener('resize', syncMobileState)
  document.removeEventListener('mousemove', onMove)
  document.removeEventListener('mouseup', onUp)
  document.removeEventListener('mousemove', onResizeMove)
  document.removeEventListener('mouseup', onResizeUp)
})
</script>

<style lang="scss" scoped>
.fm-float-window {
  position: fixed;
  display: flex;
  flex-direction: column;
  overflow: hidden;
  border-radius: 12px;
  background: #fff;
  box-shadow: 0 12px 40px rgba(15, 23, 42, 0.18), 0 0 0 1px rgba(15, 23, 42, 0.05);
}

// 手机端：底部弹层，可关闭且不遮挡整屏
.fm-float-window.is-mobile {
  border-radius: 16px;
  animation: fm-sheet-in 0.22s ease-out;

  .fm-fw-header {
    cursor: default;
  }
}

@keyframes fm-sheet-in {
  from {
    opacity: 0;
    transform: translateY(16px);
  }

  to {
    opacity: 1;
    transform: translateY(0);
  }
}

.fm-fw-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 10px 10px 10px 16px;
  color: #fff;
  cursor: move;
  user-select: none;
  background-image: linear-gradient(90deg, #3b82f6, #8b5cf6);
}

.fm-fw-title {
  display: flex;
  align-items: center;
  gap: 6px;
  font-size: 15px;
  font-weight: 600;
  overflow: hidden;
  white-space: nowrap;
  text-overflow: ellipsis;
}

.fm-fw-actions {
  display: flex;
  align-items: center;
  gap: 2px;
  flex-shrink: 0;

  :deep(.el-button) {
    color: rgba(255, 255, 255, 0.92);

    &:hover {
      color: #fff;
      background: rgba(255, 255, 255, 0.14);
    }
  }
}

.fm-fw-body {
  flex: 1;
  min-height: 0;
  display: flex;
  flex-direction: column;
  overflow: hidden;
}

.fm-fw-resize {
  position: absolute;
  right: 2px;
  bottom: 2px;
  width: 16px;
  height: 16px;
  display: flex;
  align-items: center;
  justify-content: center;
  color: #b6c2d1;
  cursor: nwse-resize;
  z-index: 1;
}
</style>
