from collections import deque

from trimcab.rig.contracts import channel_set
from trimcab.values import Fault


def slot_map(config):
    return {value: index for index, value in enumerate(config["channels"])}


def junctions(config, edges):
    available = {node: set() for node in config["channels"]}
    for left, right in edges:
        if left not in available or right not in available or left == right:
            raise Fault("junction uses invalid terminals")
        available[left].add(right)
        available[right].add(left)
    return available


def components(config, edges):
    channels = config["channels"]
    adjacency = junctions(config, edges)
    visited = set()
    groups = []
    for node in channels:
        if node in visited:
            continue
        connected = {node}
        pending = deque([node])
        while pending:
            neighbors = adjacency[pending.popleft()] - connected
            connected.update(neighbors)
            pending.extend(neighbors)
        visited.update(connected)
        groups.append([value for value in channels if value in connected])
    return groups


def wiring_view(config, unavailable):
    unavailable_set = set() if unavailable == [] else channel_set(config, unavailable)
    return {
        "cabinet": config["name"],
        "terminals": [{"channel": channel, "slot": index, "active": channel not in unavailable_set,
                       "reference": config["reference"] == channel}
                      for channel, index in slot_map(config).items()],
        "reference_available": config["reference"] not in unavailable_set,
    }


def survey(config, wires, unavailable):
    """Trace the effect that removing a terminal has on the wired test bus."""
    adjacency = junctions(config, wires)
    blocked = set() if unavailable == [] else channel_set(config, unavailable)
    root = config["reference"]
    distances = {} if root in blocked else {root: 0}
    frontier = deque(distances)
    while frontier:
        channel = frontier.popleft()
        for neighbor in adjacency[channel] - blocked - distances.keys():
            distances[neighbor] = distances[channel] + 1
            frontier.append(neighbor)
    return {
        "cabinet": config["name"],
        "steps": {channel: distances.get(channel) for channel in config["channels"]},
        "isolated": [channel for channel in config["channels"] if channel not in distances and channel not in blocked],
        "disabled": [channel for channel in config["channels"] if channel in blocked],
    }
