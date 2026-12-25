<template>
  <div :class="['message flex gap-3 mb-4', message.role === 'user' ? 'flex-row-reverse' : '']">
    <div class="message-avatar flex-shrink-0 flex items-center justify-center text-blue-500">
      <el-icon v-if="message.role === 'assistant'" :size="20">
        <ChatDotRound />
      </el-icon>
      <el-avatar v-else size="small" :src="userStore.avatar" />
    </div>
    <div class="message-content max-w-[75%] flex flex-col gap-1">
      <div
        :class="[
          'message-text px-3.5 py-2.5 rounded-3xl text-sm leading-relaxed break-all markdown-content',
          message.role === 'user' ? 'bg-blue-500 text-white' : 'bg-white text-gray-800'
        ]"
        v-html="renderMarkdown(message.content)"
      ></div>
      <div v-if="message.changeDetails?.length" class="message-change-details">
        <button
          type="button"
          class="message-change-details__toggle"
          :aria-expanded="detailsExpanded"
          @click="detailsExpanded = !detailsExpanded"
        >
          <span>{{ detailsExpanded ? '收起详情' : '展开详情' }}</span>
          <el-icon :class="{ 'is-expanded': detailsExpanded }"><ArrowDown /></el-icon>
        </button>
        <div v-show="detailsExpanded" class="message-change-details__body">
          <div
            v-for="(group, groupIndex) in message.changeDetails"
            :key="groupIndex"
            class="message-change-details__group"
          >
            <div v-if="group.label" class="message-change-details__label">{{ group.label }}</div>
            <div
              v-for="(row, rowIndex) in group.rows"
              :key="rowIndex"
              class="message-change-details__row"
              :class="{ 'is-plain': !row.title }"
            >
              <span v-if="row.title" class="message-change-details__title">{{ row.title }}</span>
              <span class="message-change-details__text">{{ row.changes }}</span>
            </div>
          </div>
        </div>
      </div>
      <div v-if="message.actionLabel" class="message-action">
        <el-button link type="primary" size="small" :disabled="message.actionDisabled" @click="$emit('action', message)">
          {{ message.actionLabel }}
        </el-button>
      </div>
    </div>
  </div>
</template>

<script setup>
import { ref } from 'vue'
import { ArrowDown, ChatDotRound } from '@element-plus/icons-vue'
import useUserStore from '@/store/modules/user'
import { renderMarkdown } from '@/utils/markdown'

const userStore = useUserStore()
const detailsExpanded = ref(false)

defineProps({
  message: {
    type: Object,
    required: true
  }
})

defineEmits(['action'])
</script>

<style lang="scss" scoped>
.message-change-details {
  font-size: 12px;
  line-height: 1.55;
  color: #4b5563;
}

.message-change-details__toggle {
  display: inline-flex;
  align-items: center;
  gap: 3px;
  padding: 1px 0;
  border: none;
  background: transparent;
  color: #4f6ef7;
  font-size: 12px;
  cursor: pointer;

  &:hover {
    color: #3b5bdb;
  }

  .el-icon {
    transition: transform 0.18s ease;
  }

  .el-icon.is-expanded {
    transform: rotate(180deg);
  }
}

.message-change-details__body {
  margin-top: 4px;
  padding: 8px 10px;
  border: 1px solid #e5e7eb;
  border-radius: 10px;
  background: #fafafa;
}

.message-change-details__group + .message-change-details__group {
  margin-top: 8px;
  padding-top: 8px;
  border-top: 1px dashed #e5e7eb;
}

.message-change-details__label {
  margin-bottom: 3px;
  color: #374151;
  font-weight: 600;
}

.message-change-details__row {
  display: grid;
  grid-template-columns: auto minmax(0, 1fr);
  gap: 6px;
  align-items: baseline;
  color: #4b5563;

  &.is-plain {
    display: block;
  }
}

.message-change-details__title {
  color: #111827;
  font-weight: 500;
  white-space: nowrap;
}

.message-change-details__text {
  overflow-wrap: anywhere;
}

// Markdown 内容样式
.markdown-content {
  word-break: break-word;
  white-space: normal;

  :deep(p) {
    margin: 0.5em 0;
    line-height: 1.6;
    white-space: pre-wrap;
    word-wrap: break-word;
  }

  :deep(p:first-child) {
    margin-top: 0;
  }

  :deep(p:last-child) {
    margin-bottom: 0;
  }

  :deep(code) {
    background-color: rgba(0, 0, 0, 0.06);
    padding: 2px 6px;
    border-radius: 4px;
    font-family: 'Consolas', 'Monaco', monospace;
    font-size: 0.9em;
    white-space: pre;
  }

  :deep(pre) {
    background-color: #f6f8fa;
    padding: 12px;
    border-radius: 6px;
    overflow-x: auto;
    margin: 0.5em 0;

    code {
      background-color: transparent;
      padding: 0;
      white-space: pre;
    }
  }

  :deep(ul), :deep(ol) {
    padding-left: 1.5em;
    margin: 0.5em 0;
  }

  :deep(li) {
    margin: 0.25em 0;
    white-space: normal;
  }

  :deep(li > p) {
    margin: 0;
    display: inline;
  }

  :deep(blockquote) {
    border-left: 4px solid #667eea;
    padding-left: 1em;
    margin: 0.5em 0;
    color: #666;
  }

  :deep(strong) {
    font-weight: 600;
  }

  :deep(em) {
    font-style: italic;
  }

  :deep(h1), :deep(h2), :deep(h3), :deep(h4), :deep(h5), :deep(h6) {
    margin: 0.75em 0 0.5em;
    font-weight: 600;
    line-height: 1.25;
  }

  :deep(h1:first-child), :deep(h2:first-child), :deep(h3:first-child) {
    margin-top: 0;
  }

  :deep(table) {
    border-collapse: collapse;
    width: 100%;
    margin: 0.5em 0;
    display: block;
    overflow-x: auto;
  }

  :deep(th), :deep(td) {
    border: 1px solid #ddd;
    padding: 6px 12px;
    text-align: left;
  }

  :deep(th) {
    background-color: #f6f8fa;
    font-weight: 600;
  }

  :deep(a) {
    color: #667eea;
    text-decoration: none;

    &:hover {
      text-decoration: underline;
    }
  }

  :deep(hr) {
    border: none;
    border-top: 1px solid #ddd;
    margin: 1em 0;
  }
}
</style>
