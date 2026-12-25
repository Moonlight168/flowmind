import { describe, expect, it, vi } from 'vitest'
import { nextTick } from 'vue'
import { mount } from '@vue/test-utils'
import MessageItem from '@/components/AiChatWindow/assistant/MessageItem.vue'

vi.mock('@/store/modules/user', async () => {
  const { reactive } = await import('vue')
  return { default: () => reactive({ avatar: '' }) }
})

describe('AI 回复变更详情', () => {
  it('默认收起，点击展开后显示字段级明细', async () => {
    const wrapper = mount(MessageItem, {
      props: {
        message: {
          role: 'assistant',
          content: '已生成表单「员工请假申请单」变更预览：修改 2 个字段，展开可查看具体改动。',
          changeDetails: [{
            action: 'update',
            label: '修改 2 个字段',
            rows: [
              { title: '请假类型', changes: '选项 新增 婚假、产假、陪产假、丧假、工伤假' },
              { title: '请假天数', changes: '默认值 0 → 1' }
            ]
          }]
        }
      }
    })

    const toggle = wrapper.find('.message-change-details__toggle')
    const body = () => wrapper.find('.message-change-details__body')
    expect(toggle.text()).toContain('变更详情')
    expect(toggle.text()).toContain('展开详情')
    expect(wrapper.find('.message-change-details__group').classes()).toContain('is-update')
    expect(body().element.style.display).toBe('none')

    await toggle.trigger('click')
    await nextTick()

    expect(wrapper.find('.message-change-details__toggle').text()).toContain('收起详情')
    expect(body().element.style.display).not.toBe('none')
    const text = body().text()
    expect(text).toContain('修改 2 个字段')
    expect(text).toContain('请假类型')
    expect(text).toContain('选项 新增 婚假、产假、陪产假、丧假、工伤假')
    expect(text).toContain('请假天数')
    expect(text).toContain('默认值 0 → 1')
  })
})