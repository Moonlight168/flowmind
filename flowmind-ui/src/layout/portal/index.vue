<template>
  <div class="oa-shell flex flex-col md:flex-row w-full bg-gray-50 overflow-hidden font-sans text-gray-700">

    <!-- 左侧导航：手机屏幕宽度有限，改为底部标签栏 -->
    <div class="hidden md:flex w-20 bg-white flex-col items-center py-6 border-r border-gray-200 shadow-sm z-20 flex-shrink-0">

      <div class="w-10 h-10 bg-green-500 rounded-lg flex items-center justify-center text-white font-bold text-lg mb-8 shadow-green-200 shadow-md cursor-pointer hover:opacity-90 transition">
        OA
      </div>

      <div class="flex-1 flex flex-col gap-2 w-full px-2">

        <router-link
            to="/oa/workplace"
            class="flex flex-col items-center justify-center py-2.5 rounded-lg transition-all duration-200 group text-gray-600 hover:bg-gray-100"
            active-class="bg-green-50 !text-green-600 font-medium"
        >
          <svg-icon icon-class="dashboard" class="mb-0.5 group-hover:scale-105 transition-transform" style="width: 20px; height: 20px;" />
          <span class="text-[11px]">工作台</span>
        </router-link>

        <router-link
            to="/oa/task"
            class="flex flex-col items-center justify-center py-2.5 rounded-lg transition-all duration-200 group text-gray-600 hover:bg-gray-100 relative"
            active-class="bg-green-50 !text-green-600 font-medium"
        >
          <OaCountBadge :count="counts.pending" label="待处理（含待签收）" class="approval-badge" />
          <svg-icon icon-class="skill" class="mb-0.5 group-hover:scale-105 transition-transform" style="width: 20px; height: 20px;" />
          <span class="text-[11px]">审批</span>
        </router-link>

      </div>

      <div class="mt-auto flex flex-col gap-3 items-center">

        <el-tooltip v-if="isAdmin" content="切换至管理后台" placement="right">
          <div
              @click="goToAdmin"
              class="w-10 h-10 rounded-lg flex items-center justify-center text-gray-500 hover:bg-gray-100 hover:text-green-600 cursor-pointer transition-all"
          >
            <el-icon :size="20"><Monitor /></el-icon>
          </div>
        </el-tooltip>

        <el-dropdown trigger="click">
          <div class="w-10 h-10 rounded-full bg-gray-200 overflow-hidden cursor-pointer border-2 border-transparent hover:border-green-500 transition">
            <img :src="userAvatar" class="w-full h-full object-cover" alt="用户头像" />
          </div>
          <template #dropdown>
            <el-dropdown-menu>
              <el-dropdown-item @click="goToProfile">
                <el-icon><User /></el-icon>个人信息
              </el-dropdown-item>
              <el-dropdown-item divided @click="handleLogout">
                <el-icon><SwitchButton /></el-icon>退出登录
              </el-dropdown-item>
            </el-dropdown-menu>
          </template>
        </el-dropdown>
      </div>
    </div>

    <div class="flex-1 min-w-0 flex flex-col h-full overflow-hidden">

      <header class="h-12 md:h-14 bg-white border-b border-gray-100 flex items-center justify-between px-4 md:px-6 flex-shrink-0">
        <h2 class="text-base font-semibold text-gray-800">{{ route.meta.title || '工作区' }}</h2>
      </header>

      <main class="flex-1 min-h-0 overflow-y-auto">
        <div class="p-3 md:p-6 h-full">
          <router-view v-slot="{ Component }">
            <transition name="el-fade-in-linear" mode="out-in">
              <component :is="Component" />
            </transition>
          </router-view>
        </div>
      </main>

      <!-- 手机端底部标签栏 -->
      <nav class="oa-mobile-nav md:hidden flex-shrink-0 bg-white border-t border-gray-200" aria-label="OA 导航">
        <router-link
            v-for="item in mobileNavItems"
            :key="item.path"
            :to="item.path"
            class="oa-mobile-item text-gray-600"
            active-class="oa-mobile-active"
        >
          <span class="relative flex items-center justify-center">
            <svg-icon :icon-class="item.icon" style="width: 20px; height: 20px;" />
            <OaCountBadge
                v-if="item.showBadge"
                :count="counts.pending"
                label="待处理（含待签收）"
                class="mobile-approval-badge"
            />
          </span>
          <span class="text-[11px]">{{ item.name }}</span>
        </router-link>

        <el-dropdown trigger="click">
          <button type="button" class="oa-mobile-item text-gray-600">
            <div class="w-5 h-5 rounded-full bg-gray-200 overflow-hidden">
              <img :src="userAvatar" class="w-full h-full object-cover" alt="用户头像" />
            </div>
            <span class="text-[11px]">我的</span>
          </button>
          <template #dropdown>
            <el-dropdown-menu>
              <el-dropdown-item v-if="isAdmin" @click="goToAdmin">
                <el-icon><Monitor /></el-icon>管理后台
              </el-dropdown-item>
              <el-dropdown-item @click="goToProfile">
                <el-icon><User /></el-icon>个人信息
              </el-dropdown-item>
              <el-dropdown-item divided @click="handleLogout">
                <el-icon><SwitchButton /></el-icon>退出登录
              </el-dropdown-item>
            </el-dropdown-menu>
          </template>
        </el-dropdown>
      </nav>
    </div>
  </div>
