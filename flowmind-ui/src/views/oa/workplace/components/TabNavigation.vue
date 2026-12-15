<template>
  <!-- 手机端横向滑动标签，宽屏恢复纵向列表 -->
  <div class="-mx-1 flex gap-2 overflow-x-auto px-1 pb-1 lg:mx-0 lg:block lg:space-y-1 lg:overflow-visible lg:px-0 lg:pb-0">
    <button 
      v-for="tab in tabs" 
      :key="tab.key"
      @click="$emit('tab-change', tab.key)"
      class="flex flex-none items-center gap-2 whitespace-nowrap rounded-lg px-3 py-2 text-sm font-medium transition-all lg:w-full lg:justify-between"
      :class="currentTab === tab.key ? 'bg-blue-50 text-blue-600' : 'text-gray-600 hover:bg-gray-50'"
    >
      <span class="flex items-center gap-2">
        <el-icon><component :is="getIconName(tab.key)" /></el-icon>
        <span>{{ tab.name }}</span>
      </span>
      <span v-if="tab.count > 0" class="px-1.5 py-0.5 text-[10px] bg-red-100 text-red-600 rounded-full">
        {{ tab.count > 99 ? '99+' : tab.count }}
      </span>
    </button>
  </div>
</template>

<script setup>
import { Grid, Document } from '@element-plus/icons-vue'

defineProps({
  tabs: {
    type: Array,
    required: true
  },
  currentTab: {
    type: String,
    required: true
  }
})

defineEmits(['tab-change'])

// 获取图标名称
const getIconName = (tab) => {
  const map = { 
    apps: 'Grid', 
    drafts: 'Document'
  }
  return map[tab]
}
</script>