"""
Mithiin store - app setup.
Configures Flask, extensions and blueprints (shop, accounts, admin, Stripe webhooks),
registers the error pages, and adds the `flask sync-stones` command for the gemstore sync.
Stripe Connect payouts to the gemstore are not wired in yet.
"""

import os
import logging
from logging.handlers import RotatingFileHandler

import requests
import stripe
from dotenv import load_dotenv
from flask import Flask, render_template, session
from flask_migrate import Migrate
from flask_wtf import CSRFProtect

from extensions import limiter
from gemstore import fetch_feed, run_sync
from helpers import cents_to_dollars, format_price, grade_label
from models import db, User
from routes.account import account
from routes.admin import admin
from routes.shop import shop
from routes.webhooks import webhooks

load_dotenv()  # reads .env locally; on a real host, env vars come from that host's dashboard instead
app = Flask(__name__)
if os.getenv("LOG_TO_FILE", "true").lower() == "true":
    os.makedirs("logs", exist_ok=True)
    file_handler = RotatingFileHandler("logs/mithiin.log", maxBytes=1_000_000, backupCount=5)
    file_handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s"))
    file_handler.setLevel(logging.INFO)
    app.logger.addHandler(file_handler)
app.logger.setLevel(logging.INFO)
stripe.api_key = os.getenv("STRIPE_SECRET_KEY", "")
secret_key = os.getenv("SECRET_KEY")
if not secret_key:
    raise RuntimeError("SECRET_KEY is not set. Add it to .env (never commit the real value).")
app.config["SECRET_KEY"] = secret_key
app.config["SQLALCHEMY_DATABASE_URI"] = os.getenv("DATABASE_URL") or "sqlite:///inventory.db"
app.config["SESSION_COOKIE_HTTPONLY"] = True
app.config["SESSION_COOKIE_SAMESITE"] = "Lax"
app.config["SESSION_COOKIE_SECURE"] = os.getenv("COOKIE_SECURE", "false").lower() == "true"
app.jinja_env.filters["price"] = format_price
app.jinja_env.filters["dollars"] = cents_to_dollars
app.jinja_env.filters["grade"] = grade_label
csrf = CSRFProtect(app)
csrf.exempt(webhooks)
app.register_blueprint(account)
app.register_blueprint(admin)
app.register_blueprint(shop)
app.register_blueprint(webhooks)
db.init_app(app)
app.config["RATELIMIT_STORAGE_URI"] = os.getenv("RATELIMIT_STORAGE_URI") or "memory://"
limiter.init_app(app)
Migrate(app, db, render_as_batch=True)

@app.errorhandler(404)
def not_found(error):
    return render_template("error.html", title="Not Found", message="We couldn't find that page."), 404

@app.errorhandler(429)
def attempt_limit(error):
    return render_template("error.html", title="Too many attempts", message="You've made too many attempts. Please wait a bit and try again."), 429

@app.errorhandler(500)
def developer_error(error):
    return render_template("error.html", title="Something went wrong", message="We hit a problem on our end. Please try again in a few minutes. If you have any issues please contact us with the email below, thank you."), 500

@app.cli.command("sync-stones")
def sync_stones():
    """Pull the gemstore feed and sync stones into the database."""
    try:
        feed = fetch_feed()
    except requests.RequestException as e:
        print(f"Fetch failed: {type(e).__name__}")
        return
    result = run_sync(feed)
    print(result)

@app.context_processor
def inject_user():
    user_id = session.get("user_id")
    user = db.session.get(User, user_id) if user_id else None
    return {"current_user": user}


if __name__ == "__main__":
    app.run(debug=True)