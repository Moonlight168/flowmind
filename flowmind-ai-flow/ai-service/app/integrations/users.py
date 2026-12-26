"""
FlowMind 智能流程设计服务 - 用户服务

本模块提供流程办理人候选用户查询，避免普通登录用户缺少 system:user:list 权限时设计链中断。
"""

from typing import Any

from app.config.settings import settings
from app.infra.logger import logger
from app.integrations.client import BackendClient


class UserClient(BackendClient):
    """用户服务：登录后可读的审批人选项。"""

    @property
    def api_path(self) -> str:
        """获取用户 API 路径"""
        return settings.backend.user_api_path

    def search_users(self, keyword: str | None = None) -> list[dict[str, Any]]:
        """搜索启用用户（全量获取后按姓名/账号/部门过滤）"""
        url = f"{self.base_url}{self.api_path}/optionselect"
        rows = self._get_list(url, params={}, resource_name="用户")
        keyword = (keyword or "").strip().lower()
        if keyword:
            rows = [
                row
                for row in rows
                if keyword in str(row.get("nickName") or "").lower()
                or keyword in str(row.get("userName") or "").lower()
                or keyword in str(row.get("deptName") or "").lower()
            ]
        logger.info(f"搜索到 {len(rows)} 个用户")
        return rows