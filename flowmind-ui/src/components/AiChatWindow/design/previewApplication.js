/** 单次预览应用：重复点击不重入，关闭或放弃后丢弃迟到结果。 */
export function createPreviewApplication(onBusy = () => {}) {
  let active = null
  return {
    cancel() {
      active = null
      onBusy(false)
    },
    async run(work, commit) {
      if (active) return false
      const token = {}
      active = token
      onBusy(true)
      const isCurrent = () => active === token
      try {
        const result = await work(isCurrent)
        if (!isCurrent()) return false
        commit(result)
        return true
      } catch (error) {
        if (isCurrent()) throw error
        return false
      } finally {
        if (isCurrent()) {
          active = null
          onBusy(false)
        }
      }
    }
  }
}
