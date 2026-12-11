from trimcab.rig.contracts import MAX_SHIFT
from trimcab.values import Fault, fields, integer, name

MAX_ROWS = 12000
MAX_BATCH = 1024
MAX_BATCHES = 2048
MAX_WEIGHT = 10000


def row(value, channels):
    fields(value, ("id", "left", "right", "shift", "weight"))
    label = name(value["id"], "observation id")
    weight = integer(value["weight"], "weight", 0, MAX_WEIGHT)
    if weight == 0:
        return {"id": label, "left": None, "right": None, "shift": None, "weight": 0}
    left = name(value["left"], "left channel")
    right = name(value["right"], "right channel")
    if left == right or left not in channels or right not in channels:
        raise Fault("observation does not connect two cabinet channels")
    shift = integer(value["shift"], "difference", -MAX_SHIFT, MAX_SHIFT)
    return {"id": label, "left": left, "right": right, "shift": shift, "weight": weight}


def order(item, slots):
    left, right, shift = item["left"], item["right"], item["shift"]
    if slots[left] > slots[right]:
        return right, left, -shift
    return left, right, shift
