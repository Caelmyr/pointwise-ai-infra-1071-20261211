from fractions import Fraction

from trimcab.values import Fault, ratio


def half_even(value):
    """Round an exact fraction to the nearest integer; ties go to even."""
    if not isinstance(value, Fraction):
        value = Fraction(value)
    floor = value.numerator // value.denominator
    remainder = value - floor
    if remainder < Fraction(1, 2):
        return floor
    if remainder > Fraction(1, 2):
        return floor + 1
    return floor if floor % 2 == 0 else floor + 1


def anchor_plan(config, relative, policy=None):
    """Choose the single common zero used when writing a trained bank.

    Both the relative fit and the observation order are invariant under a
    uniform translation, so the program must pick the translation as part of
    activation.  Default promise:

    * ``reference-zero``: when the whole table lies strictly inside
      ``[-trim_limit, trim_limit]`` with room on both sides, keep the original
      reference channel at its previous baseline.
    * ``centred-span``: when the reference-anchored table touches a trim
      boundary (and therefore leaves no fader headroom at that polarity),
      translate the span into the middle of the window instead.  This keeps
      the reference baseline only if the span is already centred.
    * No shift at all is legal when the span exceeds ``2*trim_limit``; the
      caller must refuse to activate the bank.

    Only after a legal continuous shift is known is the table rounded to the
    nearest integer (halves to even).  No channel is rescaled or clipped on
    its own.
    """
    channels = config["channels"]
    if not isinstance(relative, dict) or set(relative) != set(channels):
        raise Fault("one relative correction is required for every cabinet channel")
    if any(not isinstance(value, Fraction) for value in relative.values()):
        raise Fault("relative corrections must be exact fractions")
    limit = config["trim_limit"]
    low = -limit - min(relative.values())
    high = limit - max(relative.values())
    span = max(relative.values()) - min(relative.values())
    if low > high:
        raise Fault(f"relative correction span {ratio(span)} exceeds the legal bank window "
                    f"[-{limit}, {limit}]; no uniform shift can produce a legal image")

    if policy not in (None, "reference-zero", "centred-span"):
        raise Fault("unknown anchoring policy")
    chosen = policy
    if chosen is None:
        chosen = "reference-zero" if low < 0 < high else "centred-span"
    if chosen == "reference-zero":
        shift = Fraction()
    else:
        shift = (low + high) / 2

    continuous = {channel: relative[channel] + shift for channel in channels}
    outside = [channel for channel in channels if abs(continuous[channel]) > limit]
    if outside:
        raise Fault("shifted correction falls outside the trim window: " + ", ".join(outside))

    integers = {channel: half_even(continuous[channel]) for channel in channels}
    outside = [channel for channel in channels if abs(integers[channel]) > limit]
    if outside:
        raise Fault("rounded correction falls outside the trim window: " + ", ".join(outside))

    error = max((abs(continuous[channel] - integers[channel]) for channel in channels), default=Fraction())
    if chosen == "reference-zero":
        promise = ("reference channel keeps its previous baseline; every pairwise "
                   "relative difference is preserved")
        applicable = "the relative table leaves trim room on both sides of the reference"
        cost = ("a high request at the extreme channel may still need rail limiting "
                "when a fader is added")
    else:
        promise = ("the relative span is centred in the trim window, giving equal "
                   "positive and negative trim headroom")
        applicable = ("the reference-anchored table touches a trim boundary, or the "
                      "reference lies outside the legal window")
        cost = "the reference channel does not keep its previous baseline"
    return {
        "policy": chosen,
        "applicable": applicable,
        "promise": promise,
        "cost": cost,
        "trim_limit": limit,
        "span": ratio(span),
        "shift": ratio(shift),
        "shift_window": [ratio(low), ratio(high)],
        "relative": {channel: ratio(relative[channel]) for channel in channels},
        "continuous": {channel: ratio(continuous[channel]) for channel in channels},
        "values": integers,
        "quantisation_error": {channel: ratio(continuous[channel] - integers[channel]) for channel in channels},
        "max_quantisation_error": ratio(error),
    }


def anchor_preview(config, relative):
    """Report the default activation plan, including an explicit refusal."""
    try:
        return {**anchor_plan(config, relative), "legal": True}
    except Fault as exc:
        values = list(relative.values())
        span = max(values) - min(values) if values else Fraction()
        return {"legal": False, "policy": "refused", "span": ratio(span),
                "trim_limit": config["trim_limit"], "reason": str(exc)}


def exact(values):
    """Read a JSON integer or ``[numerator, denominator]`` pair exactly."""
    from trimcab.values import fraction
    return {channel: fraction(value) for channel, value in values.items()}
