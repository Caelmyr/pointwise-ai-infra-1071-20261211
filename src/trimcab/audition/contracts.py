from trimcab.values import Fault, integer, name

MAX_STOPS = 10_000
MAX_EVENTS = 50_000


def panel(config, levels):
    if not isinstance(levels, dict) or not levels or not levels.keys() <= set(config["channels"]):
        raise Fault("levels must include one or more cabinet channels")
    return {channel: integer(levels[channel], "fader level", -MAX_STOPS, MAX_STOPS)
            for channel in config["channels"] if channel in levels}


def note_id(value):
    return name(value, "audition id")
