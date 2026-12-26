import { describe, expect, it, vi } from 'vitest'
import { createPreviewApplication } from '@/components/AiChatWindow/design/previewApplication'

function deferred() {
  let resolve!: (value: any) => void
  const promise = new Promise(resolvePromise => { resolve = resolvePromise })
  return { promise, resolve }
}

describe('应用设计预览', () => {
  it('连续点击仅执行一次创建和应用', async () => {
    const pending = deferred()
    const work = vi.fn(() => pending.promise)
    const fill = vi.fn()
    const application = createPreviewApplication()
    const first = application.run(work, fill)
    await application.run(work, fill)
    pending.resolve({ nodes: [] })
    await first
    expect(work).toHaveBeenCalledOnce()
    expect(fill).toHaveBeenCalledOnce()
  })

  it('关闭或放弃后不再应用迟到结果', async () => {
    const pending = deferred()
    const application = createPreviewApplication()
    const fill = vi.fn()
    const result = application.run(() => pending.promise, fill)
    application.cancel()
    pending.resolve({ nodes: [] })
    await result
    expect(fill).not.toHaveBeenCalled()
  })

  it('失败后可以重试，取消后的旧任务不能清除新任务的忙碌状态', async () => {
    const busy = vi.fn()
    const application = createPreviewApplication(busy)
    await expect(application.run(() => Promise.reject(new Error('failed')), vi.fn())).rejects.toThrow('failed')
    const old = deferred()
    const newer = deferred()
    const oldRun = application.run(() => old.promise, vi.fn())
    application.cancel()
    const newRun = application.run(() => newer.promise, vi.fn())
    old.resolve({})
    await oldRun
    expect(busy).toHaveBeenLastCalledWith(true)
    newer.resolve({})
    await newRun
    expect(busy).toHaveBeenLastCalledWith(false)
  })
})
