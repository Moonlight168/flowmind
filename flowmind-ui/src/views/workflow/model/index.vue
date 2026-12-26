<template>
 <div class="app-container">
      <div class="search" v-show="showSearch">
        <el-form :model="queryParams" ref="queryFormRef" :inline="true" label-width="70">
          <el-form-item label="模型标识" prop="modelKey">
            <el-input v-model="queryParams.modelKey" placeholder="请输入模型标识" clearable style="width: 200px" @keyup.enter="handleQuery" />
          </el-form-item>
          <el-form-item label="模型名称" prop="modelName">
            <el-input v-model="queryParams.modelName" placeholder="请输入模型名称" clearable style="width: 200px" @keyup.enter="handleQuery" />
          </el-form-item>
          <el-form-item label="流程分类" prop="category">
            <el-select v-model="queryParams.category" clearable placeholder="请选择" @change="handleQuery"  style="width: 240px">
              <el-option
                v-for="item in categoryOptions"
                :key="item.categoryId"
                :label="item.categoryName"
                :value="item.code">
              </el-option>
            </el-select>
          </el-form-item>
          <el-form-item>
            <el-button type="primary" icon="Search" @click="handleQuery">搜索</el-button>
            <el-button icon="Refresh" @click="resetQuery">刷新</el-button>
          </el-form-item>
        </el-form>
      </div>
    <el-card shadow="never">
      <template #header>
        <el-row :gutter="10" class="mb8">
          <el-col :span="1.5">
            <el-button type="primary" plain icon="Plus" @click="handleAdd" v-hasPermi="['workflow:model:add']">新增</el-button>
          </el-col>
          <el-col :span="1.5">
            <el-button type="danger" plain icon="Delete" :disabled="multiple" @click="handleDelete" v-hasPermi="['workflow:model:remove']">删除</el-button>
          </el-col>
          <el-col :span="1.5">
            <el-button type="warning" plain icon="Download" @click="handleExport" v-hasPermi="['workflow:model:export']">导出</el-button>
          </el-col>
          <right-toolbar v-model:showSearch="showSearch" @queryTable="getList"></right-toolbar>
        </el-row>
      </template>

      <el-table v-loading="loading" :data="modelList" :empty-text="loading ? '' : '暂无数据'" @selection-change="handleSelectionChange">
        <el-table-column type="selection" width="55" align="center" />
        <el-table-column label="模型标识" align="center" prop="modelKey" :show-overflow-tooltip="true" />
        <el-table-column label="模型名称" align="center" :show-overflow-tooltip="true">
          <template #default="scope">
            <a class="link-type" @click="handleProcessView(scope.row)">
              <span>{{ scope.row.modelName }}</span>
            </a>
          </template>
        </el-table-column>
        <el-table-column label="流程分类" align="center" prop="categoryName" :formatter="categoryFormat" />
        <el-table-column label="模型版本" align="center">
          <template #default="scope">
            <el-tag size="small">v{{ scope.row.version }}</el-tag>
          </template>
        </el-table-column>
        <el-table-column label="描述" align="center" prop="description" :show-overflow-tooltip="true" />
        <el-table-column label="创建时间" align="center" prop="createTime" width="180" >
          <template #default="scope">
              {{  parseTime(scope.row.createTime, '{y}-{m}-{d}  {h}:{i}:{s}')}}
          </template>
        </el-table-column>
        <el-table-column label="操作" width="180" align="center" class-name="small-padding fixed-width">
          <template #default="scope">
            <el-tooltip content="修改" placement="top">
              <el-button link type="primary" icon="Edit" title="修改" aria-label="修改" @click="handleUpdate(scope.row)" v-hasPermi="['workflow:model:edit']"></el-button>
            </el-tooltip>
            <el-tooltip content="删除" placement="top">
              <el-button link type="primary" icon="Delete" title="删除" aria-label="删除" @click="handleDelete(scope.row)" v-hasPermi="['workflow:model:remove']"></el-button>
            </el-tooltip>
            <el-tooltip content="设计" placement="top">
              <el-button link type="primary" icon="Brush" title="设计流程图" aria-label="设计流程图" @click="handleDesigner(scope.row)" v-hasPermi="['workflow:model:designer']"></el-button>
            </el-tooltip>
            <el-tooltip content="部署" placement="top">
              <el-button link type="primary" icon="Promotion" title="部署流程" aria-label="部署流程" @click="handleDeploy(scope.row)" v-hasPermi="['workflow:model:deploy']"></el-button>
            </el-tooltip>
            <el-tooltip content="历史" placement="top">
              <el-button link type="primary" icon="Discount" title="版本历史" aria-label="版本历史" @click="handleHistory(scope.row)" v-hasPermi="['workflow:model:list']"></el-button>
            </el-tooltip>
          </template>
        </el-table-column>
      </el-table>

      <pagination v-show="total > 0" :total="total" v-model:page="queryParams.pageNum" v-model:limit="queryParams.pageSize" @pagination="getList" />
    </el-card>

    <!--  添加或修改模型信息对话框  -->
    <el-dialog :title="dialog.title" v-model="dialog.visible" width="500px" append-to-body>
      <el-form ref="modelFormRef" :model="form" :rules="rules" label-width="80px">
        <el-form-item label="模型标识" prop="modelKey">
          <el-input v-model="form.modelKey" clearable disabled placeholder="请输入模型标识" />
        </el-form-item>
        <el-form-item label="模型名称" prop="modelName">
          <el-input v-model="form.modelName" clearable placeholder="请输入模型名称" />
        </el-form-item>
        <el-form-item label="流程分类" prop="category">
          <el-select v-model="form.category" placeholder="请选择" clearable style="width:100%">
            <el-option v-for="item in categoryOptions" :key="item.categoryId" :label="item.categoryName" :value="item.code" />
            <el-option v-if="form.aiDependencies?.categoryName && !categoryOptions.some(item => item.code === form.aiDependencies.categoryCode)"
              :label="form.aiDependencies.categoryName + '（保存时创建）'" :value="form.aiDependencies.categoryCode" />
          </el-select>
        </el-form-item>
        <el-form-item label="描述" prop="description">
          <el-input v-model="form.description" type="textarea" placeholder="请输入内容" maxlength="200" show-word-limit />
        </el-form-item>
      </el-form>
      <template #footer>
        <div class="dialog-footer">
          <el-button type="warning" plain icon="MagicStick" @click="handleAiDesignBasic">AI 设计</el-button>
          <el-button type="primary" :loading="formSaving" :disabled="formSaving" @click="submitForm">确 定</el-button>
          <el-button @click="cancel">取 消</el-button>
        </div>
      </template>
    </el-dialog>

    <!-- 基础信息 AI 设计对话框 -->
    <AiChatWindow
      ref="aiDesignBasicDialogRef"
      v-model="aiDesignBasicVisible"
      designType="flow"
      mode="basic"
      :formData="form"
      @fill="handleAiFillBasic"
    />

    <el-dialog
      v-model="designer.visible"
      :title="designer.title"
      class="fm-bpmn-dialog"
      append-to-body
      fullscreen
      destroy-on-close
      :before-close="beforeCloseDesigner"
      @closed="demoSession = null"
    >
      <div :class="['ai-designer-wrap', { 'ai-designer-wrap--with-panel': aiDesignVisible }]">
        <ProcessDesigner
          :key="`designer-${reloadIndex}`"
          ref="modelDesignerRef"
          v-loading="designerLoading"
          :designer-form="designerForm.form"
          :bpmn-xml="designerPreviewData?.bpmn_xml || bpmnXml"
          :show-save="!demoSession && designerReady"
          @save="onSaveDesigner"
          @diagram-loaded="onDesignerLoaded"
          @import-error="onAiImportError"
        >
          <template #custom-buttons>
            <el-button :size="'default'" :type="'primary'" icon="MagicStick" :disabled="!designerReady" @click="handleAiDesign">AI 设计</el-button>
          </template>
        </ProcessDesigner>
        <div v-if="aiDesigning" class="ai-design-mask">
          <div class="ai-design-mask-spinner"></div>
          <div class="ai-design-mask-text">{{ aiDesignProgress || 'AI 正在生成…' }}</div>
        </div>
      </div>
    </el-dialog>

    <!-- AI 设计对话框 -->
    <AiChatWindow
      ref="aiDesignDialogRef"
      v-model="aiDesignVisible"
      designType="flow"
      mode="design"
      :formData="designerFlowInfo"
      :session-id="demoSession"
      :leave-demo="Boolean(demoSession)"
      :initial-prompt="initialPrompt"
      :get-current-baseline="getCurrentBaseline"
      @prompt-consumed="initialPrompt = ''"
      @preview="handleAiPreview"
      @discard="discardAiPreview"
      @fill="handleAiFill"
      @designing="onAiDesigning"
      @progress="onAiProgress"
    />

    <el-dialog :title="history.title" v-model="history.visible" append-to-body>
      <el-table v-loading="historyLoading" :data="historyList" :empty-text="historyLoading ? '' : '暂无历史版本'" @selection-change="handleSelectionChange">
        <el-table-column type="selection" width="55" align="center" />
        <el-table-column label="模型标识" align="center" prop="modelKey" :show-overflow-tooltip="true" />
        <el-table-column label="模型名称" align="center" prop="modelName" :show-overflow-tooltip="true" />
        <el-table-column label="流程分类" align="center" prop="categoryName" :formatter="categoryFormat" />
        <el-table-column label="模型版本" align="center">
          <template #default="scope">
            <el-tag>v{{ scope.row.version }}</el-tag>
          </template>
        </el-table-column>
        <el-table-column label="描述" align="center" prop="description" :show-overflow-tooltip="true" />
        <el-table-column label="创建时间" align="center" prop="createTime" width="180" />
        <el-table-column label="操作" width="180" align="center" class-name="small-padding fixed-width">
          <template #default="scope">
            <el-tooltip content="部署" placement="top">
              <el-button link type="primary" icon="Promotion" title="部署" aria-label="部署" @click="handleDeploy(scope.row)" v-hasPermi="['workflow:model:deploy']"></el-button>
            </el-tooltip>
            <el-tooltip content="设为最新" placement="top">
              <el-button link type="primary" icon="Star" title="设为最新" aria-label="设为最新" @click="handleLatest(scope.row)" v-hasPermi="['workflow:model:save']"></el-button>
            </el-tooltip>
          </template>
        </el-table-column>
      </el-table>

      <pagination v-show="total > 0" :total="total" v-model:page="queryParams.pageNum" v-model:limit="queryParams.pageSize" @pagination="getList" />
    </el-dialog>

    <!-- 流程图 -->
    <el-dialog :title="processDialog.title" v-model="processDialog.visible" width="70%">
      <div v-if="!processXml" class="process-preview-empty">
        <el-empty description="暂无流程图">
          <el-button type="primary" @click="designFromPreview">进入设计</el-button>
        </el-empty>
      </div>
      <ProcessViewer v-else :key="`designer-${reloadIndex}`" :xml="processXml" :style="{height: '650px'}" />
    </el-dialog>
  </div>
