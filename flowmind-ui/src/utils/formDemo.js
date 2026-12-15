export const FORM_DEMO_PATH = '/process/form'
export const FORM_DEMO_QUERY = { demo: 'ai-form' }
export const FORM_DEMO_PROMPT = '生成一张名为「请假申请」的表单，只包含申请人（单行文本）和请假事由（多行文本），两个字段均必填。'

export function isFormDemo(route) {
  return route.path === FORM_DEMO_PATH && route.query.demo === FORM_DEMO_QUERY.demo
}

export function loginDestination(redirect) {
  if (redirect === '/index') return { path: '/index' }
  if (redirect === `${FORM_DEMO_PATH}?demo=${FORM_DEMO_QUERY.demo}`) {
    return { path: FORM_DEMO_PATH, query: FORM_DEMO_QUERY }
  }
  return { path: '/oa/workplace' }
}
