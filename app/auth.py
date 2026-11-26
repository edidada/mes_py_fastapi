"""角色校验与 Header 读取工具。"""

from fastapi import Request

from app.errors import MESError

DEFAULT_ROLE = "MES_OPERATOR"
DEFAULT_ACTOR = "system"


def _jwt_claims(request: Request) -> dict | None:
    """C3：若认证中间件已解析 JWT claims 则返回，否则 None。

    header 模式下该 state 不存在，函数返回 None，行为与改动前完全一致。
    """
    return getattr(request.state, "jwt_claims", None)


def get_actor(request: Request) -> str:
    """读取操作人：JWT claims 优先，其次 Header 别名，默认 ``system``。"""
    claims = _jwt_claims(request)
    if claims is not None:
        from app.security import claims_actor

        actor, _ = claims_actor(claims)
        if actor != "system":
            return actor
    return (
        request.headers.get("X-Actor-Id")
        or request.headers.get("X-User-Id")
        or DEFAULT_ACTOR
    )


def get_role(request: Request) -> str:
    """读取角色：JWT claims 优先，其次 Header 别名，默认 ``MES_OPERATOR``。"""
    claims = _jwt_claims(request)
    if claims is not None:
        from app.security import claims_actor

        _, role = claims_actor(claims)
        if role != DEFAULT_ROLE:
            return role
    return request.headers.get("X-Actor-Role") or request.headers.get("X-Role") or DEFAULT_ROLE


def require_role(request: Request, allowed: set[str], message: str = "forbidden") -> None:
    """校验有效角色在允许集合内，否则抛 403 FORBIDDEN。"""
    role = get_role(request)
    if role not in allowed:
        raise MESError(403, "FORBIDDEN", message)