</template>

<script setup name="Model" lang="js">
import { getBpmnXml, listModel, historyModel, latestModel, addModel, updateModel, saveModel, delModel, deployModel, getModel } from "@/api/workflow/model";
import { listAllCategory } from "@/api/workflow/category";
import ProcessDesigner from "@/components/ProcessDesigner";
import ProcessViewer from "@/components/ProcessViewer";
import { useAiSessionStore } from '@/store/modules/aiSession';
import AiChatWindow from "@/components/AiChatWindow/index.vue";
import { createRequestId } from "@/utils/requestId";
import useUserStore from "@/store/modules/user";
import { useRoute } from 'vue-router';
import { FLOW_DEMO_PROMPT, isFlowDemo } from '@/utils/designDemo';
import { checkPermi } from '@/utils/permission';

const { proxy } = getCurrentInstance() ;

const modelList = ref([]);
const loading = ref(true);
const showSearch = ref(true);
const ids = ref([]);
const single = ref(true);
const multiple = ref(true);
const total = ref(0);
const categoryOptions = ref([]);
const stagedDesign = ref();
let basicSaveId;
let designerSaveId;
let designerRequest = 0;
const designerLoading = ref(true);
const designerReady = ref(false);
const formSaving = ref(false);
const bpmnXml = ref('');
const persistedBpmnXml = ref('');
const reloadIndex = ref(0);
const processXml = ref("");

