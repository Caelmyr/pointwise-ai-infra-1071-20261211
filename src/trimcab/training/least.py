from collections import deque
from fractions import Fraction

from trimcab.training.edges import aggregate, bridges, loops
from trimcab.values import Fault, ratio


def _reachable(config, edges):
    adjacency = {channel: set() for channel in config["channels"]}
    for left, right in edges:
        adjacency[left].add(right)
        adjacency[right].add(left)
    seen = {config["reference"]}
    pending = deque([config["reference"]])
    while pending:
        left = pending.popleft()
        for channel in config["channels"]:
            if channel not in seen and channel in adjacency[left]:
                seen.add(channel)
                pending.append(channel)
    return seen


def _solve(matrix, vector):
    """Exact Gaussian elimination for the small positive-definite system."""
    size = len(vector)
    rows = [list(matrix[row]) + [vector[row]] for row in range(size)]
    for column in range(size):
        pivot = next((row for row in range(column, size) if rows[row][column]), None)
        if pivot is None:
            raise Fault("relative corrections are underdetermined")
        if pivot != column:
            rows[column], rows[pivot] = rows[pivot], rows[column]
        divisor = rows[column][column]
        for row in range(size):
            if row == column or not rows[row][column]:
                continue
            factor = rows[row][column] / divisor
            for index in range(column, size + 1):
                rows[row][index] -= factor * rows[column][index]
    return [rows[index][size] / rows[index][index] for index in range(size)]


def weighted_fit(config, evidence):
    """Weighted least squares over every connected observation, exactly.

    Minimise ``sum weight * (relative[right] - relative[left] - shift)^2``.
    The original reference channel is the reporting zero.  Redundant edges in
    closed loops are kept in the normal equations, so choosing a spanning tree
    or averaging per-batch edge means cannot change the result.
    """
    channels = config["channels"]
    positions = {channel: index for index, channel in enumerate(channels)}
    totals = aggregate(evidence, config)
    missing = [channel for channel in channels if channel not in _reachable(config, totals)]
    if missing:
        raise Fault("unconnected channels: " + ", ".join(missing))

    size = len(channels)
    normal = [[Fraction() for _ in range(size)] for _ in range(size)]
    target = [Fraction() for _ in range(size)]
    for (left, right), (weight, product, _squares, _count) in totals.items():
        i, j = positions[left], positions[right]
        normal[i][i] += weight
        normal[j][j] += weight
        normal[i][j] -= weight
        normal[j][i] -= weight
        target[j] += product
        target[i] -= product

    root = positions[config["reference"]]
    free = [index for index in range(size) if index != root]
    reduced = [[normal[row][column] for column in free] for row in free]
    solved = _solve(reduced, [target[index] for index in free])

    values = {config["reference"]: Fraction()}
    for index, value in zip(free, solved):
        values[channels[index]] = value

    residuals = []
    energy = Fraction()
    maximum = Fraction()
    for (left, right), (weight, product, squares, count) in sorted(
            totals.items(), key=lambda item: (positions[item[0][0]], positions[item[0][1]])):
        mean = Fraction(product, weight)
        drift = values[right] - values[left] - mean
        # Exact per-observation sum w*(d-s)^2 from the sufficient statistics.
        energy += weight * drift * drift + squares - Fraction(product * product, weight)
        maximum = max(maximum, abs(drift))
        residuals.append({"left": left, "right": right, "weight": weight, "observations": count,
                          "mean": ratio(mean), "residual": ratio(drift)})

    return {
        "values": values,
        "totals": totals,
        "residuals": residuals,
        "energy": energy,
        "max_residual": maximum,
        "span": max(values.values()) - min(values.values()),
        "bridges": bridges(config, totals),
        "loops": loops(config, totals),
        "connected": True,
    }
