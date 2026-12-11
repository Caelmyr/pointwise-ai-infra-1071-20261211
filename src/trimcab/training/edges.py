from collections import deque
from fractions import Fraction
from itertools import combinations

from trimcab.values import ratio


def aggregate(evidence, config):
    """Collapse unique observations onto cabinet-oriented edges.

    Each evidence row is a single observation.  Repeated takes of the very
    same observation id have already been collapsed by the capture catalogue,
    so a row contributes its weight exactly once.  Several distinct
    observations of the same physical junction add their weights, weighted
    differences and weighted squared differences.  This is the sufficient
    statistic for weighted least squares: batch boundaries and delivery order
    deliberately do not appear.
    """
    positions = {channel: index for index, channel in enumerate(config["channels"])}
    totals = {}
    for item in evidence:
        left, right, shift = item["left"], item["right"], item["shift"]
        if positions[left] > positions[right]:
            left, right, shift = right, left, -shift
        weight, product, squares, count = totals.get((left, right), (0, 0, 0, 0))
        totals[(left, right)] = (weight + item["weight"],
                                 product + item["weight"] * shift,
                                 squares + item["weight"] * shift * shift,
                                 count + 1)
    return totals


def provenance(config, edge_means):
    order_by = {channel: i for i, channel in enumerate(config["channels"])}
    for left, right in sorted(edge_means, key=lambda key: (order_by[key[0]], order_by[key[1]])):
        yield {"left": left, "right": right, "mean": ratio(edge_means[(left, right)])}


def support(config, totals):
    order_by = {channel: i for i, channel in enumerate(config["channels"])}
    view = []
    for (left, right), (weight, product, _squares, count) in sorted(
            totals.items(), key=lambda item: (order_by[item[0][0]], order_by[item[0][1]])):
        view.append({"left": left, "right": right, "weight": weight,
                     "observations": count, "mean": ratio(Fraction(product, weight))})
    return view


def spanning_parents(config, totals):
    """A deterministic reporting tree.

    The numeric solution never uses this tree; it is reported only so existing
    path and branch diagnostics remain available.  Redundant loop edges still
    enter the least-squares system.
    """
    adjacency = {channel: set() for channel in config["channels"]}
    for left, right in totals:
        adjacency[left].add(right)
        adjacency[right].add(left)
    root = config["reference"]
    parents = {root: None}
    pending = deque([root])
    while pending:
        left = pending.popleft()
        for right in config["channels"]:
            if right not in parents and right in adjacency[left]:
                parents[right] = left
                pending.append(right)
    return parents


def connectivity(config, totals):
    adjacency = {channel: set() for channel in config["channels"]}
    for left, right in totals:
        adjacency[left].add(right)
        adjacency[right].add(left)
    return adjacency


def bridges(config, totals):
    """Edges whose removal would disconnect the measured graph."""
    adjacency = connectivity(config, totals)
    found = []
    for edge in sorted(totals):
        left, right = edge
        seen = {left}
        pending = deque([left])
        while pending:
            node = pending.popleft()
            for neighbor in adjacency[node]:
                if node == left and neighbor == right:
                    continue
                if node == right and neighbor == left:
                    continue
                if neighbor not in seen:
                    seen.add(neighbor)
                    pending.append(neighbor)
        if right not in seen:
            found.append({"left": left, "right": right})
    return found


def loops(config, totals):
    """Closed loops of distinct measured edges, with their signed mean closure."""
    adjacency = connectivity(config, totals)
    position = {channel: index for index, channel in enumerate(config["channels"])}
    seen = set()
    found = []
    for a, b, c in combinations(config["channels"], 3):
        if not ({b} <= adjacency[a] and {c} <= adjacency[b] and {a} <= adjacency[c]):
            continue
        key = tuple(sorted((a, b, c)))
        if key in seen:
            continue
        seen.add(key)
        edges = [(a, b), (b, c), (c, a)]
        oriented = []
        closure = Fraction()
        complete = True
        for left, right in edges:
            canonical = (left, right) if position[left] < position[right] else (right, left)
            if canonical not in totals:
                complete = False
                break
            weight, product, _squares, _count = totals[canonical]
            mean = Fraction(product, weight)
            if canonical != (left, right):
                mean = -mean
            closure += mean
            oriented.append({"from": left, "to": right, "mean": ratio(mean), "weight": weight})
        if complete:
            found.append({"loop": [a, b, c, a], "closure": ratio(closure), "edges": oriented})
    return found