const historyList = ref([]);
const historyLoading = ref(true);
const historyTotal = ref(0);

const modelFormRef = ref();
const queryFormRef = ref();
const modelDesignerRef = ref(null)
const aiDesignVisible = ref(false);
const aiDesignDialogRef = ref();
const aiDesigning = ref(false);
const aiDesignProgress = ref('');
const aiDesignBasicVisible = ref(false);
const designerPreviewData = ref(null);
const aiDesignBasicDialogRef = ref();
const designerFlowInfo = ref({});
const demoSession = ref(null);
const initialPrompt = ref('');

const dialog = reactive({
  visible: false,
  title: ''
});

const processDialog = reactive({
  visible: false,
  title: '流程图',
  row: null
});

const designer = reactive({
  visible: false,
  title: ''
});
const skipDesignerCloseConfirm = ref(false);

const history = reactive({
  visible: false,
  title: ''
});

const createInitFormData = () => ({
  modelId: undefined,
  modelKey: `Process_${new Date().getTime()}`,
  modelName: '未命名流程',
  category: '',
  description: '',
  formType: undefined,
  formId: undefined,
  bpmnXml: '',
  newVersion: false
})
const initFormData = createInitFormData()

const data = reactive({
  form: {...initFormData},
  queryParams: {
    pageNum: 1,
    pageSize: 10,
    modelKey: '',
    modelName: '',
    category: ''
  },
  rules: {
    modelKey: [{ required: true, message: "模型标识不能为空", trigger: "blur" }],
    modelName: [{ required: true, message: "模型名称不能为空", trigger: "blur" }],
    category: [{ required: true, message: "流程分类不能为空", trigger: "change" }],
  }
});

