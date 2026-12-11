from trimcab.capture.contracts import MAX_BATCH, MAX_BATCHES, MAX_ROWS, row
from trimcab.capture.reports import catalogue, coverage, differences, summary, trace
from trimcab.values import Fault, identity, lookup, name


class Captures:
    def __init__(self, state, rigs):
        self.sessions = state["sessions"]
        self.rigs = rigs

    def open(self, session, cabinet):
        name(session, "session")
        self.rigs.get(cabinet)
        existing = self.sessions.get(session)
        if existing is not None and existing["cabinet"] != cabinet:
            raise Fault("session belongs to another cabinet")
        return self.sessions.setdefault(session, {"id": session, "cabinet": cabinet, "sealed": False, "batches": {}})

    def get(self, session):
        return lookup(self.sessions, session, "capture session")

    def add(self, session, batch, rows):
        name(batch, "batch")
        target = self.get(session)
        config = self.rigs.get(target["cabinet"])
        if not isinstance(rows, list) or not 1 <= len(rows) <= MAX_BATCH:
            raise Fault(f"batch must have 1 through {MAX_BATCH} rows")
        normalized = [row(item, config["channels"]) for item in rows]
        item = {"batch": batch, "rows": normalized, "batch_id": identity(normalized)}
        previous = target["batches"].get(batch)
        if previous is not None:
            if previous != item:
                raise Fault("batch label was already used for different input")
            return {"batch": batch, "batch_id": item["batch_id"], "replayed": True}
        row_count = sum(len(record["rows"]) for record in target["batches"].values())
        if target["sealed"] or len(target["batches"]) >= MAX_BATCHES or row_count + len(rows) > MAX_ROWS:
            raise Fault("capture is sealed or at capacity")
        batches = {**target["batches"], batch: item}
        catalogue({**target, "batches": batches}, config)
        target["batches"][batch] = item
        return {"batch": batch, "batch_id": item["batch_id"], "replayed": False}

    def freeze(self, session):
        record = self.get(session)
        if not record["batches"]:
            raise Fault("cannot seal an empty session")
        measured = self.status(session)
        record["sealed"] = measured["sealed"] = True
        return measured

    def status(self, session):
        target = self.get(session)
        return summary(target, self.rigs.get(target["cabinet"]))

    def evidence(self, session):
        target = self.get(session)
        return catalogue(target, self.rigs.get(target["cabinet"]))

    def diff(self, left, right):
        if self.get(left)["cabinet"] != self.get(right)["cabinet"]:
            raise Fault("compare captures from the same cabinet")
        return differences(self.evidence(left), self.evidence(right))

    def batch(self, session, batch):
        return lookup(self.get(session)["batches"], batch, "batch")

    def coverage(self, session):
        record = self.get(session)
        return coverage(record, self.rigs.get(record["cabinet"]))

    def trace(self, session, observation):
        name(observation, "observation")
        return trace(self.get(session), observation)

    def terminals(self, session, channel):
        record = self.get(session)
        config = self.rigs.get(record["cabinet"])
        if channel not in config["channels"]:
            raise Fault("unknown capture terminal")
        evidence = self.evidence(session)
        incident = [item for item in evidence if channel in (item["left"], item["right"])]
        neighbors = {item["right"] if item["left"] == channel else item["left"] for item in incident}
        return {"channel": channel, "samples": len(incident), "weight": sum(item["weight"] for item in incident),
                "neighbors": [name for name in config["channels"] if name in neighbors]}
