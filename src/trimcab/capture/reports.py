from trimcab.capture.contracts import order
from trimcab.values import Fault, identity


def accepted(session):
    return [entry for batch in session["batches"].values() for entry in batch["rows"] if entry["weight"]]


def catalogue(session, config):
    positions = {channel: i for i, channel in enumerate(config["channels"])}
    unique = {}
    for record in accepted(session):
        left, right, shift = order(record, positions)
        row = {"left": left, "right": right, "shift": shift,
               "weight": record["weight"], "id": record["id"]}
        previous = unique.setdefault(row["id"], row)
        if previous != row:
            raise Fault(f"contradictory observation {row['id']}")
    return [unique[key] for key in sorted(unique)]


def summary(session, config):
    batches = session["batches"]
    points = catalogue(session, config)
    recorded = sum(len(batch["rows"]) for batch in batches.values())
    active = len(accepted(session))
    return {"session": session["id"], "cabinet": session["cabinet"], "sealed": session["sealed"],
            "batches": len(batches), "observations": len(points), "duplicates": active - len(points),
            "pads": recorded - active, "weight": sum(item["weight"] for item in points),
            "evidence_id": identity([config["profile_id"], points])}


def differences(first, second):
    original = {item["id"]: item for item in first}
    revised = {item["id"]: item for item in second}
    return {"added": sorted(revised.keys() - original.keys()),
            "removed": sorted(original.keys() - revised.keys()),
            "modified": sorted(key for key in original.keys() & revised.keys() if original[key] != revised[key])}


def coverage(session, config):
    """Give each input batch its own contribution and retransmission evidence."""
    by_observation = {}
    for label, batch in sorted(session["batches"].items()):
        for record in batch["rows"]:
            if record["weight"]:
                by_observation.setdefault(record["id"], set()).add(label)
    rows = []
    for label, batch in sorted(session["batches"].items()):
        unique = {record["id"] for record in batch["rows"] if record["weight"]}
        exclusive = sorted(key for key in unique if by_observation[key] == {label})
        shared = sorted(unique - set(exclusive))
        rows.append({"batch": label, "exclusive": exclusive, "shared": shared,
                     "pads": sum(not item["weight"] for item in batch["rows"])})
    visible = {point[key] for point in catalogue(session, config) for key in ("left", "right")}
    return {"session": session["id"], "batches": rows,
            "unmeasured": [channel for channel in config["channels"] if channel not in visible]}


def trace(session, observation):
    rows = []
    for label, batch in sorted(session["batches"].items()):
        for index, item in enumerate(batch["rows"]):
            if item["id"] == observation:
                rows.append({"batch": label, "row": index, "row_data": item})
    return rows
