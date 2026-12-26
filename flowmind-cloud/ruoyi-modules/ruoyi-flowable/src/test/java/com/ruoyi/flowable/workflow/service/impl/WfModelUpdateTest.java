package com.ruoyi.flowable.workflow.service.impl;

import com.fasterxml.jackson.databind.ObjectMapper;
import com.ruoyi.common.core.utils.SpringUtils;
import com.ruoyi.flowable.factory.FlowServiceFactory;
import com.ruoyi.flowable.workflow.domain.bo.WfModelBo;
import com.ruoyi.flowable.workflow.service.IWfDeployFormService;
import com.ruoyi.flowable.workflow.service.IWfDraftService;
import com.ruoyi.flowable.workflow.service.IWfFormService;
import com.ruoyi.flowable.workflow.service.WorkflowDesignDependencies;
import org.flowable.engine.RepositoryService;
import org.flowable.engine.repository.Model;
import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.support.DefaultListableBeanFactory;

import java.lang.reflect.Field;

import static org.mockito.ArgumentMatchers.any;
import static org.mockito.Mockito.mock;
import static org.mockito.Mockito.never;
import static org.mockito.Mockito.verify;
import static org.mockito.Mockito.when;

/** 模型编辑必须把名称写回 Flowable 模型，避免前端提示成功但列表仍是旧名。 */
class WfModelUpdateTest {

    @Test
    void updateModelPersistsNameAndCategoryWithoutChangingKey() throws Exception {
        DefaultListableBeanFactory beanFactory = new DefaultListableBeanFactory();
        beanFactory.registerSingleton("objectMapper", new ObjectMapper());
        Field springField = SpringUtils.class.getDeclaredField("beanFactory");
        springField.setAccessible(true);
        springField.set(null, beanFactory);

        RepositoryService repositoryService = mock(RepositoryService.class);
        WorkflowDesignDependencies dependencies = mock(WorkflowDesignDependencies.class);
        when(dependencies.category(any(), any())).thenAnswer(invocation -> invocation.getArgument(1));
        Model model = mock(Model.class);
        when(model.getMetaInfo()).thenReturn("{}");
        when(repositoryService.getModel("m1")).thenReturn(model);

        WfModelServiceImpl service = new WfModelServiceImpl(
            mock(IWfFormService.class),
            mock(IWfDeployFormService.class),
            mock(IWfDraftService.class),
            dependencies
        );
        Field field = FlowServiceFactory.class.getDeclaredField("repositoryService");
        field.setAccessible(true);
        field.set(service, repositoryService);

        WfModelBo bo = new WfModelBo();
        bo.setModelId("m1");
        bo.setModelName("  员工请假审批  ");
        bo.setCategory("hr");
        bo.setDescription("审批流程");
        service.updateModel(bo);

        verify(model).setName("员工请假审批");
        verify(model).setCategory("hr");
        verify(model, never()).setKey(any());
        verify(repositoryService).saveModel(model);
    }
}