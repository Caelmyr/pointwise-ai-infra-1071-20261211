from fractions import Fraction
from hashlib import sha256
import json
import re


class Fault(ValueError):
    """Invalid operation or evidence."""


class Absent(Fault):
    """Requested record was not found."""


def name(value, field="name"):
    if not isinstance(value, str) or re.fullmatch(r"[a-z][a-z0-9-]{0,31}", value) is None:
        raise Fault(f"invalid {field}")
    return value


def integer(value, field, low, high):
    if type(value) is not int or not low <= value <= high:
        raise Fault(f"{field} must be an integer in [{low}, {high}]")
    return value


def fields(value, keys, optional=()):
    if not isinstance(value, dict) or not set(keys) <= value.keys() <= set(keys) | set(optional):
        raise Fault(f"fields must include {', '.join(keys)} with optional fields {', '.join(optional)}")
    return value


def json_text(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=True, allow_nan=False)


def identity(value):
    return sha256(json_text(value).encode("ascii")).hexdigest()


def fraction(value):
    if type(value) is int:
        return Fraction(value)
    if (not isinstance(value, list) or len(value) != 2 or any(type(part) is not int for part in value)
            or not 0 < value[1] <= 10 ** 120 or abs(value[0]) > 10 ** 120):
        raise Fault("fraction must be an integer or [numerator, positive denominator]")
    return Fraction(*value)


def ratio(value):
    return [value.numerator, value.denominator]


def lookup(records, key, kind):
    if not isinstance(key, str) or key not in records:
        raise Absent(f"{kind} not found")
    return records[key]
