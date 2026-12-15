from datetime import datetime

from helpers import format_price, to_cents, cents_to_dollars, build_order, grade_label, set_status, make_reset_token, verify_reset_token
from models import db, Order, Product, User
from gemstore import stone_from_api, stone_name, upsert_stone, hide_missing, run_sync, apply_markup
from decimal import Decimal
from types import SimpleNamespace
from orders import fulfill_checkout
from search import grade_range, CLARITY_ORDER, COLOR_ORDER, build_search_query, build_admin_query
from emails import receipt_body
from werkzeug.security import check_password_hash, generate_password_hash

SAMPLE_STONE = {'Stone_NO': 'P86I-22', 
           'Shape': 'PEAR', 
           'Weight': "5.140", 
           'SaleAmt': 8224.0, 
           'Cut': '', 
           'Color': 'D', 
           'Clarity': 'FLAWLESS', 
           'Polish': 'EX', 
           'Symm': 'EX', 
           'Lab': 'IGI', 
           'Lab_Report_No': '804664633', 
           'Stone_Img_url': 'https://diamondurl.com/Imaged/P86I-22/still.jpg', 
           'Certificate_file_url': 'https://diamondurl.com/certificate/804664633.pdf', 
           'Video_url': 'https://diamondurl.com/Vision360.html?d=P86I-22',
           'Diamond_Type': "LABGROWN",
           'StockStatus': "AVAILABLE",
    }

### HELPER FUNCTIONS ###
def make_stone(**overrides):
    fields = {"name": "test stone", "shape": "ROUND", "carat": 1.0, "price": 100000,
              "stock": 1, "image": "", "status": "active"}
    fields.update(overrides)        # replace the defaults with whatever the test passes
    stone = Product(**fields)
    db.session.add(stone)
    return stone
def search_names(args):
    return {p.name for p in build_search_query(args).all()}
def search_order(args):
    return [p.name for p in build_search_query(args).all()]
### TEST FUNCTIONS START HERE ###

def test_homepage_loads(client):
    response = client.get("/")
    assert response.status_code == 200

def test_missing_page_gives_404(client):
    response = client.get("/nothing-here")
    assert response.status_code == 404
    assert b"Homepage" in response.data

def test_register_rejects_short_password(client):
    response = client.post("/register", data={"email": "new@example.com", "password": "short"}, follow_redirects=True)
    assert b"at least 8 characters" in response.data
    assert User.query.filter_by(email="new@example.com").first() is None

def test_register_creates_user(client):
    response = client.post("/register", data={"email": "new@example.com", "password":"longenough123", "confirm": "longenough123"}, follow_redirects=True)
    assert response.status_code == 200
    assert User.query.filter_by(email="new@example.com").first() is not None
    user = User.query.filter_by(email="new@example.com").first()
    assert user.password_hash != "longenough123"

def test_register_rejects_duplicates_email(client):
    response = client.post("/register", data={"email": "new@example.com", "password":"longenough123", "confirm": "longenough123"}, follow_redirects=True)
    response = client.post("/register", data={"email": "new@example.com", "password":"longenough123", "confirm": "longenough123"}, follow_redirects=True)
    assert b"Email already registered" in response.data
    assert User.query.filter_by(email ="new@example.com").count()==1

def test_register_is_rate_limited(client):
    for _ in range(5):
        response = client.post("/register", data={"email": "new@example.com", "password":"short"}, follow_redirects=True)
    response = client.post("/register", data={"email": "new@example.com", "password":"short"}, follow_redirects=True)    
    assert response.status_code == 429
    assert b"Too many attempts" in response.data

def test_account_redirects_when_logged_out(client):
    response = client.get("/account")
    assert response.status_code == 302
    assert "/user/login" in response.location

def test_login_rejects_wrong_password(client):
    client.post("/register", data={"email": "new@example.com", "password":"longenough123"}, follow_redirects=True)
    response = client.post("/user/login", data={"email": "new@example.com", "password":"short"}, follow_redirects=True)
    assert b"Invalid email or password" in response.data
    assert b"Logout" not in response.data

