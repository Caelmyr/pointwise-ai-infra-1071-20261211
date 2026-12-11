from collections import defaultdict
from fractions import Fraction

from trimcab.capture.contracts import order
from trimcab.values import ratio


def legacy_means(session, config):
    slots = {channel: index for index, channel in enumerate(config["channels"])}
    edge_batches = defaultdict(list)
    for batch in session["batches"].values():
        local = defaultdict(list)
        for item in batch["rows"]:
            if item["weight"] == 0:
                continue
            left, right, value = order(item, slots)
            local[(left, right)].append(value)
        for edge, values in local.items():
            edge_batches[edge].append(Fraction(sum(values), len(values)))
    return {edge: sum(means) / len(means) for edge, means in edge_batches.items()}


def provenance(config, edges):
    order_by = {channel: i for i, channel in enumerate(config["channels"])}
    for left, right in sorted(edges, key=lambda key: (order_by[key[0]], order_by[key[1]])):
        yield {"left": left, "right": right, "mean": ratio(edges[(left, right)])}
