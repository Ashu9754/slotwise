import secrets

from app.errors import Invalid

# region: upload
MAX_BYTES = 5 * 1024 * 1024
SIGNATURES = {
    b"%PDF-": ("application/pdf", "pdf"),
    b"\x89PNG\r\n\x1a\n": ("image/png", "png"),
    b"\xff\xd8\xff": ("image/jpeg", "jpg"),
}


def check_upload(data: bytes, org_id: int) -> tuple[str, str]:
    """Return (content type, storage key). Trust the bytes, not the filename."""
    if len(data) > MAX_BYTES:
        raise Invalid("Files can be up to 5 MB.")
    for signature, (content_type, extension) in SIGNATURES.items():
        if data.startswith(signature):
            key = f"org/{org_id}/{secrets.token_urlsafe(24)}.{extension}"
            return content_type, key
    raise Invalid("Upload a PDF, PNG or JPEG file.")
# endregion
