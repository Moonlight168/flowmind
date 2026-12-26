import { beforeEach, describe, expect, it, vi } from 'vitest'

const { confirm } = vi.hoisted(() => ({ confirm: vi.fn() }))

vi.mock('element-plus', () => ({
  ElMessage: { info: vi.fn(), error: vi.fn(), success: vi.fn(), warning: vi.fn() },
  ElMessageBox: { confirm, alert: vi.fn(), prompt: vi.fn() },
  ElNotification: { info: vi.fn(), error: vi.fn(), success: vi.fn(), warning: vi.fn() },
  ElLoading: { service: vi.fn(() => ({ close: vi.fn() })) }
}))

import modal from '@/plugins/modal'

beforeEach(() => {
  confirm.mockReset()
})

describe('全局确认框', () => {
  it('支持传入 MessageBox 配置区分关闭与取消', () => {
    modal.confirm('是否将此模型保存为新版本？', { distinguishCancelAndClose: true })
    expect(confirm).toHaveBeenCalledWith(
      '是否将此模型保存为新版本？',
      '系统提示',
      expect.objectContaining({ distinguishCancelAndClose: true })
    )
  })

  it('兼容原有标题和配置参数', () => {
    modal.confirm('确定删除吗？', '提示', { type: 'warning' })
    expect(confirm).toHaveBeenCalledWith(
      '确定删除吗？',
      '提示',
      expect.objectContaining({ type: 'warning' })
    )
  })
})