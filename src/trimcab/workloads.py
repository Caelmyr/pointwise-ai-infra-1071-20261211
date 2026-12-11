import json
import random
from pathlib import Path
from time import perf_counter

from trimcab.bank.codec import pack_bank, unpack_bank
from trimcab.rig.service import Rigs
from trimcab.studio.actions import assemble, run
from trimcab.values import Fault, integer, json_text

SAMPLE_DIR = Path(__file__).resolve().parents[2] / "samples"


def settings(name="floor-cabinet"):
    return {"name": name, "channels": ["ref", "side", "far"], "reference": "ref", "trim_limit": 8, "rail": 10}


def sample(label, left, right, shift, weight=1):
    return {"id": label, "left": left, "right": right, "shift": shift, "weight": weight}


def demo(journal):
    """Train ordinary data, write a real image and audition through it.

    The report names the common zero the program chose, the measured delivery
    and what the choice cost, so ``demo`` is an end-to-end activation rather
    than a table preview.
    """
    with journal.snapshot(write=True) as state:
        app = assemble(state)
        config = app.rigs.register(**settings())
        cabinet = config["name"]
        app.captures.open("proof-tone", cabinet)
        rows = [sample("one", "ref", "side", 2), sample("two", "side", "far", 2)]
        app.captures.add("proof-tone", "input", rows)
        capture = app.captures.freeze("proof-tone")
        model = app.training.fit("proof-tone")
        installed = app.banks.install_model(model["model_id"])
        trace = app.auditions.perform(cabinet, "proof-tone", {"ref": 2, "side": 2, "far": 2})
        return {"capture": capture, "model": model, "installed": installed, "audition": trace,
                "anchor": installed["anchor"], "delivered": trace["heard"]}


def bench(trials):
    integer(trials, "trials", 1, 20000)
    config = Rigs({"rigs": {}}).register(**settings())
    offsets = {"ref": 0, "side": -2, "far": 8}
    started = perf_counter()
    bytes_processed = 0
    for _ in range(trials):
        packet = pack_bank(config, offsets)
        assert unpack_bank(config, packet) == offsets
        bytes_processed += len(packet)
    return {"banks": trials, "bytes": bytes_processed, "elapsed_seconds": round(perf_counter() - started, 6)}


def corrupt(seed, trials):
    integer(trials, "trials", 1, 2000)
    rng = random.Random(seed)
    config = Rigs({"rigs": {}}).register(**settings())
    reasons = {}
    for _ in range(trials):
        offsets = {name: rng.randrange(-8, 9) for name in config["channels"]}
        packet = bytearray(pack_bank(config, offsets))
        index = rng.randrange(len(packet))
        packet[index] ^= 1 << rng.randrange(8)
        try:
            unpack_bank(config, packet)
        except Fault as exc:
            reason = str(exc)
            reasons[reason] = reasons.get(reason, 0) + 1
        else:
            raise AssertionError("changed bank image still admitted")
    return {"seed": seed, "trials": trials, "reasons": reasons}


# ---------------------------------------------------------------- re-runnable flow

class Flow:
    """Drive the public CLI/HTTP action surface through one state journal.

    Every step goes through ``run`` and the same action names the CLI and HTTP
    routes use, so a scenario is literally the supported operator flow.
    """

    def __init__(self, journal):
        self.journal = journal

    def act(self, operation, **payload):
        return run(self.journal, operation, payload)

    def register(self, profile=None):
        return self.act("register", **(settings() if profile is None else profile))

    def open(self, session, cabinet="floor-cabinet"):
        return self.act("open", cabinet=cabinet, session=session)

    def add(self, session, batch, rows):
        return self.act("add", session=session, batch=batch, rows=rows)

    def freeze(self, session):
        return self.act("freeze", session=session)

    def fit(self, session):
        return self.act("fit", session=session)

    def install_fit(self, model_id, generation=None):
        payload = {"model_id": model_id}
        if generation is not None:
            payload["generation"] = generation
        return run(self.journal, "install-fit", payload)

    def install_manual(self, values, generation=None):
        image = self.act("manufacture", cabinet="floor-cabinet", values=values)["image"]
        payload = {"cabinet": "floor-cabinet", "image": image}
        if generation is not None:
            payload["generation"] = generation
        return run(self.journal, "install", payload)

    def listen(self, cabinet="floor-cabinet", **payload):
        return run(self.journal, "listen", {"cabinet": cabinet, **payload})

    def read(self, operation, **payload):
        return run(self.journal, operation, payload)


