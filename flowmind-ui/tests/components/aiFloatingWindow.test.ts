import { beforeEach, describe, expect, it } from 'vitest'
import { mount } from '@vue/test-utils'
import { nextTick } from 'vue'
import AiFloatingWindow from '@/components/AiFloatingWindow/index.vue'

const MOBILE_WIDTH = 375
const DESKTOP_WIDTH = 1440
const VIEWPORT_HEIGHT = 812

function setViewport(width: number) {
  Object.defineProperty(window, 'innerWidth', { configurable: true, value: width })
  Object.defineProperty(window, 'innerHeight', { configurable: true, value: VIEWPORT_HEIGHT })
}

function windowElement(): HTMLElement {
  const element = document.body.querySelector<HTMLElement>('.fm-float-window')
  if (!element) throw new Error('浮窗未渲染')
  return element
}

async function mountWindow() {
  mount(AiFloatingWindow, {
    props: { modelValue: true, title: 'AI 助手', width: 440, height: 600 },
    global: { stubs: { 'el-icon': true, 'el-button': true } },
    attachTo: document.body
  })
  await nextTick()
  return windowElement()
}

describe('AiFloatingWindow 响应式布局', () => {
  beforeEach(() => {
    document.body.innerHTML = ''
  })

  it('手机端铺满可视区域且不显示缩放手柄', async () => {
    setViewport(MOBILE_WIDTH)
    const element = await mountWindow()

    expect(element.getAttribute('style')).toContain('width: calc(100vw - 16px)')
    expect(element.getAttribute('style')).toContain('height: calc(100vh - 16px)')
    expect(document.body.querySelector('.fm-fw-resize')).toBeNull()
  })

  it('桌面端保持配置的窗口尺寸并显示缩放手柄', async () => {
    setViewport(DESKTOP_WIDTH)
    const element = await mountWindow()

    expect(element.getAttribute('style')).toContain('width: 440px')
    expect(element.getAttribute('style')).toContain('height: 600px')
    expect(document.body.querySelector('.fm-fw-resize')).not.toBeNull()
  })
})
