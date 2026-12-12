"""Sign and validate browser links for conversation threads."""

import base64
import hashlib
import hmac
import secrets
from uuid import UUID


# Process-local secret: conversation links remain signed without an env setting.
# Links stop validating after an app restart, when a new secret is generated.
_THREAD_TOKEN_SECRET = secrets.token_bytes(32)


def encode_thread_token(thread_id: str) -> str:
    """Create a signed, URL-safe token for a conversation thread.

    Args:
        thread_id: UUID identifying the conversation thread.

    Returns:
        URL-safe encoded token containing the thread ID and its HMAC signature.
    """
    signature = hmac.new(_THREAD_TOKEN_SECRET, thread_id.encode(), hashlib.sha256).hexdigest()
    value = base64.urlsafe_b64encode(f"{thread_id}.{signature}".encode())
    return value.decode().rstrip("=")


def decode_thread_token(token: str) -> str | None:
    """Validate a signed browser token and return its conversation thread ID.

    Args:
        token: URL-safe token previously created by encode_thread_token.

    Returns:
        The validated conversation UUID as a string, or None when the token
        is empty, malformed, or has an invalid signature.
    """
    if not token:
        return None
    try:
        padded = token + "=" * (-len(token) % 4)
        value = base64.urlsafe_b64decode(padded.encode()).decode()
        thread_id, signature = value.rsplit(".", 1)
        parsed = UUID(thread_id)
        expected = hmac.new(
            _THREAD_TOKEN_SECRET, str(parsed).encode(), hashlib.sha256
        ).hexdigest()
        return str(parsed) if hmac.compare_digest(signature, expected) else None
    except (ValueError, UnicodeDecodeError):
        return None
