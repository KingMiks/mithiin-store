from models import Product
from helpers import to_number


CLARITY_ORDER = ["FLAWLESS", "IF", "VVS1", "VVS2", "VS1", "VS2", "SI1", "SI2"]
COLOR_ORDER = ["D", "E", "F", "G", "H", "I", "J", "K"]
MAIN_SHAPES = ["ROUND", "OVAL", "CUSHION", "RADIANT", "PRINCESS", "PEAR", "MARQUISE", "EMERALD", "HEART", "ASSCHER"]
LABS = ["IGI", "GIA", "GCAL"]
SORTS = {
    "price_asc": Product.price.asc(),
    "price_desc": Product.price.desc(),
    "carat_asc": Product.carat.asc(),
    "carat_desc": Product.carat.desc(),
}
SORT_LABELS = {
    "price_asc": "Price: low to high",
    "price_desc": "Price: high to low",
    "carat_asc": "Carat: low to high",
    "carat_desc": "Carat: high to low"
}
STATUSES = ["active", "coming_soon", "hidden", "pending"]

def grade_range(order, best=None, worst=None):
    start = order.index(best) if best in order else 0
    end = order.index(worst) if worst in order else len(order)-1
    return order[start : end + 1]

def build_search_query(args):
    query = Product.query.filter(Product.status == "active")
    shape = args.get("shape")
    #carat
    min_carat = to_number(args.get("min_carat"))
    if min_carat is not None:
        query = query.filter(Product.carat >= min_carat)
    max_carat = to_number(args.get("max_carat"))
    if max_carat is not None:
        query = query.filter(Product.carat <= max_carat)
    min_price = to_number(args.get("min_price"))
    if min_price is not None:
        query = query.filter(Product.price >= min_price * 100)
    max_price = to_number(args.get("max_price"))
    if max_price is not None:
        query = query.filter(Product.price <= max_price * 100)
    #shape
    if shape == "OTHER":
        query = query.filter(Product.shape.notin_(MAIN_SHAPES))
    elif shape in MAIN_SHAPES:
        query = query.filter(Product.shape == shape)
    #clarity
    clarity_best = args.get("clarity_best")
    clarity_worst = args.get("clarity_worst")
    if clarity_best in CLARITY_ORDER or clarity_worst in CLARITY_ORDER:
        allowed = grade_range(CLARITY_ORDER, clarity_best, clarity_worst)
        query = query.filter(Product.clarity.in_(allowed))
    #color
    color_best = args.get("color_best")
    color_worst = args.get("color_worst")
    if color_best in COLOR_ORDER or color_worst in COLOR_ORDER:
        allowed = grade_range(COLOR_ORDER, color_best, color_worst)
        query = query.filter(Product.color.in_(allowed))
    #lab
    lab = args.get("lab")
    if lab in LABS:
        query = query.filter(Product.lab == lab)
    sort = SORTS.get(args.get("sort"), SORTS["price_asc"])
    query = query.order_by(sort, Product.id)
    return query

def build_admin_query(args):
    query = Product.query

    status = args.get("status")
    if status in STATUSES:
        query = query.filter(Product.status == status)

    stone_no = args.get("stone_no")
    if stone_no:
        query = query.filter(Product.stone_no == stone_no)

    return query.order_by(Product.id)