def test_admin_pages_redirect_when_logged_out(client):
    response = client.get("/admin")
    assert response.status_code == 302
    assert "/admin/login" in response.location
    response = client.get("/admin/orders")
    assert response.status_code == 302
    assert "/admin/login" in response.location

def test_edit_missing_product_gives_404(client):
    with client.session_transaction() as sess:
        sess["is_admin"] = True
    response = client.get("/admin")
    assert response.status_code == 200
    response = client.get("/admin/edit/<int:product_id>")
    assert response.status_code == 404

def test_deleting_product_with_orders_is_refused(client):
    product = Product(name="diamond", shape="princess", carat=24, price=10050, stock=10, image="", status="active")
    db.session.add(product)
    db.session.commit()
    order = Order(product_id = product.id, quantity=1, price_paid=100, time=datetime.now(), stripe_session_id ="2xd21")
    db.session.add(order)
    db.session.commit()
    with client.session_transaction() as sess:
        sess["is_admin"] = True
    response = client.post(f"/admin/delete/{product.id}", follow_redirects=True)
    assert db.session.get(Product, product.id) is not None
    assert b"Orders of this item exist. Cannot delete this item" in response.data

def test_active_product_page_loads(client):
    product = Product(name="zzqtestgem", shape="princess", carat=24, price=1050, stock=10, image="", status="active")
    db.session.add(product)
    db.session.commit()
    response = client.get(f"/product/{product.id}")
    assert response.status_code == 200
    assert b"zzqtestgem" in response.data

def test_coming_soon_product_cannot_be_bought(client):
    product = Product(name="zzqtestgem", shape="princess", carat=24, price=10050, stock=10, image="", status="coming_soon")
    db.session.add(product)
    db.session.commit()
    response = client.get(f"/checkout/{product.id}")
    assert response.status_code == 404

def test_stock_not_shown_to_shoppers(client):
    product = Product(name="awefacweftestgem", shape="princess", carat=24, price=10050, stock=7342, image="", status="active")
    db.session.add(product)
    db.session.commit()
    response = client.get(f"/product/{product.id}")
    assert response.status_code == 200
    assert b"7342" not in response.data

def test_to_cents_conversion():
    case1 = to_cents("150.49")
    case2 = to_cents("4.35")
    case3 = to_cents(79.05)
    case4 = to_cents(2072.54)
    assert case1 == 15049
    assert case2 == 435
    assert case3 == 7905
    assert case4 == 207254

def test_formatting_price():
    case1 = format_price(123450)
    case2 = format_price(105)
    assert case1 == "$1,234.50"
    assert case2 == "$1.05"

def test_cents_to_dollars():
    case1 = cents_to_dollars(100000)
    case2 = cents_to_dollars(105)
    assert case1 == "1000.00"
    assert case2 == "1.05"

def test_stone_from_api():
    stone  = stone_from_api(SAMPLE_STONE)
    assert stone["stone_no"] == "P86I-22"
    assert stone["carat"] == 5.14
    assert stone["price"] == 1644800
    assert stone["supplier_price"] == 822400

def test_stone_name():
    pear = stone_name(5.14, "PEAR")
    stone = stone_name(1.0, "ROUND")
    assert pear == "5.14 ct Pear Lab-Grown Diamond"
    assert stone == "1.00 ct Round Lab-Grown Diamond"

def test_upsert_stone(client):
    values = stone_from_api(SAMPLE_STONE)
    upsert_stone(values)
    db.session.commit()
    stone = Product.query.filter_by(stone_no=values["stone_no"]).first()
    assert stone.name == "5.14 ct Pear Lab-Grown Diamond"
    assert stone.stock == 1
    assert stone.status == "pending"

    stone.stock = 0
    stone.status = "hidden"
    db.session.commit()
    values["price"] = 90000
    upsert_stone(values)
    db.session.commit()
    assert stone.price == 90000
    assert stone.stock == 0
    assert stone.status == "hidden"
    assert Product.query.filter_by(stone_no=values["stone_no"]).count() == 1

