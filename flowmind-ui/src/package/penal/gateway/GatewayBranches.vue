<template>
  <div class="gateway-branches">
    <p class="gateway-branches__hint">
      {{ isParallel ? '并行网关：所有出线会同时流转，不需要配置条件。' : '按出线条件决定走哪一条分支；未命中任何条件时走默认分支。' }}
    </p>
    <p v-if="!branches.length" class="gateway-branches__empty">暂无出线，请先从网关拖出连线。</p>
    <div v-for="(branch, index) in branches" :key="branch.id" class="gateway-branch">
      <div class="gateway-branch__head">
        <span class="gateway-branch__name">{{ branch.name || `分支 ${index + 1}` }}</span>
        <el-tag size="small" :type="branch.tagType">{{ branch.kindLabel }}</el-tag>
      </div>
      <div class="gateway-branch__target">流向：{{ branch.targetName }}</div>
      <div v-if="branch.condition" class="gateway-branch__condition">条件：{{ branch.condition }}</div>
      <div v-else-if="!isParallel && !branch.isDefault" class="gateway-branch__condition is-empty">
        未配置条件
      </div>
      <el-button v-if="!isParallel" link type="primary" size="small" @click="selectFlow(branch)">
        编辑流转条件
      </el-button>
    </div>
  </div>
</template>

<script>
export default {
  name: 'GatewayBranches',
  props: {
    businessObject: Object,
    type: String
  },
  data() {
    return {
      branches: []
    };
  },
  computed: {
    isParallel() {
      return this.type === 'ParallelGateway';
    }
  },
  watch: {
    businessObject: {
      immediate: true,
      handler() {
        this.$nextTick(() => this.refreshBranches());
      }
    },
    type() {
      this.$nextTick(() => this.refreshBranches());
    }
  },
  methods: {
    refreshBranches() {
      const element = window.bpmnInstances?.bpmnElement;
      const outgoing = element?.outgoing || [];
      const defaultId = element?.businessObject?.default?.id;
      this.branches = outgoing.map((flow) => {
        const business = flow.businessObject || {};
        const condition = business.conditionExpression?.body || '';
        const isDefault = business.id === defaultId;
        let kindLabel = '普通流转';
        let tagType = 'info';
        if (this.isParallel) {
          kindLabel = '并行';
          tagType = 'success';
        } else if (isDefault) {
          kindLabel = '默认分支';
          tagType = 'warning';
        } else if (condition) {
          kindLabel = '条件分支';
          tagType = 'success';
        }
        return {
          id: business.id,
          name: business.name || '',
          targetName: business.targetRef?.name || business.targetRef?.id || '未命名节点',
          condition,
          isDefault,
          kindLabel,
          tagType
        };
      });
    },
    selectFlow(branch) {
      const diagramElement = window.bpmnInstances?.elementRegistry?.get(branch.id);
      if (diagramElement) window.bpmnInstances.selection.select(diagramElement);
    }
  }
};
</script>