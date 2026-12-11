from trimcab.audition.contracts import MAX_EVENTS, note_id, panel
from trimcab.audition.mixer import align_receipts, delivery, envelope, levels_after_bank, margins, rail_events
from trimcab.values import Fault, integer, lookup


class Auditions:
    def __init__(self, state, rigs, banks):
        self.plays = state["plays"]
        self.rigs = rigs
        self.banks = banks

    def perform(self, cabinet, audition, levels):
        note_id(audition)
        config = self.rigs.get(cabinet)
        faders = panel(config, levels)
        previous = self.plays.get(cabinet, {}).get(audition)
        if previous is not None:
            if previous["levels"] != faders:
                raise Fault("audition id already used with different fader levels")
            return {**previous, "replayed": True}
        existing = self.plays.get(cabinet, {})
        if len(existing) >= MAX_EVENTS:
            raise Fault("audition capacity exceeded")
        bank = self.banks.read(cabinet)
        correction = self.banks.installed_values(cabinet)
        played = delivery(config, faders, correction)
        record = {"cabinet": cabinet, "audition": audition, "levels": faders,
                  "heard": played["heard"], "image_id": bank["image_id"],
                  "generation": bank["generation"], "limited": played["limited"],
                  "lost_request": played["lost_request"], "requested": played["requested"],
                  "rail": config["rail"], "mix": played["mix"],
                  "seq": len(existing) + 1,
                  "over_rail": [key for key, value in played["heard"].items()
                                if abs(value) > config["rail"]]}
        self.plays.setdefault(cabinet, {})[audition] = record
        return {**record, "replayed": False}

    def read(self, cabinet, audition):
        self.rigs.get(cabinet)
        return lookup(self.plays.get(cabinet, {}), audition, "audition")

    def band(self, cabinet, levels):
        config = self.rigs.get(cabinet)
        corrected = self.banks.installed_values(cabinet)
        return {"cabinet": cabinet, "channels": margins(config, panel(config, levels), corrected)}

    def history(self, cabinet, after=0, limit=50):
        self.rigs.get(cabinet)
        integer(after, "after receipt number", 0, MAX_EVENTS)
        integer(limit, "result limit", 1, 200)
        rows = sorted(self.plays.get(cabinet, {}).values(), key=lambda value: value["seq"])
        return [record for record in rows if record["seq"] > after][:limit]

    def envelope(self, cabinet, after=0, limit=100):
        traces = self.history(cabinet, after, limit)
        return {"cabinet": cabinet, "auditions": len(traces),
                "excursion": envelope(self.rigs.get(cabinet), traces)}

    def compare(self, cabinet, first, second):
        a, b = self.read(cabinet, first), self.read(cabinet, second)
        return {"cabinet": cabinet, "first": first, "second": second,
                "same_bank": a["image_id"] == b["image_id"],
                "channels": align_receipts(self.rigs.get(cabinet), a, b)}

    def rails(self, cabinet, after=0, limit=100):
        traces = self.history(cabinet, after, limit)
        return {"cabinet": cabinet, "auditions": len(traces),
                "events": rail_events(self.rigs.get(cabinet), traces)}

    def verify(self, cabinet, audition):
        record = self.read(cabinet, audition)
        bank = self.banks.at_generation(cabinet, record["generation"])
        if record["image_id"] != bank["image_id"]:
            raise Fault("audition receipt refers to a different bank")
        config = self.rigs.get(cabinet)
        # Older receipts did not store the mix order.  The current contract is
        # tried first; the legacy "limit the fader, then add the trim" replay is
        # accepted only when it reproduces the stored delivery exactly.
        orders = [record["mix"]] if "mix" in record else [2, 1]
        for mix in orders:
            heard, clipped = levels_after_bank(config, record["levels"], bank["values"], mix)
            if heard == record["heard"] and clipped == record["limited"]:
                return {"cabinet": cabinet, "audition": audition, "generation": record["generation"],
                        "image_id": bank["image_id"], "heard": heard, "limited": clipped, "mix": mix}
        raise Fault("audition receipt differs from the recorded bank replay")

    def paired_tone(self, cabinet, audition, left, right, expected):
        config = self.rigs.get(cabinet)
        if left == right or left not in config["channels"] or right not in config["channels"]:
            raise Fault("tone comparison requires two distinct cabinet channels")
        integer(expected, "expected difference", -20_000, 20_000)
        trace = self.read(cabinet, audition)
        if left not in trace["heard"] or right not in trace["heard"]:
            raise Fault("both tone channels must have been delivered")
        actual = trace["heard"][right] - trace["heard"][left]
        valid = all(channel not in trace["limited"] and channel not in trace["over_rail"] for channel in (left, right))
        return {"audition": audition, "difference": actual, "expected": expected, "deviation": actual - expected,
                "usable_for_validation": valid, "generation": trace["generation"]}