def test_hide_missing(client):
    in_feed = Product(name="in feed", shape="round", carat=1.0, price=10050,
                      stock=1, image="", status="active", stone_no="A1")
    gone = Product(name="gone", shape="round", carat=1.0, price=10050,
                   stock=1, image="", status="active", stone_no="B2")
    manual = Product(name="manual", shape="princess", carat=1.0, price=10050,
                     stock=1, image="", status="active")
    db.session.add_all([in_feed, gone, manual])
    db.session.commit()

    hidden = hide_missing({"A1"})
    db.session.commit()

    assert hidden == 1
    assert in_feed.status == "active"
    assert gone.status == "hidden"
    assert manual.status == "active"

def test_run_sync_adds_and_hides(client):
    old_stone = Product(name="in feed", shape="round", carat=1.0, price=10050,
                          stock=1, image="", status="active", stone_no="OLD1")
    db.session.add(old_stone)
    db.session.commit()
    feed = {"ApiStatus": "Success", "StoneList": [SAMPLE_STONE]}
    result = run_sync(feed)
    new_stone = Product.query.filter_by(stone_no="P86I-22").first()

    assert result["upserted"] == 1
    assert new_stone.status == "pending"
    assert old_stone.status == "hidden"
    assert result["hidden"] == 1

def test_run_sync_skips_natural_and_unavailabe(client):
    natural = dict(SAMPLE_STONE, Stone_NO="NAT1", Diamond_Type="Natural")
    on_hold = dict(SAMPLE_STONE, Stone_NO="HOLD1", StockStatus="HOLD")
    feed = {"ApiStatus": "Success", "StoneList": [SAMPLE_STONE, on_hold, natural]}

    result = run_sync(feed)

    assert result["upserted"] == 1
    assert result["skipped"] == 2
    assert Product.query.filter_by(stone_no="NAT1").first() is None
    assert Product.query.filter_by(stone_no="HOLD1").first() is None

def test_run_sync_bad_response_changes_nothing(client):
    old_stone = Product(name="in feed", shape="round", carat=1.0, price=10050,
                              stock=1, image="", status="active", stone_no="OLD1")
    db.session.add(old_stone)
    db.session.commit()
    feed = {"ApiStatus": "Error", "StoneList": [SAMPLE_STONE]}
    result = run_sync(feed)

    assert "error" in result
    assert old_stone.status == "active"
    assert Product.query.filter_by(stone_no="P86I-22").first() is None

def test_run_sync_small_feed_hides_nothing(client):
    for i in range(10):
        db.session.add(Product(name=f"stone {i}", shape="round", carat=1.0, price=10050,
        stock=1, image="", status="active", stone_no=f"S{i}"))
    db.session.commit()
    feed = {"ApiStatus": "Success", "StoneList": [SAMPLE_STONE]}

    result = run_sync(feed)

    assert result["hide_skipped"] is True
    assert result["hidden"] == 0
    first = Product.query.filter_by(stone_no="S0").first()
    assert first.status == "active"

def test_pending_stone_not_visible(client):
    pending_stone = Product(name="in feed", shape="round", carat=1.0, price=10050,
                                  stock=1, image="", status="pending", stone_no="OLD1")
    db.session.add(pending_stone)
    db.session.commit()
    response = client.get(f"/product/{pending_stone.id}")
    assert response.status_code == 404

    response = client.get(f"/checkout/{pending_stone.id}")
    assert response.status_code == 404

def test_apply_markup():
    case1 = apply_markup(19712)
    case2 = apply_markup(999, Decimal("1.8"))
    case3 = apply_markup(1001, Decimal("1.5"))

    assert case1 == 39424
    assert case2 == 1798
    assert case3 == 1502

