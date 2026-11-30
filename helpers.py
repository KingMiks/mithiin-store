from decimal import Decimal
from functools import wraps

from flask import (
    redirect,
    session,
    url_for,
)

from models import Product, db, Order, STATUSES
from datetime import datetime

GRADE_LABELS = {
    "ID": "Ideal",
    "8X": "8X (top grade)",
    "EX": "Excellent",
    "VG": "Very Good",
    "GD": "Good",
    "FR": "Fair",
    None: "—",
    "": "—",
}

def admin_required(f):
    @wraps(f)
    def wrapper(*args, **kwargs):
        if session.get("is_admin", False):
            return f(*args, **kwargs)
        else:
            return redirect(url_for("admin.login"))
    return wrapper

def user_required(f):
    @wraps(f)
    def wrapper(*args, **kwargs):
        if session.get("user_id", False):
            return f(*args, **kwargs)
        else:
            return redirect(url_for("account.user_login"))
    return wrapper

def get_inventory():
    """Return all products from the database (kept up to date by the gemstore sync)."""
    return Product.query.all()

def get_public_inventory():
    product = Product.query.filter(Product.status.in_(["active", "coming_soon"])).all()
    return product

def get_product(product_id):
    """A single product by ID from the database."""
    return db.session.get(Product, product_id)

def to_cents(amount):
    return int(Decimal(str(amount)) * 100)

def to_number(value):
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def format_price(amount):
    dollars, cents = divmod(amount, 100)
    return f"${dollars:,}.{cents:02d}"

def cents_to_dollars(amount):
    dollars, cents = divmod(amount, 100)
    return f"{dollars}.{cents:02d}"

def build_order(product, stripe_session_id, user_id):
    return Order(product_id=product.id, quantity=1, price_paid=product.price, time=datetime.now(), 
                user_id=user_id, stripe_session_id=stripe_session_id, supplier_price=product.supplier_price, payment_status="paid",
                fulfillment_status="unfulfilled")

def grade_label(code):
    return GRADE_LABELS.get(code, code)

def set_status(product_ids, status):
    if status not in STATUSES:
        return 0
    rows = Product.query.filter(Product.id.in_(product_ids)).update({"status" : status})
    db.session.commit()
    return rows