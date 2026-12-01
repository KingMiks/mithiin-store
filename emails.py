from flask import current_app
from helpers import format_price
from models import Order

def send_email(to, subject, body):
    """Log the email instead of sending it, for now. Connect a real email service here before launch."""
    current_app.logger.info(f"EMAIL to={to} | subject={subject}\n{body}")

def receipt_body(order):
    price = format_price(order.price_paid)
    name = order.product.name
    return f"""Thank you for your order!

{name}
Paid: {price}
Order number: {order.id}

We'll email you again when your stone ships."""