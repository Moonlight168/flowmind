package com.ruoyi.flowable.workflow.service.impl;

import com.ruoyi.common.core.exception.ServiceException;
import com.ruoyi.common.core.utils.SpringUtils;
import com.ruoyi.common.security.auth.AuthUtil;
import com.ruoyi.common.security.service.TokenService;
import com.ruoyi.flowable.utils.ModelUtils;
import com.ruoyi.flowable.utils.TaskUtils;
import com.ruoyi.flowable.workflow.domain.bo.WfFormBo;
import com.ruoyi.flowable.workflow.domain.bo.WfModelBo;
import com.ruoyi.flowable.workflow.domain.dto.WfDesignDependencies;
import com.ruoyi.flowable.workflow.service.IWfCategoryService;
import com.ruoyi.flowable.workflow.service.IWfCopyService;
import com.ruoyi.flowable.workflow.service.IWfDeployFormService;
import com.ruoyi.flowable.workflow.service.IWfDraftService;
import com.ruoyi.flowable.workflow.service.IWfFormService;
import com.ruoyi.flowable.workflow.service.WorkflowDesignDependencies;
import com.ruoyi.flowable.workflow.service.WorkflowFormService;
import com.ruoyi.system.api.RemoteUserService;
import org.flowable.engine.ProcessEngine;
import org.flowable.engine.ProcessEngineConfiguration;
import org.junit.jupiter.api.AfterAll;
import org.junit.jupiter.api.BeforeAll;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.params.ParameterizedTest;
import org.junit.jupiter.params.provider.ValueSource;
import org.springframework.test.util.ReflectionTestUtils;

import java.util.HashMap;
import java.util.List;
import java.util.Map;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertNotNull;
import static org.junit.jupiter.api.Assertions.assertThrows;
import static org.junit.jupiter.api.Assertions.assertTrue;
import static org.mockito.ArgumentMatchers.any;
import static org.mockito.ArgumentMatchers.anyString;
import static org.mockito.Mockito.mock;
import static org.mockito.Mockito.mockStatic;
import static org.mockito.Mockito.when;

/** 使用真实流程引擎验证发起人表达式和待办创建。 */
class WfProcessStartTest {
    private static ProcessEngine engine;

    @BeforeAll
    static void openEngine() {
        engine = ProcessEngineConfiguration.createStandaloneInMemProcessEngineConfiguration()
            .setJdbcUrl("jdbc:h2:mem:flowmind_start_test")
            .setDatabaseSchemaUpdate(ProcessEngineConfiguration.DB_SCHEMA_UPDATE_TRUE)
            .setAsyncExecutorActivate(false)
            .buildProcessEngine();
    }

    @AfterAll
    static void closeEngine() {
        if (engine != null) {
            engine.close();
        }
    }

    @ParameterizedTest
    @ValueSource(strings = {"initiator", "INITIATOR"})
    void deployedProcessCreatesApprovalForAuthenticatedSubmitter(String variable) {
        var repository = engine.getRepositoryService();
        String deployment = repository.createDeployment()
            .addString("leave.bpmn20.xml", design("leave", variable, " flowable:formKey=\"key_1\""))
            .deploy().getId();
        String definition = repository.createProcessDefinitionQuery().deploymentId(deployment).singleResult().getId();
        var taskService = new WfTaskServiceImpl(mock(RemoteUserService.class), mock(IWfCopyService.class));
        ReflectionTestUtils.setField(taskService, "taskService", engine.getTaskService());
        ReflectionTestUtils.setField(taskService, "identityService", engine.getIdentityService());
        var service = new WfProcessServiceImpl(taskService, null, null, null, null, mock(IWfDraftService.class));
        ReflectionTestUtils.setField(service, "repositoryService", repository);
        ReflectionTestUtils.setField(service, "runtimeService", engine.getRuntimeService());
        ReflectionTestUtils.setField(service, "identityService", engine.getIdentityService());
        ReflectionTestUtils.setField(service, "workflowForms", mock(WorkflowFormService.class));

        try (var user = mockStatic(TaskUtils.class)) {
            user.when(TaskUtils::getUserId).thenReturn("42");
            var variables = new HashMap<String, Object>(Map.of("initiator", "999", "INITIATOR", "999"));
            String instance = service.startProcessByDefId(definition, variables);
            var task = engine.getTaskService().createTaskQuery().processInstanceId(instance).singleResult();
            assertNotNull(task);
            assertEquals("approve", task.getTaskDefinitionKey());
            assertEquals("42", task.getAssignee());
        }
    }

    @Test
    void saveRejectsAStaleCanvasAndDeploysTheDraftStartForm() {
        var repository = engine.getRepositoryService();
        var model = repository.newModel();
        model.setKey("draft_leave");
        model.setName("请假");
        repository.saveModel(model);

        var forms = mock(IWfFormService.class);
        when(forms.insertForm(any(WfFormBo.class))).thenAnswer(call -> {
            call.getArgument(0, WfFormBo.class).setFormId(17L);
            return 1;
        });
        var deployForms = mock(IWfDeployFormService.class);
        when(deployForms.saveInternalDeployForm(anyString(), any())).thenReturn(true);
        var dependencies = new WorkflowDesignDependencies(mock(IWfCategoryService.class), forms);
        var service = new WfModelServiceImpl(forms, deployForms, mock(IWfDraftService.class), dependencies);
        ReflectionTestUtils.setField(service, "repositoryService", repository);

        var request = new WfModelBo();
        request.setModelId(model.getId());
        request.setBpmnXml(design("another_model", "initiator", ""));
        assertThrows(ServiceException.class, () -> service.saveModel(request));
        request.setBpmnXml(design(model.getKey(), "initiator", ""));
        request.setAiDependencies(new WfDesignDependencies(null, null,
            List.of(new WfDesignDependencies.FormDraft("请假", "{}", List.of("start")))));
        try (var beans = mockStatic(SpringUtils.class)) {
            beans.when(() -> SpringUtils.getBean(TokenService.class)).thenReturn(mock(TokenService.class));
            try (var permissions = mockStatic(AuthUtil.class)) {
                service.saveModel(request);
                assertTrue(service.deployModel(model.getId()));
            }
        }
        var deployed = repository.createProcessDefinitionQuery().processDefinitionKey(model.getKey()).singleResult();
        var start = ModelUtils.getStartEvent(repository.getBpmnModel(deployed.getId()));
        assertEquals("key_17", start.getFormKey());
    }

    private static String design(String key, String variable, String formAttribute) {
        return """
            <definitions xmlns="http://www.omg.org/spec/BPMN/20100524/MODEL"
                         xmlns:flowable="http://flowable.org/bpmn" targetNamespace="test">
              <process id="%s" name="请假" isExecutable="true">
                <startEvent id="start"%s/>
                <userTask id="approve" name="主管审批" flowable:assignee="${%s}" flowable:dataType="INITIATOR"/>
                <endEvent id="end"/>
                <sequenceFlow id="f1" sourceRef="start" targetRef="approve"/>
                <sequenceFlow id="f2" sourceRef="approve" targetRef="end"/>
              </process>
            </definitions>
            """.formatted(key, formAttribute, variable);
    }
}
