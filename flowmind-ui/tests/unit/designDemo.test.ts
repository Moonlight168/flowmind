import { describe, expect, it } from 'vitest'
import { FLOW_DEMO_PATH, FLOW_DEMO_QUERY, FORM_DEMO_PATH, FORM_DEMO_QUERY, isFlowDemo, isFormDemo, loginDestination } from '@/utils/designDemo'

describe('AI design demo entries', () => {
  it('retains the demo query after login and matches only the form designer', () => {
    const target = loginDestination('/process/form?demo=ai-form')
    expect(target).toEqual({ path: FORM_DEMO_PATH, query: FORM_DEMO_QUERY })
    expect(isFormDemo(target)).toBe(true)
    expect(isFormDemo({ path: '/index', query: FORM_DEMO_QUERY })).toBe(false)
    expect(isFormDemo({ path: FORM_DEMO_PATH, query: {} })).toBe(false)
  })

  it('retains the flow demo query after login and matches only the flow designer', () => {
    const target = loginDestination('/process/model?demo=ai-flow')
    expect(target).toEqual({ path: FLOW_DEMO_PATH, query: FLOW_DEMO_QUERY })
    expect(isFlowDemo(target)).toBe(true)
    expect(isFlowDemo({ path: FORM_DEMO_PATH, query: FLOW_DEMO_QUERY })).toBe(false)
    expect(isFlowDemo({ path: FLOW_DEMO_PATH, query: {} })).toBe(false)
  })

  it('preserves existing login destinations and rejects external destinations', () => {
    expect(loginDestination('/index')).toEqual({ path: '/index' })
    expect(loginDestination(undefined)).toEqual({ path: '/oa/workplace' })
    expect(loginDestination('https://example.com/process/form?demo=ai-form')).toEqual({ path: '/oa/workplace' })
  })
})
