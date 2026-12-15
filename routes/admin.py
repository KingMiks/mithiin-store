import os
import requests

from dotenv import load_dotenv
from flask import (
    Blueprint,
    abort,
    flash,
    redirect,
    render_template,
    request,
    session,
    url_for,
)

from extensions import limiter
from helpers import admin_required, to_cents, set_status
from models import Order, Product, db
from search import build_admin_query, STATUSES
from gemstore import fetch_feed, run_sync

load_dotenv()  # reads .env locally; on a real host, env vars come from that host's dashboard instead

admin = Blueprint("admin", __name__)
ADMIN_PASSWORD = os.getenv("ADMIN_PASSWORD", "")

@admin.route("/admin/login", methods = ["GET", "POST"])
@limiter.limit("5 per minute", methods=["POST"])
def login():
    if request.method == "POST" and ADMIN_PASSWORD and request.form.get("password") == ADMIN_PASSWORD:
        session["is_admin"] = True
        return redirect(url_for("admin.admin_dashboard"))
    elif request.method == "POST" and ADMIN_PASSWORD and request.form.get("password") != ADMIN_PASSWORD:
        flash("Incorrect password.")
        return redirect(url_for("admin.login"))
    else:
        return render_template("admin/login.html")

@admin.route("/admin")
@admin_required
def admin_dashboard():
    query = build_admin_query(request.args)
    page = request.args.get("page", 1, type=int)
    results = query.paginate(page=page, per_page=50, error_out=False)
    return render_template("admin/dashboard.html", results=results, statuses=STATUSES, args=request.args.to_dict())

@admin.route("/admin/add", methods = ["GET", "POST"])
@admin_required
def admin_add():
    if request.method == "POST":
        new_product = Product(name=request.form.get("name"), shape=request.form.get("shape"), carat= float(request.form.get("carat")),
                          price= to_cents(request.form.get("price")), stock= int(request.form.get("stock")), image=request.form.get("image"), status = request.form.get("status"))
        db.session.add(new_product)
        db.session.commit()
        return redirect(url_for("admin.admin_dashboard"))
    return render_template("admin/form.html", statuses=STATUSES)

@admin.route("/admin/edit/<int:product_id>", methods = ["GET", "POST"])
@admin_required
def admin_edit(product_id):
    product = db.session.get(Product, product_id)
    if product is None:
            abort(404)
    if request.method == "POST":
        status = request.form.get("status")
        if status not in STATUSES:
            flash("Status invalid, nothing was saved.")
            return redirect(url_for("admin.admin_dashboard"))
        product.name = request.form.get("name")
        product.stock = int(request.form.get("stock"))
        product.status = status
        if not product.is_synced:
            product.carat = float(request.form.get("carat"))
            product.price = to_cents(request.form.get("price"))
            product.image = request.form.get("image")
            product.shape = request.form.get("shape")
        db.session.commit()
        return redirect(url_for("admin.admin_dashboard"))
    return render_template("admin/form.html", product=product, statuses=STATUSES)

@admin.route("/admin/logout", methods = ["GET"])
@admin_required
def admin_logout():
        session.clear()
        return redirect(url_for("admin.login"))

@admin.route("/admin/delete/<int:product_id>", methods = ["POST"])
@admin_required
def admin_delete(product_id):
    product = db.session.get(Product, product_id)
    if product is None:
        abort(404)
    if Order.query.filter_by(product_id=product_id).first() is not None:
        flash("Orders of this item exist. Cannot delete this item")
    elif product.is_synced:
        flash("Synced stones can't be deleted (the next sync would re-add them). Set the status to hidden instead.")
    else:
        db.session.delete(product)
        db.session.commit()
    return redirect(url_for("admin.admin_dashboard"))

@admin.route("/admin/orders", methods=["GET"])
@admin_required
def admin_orders():
    orders = Order.query.order_by(Order.time.desc()).all()
    return render_template("admin/orders.html", orders=orders)

@admin.route("/admin/bulk-status", methods=["POST"])
@admin_required
def admin_bulk_status():
    ids = request.form.getlist("product_ids", type=int)
    status = request.form.get("status")
    count = set_status(ids, status)
    flash(f"Set {count} stones to {status}.")
    return redirect(url_for("admin.admin_dashboard"))

@admin.route("/admin/sync", methods=["POST"])
@admin_required
def admin_sync():
    try:
        feed = fetch_feed()
    except requests.RequestException as e:
        flash(f"Fetch failed: {type(e).__name__}")
        return redirect(url_for("admin.admin_dashboard"))
    result = run_sync(feed)
    if "error" in result:
        flash("Sync skipped: the gemstore sent a bad response. Nothing changed.")
        return redirect(url_for("admin.admin_dashboard"))
    else:
        flash(f"Upserted: {result["upserted"]}, skipped:{result["skipped"]}, hidden:{result["hidden"]}")
        if result["hide_skipped"]:
            flash("Warning: the feed looked incomplete, so no stones were hidden.")
        return redirect(url_for("admin.admin_dashboard"))