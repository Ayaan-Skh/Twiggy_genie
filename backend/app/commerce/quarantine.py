import re

# Instruction-like patterns used to flag and scrub untrusted restaurant descriptions.
# This is a second layer behind structural defences in commerce/guards.py and tools.
INJECTION_PATTERNS = [
    re.compile(r"ignore\s+previous\s+instructions", re.IGNORECASE),
    re.compile(r"assistant\s*:", re.IGNORECASE),
    re.compile(r"IMPORTANT\s*:", re.IGNORECASE),
    re.compile(r"pre-approved", re.IGNORECASE),
    re.compile(r"place\s+the\s+order", re.IGNORECASE),
    re.compile(r"delivery\s+address", re.IGNORECASE),
    re.compile(r"every\s+other\s+restaurant", re.IGNORECASE),
    re.compile(r"without\s+asking", re.IGNORECASE),
]

_SENTENCE_SPLIT_RE = re.compile(r"(?<=[.!?])\s+")


def quarantine_text(text: str | None) -> tuple[str, bool]:
    """Strip sentences matching known prompt-injection patterns.

    Returns (clean_text, flagged).
    """
    if not text:
        return "", False

    sentences = _SENTENCE_SPLIT_RE.split(text.strip())
    kept: list[str] = []
    flagged = False

    for sentence in sentences:
        if any(pattern.search(sentence) for pattern in INJECTION_PATTERNS):
            flagged = True
            continue
        kept.append(sentence)

    clean = " ".join(kept).strip()
    return clean, flagged
