from __future__ import annotations

from uuid import UUID

import jwt
from jwt import InvalidTokenError
from sqlalchemy.orm import Session, sessionmaker

from zimfiscit.api_keys import ApiKeyPrincipal
from zimfiscit.models import Account

_TOKEN_ISSUER = "zimfiscit-dashboard"
_TOKEN_AUDIENCE = "zimfiscit-api"


def authenticate_dashboard_token(
    token: str,
    *,
    secret: str,
    sessions: sessionmaker[Session],
) -> ApiKeyPrincipal | None:
    try:
        claims = jwt.decode(
            token,
            secret,
            algorithms=["HS256"],
            audience=_TOKEN_AUDIENCE,
            issuer=_TOKEN_ISSUER,
            options={"require": ["aud", "exp", "iat", "iss", "sub", "token_use"]},
        )
    except InvalidTokenError:
        return None

    subject = claims.get("sub")
    if claims.get("token_use") != "dashboard_bff" or not isinstance(subject, str):
        return None

    try:
        account_id = UUID(subject)
    except ValueError:
        return None

    with sessions() as session:
        account = session.get(Account, account_id)
        if account is None:
            return None
        return ApiKeyPrincipal(
            api_key_id=None,
            business_id=account.business_id,
            device_id=None,
        )