def read_sample(name):
    path = Path(name)
    if not path.is_absolute():
        path = SAMPLE_DIR / Path(name).name
    with path.open("rb") as stream:
        return json.loads(stream.read())


def sample_file(label):
    return read_sample(label)


def session_rows(files):
    rows = []
    for item in files:
        rows.extend(read_sample(item)["rows"])
    return rows


def train_in(journal, session, files, cabinet="floor-cabinet", profile=None):
    flow = Flow(journal)
    flow.register(profile or settings(cabinet))
    flow.open(session, cabinet)
    for index, item in enumerate(files):
        document = read_sample(item)
        flow.add(session, document.get("batch", f"take-{index}"), document["rows"])
    capture = flow.freeze(session)
    model = flow.fit(session)
    return flow, capture, model


def equivalent_chunkings(journal, cabinet="floor-cabinet"):
    """Train the same physical measurements five ways and compare identities.

    * ``single``    -- one batch, file order.
    * ``split``     -- ``one.json`` then ``rest.json``, one batch per file.
    * ``per-row``   -- one observation per batch.
    * ``reordered`` -- the same rows delivered in reverse order across batches.
    * ``resent``    -- a later batch that retransmits every observation.
    """
    rows = sample_file("wide.json")["rows"]
    one, rest = sample_file("one.json")["rows"], sample_file("rest.json")["rows"]
    if one + rest != rows:
        raise AssertionError("one.json + rest.json must describe the same observations as wide.json")
    reports = {}
    flow = Flow(journal)
    flow.register(settings(cabinet))
    flow.open("single", cabinet)
    flow.add("single", "all", rows)
    reports["single"] = (flow.freeze("single"), flow.fit("single"))

    flow.open("split", cabinet)
    flow.add("split", "first", one)
    flow.add("split", "second", rest)
    reports["split"] = (flow.freeze("split"), flow.fit("split"))

    flow.open("per-row", cabinet)
    for index, item in enumerate(rows):
        flow.add("per-row", f"take-{index}", [item])
    reports["per-row"] = (flow.freeze("per-row"), flow.fit("per-row"))

    flow.open("reordered", cabinet)
    flow.add("reordered", "tail", list(reversed(rows[1:])))
    flow.add("reordered", "head", list(rows[:1]))
    reports["reordered"] = (flow.freeze("reordered"), flow.fit("reordered"))

    flow.open("resent", cabinet)
    flow.add("resent", "original", rows)
    flow.add("resent", "retransmit", rows)
    reports["resent"] = (flow.freeze("resent"), flow.fit("resent"))

    identities = {label: pair[0]["evidence_id"] for label, pair in reports.items()}
    values = {label: pair[1]["values"] for label, pair in reports.items()}
    fits = {label: pair[1]["fit_id"] for label, pair in reports.items()}
    models = {label: pair[1]["model_id"] for label, pair in reports.items()}
    same_evidence = len(set(identities.values())) == 1
    same_values = len({json_text(item) for item in values.values()}) == 1
    same_fit = len(set(fits.values())) == 1
    if not (same_evidence and same_values and same_fit):
        raise AssertionError("equivalent chunkings disagree")
    return {"sessions": sorted(reports), "evidence_id": identities["single"],
            "values": values["single"], "fit_id": fits["single"],
            "same_evidence": same_evidence, "same_values": same_values, "same_fit": same_fit,
            "model_ids_by_session": models,
            "counts_by_session": {label: pair[0] for label, pair in reports.items()}}