const designerForm = reactive({
  modelId: '',
  form: {
    processName: '',
    processKey: ''
  }
});

const { queryParams, form, rules } = toRefs(data);

const router = useRouter();
const route = useRoute();
const aiSession = useAiSessionStore();
const userStore = useUserStore();

/** 查询模型列表 */
const getList = async () => {
  loading.value = true;
  const res = await listModel(queryParams.value);
  modelList.value = res.rows;
  total.value = res.total;
  loading.value = false;
}
/** 取消按钮 */
const cancel = () => {
  reset();
  dialog.visible = false;
}
/** 表单重置 */
const reset = () => {
  basicSaveId = undefined;
  form.value = createInitFormData();
  modelFormRef.value?.resetFields();
}
/** 搜索按钮操作 */
const handleQuery = () => {
  queryParams.value.pageNum = 1;
  getList();
}
/** 重置按钮操作 */
const resetQuery = () => {
  queryFormRef.value.resetFields();
  handleQuery();
}
/** 多选框选中数据 */
const handleSelectionChange = (selection) => {
  ids.value = selection.map(item => item.modelId);
  single.value = selection.length != 1;
  multiple.value = !selection.length;
}
/** 新增按钮操作 */
const handleAdd = () => {
  dialog.visible = true;
  dialog.title = "添加模型";
  nextTick(() => {
    reset();
  })
}
/** 修改按钮操作 */
const handleUpdate = async (row) => {
  dialog.visible = true;
  dialog.title = "修改模型";
  nextTick(async () => {
    reset();
    const modelId = row.modelId || ids.value[0];
    const res = await getModel(modelId);
    form.value = res.data;
  });
};
/** 删除按钮操作 */
const handleDelete = async (row) => {
  const modelIds = row.modelId || ids.value;
  await proxy?.$modal.confirm('是否确认删除模型编号为"' + modelIds + '"的数据项？');
  await delModel(modelIds);
  getList();
  proxy?.$modal.msgSuccess("删除成功");
}
/** 导出按钮操作 */
const handleExport = () => {
  proxy?.download("flowable/model/export", {
    ...queryParams.value
  }, `model_${new Date().getTime()}.xlsx`);
}
/** 查看流程图 */
const handleProcessView = async (row) => {
  reloadIndex.value++;
  // 发送请求，获取 xml
  const res = await getBpmnXml(row.modelId);
  processXml.value = res.data || '';
  processDialog.row = row;
  processDialog.visible = true;
}
/** 空流程图预览中的入口：关闭预览并进入设计器 */
const designFromPreview = () => {
  const row = processDialog.row;
  processDialog.visible = false;
  if (row) handleDesigner(row);
}
/** 设计按钮操作 */
const handleDesigner = async (row) => {
  const request = ++designerRequest;
  const res = await getBpmnXml(row.modelId);
  if (request !== designerRequest) return;
  stagedDesign.value = undefined;
  designerSaveId = undefined;
  skipDesignerCloseConfirm.value = false;
  designerPreviewData.value = null;
  designerReady.value = false;
  reloadIndex.value++;
  designerForm.modelId = row.modelId;
  // 设置设计器表单信息
  designerForm.form.processName = row.modelName || '';
  designerForm.form.processKey = row.modelKey || '';
  bpmnXml.value = res.data || '';
  persistedBpmnXml.value = '';
  designerFlowInfo.value = {
    modelId: row.modelId,
    modelName: row.modelName,
    modelKey: row.modelKey,
    category: row.category,
    description: row.description || ''
  };
  designerLoading.value = false;
  designer.title = "流程设计 - " + row.modelName;
  designer.visible = true;
}
const handleDeploy = (row) => {
  loading.value = true;
  nextTick(async () => {
    await deployModel({ modelId: row?.modelId });
    proxy.$modal.msgSuccess("操作成功");
    router.push({
      name: 'Deploy',
      path: '/workflow/deploy'
    });
    loading.value = false;
  });
}
const handleLatest = async (row) => {
  await proxy.$modal.confirm('是否将此模型保存为新版本？');
  historyLoading.value = true;
  await latestModel({modelId: row.modelId});
  history.visible = false;
  getList();
  proxy?.$modal.msgSuccess("操作成功");
  historyLoading.value = false;
}
/** 查询历史列表 */
const getHistoryList = async () => {
  historyLoading.value = true;
  const res = await historyModel(queryParams.value);
  historyList.value = res.rows;
  historyTotal.value = res.total;
  historyLoading.value = false;
}
const handleHistory = (row) => {
  history.visible = true;
  history.title = "模型历史";
  queryParams.value.modelKey = row?.modelKey;
  getHistoryList();
}
/** 提交表单操作 */
const submitForm = async () => {
  if (formSaving.value) return;
  modelFormRef.value.validate(async (valid) => {
    if (valid && !formSaving.value) {
      formSaving.value = true;
      try {
      // 普通模式：直接保存模型
      const data = { ...form.value };
      if (data.aiDependencies?.categoryCode && data.category !== data.aiDependencies.categoryCode) {
        data.aiDependencies = { ...data.aiDependencies, categoryName: null, categoryCode: null };
      }
      if (data.aiDependencies || data.bpmnXml) {
        basicSaveId ??= createRequestId();
        data.requestId = basicSaveId;
      }
      data.modelId ? await updateModel(data) : await addModel(data);
      basicSaveId = undefined;
      getCategoryList();
      if (data.bpmnXml) {
        skipDesignerCloseConfirm.value = true;
        designer.visible = false;
        aiDesignDialogRef.value?.clearMessages();
      }
      proxy.$modal.msgSuccess("操作成功");
      // 基本信息已落定，本轮 AI 会话结束
      aiDesignBasicDialogRef.value?.clearMessages();
      dialog.visible = false;
      getList();
      } finally {
        formSaving.value = false;
      }
    }
  })
}
/** 查询流程分类列表 */
const getCategoryList = async () => {
  const res = await listAllCategory();
  categoryOptions.value = res.data;
}

