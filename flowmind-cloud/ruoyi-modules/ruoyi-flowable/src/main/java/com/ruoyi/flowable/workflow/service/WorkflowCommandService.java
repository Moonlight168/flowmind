/*
 * FlowMind 流程命令的事务性去重。
 */
package com.ruoyi.flowable.workflow.service;

import com.ruoyi.common.core.exception.ServiceException;
import com.ruoyi.common.security.utils.SecurityUtils;
import lombok.RequiredArgsConstructor;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;

import java.util.function.Supplier;

@Service
@RequiredArgsConstructor
public class WorkflowCommandService {
    private final JdbcTemplate jdbc;

    @Transactional
    public String execute(String command, String requestId, Supplier<String> action) {
        if (requestId == null) {
            return action.get();
        }
        if (!requestId.matches("[a-zA-Z0-9-]{16,64}")) {
            throw new ServiceException("申请编号格式有误");
        }
        long userId = SecurityUtils.getUserId();
        jdbc.update("""
            INSERT INTO wf_command (user_id, command_name, request_id) VALUES (?, ?, ?)
            ON DUPLICATE KEY UPDATE request_id = request_id
            """, userId, command, requestId);
        String result = jdbc.queryForObject("""
            SELECT result FROM wf_command
            WHERE user_id = ? AND command_name = ? AND request_id = ? FOR UPDATE
            """, String.class, userId, command, requestId);
        if (result != null) {
            return result;
        }
        result = action.get();
        jdbc.update("""
            UPDATE wf_command SET result = ?
            WHERE user_id = ? AND command_name = ? AND request_id = ?
            """, result, userId, command, requestId);
        return result;
    }
}