def test_build_order(client):
    stone = Product(name="in feed", shape="round", carat=1.0, price=20000,
                                      stock=1, image="", status="pending", stone_no="NEW1", supplier_price=10000)
    db.session.add(stone)
    db.session.commit()
    order = build_order(stone, "cs_test_1", None)

    assert order.price_paid == 20000
    assert order.supplier_price == 10000
    assert order.quantity == 1
    assert order.stripe_session_id == "cs_test_1"
    assert order.payment_status == "paid"
    assert order.fulfillment_status == "unfulfilled"

    stone.supplier_price = 99999

    assert order.supplier_price == 10000

def test_webhook_rejects_bad_signature(client):
    response = client.post("/stripe/webhook", data=b"{}", headers={"Stripe-Signature":"fake"})
    assert response.status_code == 400

def test_fulfill_checkout_twice_creates_one_order(client):
    stone = Product(name="in feed", shape="round", carat=1.0, price=20000,
                                          stock=1, image="", status="pending", stone_no="NEW1", supplier_price=10000)
    db.session.add(stone)
    db.session.commit()
    fake = SimpleNamespace(id="cs_test_1", payment_status="paid", metadata={"product_id": str(stone.id), "user_id": ""})
    first = fulfill_checkout(fake)
    second = fulfill_checkout(fake)

    assert first.id == second.id
    assert stone.stock == 0
    assert Order.query.filter_by(stripe_session_id="cs_test_1").count() == 1

def test_fulfill_checkout_unpaid_creates_nothing(client):
    stone = Product(name="in feed", shape="round", carat=1.0, price=20000,
                                              stock=1, image="", status="pending", stone_no="NEW1", supplier_price=10000)
    db.session.add(stone)
    db.session.commit()
    fake = SimpleNamespace(id="cs_test_1", payment_status="unpaid", metadata={"product_id": str(stone.id), "user_id": ""})
    unpaid = fulfill_checkout(fake)

    assert stone.stock == 1
    assert unpaid is None
    assert Order.query.filter_by(stripe_session_id="cs_test_1").count() == 0

def test_fulfill_checkout_sold_out_creates_nothing(client):
    stone = Product(name="in feed", shape="round", carat=1.0, price=20000,
                                                  stock=0, image="", status="pending", stone_no="NEW1", supplier_price=10000)
    db.session.add(stone)
    db.session.commit()
    fake = SimpleNamespace(id="cs_test_1", payment_status="paid", metadata={"product_id": str(stone.id), "user_id": ""})
    result = fulfill_checkout(fake)
    assert result is None
    assert Order.query.filter_by(stripe_session_id="cs_test_1").count() == 0
    assert stone.stock == 0
def test_fulfill_checkout_without_metadata_creates_nothing(client):
    fake = SimpleNamespace(id="cs_test_nometa", payment_status="paid", metadata={})
    result = fulfill_checkout(fake)

    assert result is None
    assert Order.query.filter_by(stripe_session_id="cs_test_nometa").count() == 0

def test_grade_range():
    case1 = grade_range(CLARITY_ORDER, "IF", "VVS2")
    case2 = grade_range(COLOR_ORDER, "D", "D")
    case3 = grade_range(COLOR_ORDER, "D", "K")

    assert case1  == ["IF", "VVS1", "VVS2"]
    assert case2 == ["D"]
    assert case3 == COLOR_ORDER

def test_grade_range_missing_or_junk():
    case1 = grade_range(COLOR_ORDER)
    case2 = grade_range(CLARITY_ORDER, worst="VVS2")
    case3 = grade_range(CLARITY_ORDER, best="banana", worst="IF")

    assert case1 == COLOR_ORDER
    assert case2 == ["FLAWLESS", "IF", "VVS1", "VVS2"]
    assert case3 == ["FLAWLESS", "IF"]

