<template>
  <div class="app-container">
    <el-card class="box-card">
      <template #header>
        <div class="flex justify-between items-center">
          <span>发起流程</span>
          <div class="flex items-center text-sm text-gray-500">
            <span v-if="isFromDraft" class="mr-4 text-orange-500">
              <el-icon><EditPen /></el-icon>
              从草稿恢复
            </span>
          </div>
        </div>
      </template>
      <el-skeleton v-if="initializing" :rows="5" animated />
      <el-result v-else-if="loadError" icon="error" title="无法打开申请" :sub-title="loadError">
        <template #extra>
          <el-button type="primary" @click="initData">重试</el-button>
          <el-button @click="proxy.$router.push('/oa/workplace')">返回工作台</el-button>
        </template>
      </el-result>
      <div v-else class="form-conf">
        <el-alert v-if="draftVersion?.versionSuspended || draftVersion?.latestDefinitionId"
          type="warning" :closable="false"
          :title="draftVersion.versionSuspended ? '草稿所属版本已停用，可继续保存草稿' : '流程已有新版本'">
          <el-button v-if="draftVersion.latestDefinitionId" link type="primary" @click="copyToLatest">
            将草稿复制到新版本
          </el-button>
        </el-alert>
        <el-alert v-if="copiedFromPrevious" type="info" :closable="false"
          title="已载入旧草稿。请检查新版本字段后保存或提交，原草稿会保留。" />
        <v-form-render class="fm-form-render" :form-json="formModel" :form-data="formData" ref="vfRenderRef"></v-form-render>
        <div class="cu-submit">
          <el-button type="primary" :loading="submitting" :disabled="submitting || draftVersion?.versionSuspended" @click="confirmSubmit">提交</el-button>
          <el-button type="warning" @click="confirmReset">重置</el-button>
          <el-button :loading="saving" :disabled="submitting" @click="saveDraft">保存草稿</el-button>
          <el-button type="warning" @click="confirmCancel">取消</el-button>
        </div>
      </div>
    </el-card>
    <el-dialog v-model="cancelDialogVisible" title="取消确认" width="420px" append-to-body @opened="focusContinueEditing">
      <p class="cancel-dialog-text">确定要取消编辑吗？可以保存草稿后退出，也可以直接退出。</p>
      <template #footer>
        <el-button ref="continueEditingRef" type="primary" plain @click="cancelDialogVisible = false">继续编辑</el-button>
        <el-button @click="exitWithoutSave">仅退出</el-button>
        <el-button type="primary" @click="saveDraftAndExit">保存并退出</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup name="WorkStart" lang="js">
import { getProcessForm, startProcess } from '@/api/workflow/work/process.js';
import { saveDraft as saveDraftApi, getDraftByDefId, getDraft } from '@/api/workflow/work/draft.js';
import { ElMessage, ElMessageBox } from 'element-plus';
import { EditPen } from '@element-plus/icons-vue';
import { collectDraftFormData } from './draftForm.js';
import useUserStore from '@/store/modules/user';
import { createRequestId } from '@/utils/requestId';


const route = useRoute();
const { proxy } = getCurrentInstance() ;

const vfRenderRef = ref(null);

const deployId = ref();
const definitionId = ref();
const formModel = ref({});
const formData = ref({}); // 初始化为空对象

// 草稿相关变量
const draftId = ref(null);
const isFromDraft = ref(false);

// 提交中：防止重复点击发出多份流程
const submitting = ref(false);

const initializing = ref(true);
const loadError = ref('');
const saving = ref(false);
const draftVersion = ref(null);
const copiedFromPrevious = ref(false);
const cancelDialogVisible = ref(false);
const continueEditingRef = ref(null);
let initialLoad = 0;

const initData = async () => {
  if (!route.params.deployId || !route.query.definitionId) return;
  const load = ++initialLoad;
  initializing.value = true;
  loadError.value = '';
  draftVersion.value = null;
  copiedFromPrevious.value = false;
  draftId.value = route.query.draftId || null;
  isFromDraft.value = false;
  formData.value = {};
  deployId.value = route.params.deployId;
  definitionId.value = route.query.definitionId;
  const previousDraftId = route.query.previousDraftId;
  try {
    const [formResponse, draftResponse] = await Promise.all([
      getProcessForm({ definitionId: definitionId.value, deployId: deployId.value }),
      draftId.value ? getDraft(draftId.value) : getDraftByDefId(definitionId.value)
    ]);
    if (load !== initialLoad) return;
    formModel.value = formResponse.data.formModel;
    let draft = draftResponse.data;
    if (draft) {
      if (draft.definitionId !== definitionId.value || draft.deployId !== deployId.value) {
        throw new Error('草稿与当前流程版本不匹配');
      }
      if (!draftId.value) {
        draft = (await getDraft(draft.draftId)).data;
        if (load !== initialLoad) return;
      }
      if (!draft) throw new Error('草稿已不存在');
      draftId.value = draft.draftId;
      draftVersion.value = draft;
      formData.value = JSON.parse(draft.formData || '{}');
      isFromDraft.value = true;
      if (previousDraftId) ElMessage.info('新版本已有草稿，已打开现有草稿');
    } else if (draftId.value) {
      throw new Error('草稿已不存在');
    } else if (previousDraftId) {
      const { data: previous } = await getDraft(previousDraftId);
      if (load !== initialLoad) return;
      if (previous?.latestDefinitionId !== definitionId.value || previous?.latestDeployId !== deployId.value) {
        throw new Error('当前流程版本无法接收该草稿');
      }
      formData.value = JSON.parse(previous.formData || '{}');
      copiedFromPrevious.value = true;
    }
  } catch (error) {
    if (load === initialLoad) {
      loadError.value = error instanceof Error ? error.message : '加载流程表单或草稿失败，请重试';
    }
  } finally {
    if (load === initialLoad) initializing.value = false;
  }
};

