from fractions import Fraction

from trimcab.training.edges import legacy_means, provenance
from trimcab.training.tree import branches, fit_tree, residuals, route, verify_links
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
        edges = legacy_means(run, config)
        values, paths = fit_tree(config, edges)
        model = {"session": session, "cabinet": config["name"], "profile_id": config["profile_id"],
                 "method": "batch-tree-v1", "source": self.captures.status(session)["evidence_id"],
                 "values": {key: ratio(value) for key, value in values.items()}, "parents": paths,
                 "edges": list(provenance(config, edges))}
        key = identity(model)
        self.models[key] = {**model, "model_id": key}
        return self.models[key]

    def get(self, model_id):
        return lookup(self.models, model_id, "model")

    def for_capture(self, session):
        self.captures.get(session)
        return sorted((row for row in self.models.values() if row["session"] == session),
                      key=lambda row: row["model_id"])

    def check(self, model_id):
        model = self.get(model_id)
        values = {name: fraction(value) for name, value in model["values"].items()}
        edges = {(item["left"], item["right"]): fraction(item["mean"]) for item in model["edges"]}
        discrepancies = residuals(edges, values)
        maximum = max((abs(fraction(item["residual"])) for item in discrepancies), default=Fraction())
        return {"model_id": model_id, "residuals": discrepancies, "max_residual": ratio(maximum),
                "span": ratio(max(values.values()) - min(values.values()))}

    def path(self, model_id, channel):
        model = self.get(model_id)
        if not isinstance(channel, str):
            raise Fault("channel must be a name")
        return {"model_id": model_id, "channel": channel, "parents": route(model["parents"], channel)}

    def difference(self, first, second):
        a, b = self.get(first), self.get(second)
        if a["profile_id"] != b["profile_id"]:
            raise Fault("model cabinets differ")
        deltas = {key: fraction(b["values"][key]) - fraction(value) for key, value in a["values"].items()}
        return {"first": first, "second": second, "channels": {key: ratio(value) for key, value in deltas.items()},
                "same_pairwise_values": len(set(deltas.values())) == 1}

    def branches(self, model_id):
        return {"model_id": model_id, "branches": branches(self.get(model_id)["parents"])}

    def holdout(self, model_id, samples):
        model = self.get(model_id)
        if not isinstance(samples, list) or not 1 <= len(samples) <= 128:
            raise Fault("provide 1 through 128 validation links")
        for item in samples:
            fields(item, ("left", "right", "shift"))
            name(item["left"], "left channel")
            name(item["right"], "right channel")
            integer(item["shift"], "difference", -384, 384)
        values = {key: fraction(value) for key, value in model["values"].items()}
        return {"model_id": model_id, **verify_links(values, samples)}
