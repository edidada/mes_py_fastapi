"""JWT（HS256）认证工具（C3）——仅使用标准库，无新增依赖。

职责：
- 解析并校验 ``Authorization: Bearer <token>`` 中的 JWT；
- 校验签名（常量时间比较）、``exp`` / ``nbf``、可选 ``iss`` / ``aud``；
- 失败时抛 ``MESError(401, ...)``，沿用统一错误信封。

说明：JWT 三段均为 base64url（无填充），签名算法固定 HS256。
不引入 PyJWT，避免改动 poetry.lock 影响 CI。
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import time
from typing import Any

from app.errors import MESError


def _b64url_decode(part: str) -> bytes:
    """base64url 解码，自动补齐 padding。"""
    padding = "=" * (-len(part) % 4)
    return base64.urlsafe_b64decode(part + padding)


def _unauthorized(message: str) -> MESError:
    return MESError(401, "UNAUTHORIZED", message)


def decode_jwt(
    token: str,
    secret: str,
    issuer: str = "",
    audience: str = "",
    now: float | None = None,
) -> dict[str, Any]:
    """校验并返回 JWT claims。

    Args:
        token: 完整 JWT 字符串（三段，点分隔）。
        secret: HS256 密钥。
        issuer: 期望的 ``iss``，为空则不校验。
        audience: 期望的 ``aud``，为空则不校验。
        now: 当前时间戳（秒），仅用于测试注入。

    Raises:
        MESError: 401 —— token 格式、签名、时间或声明校验失败。
    """
    if not secret:
        raise _unauthorized("jwt secret not configured")
    if not token:
        raise _unauthorized("missing token")

    parts = token.split(".")
    if len(parts) != 3:
        raise _unauthorized("malformed token")
    header_part, payload_part, signature_part = parts

    # 头部算法必须是 HS256
    try:
        header = json.loads(_b64url_decode(header_part))
    except (ValueError, TypeError) as exc:
        raise _unauthorized("invalid token header") from exc
    if not isinstance(header, dict) or header.get("alg") != "HS256":
        raise _unauthorized("unsupported token algorithm")

    # 签名校验（常量时间比较）
    signing_input = f"{header_part}.{payload_part}".encode("ascii")
    expected = hmac.new(secret.encode("utf-8"), signing_input, hashlib.sha256).digest()
    try:
        provided = _b64url_decode(signature_part)
    except (ValueError, TypeError) as exc:
        raise _unauthorized("invalid token signature") from exc
    if not hmac.compare_digest(expected, provided):
        raise _unauthorized("invalid token signature")

    # claims
    try:
        claims = json.loads(_b64url_decode(payload_part))
    except (ValueError, TypeError) as exc:
        raise _unauthorized("invalid token payload") from exc
    if not isinstance(claims, dict):
        raise _unauthorized("invalid token payload")

    current = time.time() if now is None else now
    exp = claims.get("exp")
    nbf = claims.get("nbf")
    if exp is not None:
        try:
            if current >= float(exp):
                raise _unauthorized("token expired")
        except (TypeError, ValueError) as exc:
            raise _unauthorized("invalid exp claim") from exc
    if nbf is not None:
        try:
            if current < float(nbf):
                raise _unauthorized("token not yet valid")
        except (TypeError, ValueError) as exc:
            raise _unauthorized("invalid nbf claim") from exc
    if issuer and claims.get("iss") != issuer:
        raise _unauthorized("invalid issuer")
    if audience:
        aud = claims.get("aud")
        if isinstance(aud, str):
            aud = [aud]
        if not isinstance(aud, list) or audience not in aud:
            raise _unauthorized("invalid audience")

    return claims


def claims_actor(claims: dict[str, Any], role_key: str = "role") -> tuple[str, str]:
    """从 claims 提取 (actor, role)。

    actor 优先 ``sub``，其次 ``actor``；role 优先 ``role``，其次 ``roles`` 首项。
    """
    actor = claims.get("sub") or claims.get("actor") or "system"
    role = claims.get(role_key)
    if not role:
        roles = claims.get("roles")
        if isinstance(roles, list) and roles:
            role = roles[0]
    if not role:
        role = "MES_OPERATOR"
    return str(actor), str(role)
