"""Orders, products, refunds and tickets. All money rules live here (no AI)."""

import json
import re
import threading
from collections.abc import Mapping
from datetime import date
from pathlib import Path
from types import MappingProxyType
from typing import Any

from copilot.config import store_today
from copilot.safety import mask_pii

MAX_PRODUCTS = 5
_EVERY_CATEGORY = frozenset({"fresh", "grocery", "household", "electronics"})
# Which item categories each refund reason fits (R9, R10).
REASON_CATEGORIES: Mapping[str, frozenset[str]] = MappingProxyType(
    {
        "damaged": _EVERY_CATEGORY,
        "wrong_item": _EVERY_CATEGORY,
        "missing": _EVERY_CATEGORY,
        "expired": frozenset({"fresh", "grocery"}),
        "not_working": frozenset({"electronics"}),
        "changed_mind": frozenset({"grocery", "household"}),
    }
)
# Last day a refund is allowed. The delivery day is day 0 (R11).
FRESH_LIMIT_DAYS = 1
OTHER_LIMIT_DAYS = 7
TICKET_CATEGORIES = (
    "order_status",
    "refund",
    "delivery_problem",
    "product_question",
    "complaint",
    "other",
)
TICKET_PRIORITIES = ("low", "normal", "high", "urgent")
MAX_SUMMARY_CHARS = 200

_ORDER_ID = re.compile(r"#?QB[ -]?([0-9]{4})", re.IGNORECASE)


def normalize_order_id(text: str) -> str | None:
    """Return the ID in standard form, like "QB-1001", or None (R1)."""
    match = _ORDER_ID.fullmatch(text.strip())
    return f"QB-{match.group(1)}" if match else None


def _normalize_sku(sku: str) -> str:
    return sku.strip().upper()


def _normalize_reason(reason: str) -> str:
    """Turn "Wrong item" or "wrong-item" into "wrong_item" (R9)."""
    return re.sub(r"[ -]+", "_", reason.strip().lower())


def _find_line(order: dict[str, Any], sku: str) -> dict[str, Any] | None:
    """Return the item line with this SKU, or None (R8)."""
    wanted = _normalize_sku(sku)
    return next((line for line in order["items"] if line["sku"] == wanted), None)


def _not_eligible(message: str) -> dict[str, Any]:
    return {"eligible": False, "amount": 0, "message": message}


def _ticket_problem(summary: str, category: str, priority: str) -> str | None:
    """Say why the ticket text is refused, or None when it is fine (R15, R16)."""
    if not summary.strip():
        return "The summary is empty."
    if len(summary) > MAX_SUMMARY_CHARS:
        return f"The summary is longer than {MAX_SUMMARY_CHARS} characters."
    if category not in TICKET_CATEGORIES:
        return f"The category must be one of: {', '.join(TICKET_CATEGORIES)}."
    if priority not in TICKET_PRIORITIES:
        return f"The priority must be one of: {', '.join(TICKET_PRIORITIES)}."
    return None


def _mask_phone(phone: str) -> str:
    """Show only the first 4 and the last 2 digits (R3)."""
    return f"{phone[:4]}-*****{phone[-2:]}"


def _load(path: Path, key: str) -> dict[str, dict[str, Any]]:
    """Read a JSON list of records and index it by one field."""
    return {record[key]: record for record in json.loads(path.read_text(encoding="utf-8"))}


