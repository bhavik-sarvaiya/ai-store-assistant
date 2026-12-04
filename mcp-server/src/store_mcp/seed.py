"""Create the demo store database with synthetic data.

All data is made up: products, customers, phone numbers and orders.
The random generator is seeded, so the same `today` always gives the same data.
Dates are relative to `today`, so the demo always has fresh orders.
"""

from __future__ import annotations

import random
import sqlite3
from datetime import date, timedelta

SCHEMA = """
CREATE TABLE products (
    id          TEXT PRIMARY KEY,
    name        TEXT NOT NULL,
    category    TEXT NOT NULL,
    brand       TEXT NOT NULL,
    price_inr   INTEGER NOT NULL,
    description TEXT NOT NULL,
    returnable  INTEGER NOT NULL,
    stock       INTEGER NOT NULL
);

CREATE TABLE customers (
    id    INTEGER PRIMARY KEY,
    name  TEXT NOT NULL,
    phone TEXT NOT NULL,
    city  TEXT NOT NULL
);

CREATE TABLE orders (
    id                INTEGER PRIMARY KEY,
    customer_id       INTEGER NOT NULL REFERENCES customers(id),
    status            TEXT NOT NULL,
    order_date        TEXT NOT NULL,
    shipped_date      TEXT,
    expected_delivery TEXT,
    delivered_date    TEXT,
    courier           TEXT,
    tracking_no       TEXT,
    total_inr         INTEGER NOT NULL
);

CREATE TABLE order_items (
    order_id   INTEGER NOT NULL REFERENCES orders(id),
    product_id TEXT NOT NULL REFERENCES products(id),
    qty        INTEGER NOT NULL,
    price_inr  INTEGER NOT NULL,
    PRIMARY KEY (order_id, product_id)
);

CREATE TABLE returns (
    id         TEXT PRIMARY KEY,
    order_id   INTEGER NOT NULL REFERENCES orders(id),
    product_id TEXT NOT NULL REFERENCES products(id),
    qty        INTEGER NOT NULL,
    reason     TEXT NOT NULL,
    status     TEXT NOT NULL,
    created_at TEXT NOT NULL
);
"""

# category -> (returnable, [(name, brand, base_price, description)])
CATALOG: dict[str, tuple[bool, list[tuple[str, str, int, str]]]] = {
    "footwear": (True, [
        ("Running Shoes Air Lite", "Stride", 2499, "Lightweight running shoes with cushioned sole, breathable mesh upper."),
        ("Running Shoes Pro Grip", "Stride", 3299, "Running shoes with extra grip for road and trail, cushioned heel."),
        ("Walking Shoes Comfort", "Paavo", 1799, "Everyday walking shoes with memory foam insole."),
        ("Canvas Sneakers Classic", "Urbano", 1299, "Casual canvas sneakers, white, rubber sole."),
        ("Leather Formal Shoes", "Regal Step", 2999, "Genuine leather formal shoes for office wear, black."),
        ("Kolhapuri Chappal", "Desi Craft", 899, "Handmade leather Kolhapuri chappal."),
        ("Sports Sandals", "Stride", 1099, "Adjustable sports sandals for monsoon and travel, quick dry."),
        ("Kids School Shoes", "Paavo", 799, "Black school shoes for kids with velcro strap."),
    ]),
    "clothing": (True, [
        ("Cotton Kurta Men", "Khadi Lane", 999, "Pure cotton kurta for men, regular fit, breathable for summer."),
        ("Cotton Kurti Women", "Khadi Lane", 899, "Printed cotton kurti for women, straight cut."),
        ("Running T-Shirt Dry Fit", "Stride", 599, "Quick-dry running t-shirt, moisture wicking."),
        ("Denim Jeans Slim Fit", "Urbano", 1499, "Slim fit stretch denim jeans, mid blue."),
        ("Track Pants", "Stride", 799, "Sports track pants with zip pockets."),
        ("Silk Saree Banarasi", "Varanasi Weaves", 4999, "Banarasi silk saree with zari border."),
        ("Winter Jacket Puffer", "Himalaya Wear", 2799, "Warm puffer jacket, water resistant."),
        ("Cotton Socks Pack of 3", "Paavo", 299, "Cotton ankle socks, pack of three."),
    ]),
    "electronics": (True, [
        ("Wireless Earbuds Bass", "Sonix", 1999, "Bluetooth earbuds with 30 hour battery and deep bass."),
        ("Smart Watch Fit", "Sonix", 3499, "Fitness smart watch with heart rate, steps and sleep tracking."),
        ("Power Bank 20000mAh", "Volt", 1499, "20000mAh power bank with fast charging."),
        ("USB-C Charger 33W", "Volt", 799, "33W fast charger with USB-C cable."),
        ("Bluetooth Speaker Mini", "Sonix", 1299, "Portable waterproof Bluetooth speaker."),
        ("Neckband Earphones", "Sonix", 999, "Wireless neckband earphones with magnetic buds."),
    ]),
    "home_kitchen": (True, [
        ("Steel Water Bottle 1L", "Ghar Plus", 499, "Insulated steel water bottle, keeps cold 24 hours."),
        ("Non-Stick Tawa", "Ghar Plus", 699, "Non-stick dosa tawa, 28 cm, induction friendly."),
        ("Pressure Cooker 5L", "Rasoi King", 1899, "Aluminium pressure cooker, 5 litre."),
        ("Mixer Grinder 750W", "Rasoi King", 3299, "750W mixer grinder with 3 jars."),
        ("Cotton Bedsheet Double", "Ghar Plus", 1199, "Cotton double bedsheet with two pillow covers."),
        ("Lunch Box Steel 3 Tier", "Ghar Plus", 599, "Three tier stainless steel lunch box."),
    ]),
    "grocery": (False, [
        ("Basmati Rice 5kg", "Annapurna", 649, "Long grain basmati rice, 5 kg bag."),
        ("Cold Pressed Groundnut Oil 1L", "Annapurna", 289, "Cold pressed groundnut oil, 1 litre."),
        ("Assam Tea 500g", "Chai Bagan", 279, "Strong Assam CTC tea, 500 g."),
        ("Organic Jaggery 1kg", "Annapurna", 149, "Organic jaggery powder, 1 kg."),
        ("Mixed Dry Fruits 500g", "Meva", 699, "Almonds, cashews and raisins mix, 500 g."),
    ]),
    "beauty": (False, [
        ("Aloe Vera Gel", "Herbal Roots", 199, "Pure aloe vera gel for skin and hair."),
        ("Sunscreen SPF 50", "Herbal Roots", 399, "Sunscreen SPF 50 PA+++, non-greasy."),
        ("Herbal Shampoo 400ml", "Herbal Roots", 349, "Herbal shampoo with amla and reetha."),
    ]),
}

