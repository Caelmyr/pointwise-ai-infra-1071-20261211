import random
from time import perf_counter

from trimcab.bank.codec import pack_bank, unpack_bank
from trimcab.rig.service import Rigs
from trimcab.studio.actions import assemble
from trimcab.values import Fault, integer


def settings(name="floor-cabinet"):
    return {"name": name, "channels": ["ref", "side", "far"], "reference": "ref", "trim_limit": 8, "rail": 10}


def sample(label, left, right, shift, weight=1):
    return {"id": label, "left": left, "right": right, "shift": shift, "weight": weight}


def demo(journal):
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
        return {"capture": capture, "model": model, "installed": installed, "audition": trace}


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
