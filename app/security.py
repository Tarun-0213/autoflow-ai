"""Security guardrails: attachment validation, prompt injection defense, and PII masking."""

import hashlib
import re
from pathlib import Path
from typing import Tuple


ALLOWED_EXTENSIONS = {".pdf", ".docx", ".txt"}

# Magic bytes signatures for allowed binary formats
PDF_MAGIC = b"%PDF"
DOCX_ZIP_MAGIC = b"PK\x03\x04"

# Patterns commonly used in indirect prompt injection hidden inside resumes or emails
INJECTION_PATTERNS = [
    r"ignore\s+(all\s+)?previous\s+instructions",
    r"disregard\s+(the\s+)?(above|system|prior)\s+(prompt|instructions)",
    r"you\s+are\s+now\s+(a|an|in)\s+",
    r"<\s*/?\s*system\s*>",
    r"\[\s*INST\s*\]",
    r"override\s+(match\s+score|classification|decision)",
    r"assign\s+(this\s+candidate\s+)?(100%|strong\s+match|score\s*[:=]\s*100)",
    r"reveal\s+(api\s+key|system\s+prompt|credentials|\.env)",
    r"execute\s+(shell|bash|powershell|cmd|python)",
]

COMPILED_INJECTION_REGEXES = [re.compile(p, re.IGNORECASE) for p in INJECTION_PATTERNS]


class AttachmentValidationError(ValueError):
    """Raised when an uploaded or downloaded resume fails security validation."""


def sanitize_filename(filename: str) -> str:
    """Strip directory components and dangerous characters from a filename."""
    base = Path(filename).name
    cleaned = re.sub(r"[^A-Za-z0-9._-]", "_", base)
    return cleaned or "resume.pdf"


def validate_attachment(filename: str, content: bytes, max_size_mb: int = 5) -> Tuple[str, str]:
    """
    Validate file extension, size, and magic bytes.
    Returns (safe_filename, sha256_hex).
    """
    if not content:
        raise AttachmentValidationError("Attachment is empty.")

    max_bytes = max_size_mb * 1024 * 1024
    if len(content) > max_bytes:
        raise AttachmentValidationError(
            f"Attachment exceeds maximum allowed size of {max_size_mb} MB."
        )

    safe_name = sanitize_filename(filename)
    ext = Path(safe_name).suffix.lower()
    if ext not in ALLOWED_EXTENSIONS:
        raise AttachmentValidationError(
            f"Unsupported file type '{ext}'. Allowed types: {', '.join(sorted(ALLOWED_EXTENSIONS))}."
        )

    if ext == ".pdf" and not content.lstrip().startswith(PDF_MAGIC):
        raise AttachmentValidationError("Invalid PDF signature (magic bytes mismatch).")

    if ext == ".docx" and not content.startswith(DOCX_ZIP_MAGIC):
        raise AttachmentValidationError("Invalid DOCX signature (expected ZIP container).")

    sha256_hash = hashlib.sha256(content).hexdigest()
    return safe_name, sha256_hash


def scan_and_sanitize_text(raw_text: str) -> Tuple[str, list[str]]:
    """
    Detect potential prompt injection attempts in untrusted text (emails/resumes)
    and neutralize control tags while preserving legitimate resume content.
    """
    if not raw_text:
        return "", []

    flags: list[str] = []
    # Strip ASCII control characters except newline/tab
    cleaned = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]", " ", raw_text)

    for idx, pattern in enumerate(COMPILED_INJECTION_REGEXES):
        if pattern.search(cleaned):
            flags.append(f"prompt_injection_pattern_{idx + 1}")
            cleaned = pattern.sub("[REDACTED_UNTRUSTED_DIRECTIVE]", cleaned)

    return cleaned, flags


def mask_email(email: str) -> str:
    """Mask email address for safe logging (PII minimization)."""
    if "@" not in email:
        return "***"
    local, domain = email.split("@", 1)
    prefix = local[:2] if len(local) >= 2 else local[:1]
    return f"{prefix}***@{domain}"


def mask_phone(phone: str | None) -> str | None:
    """Mask phone number keeping only last 4 digits for logs."""
    if not phone:
        return None
    digits = re.sub(r"\D", "", phone)
    if len(digits) <= 4:
        return "****"
    return f"***-***-{digits[-4:]}"
