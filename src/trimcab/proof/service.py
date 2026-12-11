from trimcab.rig.contracts import channel_set
from trimcab.proof.score import energy, offsets, placement, spatial
from trimcab.proof.witness import lever, loop_witness, pair_summary, stress, triangles
from trimcab.values import Fault, fraction, identity, ratio


class Proof:
    def __init__(self, rigs, captures, training):
        self.rigs = rigs
        self.captures = captures
        self.training = training

    def assess(self, session, values):
        target = self.captures.status(session)
        config = self.rigs.get(target["cabinet"])
        data = offsets(config, values)
        measured = energy(self.captures.evidence(session), data)
        certificate = {"source": target["evidence_id"], "cabinet": target["cabinet"],
                       "values": {channel: ratio(value) for channel, value in data.items()},
                       "fit": measured, "limits": spatial(config, data),
                       "placement": placement(config, data)}
        return {**certificate, "certificate_id": identity(certificate)}

    def model(self, model_id):
        record = self.training.get(model_id)
        return self.assess(record["session"], record["values"])

    def cycles(self, session):
        target = self.captures.get(session)
        config = self.rigs.get(target["cabinet"])
        totals = pair_summary(self.captures.evidence(session))
        return {"session": session, "cycles": triangles(config, totals),
                "junctions": self.rigs.separation(config["name"], [list(edge) for edge in totals])}

    def room(self, cabinet, values, levels):
        config = self.rigs.get(cabinet)
        table = offsets(config, values)
        incoming = offsets(config, levels)
        return {"cabinet": cabinet, "channels": lever(config, table, incoming), "limits": spatial(config, table)}

    def compare(self, session, first, second):
        left, right = self.assess(session, first), self.assess(session, second)
        a, b = fraction(left["fit"]["energy"]), fraction(right["fit"]["energy"])
        shifts = [fraction(right["values"][key]) - fraction(left["values"][key]) for key in left["values"]]
        return {"left": left["certificate_id"], "right": right["certificate_id"], "energy_delta": ratio(b - a),
                "uniform_shift": ratio(shifts[0]) if len(set(shifts)) == 1 else None}

    def loop(self, session, channels):
        record = self.captures.get(session)
        config = self.rigs.get(record["cabinet"])
        channel_set(config, channels)
        if len(channels) < 3:
            raise Fault("a loop requires at least three channels")
        return loop_witness(config, pair_summary(self.captures.evidence(session)), channels)

    def stress(self, cabinet, values, scenarios):
        config = self.rigs.get(cabinet)
        table = offsets(config, values)
        if not isinstance(scenarios, list) or not 1 <= len(scenarios) <= 128:
            raise Fault("provide 1 through 128 full fader scenarios")
        contexts = [offsets(config, scenario) for scenario in scenarios]
        return stress(config, table, contexts)

    def compare_support(self, first, second):
        left, right = self.captures.get(first), self.captures.get(second)
        if left["cabinet"] != right["cabinet"]:
            raise Fault("sessions do not belong to the same cabinet")
        a, b = [pair_summary(self.captures.evidence(session)) for session in (first, second)]
        unsupported = sorted(b.keys() - a.keys())
        lost = sorted(a.keys() - b.keys())
        changed = [{"edge": list(edge), "weight_delta": b[edge][0] - a[edge][0],
                    "rows_delta": b[edge][2] - a[edge][2]} for edge in sorted(a.keys() & b.keys()) if a[edge] != b[edge]]
        return {"new_pairs": unsupported, "lost_pairs": lost, "changed_pairs": changed}