def test_search_by_shape(client):
    make_stone(name="round")
    make_stone(name="oval",shape="OVAL")
    make_stone(name="hidden round", status="pending")
    make_stone(name="hex", shape="HEXAGON")
    db.session.commit()
    names = {p.name for p in build_search_query({"shape": "ROUND"}).all()}
    assert names == {"round"}
    names = {p.name for p in build_search_query({"shape": "OTHER"}).all()}
    assert names == {"hex"}
    names = {p.name for p in build_search_query({}).all()}
    assert names == {"round", "oval", "hex"}

def test_search_by_carat_and_price(client):
    make_stone(name="small", carat=0.5, price=50000)
    make_stone(name="medium", carat=1.5, price=150000)
    make_stone(name="large", carat=3.0, price=400000)
    db.session.commit()
    assert search_names({"min_carat": "1"}) == {"medium", "large"}
    assert search_names({"max_carat": "2"}) == {"small", "medium"}
    assert search_names({"min_price": "1000", "max_price": "2000"}) == {"medium"}
    assert search_names({"min_carat": "banana"}) == {"small", "medium", "large"}

def test_search_by_grades_and_lab(client):
    make_stone(name="flawless D", clarity="FLAWLESS", color="D", lab="IGI")
    make_stone(name="vvs1 E", clarity="VVS1", color="E", lab="GIA")
    make_stone(name="vs2 G", clarity="VS2", color="G", lab="IGI")
    db.session.commit()
    assert search_names({"clarity_worst": "VVS1"}) == {"flawless D", "vvs1 E"}
    assert search_names({"color_best": "E", "color_worst": "G"}) == {"vvs1 E", "vs2 G"}
    assert search_names({"lab": "GIA"}) == {"vvs1 E"}
    assert search_names({"lab": "banana"}) == {"flawless D", "vvs1 E", "vs2 G"}

def test_search_sorting(client):
    make_stone(name="medium", carat=1.5, price=150000)
    make_stone(name="small", carat=0.5, price=50000)
    make_stone(name="large", carat=3.0, price=400000)
    db.session.commit()
    assert search_order({"sort": "price_desc"}) == ["large", "medium", "small"]
    assert search_order({}) == ["small", "medium", "large"]
    assert search_order({"sort": "banana"}) == ["small", "medium", "large"] 

def test_search_route_shows_active_hides_pending(client):
    make_stone(name="Test-A", carat=2.50, status="active")
    make_stone(name="Test-B", carat=1.0, status="pending")
    db.session.commit()

    r = client.get("/search")
    html = r.get_data(as_text=True)

    assert r.status_code == 200
    assert "Search" in r.get_data(as_text=True)
    assert "Test-A" in html
    assert "Test-B" not in html

def test_search_bad_page_number(client):
    r = client.get("/search?page=banana")
    assert r.status_code == 200

def test_search_next_link_keeps_filters(client):
    for i in range(25):
        make_stone(name=f"oval {i}", shape="OVAL")
        db.session.commit()

    r = client.get("/search?shape=OVAL")
    html = r.get_data(as_text=True)

    assert "Page 1 of 2" in html
    assert "page=2" in html
    assert "shape=OVAL" in html

def test_grade_label():
    ex = grade_label("EX")
    x = grade_label("8X")
    pr = grade_label("PR")
    blank = grade_label(None)

    assert ex == "Excellent"
    assert x == "8X (top grade)"
    assert pr == "PR"
    assert blank == "—"

def test_detail_page_shows_labels_and_links(client):
    with_cert = make_stone(name="certified", cut="EX", certificate_url="https://example.com/cert.pdf")
    no_cert = make_stone(name="plain")
    db.session.commit()

    r = client.get(f"/product/{with_cert.id}")
    html = r.get_data(as_text=True)
    assert r.status_code == 200
    assert "Excellent" in html                 # the label for EX
    assert with_cert.certificate_url in html                 # the certificate URL
    

    r = client.get(f"/product/{no_cert.id}")
    html = r.get_data(as_text=True)
    assert r.status_code == 200
    assert "https://example.com/cert.pdf" not in html             # the link text, e.g. "View certificate"