const onSaveDesigner = async (str) => {
  if (designerLoading.value) return;
  if (designerPreviewData.value) {
    try {
      await proxy.$modal.confirm(
        '当前 AI 变更预览尚未应用，继续保存将保存当前版本（未包含这次 AI 变更），是否继续？',
        '提示'
      );
    } catch (action) {
      return;
    }
  }
  // 有未应用预览时，设计器当前渲染的是预览 XML；确认保存仍应保存预览前的版本。
  const saveXml = designerPreviewData.value ? bpmnXml.value : str;
  bpmnXml.value = saveXml;

  // 检查是否为新模型（AI 生成的流程）
  if (!designerForm.modelId) {
    // 新模型，先弹出表单让用户填写模型信息
    dialog.visible = true;
    dialog.title = "新增模型";
    form.value = {
      ...createInitFormData(),
      modelName: designerForm.form.processName || '未命名流程',
      bpmnXml: saveXml,
      aiDependencies: stagedDesign.value,
      category: stagedDesign.value?.categoryCode,
      modelKey: designerForm.form.processKey || `Process_${new Date().getTime()}`
    };
    return;
  }

  // 已有模型，直接询问是否保存为新版本
  let dataBody = {
    modelId: designerForm.modelId,
    bpmnXml: saveXml
  }
  try {
    await proxy.$modal.confirm('是否将此模型保存为新版本？', {
      distinguishCancelAndClose: true
    })
    await confirmSave(dataBody, true)
  } catch (action) {
    // 取消按钮 = 不新建版本直接保存；右上角关闭/ESC = 放弃保存
    if (action === 'cancel') {
      await confirmSave(dataBody, false)
    }
  }
}
const confirmSave = async (body, newVersion) => {
  if (designerLoading.value) return;
  designerLoading.value = true;
  try {
    if (stagedDesign.value) designerSaveId ??= createRequestId();
    await saveModel({ ...body, newVersion, aiDependencies: stagedDesign.value, requestId: designerSaveId });
    designerSaveId = undefined;
    getCategoryList();
    getList();
    proxy.$modal.msgSuccess("保存成功");
    // 流程设计已落定，本轮 AI 会话结束
    aiDesignDialogRef.value?.clearMessages();
    skipDesignerCloseConfirm.value = true;
    persistedBpmnXml.value = body.bpmnXml;
    designerLoading.value = false;
    designer.visible = false;
  } catch (error) {
    designerLoading.value = false;
    // 保存失败时不关闭设计器，不刷新页面
  }
}

