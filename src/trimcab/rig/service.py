from trimcab.rig.contracts import cabinet
from trimcab.rig.layout import components, slot_map, survey, wiring_view
from trimcab.values import Fault, identity, lookup


class Rigs:
    def __init__(self, state):
        self.configs = state["rigs"]

    def register(self, **payload):
        profile = cabinet(payload)
        profile["profile_id"] = identity(profile)
        key = profile["name"]
        if key in self.configs and self.configs[key] != profile:
            raise Fault("cabinet name is assigned to a different wiring")
        self.configs[key] = profile
        return profile

    def get(self, name):
        return lookup(self.configs, name, "cabinet")

    def list(self):
        return [self.configs[key] for key in sorted(self.configs)]

    def wiring(self, name, unavailable=None):
        return wiring_view(self.get(name), [] if unavailable is None else unavailable)

    @staticmethod
    def _wires(wires):
        if not isinstance(wires, list) or len(wires) > 276:
            raise Fault("wires must contain at most 276 pairs")
        edges = []
        for edge in wires:
            if not isinstance(edge, list) or len(edge) != 2 or any(not isinstance(x, str) for x in edge):
                raise Fault("wire must name exactly two channels")
            edges.append(edge)
        return edges

    def separation(self, name, wires):
        profile = self.get(name)
        groups = components(profile, self._wires(wires))
        return {"cabinet": name, "components": groups,
                "reference_group": next(group for group in groups if profile["reference"] in group)}

    def compare(self, first, second):
        left, right = self.get(first), self.get(second)
        original, proposed = slot_map(left), slot_map(right)
        common = [channel for channel in original if channel in proposed]
        return {"same_profile": left["profile_id"] == right["profile_id"],
                "added": [name for name in proposed if name not in original],
                "removed": [name for name in original if name not in proposed],
                "moved": {name: [original[name], proposed[name]] for name in common
                          if original[name] != proposed[name]},
                "rail_change": right["rail"] - left["rail"]}

    def survey(self, name, wires, unavailable=None):
        config = self.get(name)
        blocked = [] if unavailable is None else unavailable
        return survey(config, self._wires(wires), blocked)

    def clearance(self, name):
        config = self.get(name)
        rail, trim = config["rail"], config["trim_limit"]
        assured = max(0, rail - trim)
        return {"cabinet": name, "signed_trim_range": [-trim, trim], "physical_output": [-rail, rail],
                "always_inside_for_legal_trims": [-assured, assured] if trim <= rail else None,
                "reference_slot": slot_map(config)[config["reference"]]}