def test_build_admin_query(client):
    make_stone(name="new one", status="pending", stone_no="A-1")
    make_stone(name="new two", status="pending", stone_no="A-2")
    make_stone(name="live", status="active", stone_no="A-3")
    make_stone(name="gone", status="hidden", stone_no="A-4")
    db.session.commit()

    assert {p.name for p in build_admin_query({"status": "pending"}).all()} == {"new one", "new two"}   
    assert {p.name for p in build_admin_query({"stone_no": "A-3"}).all()} == {"live"}   
    assert {p.name for p in build_admin_query({}).all()} == {"new one", "new two", "live", "gone"}

def test_admin_dashboard_filters_by_status(client):
    make_stone(name="new two", status="pending", stone_no="A-2")
    make_stone(name="live", status="active", stone_no="A-3")
    db.session.commit()
    with client.session_transaction() as sess:
        sess["is_admin"] = True
    r = client.get("/admin?status=pending")
    html = r.get_data(as_text=True)
    assert r.status_code == 200
    assert "new two" in html
    assert "live" not in html

def test_set_status(client):
    a = make_stone(name="new two", status="pending", stone_no="A-2")
    b = make_stone(name="new three", status="pending", stone_no="A-3")
    c = make_stone(name="new four", status="pending", stone_no="A-4")
    db.session.commit()

    changed = set_status([a.id, b.id], "active")
    unchanged = set_status([c.id], "actve")

    assert changed == 2
    assert unchanged == 0
    assert a.status == "active"
    assert b.status == "active"
    assert c.status == "pending"

def test_admin_bulk_status(client):
    a = make_stone(name="new two", status="pending", stone_no="A-2")
    b = make_stone(name="new three", status="pending", stone_no="A-3")
    c = make_stone(name="new four", status="pending", stone_no="A-4")
    db.session.commit()
    with client.session_transaction() as sess:
        sess["is_admin"] = True
    r = client.post("/admin/bulk-status", data={"product_ids": [a.id, b.id], "status": "active"})
    assert r.status_code == 302
    assert a.status == "active"
    assert b.status == "active"
    assert c.status == "pending"

def test_admin_sync_uses_feed(client, monkeypatch):
    def fake_feed():
        return {"ApiStatus": "Success", "StoneList": [SAMPLE_STONE]}

    monkeypatch.setattr("routes.admin.fetch_feed", fake_feed)

    with client.session_transaction() as sess:
        sess["is_admin"] = True

    r = client.post("/admin/sync")
    assert r.status_code == 302
    stone = Product.query.filter_by(stone_no=SAMPLE_STONE["Stone_NO"]).first()
    assert stone is not None
    assert stone.status == "pending"

def test_receipt_body(client):
    stone = make_stone(name="test diamond", price=12444)
    db.session.commit()
    order = build_order(stone, "test_1", None)
    db.session.add(order)
    db.session.commit()
    body = receipt_body(order)
    assert "test diamond" in body
    assert "124.44" in body
    assert f"Order number: {order.id}" in body

def test_fulfill_sends_one_receipt(client, monkeypatch):
    sent = []
    def send_email(to, subject,body):
        sent.append(to)
    stone = Product(name="in feed", shape="round", carat=1.0, price=20000,
                                              stock=1, image="", status="pending", stone_no="NEW1", supplier_price=10000)
    db.session.add(stone)
    db.session.commit()
    fake = SimpleNamespace(id="cs_test_1", payment_status="paid", metadata={"product_id": str(stone.id), "user_id": ""}, customer_details=SimpleNamespace(email="buyer@example.com"))
    monkeypatch.setattr("orders.send_email", send_email)
    first = fulfill_checkout(fake)
    second = fulfill_checkout(fake)
    assert sent == ["buyer@example.com"]

