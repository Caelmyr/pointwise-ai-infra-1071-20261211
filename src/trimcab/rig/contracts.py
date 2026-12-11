from trimcab.values import Fault, fields, integer, name

MAX_CHANNELS = 24
MAX_TRIM = 96
MAX_RAIL = 120
MAX_SHIFT = 384


def cabinet(payload):
    fields(payload, ("name", "channels", "reference", "trim_limit", "rail"))
    serial = name(payload["name"], "cabinet")
    nodes = payload["channels"]
    if not isinstance(nodes, list) or not 2 <= len(nodes) <= MAX_CHANNELS:
        raise Fault(f"cabinet requires 2 through {MAX_CHANNELS} channels")
    channels = [name(value, "channel") for value in nodes]
    if len(set(channels)) != len(channels):
        raise Fault("channel order contains duplicates")
    reference = name(payload["reference"], "reference")
    if reference not in channels:
        raise Fault("reference channel is not on this cabinet")
    trim_limit = integer(payload["trim_limit"], "trim limit", 1, MAX_TRIM)
    rail = integer(payload["rail"], "rail", 1, MAX_RAIL)
    return {"name": serial, "channels": channels, "reference": reference,
            "trim_limit": trim_limit, "rail": rail}


def channel_set(config, names):
    if not isinstance(names, list) or not names:
        raise Fault("supply one or more channels")
    values = [name(value, "channel") for value in names]
    if len(set(values)) != len(values) or not set(values) <= set(config["channels"]):
        raise Fault("unknown or repeated channel")
    return set(values)
