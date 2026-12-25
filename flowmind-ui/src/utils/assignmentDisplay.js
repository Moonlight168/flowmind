/** 把 AI 变更预览里的办理人用户 ID / 角色编码转换成可读姓名。 */
const ASSIGNMENT_LABELS = '审批人|候选角色|候选用户|候选审批人|候选部门|办理人'
const FIELD_LABELS =
  '审批方式|审批人|候选角色|候选用户|候选部门|办理人|名称|表单|类型|分支条件|优先级|到期策略|多实例|任务监听器|执行监听器|扩展属性|标题|默认值|必填|占位符|隐藏|只读|禁用|校验规则|校验提示|选项'
const ASSIGNMENT_PATTERN = new RegExp(
  `(${ASSIGNMENT_LABELS})(\\s+)((?:(?!、\\s*(?:${FIELD_LABELS})\\s)[^；\\n])+)`,
  'g'
)

function findUserDisplay(token, users) {
  const user = users.find(item => String(item.userId) === token)
  return user ? user.nickName || user.userName || token : token
}

function findRoleDisplay(token, roles) {
  const match = /^ROLE(\d+)$/i.exec(token)
  if (!match) return token
  const role = roles.find(item => String(item.roleId) === match[1])
  return role ? role.roleName || role.roleKey || token : token
}

export function resolveAssignmentTokenList(value, { users = [], roles = [] } = {}) {
  const raw = String(value ?? '').trim()
  if (!raw || raw === '未设置') return raw || '未设置'
  return raw
    .split(/[,，、\s]+/)
    .filter(Boolean)
    .map(token => {
      if (/^\d+$/.test(token)) return findUserDisplay(token, users)
      return findRoleDisplay(token, roles)
    })
    .join('、')
}

/** 仅处理“审批人/候选角色”等字段值，避免误替换优先级等普通数字。 */
export function resolveAssignmentReferences(text, options = {}) {
  if (typeof text !== 'string' || !text) return text
  return text.replace(ASSIGNMENT_PATTERN, (match, label, space, value) => {
    const resolved = value
      .split('→')
      .map(part => resolveAssignmentTokenList(part.trim(), options))
      .join(' → ')
    return `${label}${space}${resolved}`
  })
}