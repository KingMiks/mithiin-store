from models import Product
from helpers import to_number


CLARITY_ORDER = ["FLAWLESS", "IF", "VVS1", "VVS2", "VS1", "VS2", "SI1", "SI2"]
COLOR_ORDER = ["D", "E", "F", "G", "H", "I", "J", "K"]
MAIN_SHAPES = ["ROUND", "OVAL", "CUSHION", "RADIANT", "PRINCESS", "PEAR", "MARQUISE", "EMERALD", "HEART", "ASSCHER"]

def grade_range(order, best=None, worst=None):
    start = order.index(best) if best in order else 0
    end = order.index(worst) if worst in order else len(order)-1
    return order[start : end + 1]

def build_search_query(args):
    query = Product.query.filter(Product.status == "active")
    shape = args.get("shape")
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
    if shape == "OTHER":
        query = query.filter(Product.shape.notin_(MAIN_SHAPES))
    elif shape in MAIN_SHAPES:
        query = query.filter(Product.shape == shape)
    return query


