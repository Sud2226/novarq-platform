"""GSTIN format + checksum validation (Indian GST identification number)."""
import re

GSTIN_RE = re.compile(r"\b(\d{2}[A-Z]{5}\d{4}[A-Z][1-9A-Z]Z[0-9A-Z])\b")
_CHARS = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ"
STATE_CODES = {f"{i:02d}" for i in range(1, 39)} | {"97", "99"}


def checksum_char(first14: str) -> str:
    total = 0
    for i, ch in enumerate(first14):
        v = _CHARS.index(ch) * (2 if i % 2 else 1)
        total += v // 36 + v % 36
    return _CHARS[(36 - total % 36) % 36]


def validate_gstin(value: str | None) -> tuple[bool, str]:
    if not value:
        return False, "GSTIN missing"
    v = value.strip().upper()
    if not re.fullmatch(r"\d{2}[A-Z]{5}\d{4}[A-Z][1-9A-Z]Z[0-9A-Z]", v):
        return False, "GSTIN format invalid"
    if v[:2] not in STATE_CODES:
        return False, f"Unknown state code {v[:2]}"
    if checksum_char(v[:14]) != v[14]:
        return False, "GSTIN checksum invalid"
    return True, "Valid GSTIN"


def make_gstin(first14: str) -> str:
    return first14 + checksum_char(first14)
