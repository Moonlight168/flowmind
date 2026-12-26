<template>
 <div class="app-container">
      <div class="search" v-show="showSearch">
        <el-form :model="queryParams" ref="queryFormRef" :inline="true" label-width="68px">
          <el-form-item label="流程标识" prop="processKey">
            <el-input v-model="queryParams.processKey" placeholder="请输入流程标识" clearable @keyup.enter="handleQuery" />
          </el-form-item>
          <el-form-item label="流程名称" prop="processName">
            <el-input v-model="queryParams.processName" placeholder="请输入流程名称" clearable @keyup.enter="handleQuery" />
          </el-form-item>
          <el-form-item label="流程分类" prop="category">
            <el-select v-model="queryParams.category" clearable placeholder="流程分类"  style="width: 240px">
              <el-option v-for="item in categoryOptions" :key="item.categoryId" :label="item.categoryName" :value="item.code" />
            </el-select>
          </el-form-item>
          <el-form-item label="状态" prop="state">
            <el-select v-model="queryParams.state" clearable placeholder="请选择状态"  style="width: 240px">
              <el-option :key="1" label="激活" value="active" />
              <el-option :key="2" label="挂起" value="suspended" />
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
            <el-button type="danger" plain icon="Delete" :disabled="multiple" @click="handleDelete()" v-hasPermi="['workflow:deploy:remove']">
              删除
            </el-button>
          </el-col>
          <right-toolbar v-model:showSearch="showSearch" @queryTable="getList"></right-toolbar>
        </el-row>
      </template>

      <el-table v-loading="loading" fit :data="deployList" @selection-change="handleSelectionChange">
        <el-table-column type="selection" width="55" align="center" />
        <el-table-column label="流程标识" align="center" prop="processKey" :show-overflow-tooltip="true" />
        <el-table-column label="流程名称" align="center" prop="processName" :show-overflow-tooltip="true" />
        <el-table-column label="流程分类" align="center" prop="categoryName" :formatter="categoryFormat" />
        <el-table-column label="流程版本" align="center">
          <template #default="scope">
            <el-tag size="small">v{{ scope.row.version }}</el-tag>
          </template>
        </el-table-column>
        <el-table-column label="状态" align="center">
          <template #default="scope">
            <el-tag type="success" v-if="!scope.row.suspended">激活</el-tag>
            <el-tag type="warning" v-if="scope.row.suspended">挂起</el-tag>
          </template>
        </el-table-column>
        <el-table-column label="部署时间" align="center" prop="deploymentTime" width="180" >
          <template #default="scope">
              {{  parseTime(scope.row.deploymentTime, '{y}-{m}-{d}  {h}:{i}:{s}')}}
          </template>
        </el-table-column>
        <el-table-column label="操作" align="center" class-name="small-padding fixed-width">
          <template #default="scope">
            <el-tooltip content="版本管理" placement="top">
              <el-button link type="primary" icon="PriceTag" title="版本管理" aria-label="版本管理" @click="handlePublish(scope.row)" v-hasPermi="['workflow:deploy:list']"></el-button>
            </el-tooltip>
            <el-tooltip content="删除" placement="top">
              <el-button link type="primary" icon="Delete" title="删除" aria-label="删除" @click="handleDelete(scope.row)" v-hasPermi="['workflow:deploy:remove']"></el-button>
            </el-tooltip>
          </template>
        </el-table-column>
      </el-table>
      <pagination v-show="total > 0" :total="total" v-model:page="queryParams.pageNum" v-model:limit="queryParams.pageSize" @pagination="getList" />
    </el-card>

<!--    &lt;!&ndash; 流程图对话框 &ndash;&gt;-->
<!--    <el-dialog :title="processDialog.title" v-model="processDialog.visible" width="500px" append-to-body>-->
<!--      <process-viewer :key="`designer-${processView.index}`" :xml="processView.xmlData" :style="{height: '400px'}" />-->
<!--    </el-dialog>-->

    <!-- 流程图预览 -->
    <el-dialog :title="processDialog.title" v-model="processDialog.visible" width="70%" append-to-body destroy-on-close>
      <div v-loading="processView.loading" class="process-preview-wrap">
        <ProcessViewer v-if="processView.xmlData" :key="`designer-${processView.index}`" :xml="processView.xmlData" :style="{ height: '600px' }" />
        <el-empty v-else-if="!processView.loading" description="暂无可预览的流程图" />
      </div>
    </el-dialog>

    <!-- 版本管理 -->
    <el-dialog title="版本管理" v-model="publishDialog.visible" width="700px" append-to-body>
      <el-table v-loading="publishLoading" :data="publishList">
        <el-table-column label="流程标识" align="center" prop="processKey" :show-overflow-tooltip="true" />
        <el-table-column label="流程名称" align="center" :show-overflow-tooltip="true">
          <template #default="scope">
            <a class="link-type"  @click="handleProcessView(scope.row)">
              <span>{{ scope.row.processName }}</span>
            </a>
          </template>
        </el-table-column>
        <el-table-column label="流程版本" align="center">
          <template #default="scope">
            <el-tag size="small">v{{ scope.row.version }}</el-tag>
          </template>
        </el-table-column>
        <el-table-column label="状态" align="center">
          <template #default="scope">
            <el-tag type="success" v-if="!scope.row.suspended">激活</el-tag>
            <el-tag type="warning" v-if="scope.row.suspended">挂起</el-tag>
          </template>
        </el-table-column>
        <el-table-column label="操作" align="center" class-name="small-padding fixed-width">
          <template #default="scope">
            <el-tooltip content="挂起" placement="top">
              <el-button link type="primary" icon="VideoPause" title="挂起" aria-label="挂起" @click="handleChangeState(scope.row, 'suspended')" v-hasPermi="['workflow:deploy:status']"></el-button>
            </el-tooltip>
            <el-tooltip content="激活" placement="top">
              <el-button link type="primary" icon="VideoPlay" title="激活" aria-label="激活" @click="handleChangeState(scope.row, 'active')" v-hasPermi="['workflow:deploy:status']"></el-button>
            </el-tooltip>
            <el-tooltip content="删除" placement="top">
              <el-button link type="primary" icon="Delete" title="删除" aria-label="删除" @click="handleDelete(scope.row)" v-hasPermi="['workflow:deploy:remove']"></el-button>
            </el-tooltip>
          </template>
        </el-table-column>
      </el-table>
      <pagination v-show="publishTotal > 0" :total="publishTotal" v-model:page="publishQuery.pageNum" v-model:limit="publishQuery.pageSize" @pagination="getPublishList" />
    </el-dialog>
  </div>
