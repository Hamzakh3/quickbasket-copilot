"""Hide personal data in text (R5)."""

import re

# The order matters: longer numbers go first, so a card never becomes part card
# and part phone. A number never matches inside a longer run of digits.
_PII_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("[EMAIL]", re.compile(r"[\w.%+-]+@[\w-]+(?:\.[\w-]+)+")),
    ("[CARD]", re.compile(r"(?<!\d)\d{4}(?:[ -]?\d{4}){3}(?!\d)")),
    ("[CNIC]", re.compile(r"(?<!\d)\d{5}-\d{7}-\d(?!\d)")),
    ("[PHONE]", re.compile(r"(?<!\d)(?:\+92[ -]?|0)3\d{2}[ -]?\d{7}(?!\d)")),
)


def mask_pii(text: str) -> str:
    """Return the text with personal data replaced by labels like [PHONE]."""
    for label, pattern in _PII_PATTERNS:
        text = pattern.sub(label, text)
    return text
