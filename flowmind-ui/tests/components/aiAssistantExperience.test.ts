import { beforeEach, describe, expect, it, vi } from 'vitest'
import { flushPromises, mount } from '@vue/test-utils'
import Assistant from '@/components/AiChatWindow/assistant/index.vue'
import { aiFormChatStream, getAiFormState } from '@/api/workflow/ai'
import { activeAiWindow } from '@/utils/aiWindow'
import { useAiSessionStore } from '@/store/modules/aiSession'

vi.mock('@/api/workflow/ai', () => ({
  aiFormChatStream: vi.fn(),
  getAiFormState: vi.fn(),
  deleteAiFormState: vi.fn(),
  batchDeleteAiFormState: vi.fn(),
  getChatHistoryList: vi.fn().mockResolvedValue([{ thread_id: 'next', preview: '另一条历史会话' }])
}))

vi.mock('@/components/AiChatWindow/assistant/MessageItem.vue', () => ({
  default: { props: ['message'], template: '<div>{{ message.content }}</div>' }
}))

vi.mock('@/store/modules/aiSession', async () => {
  const { reactive } = await import('vue')
  const session = reactive({
    ownerId: '42',
    threadId: 'original',
    hasActiveSession: false,
    restoreSession: vi.fn().mockResolvedValue([{ role: 'user', content: '当前会话内容' }]),
    initializeSession: ({ threadId }: { threadId: string }) => { session.threadId = threadId }
  })
  return { useAiSessionStore: () => session }
})

async function openAssistant() {
  const wrapper = mount(Assistant, {
    global: {
      stubs: {
        AiFloatingWindow: { template: '<div><slot name="actions" /><slot /></div>' }
      }
    }
  })
  await wrapper.find('.ai-assistant-button').trigger('click')
  await flushPromises()
  return wrapper
}

beforeEach(() => {
  activeAiWindow.value = null
  useAiSessionStore().initializeSession({ threadId: 'original' })
})

describe('AI 助手', () => {
  it('保留配额错误原因和未完成的输入', async () => {
    vi.mocked(aiFormChatStream).mockImplementationOnce(async (_data, onEvent) => {
      onEvent({ type: 'error', message: '今日 AI 生成额度已用完' })
    })
    const wrapper = await openAssistant()
    const input = wrapper.find<HTMLTextAreaElement>('textarea')
    await input.setValue('如何发起审批')
    const error = vi.spyOn(console, 'error').mockImplementation(() => {})
    try {
      await wrapper.find('.send-button').trigger('click')
      await flushPromises()
      expect(wrapper.text()).toContain('今日 AI 生成额度已用完')
      expect(input.element.value).toBe('如何发起审批')
    } finally {
      error.mockRestore()
      wrapper.unmount()
    }
  })

  it('加载历史时锁定发送，成功后才切换会话', async () => {
    let finish!: (value: unknown) => void
    vi.mocked(getAiFormState).mockReturnValueOnce(new Promise(resolve => { finish = resolve }))
    const wrapper = await openAssistant()
    await wrapper.find('button[title="历史对话"]').trigger('click')
    await flushPromises()
    await wrapper.find('.history-item').trigger('click')
    expect(useAiSessionStore().threadId).toBe('original')
    expect(wrapper.find<HTMLTextAreaElement>('textarea').element.disabled).toBe(true)

    finish({ data: { messages: [{ type: 'human', content: '载入的新会话' }] } })
    await flushPromises()
    expect(useAiSessionStore().threadId).toBe('next')
    expect(wrapper.text()).toContain('载入的新会话')
    wrapper.unmount()
  })
})
