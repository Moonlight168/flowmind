/** AI 变更预览：审批人用户 ID / 角色编码应显示为真实姓名。 */
import { describe, expect, it } from 'vitest'
import { resolveAssignmentReferences } from '../../src/utils/assignmentDisplay'

const users = [
  { userId: 13, nickName: '李承泽', userName: 'lichengze' },
  { userId: 14, nickName: '苏婉清', userName: 'suwanqing' }
]
const roles = [{ roleId: 12, roleName: '财务经理', roleKey: 'finance_manager' }]

describe('AI 变更预览办理人显示', () => {
  it('把审批人数字 ID 转为姓名', () => {
    expect(resolveAssignmentReferences('测试影响评估 · 审批人 未设置 → 14', { users, roles }))
      .toBe('测试影响评估 · 审批人 未设置 → 苏婉清')
    expect(resolveAssignmentReferences('后端负责人复核 · 审批人 未设置 → 13', { users, roles }))
      .toBe('后端负责人复核 · 审批人 未设置 → 李承泽')
  })

  it('同时转换多个候选用户和角色编码', () => {
    expect(resolveAssignmentReferences('审批人 13 → 14', { users, roles }))
      .toBe('审批人 李承泽 → 苏婉清')
    expect(resolveAssignmentReferences('候选角色 未设置 → ROLE12', { users, roles }))
      .toBe('候选角色 未设置 → 财务经理')
    expect(resolveAssignmentReferences('候选用户 未设置 → 13,14', { users, roles }))
      .toBe('候选用户 未设置 → 李承泽、苏婉清')
  })

  it('多个候选用户与后续字段并排时只转换办理人值', () => {
    expect(resolveAssignmentReferences(
      '候选用户 未设置 → 13、14、优先级 1 → 2',
      { users, roles }
    )).toBe('候选用户 未设置 → 李承泽、苏婉清、优先级 1 → 2')
  })

  it('不改动审批人以外的普通数字与非办理人字段', () => {
    expect(resolveAssignmentReferences('优先级 1 → 2', { users, roles })).toBe('优先级 1 → 2')
    expect(resolveAssignmentReferences('节点名称 审批 → 复核', { users, roles }))
      .toBe('节点名称 审批 → 复核')
  })

  it('未找到映射时保留原始值', () => {
    expect(resolveAssignmentReferences('审批人 未设置 → 99', { users, roles }))
      .toBe('审批人 未设置 → 99')
    expect(resolveAssignmentReferences('候选角色 未设置 → ROLE99', { users, roles }))
      .toBe('候选角色 未设置 → ROLE99')
  })
})