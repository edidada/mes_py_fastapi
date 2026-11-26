"""C3 JWT 认证测试：纯标准库造 token，无新增依赖。

覆盖：正常解析、签名篡改/过期/算法错误拒绝、claims 提取、
以及 header 默认模式下 actor/role 仍来自 Header（回归）。
"""

import base64
import json
import time

import pytest
from fastapi import FastAPI, Request

from app.auth import get_actor, get_role, require_role
from app.errors import MESError
from app.security import claims_actor, decode_jwt

SECRET = "test-secret"


def _b64url(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).decode("ascii").rstrip("=")


def _make_token(claims: dict, secret: str = SECRET, alg: str = "HS256") -> str:
    import hashlib
    import hmac

    header = _b64url(json.dumps({"alg": alg, "typ": "JWT"}).encode())
    payload = _b64url(json.dumps(claims).encode())
    signing = f"{header}.{payload}".encode("ascii")
    sig = _b64url(hmac.new(secret.encode(), signing, hashlib.sha256).digest())
    return f"{header}.{payload}.{sig}"


def test_decode_valid_token() -> None:
    token = _make_token({"sub": "op-1", "role": "MES_SUPERVISOR", "exp": time.time() + 60})
    claims = decode_jwt(token, SECRET)
    assert claims["sub"] == "op-1"
    assert claims_actor(claims) == ("op-1", "MES_SUPERVISOR")


def test_decode_roles_list_fallback() -> None:
    token = _make_token({"sub": "op-2", "roles": ["QA_INSPECTOR", "MES_OPERATOR"]})
    claims = decode_jwt(token, SECRET)
    assert claims_actor(claims) == ("op-2", "QA_INSPECTOR")


def test_reject_tampered_signature() -> None:
    token = _make_token({"sub": "op-1"})
    header, payload, _ = token.split(".")
    bad = f"{header}.{payload}.{_b64url(b'bad-signature')}"
    with pytest.raises(MESError) as ei:
        decode_jwt(bad, SECRET)
    assert ei.value.status_code == 401


def test_reject_expired_token() -> None:
    token = _make_token({"sub": "op-1", "exp": time.time() - 10})
    with pytest.raises(MESError):
        decode_jwt(token, SECRET)


def test_reject_unsupported_algorithm() -> None:
    token = _make_token({"sub": "op-1"}, alg="none")
    with pytest.raises(MESError):
        decode_jwt(token, SECRET)


def test_reject_issuer_and_audience() -> None:
    token = _make_token({"sub": "op-1", "iss": "other", "aud": ["x"]})
    with pytest.raises(MESError):
        decode_jwt(token, SECRET, issuer="mes", audience="mes-api")


def test_header_mode_actor_role_regression() -> None:
    """header 模式（无 jwt_claims state）行为与改动前完全一致。"""
    app = FastAPI()

    @app.get("/probe")
    async def probe(request: Request):
        return {
            "actor": get_actor(request),
            "role": get_role(request),
        }

    # 构造一个最小 request.state（模拟 correlation_id 中间件已运行）
    from starlette.testclient import TestClient

    client = TestClient(app)
    resp = client.get("/probe", headers={"X-Actor-Id": "human", "X-Actor-Role": "MES_ADMIN"})
    assert resp.status_code == 200
    assert resp.json()["actor"] == "human"
    assert resp.json()["role"] == "MES_ADMIN"


def test_require_role_enforced() -> None:
    """注册真实错误处理器后，角色不足应返回 403。"""
    from starlette.testclient import TestClient

    from app.errors import register_error_handlers

    app = FastAPI()
    register_error_handlers(app)

    @app.middleware("http")
    async def _cid(request: Request, call_next):
        request.state.correlation_id = "test"
        return await call_next(request)

    @app.get("/guard")
    async def guard(request: Request):
        require_role(request, {"MES_ADMIN"}, "admin only")
        return {"ok": True}

    client = TestClient(app)
    resp = client.get("/guard", headers={"X-Actor-Role": "MES_OPERATOR"})
    assert resp.status_code == 403

    ok_resp = client.get("/guard", headers={"X-Actor-Role": "MES_ADMIN"})
    assert ok_resp.status_code == 200
