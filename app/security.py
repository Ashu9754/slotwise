import base64
import hashlib
import hmac
import os
import time

from app.errors import Unauthenticated

SCRYPT = {"n": 2**14, "r": 8, "p": 5, "maxmem": 64 * 1024 * 1024}


# region: passwords
def hash_password(password: str) -> str:
    salt = os.urandom(16)
    digest = hashlib.scrypt(password.encode(), salt=salt, **SCRYPT)
    return f"scrypt${salt.hex()}${digest.hex()}"


def verify_password(password: str, stored: str) -> bool:
    _, salt, expected = stored.split("$")
    digest = hashlib.scrypt(password.encode(), salt=bytes.fromhex(salt), **SCRYPT)
    return hmac.compare_digest(digest.hex(), expected)
# endregion


# region: tokens
def sign_token(user_id: int, org_id: int, secret: str, ttl: int = 8 * 3600) -> str:
    body = f"{user_id}.{org_id}.{int(time.time()) + ttl}"
    mac = hmac.new(secret.encode(), body.encode(), hashlib.sha256).digest()
    return f"{body}.{base64.urlsafe_b64encode(mac).decode().rstrip('=')}"


def read_token(token: str, secret: str) -> tuple[int, int]:
    body, _, mac = token.rpartition(".")
    expected = hmac.new(secret.encode(), body.encode(), hashlib.sha256).digest()
    encoded = base64.urlsafe_b64encode(expected).decode().rstrip("=")
    if not hmac.compare_digest(mac.encode(), encoded.encode()):
        raise Unauthenticated("Sign in to continue.")
    user_id, org_id, expires = (int(part) for part in body.split("."))
    if expires < time.time():
        raise Unauthenticated("Your session has expired. Sign in again.")
    return user_id, org_id
# endregion
