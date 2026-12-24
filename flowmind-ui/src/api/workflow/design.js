import request from '@/utils/request'
import { postSse } from '@/utils/sse'

export function clearDesignState(designType, threadId, mode = 'design') {
  return request({
    url: '/flowmind-ai/design/state/' + designType,
    method: 'delete',
    // 清会话是收尾动作，失败不打扰用户，由调用方 console 记录
    silent: true,
    params: { ...(threadId ? { thread_id: threadId } : {}), mode }
  })
}

/**
 * 回退设计会话历史：把后端 checkpoint 的对话裁剪到 message_count 条。
 * 版本覆盖（应用变更）后调用，丢弃旧分支对话。
 */
export function rollbackDesignState(designType, data) {
  return request({
    url: '/flowmind-ai/design/state/' + designType + '/rollback',
    method: 'post',
    // 回退是应用成功后的后台收尾：失败只记控制台，不能再弹「后端接口连接异常」
    silent: true,
    data
  })
}

/**
 * 流式设计（SSE）：POST + 逐条解析后端推送的进度/done 事件
 *
 * @param {string} designType - 'category' | 'flow' | 'form'
 * @param {object} data - 请求体 { user_input, current_form_data, mode }
 * @param {function} onEvent - 回调，逐条接收事件对象
 *   进度事件：{ type: 'progress', phase, message }
 *   完成事件：{ type: 'done', status, form_data, operations, validation, trace_id }
 *   错误事件：{ type: 'error', message }
 */
export async function designStream(designType, data, onEvent, signal) {
  return postSse(`/flowmind-ai/design/${designType}`, data, onEvent, { signal })
}
