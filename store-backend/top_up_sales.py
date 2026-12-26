"""
Keeps the demo's sales history current.

Fills any of the last 30 complete days that have little or no sales, using the
same patterns as seed_transactions.py. Safe to run more than once.

Run with:
    python top_up_sales.py
"""

import random
from datetime import datetime, timedelta

from sqlalchemy import func

import seed_transactions as st
from database import SessionLocal
from model import Product, Transaction, User

LOOKBACK_DAYS = 30
MIN_ROWS_PER_DAY = 10  # fewer than this means only visitor test orders


def top_up():
    db = SessionLocal()
    try:
        products = db.query(Product).all()
        if not products or db.query(Transaction.id).first() is None:
            print("Database not seeded yet. Run seed_products.py and seed_transactions.py first.")
            return

        weights = st.build_product_weights(products)
        cashier_ids = [row.id for row in db.query(User.id).all()]
        today = datetime.utcnow().date()
        rows = []

        for offset in range(LOOKBACK_DAYS, 0, -1):
            day = today - timedelta(days=offset)
            start = datetime.combine(day, datetime.min.time())
            count = (
                db.query(func.count(Transaction.id))
                .filter(Transaction.created_at >= start,
                        Transaction.created_at < start + timedelta(days=1))
                .scalar()
            )
            if count >= MIN_ROWS_PER_DAY:
                continue

            random.seed(day.toordinal())
            hour_weights = st.build_hour_weights(day)
            expected = st.BASE_DAILY_TRANSACTIONS * st.day_multiplier(day)
            for _ in range(st.poisson_sample(expected)):
                product = random.choices(products, weights=weights, k=1)[0]
                quantity = random.choices(st.QUANTITY_CHOICES, weights=st.QUANTITY_WEIGHTS, k=1)[0]
                rows.append({
                    "product_id": product.id,
                    "cashier_id": random.choice(cashier_ids) if cashier_ids else None,
                    "product_name": product.name,
                    "size": product.size,
                    "price_at_sale": product.price,
                    "quantity": quantity,
                    "total": round(product.price * quantity, 2),
                    "created_at": st.random_timestamp(day, hour_weights),
                })

        if rows:
            db.bulk_insert_mappings(Transaction, rows)
            db.commit()
        print(f"Top-up complete: {len(rows)} transactions added.")
    finally:
        db.close()


if __name__ == "__main__":
    top_up()
