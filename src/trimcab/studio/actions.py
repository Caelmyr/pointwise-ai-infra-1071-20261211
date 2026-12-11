from inspect import signature
from types import SimpleNamespace

from trimcab.audition.service import Auditions
from trimcab.bank.service import Banks
from trimcab.capture.service import Captures
from trimcab.proof.service import Proof
from trimcab.rig.service import Rigs
from trimcab.training.service import Training
from trimcab.values import Absent, Fault

WRITES = {
    "register": ("rigs", "register"),
    "open": ("captures", "open"),
    "add": ("captures", "add"),
    "freeze": ("captures", "freeze"),
    "fit": ("training", "fit"),
    "install": ("banks", "install_image"),
    "install-fit": ("banks", "install_model"),
    "listen": ("auditions", "perform"),
}
READS = {
    "cabinet": ("rigs", "get"), "cabinets": ("rigs", "list"),
    "wiring": ("rigs", "wiring"), "compare-cabinets": ("rigs", "compare"),
    "junctions": ("rigs", "separation"), "capture": ("captures", "status"),
    "evidence": ("captures", "evidence"), "compare-captures": ("captures", "diff"),
    "batch": ("captures", "batch"), "model": ("training", "get"),
    "models": ("training", "for_capture"), "model-check": ("training", "check"),
    "anchor": ("training", "anchor"),
    "model-path": ("training", "path"), "compare-models": ("training", "difference"),
    "assess": ("proof", "assess"), "assess-model": ("proof", "model"),
    "cycles": ("proof", "cycles"), "headroom-for": ("proof", "room"), "compare-fit": ("proof", "compare"),
    "manufacture": ("banks", "manufacture"), "inspect-bank": ("banks", "inspect"),
    "resident": ("banks", "read"), "bank-history": ("banks", "history"), "compare-banks": ("banks", "difference"),
    "hearing": ("auditions", "read"), "headroom": ("auditions", "band"),
    "terminals": ("captures", "terminals"), "compare-support": ("proof", "compare_support"),
    "bank-trial": ("banks", "trial"), "paired-tone": ("auditions", "paired_tone"),
    "survey": ("rigs", "survey"), "clearance": ("rigs", "clearance"),
    "coverage": ("captures", "coverage"), "observation": ("captures", "trace"),
    "branches": ("training", "branches"), "holdout": ("training", "holdout"),
    "loop": ("proof", "loop"), "stress": ("proof", "stress"),
    "bank-slots": ("banks", "slots"), "verify-resident": ("banks", "verify_resident"),
    "compare-hearing": ("auditions", "compare"), "rails": ("auditions", "rails"),
    "verify-hearing": ("auditions", "verify"),
    "audition-history": ("auditions", "history"), "excursion": ("auditions", "envelope"),
}
ACTIONS = {**WRITES, **READS}


def assemble(state):
    rigs = Rigs(state)
    captures = Captures(state, rigs)
    training = Training(state, rigs, captures)
    proof = Proof(rigs, captures, training)
    banks = Banks(state, rigs, training)
    auditions = Auditions(state, rigs, banks)
    return SimpleNamespace(rigs=rigs, captures=captures, training=training, proof=proof, banks=banks, auditions=auditions)


def run(journal, operation, payload):
    if operation not in ACTIONS:
        raise Absent("action not found")
    if not isinstance(payload, dict):
        raise Fault("action payload must be a JSON object")
    component, method = ACTIONS[operation]
    with journal.snapshot(write=operation in WRITES) as state:
        callback = getattr(getattr(assemble(state), component), method)
        try:
            bound = signature(callback).bind(**payload)
        except TypeError as exc:
            raise Fault(str(exc)) from exc
        return callback(*bound.args, **bound.kwargs)
