CLARITY_ORDER = ["FLAWLESS", "IF", "VVS1", "VVS2", "VS1", "VS2", "SI1", "SI2"]


COLOR_ORDER = ["D", "E", "F", "G", "H", "I", "J", "K"]

def grade_range(order, best=None, worst=None):
    start = order.index(best) if best in order else 0
    end = order.index(worst) if worst in order else len(order)-1
    return order[start : end + 1]