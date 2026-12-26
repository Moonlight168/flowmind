/*
 * FlowMind 由 AI 设计器暂存、随模型一起保存的依赖。
 */
package com.ruoyi.flowable.workflow.domain.dto;

import java.util.List;

public record WfDesignDependencies(String categoryName, String categoryCode, List<FormDraft> forms) {
    public record FormDraft(String name, String content, List<String> nodeIds) {
    }
}