const normalizeFlowXml = (xml) => String(xml || '')
  .replace(/<bpmndi:BPMNDiagram[\s\S]*?<\/bpmndi:BPMNDiagram>/g, '')
  .replace(/<BPMNDiagram[\s\S]*?<\/BPMNDiagram>/g, '')
  .replace(/>\s+</g, '><')
  .trim();

const onDesignerLoaded = async () => {
  if (designerReady.value) return;
  const editor = modelDesignerRef.value;
  const initialXml = await editor?.getCurrentXml();
  if (editor !== modelDesignerRef.value || !initialXml) return;
  persistedBpmnXml.value = initialXml;
  designerReady.value = true;
  if (demoSession.value) {
    initialPrompt.value = FLOW_DEMO_PROMPT;
    await handleAiDesign();
  }
};

const beforeCloseDesigner = async (done) => {
  if (skipDesignerCloseConfirm.value) {
    skipDesignerCloseConfirm.value = false;
    done();
    return;
  }
  const closeAndClearSession = async () => {
    await aiDesignDialogRef.value?.clearMessages?.();
    done();
  };
  // 快速体验只能看不能存：以预览态直接关闭，不弹「未保存」确认
  if (demoSession.value) {
    await closeAndClearSession();
    return;
  }
  const current = await modelDesignerRef.value?.getCurrentXml?.();
  if (!designerReady.value || !current || normalizeFlowXml(current) === normalizeFlowXml(persistedBpmnXml.value)) {
    await closeAndClearSession();
    return;
  }
  proxy.$modal.confirm('当前流程存在未保存的设计，确定关闭吗？', '提示')
    .then(() => closeAndClearSession())
    .catch(() => {});
};