</template>

<script setup>
import {computed, watch, onMounted, onBeforeUnmount} from 'vue'
import {useRoute, useRouter} from 'vue-router'
import useUserStore from '@/store/modules/user'
import usePermissionStore from '@/store/modules/permission'
import {isHttp} from '@/utils/validate'
import {Monitor, User, SwitchButton} from '@element-plus/icons-vue'
import useOaCounts from '@/store/modules/oaCounts'
import OaCountBadge from '@/components/OaCountBadge/index.vue'

const route = useRoute()
const router = useRouter()
const userStore = useUserStore()

const counts = useOaCounts()
const userAvatar = computed(() => userStore.avatar || 'https://cube.elemecdn.com/3/7c/3ea6beec64369c2642b92c6726f1epng.png')

// 手机端底部标签栏：左侧竖排导航在窄屏会把内容挤没，改为底部入口
const mobileNavItems = [
  { path: '/oa/workplace', icon: 'dashboard', name: '工作台', showBadge: false },
  { path: '/oa/task', icon: 'skill', name: '审批', showBadge: true }
]

// 判断是否为管理员
const isAdmin = computed(() => {
  const roles = userStore.roles || []
  return roles.includes('admin')
})

// 获取待办任务数量
const getTodoCount = () => counts.refresh()
watch(() => [route.fullPath, userStore.id], getTodoCount, { immediate: true })

// 导航到管理后台
const goToAdmin = async () => {
  // 确保用户信息和权限路由已加载
  if (userStore.roles.length === 0) {
    await userStore.getInfo()
  }
  
  // 确保菜单已加载
  const permissionStore = usePermissionStore()
  if (permissionStore.sidebarRouters.length === 0) {
    const accessRoutes = await permissionStore.generateRoutes()
    accessRoutes.forEach(route => { 
      if (!isHttp(route.path)) {
        router.addRoute(route)
      }
    })
  }
  
  await router.push('/index')
}

// 导航到个人信息页面
const goToProfile = () => {
  router.push('/oa/profile')
}

// 处理登出
const handleLogout = async () => {
  try {
    await userStore.logOut()
    router.push('/login')
  } catch (error) {
    console.error("退出登录失败:", error)
  }
}

// 组件挂载时获取待办任务数量
onMounted(() => {
  window.addEventListener('focus', getTodoCount)
  // 登录身份加载后由 watch 统一刷新，避免挂载时重复请求。
  if (!userStore.id) userStore.getInfo().catch(error => console.warn('加载用户信息失败', error))
})
onBeforeUnmount(() => window.removeEventListener('focus', getTodoCount))
</script>

<style scoped>
.oa-shell {
  height: 100vh;
  height: 100dvh;
}

@media (max-width: 767px) {
  .oa-mobile-nav {
    display: grid;
    grid-template-columns: repeat(3, minmax(0, 1fr));
    padding: 4px max(8px, env(safe-area-inset-right)) max(4px, env(safe-area-inset-bottom)) max(8px, env(safe-area-inset-left));
  }

  .oa-mobile-item {
    display: flex;
    width: 100%;
    min-height: 48px;
    align-items: center;
    justify-content: center;
    flex-direction: column;
    gap: 3px;
    border: 0;
    border-radius: 8px;
    background: transparent;
  }

  .oa-mobile-active {
    color: #15803d !important;
    background: #f0fdf4;
    font-weight: 600;
  }

  .mobile-approval-badge {
    position: absolute;
    top: -5px;
    left: 100%;
    transform: translateX(-3px);
  }
}

.approval-badge {
  position: absolute;
  top: 2px;
  right: 2px;
  box-shadow: 0 0 0 2px #fff;
}
</style>
