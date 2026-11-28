"""Best-effort removal of obvious secrets; not a guarantee of anonymization."""
import re

PATTERNS = [
    r'(?i)\b(?:gh[pousr]_[A-Za-z0-9_]{15,}|github_pat_[A-Za-z0-9_]{15,}|sk-[A-Za-z0-9_-]{15,}|AKIA[A-Z0-9]{16})\b',
    r'(?im)(?:api[_ -]?key|password|access[_ -]?token|secret)\s*[:=]\s*[\"\']?[^\s\"\',;]{6,}',
    r'(?i)\bBearer\s+[A-Za-z0-9._~-]{10,}',
    r'\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b',
    r'-----BEGIN [^-\n]*PRIVATE KEY-----[\s\S]*?-----END [^-\n]*PRIVATE KEY-----',
]

def redact(text: str) -> str:
    for pattern in PATTERNS:
        text = re.sub(pattern, '[REDACTED]', text)
    return text
