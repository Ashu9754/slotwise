import hashlib
import hmac
import time

from app.errors import Unauthenticated


# region: verify
def verify_signature(body: bytes, timestamp: str, signature: str, secret: str,
                     *, tolerance: int = 300, clock=time.time) -> None:
    """Reject forged webhooks and old ones replayed by an attacker."""
    if not timestamp.isdigit() or abs(clock() - int(timestamp)) > tolerance:
        raise Unauthenticated("Webhook timestamp is outside the allowed window.")
    signed = timestamp.encode() + b"." + body
    expected = hmac.new(secret.encode(), signed, hashlib.sha256).hexdigest()
    if not hmac.compare_digest(expected.encode(), signature.encode()):
        raise Unauthenticated("Webhook signature does not match.")
# endregion
