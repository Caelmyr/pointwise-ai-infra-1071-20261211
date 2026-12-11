from collections import defaultdict
from fractions import Fraction

from trimcab.training.anchor import anchor_plan
from trimcab.values import Fault, fraction, ratio


def offsets(config, values):
    if not isinstance(values, dict) or set(values) != set(config["channels"]):
        raise Fault("one correction is required for every cabinet channel")
    return {name: fraction(values[name]) for name in config["channels"]}


def energy(evidence, values):
    score = defaultdict(Fraction)
    weight = defaultdict(int)
    largest = defaultdict(Fraction)
    for item in evidence:
        left, right = item["left"], item["right"]
        drift = values[right] - values[left] - item["shift"]
        edge = left, right
        score[edge] += item["weight"] * drift ** 2
        weight[edge] += item["weight"]
        largest[edge] = max(largest[edge], abs(drift))
    return {"weight": sum(weight.values()), "energy": ratio(sum(score.values(), Fraction())),
            "by_edge": [{"left": left, "right": right, "weight": weight[(left, right)],
                         "energy": ratio(cost), "largest_error": ratio(largest[(left, right)])}
                        for (left, right), cost in sorted(score.items())]}


def spatial(config, values):
    low, high = min(values.values()), max(values.values())
    limit = config["trim_limit"]
    return {"span": ratio(high - low), "peak": ratio(max(-low, high)),
            "reference": ratio(values[config["reference"]]),
            "off_rail": [channel for channel in config["channels"] if abs(values[channel]) > limit],
            "nonintegral": [channel for channel in config["channels"] if values[channel].denominator != 1]}


def placement(config, values):
    """Report whether the default activation anchor can produce a legal bank."""
    try:
        plan = anchor_plan(config, values)
    except Fault as exc:
        return {"legal": False, "policy": "refused", "reason": str(exc)}
    return {"legal": True, "policy": plan["policy"], "span": plan["span"], "shift": plan["shift"],
            "values": plan["values"], "max_quantisation_error": plan["max_quantisation_error"],
            "promise": plan["promise"], "cost": plan["cost"]}
