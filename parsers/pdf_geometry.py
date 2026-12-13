def bounds(obj):
    return tuple(obj[key] for key in ("x0", "top", "x1", "bottom"))


def union(boxes):
    left, top, right, bottom = zip(*boxes)
    return min(left), min(top), max(right), max(bottom)
