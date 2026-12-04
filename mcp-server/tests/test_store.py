import asyncio
import sqlite3
from datetime import date

import pytest

from store_mcp import server, store
from store_mcp.seed import seed

TODAY = date(2026, 12, 4)
DEMO_PHONE4 = "1042"


@pytest.fixture
def conn():
    c = sqlite3.connect(":memory:", check_same_thread=False)  # MCP runs sync tools in worker threads
    c.row_factory = sqlite3.Row
    seed(c, today=TODAY)
    yield c
    c.close()


# ---------- search_products ----------

def test_search_finds_running_shoes_under_budget(conn):
    results = store.search_products(conn, "running shoes", max_price_inr=3000)
    assert results, "expected at least one result"
    assert results[0]["name"] == "Running Shoes Air Lite"
    assert all(r["price_inr"] <= 3000 for r in results)


def test_search_filters(conn):
    results = store.search_products(conn, "", category="grocery", returnable_only=True)
    assert results == []  # grocery is non-returnable
    in_stock = store.search_products(conn, "", in_stock_only=True, limit=25)
    assert all(r["in_stock"] for r in in_stock)


def test_search_rejects_unknown_category(conn):
    with pytest.raises(store.StoreError):
        store.search_products(conn, "shoes", category="cars")


# ---------- check_stock ----------

def test_check_stock(conn):
    result = store.check_stock(conn, "p001")  # lower case is accepted
    assert result["product_id"] == "P001"
    assert result["availability"] == "in_stock"


def test_check_stock_unknown_product(conn):
    with pytest.raises(store.StoreError, match="No product"):
        store.check_stock(conn, "P999")


# ---------- get_order_status ----------

def test_order_status_shipped(conn):
    result = store.get_order_status(conn, 1042, DEMO_PHONE4, today=TODAY)
    assert result["status"] == "shipped"
    assert result["tracking_no"].startswith("TRK1042")
    assert "expected_delivery" in result
    assert "phone" not in result  # never leak personal data


def test_order_status_wrong_phone_gives_same_error_as_missing_order(conn):
    with pytest.raises(store.StoreError) as wrong_phone:
        store.get_order_status(conn, 1042, "0000", today=TODAY)
    with pytest.raises(store.StoreError) as missing:
        store.get_order_status(conn, 99999, DEMO_PHONE4, today=TODAY)
    assert str(wrong_phone.value) == str(missing.value)


@pytest.mark.parametrize("bad", ["12", "abcd", "12345", ""])
def test_order_status_validates_phone(conn, bad):
    with pytest.raises(store.StoreError, match="last 4 digits"):
        store.get_order_status(conn, 1042, bad, today=TODAY)


def test_delivered_order_shows_return_window(conn):
    result = store.get_order_status(conn, 1043, DEMO_PHONE4, today=TODAY)
    assert result["return_window_open"] is True
    result = store.get_order_status(conn, 1044, DEMO_PHONE4, today=TODAY)
    assert result["return_window_open"] is False


# ---------- create_return ----------

def test_create_return_inside_window(conn):
    result = store.create_return(conn, 1043, DEMO_PHONE4, "P009", "size_fit", today=TODAY)
    assert result["status"] == "pickup_scheduled"
    assert result["return_id"] == "R00001"


def test_cannot_return_twice(conn):
    order_qty = conn.execute("SELECT qty FROM order_items WHERE order_id = 1043").fetchone()[0]
    store.create_return(conn, 1043, DEMO_PHONE4, "P009", "size_fit", qty=order_qty, today=TODAY)
    with pytest.raises(store.StoreError, match="can still be returned"):
        store.create_return(conn, 1043, DEMO_PHONE4, "P009", "size_fit", today=TODAY)


def test_return_window_closed(conn):
    with pytest.raises(store.StoreError, match="return window"):
        store.create_return(conn, 1044, DEMO_PHONE4, "P004", "quality", today=TODAY)


def test_cannot_return_undelivered_order(conn):
    with pytest.raises(store.StoreError, match="after delivery"):
        store.create_return(conn, 1042, DEMO_PHONE4, "P001", "changed_mind", today=TODAY)


def test_cannot_return_item_not_in_order(conn):
    with pytest.raises(store.StoreError, match="not part of order"):
        store.create_return(conn, 1043, DEMO_PHONE4, "P001", "damaged", today=TODAY)


def test_cannot_return_grocery(conn):
    row = conn.execute(
        """SELECT o.id, c.phone, p.id AS pid FROM orders o
           JOIN customers c ON c.id = o.customer_id
           JOIN order_items oi ON oi.order_id = o.id
           JOIN products p ON p.id = oi.product_id
           WHERE o.status = 'delivered' AND p.returnable = 0 LIMIT 1"""
    ).fetchone()
    with pytest.raises(store.StoreError, match="cannot be returned"):
        store.create_return(conn, row["id"], row["phone"][-4:], row["pid"], "quality", today=TODAY)


def test_rejects_unknown_reason(conn):
    with pytest.raises(store.StoreError, match="reason"):
        store.create_return(conn, 1043, DEMO_PHONE4, "P009", "i just want money", today=TODAY)


# ---------- MCP layer ----------

def test_mcp_lists_the_four_tools():
    tools = asyncio.run(server.mcp.list_tools())
    assert {t.name for t in tools} == {"search_products", "check_stock", "get_order_status", "create_return"}


def test_mcp_tool_call_end_to_end(conn, monkeypatch):
    monkeypatch.setattr(server, "_conn", conn)
    result = asyncio.run(server.mcp.call_tool("check_stock", {"product_id": "P001"}))
    assert "P001" in str(result)


def test_mcp_policy_error_reaches_the_model(conn, monkeypatch):
    monkeypatch.setattr(server, "_conn", conn)
    with pytest.raises(Exception, match="No order matches"):
        asyncio.run(server.mcp.call_tool("get_order_status", {"order_id": 1042, "phone_last4": "0000"}))
