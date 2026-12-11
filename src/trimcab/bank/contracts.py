from hashlib import sha256
from struct import Struct

from trimcab.values import Fault, integer

TAG = b"TCB1"
HEADER = Struct(">4s32sB")
CRC = Struct(">I")
MAX_IMAGE_BYTES = HEADER.size + 24 + CRC.size


def correction_vector(config, values):
    channels = config["channels"]
    if not isinstance(values, dict) or set(values) != set(channels):
        raise Fault("trim bank requires every cabinet channel")
    limit = config["trim_limit"]
    return [integer(values[name], f"trim for {name}", -limit, limit) for name in channels]


def image_key(data):
    return sha256(data).hexdigest()