const copyToLatest = () => proxy.$router.push({
  path: '/oa/workplace/start/' + draftVersion.value.latestDeployId,
  query: { definitionId: draftVersion.value.latestDefinitionId, previousDraftId: draftId.value }
});

const submit = async () => {
  // 兜底防重：按钮已置 loading，这里再挡一次并发点击
  if (submitting.value || saving.value) return
  submitting.value = true
  try {
    // 提交时需要验证表单数据
    const data = await vfRenderRef.value.getFormData(true);
    if (!definitionId.value) return
    const key = 'flowmind:start:' + useUserStore().id + ':' + definitionId.value;
    const submissionId = sessionStorage.getItem(key) || createRequestId();
    sessionStorage.setItem(key, submissionId);
    const res = await startProcess(definitionId.value, data, submissionId);
    sessionStorage.removeItem(key);
    proxy.$modal.msgSuccess(res.msg);
    proxy.$tab.closePage();
    proxy.$router.back();
  } catch (error) {
    // 字段校验提示由表单展示，提交错误由请求层展示。
    if (typeof error !== 'string') {
      console.warn('流程提交失败', error);
    }
  } finally {
    submitting.value = false
  }
}

const reset = () => {
  vfRenderRef.value.resetForm();
}

// 保存草稿
const saveDraft = async () => {
  if (saving.value || submitting.value) return false;
  saving.value = true;
  try {
    // 草稿允许保留未完成内容，仅读取当前值；必填校验只在正式提交时执行。
    const currentFormData = await collectDraftFormData(vfRenderRef.value);
    
    // 准备草稿数据
    const draftData = {
      definitionId: definitionId.value,
      deployId: deployId.value,
      formModel: JSON.stringify(formModel.value),
      formData: JSON.stringify(currentFormData)
    };
    
    // 如果已有草稿ID，则更新草稿
    if (draftId.value) {
      draftData.draftId = draftId.value;
    }
    
    // 保存草稿 - 调用API函数
    const res = await saveDraftApi(draftData);
    if (res.code === 200) {
      // 更新草稿ID
      if (res.data) draftId.value = res.data.draftId || res.data;
      ElMessage.success('保存草稿成功');
      return true;
    }
    ElMessage.error('保存草稿失败，请重试');
    return false;
  } catch {
    ElMessage.error('保存草稿失败，请重试');
    return false;
  } finally {
    saving.value = false;
  }
};

// 保存草稿并退出
const saveDraftAndExit = async () => {
  if (await saveDraft()) {
    cancelDialogVisible.value = false;
    proxy.$router.push('/oa/workplace');
  }
}

// 仅退出：不保存当前修改
const exitWithoutSave = () => {
  cancelDialogVisible.value = false;
  proxy.$router.push('/oa/workplace');
}

// 弹窗打开后默认把焦点放在「继续编辑」，避免误触退出
const focusContinueEditing = () => {
  continueEditingRef.value?.$el?.focus?.();
}

// 确认提交：先做表单必填校验，空表单/校验不通过时不弹确认框
const confirmSubmit = async () => {
  if (submitting.value || saving.value) return;
  try {
    await vfRenderRef.value.getFormData(true);
  } catch (error) {
    // 字段校验提示由表单展示
    if (typeof error !== 'string') {
      console.warn('表单校验失败', error);
    }
    return;
  }
  ElMessageBox.confirm(
    '确定要提交当前流程吗？提交后将无法修改。',
    '提交确认',
    {
      confirmButtonText: '确定提交',
      cancelButtonText: '取消',
      type: 'warning',
    }
  ).then(() => {
    submit();
  }).catch(() => {
    // 用户取消提交
  });
}

// 确认重置
const confirmReset = () => {
  ElMessageBox.confirm(
    '确定要重置表单吗？所有已填写的数据将被清空。',
    '重置确认',
    {
      confirmButtonText: '确定重置',
      cancelButtonText: '取消',
      type: 'warning',
    }
  ).then(() => {
    reset();
  }).catch(() => {
    // 用户取消重置
  });
}

// 确认取消：提供「继续编辑 / 仅退出 / 保存并退出」三个明确选项，默认聚焦继续编辑
const confirmCancel = () => {
  cancelDialogVisible.value = true;
}

watch(() => [route.params.deployId, route.query.definitionId, route.query.draftId, route.query.previousDraftId], initData, { immediate: true });
</script>

<style lang="scss" scoped>
.form-conf {
  margin: 15px auto;
  width: 80%;
  padding: 15px;
}

.cancel-dialog-text {
  margin: 0;
  line-height: 1.6;
}

@media (max-width: 992px) {
  .form-conf {
    width: 100%;
    padding: 0;
  }
}
</style>