const categoryFormat = (row) => {
  var category = categoryOptions.value.find(function(k) {
        return k.code === row.category;
    });
    return category ? category.categoryName : '';
}

/** 基础信息表单 AI 设计按钮 */
const handleAiDesignBasic = () => {
  aiDesignBasicVisible.value = true;
};

/** 基础信息表单 AI 填充（兼容后端蛇形与版本快照的驼峰字段） */
const handleAiFillBasic = (data) => {
  if (!data) return;
  form.value.aiDependencies = data.aiDependencies;
  basicSaveId = undefined;
  const flowName = data.flow_name || data.modelName;
  if (flowName) {
    form.value.modelName = flowName;
  }
  const category = data.code || data.category;
  if (category) {
    form.value.category = category;
  }
  if (data.description) {
    form.value.description = data.description;
  }
  // 值有效才覆盖：后端可能返回 flow_key: null，直接赋值会清空模型标识
  const flowKey = data.flow_key || data.modelKey;
  if (flowKey) {
    form.value.modelKey = flowKey;
  }
};

/** AI 浮窗每轮发送前调用的最新基线：画布 XML + 流程基本信息 */
const getCurrentBaseline = async () => {
  let latestXml = designerFlowInfo.value.bpmnXml;
  if (modelDesignerRef.value) {
    const xml = await modelDesignerRef.value.getCurrentXml();
    if (xml) latestXml = xml;
  }
  return {
    ...designerFlowInfo.value,
    modelId: designerForm.modelId,
    modelName: designerForm.form.processName || designerFlowInfo.value.modelName || '',
    modelKey: designerForm.form.processKey || designerFlowInfo.value.modelKey || '',
    bpmnXml: latestXml,
    aiDependencies: stagedDesign.value,
  };
};

/** 可视化设计 AI 设计按钮：同步最新画布后打开浮窗 */
const handleAiDesign = async () => {
  designerFlowInfo.value = await getCurrentBaseline();
  bpmnXml.value = designerFlowInfo.value.bpmnXml;
  // 等待 Vue 更新后再打开弹窗
  await nextTick();
  aiDesignVisible.value = true;
};

/** 可视化设计 AI 填充（兼容后端蛇形与版本快照的驼峰字段） */
const handleAiFill = (data) => {
  if (!data) return;
  stagedDesign.value = data.aiDependencies;
  designerSaveId = undefined;
  // 填充 BPMN XML 到设计器
  const xml = data.bpmn_xml || data.bpmnXml;
  if (xml && xml.trim()) {
    bpmnXml.value = xml;
  }
  // 填充流程基本信息
  const flowName = data.flow_name || data.flowName;
  if (flowName) {
    designerForm.form.processName = flowName;
  }
  designerPreviewData.value = null;
};

