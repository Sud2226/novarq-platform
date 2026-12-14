"""Upload validation: extension allowlist, magic bytes, size limit, optional ClamAV malware scan."""
import socket
import struct
from fastapi import HTTPException
from app.core.config import settings

ALLOWED = {
    ".pdf": ("application/pdf", [b"%PDF"]),
    ".png": ("image/png", [b"\x89PNG"]),
    ".jpg": ("image/jpeg", [b"\xff\xd8\xff"]),
    ".jpeg": ("image/jpeg", [b"\xff\xd8\xff"]),
    ".tif": ("image/tiff", [b"II*\x00", b"MM\x00*"]),
    ".tiff": ("image/tiff", [b"II*\x00", b"MM\x00*"]),
    ".docx": ("application/vnd.openxmlformats-officedocument.wordprocessingml.document", [b"PK\x03\x04"]),
    ".xlsx": ("application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", [b"PK\x03\x04"]),
    ".csv": ("text/csv", []),
    ".eml": ("message/rfc822", []),
}


def ext_of(filename: str) -> str:
    return "." + filename.rsplit(".", 1)[-1].lower() if "." in filename else ""


def validate_upload(filename: str, data: bytes, allowed: set[str] | None = None) -> str:
    ext = ext_of(filename)
    if ext not in ALLOWED or (allowed and ext not in allowed):
        raise HTTPException(415, f"File type {ext or '(none)'} is not allowed")
    if len(data) == 0:
        raise HTTPException(400, "Empty file")
    if len(data) > settings.max_upload_mb * 1024 * 1024:
        raise HTTPException(413, f"File exceeds {settings.max_upload_mb} MB")
    ctype, magics = ALLOWED[ext]
    if magics and not any(data.startswith(m) for m in magics):
        raise HTTPException(415, "File content does not match its extension")
    if ext in (".csv", ".eml"):
        try:
            data[:4096].decode("utf-8")
        except UnicodeDecodeError:
            data[:4096].decode("latin-1")
    scan(data)
    return ctype


def scan(data: bytes):
    """ClamAV INSTREAM scan when CLAMAV_HOST is configured."""
    if not settings.clamav_host:
        return
    host = settings.clamav_host.split(":")[0]
    try:
        with socket.create_connection((host, settings.clamav_port), timeout=30) as s:
            s.sendall(b"zINSTREAM\0")
            for i in range(0, len(data), 8192):
                chunk = data[i:i + 8192]
                s.sendall(struct.pack("!L", len(chunk)) + chunk)
            s.sendall(struct.pack("!L", 0))
            reply = s.recv(4096).decode(errors="ignore")
    except OSError as e:
        raise HTTPException(503, f"Malware scanner unavailable: {e}")
    if "FOUND" in reply:
        raise HTTPException(422, "File rejected by malware scanner")
