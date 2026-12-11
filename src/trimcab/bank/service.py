from trimcab.bank.codec import audit_slots, deserialize, pack_bank, serialize, unpack_bank
from trimcab.training.anchor import anchor_plan
from trimcab.values import Fault, fraction, integer, lookup


class Banks:
    def __init__(self, state, rigs, training):
        self.resident = state["resident"]
        self.rigs = rigs
        self.training = training

    def manufacture(self, cabinet, values):
        config = self.rigs.get(cabinet)
        return serialize(config, pack_bank(config, values))

    def inspect(self, cabinet, image):
        return serialize(self.rigs.get(cabinet), deserialize(image))

    def read(self, cabinet):
        self.rigs.get(cabinet)
        return lookup(self.resident, cabinet, "resident bank")[-1]

    def install(self, cabinet, image, generation=None, model_id=None):
        bank = self.inspect(cabinet, image)
        old = self.resident.get(cabinet, [])
        current = old[-1]["generation"] if old else 0
        if generation is not None:
            integer(generation, "generation", 0, 100_000)
        if old and old[-1]["image_id"] == bank["image_id"] and old[-1]["model_id"] == model_id:
            return {**old[-1], "replayed": True}
        if generation is not None and generation != current:
            raise Fault("current bank generation does not match")
        if len(old) >= 100_000:
            raise Fault("cabinet bank history is at capacity")
        entry = {**bank, "generation": current + 1, "model_id": model_id}
        self.resident.setdefault(cabinet, []).append(entry)
        return {**entry, "replayed": False}

    def install_image(self, cabinet, image, generation=None):
        return self.install(cabinet, image, generation)

    def install_model(self, model_id, generation=None):
        """Anchor and physically write a trained relative table.

        The fit is defined only up to a uniform translation, so activation
        chooses the one common zero with ``anchor_plan``.  The plan is checked
        as a continuous table before any rounding; only the integer image is
        rounded, halves to even.  A table whose span cannot fit the trim
        window is refused here, before the previous resident image is touched.
        """
        model = self.training.get(model_id)
        config = self.rigs.get(model["cabinet"])
        plan = anchor_plan(config, self.training.relative(model_id))
        bank = self.manufacture(model["cabinet"], plan["values"])
        receipt = self.install(model["cabinet"], bank["image"], generation, model_id)
        return {**receipt,
                "installed_values": receipt["values"],
                "anchor": {key: plan[key] for key in
                           ("policy", "applicable", "promise", "cost", "span", "shift",
                            "shift_window", "relative", "continuous", "values",
                            "quantisation_error", "max_quantisation_error")}}

    def installed_values(self, cabinet):
        entry = self.read(cabinet)
        config = self.rigs.get(cabinet)
        return unpack_bank(config, deserialize(entry["image"]))

    def history(self, cabinet, after=0, limit=20):
        self.rigs.get(cabinet)
        integer(after, "after generation", 0, 100_000)
        integer(limit, "limit", 1, 100)
        entries = self.resident.get(cabinet, [])
        return [item for item in entries if item["generation"] > after][:limit]

    def difference(self, cabinet, first, second):
        a, b = self.inspect(cabinet, first), self.inspect(cabinet, second)
        change = {key: b["values"][key] - value for key, value in a["values"].items()}
        return {"cabinet": cabinet, "changed": [key for key, delta in change.items() if delta], "delta": change}

    def slots(self, cabinet, image):
        return audit_slots(self.rigs.get(cabinet), deserialize(image))

    def at_generation(self, cabinet, generation):
        integer(generation, "generation", 1, 100_000)
        records = self.history(cabinet, after=generation - 1, limit=1)
        if not records or records[0]["generation"] != generation:
            raise Fault("bank generation not found")
        return records[0]

    def verify_resident(self, cabinet):
        entry = self.read(cabinet)
        verified = self.inspect(cabinet, entry["image"])
        if verified["image_id"] != entry["image_id"] or verified["values"] != entry["values"]:
            raise Fault("resident readback differs from installation receipt")
        return {"cabinet": cabinet, "generation": entry["generation"], "image_id": verified["image_id"],
                "channels": len(verified["values"])}

    def trial(self, cabinet, image):
        candidate = self.inspect(cabinet, image)
        active = self.resident.get(cabinet, [])
        if not active:
            return {"cabinet": cabinet, "generation": 0, "same_image": False, "new_slots": candidate["values"]}
        current = active[-1]
        readback = self.inspect(cabinet, current["image"])
        return {"cabinet": cabinet, "generation": current["generation"],
                "same_image": readback["image_id"] == candidate["image_id"],
                "new_slots": {name: value for name, value in candidate["values"].items()
                              if value != readback["values"][name]}}