def loop_session(journal, cabinet="floor-cabinet"):
    """A session whose evidence contains an inconsistent closed loop."""
    flow, capture, model = train_in(journal, "loop", ["loop-tension.json"], cabinet)
    return {"capture": capture, "model": model, "loops": model["loops"],
            "bridges": model["bridges"], "values": model["values"]}


def manual_audition(journal, cabinet="floor-cabinet", audition="manual-check",
                    levels=None):
    """Old manual insert path, bypassing the new training/anchoring entirely."""
    flow = Flow(journal)
    flow.register(settings(cabinet))
    installed = run(journal, "install", {
        "cabinet": cabinet,
        "image": run(journal, "manufacture", {
            "cabinet": cabinet, "values": {"ref": 0, "side": 4, "far": 8}})["image"],
    })
    trace = flow.listen(cabinet, audition=audition,
                        levels={"ref": 2, "side": 2, "far": 2} if levels is None else levels)
    image = installed["image"]
    return {"installed": installed,
            "output_check": {
                "inspect": flow.read("inspect-bank", cabinet=cabinet, image=image),
                "slots": flow.read("bank-slots", cabinet=cabinet, image=image),
                "resident": flow.read("resident", cabinet=cabinet),
                "verify": flow.read("verify-resident", cabinet=cabinet),
            },
            "audition": trace}


def listen_wide(journal, cabinet="floor-cabinet", audition="wide-request"):
    """Install the wide fit and audition samples/listen.json through it."""
    flow = Flow(journal)
    flow.register(settings(cabinet))
    flow.open("wide", cabinet)
    flow.add("wide", "wide", sample_file("wide.json")["rows"])
    flow.freeze("wide")
    model = flow.fit("wide")
    installed = flow.install_fit(model["model_id"])
    document = read_sample("listen.json")
    trace = flow.listen(cabinet, audition=document["audition"], levels=document["levels"])
    return {"model": model, "installed": installed, "anchor": installed["anchor"],
            "audition": trace, "delivered": trace["heard"], "lost_request": trace["lost_request"]}


def retake_refusal(journal, cabinet="floor-cabinet"):
    """A later full retake whose span cannot be shifted into any legal bank."""
    flow = Flow(journal)
    flow.register(settings(cabinet))
    flow.open("wide", cabinet)
    flow.add("wide", "wide", sample_file("wide.json")["rows"])
    flow.freeze("wide")
    first = flow.fit("wide")
    baseline = flow.install_fit(first["model_id"])

    flow.open("retake", cabinet)
    flow.add("retake", "retake", sample_file("retake.json")["rows"])
    flow.freeze("retake")
    retake = flow.fit("retake")
    preview = flow.read("anchor", model_id=retake["model_id"])
    refused = None
    try:
        flow.install_fit(retake["model_id"], generation=baseline["generation"])
    except Fault as exc:
        refused = str(exc)
    resident = flow.read("resident", cabinet=cabinet)
    trace = flow.listen(cabinet, audition="after-refusal", levels={"ref": 2, "side": 2, "far": 2})
    return {"baseline": baseline, "retake": retake, "anchor": preview,
            "refused": refused, "resident": resident, "audition": trace}


def flow_report(journal):
    """One green-path exercise: ordinary train, equivalence, manual chip, audition."""
    ordinary = train_in(journal, "ordinary", ["ordinary.json"])
    model = ordinary[2]
    installed = run(journal, "install-fit", {"model_id": model["model_id"]})
    trace = run(journal, "listen", {"cabinet": "floor-cabinet", "audition": "ordinary",
                                    "levels": {"ref": 2, "side": 2, "far": 2}})
    return {"model": model, "installed": installed, "audition": trace}


def all_scenarios(journal):
    return {
        "ordinary": flow_report(journal),
        "equivalent": equivalent_chunkings(journal),
        "wide": listen_wide(journal),
        "manual": manual_audition(journal),
        "retake": retake_refusal(journal),
    }
