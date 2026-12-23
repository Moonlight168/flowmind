export const FORM_DEMO_PATH = '/process/form'
export const FORM_DEMO_QUERY = { demo: 'ai-form' }
export const FORM_DEMO_PROMPT = '生成一张名为「请假申请」的表单，只包含申请人（单行文本）和请假事由（多行文本），两个字段均必填。'
export const FLOW_DEMO_PATH = '/process/model'
export const FLOW_DEMO_QUERY = { demo: 'ai-flow' }
export const FLOW_DEMO_PROMPT = '创建一个简单的员工请假审批流程，只有开始、主管审批和结束三个节点，按顺序连接。演示中的主管审批由系统分配给当前体验账号，无需询问或搜索审批人。'

export function isFormDemo(route) {
  return route.path === FORM_DEMO_PATH && route.query.demo === FORM_DEMO_QUERY.demo
}

export function isFlowDemo(route) {
  return route.path === FLOW_DEMO_PATH && route.query.demo === FLOW_DEMO_QUERY.demo
}

export function loginDestination(redirect) {
  if (redirect === '/index') return { path: '/index' }
  if (redirect === `${FORM_DEMO_PATH}?demo=${FORM_DEMO_QUERY.demo}`) {
    return { path: FORM_DEMO_PATH, query: FORM_DEMO_QUERY }
  }
  if (redirect === `${FLOW_DEMO_PATH}?demo=${FLOW_DEMO_QUERY.demo}`) {
    return { path: FLOW_DEMO_PATH, query: FLOW_DEMO_QUERY }
  }
  return { path: '/oa/workplace' }
}
