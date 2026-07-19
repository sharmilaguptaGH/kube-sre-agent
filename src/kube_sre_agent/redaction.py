import re


SENSITIVE_PATTERNS = [
    re.compile(r"(?i)(password|passwd|pwd)\s*[:=]\s*[^,\s]+"),
    re.compile(r"(?i)(token|access_token|id_token|refresh_token)\s*[:=]\s*[^,\s]+"),
    re.compile(r"(?i)(api[_-]?key|apikey)\s*[:=]\s*[^,\s]+"),
    re.compile(r"(?i)(secret|client_secret)\s*[:=]\s*[^,\s]+"),
    re.compile(r"(?i)(connectionstring|connection_string)\s*[:=]\s*[^,\n]+"),
    re.compile(r"(?i)authorization:\s*bearer\s+[a-z0-9._\-]+"),
]


def redact_text(value: str | None) -> str | None:
    if value is None:
        return None

    redacted = value

    for pattern in SENSITIVE_PATTERNS:
        redacted = pattern.sub("<REDACTED>", redacted)

    return redacted


def truncate_lines(value: str, max_lines: int) -> str:
    lines = value.splitlines()

    if len(lines) <= max_lines:
        return value

    omitted = len(lines) - max_lines

    return (
        "\n".join(lines[-max_lines:])
        + f"\n... <truncated: omitted {omitted} earlier lines>"
    )