def test_reset_token(client):
    token = make_reset_token(7)
    verify = verify_reset_token(token)
    fake_token = token + "x"
    verify_fake = verify_reset_token(fake_token)
    verify_expired = verify_reset_token(token, max_age=-1)

    assert verify == 7
    assert verify_fake is None
    assert verify_expired is None

def test_forgot_password_sends_only_for_real_accounts(client, monkeypatch):
    sent = []
    def send_email(to, subject,body):
        sent.append(to)
    user = User(email="real@example.com", password_hash = generate_password_hash("oldpassword1"))
    db.session.add(user)
    db.session.commit()
    monkeypatch.setattr("routes.account.send_email", send_email)
    r = client.post("/forgot-password", data={"email": "real@example.com"})
    f = client.post("/forgot-password", data={"email": "nobody@example.com"})

    assert sent == ["real@example.com"]

def test_reset_password_changes_password(client):
    user = User(email="real@example.com", password_hash = generate_password_hash("oldpassword1"))
    db.session.add(user)
    db.session.commit()
    token = make_reset_token(user.id)
    r = client.post(f"/reset/{token}", data={"password": "newpassword1", "confirm": "newpassword1"})

    assert r.status_code == 302
    db.session.refresh(user)
    assert check_password_hash(user.password_hash, "newpassword1")

def test_filters_box_opens_only_when_filters_are_used(client):
    response = client.get("/search?shape=OVAL")
    assert b"<details open>" in response.data

    response= client.get("/search?page=2")
    assert b"<details open>" not in response.data
    assert response.status_code == 200

def test_register_rejects_mismatched_passwords(client):
    response = client.post("/register", data={"email": "new@example.com", "password": "test12345", "confirm": "test23456"}, follow_redirects=True)
    assert b"Passwords do not match." in response.data
    assert User.query.filter_by(email="new@example.com").first() is None

def test_admin_stone_search_ignores_case_and_spaces(client):
    make_stone(name="new three", status="active", stone_no="PC90C-29")
    db.session.commit()
    assert {p.name for p in build_admin_query({"stone_no": " pc90c-29 "})} == {"new three"}

def test_admin_cannot_delete_synced_stone(client):
    product = make_stone(name="test stone", status="active", stone_no="X-1")
    db.session.commit()
    with client.session_transaction() as sess:
        sess["is_admin"] = True
    r = client.post(f"/admin/delete/{product.id}")
    assert db.session.get(Product, product.id) is not None

def test_edit_synced_stones_keeps_gemstore_fields(client):
    product = make_stone(name="new stone", status="active", stone_no="X-1", carat=1.0, stock=1)
    db.session.commit()
    with client.session_transaction() as sess:
        sess["is_admin"] = True
    r = client.post(f"/admin/edit/{product.id}", data= {"name": "new stone", "status": "active", "stone_no": "X-1", "carat": "9.99", "stock": "5", 
                                                        "shape":"PEAR", "price": "100.00", "image": "https://example.com/x.jpg"})        
    db.session.refresh(product)
    assert product.carat == 1
    assert product.stock == 5

def test_edit_rejects_unknown_status(client):
    product = make_stone(name="new stone", status="active")
    db.session.commit()
    with client.session_transaction() as sess:
        sess["is_admin"] = True
    r = client.post(f"/admin/edit/{product.id}", data= {"name": "stone", "status": "banana", "stone_no": "X-1", "carat": "9.99", "stock": "5", 
                                                            "shape":"PEAR", "price": "100.00", "image": "https://example.com/x.jpg"})  
    db.session.refresh(product)
    assert product.status == "active"
    assert product.name == "new stone"

def test_load_edit_page_of_pending_stone_has_pending_selected(client):
    product = make_stone(name="new stone", status="pending")
    db.session.commit()
    with client.session_transaction() as sess:
        sess["is_admin"] = True
    r = client.get(f"/admin/edit/{product.id}")
    assert b'value="pending" selected' in r.data 