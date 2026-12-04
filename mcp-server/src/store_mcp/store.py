"""Business logic for the demo store.

Kept separate from the MCP layer so it can be tested without an MCP client
and reused later by the support agent.
"""

from __future__ import annotations

import re
import sqlite3
from datetime import date, datetime, timedelta

RETURN_WINDOW_DAYS = 7
RETURN_REASONS = ("damaged", "wrong_item", "size_fit", "quality", "not_as_described", "changed_mind")
CATEGORIES = ("footwear", "clothing", "electronics", "home_kitchen", "grocery", "beauty")

STATUS_TEXT = {
    "placed": "Order placed. It will be shipped soon.",
    "shipped": "Shipped and on the way.",
    "out_for_delivery": "Out for delivery today.",
    "delivered": "Delivered.",
    "cancelled": "Cancelled.",
}


class StoreError(ValueError):
    """An error the assistant should explain to the customer."""


# ---------- validation helpers ----------

def _check_order_id(order_id: int) -> int:
    if not isinstance(order_id, int) or isinstance(order_id, bool) or order_id <= 0:
        raise StoreError("order_id must be a positive whole number, for example 1042.")
    return order_id


def _check_phone_last4(phone_last4: str) -> str:
    phone_last4 = str(phone_last4).strip()
    if not re.fullmatch(r"\d{4}", phone_last4):
        raise StoreError("phone_last4 must be exactly the last 4 digits of the phone number on the order.")
    return phone_last4


def _verified_order(conn: sqlite3.Connection, order_id: int, phone_last4: str) -> sqlite3.Row:
    """Return the order only if the phone number matches. Same message for both failures,
    so nobody can find out which order numbers exist."""
    order_id = _check_order_id(order_id)
    phone_last4 = _check_phone_last4(phone_last4)
    row = conn.execute(
        """SELECT o.*, c.name AS customer_name, c.phone AS phone
           FROM orders o JOIN customers c ON c.id = o.customer_id WHERE o.id = ?""",
        (order_id,),
    ).fetchone()
    if row is None or not row["phone"].endswith(phone_last4):
        raise StoreError("No order matches that order number and phone number. Please check both and try again.")
    return row


def _product_public(row: sqlite3.Row) -> dict:
    return {
        "product_id": row["id"],
        "name": row["name"],
        "brand": row["brand"],
        "category": row["category"],
        "price_inr": row["price_inr"],
        "description": row["description"],
        "returnable": bool(row["returnable"]),
        "in_stock": row["stock"] > 0,
    }


# ---------- tools ----------

def search_products(
    conn: sqlite3.Connection,
    query: str = "",
    category: str | None = None,
    max_price_inr: int | None = None,
    returnable_only: bool = False,
    in_stock_only: bool = False,
    limit: int = 10,
) -> list[dict]:
    """Keyword search over name, brand, category and description, with filters."""
    if category is not None and category not in CATEGORIES:
        raise StoreError(f"Unknown category '{category}'. Use one of: {', '.join(CATEGORIES)}.")
    if max_price_inr is not None and max_price_inr <= 0:
        raise StoreError("max_price_inr must be greater than 0.")
    limit = max(1, min(int(limit), 25))

    sql = "SELECT * FROM products WHERE 1=1"
    params: list = []
    if category:
        sql += " AND category = ?"
        params.append(category)
    if max_price_inr is not None:
        sql += " AND price_inr <= ?"
        params.append(max_price_inr)
    if returnable_only:
        sql += " AND returnable = 1"
    if in_stock_only:
        sql += " AND stock > 0"
    rows = conn.execute(sql, params).fetchall()

    words = [w for w in re.findall(r"[a-z0-9]+", query.lower()) if len(w) > 1]
    if not words:
        return [_product_public(r) for r in sorted(rows, key=lambda r: r["price_inr"])[:limit]]

    def score(r: sqlite3.Row) -> int:
        text = f"{r['name']} {r['brand']} {r['category']} {r['description']}".lower()
        name = r["name"].lower()
        # Plural-tolerant match: "shoes" also matches "shoe".
        return sum((3 if w.rstrip("s") in name else 1) for w in words if w.rstrip("s") in text)

    scored = [(score(r), r) for r in rows]
    scored = [(s, r) for s, r in scored if s > 0]
    scored.sort(key=lambda sr: (-sr[0], sr[1]["price_inr"]))
    return [_product_public(r) for _, r in scored[:limit]]