const handleAiPreview = (data) => {
  designerPreviewData.value = data;
};

const discardAiPreview = () => {
  designerPreviewData.value = null;
};

/** AI 预览 XML 渲染失败：丢弃预览回退到上一次有效设计，避免保存空图 */
const onAiImportError = () => {
  if (!designerPreviewData.value) return;
  designerPreviewData.value = null;
  proxy?.$modal.msgError('AI 生成的流程图形渲染失败，已回退到上一次有效的设计');
};

/** AI 生成状态：开始/结束 */
const onAiDesigning = (val) => {
  aiDesigning.value = val;
  if (val) aiDesignProgress.value = '';
};

/** AI 阶段进度文案 */
const onAiProgress = (msg) => {
  aiDesignProgress.value = msg;
};

// 监听基础信息对话框关闭：只收掉 AI 浮窗，会话保留（保存时才清）
watch(() => dialog.visible, (val) => {
  if (!val) {
    aiDesignBasicVisible.value = false;
  }
});

// 监听设计器关闭：只收掉 AI 浮窗，会话保留（保存时才清）
watch(() => designer.visible, (val) => {
  if (!val) {
    stagedDesign.value = undefined;
    designerPreviewData.value = null;
    designerReady.value = false;
    designerSaveId = undefined;
    aiDesignVisible.value = false;
    aiDesigning.value = false;
    aiDesignProgress.value = '';
    initialPrompt.value = '';
  }
});

watch(() => route.fullPath, () => {
  if (!isFlowDemo(route) || designer.visible || !checkPermi(['workflow:model:designer'])) return;
  designerRequest++;
  const { demo, ...query } = route.query;
  const id = globalThis.crypto?.randomUUID?.() ?? `${Date.now().toString(36)}_${Math.random().toString(36).slice(2)}`;
  demoSession.value = `demo_${id}`;
  reloadIndex.value++;
  skipDesignerCloseConfirm.value = false;
  designerForm.modelId = '';
  designerForm.form.processName = '员工请假审批';
  designerForm.form.processKey = 'demo_leave_approval';
  designerFlowInfo.value = {};
  designerPreviewData.value = null;
  bpmnXml.value = '';
  persistedBpmnXml.value = '';
  designerLoading.value = false;
  designer.title = '快速体验 · 流程设计';
  designer.visible = true;
  router.replace({ path: route.path, query, hash: route.hash });
}, { immediate: true });

onMounted(async () => {
  getCategoryList()
  getList();

  // 恢复 AI 会话历史（如有）
  if (aiSession.hasActiveSession) {
    await aiSession.restoreSession()
  }
});
</script>

<style lang="scss" scoped>
.el-dialog__body {
  max-height: calc(100vh) !important;
  overflow-y: auto;
  overflow-x: hidden;
}

.ai-designer-wrap {
  position: relative;
  min-height: 60vh;
}

.ai-design-mask {
  position: absolute;
  inset: 0;
  z-index: 10;
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  gap: 16px;
  background: rgba(255, 255, 255, 0.72);
  backdrop-filter: blur(2px);
  color: #3b82f6;
  font-size: 14px;
  pointer-events: auto;
}

.ai-design-mask-spinner {
  width: 40px;
  height: 40px;
  border: 4px solid rgba(59, 130, 246, 0.2);
  border-top-color: #3b82f6;
  border-radius: 50%;
  animation: ai-design-spin 0.9s linear infinite;
}

@keyframes ai-design-spin {
  to {
    transform: rotate(360deg);
  }
}

.process-preview-empty {
  min-height: 320px;
  display: flex;
  align-items: center;
  justify-content: center;
}
</style>