FIRST_NAMES = [
    "Aarav", "Diya", "Rohan", "Ananya", "Vihaan", "Isha", "Kabir", "Meera", "Arjun", "Priya",
    "Neha", "Rahul", "Sneha", "Karan", "Pooja", "Aditya", "Riya", "Siddharth", "Kavya", "Manish",
]
LAST_NAMES = ["Sharma", "Patel", "Iyer", "Reddy", "Singh", "Mehta", "Das", "Nair", "Joshi", "Khan"]
CITIES = ["Ahmedabad", "Mumbai", "Pune", "Bengaluru", "Delhi", "Jaipur", "Surat", "Chennai", "Kolkata", "Indore"]
COURIERS = ["BlueRoute", "SpeedPost Demo", "QuickShip"]

# Fixed demo orders so the README and the demo GIF always work.
DEMO_ORDERS = {
    # order_id: (status, days_ago_ordered, days_ago_delivered_or_None)
    1042: ("shipped", 3, None),
    1043: ("delivered", 6, 2),     # inside the 7-day return window
    1044: ("delivered", 20, 15),   # outside the return window
}
DEMO_CUSTOMER_PHONE = "9876501042"  # demo customer for orders 1042-1044 (last 4 digits: 1042)


def create_schema(conn: sqlite3.Connection) -> None:
    conn.executescript(SCHEMA)


def seed(conn: sqlite3.Connection, today: date, rng_seed: int = 42) -> None:
    """Fill an empty database with the demo store."""
    rng = random.Random(rng_seed)
    create_schema(conn)

    products: list[tuple] = []
    n = 1
    for category, (returnable, items) in CATALOG.items():
        for name, brand, price, desc in items:
            stock = rng.choice([0, 0, 3, 8, 15, 25, 40, 60])
            products.append((f"P{n:03d}", name, category, brand, price, desc, int(returnable), stock))
            n += 1
    # Make sure the headline demo products are in stock.
    products[0] = products[0][:7] + (25,)
    conn.executemany("INSERT INTO products VALUES (?,?,?,?,?,?,?,?)", products)

    customers = [(1, "Aarav Sharma", DEMO_CUSTOMER_PHONE, "Ahmedabad")]
    for cid in range(2, 41):
        name = f"{rng.choice(FIRST_NAMES)} {rng.choice(LAST_NAMES)}"
        phone = "98" + "".join(str(rng.randint(0, 9)) for _ in range(8))
        customers.append((cid, name, phone, rng.choice(CITIES)))
    conn.executemany("INSERT INTO customers VALUES (?,?,?,?)", customers)

    for order_id in range(1001, 1151):
        if order_id in DEMO_ORDERS:
            status, ordered_ago, delivered_ago = DEMO_ORDERS[order_id]
            customer_id = 1
            items = [products[0]] if order_id == 1042 else [products[8 if order_id == 1043 else 3]]
        else:
            customer_id = rng.randint(2, 40)
            ordered_ago = rng.randint(0, 60)
            items = rng.sample(products, rng.randint(1, 3))
            if ordered_ago <= 1:
                status = "placed"
            elif ordered_ago <= 5:
                status = rng.choice(["shipped", "shipped", "out_for_delivery", "cancelled"])
            else:
                status = rng.choice(["delivered"] * 8 + ["cancelled"])
            delivered_ago = rng.randint(max(0, ordered_ago - 7), ordered_ago - 2) if status == "delivered" else None

        order_date = today - timedelta(days=ordered_ago)
        shipped = order_date + timedelta(days=1) if status in ("shipped", "out_for_delivery", "delivered") else None
        expected = order_date + timedelta(days=5) if status != "cancelled" else None
        delivered = today - timedelta(days=delivered_ago) if delivered_ago is not None else None
        courier = rng.choice(COURIERS) if shipped else None
        tracking = f"TRK{order_id}{rng.randint(1000, 9999)}" if shipped else None

        lines = [(order_id, p[0], 1 if p[4] > 1000 else rng.randint(1, 2), p[4]) for p in items]
        total = sum(qty * price for _, _, qty, price in lines)
        conn.execute(
            "INSERT INTO orders VALUES (?,?,?,?,?,?,?,?,?,?)",
            (order_id, customer_id, status, order_date.isoformat(),
             shipped.isoformat() if shipped else None,
             expected.isoformat() if expected else None,
             delivered.isoformat() if delivered else None,
             courier, tracking, total),
        )
        conn.executemany("INSERT INTO order_items VALUES (?,?,?,?)", lines)

    conn.commit()