def check_stock(conn: sqlite3.Connection, product_id: str) -> dict:
    product_id = str(product_id).strip().upper()
    row = conn.execute("SELECT * FROM products WHERE id = ?", (product_id,)).fetchone()
    if row is None:
        raise StoreError(f"No product with id '{product_id}'. Use search_products to find the right id.")
    stock = row["stock"]
    if stock == 0:
        availability = "out_of_stock"
    elif stock <= 5:
        availability = "low_stock"
    else:
        availability = "in_stock"
    return {
        "product_id": row["id"],
        "name": row["name"],
        "price_inr": row["price_inr"],
        "availability": availability,
        "units_available": stock,
    }


def get_order_status(conn: sqlite3.Connection, order_id: int, phone_last4: str, today: date | None = None) -> dict:
    today = today or date.today()
    order = _verified_order(conn, order_id, phone_last4)
    items = conn.execute(
        """SELECT oi.product_id, p.name, oi.qty, oi.price_inr, p.returnable
           FROM order_items oi JOIN products p ON p.id = oi.product_id WHERE oi.order_id = ?""",
        (order["id"],),
    ).fetchall()

    result = {
        "order_id": order["id"],
        "customer_first_name": order["customer_name"].split()[0],
        "status": order["status"],
        "status_text": STATUS_TEXT[order["status"]],
        "order_date": order["order_date"],
        "total_inr": order["total_inr"],
        "items": [
            {"product_id": i["product_id"], "name": i["name"], "qty": i["qty"], "price_inr": i["price_inr"]}
            for i in items
        ],
    }
    if order["courier"]:
        result["courier"] = order["courier"]
        result["tracking_no"] = order["tracking_no"]
    if order["status"] in ("placed", "shipped", "out_for_delivery"):
        result["expected_delivery"] = order["expected_delivery"]
    if order["status"] == "delivered":
        delivered = date.fromisoformat(order["delivered_date"])
        last_day = delivered + timedelta(days=RETURN_WINDOW_DAYS)
        result["delivered_date"] = order["delivered_date"]
        result["return_window_open"] = today <= last_day
        result["return_window_last_day"] = last_day.isoformat()
    return result


def create_return(
    conn: sqlite3.Connection,
    order_id: int,
    phone_last4: str,
    product_id: str,
    reason: str,
    qty: int = 1,
    today: date | None = None,
) -> dict:
    """Create a return request, enforcing the return policy."""
    today = today or date.today()
    order = _verified_order(conn, order_id, phone_last4)
    product_id = str(product_id).strip().upper()

    if reason not in RETURN_REASONS:
        raise StoreError(f"reason must be one of: {', '.join(RETURN_REASONS)}.")
    if not isinstance(qty, int) or qty <= 0:
        raise StoreError("qty must be a positive whole number.")

    if order["status"] != "delivered":
        raise StoreError(
            f"Order {order['id']} is '{order['status']}', so it cannot be returned yet. "
            "Returns are only possible after delivery."
        )

    item = conn.execute(
        """SELECT oi.qty, p.name, p.returnable FROM order_items oi
           JOIN products p ON p.id = oi.product_id WHERE oi.order_id = ? AND oi.product_id = ?""",
        (order["id"], product_id),
    ).fetchone()
    if item is None:
        raise StoreError(f"Product '{product_id}' is not part of order {order['id']}.")
    if not item["returnable"]:
        raise StoreError(f"'{item['name']}' cannot be returned. Grocery and beauty items are non-returnable.")

    last_day = date.fromisoformat(order["delivered_date"]) + timedelta(days=RETURN_WINDOW_DAYS)
    if today > last_day:
        raise StoreError(
            f"The return window for order {order['id']} closed on {last_day.isoformat()} "
            f"({RETURN_WINDOW_DAYS} days after delivery)."
        )

    already = conn.execute(
        "SELECT COALESCE(SUM(qty), 0) FROM returns WHERE order_id = ? AND product_id = ?",
        (order["id"], product_id),
    ).fetchone()[0]
    if already + qty > item["qty"]:
        raise StoreError(
            f"Only {item['qty'] - already} unit(s) of '{item['name']}' can still be returned on this order."
        )

    count = conn.execute("SELECT COUNT(*) FROM returns").fetchone()[0]
    return_id = f"R{count + 1:05d}"
    conn.execute(
        "INSERT INTO returns VALUES (?,?,?,?,?,?,?)",
        (return_id, order["id"], product_id, qty, reason, "pickup_scheduled", datetime.now().isoformat(timespec="seconds")),
    )
    conn.commit()
    return {
        "return_id": return_id,
        "order_id": order["id"],
        "product_id": product_id,
        "product_name": item["name"],
        "qty": qty,
        "reason": reason,
        "status": "pickup_scheduled",
        "next_steps": "A courier will pick up the item within 2 working days. "
                      "The refund goes to the original payment method within 5-7 working days after pickup.",
    }
