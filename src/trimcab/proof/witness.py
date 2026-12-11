from collections import defaultdict
from fractions import Fraction
from itertools import combinations

from trimcab.values import ratio


def pair_summary(evidence):
    totals = defaultdict(lambda: [0, 0, 0])
    for row in evidence:
        record = totals[(row["left"], row["right"])]
        record[0] += row["weight"]
        record[1] += row["weight"] * row["shift"]
        record[2] += 1
    return dict(totals)


def triangles(config, totals):
    """Signed mean closure of each fully observed triangle.

    A cycle with all three edges measured reports its tension even when no
    single table can absorb it; a closed loop is never assumed to be zero.
    """
    cycles = []
    for a, b, c in combinations(config["channels"], 3):
        if any(edge not in totals for edge in ((a, b), (b, c), (a, c))):
            continue
        contributions = [Fraction(totals[edge][1], totals[edge][0]) for edge in ((a, b), (b, c), (a, c))]
        closure = contributions[0] + contributions[1] - contributions[2]
        cycles.append({"loop": [a, b, c, a], "closure": ratio(closure)})
    return cycles


def lever(config, values, levels):
    rail = config["rail"]
    return {name: {"positive": ratio(rail - values[name] - level),
                   "negative": ratio(rail + values[name] + level)}
            for name, level in levels.items()}


def loop_witness(config, edges, channels):
    path = config["channels"]
    rank = {name: i for i, name in enumerate(path)}
    segments = []
    missing = []
    net = Fraction()
    for left, right in zip(channels, channels[1:] + channels[:1]):
        forward = rank[left] < rank[right]
        canonical = (left, right) if forward else (right, left)
        if canonical not in edges:
            missing.append([left, right])
            continue
        weight, product, count = edges[canonical]
        signed_mean = Fraction(product if forward else -product, weight)
        segments.append({"from": left, "to": right, "weight": weight, "observations": count,
                         "delta": ratio(signed_mean)})
        net += signed_mean
    return {"segments": segments, "missing": missing, "closure": None if missing else ratio(net)}


def stress(config, values, contexts):
    """Project the required clipping before touching the running amplifier."""
    worst = Fraction()
    counts = {name: 0 for name in config["channels"]}
    voltage = config["rail"]
    for levels in contexts:
        for channel, input_value in levels.items():
            demand = abs(values[channel] + input_value)
            overflow = max(demand - voltage, Fraction())
            if overflow:
                counts[channel] += 1
                worst = max(worst, overflow)
    return {"contexts": len(contexts), "clip_by_channel": counts, "maximum_overrun": ratio(worst)}
