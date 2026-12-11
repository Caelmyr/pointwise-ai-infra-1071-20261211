from fractions import Fraction

from trimcab.training.anchor import anchor_preview
from trimcab.training.edges import provenance, spanning_parents, support
from trimcab.training.least import weighted_fit
from trimcab.training.tree import branches, route, verify_links
from trimcab.values import Fault, fields, fraction, identity, integer, lookup, name, ratio


class Training:
    def __init__(self, state, rigs, captures):
        self.models = state["models"]
        self.rigs = rigs
        self.captures = captures

    def fit(self, session):
        run = self.captures.get(session)
        if not run["sealed"]:
            raise Fault("seal the capture before fitting")
        config = self.rigs.get(run["cabinet"])
        evidence = self.captures.evidence(session)
        measured = weighted_fit(config, evidence)
        relative = measured["values"]
        parents = spanning_parents(config, measured["totals"])
        model = {
            "session": session,
            "cabinet": config["name"],
            "profile_id": config["profile_id"],
            "method": "weighted-least-squares-v2",
            "source": self.captures.status(session)["evidence_id"],
            "zero": config["reference"],
            "values": {key: ratio(value) for key, value in relative.items()},
            "parents": parents,
            "edges": list(provenance(config, {
                (item["left"], item["right"]): fraction(item["mean"]) for item in measured["residuals"]})),
            "support": support(config, measured["totals"]),
            "energy": ratio(measured["energy"]),
            "max_residual": ratio(measured["max_residual"]),
            "span": ratio(measured["span"]),
            "loops": measured["loops"],
            "bridges": measured["bridges"],
        }
        # The fit identity covers the cabinet, evidence and relative table but
        # deliberately not the session label: equivalent chunkings of the same
        # physical observations must land on the same fit.
        fit = {"method": model["method"], "cabinet": model["cabinet"],
               "profile_id": model["profile_id"], "source": model["source"],
               "zero": model["zero"], "values": model["values"]}
        model["fit_id"] = identity(fit)
        key = identity(model)
        self.models[key] = {**model, "model_id": key}
        return self.models[key]

    def get(self, model_id):
        return lookup(self.models, model_id, "model")

    def for_capture(self, session):
        self.captures.get(session)
        return sorted((row for row in self.models.values() if row["session"] == session),
                      key=lambda row: row["model_id"])

    def relative(self, model_id):
        model = self.get(model_id)
        return {channel: fraction(value) for channel, value in model["values"].items()}

    def check(self, model_id):
        model = self.get(model_id)
        config = self.rigs.get(model["cabinet"])
        values = {channel: fraction(value) for channel, value in model["values"].items()}
        measured = weighted_fit(config, self.captures.evidence(model["session"]))
        return {"model_id": model_id, "method": model["method"], "residuals": measured["residuals"],
                "max_residual": ratio(measured["max_residual"]), "energy": ratio(measured["energy"]),
                "span": ratio(measured["span"]), "values": {key: ratio(value) for key, value in values.items()}}

    def path(self, model_id, channel):
        model = self.get(model_id)
        if not isinstance(channel, str):
            raise Fault("channel must be a name")
        return {"model_id": model_id, "channel": channel, "parents": route(model["parents"], channel),
                "numeric_source": "weighted least squares; tree is reporting metadata only"}

    def difference(self, first, second):
        a, b = self.get(first), self.get(second)
        if a["profile_id"] != b["profile_id"]:
            raise Fault("model cabinets differ")
        deltas = {key: fraction(b["values"][key]) - fraction(value) for key, value in a["values"].items()}
        return {"first": first, "second": second, "channels": {key: ratio(value) for key, value in deltas.items()},
                "same_pairwise_values": len(set(deltas.values())) == 1}

    def branches(self, model_id):
        return {"model_id": model_id, "branches": branches(self.get(model_id)["parents"]),
                "numeric_source": "weighted least squares; tree is reporting metadata only"}

    def holdout(self, model_id, samples):
        model = self.get(model_id)
        if not isinstance(samples, list) or not 1 <= len(samples) <= 128:
            raise Fault("provide 1 through 128 validation links")
        for item in samples:
            fields(item, ("left", "right", "shift"))
            name(item["left"], "left channel")
            name(item["right"], "right channel")
            integer(item["shift"], "difference", -384, 384)
        return {"model_id": model_id, **verify_links(self.relative(model_id), samples)}

    def anchor(self, model_id):
        model = self.get(model_id)
        config = self.rigs.get(model["cabinet"])
        return {"model_id": model_id, "cabinet": model["cabinet"], "zero": config["reference"],
                **anchor_preview(config, self.relative(model_id))}
