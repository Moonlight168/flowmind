/*
 * FlowMind 在模型事务内保存 AI 设计依赖。
 */
package com.ruoyi.flowable.workflow.service;

import com.ruoyi.common.core.exception.ServiceException;
import com.ruoyi.common.security.auth.AuthUtil;
import com.ruoyi.flowable.utils.ModelUtils;
import com.ruoyi.flowable.workflow.domain.WfCategory;
import com.ruoyi.flowable.workflow.domain.bo.WfFormBo;
import com.ruoyi.flowable.workflow.domain.dto.WfDesignDependencies;
import lombok.RequiredArgsConstructor;
import org.flowable.bpmn.model.BpmnModel;
import org.flowable.bpmn.model.FlowNode;
import org.flowable.bpmn.model.StartEvent;
import org.flowable.bpmn.model.UserTask;
import org.springframework.stereotype.Service;

import java.util.HashMap;
import java.util.List;
import java.util.Map;
import java.util.Objects;

@Service
@RequiredArgsConstructor
public class WorkflowDesignDependencies {
    private final IWfCategoryService categories;
    private final IWfFormService forms;

    public String category(WfDesignDependencies draft, String currentCategory) {
        if (draft == null || draft.categoryName() == null || draft.categoryName().isBlank()
            || draft.categoryCode() == null || draft.categoryCode().isBlank()) {
            return currentCategory;
        }
        var filter = new WfCategory();
        filter.setCategoryName(draft.categoryName());
        for (var category : categories.queryList(filter)) {
            if (Objects.equals(category.getCategoryName(), draft.categoryName())) {
                return category.getCode();
            }
        }
        AuthUtil.checkPermi("workflow:category:add");
        filter.setCode(draft.categoryCode());
        filter.setRemark("AI 流程设计生成");
        if (!categories.checkCategoryCodeUnique(filter) || categories.insertCategory(filter) != 1) {
            throw new ServiceException("无法保存 AI 分类，请检查分类编码");
        }
        return filter.getCode();
    }

    public boolean bindForms(BpmnModel model, WfDesignDependencies draft) {
        if (draft == null || draft.forms() == null || draft.forms().isEmpty()) {
            return false;
        }
        AuthUtil.checkPermi("workflow:form:add");
        Map<String, FlowNode> nodes = new HashMap<>();
        StartEvent start = ModelUtils.getStartEvent(model);
        if (start != null) nodes.put(start.getId(), start);
        ModelUtils.getAllUserTaskEvent(model).forEach(task -> nodes.put(task.getId(), task));
        boolean changed = false;
        for (var form : draft.forms()) {
            if (form.nodeIds() == null) continue;
            List<FlowNode> targets = form.nodeIds().stream().distinct().map(nodes::get)
                .filter(Objects::nonNull).toList();
            if (targets.isEmpty()) continue;
            String key = insertForm(form);
            for (FlowNode node : targets) {
                if (node instanceof StartEvent event) event.setFormKey(key);
                if (node instanceof UserTask task) task.setFormKey(key);
            }
            changed = true;
        }
        return changed;
    }

    private String insertForm(WfDesignDependencies.FormDraft draft) {
        if (draft.name() == null || draft.name().isBlank() || draft.content() == null) {
            throw new ServiceException("AI 表单内容不完整");
        }
        var form = new WfFormBo();
        form.setFormName(draft.name());
        form.setContent(draft.content());
        form.setRemark("AI 流程设计生成");
        if (forms.insertForm(form) != 1 || form.getFormId() == null) {
            throw new ServiceException("无法保存 AI 表单");
        }
        return "key_" + form.getFormId();
    }
}
