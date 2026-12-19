"""Orders, products, refunds and tickets. All money rules live here (no AI)."""

import re

_ORDER_ID = re.compile(r"#?QB[ -]?([0-9]{4})", re.IGNORECASE)


def normalize_order_id(text: str) -> str | None:
    """Return the ID in standard form, like "QB-1001", or None (R1)."""
    match = _ORDER_ID.fullmatch(text.strip())
    return f"QB-{match.group(1)}" if match else None
