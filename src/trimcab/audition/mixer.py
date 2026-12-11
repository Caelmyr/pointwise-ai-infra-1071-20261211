from trimcab.values import Fault


def limit(value, rail):
    return max(-rail, min(rail, value))


def levels_after_bank(config, faders, corrections, mix=2):
    """Apply the active bank, then clamp the delivered request to both rails.

    ``mix=2`` is the current contract: add the correction for this physical
    bank to the operator request and only then limit the result.  ``mix=1`` is
    retained so receipts written by older builds remain replayable.
    """
    rail = config["rail"]
    heard = {}
    limited = []
    lost = {}
    for channel in config["channels"]:
        if channel not in faders:
            continue
        requested = faders[channel]
        if mix >= 2:
            requested += corrections[channel]
            delivered = limit(requested, rail)
        else:
            delivered = limit(requested, rail) + corrections[channel]
        if delivered != requested:
            limited.append(channel)
            lost[channel] = requested - delivered
        heard[channel] = delivered
    return heard, limited


def delivery(config, faders, corrections, mix=2):
    rail = config["rail"]
    heard = {}
    limited = []
    lost = {}
    for channel in config["channels"]:
        if channel not in faders:
            continue
        requested = faders[channel]
        if mix >= 2:
            requested += corrections[channel]
            delivered = limit(requested, rail)
        else:
            delivered = limit(requested, rail) + corrections[channel]
        if delivered != requested:
            limited.append(channel)
            lost[channel] = requested - delivered
        heard[channel] = delivered
    return {"heard": heard, "limited": limited, "lost_request": lost,
            "requested": {channel: faders[channel] + corrections[channel] if mix >= 2 else faders[channel]
                          for channel in heard},
            "rail": rail, "mix": mix}


def margins(config, faders, corrections):
    rail = config["rail"]
    view = {}
    for channel, fader in faders.items():
        requested = fader + corrections[channel]
        view[channel] = {"requested": requested, "upper_headroom": rail - requested,
                         "lower_headroom": requested + rail}
    return view


def envelope(config, traces):
    if not traces:
        raise Fault("no auditions in the selected range")
    view = {}
    for channel in config["channels"]:
        delivered = [item["heard"][channel] for item in traces if channel in item["heard"]]
        if delivered:
            view[channel] = {"min": min(delivered), "max": max(delivered), "plays": len(delivered),
                             "limited": sum(channel in item["limited"] for item in traces)}
    return view


def align_receipts(config, earlier, later):
    differences = []
    for channel in config["channels"]:
        present = channel in earlier["heard"] and channel in later["heard"]
        if not present:
            continue
        differences.append({"channel": channel,
                            "input_delta": later["levels"][channel] - earlier["levels"][channel],
                            "output_delta": later["heard"][channel] - earlier["heard"][channel],
                            "engaged_before": channel in earlier["limited"],
                            "engaged_after": channel in later["limited"]})
    return differences


def rail_events(config, rows):
    counts = {channel: {"lower": 0, "upper": 0, "under": 0, "over": 0} for channel in config["channels"]}
    rail = config["rail"]
    for row in rows:
        for channel, value in row["heard"].items():
            counts[channel]["lower"] += int(value == -rail)
            counts[channel]["upper"] += int(value == rail)
            counts[channel]["under"] += int(value < -rail)
            counts[channel]["over"] += int(value > rail)
    return counts
