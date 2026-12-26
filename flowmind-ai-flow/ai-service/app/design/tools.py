"""
FlowMind 智能流程设计服务 - 检索工具

供 ReAct agent 按需检索真实数据（分类/角色/表单/流程模型），
替代之前的 prefetch 全量拼 prompt。工具内部从 contextvar 取认证 token。
"""

from langchain_core.tools import tool

from app.core.auth_context import get_auth_token
from app.integrations import (
    CategoryClient,
    FlowModelClient,
    FormClient,
    RoleClient,
    UserClient,
    request_cache,
)
from app.prompts.loader import load_prompt

_LIMIT = 50


@tool(description=load_prompt("tools/search_categories.md"))
def search_categories(name: str = "") -> list[dict]:
    rows = request_cache.get(
        f"backend:categories:{name}",
        lambda: CategoryClient(auth_token=get_auth_token()).search_categories(name),
    )
    return [
        {
            "categoryId": r.get("categoryId"),
            "categoryName": r.get("categoryName"),
            "code": r.get("code"),
        }
        for r in rows[:_LIMIT]
    ]


@tool(description=load_prompt("tools/search_forms.md"))
def search_forms(name: str = "") -> list[dict]:
    rows = request_cache.get(
        f"backend:forms:{name}",
        lambda: FormClient(auth_token=get_auth_token()).search_forms(name),
    )
    return [
        {
            "formId": r.get("formId"),
            "formName": r.get("formName"),
            "formKey": _resolve_form_key(r),
        }
        for r in rows[:_LIMIT]
    ]


def _resolve_form_key(row: dict) -> str | None:
    """后端列表接口不返回 formKey 时，用后端约定的 key_<formId> 兜底。"""
    form_key = row.get("formKey")
    if form_key:
        return str(form_key)
    form_id = row.get("formId")
    return f"key_{form_id}" if form_id is not None else None


@tool(description=load_prompt("tools/search_roles.md"))
def search_roles(name: str = "") -> list[dict]:
    rows = request_cache.get(
        f"backend:roles:{name}",
        lambda: RoleClient(auth_token=get_auth_token()).search_roles(name),
    )
    return [
        {"name": r.get("roleName", ""), "key": f"ROLE{r.get('roleId', '')}"}
        for r in rows[:_LIMIT]
        if r.get("roleId")
    ]


@tool(description=load_prompt("tools/search_users.md"))
def search_users(name: str = "") -> list[dict]:
    rows = request_cache.get(
        f"backend:users:{name}",
        lambda: UserClient(auth_token=get_auth_token()).search_users(name),
    )
    return [
        {
            "name": r.get("nickName", ""),
            "id": str(r.get("userId", "")),
            "username": r.get("userName", ""),
            "department": r.get("deptName", ""),
        }
        for r in rows[:_LIMIT]
        if r.get("userId") is not None
    ]


@tool(description=load_prompt("tools/search_flow_models.md"))
def search_flow_models(name: str = "") -> list[dict]:
    rows = request_cache.get(
        f"backend:models:{name}",
        lambda: FlowModelClient(auth_token=get_auth_token()).search_flow_models(name),
    )
    return [
        {
            "modelId": r.get("modelId"),
            "modelName": r.get("modelName"),
            "modelKey": r.get("modelKey"),
        }
        for r in rows[:_LIMIT]
    ]
