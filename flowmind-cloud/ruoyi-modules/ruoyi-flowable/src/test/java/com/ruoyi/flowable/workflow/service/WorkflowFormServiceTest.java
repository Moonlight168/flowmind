/*
 * FlowMind 已部署表单校验回归。
 */
package com.ruoyi.flowable.workflow.service;

import com.fasterxml.jackson.databind.JsonNode;
import com.fasterxml.jackson.databind.ObjectMapper;
import com.ruoyi.common.core.exception.ServiceException;
import org.junit.jupiter.api.Test;

import static org.junit.jupiter.api.Assertions.assertDoesNotThrow;
import static org.junit.jupiter.api.Assertions.assertThrows;

class WorkflowFormServiceTest {
    private final ObjectMapper json = new ObjectMapper();

    @Test
    void validatesNestedFieldsAgainstPublishedOptions() throws Exception {
        JsonNode widgets = json.readTree("""
            [{"type":"grid","cols":[{"widgetList":[
                {"type":"number","formItemFlag":true,
                 "options":{"name":"days","required":true,"min":1,"max":30}},
                {"type":"select","formItemFlag":true,
                 "options":{"name":"type","optionItems":[{"value":"annual"},{"value":"sick"}]}}
            ]}]}]
            """);
        assertDoesNotThrow(() -> validate(widgets, "{\"days\":3,\"type\":\"annual\"}"));
        assertThrows(ServiceException.class, () -> validate(widgets, "{}"));
        assertThrows(ServiceException.class, () -> validate(widgets, "{\"days\":31}"));
        assertThrows(ServiceException.class, () -> validate(widgets, "{\"days\":\"3\"}"));
        assertThrows(ServiceException.class, () -> validate(widgets, "{\"days\":3,\"type\":\"other\"}"));
        assertThrows(ServiceException.class, () -> validate(widgets, "{\"days\":3,\"other\":true}"));
    }

    @Test
    void validatesRepeatedRowsIndependently() throws Exception {
        JsonNode widgets = json.readTree("""
            [{"type":"sub-form","options":{"name":"items"},"widgetList":[
                {"type":"input","formItemFlag":true,"options":{"name":"title","required":true}}
            ]}]
            """);
        assertDoesNotThrow(() -> validate(widgets, "{\"items\":[{\"title\":\"设备\"}]}"));
        assertThrows(ServiceException.class, () -> validate(widgets, "{\"items\":[{\"title\":\"设备\"},{}]}"));
    }

    private void validate(JsonNode widgets, String values) throws Exception {
        WorkflowFormService.validateFields(widgets, json.readTree(values));
    }
}
