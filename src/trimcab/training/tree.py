from fractions import Fraction

from trimcab.values import Fault, ratio


def route(origins, channel):
    if channel not in origins:
        raise Fault("unknown channel in candidate")
    chain = []
    while channel is not None:
        chain.append(channel)
        channel = origins[channel]
    return list(reversed(chain))


def branches(origins):
    children = {name: [] for name in origins}
    for channel, parent in origins.items():
        if parent is not None:
            children[parent].append(channel)
    view = []
    for channel in sorted(origins):
        lineage = route(origins, channel)
        view.append({"channel": channel, "depth": len(lineage) - 1, "parent": origins[channel],
                     "source_path": lineage, "children": sorted(children[channel])})
    return view


def verify_links(values, links):
    observations = []
    widest = Fraction()
    for message in links:
        left, right = message["left"], message["right"]
        if left not in values or right not in values or left == right:
            raise Fault("validation pair is not in the trained model")
        difference = values[right] - values[left]
        drift = difference - message["shift"]
        widest = max(widest, abs(drift))
        observations.append({"left": left, "right": right, "predicted": ratio(difference),
                             "measured": message["shift"], "error": ratio(drift)})
    return {"observations": observations, "worst_absolute_error": ratio(widest)}
