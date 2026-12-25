import { beforeEach, describe, expect, it, vi } from 'vitest'
import { flushPromises, mount } from '@vue/test-utils'
import DesignWindow from '@/components/AiChatWindow/design/index.vue'
import { designStream, rollbackDesignState } from '@/api/workflow/design'
import { addForm } from '@/api/workflow/form'
import { activeAiWindow } from '@/utils/aiWindow'
import useUserStore from '@/store/modules/user'
import { FLOW_DEMO_PROMPT, FORM_DEMO_PROMPT } from '@/utils/designDemo'

vi.mock('@/store/modules/user', async () => {
  const { reactive } = await import('vue')
  const user = reactive({ id: '42' })
  return { default: () => user }
})

vi.mock('@/api/workflow/design', () => ({
  designStream: vi.fn(), clearDesignState: vi.fn().mockResolvedValue({}),
  rollbackDesignState: vi.fn().mockResolvedValue({})
}))
vi.mock('@/api/workflow/form', () => ({ addForm: vi.fn() }))
vi.mock('@/api/workflow/category', () => ({
  listCategory: vi.fn().mockResolvedValue({ rows: [] }),
  listAllCategory: vi.fn().mockResolvedValue({ data: [] }),
  addCategory: vi.fn()
}))
vi.mock('@/api/system/user', () => ({
  optionselectUser: vi.fn().mockResolvedValue({
    data: [{ userId: 14, nickName: '苏婉清', userName: 'suwanqing' }]
  })
}))
vi.mock('@/api/system/role', () => ({
  optionselectRole: vi.fn().mockResolvedValue({ data: [] })
}))
vi.mock('@/components/AiChatWindow/assistant/MessageItem.vue', () => ({
  default: { props: ['message'], template: '<span class="message-stub">{{ message.content }}</span>' }
}))

beforeEach(() => {
  vi.clearAllMocks()
  localStorage.clear()
  activeAiWindow.value = null
  useUserStore().id = '42'
})

async function openPreview() {
  vi.mocked(designStream).mockImplementation(async (_type, _data, onEvent) => {
    onEvent({
      type: 'done', status: 'ready', message_count: 3,
      message: '流程「研发变更评审流程」已更新：\n- 测试影响评估：审批人 未设置 → 14',
      form_data: { nodes: [{ id: 'approve' }], bpmn_xml: '' },
      change_details: [{
        label: '修改 1 个节点',
        action: 'update',
        detail: '测试影响评估 · 审批人 未设置 → 14'
      }],
      pending_entities: { forms: [{
        form_name: '审批意见', widgetList: [{ type: 'textarea' }], formConfig: {}, node_ids: ['approve']
      }] }
    })
  })
  const wrapper = mount(DesignWindow, {
    props: { modelValue: true, designType: 'flow', formData: { nodes: [] } },
    global: { stubs: { AiFloatingWindow: { template: '<div><slot /></div>' } } }
  })
  await flushPromises()
  await wrapper.find('.dialog-footer input').setValue('新增审批表单')
  await wrapper.find('.send-button').trigger('click')
  await flushPromises()
  return wrapper
}

