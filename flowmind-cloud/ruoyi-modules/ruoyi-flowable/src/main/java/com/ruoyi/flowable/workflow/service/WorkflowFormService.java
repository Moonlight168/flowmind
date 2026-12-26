/*
 * FlowMind 已部署表单快照与流程变量校验。
 */
package com.ruoyi.flowable.workflow.service;

import com.baomidou.mybatisplus.core.conditions.query.LambdaQueryWrapper;
import com.fasterxml.jackson.databind.JsonNode;
import com.fasterxml.jackson.databind.ObjectMapper;
import com.ruoyi.common.core.exception.ServiceException;
import com.ruoyi.flowable.common.constant.ProcessConstants;
import com.ruoyi.flowable.utils.JsonUtils;
import com.ruoyi.flowable.workflow.domain.WfDeployForm;
import com.ruoyi.flowable.workflow.mapper.WfDeployFormMapper;
import lombok.RequiredArgsConstructor;
import org.springframework.stereotype.Service;

import java.util.HashSet;
import java.util.Map;
import java.util.Set;

@Service
@RequiredArgsConstructor
public class WorkflowFormService {
    private final WfDeployFormMapper deployForms;
    private final ObjectMapper json;

    public WfDeployForm find(String deploymentId, String nodeId, String formKey) {
        if (formKey == null || formKey.isBlank()) {
            return null;
        }
        return deployForms.selectOne(new LambdaQueryWrapper<WfDeployForm>()
            .eq(WfDeployForm::getDeployId, deploymentId)
            .eq(WfDeployForm::getNodeKey, nodeId)
            .eq(WfDeployForm::getFormKey, formKey));
    }

    public void validate(String deploymentId, String nodeId, String formKey, Map<String, Object> variables) {
        if (variables != null && variables.keySet().stream().anyMatch(ProcessConstants.RESERVED_VARIABLES::contains)) {
            throw new ServiceException("表单不能修改系统流程变量");
        }
        if (formKey == null || formKey.isBlank()) {
            return;
        }
        WfDeployForm form = find(deploymentId, nodeId, formKey);
        if (form == null || form.getContent() == null) {
            throw new ServiceException("当前节点缺少已部署的表单快照");
        }
        JsonNode model = JsonUtils.parseObject(form.getContent(), JsonNode.class);
        JsonNode values = json.valueToTree(variables == null ? Map.of() : variables);
        JsonNode widgets = model.path("widgetList");
        if (widgets.isArray()) {
            validateFields(widgets, values);
        } else {
            validateFields(model.path("fields"), values);
        }
    }

    static void validateFields(JsonNode widgets, JsonNode values) {
        Set<String> fields = new HashSet<>();
        visit(widgets, values, fields);
        values.fieldNames().forEachRemaining(name -> {
            if (!fields.contains(name)) {
                throw new ServiceException("字段「" + name + "」不在已部署表单中");
            }
        });
    }

    private static void visit(JsonNode node, JsonNode values, Set<String> fields) {
        if (node.isArray()) {
            node.forEach(child -> visit(child, values, fields));
        } else if (node.isObject()) {
            JsonNode options = node.path("options");
            JsonNode legacy = node.path("__config__");
            String type = node.path("type").asText();
            if ("sub-form".equals(type) || "grid-sub-form".equals(type)) {
                validateRows(node, options, values, fields);
            } else {
                if (node.path("formItemFlag").asBoolean()) {
                    validateField(options.path("name").asText(), type, options, values, fields);
                } else if (node.has("__vModel__")) {
                    validateField(node.path("__vModel__").asText(), legacy.path("tag").asText(), legacy, values, fields);
                }
                for (String key : Set.of("widgetList", "cols", "rows", "cells", "tabs", "children")) {
                    visit(node.path(key), values, fields);
                }
                visit(legacy.path("children"), values, fields);
            }
        }
    }

    private static void validateRows(JsonNode node, JsonNode options, JsonNode values, Set<String> fields) {
        String name = options.path("name").asText();
        validateField(name, "sub-form", options, values, fields);
        JsonNode rows = values.path(name);
        if (rows.isArray()) {
            for (JsonNode row : rows) {
                if (!row.isObject()) {
                    invalid(name);
                }
                validateFields(node.path("widgetList"), row);
            }
        }
    }

    private static void validateField(String name, String type, JsonNode options, JsonNode values, Set<String> fields) {
        if (name.isBlank()) {
            return;
        }
        fields.add(name);
        JsonNode value = values.path(name);
        if (value.isMissingNode() || value.isNull() || value.isTextual() && value.asText().isBlank()
            || value.isArray() && value.isEmpty()) {
            if (options.path("required").asBoolean() && !options.path("hidden").asBoolean()) {
                throw new ServiceException("请填写「" + options.path("label").asText(name) + "」");
            }
            return;
        }
        if (!validType(type, options, value)) {
            invalid(name);
        }
        if (value.isTextual() && (value.asText().length() < options.path("minLength").asInt(0)
            || value.asText().length() > options.path("maxLength").asInt(Integer.MAX_VALUE))) {
            invalid(name);
        }
        if (value.isNumber() && (value.asDouble() < options.path("min").asDouble(-Double.MAX_VALUE)
            || value.asDouble() > options.path("max").asDouble(Double.MAX_VALUE))) {
            invalid(name);
        }
        validateOptions(name, type, options, value);
    }

    private static boolean validType(String type, JsonNode options, JsonNode value) {
        return switch (type) {
            case "number", "rate", "el-input-number", "el-rate" -> value.isNumber();
            case "slider", "el-slider" -> options.path("range").asBoolean()
                ? value.isArray() && value.size() == 2 && value.get(0).isNumber() && value.get(1).isNumber()
                : value.isNumber();
            case "input", "textarea", "el-input" -> value.isTextual();
            case "date", "time" -> value.isTextual() || value.isNumber();
            case "switch", "el-switch" -> value.isBoolean()
                || value.equals(options.path("activeValue")) || value.equals(options.path("inactiveValue"));
            case "checkbox", "el-checkbox-group", "sub-form", "picture-upload", "file-upload" -> value.isArray();
            case "date-range", "time-range" -> value.isArray() && value.size() == 2
                && value.get(0).isValueNode() && value.get(1).isValueNode();
            case "select", "el-select" -> options.path("multiple").asBoolean() ? value.isArray() : value.isValueNode();
            case "radio", "el-radio-group" -> value.isValueNode();
            default -> true;
        };
    }

    private static void validateOptions(String name, String type, JsonNode options, JsonNode value) {
        if (!Set.of("radio", "checkbox", "select").contains(type) || options.path("remote").asBoolean()
            || options.path("allowCreate").asBoolean()) {
            return;
        }
        JsonNode choices = options.path("optionItems");
        if (!choices.isArray() || choices.isEmpty()) {
            return;
        }
        Set<JsonNode> allowed = new HashSet<>();
        choices.forEach(choice -> allowed.add(choice.path("value")));
        if (value.isArray()) {
            value.forEach(item -> {
                if (!allowed.contains(item)) invalid(name);
            });
        } else if (!allowed.contains(value)) {
            invalid(name);
        }
    }

    private static void invalid(String name) {
        throw new ServiceException("字段「" + name + "」的值不符合表单规则");
    }
}
