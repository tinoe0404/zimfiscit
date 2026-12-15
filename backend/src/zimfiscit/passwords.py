from __future__ import annotations

import base64
import hashlib
import hmac
import secrets

_ALGORITHM = "scrypt"
_N = 2**14
_R = 8
_P = 1
_SALT_BYTES = 16
_KEY_BYTES = 32
MIN_PASSWORD_LENGTH = 12


class PasswordHashError(ValueError):
    pass


def _encode(value: bytes) -> str:
    return base64.urlsafe_b64encode(value).decode("ascii").rstrip("=")


def _decode(value: str) -> bytes:
    padding = "=" * (-len(value) % 4)
    return base64.urlsafe_b64decode(value + padding)


def hash_password(password: str) -> str:
    if len(password) < MIN_PASSWORD_LENGTH:
        raise PasswordHashError(
            f"Password must contain at least {MIN_PASSWORD_LENGTH} characters."
        )
    salt = secrets.token_bytes(_SALT_BYTES)
    key = hashlib.scrypt(
        password.encode("utf-8"),
        salt=salt,
        n=_N,
        r=_R,
        p=_P,
        dklen=_KEY_BYTES,
    )
    return f"{_ALGORITHM}${_N}${_R}${_P}${_encode(salt)}${_encode(key)}"


def verify_password(password: str, encoded: str | None) -> bool:
    if not encoded:
        return False
    try:
        algorithm, n_value, r_value, p_value, salt_value, key_value = encoded.split("$")
        if algorithm != _ALGORITHM:
            return False
        n = int(n_value)
        r = int(r_value)
        p = int(p_value)
        salt = _decode(salt_value)
        expected = _decode(key_value)
    except (ValueError, TypeError):
        return False

    try:
        computed = hashlib.scrypt(
            password.encode("utf-8"),
            salt=salt,
            n=n,
            r=r,
            p=p,
            dklen=len(expected),
        )
    except (ValueError, MemoryError):
        return False
    return hmac.compare_digest(computed, expected)


# A valid scrypt hash of an unguessable value, used to equalize timing for
# unknown accounts.
_DUMMY_HASH = hash_password(secrets.token_urlsafe(32))


def verify_dummy_password(password: str) -> None:
    verify_password(password, _DUMMY_HASH)