describe('AI 设计窗口应用预览', () => {
  it('连续三次空白请假演示携带默认分配请求并能应用 BPMN', async () => {
    const bpmnXml = '<definitions><process><userTask assignee="42"/></process></definitions>'
    vi.mocked(designStream).mockImplementation(async (_type, _data, onEvent) => {
      onEvent({ type: 'done', status: 'ready', form_data: { bpmn_xml: bpmnXml } })
    })
    for (const sessionId of ['demo_one', 'demo_two', 'demo_three']) {
      const wrapper = mount(DesignWindow, {
        props: { modelValue: false, designType: 'flow', leaveDemo: true, sessionId },
        global: { stubs: { AiFloatingWindow: { template: '<div><slot /></div>' } } }
      })
      await wrapper.setProps({ modelValue: true, initialPrompt: FLOW_DEMO_PROMPT })
      await flushPromises()
      expect(designStream).toHaveBeenLastCalledWith('flow', expect.objectContaining({
        user_input: FLOW_DEMO_PROMPT, thread_id: sessionId, leave_demo: true
      }), expect.any(Function), expect.any(AbortSignal))
      await wrapper.findAll('.change-preview__actions button')[1].trigger('click')
      await flushPromises()
      expect(wrapper.emitted('fill')).toEqual([[expect.objectContaining({ bpmn_xml: bpmnXml })]])
      wrapper.unmount()
    }
    expect(designStream).toHaveBeenCalledTimes(3)
    expect(addForm).not.toHaveBeenCalled()
  })

  it('打开快速体验时只发送一次示例，生成预览时不保存表单', async () => {
    const formData = { widgetList: [{ type: 'input' }, { type: 'textarea' }], formConfig: {} }
    vi.mocked(designStream).mockImplementation(async (_type, _data, onEvent) => {
      onEvent({ type: 'done', status: 'ready', form_data: formData })
    })
    const wrapper = mount(DesignWindow, {
      props: { modelValue: false, designType: 'form', sessionId: 'demo_test' },
      global: { stubs: { AiFloatingWindow: { template: '<div><slot /></div>' } } }
    })
    await wrapper.setProps({ modelValue: true, initialPrompt: FORM_DEMO_PROMPT })
    await flushPromises()
    expect(designStream).toHaveBeenCalledTimes(1)
    expect(vi.mocked(designStream).mock.calls[0][1]).toMatchObject({
      user_input: FORM_DEMO_PROMPT,
      thread_id: 'demo_test'
    })
    expect(wrapper.emitted('prompt-consumed')).toHaveLength(1)
    expect(wrapper.emitted('preview')).toEqual([[formData]])
    expect(addForm).not.toHaveBeenCalled()
    await wrapper.setProps({ modelValue: false, initialPrompt: '' })
    await wrapper.setProps({ modelValue: true })
    await flushPromises()
    expect(designStream).toHaveBeenCalledTimes(1)
    wrapper.unmount()
  })

  it('切换账号清理前一账号的预览和会话', async () => {
    const wrapper = await openPreview()
    const oldKeys = Object.keys(localStorage).filter(key => key.startsWith('ai_design_'))
    expect(oldKeys.length).toBeGreaterThan(0)
    expect(oldKeys.every(key => key.includes('user:42_'))).toBe(true)
    useUserStore().id = '43'
    await flushPromises()
    expect(wrapper.find('.change-preview').exists()).toBe(false)
    expect(wrapper.emitted('fill')).toBeUndefined()
    await wrapper.setProps({ modelValue: false })
    const sessions = Object.keys(localStorage).filter(key => key.startsWith('ai_design_user:43_'))
    expect(sessions).toHaveLength(1)
    expect(JSON.parse(localStorage.getItem(sessions[0])!).messages.some((m: any) => m.role === 'user')).toBe(false)
    wrapper.unmount()
  })
  it('应用只暂存表单依赖，不关闭设计窗口、不写业务库，预览审批人显示姓名', async () => {
    const wrapper = await openPreview()
    expect(wrapper.find('.change-preview').text()).toContain('审批人 未设置 → 苏婉清')
    const sessionKey = Object.keys(localStorage).find(
      key => key.startsWith('ai_design_user:42_flow_design_') && !key.includes('versions')
    )!
    const saved = JSON.parse(localStorage.getItem(sessionKey)!)
    const successMessage = saved.messages.find((message: any) => message.role === 'assistant' && message.changeDetails)
    expect(successMessage.content).toBe('流程「研发变更评审流程」已更新：\n- 测试影响评估：审批人 未设置 → 苏婉清')
    expect(successMessage.changeDetails).toEqual([{
      action: 'update',
      label: '修改 1 个节点',
      rows: [{ title: '测试影响评估', changes: '审批人 未设置 → 苏婉清' }]
    }])
    const button = wrapper.findAll('.change-preview__actions button')[1]
    await button.trigger('click')
    await button.trigger('click')
    await flushPromises()
    expect(addForm).not.toHaveBeenCalled()
    expect(wrapper.emitted('fill')).toHaveLength(1)
    const applied = wrapper.emitted('fill')![0][0] as any
    expect(applied.aiDependencies.forms).toEqual([{
      name: '审批意见',
      nodeIds: ['approve'],
      content: JSON.stringify({ widgetList: [{ type: 'textarea' }], formConfig: {} })
    }])
    expect(applied.nodes[0].form_key).toBeUndefined()
    expect(wrapper.emitted('update:modelValue')).toBeUndefined()
    expect(wrapper.find('.change-preview').exists()).toBe(false)
    await wrapper.setProps({ modelValue: false })
    expect(wrapper.emitted('discard')).toBeUndefined()
    wrapper.unmount()
  })

  it('追问使用上一版候选，失败后清空输入并保留预览', async () => {
    const wrapper = await openPreview()
    vi.mocked(designStream).mockImplementationOnce(async (_type, _data, onEvent) => {
      onEvent({ type: 'error', message: '今日 AI 生成额度已用完' })
    })
    const input = wrapper.find<HTMLInputElement>('.dialog-footer input')
    await input.setValue('只改候选里的审批节点')
    await wrapper.find('.send-button').trigger('click')
    await flushPromises()

    expect(vi.mocked(designStream).mock.calls[1][1]).toMatchObject({
      user_input: '只改候选里的审批节点',
      current_form_data: {
        nodes: [{ id: 'approve' }],
        new_forms: [{ node_ids: ['approve'] }]
      }
    })
    expect(wrapper.find('.change-preview').exists()).toBe(true)
    expect(wrapper.emitted('discard')).toBeUndefined()
    // 失败请求不再留在输入框，避免直接再点发送原样重复；重试走消息上的「重试」按钮
    expect(input.element.value).toBe('')
    wrapper.unmount()
  })

  it('停止生成取消请求，并忽略迟到的候选', async () => {
    const wrapper = await openPreview()
    let finish!: () => void
    vi.mocked(designStream).mockImplementationOnce((_type, _data, onEvent) =>
      new Promise(resolve => {
        finish = () => {
          onEvent({ type: 'done', status: 'ready', form_data: { nodes: [{ id: 'late' }] } })
          resolve(undefined)
        }
      })
    )
    const input = wrapper.find<HTMLInputElement>('.dialog-footer input')
    await input.setValue('继续调整审批节点')
    await wrapper.find('.send-button').trigger('click')
    await flushPromises()
    await wrapper.findAll('button').find(button => button.text() === '停止生成')!.trigger('click')
    finish()
    await flushPromises()

    expect(vi.mocked(designStream).mock.calls[1][3]?.aborted).toBe(true)
    expect(wrapper.emitted('preview')).toHaveLength(1)
    expect(wrapper.find('.change-preview').exists()).toBe(true)
    expect(input.element.value).toBe('继续调整审批节点')
    wrapper.unmount()
  })

  it.each(['close', 'discard', 'unmount'])('%s 放弃预览时不提交表单、画布或会话变更', async action => {
    const wrapper = await openPreview()
    if (action === 'close') await wrapper.setProps({ modelValue: false })
    if (action === 'discard') await wrapper.findAll('.change-preview__actions button')[0].trigger('click')
    if (action === 'unmount') wrapper.unmount()
    expect(wrapper.emitted('fill')).toBeUndefined()
    expect(rollbackDesignState).not.toHaveBeenCalled()
    expect(addForm).not.toHaveBeenCalled()
    if (action !== 'unmount') wrapper.unmount()
  })

  it('放弃预览后把成功消息替换为已放弃提示并持久化，重开不再出现旧结果', async () => {
    vi.mocked(designStream).mockImplementation(async (_type, _data, onEvent) => {
      onEvent({
        type: 'done', status: 'ready', message_count: 3,
        message: '表单「请假申请」：新增 2 个字段',
        form_data: { form_name: '请假申请', widgetList: [{ type: 'input' }], formConfig: {} }
      })
    })
    const props = {
      modelValue: true,
      designType: 'form',
      sessionId: 'demo_discard',
      formData: { formName: '', content: JSON.stringify({ widgetList: [], formConfig: {} }) }
    }
    const wrapper = mount(DesignWindow, {
      props,
      global: { stubs: { AiFloatingWindow: { template: '<div><slot /></div>' } } }
    })
    await flushPromises()
    await wrapper.find('.dialog-footer input').setValue('生成一张请假申请表单')
    await wrapper.find('.send-button').trigger('click')
    await flushPromises()
    expect(wrapper.text()).toContain('新增 2 个字段')
    await wrapper.findAll('.change-preview__actions button')[0].trigger('click')
    await flushPromises()
    expect(wrapper.text()).not.toContain('新增 2 个字段')
    expect(wrapper.text()).toContain('已放弃本次表单设计变更')
    const sessionKey = Object.keys(localStorage).find(
      key => key.startsWith('ai_design_user:42_form_design_demo_discard') && !key.includes('versions')
    )!
    expect(JSON.parse(localStorage.getItem(sessionKey)!).messages.some(
      (message: any) => String(message.content).includes('新增 2 个字段')
    )).toBe(false)
    expect(localStorage.getItem(sessionKey)).toContain('已放弃本次表单设计变更')
    wrapper.unmount()

    const reopened = mount(DesignWindow, {
      props: { ...props, modelValue: false },
      global: { stubs: { AiFloatingWindow: { template: '<div><slot /></div>' } } }
    })
    await reopened.setProps({ modelValue: true })
    await flushPromises()
    expect(reopened.text()).not.toContain('新增 2 个字段')
    expect(reopened.text()).toContain('已放弃本次表单设计变更')
    reopened.unmount()
  })
})