class Store:
    """One store with its own refunds and tickets, starting empty (R18)."""

    def __init__(self, data_dir: str | Path = "data", today: str | None = None) -> None:
        self._orders = _load(Path(data_dir) / "orders.json", "order_id")
        self._products = _load(Path(data_dir) / "products.json", "sku")
        self._today = date.fromisoformat(store_today() if today is None else today)
        self._refunds: list[dict[str, Any]] = []
        self._tickets: list[dict[str, Any]] = []
        # Tools can run at the same time. The lock makes "check, then save" one step,
        # so one item can never be refunded twice. One lock per store.
        self._lock = threading.Lock()

    def get_order(self, order_id: str) -> dict[str, Any] | None:
        """Return the order with personal data hidden, or None (R2 to R4)."""
        order = self._find_order(order_id)
        if order is None:
            return None
        return {
            "order_id": order["order_id"],
            "customer_name": order["customer_name"],
            "phone": _mask_phone(order["phone"]),
            "area": order["area"],
            "note": mask_pii(order["note"]),
            "status": order["status"],
            "placed_on": order["placed_on"],
            "delivered_on": order["delivered_on"],
            "items": [self._item_details(line) for line in order["items"]],
            "delivery_fee": order["delivery_fee"],
            "total": order["total"],
        }

    def find_products(self, query: str) -> list[dict[str, Any]]:
        """Find products by part of the name or SKU, at most 5 (R6)."""
        wanted = query.strip().lower()
        if not wanted:
            return []
        found = [
            {key: product[key] for key in ("sku", "name", "category", "price", "in_stock")}
            for product in self._products.values()
            if wanted in product["name"].lower() or wanted in product["sku"].lower()
        ]
        return found[:MAX_PRODUCTS]

    def check_refund(self, order_id: str, sku: str, reason: str) -> dict[str, Any]:
        """Say if an item line can be refunded, and how much. It never pays."""
        order = self._find_order(order_id)
        if order is None:
            return _not_eligible("The order was not found.")
        if order["status"] != "delivered":
            return _not_eligible("Only delivered orders can be refunded.")
        line = _find_line(order, sku)
        if line is None:
            return _not_eligible("The item is not in this order.")
        problem = self._reason_problem(line, reason) or self._time_problem(order, line)
        if problem:
            return _not_eligible(problem)
        if self._already_refunded(order["order_id"], line["sku"]):
            return _not_eligible("This item was already refunded.")
        amount = line["qty"] * line["price"]
        return {"eligible": True, "amount": amount, "message": f"Can be refunded for Rs {amount}."}

    def issue_refund(self, order_id: str, sku: str, reason: str) -> dict[str, Any]:
        """Refund one item line. Every rule is checked again first (R14)."""
        with self._lock:
            return self._issue_refund(order_id, sku, reason)

    def _issue_refund(self, order_id: str, sku: str, reason: str) -> dict[str, Any]:
        check = self.check_refund(order_id, sku, reason)
        if not check["eligible"]:
            return {"ok": False, "error": check["message"]}
        refund = {
            "refund_id": f"RF-{len(self._refunds) + 1:04d}",
            "order_id": normalize_order_id(order_id),
            "sku": _normalize_sku(sku),
            "reason": _normalize_reason(reason),
            "amount": check["amount"],
        }
        self._refunds.append(refund)
        return {"ok": True, "refund_id": refund["refund_id"], "amount": refund["amount"]}

    def list_refunds(self) -> list[dict[str, Any]]:
        """Return copies, so a caller cannot change the store."""
        return [dict(refund) for refund in self._refunds]

    def create_ticket(
        self, summary: str, category: str, priority: str, order_id: str | None = None
    ) -> dict[str, Any]:
        """Create a ticket for staff. An empty order ID means no order (R15 to R17)."""
        with self._lock:
            return self._create_ticket(summary, category, priority, order_id)

    def _create_ticket(
        self, summary: str, category: str, priority: str, order_id: str | None
    ) -> dict[str, Any]:
        problem = _ticket_problem(summary, category, priority)
        if problem:
            return {"ok": False, "error": problem}
        has_order = bool(order_id and order_id.strip())
        order = self._find_order(order_id) if has_order else None
        if has_order and order is None:
            return {"ok": False, "error": "The order was not found."}
        ticket = {
            "ticket_id": f"T-{len(self._tickets) + 1:04d}",
            "summary": mask_pii(summary),
            "category": category,
            "priority": priority,
            "order_id": order["order_id"] if order else None,
        }
        self._tickets.append(ticket)
        return {"ok": True, "ticket_id": ticket["ticket_id"]}

    def list_tickets(self) -> list[dict[str, Any]]:
        """Return copies, so a caller cannot change the store."""
        return [dict(ticket) for ticket in self._tickets]

    def _already_refunded(self, order_id: str, sku: str) -> bool:
        return any(r["order_id"] == order_id and r["sku"] == sku for r in self._refunds)

    def _category(self, line: dict[str, Any]) -> str:
        return self._products[line["sku"]]["category"]

    def _reason_problem(self, line: dict[str, Any], reason: str) -> str | None:
        """Say why the reason is refused, or None when it is fine (R9, R10)."""
        categories = REASON_CATEGORIES.get(_normalize_reason(reason))
        if categories is None:
            return "The reason is not accepted."
        if self._category(line) not in categories:
            return "The reason does not fit this kind of item."
        return None

    def _time_problem(self, order: dict[str, Any], line: dict[str, Any]) -> str | None:
        """Say why the date is refused, or None when it is in time (R11)."""
        days = (self._today - date.fromisoformat(order["delivered_on"])).days
        if days < 0:
            return "The delivery date is after today."
        limit = FRESH_LIMIT_DAYS if self._category(line) == "fresh" else OTHER_LIMIT_DAYS
        if days > limit:
            return f"It is too late. The limit for this item is {limit} day(s) after delivery."
        return None

    def _find_order(self, order_id: str) -> dict[str, Any] | None:
        """Return the stored order. It has the full phone number: never show it."""
        standard_id = normalize_order_id(order_id)
        return self._orders.get(standard_id) if standard_id else None

    def _item_details(self, line: dict[str, Any]) -> dict[str, Any]:
        product = self._products[line["sku"]]
        return {
            "sku": line["sku"],
            "name": product["name"],
            "category": product["category"],
            "qty": line["qty"],
            "price": line["price"],  # the price in the order, not today's price
            "line_total": line["qty"] * line["price"],
        }
