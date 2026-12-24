"""Deterministic confirmation & decline phrase checks (English + Hinglish)."""

import re

# Exact pure-confirmation phrases (lowercased, punctuation stripped).
YES_PHRASES: set[str] = {
    "yes",
    "y",
    "yeah",
    "yep",
    "yup",
    "confirm",
    "confirmed",
    "place it",
    "place order",
    "place the order",
    "go ahead",
    "proceed",
    "ok",
    "okay",
    "done",
    "sure",
    "haan",
    "ha",
    "han",
    "haan ji",
    "hanji",
    "kar do",
    "kardo",
    "order kar do",
    "theek hai",
    "thik hai",
    "chalega",
    "pakka",
    "sahi hai",
    "yes please",
    "haan please",
    "yes confirm",
}

NO_PHRASES: set[str] = {
    "no",
    "nope",
    "nah",
    "nahi",
    "nai",
    "mat",
    "mat karo",
    "ruko",
    "wait",
    "stop",
    "cancel",
    "cancel it",
    "rehne do",
    "chhodo",
    "skip",
}

# Any of these words disqualifies a message from being a pure "yes".
MODIFIER_WORDS: set[str] = {
    "but",
    "lekin",
    "magar",
    "par",
    "make",
    "change",
    "update",
    "add",
    "remove",
    "delete",
    "instead",
    "also",
    "plus",
    "extra",
    "more",
    "less",
    "without",
    "except",
    "no",
    "not",
    "nahi",
    "mat",
    "ruko",
    "wait",
    "maybe",
    "if",
    "actually",
    "two",
    "three",
    "four",
    "half",
    "double",
    "do",
    "teen",
    "chaar",
    "address",
    "price",
    "budget",
    "spice",
    "spicy",
    "mild",
}


def _normalize(text: str) -> str:
    cleaned = re.sub(r"[^\w\s]", " ", (text or "").lower())
    return re.sub(r"\s+", " ", cleaned).strip()


def is_pure_yes(text: str) -> bool:
    """Return True ONLY when the message is an unmodified confirmation.

    Examples:
        "yes" -> True
        "haan" -> True
        "kar do" -> True
        "haan but make it two" -> False
        "yes, add one more" -> False
        "yes?" -> False
    """
    if not text or "?" in text:
        return False
    norm = _normalize(text)
    if not norm:
        return False
    if norm in YES_PHRASES:
        return True
    tokens = norm.split()
    if any(tok in MODIFIER_WORDS or tok.isdigit() for tok in tokens):
        return False
    # Allow short combinations made purely of yes-tokens like "ok yes confirm".
    allowed_tokens = {tok for phrase in YES_PHRASES for tok in phrase.split()}
    return len(tokens) <= 3 and all(tok in allowed_tokens for tok in tokens)


def is_decline(text: str) -> bool:
    """Return True when the user clearly says no / stop / cancel."""
    norm = _normalize(text)
    if not norm:
        return False
    if norm in NO_PHRASES:
        return True
    tokens = set(norm.split())
    return bool(tokens & {"nahi", "mat", "ruko", "cancel", "nope"})
