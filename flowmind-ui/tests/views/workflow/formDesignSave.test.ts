import { defineComponent, getCurrentInstance, nextTick, onUnmounted, reactive, ref, toRefs, watch } from 'vue'
import { flushPromises, mount } from '@vue/test-utils'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import FormPage from '@/views/workflow/form/index.vue'
import { addForm, getForm, listForm, updateForm } from '@/api/workflow/form'

Object.assign(globalThis, {
  getCurrentInstance,
  nextTick,
  onUnmounted,
  reactive,
  ref,
  toRefs,
  watch
})

vi.mock('vue-router', () => ({
  useRoute: () => ({ fullPath: '/workflow/form', path: '/workflow/form', query: {}, hash: '' }),
  useRouter: () => ({ replace: vi.fn() })
}))
vi.mock('@/store/modules/user', () => ({ default: () => ({}) }))
vi.mock('@/utils/permission', () => ({ checkPermi: () => true }))
vi.mock('@/utils/designDemo', () => ({
  FORM_DEMO_PROMPT: '生成请假表单',
  isFormDemo: () => false
}))
vi.mock('@/api/workflow/form', () => ({
  listForm: vi.fn(),
  getForm: vi.fn(),
  addForm: vi.fn(),
  updateForm: vi.fn(),
  delForm: vi.fn()
}))
vi.mock('@/components/AiChatWindow/index.vue', () => ({
  default: defineComponent({
    template: '<div class="ai-chat-stub" />',
    methods: { clearMessages: vi.fn() }
  })
}))

const DesignerStub = defineComponent({
  template: '<div class="vf-designer-stub" />',
  methods: {
    getFormJson() { return { widgetList: [], formConfig: {} } },
    setFormJson() {},
    clearDesigner() {}
  }
})

const DialogStub = defineComponent({
  props: ['modelValue'],
  template: '<div v-if="modelValue" class="dialog-stub"><slot /><slot name="footer" /></div>'
})

async function mountPage() {
  const modal = {
    msgSuccess: vi.fn(),
    confirm: vi.fn().mockResolvedValue(true)
  }
  const wrapper = mount(FormPage, {
    attachTo: document.body,
    global: {
      stubs: {
        teleport: true,
        ElDialog: DialogStub,
        'v-form-designer': DesignerStub,
        'v-form-render': true,
        'right-toolbar': true,
        pagination: true
      },
      directives: { hasPermi: {} },
      config: {
        globalProperties: { $modal: modal }
      }
    }
  })
  await flushPromises()
  return wrapper
}

beforeEach(() => {
  vi.clearAllMocks()
  vi.mocked(listForm).mockResolvedValue({
    rows: [{ formId: 1, formName: '员工请假申请单', remark: '' }],
    total: 1
  })
  vi.mocked(getForm).mockResolvedValue({
    data: { formId: 1, formName: '员工请假申请单', content: '{"widgetList":[],"formConfig":{}}', remark: '' }
  })
  vi.mocked(updateForm).mockResolvedValue({})
  vi.mocked(addForm).mockResolvedValue({})
})

describe('表单设计保存', () => {
  it('取消保存弹窗后再次点保存仍保留表单名称并更新原表单', async () => {
    const wrapper = await mountPage()
    await wrapper.find('button[title="修改"]').trigger('click')
    await flushPromises()
    await wrapper.find('.ai-designer-actions button.el-button--success').trigger('click')
    await flushPromises()

    const input = wrapper.find('.dialog-stub input')
    expect((input.element as HTMLInputElement).value).toBe('员工请假申请单')

    await wrapper.findAll('.dialog-stub button').find(button => button.text() === '取 消')!.trigger('click')
    await flushPromises()

    await wrapper.find('.ai-designer-actions button.el-button--success').trigger('click')
    await flushPromises()
    const reopenedInput = wrapper.find('.dialog-stub input')
    expect((reopenedInput.element as HTMLInputElement).value).toBe('员工请假申请单')

    await wrapper.findAll('.dialog-stub button').find(button => button.text() === '确 定')!.trigger('click')
    await flushPromises()
    expect(updateForm).toHaveBeenCalledWith(expect.objectContaining({
      formId: 1,
      formName: '员工请假申请单'
    }))
    expect(addForm).not.toHaveBeenCalled()
    wrapper.unmount()
  })
})