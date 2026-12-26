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
          <span class="message-change-details__toggle-title">变更详情</span>
          <span class="message-change-details__toggle-action">
            {{ detailsExpanded ? '收起详情' : '展开详情' }}
            <el-icon :class="{ 'is-expanded': detailsExpanded }"><ArrowDown /></el-icon>
          </span>
        </button>
        <div v-show="detailsExpanded" class="message-change-details__body">
          <div
            v-for="(group, groupIndex) in message.changeDetails"
            :key="groupIndex"
            :class="['message-change-details__group', `is-${group.action || 'update'}`]"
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
  width: 100%;
  max-width: 100%;
  overflow: hidden;
  border: 1px solid #e4e7ed;
  border-radius: 12px;
  background: #fff;
  box-shadow: 0 1px 4px rgba(0, 0, 0, 0.06);
  font-size: 12px;
  line-height: 1.55;
  color: #606266;
}

.message-change-details__toggle {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  width: 100%;
  padding: 7px 12px;
  border: 0;
  background: #f8fafc;
  color: #303133;
  font-size: 12px;
  cursor: pointer;
  transition: background 0.18s ease, color 0.18s ease;

  &:hover {
    background: #f2f6fc;
    color: #409eff;
  }
}

.message-change-details__toggle-title {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  font-weight: 600;

  &::before {
    content: '';
    width: 3px;
    height: 12px;
    border-radius: 2px;
    background: #409eff;
  }
}

.message-change-details__toggle-action {
  display: inline-flex;
  align-items: center;
  gap: 3px;
  color: #409eff;
  font-size: 12px;
  white-space: nowrap;

  .el-icon {
    transition: transform 0.18s ease;
  }

  .el-icon.is-expanded {
    transform: rotate(180deg);
  }
}

.message-change-details__body {
  padding: 10px 12px;
  border-top: 1px solid #ebeef5;
  background: #fff;
}

.message-change-details__group {
  padding-left: 8px;
  border-left: 2px solid #c0c4cc;

  &.is-add { border-left-color: #67c23a; }
  &.is-update { border-left-color: #e6a23c; }
  &.is-remove { border-left-color: #f56c6c; }
  &.is-move { border-left-color: #c0c4cc; }
  &.is-replace { border-left-color: #409eff; }
}

.message-change-details__group + .message-change-details__group {
  margin-top: 8px;
}

.message-change-details__label {
  margin-bottom: 4px;
  color: #303133;
  font-weight: 600;
}

.message-change-details__row {
  display: grid;
  grid-template-columns: minmax(80px, 110px) minmax(0, 1fr);
  gap: 8px;
  align-items: start;

  &.is-plain {
    display: block;
  }
}

.message-change-details__title {
  color: #303133;
  font-weight: 500;
}

.message-change-details__text {
  color: #606266;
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
