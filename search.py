from models import Product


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
    if shape == "OTHER":
        query = query.filter(Product.shape.notin_(MAIN_SHAPES))
    elif shape in MAIN_SHAPES:
        query = query.filter(Product.shape == shape)
    return query