</template>

<script setup name="Deploy" lang="js">
import { listAllCategory } from '@/api/workflow/category'
import { listDeploy, listPublish, getBpmnXml, changeState, delDeploy } from '@/api/workflow/deploy'
import { ElForm } from 'element-plus';
import ProcessViewer from '@/components/ProcessViewer';

const { proxy } = getCurrentInstance() ;

const categoryOptions = ref([]);

const deployList = ref([]);
const loading = ref(true);
const showSearch = ref(true)
const ids = ref([]);
const single = ref(true);
const multiple = ref(true);
const total = ref(0);
const publishList = ref([]);
const publishLoading = ref(true);
const publishTotal = ref(0);

const queryFormRef = ref();
const processDialog = reactive({
  visible: false,
  title: ''
});
const processView = reactive({
  xmlData: '',
  loading: false,
  index: 0
});
const publishDialog = reactive({
  visible: false,
  title: ''
});
const data = reactive({
  form: {},
  queryParams: {
    pageNum: 1,
    pageSize: 10,
    processKey: '',
    processName: '',
    category: ''
  },
  rules: {}
});
const { queryParams } = toRefs(data);
const publishQuery = reactive({
  pageNum: 1,
  pageSize: 10,
  processKey: ''
});

/** 查询流程分类列表 */
const getCategoryList = async () => {
  const res = await listAllCategory();
  categoryOptions.value = res.data;
};

const getList = async () => {
  loading.value = true;
  const res = await listDeploy(queryParams.value);
  deployList.value = res.rows;
  total.value = res.total;
  loading.value = false;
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
  ids.value = selection.map(item => item.deploymentId);
  single.value = selection.length != 1;
  multiple.value = !selection.length;
}
/** 删除按钮操作 */
const handleDelete = async (row) => {
  const deploymentIds = row?.deploymentId || ids.value;
  const message = row
    ? `是否确认删除流程部署「${row.processName || row.processKey || row.deploymentId}」？`
    : `是否确认删除选中的 ${ids.value.length} 个流程部署？`;
  await proxy.$modal.confirm(message);
  await delDeploy(deploymentIds);
  await getList();
  if (publishDialog.visible) {
    await getPublishList();
  }
  proxy.$modal.msgSuccess("删除成功");
}
const getPublishList = async () => {
  publishLoading.value = true;
  const res = await listPublish(publishQuery);
  publishList.value = res.rows;
  publishTotal.value = res.total;
  publishLoading.value = false;
}
const handlePublish = (row) => {
  publishQuery.processKey = row.processKey;
  publishQuery.pageNum = 1;
  publishDialog.visible = true;
  getPublishList();
}
const handleProcessView = async (row) => {
  if (!row?.definitionId) {
    proxy.$modal.msgWarning("缺少流程定义信息，无法预览流程图");
    return;
  }
  processDialog.title = `流程图 - ${row.processName || row.processKey || ''}`;
  processDialog.visible = true;
  processView.xmlData = '';
  processView.loading = true;
  try {
    const res = await getBpmnXml(row.definitionId);
    processView.xmlData = res?.data || '';
    processView.index += 1;
    if (!processView.xmlData) {
      proxy.$modal.msgWarning("暂无可预览的流程图");
    }
  } catch (error) {
    proxy.$modal.msgError("流程图加载失败，请稍后重试");
  } finally {
    processView.loading = false;
  }
}
const handleChangeState = async (row, state) => {
  const params = {
    definitionId: row.definitionId,
    state: state
  }
  await changeState(params);
  proxy.$modal.msgSuccess("操作成功");
  await Promise.all([getPublishList(), getList()]);
}

const categoryFormat = (row) => {
  var category = categoryOptions.value.find(function(k) {
        return k.code === row.category;
    });
    return category ? category.categoryName : '';
}

onMounted(() => {
  getCategoryList();
  getList();
})
</script>

<style scoped>
.process-preview-wrap {
  min-height: 320px;
}
</style>
